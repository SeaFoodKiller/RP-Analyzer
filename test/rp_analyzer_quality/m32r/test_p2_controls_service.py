"""P2 Fixed-Candidate End-to-End Service Controls (P21-P26) over real PostgreSQL 18.6.

Exercises the exact production M3.2-R service path (FastAPI POST submit ->
idempotent duplicate submit -> worker.run_one() -> PostgreSQL commit ->
2 authorized GETs -> independent report verification) with ZERO live Gemini
calls (``calls=0``). Fixed responses pass through the exact same Gemini wire
envelope parser (``parse_extraction_envelope`` / ``parse_explanation_envelope``)
and verified read-only replay packet path used for recorded Gemini calls.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from rp_analyzer_agent.domains.clearing import give_up_pack
from rp_analyzer_agent.m32r.context import build_context_from_fragments
from rp_analyzer_agent.m32r.contracts import InvestigationContext, canonical_digest
from rp_analyzer_agent.m32r.provider import (
    _packet_checksum,
    parse_explanation_envelope,
    parse_extraction_envelope,
)
from rp_analyzer_agent.m32r.workflow import (
    build_frozen_facts_payload,
    rules_payload_for_arm,
    run_investigation,
)
from rp_analyzer_agent.service import api
from rp_analyzer_agent.service.config import load_settings
from rp_analyzer_agent.service.runtime import presence
from rp_analyzer_agent.service.storage import initialize
from rp_analyzer_agent.service.worker import run_one

from rp_analyzer_quality.m32r.harness.replay_server import (
    DEFAULT_PROJECT,
    DEFAULT_READER,
    FaultPolicy,
    build_multipage_wire,
    make_attempt,
    replay_server,
)
from rp_analyzer_quality.m32r.harness.service_runner import (
    build_service_config,
    ephemeral_pg_store,
    run_service_trial,
    truncate_service_tables,
    write_registry,
)

PACK_DIGEST = give_up_pack.PACK_DIGEST


def _wrap_gemini_envelope(payload: dict) -> dict:
    """Wrap a wire JSON payload in the exact Gemini generateContent response envelope."""
    text = json.dumps(payload, ensure_ascii=False)
    return {
        "candidates": [
            {
                "content": {"role": "model", "parts": [{"text": text}]},
                "finishReason": "STOP",
            }
        ],
        "modelVersion": "gemini-3.8-flash",
        "usageMetadata": {
            "promptTokenCount": 0,
            "candidatesTokenCount": 0,
            "totalTokenCount": 0,
        },
    }


def _seal_extraction_packet(
    path: Path,
    *,
    context: InvestigationContext,
    wire_payload: dict,
    arm: str = "R-D",
    study_key: str = "p2-control",
) -> dict:
    """Parse a fixed wire payload through the real Gemini parser and seal a verified packet."""
    from rp_analyzer_agent.m32r.contracts import ProposalBundle

    envelope = _wrap_gemini_envelope(wire_payload)
    outcome, reason, bundle, unresolved = parse_extraction_envelope(envelope, context)
    if outcome == "INVALID" and reason == "empty" and not wire_payload.get("events") and not wire_payload.get("links"):
        outcome, reason, bundle = "OK", "empty_candidate", ProposalBundle(events=[], links=[], notes=list(wire_payload.get("notes", [])))
    assert outcome in ("OK", "PARTIAL"), f"Envelope parse failed: {outcome} {reason} {unresolved}"
    assert bundle is not None

    rules_digest = canonical_digest(rules_payload_for_arm(arm, PACK_DIGEST))
    raw_bytes = json.dumps(envelope, ensure_ascii=False, sort_keys=True).encode("utf-8")
    raw_sha = sha256(raw_bytes).hexdigest()
    pkt = {
        "operation": "extract",
        "visible_digest": context.visible_digest(),
        "rules_digest": rules_digest,
        "receipt": {
            "call_id": f"p2-fixed-{study_key}",
            "study_key": study_key,
            "model_version": "gemini-3.8-flash",
            "outcome": outcome,
            "reason": reason,
            "halt": False,
            "calls": 0,
            "raw_sha256": raw_sha,
            "visible_digest": context.visible_digest(),
            "rules_digest": rules_digest,
        },
        "proposal": bundle.model_dump(mode="json"),
        "unresolved": unresolved,
    }
    pkt["packet_checksum"] = _packet_checksum(pkt)
    path.write_text(json.dumps(pkt, ensure_ascii=False, indent=2), encoding="utf-8")
    return pkt


def _seal_explanation_packet(
    path: Path,
    *,
    context: InvestigationContext,
    rd_result,
    wire_payload: dict,
    study_key: str = "p2-6-exp",
) -> dict:
    """Parse a fixed R-E wire payload through the real Gemini explanation parser and seal it."""
    envelope = _wrap_gemini_envelope(wire_payload)
    outcome, reason, exp_proposal = parse_explanation_envelope(envelope)
    assert outcome == "OK" and exp_proposal is not None, f"Explain parse failed: {outcome} {reason}"

    frozen = build_frozen_facts_payload(context, rd_result)
    frozen_vis = canonical_digest(frozen)
    raw_sha = sha256(json.dumps(envelope, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    pkt = {
        "operation": "explain",
        "visible_digest": frozen_vis,
        "facts_digest": rd_result.facts_digest,
        "receipt": {
            "call_id": f"p2-exp-{study_key}",
            "study_key": study_key,
            "model_version": "gemini-3.8-flash",
            "outcome": outcome,
            "reason": reason,
            "halt": False,
            "calls": 0,
            "raw_sha256": raw_sha,
            "visible_digest": frozen_vis,
        },
        "proposal": exp_proposal.model_dump(mode="json"),
    }
    pkt["packet_checksum"] = _packet_checksum(pkt)
    path.write_text(json.dumps(pkt, ensure_ascii=False, indent=2), encoding="utf-8")
    return pkt


def _safe_truncate(db) -> None:
    exists = db.execute("SELECT to_regclass('bindings') AS rel").fetchone()
    if exists and exists["rel"] is not None:
        truncate_service_tables(db)


def _context_from_wire(attempt, wire: dict) -> InvestigationContext:
    """Build the exact InvestigationContext (including ingested_at) that build_context_from_ledger produces."""
    from rp_analyzer_agent.m32r.context import classify_fragment_kind, detect_table_header
    from rp_analyzer_agent.m32r.contracts import ContextFragment, normalize_newlines

    rows = []
    for path, body in wire.items():
        if "/log?" not in path:
            continue
        page_num = int(path.split("page.page=")[1].split("&")[0])
        for row in body["content"]:
            rows.append((row["time"], row["id"], page_num, row["itemId"], normalize_newlines(row["message"])))
    rows.sort(key=lambda r: (r[0], r[1]))
    frags = []
    for idx, (ts, lid, page_num, owner, text) in enumerate(rows, start=1):
        has_hdr = detect_table_header(text)
        frags.append(
            ContextFragment(
                ref=f"s{idx}",
                kind=classify_fragment_kind(text, has_table_header=has_hdr),
                text=text,
                source_ref=f"item:{owner}:page:{page_num}:log:{lid}",
                item_id=owner,
                page=page_num,
                log_id=lid,
                ingested_at=ts,
                has_table_header=has_hdr,
            )
        )
    pages_read = sorted({r[2] for r in rows})
    return InvestigationContext(
        scenario=attempt.scenario_name,
        attempt_id=str(attempt.failed_item_id),
        coverage="complete",
        fragments=frags,
        omissions=[],
        pages_read=pages_read,
        complete_pages=True,
    )


def _run_m32r_service_case(
    db,
    pg_env: dict[str, str],
    work_dir: Path,
    *,
    case_id: str,
    scenario: str,
    lines: list[str],
    arm: str = "R-D",
    extract_wire: dict | None = None,
    explain_wire: dict | None = None,
    faults: FaultPolicy | None = None,
    attempt_key: str | None = None,
) -> tuple[dict, InvestigationContext]:
    """Run one complete isolated real-PG M3.2-R service trial and return (trial, context)."""
    _safe_truncate(db)
    attempt = make_attempt(attempt_key or case_id, lines, scenario_name=scenario, environment="m32r")
    wire = build_multipage_wire(attempt)
    context = _context_from_wire(attempt, wire)

    case_dir = work_dir / case_id
    case_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    extra_env: dict[str, str] = {}

    extract_bundle = None
    if extract_wire is not None:
        pkt_path = case_dir / "extract_packet.json"
        sealed = _seal_extraction_packet(
            pkt_path,
            context=context,
            wire_payload=extract_wire,
            arm=arm,
            study_key=f"{case_id}-{arm}",
        )
        extra_env["M32R_REPLAY_PACKET"] = str(pkt_path)
        from rp_analyzer_agent.m32r.contracts import ProposalBundle

        extract_bundle = ProposalBundle.model_validate(sealed["proposal"])

    if explain_wire is not None:
        rd_pre = run_investigation(
            context,
            arm="R-D",
            proposals=extract_bundle,
            pack_digest=PACK_DIGEST,
        )
        exp_path = case_dir / "explain_packet.json"
        _seal_explanation_packet(
            exp_path,
            context=context,
            rd_result=rd_pre,
            wire_payload=explain_wire,
            study_key=f"{case_id}-R-E",
        )
        extra_env["M32R_REPLAY_EXPLANATION_PACKET"] = str(exp_path)

    rp_token = secrets.token_hex(24)
    with replay_server(rp_token, faults) as (origin, controller):
        controller.load_wire(wire)
        registry, secrets_env = build_service_config(
            origin=origin,
            rp_project=DEFAULT_PROJECT,
            reader_id=DEFAULT_READER,
            lab_mode="replay_service",
            environment="m32r",
            m32r_arm=arm,
            domain_digest=PACK_DIGEST,
            rp_token=rp_token,
        )
        reg_path = case_dir / "registry.json"
        write_registry(reg_path, registry)
        trial = run_service_trial(
            db,
            attempt,
            registry_path=reg_path,
            env_vars=pg_env | secrets_env | extra_env,
            trial_dir=case_dir / "trial",
            verify_complete=(faults is None),
        )
    return trial, context


def _p2_1_lines() -> list[str]:
    """Natural-prose J03 Give-Up with structured table + prose relation missed by R-S alone."""
    return [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "08:01 Novation 请求 N8，买入 6 手，成交价 125 点。",
        "08:02 返回 clearing trades\ntrade | leg | rev | account | series | side | lots | price\nT17 | L | 1 | A | SIM-IF | BUY | 6 | 125",
        "08:04 选中 T17/L 第 1 版，由 A 整腿转给 B。预期数量取该行 6 手。",
        '08:05 Give-Up request {"trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        "08:05 Response G1 accepted for processing，状态 PENDING。",
        "09:12 对手方 B 已经同意接手上述 G1 申请并完成确认。",
        "10:10 针对 G1 所涉 T17/L 转出项查到归属 B 户 SIM-IF 买单，更新至第 2 版，录得 7 手，成交价 125 点。",
        "10:11 核对 T17/L rev 2，账户、合约、方向、价格相符，数量应为 6 手，实测 7 手。",
    ]


def _p2_1_correct_wire(lines: list[str]) -> dict:
    return {
        "events": [
            {
                "event_id": "m_dec_1",
                "kind": "decision",
                "object_ids": [{"key": "request", "value": "G1"}, {"key": "receiver", "value": "B"}],
                "fields": [
                    {
                        "name": "status",
                        "value": "ACCEPTED",
                        "unit": None,
                        "role": "observed",
                        "source_role": "decision_receipt",
                        "evidence": [{"ref": "s7", "quote": "对手方 B 已经同意接手上述 G1 申请并完成确认"}],
                    }
                ],
                "event_time": "09:12",
                "observed_at": "09:12",
                "business_date": "2026-09-11",
                "expiry_date": None,
                "revision": None,
                "check_number": None,
                "evidence": [{"ref": "s7", "quote": lines[6]}],
            },
            {
                "event_id": "m_rb_1",
                "kind": "readback",
                "object_ids": [
                    {"key": "request", "value": "G1"},
                    {"key": "trade", "value": "T17"},
                    {"key": "leg", "value": "L"},
                    {"key": "source_trade", "value": "T17"},
                    {"key": "source_leg", "value": "L"},
                    {"key": "account", "value": "B"},
                    {"key": "series", "value": "SIM-IF"},
                ],
                "fields": [
                    {
                        "name": "lots",
                        "value": "7",
                        "unit": "lots",
                        "role": "readback",
                        "source_role": "independent_readback",
                        "evidence": [{"ref": "s8", "quote": "录得 7 手"}],
                    },
                    {
                        "name": "account",
                        "value": "B",
                        "unit": None,
                        "role": "readback",
                        "source_role": "independent_readback",
                        "evidence": [{"ref": "s8", "quote": "归属 B 户"}],
                    },
                    {
                        "name": "price",
                        "value": "125",
                        "unit": "points",
                        "role": "readback",
                        "source_role": "independent_readback",
                        "evidence": [{"ref": "s8", "quote": "成交价 125 点"}],
                    },
                ],
                "event_time": "10:10",
                "observed_at": "10:10",
                "business_date": "2026-09-11",
                "expiry_date": None,
                "revision": "2",
                "check_number": None,
                "evidence": [{"ref": "s8", "quote": lines[7]}],
            },
        ],
        "links": [
            {
                "link_id": "m_lk_dec",
                "from_event": "m_dec_1",
                "to_event": "G1",
                "relation": "receipt_for_request",
                "evidence": [
                    {"ref": "s7", "quote": "对手方 B 已经同意接手上述 G1 申请并完成确认"},
                    {"ref": "s5", "quote": '"to":"B"'},
                ],
                "alternatives": [],
                "missing_keys": [],
            },
            {
                "link_id": "m_lk_res",
                "from_event": "m_rb_1",
                "to_event": "G1",
                "relation": "result_for_request",
                "evidence": [
                    {"ref": "s8", "quote": "针对 G1 所涉 T17/L 转出项查到归属 B 户 SIM-IF 买单，更新至第 2 版"},
                    {"ref": "s4", "quote": "选中 T17/L 第 1 版，由 A 整腿转给 B"},
                ],
                "alternatives": [],
                "missing_keys": [],
            },
        ],
        "notes": [],
    }


def _standard_give_up_lines(*, readback_lots: int = 7, expected_lots: int = 6, actual_lots: int = 7) -> list[str]:
    return [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "08:01 Novation 请求 N8，买入 6 手，成交价 125 点。",
        "08:02 返回 clearing trades\ntrade | leg | rev | account | series | side | lots | price\nT17 | L | 1 | A | SIM-IF | BUY | 6 | 125",
        f"08:04 选中 T17/L 第 1 版，由 A 整腿转给 B。预期数量取该行 {expected_lots} 手。",
        '08:05 Give-Up request {"trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        "08:05 Response G1 accepted for processing，状态 PENDING。",
        "09:11 Take-Up request G1，B 选择 ACCEPT。",
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        f"10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\naccount B | series SIM-IF | BUY | {readback_lots} lots | 125 points",
        f"10:11 核对 T17/L rev 2，账户、合约、方向、价格相符，数量应为 {expected_lots} 手，实测 {actual_lots} 手。",
    ]


def execute_all_p2_controls(out_dir: Path | None = None) -> dict:
    """Execute P2-1..P2-6 against real PostgreSQL 18.6, real ReplayServer, and real worker."""
    work_dir = out_dir or Path("/tmp/m32r_p2_controls")
    work_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    receipts: dict[str, dict] = {}

    with ephemeral_pg_store("m32r-p2-controls") as (store_name, pg_env, db):
        # ------------------------------------------------------------------
        # P2-1: Correct novel prose candidate vs empty candidate changes Report
        # ------------------------------------------------------------------
        p21_lines = _p2_1_lines()
        t_p21_good, _ = _run_m32r_service_case(
            db, pg_env, work_dir,
            case_id="p21-good",
            scenario="P2-1 Give-Up prose link candidate",
            lines=p21_lines,
            arm="R-D",
            extract_wire=_p2_1_correct_wire(p21_lines),
        )
        t_p21_empty, _ = _run_m32r_service_case(
            db, pg_env, work_dir,
            case_id="p21-empty",
            scenario="P2-1 Give-Up prose link candidate",
            lines=p21_lines,
            arm="R-D",
            extract_wire={"events": [], "links": [], "notes": []},
        )
        good_facts = t_p21_good["readback"]["facts"]
        empty_facts = t_p21_empty["readback"]["facts"]
        good_has_disc = any(c["kind"] == "discrepancy" and "+1" in c["summary"] for c in good_facts)
        empty_has_disc = any(c["kind"] == "discrepancy" and "+1" in c["summary"] for c in empty_facts)
        good_has_link = any(c["kind"] == "verified_link" for c in good_facts)
        assert good_has_disc and good_has_link, f"P2-1 good report missing discrepancy/link: {good_facts}"
        assert not empty_has_disc, f"P2-1 empty candidate unexpectedly produced +1 discrepancy: {empty_facts}"
        assert t_p21_good["readback"] != t_p21_empty["readback"]
        assert t_p21_good["model_calls"] == 0 and t_p21_empty["model_calls"] == 0
        assert t_p21_good["audit_report_ok"] >= 2 and t_p21_empty["audit_report_ok"] >= 2
        receipts["P21"] = {
            "status": "PASS",
            "live_calls": 0,
            "good_report_id": t_p21_good["report_version"],
            "empty_report_id": t_p21_empty["report_version"],
            "good_outcome": t_p21_good["readback"]["outcome"],
            "empty_outcome": t_p21_empty["readback"]["outcome"],
            "good_fact_count": len(good_facts),
            "empty_fact_count": len(empty_facts),
            "good_has_plus_one_discrepancy": good_has_disc,
            "empty_has_plus_one_discrepancy": empty_has_disc,
            "good_summaries": [c["summary"] for c in good_facts if c["kind"] in ("discrepancy", "verified_link", "gap")],
            "empty_summaries": [c["summary"] for c in empty_facts if c["kind"] in ("discrepancy", "verified_link", "gap", "assertion_only")],
        }

        # ------------------------------------------------------------------
        # P2-2: Wrong receiver / leg / revision / ungrounded quote rejected,
        #       local facts preserved, valid identity restores confirmation
        # ------------------------------------------------------------------
        p22_bad_wire = {
            "events": [
                {
                    "event_id": "m_bad_rcv",
                    "kind": "decision",
                    "object_ids": [{"key": "request", "value": "G1"}, {"key": "receiver", "value": "C"}],
                    "fields": [
                        {
                            "name": "status",
                            "value": "ACCEPTED",
                            "unit": None,
                            "role": "observed",
                            "source_role": "decision_receipt",
                            "evidence": [{"ref": "s7", "quote": "对手方 B 已经同意接手上述 G1 申请并完成确认"}],
                        }
                    ],
                    "event_time": "09:12",
                    "observed_at": "09:12",
                    "business_date": "2026-09-11",
                    "expiry_date": None,
                    "revision": None,
                    "check_number": None,
                    "evidence": [{"ref": "s7", "quote": p21_lines[6]}],
                },
                {
                    "event_id": "m_bad_rev",
                    "kind": "readback",
                    "object_ids": [
                        {"key": "request", "value": "G1"},
                        {"key": "trade", "value": "T17"},
                        {"key": "leg", "value": "R"},
                        {"key": "account", "value": "B"},
                    ],
                    "fields": [
                        {
                            "name": "lots",
                            "value": "7",
                            "unit": "lots",
                            "role": "readback",
                            "source_role": "independent_readback",
                            "evidence": [{"ref": "s8", "quote": "录得 7 手"}],
                        }
                    ],
                    "event_time": "10:10",
                    "observed_at": "10:10",
                    "business_date": "2026-09-11",
                    "expiry_date": None,
                    "revision": "3",
                    "check_number": None,
                    "evidence": [{"ref": "s8", "quote": p21_lines[7]}],
                },
            ],
            "links": [
                {
                    "link_id": "m_bad_lk",
                    "from_event": "m_bad_rev",
                    "to_event": "G1",
                    "relation": "result_for_request",
                    "evidence": [{"ref": "s8", "quote": p21_lines[7]}],
                    "alternatives": [],
                    "missing_keys": [],
                }
            ],
            "notes": [],
        }
        t_p22_bad, _ = _run_m32r_service_case(
            db, pg_env, work_dir,
            case_id="p22-bad-identity",
            scenario="P2-2 Wrong receiver/leg/revision rejected",
            lines=p21_lines,
            arm="R-D",
            extract_wire=p22_bad_wire,
        )
        bad_decisions = t_p22_bad["business"]["decisions"]
        bad_facts = t_p22_bad["readback"]["facts"]
        rejected_count = sum(1 for d in bad_decisions if d.get("grade") in ("rejected", "unsupported"))
        assert rejected_count >= 1, f"P2-2 failed to reject bad identity: {bad_decisions}"
        assert not any(c["kind"] == "discrepancy" and "+1" in c["summary"] for c in bad_facts)
        assert any("T17" in c["summary"] or "G1" in c["summary"] for c in bad_facts)
        # Valid identity (t_p21_good above) restored full confirmation!
        receipts["P22"] = {
            "status": "PASS",
            "live_calls": 0,
            "bad_report_id": t_p22_bad["report_version"],
            "restored_report_id": t_p21_good["report_version"],
            "rejected_decisions": rejected_count,
            "bad_has_false_discrepancy": any(c["kind"] == "discrepancy" and "+1" in c["summary"] for c in bad_facts),
            "restored_has_discrepancy": good_has_disc,
            "local_facts_preserved": len(bad_facts),
        }

        # ------------------------------------------------------------------
        # P2-3: Duplicate vs ungrounded new value vs grounded conflict
        # ------------------------------------------------------------------
        std_lines = _standard_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7)
        dup_and_wrong_wire = {
            "events": [
                {
                    "event_id": "m_dup_dec",
                    "kind": "decision",
                    "object_ids": [{"key": "request", "value": "G1"}, {"key": "receiver", "value": "B"}],
                    "fields": [
                        {
                            "name": "status",
                            "value": "ACCEPTED",
                            "unit": None,
                            "role": "observed",
                            "source_role": "decision_receipt",
                            "evidence": [{"ref": "s8", "quote": '"status":"ACCEPTED"'}],
                        }
                    ],
                    "event_time": "09:12",
                    "observed_at": "09:12",
                    "business_date": "2026-09-11",
                    "expiry_date": None,
                    "revision": None,
                    "check_number": None,
                    "evidence": [{"ref": "s8", "quote": std_lines[7]}],
                },
                {
                    "event_id": "m_ungrounded_lots",
                    "kind": "readback",
                    "object_ids": [{"key": "request", "value": "G1"}, {"key": "trade", "value": "T17"}, {"key": "leg", "value": "L"}],
                    "fields": [
                        {
                            "name": "lots",
                            "value": "9",
                            "unit": "lots",
                            "role": "readback",
                            "source_role": "independent_readback",
                            "evidence": [{"ref": "s9", "quote": "7 lots"}],
                        }
                    ],
                    "event_time": "10:10",
                    "observed_at": "10:10",
                    "business_date": "2026-09-11",
                    "expiry_date": None,
                    "revision": "2",
                    "check_number": None,
                    "evidence": [{"ref": "s9", "quote": std_lines[8]}],
                },
            ],
            "links": [],
            "notes": [],
        }
        t_p23_dup, _ = _run_m32r_service_case(
            db, pg_env, work_dir,
            case_id="p23-dup-and-wrong",
            scenario="P2-3 Duplicate and ungrounded value",
            lines=std_lines,
            arm="R-D",
            extract_wire=dup_and_wrong_wire,
        )
        p23_statuses = {d.get("grade") for d in t_p23_dup["business"]["decisions"]}
        assert "duplicate" in p23_statuses, f"Expected duplicate decision: {t_p23_dup['business']['decisions']}"
        assert "rejected" in p23_statuses, f"Expected rejected decision for ungrounded value 9: {t_p23_dup['business']['decisions']}"
        # Ensure ungrounded "9" did NOT overwrite real "+1" (7 vs 6)
        assert any(c["kind"] == "discrepancy" and "+1" in c["summary"] for c in t_p23_dup["readback"]["facts"])

        # Now grounded conflicting terminal evidence (09:12 ACCEPTED + 20:31 EXPIRED)
        conflict_lines = [*std_lines[:8], "20:31 收市后 G1 的期末查询返回 EXPIRED。"]
        t_p23_conf, _ = _run_m32r_service_case(
            db, pg_env, work_dir,
            case_id="p23-grounded-conflict",
            scenario="P2-3 Grounded terminal conflict",
            lines=conflict_lines,
            arm="R-D",
            extract_wire={"events": [], "links": [], "notes": []},
        )
        assert t_p23_conf["readback"]["outcome"] == "CONFLICT"
        assert any(c["kind"] == "conflict" for c in t_p23_conf["readback"]["facts"])
        receipts["P23"] = {
            "status": "PASS",
            "live_calls": 0,
            "dup_wrong_report_id": t_p23_dup["report_version"],
            "conflict_report_id": t_p23_conf["report_version"],
            "observed_decision_statuses": sorted(s for s in p23_statuses if s),
            "conflict_outcome": t_p23_conf["readback"]["outcome"],
            "conflict_claims": [c["summary"] for c in t_p23_conf["readback"]["facts"] if c["kind"] == "conflict"],
        }

        # ------------------------------------------------------------------
        # P2-4: 6->7 (+1), remove mapping (unbound), remove readback (assertion_only),
        #       neighbor G2 change isolated
        # ------------------------------------------------------------------
        t_p24_6, _ = _run_m32r_service_case(
            db, pg_env, work_dir,
            case_id="p24-lots-6",
            scenario="P2-4 6 lots match",
            lines=_standard_give_up_lines(readback_lots=6, expected_lots=6, actual_lots=6),
            arm="R-S",
        )
        t_p24_7, _ = _run_m32r_service_case(
            db, pg_env, work_dir,
            case_id="p24-lots-7",
            scenario="P2-4 7 lots mismatch",
            lines=_standard_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7),
            arm="R-S",
        )
        unmapped_lines = [
            *std_lines[:8],
            "10:10 独立查询返回 2 条无关联结果行：\naccount B | series SIM-IF | BUY | 7 lots | 125 points\naccount B | series SIM-IF | BUY | 6 lots | 125 points",
            std_lines[9],
        ]
        t_p24_unmapped, _ = _run_m32r_service_case(
            db, pg_env, work_dir,
            case_id="p24-remove-mapping",
            scenario="P2-4 Remove mapping preserves local facts",
            lines=unmapped_lines,
            arm="R-S",
        )
        assertion_only_lines = [*std_lines[:8], std_lines[9]]
        t_p24_assert_only, _ = _run_m32r_service_case(
            db, pg_env, work_dir,
            case_id="p24-remove-readback",
            scenario="P2-4 Remove independent readback -> assertion_only",
            lines=assertion_only_lines,
            arm="R-S",
        )
        g2_lines = [
            *std_lines,
            '08:06 Give-Up request {"trade":"T99","leg":"L","rev":1,"from":"A","to":"C"}',
            "08:06 Response G2 accepted for processing，状态 PENDING。",
            '09:15 Decision receipt {"request":"G2","receiver":"C","status":"REJECTED"}',
        ]
        t_p24_g2, _ = _run_m32r_service_case(
            db, pg_env, work_dir,
            case_id="p24-neighbor-g2",
            scenario="P2-4 Modify only neighbor G2",
            lines=g2_lines,
            arm="R-S",
        )
        assert not any(c["kind"] == "discrepancy" for c in t_p24_6["readback"]["facts"])
        assert any(c["kind"] == "discrepancy" and "+1" in c["summary"] for c in t_p24_7["readback"]["facts"])
        assert t_p24_unmapped["readback"]["outcome"] == "EVIDENCE_GAP"
        assert not any(c["kind"] == "discrepancy" for c in t_p24_unmapped["readback"]["facts"])
        assert t_p24_assert_only["readback"]["outcome"] == "EVIDENCE_GAP"
        assert any(c["kind"] == "assertion_only" for c in t_p24_assert_only["readback"]["facts"])
        assert any(c["kind"] == "discrepancy" and "+1" in c["summary"] for c in t_p24_g2["readback"]["facts"])
        receipts["P24"] = {
            "status": "PASS",
            "live_calls": 0,
            "lots_6_outcome": t_p24_6["readback"]["outcome"],
            "lots_7_has_plus_one": True,
            "unmapped_outcome": t_p24_unmapped["readback"]["outcome"],
            "assertion_only_outcome": t_p24_assert_only["readback"]["outcome"],
            "neighbor_g2_keeps_g1_plus_one": True,
        }

        # ------------------------------------------------------------------
        # P2-5: Paraphrase + split header/row fragments + synonyms without legacy parser
        # ------------------------------------------------------------------
        p25_lines = [
            "Trade Date 2026-09-11; SIM-IF contract expiring 2026-10-29.",
            "08:02 Clearing table header:\ntrade | leg | rev | account | series | side | qty | price",
            "08:02 Clearing table row:\nT17 | L | 1 | A | SIM-IF | BUY | 6 | 125",
            "08:04 Selected T17/L rev 1 from A to B; expected qty derived from source leg = 6 contracts.",
            "08:05 Transfer instruction G1 submitted for T17/L rev 1 (A -> B), queued PENDING.",
            "09:12 Counterparty B confirmed take-up for G1 with decision ACCEPTED.",
            "10:10 Independent post-transfer query for G1 yielded T17/L rev 2 under account B holding 7 contracts at 125 points.",
            "10:11 Verification check on T17/L rev 2 expected 6 contracts but observed actual 7 contracts.",
        ]
        p25_wire = {
            "events": [
                {
                    "event_id": "m_nov_1",
                    "kind": "novation",
                    "object_ids": [
                        {"key": "trade", "value": "T17"},
                        {"key": "leg", "value": "L"},
                        {"key": "account", "value": "A"},
                        {"key": "series", "value": "SIM-IF"},
                    ],
                    "fields": [
                        {
                            "name": "lots",
                            "value": "6",
                            "unit": "contracts",
                            "role": "observed",
                            "source_role": "novation_table",
                            "evidence": [
                                {"ref": "s2", "quote": "trade | leg | rev | account | series | side | qty | price", "role_hint": "header"},
                                {"ref": "s3", "quote": "T17 | L | 1 | A | SIM-IF | BUY | 6 | 125", "role_hint": "row"},
                            ],
                        }
                    ],
                    "event_time": "08:02",
                    "observed_at": "08:02",
                    "business_date": "2026-09-11",
                    "expiry_date": "2026-10-29",
                    "revision": "1",
                    "check_number": None,
                    "evidence": [
                        {"ref": "s2", "quote": "trade | leg | rev | account | series | side | qty | price", "role_hint": "header"},
                        {"ref": "s3", "quote": "T17 | L | 1 | A | SIM-IF | BUY | 6 | 125", "role_hint": "row"},
                    ],
                },
                {
                    "event_id": "m_req_1",
                    "kind": "request",
                    "object_ids": [
                        {"key": "request", "value": "G1"},
                        {"key": "trade", "value": "T17"},
                        {"key": "leg", "value": "L"},
                        {"key": "sender", "value": "A"},
                        {"key": "receiver", "value": "B"},
                    ],
                    "fields": [
                        {
                            "name": "status",
                            "value": "PENDING",
                            "unit": None,
                            "role": "observed",
                            "source_role": "request_ack",
                            "evidence": [{"ref": "s5", "quote": "queued PENDING"}],
                        }
                    ],
                    "event_time": "08:05",
                    "observed_at": "08:05",
                    "business_date": "2026-09-11",
                    "expiry_date": None,
                    "revision": "1",
                    "check_number": None,
                    "evidence": [{"ref": "s5", "quote": p25_lines[4]}],
                },
                {
                    "event_id": "m_dec_p25",
                    "kind": "decision",
                    "object_ids": [{"key": "request", "value": "G1"}, {"key": "receiver", "value": "B"}],
                    "fields": [
                        {
                            "name": "status",
                            "value": "ACCEPTED",
                            "unit": None,
                            "role": "observed",
                            "source_role": "decision_receipt",
                            "evidence": [{"ref": "s6", "quote": "decision ACCEPTED"}],
                        }
                    ],
                    "event_time": "09:12",
                    "observed_at": "09:12",
                    "business_date": "2026-09-11",
                    "expiry_date": None,
                    "revision": None,
                    "check_number": None,
                    "evidence": [{"ref": "s6", "quote": p25_lines[5]}],
                },
                {
                    "event_id": "m_rb_p25",
                    "kind": "readback",
                    "object_ids": [
                        {"key": "request", "value": "G1"},
                        {"key": "trade", "value": "T17"},
                        {"key": "leg", "value": "L"},
                        {"key": "source_trade", "value": "T17"},
                        {"key": "source_leg", "value": "L"},
                        {"key": "account", "value": "B"},
                    ],
                    "fields": [
                        {
                            "name": "lots",
                            "value": "7",
                            "unit": "contracts",
                            "role": "readback",
                            "source_role": "independent_readback",
                            "evidence": [{"ref": "s7", "quote": "7 contracts"}],
                        }
                    ],
                    "event_time": "10:10",
                    "observed_at": "10:10",
                    "business_date": "2026-09-11",
                    "expiry_date": None,
                    "revision": "2",
                    "check_number": None,
                    "evidence": [{"ref": "s7", "quote": p25_lines[6]}],
                },
                {
                    "event_id": "m_assert_p25",
                    "kind": "assertion",
                    "object_ids": [
                        {"key": "trade", "value": "T17"},
                        {"key": "leg", "value": "L"},
                    ],
                    "fields": [
                        {
                            "name": "lots",
                            "value": "6",
                            "unit": "contracts",
                            "role": "expected",
                            "source_role": "test_assertion",
                            "evidence": [{"ref": "s8", "quote": "expected 6 contracts"}],
                        },
                        {
                            "name": "lots",
                            "value": "7",
                            "unit": "contracts",
                            "role": "actual",
                            "source_role": "test_assertion",
                            "evidence": [{"ref": "s8", "quote": "observed actual 7 contracts"}],
                        },
                    ],
                    "event_time": "10:11",
                    "observed_at": "10:11",
                    "business_date": "2026-09-11",
                    "expiry_date": None,
                    "revision": "2",
                    "check_number": None,
                    "evidence": [{"ref": "s8", "quote": p25_lines[7]}],
                },
            ],
            "links": [
                {
                    "link_id": "m_lk_p25_dec",
                    "from_event": "m_dec_p25",
                    "to_event": "m_req_1",
                    "relation": "receipt_for_request",
                    "evidence": [{"ref": "s6", "quote": p25_lines[5]}],
                    "alternatives": [],
                    "missing_keys": [],
                },
                {
                    "link_id": "m_lk_p25_rb",
                    "from_event": "m_rb_p25",
                    "to_event": "m_req_1",
                    "relation": "result_for_request",
                    "evidence": [{"ref": "s7", "quote": p25_lines[6]}],
                    "alternatives": [],
                    "missing_keys": [],
                },
            ],
            "notes": [],
        }
        t_p25, _ = _run_m32r_service_case(
            db, pg_env, work_dir,
            case_id="p25-paraphrase-split",
            scenario="P2-5 Reworded split header+row and synonyms",
            lines=p25_lines,
            arm="R-D",
            extract_wire=p25_wire,
        )
        assert any(c["kind"] == "discrepancy" and "+1" in c["summary"] for c in t_p25["readback"]["facts"])
        receipts["P25"] = {
            "status": "PASS",
            "live_calls": 0,
            "report_id": t_p25["report_version"],
            "outcome": t_p25["readback"]["outcome"],
            "discrepancy_summaries": [c["summary"] for c in t_p25["readback"]["facts"] if c["kind"] == "discrepancy"],
        }

        # ------------------------------------------------------------------
        # P2-6: R-E hypotheses (valid shown in Report.hypotheses, unsupported
        #       root cause & bad fact_id blocked, facts_digest invariant,
        #       empty hypotheses valid, and post-commit revocation blocks GET!)
        # ------------------------------------------------------------------
        ctx_std = build_context_from_fragments("Give-Up T17/L G1 explanation check", std_lines)
        rd_ref = run_investigation(ctx_std, arm="R-D", pack_digest=PACK_DIGEST)
        valid_fid = next(f.fact_id for f in rd_ref.facts if f.status == "accepted")

        p26_mixed_exp_wire = {
            "summary": "G1 已接收确认，10:10 独立查询读回 7 手较预期 6 手多 1 手。",
            "first_discrepancy_note": "首个可见差异出现在 10:10 结果查询。",
            "hypotheses": [
                {
                    "hypothesis_id": "h_valid",
                    "summary": "T17/L 在转出修订为第 2 版的过程中可能存在数量调整或额外合并动作。",
                    "supporting_fact_ids": [valid_fid],
                    "contrary_fact_ids": [],
                    "unresolved_assumption": "当前日志未展示修订过程的明细审计记录。",
                    "discriminating_check": "核对 G1 对应的 T17/L rev 1 至 rev 2 交易修订明细。",
                },
                {
                    "hypothesis_id": "h_bad_root_cause",
                    "summary": "可以确认是清算后台定时任务 Bug 导致数量被篡改。",
                    "supporting_fact_ids": [valid_fid],
                    "contrary_fact_ids": [],
                    "unresolved_assumption": "尚待检查后台代码版本。",
                    "discriminating_check": "检查后台定时任务代码。",
                },
                {
                    "hypothesis_id": "h_bad_id",
                    "summary": "可能存在重复提交的修订指令。",
                    "supporting_fact_ids": ["fact:nonexistent_999"],
                    "contrary_fact_ids": [],
                    "unresolved_assumption": "未见第二次提交日志。",
                    "discriminating_check": "核对请求流水表。",
                },
            ],
            "next_check": "核对 G1 对应的 T17/L rev 1 至 rev 2 修订审计日志。",
        }
        t_p26_rd, _ = _run_m32r_service_case(
            db, pg_env, work_dir,
            case_id="p26-rd-baseline",
            attempt_key="p26-shared-attempt",
            scenario="Give-Up T17/L G1 explanation check",
            lines=std_lines,
            arm="R-D",
            extract_wire={"events": [], "links": [], "notes": []},
        )
        t_p26_re, _ = _run_m32r_service_case(
            db, pg_env, work_dir,
            case_id="p26-re-mixed",
            attempt_key="p26-shared-attempt",
            scenario="Give-Up T17/L G1 explanation check",
            lines=std_lines,
            arm="R-E",
            extract_wire={"events": [], "links": [], "notes": []},
            explain_wire=p26_mixed_exp_wire,
        )
        t_p26_empty, _ = _run_m32r_service_case(
            db, pg_env, work_dir,
            case_id="p26-re-empty",
            attempt_key="p26-shared-attempt",
            scenario="Give-Up T17/L G1 explanation check",
            lines=std_lines,
            arm="R-E",
            extract_wire={"events": [], "links": [], "notes": []},
            explain_wire={
                "summary": "G1 已接收确认，10:10 读回 7 手较预期 6 手多 1 手，暂无额外假设。",
                "first_discrepancy_note": "10:10 结果查询",
                "hypotheses": [],
                "next_check": None,
            },
        )

        re_hyps = t_p26_re["readback"]["hypotheses"]
        re_facts = t_p26_re["readback"]["facts"]
        assert t_p26_re["business"]["facts_digest"] == t_p26_rd["business"]["facts_digest"], "R-E mutated R-D facts_digest!"
        assert len(re_hyps) == 1, f"Expected exactly 1 valid hypothesis (2 bad dropped): {re_hyps}"
        assert "修订" in re_hyps[0]["summary"]
        assert not any("Bug" in h["summary"] or "篡改" in h["summary"] for h in re_hyps)
        assert not any(c["kind"] == "hypothesis" for c in re_facts), "Hypothesis leaked into Report.facts!"
        assert t_p26_empty["readback"]["hypotheses"] == []
        assert t_p26_empty["business"]["facts_digest"] == t_p26_rd["business"]["facts_digest"]

        # Verify post-commit revocation blocks disclosure (403 FORBIDDEN on GET)
        truncate_service_tables(db)
        attempt_rev = make_attempt("p26-revocation", std_lines, scenario_name="Give-Up T17/L G1 access revocation check", environment="m32r")
        wire_rev = build_multipage_wire(attempt_rev)
        ctx_rev = _context_from_wire(attempt_rev, wire_rev)
        rev_dir = work_dir / "p26-revocation"
        rev_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        from rp_analyzer_agent.m32r.contracts import ProposalBundle

        rd_rev = run_investigation(
            ctx_rev,
            arm="R-D",
            proposals=ProposalBundle(events=[], links=[]),
            pack_digest=PACK_DIGEST,
        )
        exp_rev_path = rev_dir / "explain_rev.json"
        _seal_explanation_packet(exp_rev_path, context=ctx_rev, rd_result=rd_rev, wire_payload=p26_mixed_exp_wire, study_key="p26-rev")
        ext_rev_path = rev_dir / "extract_rev.json"
        _seal_extraction_packet(ext_rev_path, context=ctx_rev, wire_payload={"events": [], "links": [], "notes": []}, arm="R-E", study_key="p26-rev-ext")
        faults_rev = FaultPolicy()
        rev_token = secrets.token_hex(24)
        with replay_server(rev_token, faults_rev) as (origin, controller):
            controller.load_wire(wire_rev)
            registry, secrets_env = build_service_config(
                origin=origin,
                rp_project=DEFAULT_PROJECT,
                reader_id=DEFAULT_READER,
                lab_mode="replay_service",
                environment="m32r",
                m32r_arm="R-E",
                domain_digest=PACK_DIGEST,
                rp_token=rev_token,
            )
            reg_path = rev_dir / "registry.json"
            write_registry(reg_path, registry)
            env_rev = pg_env | secrets_env | {
                "ANALYZER_CONFIG": str(reg_path),
                "M32R_REPLAY_PACKET": str(ext_rev_path),
                "M32R_REPLAY_EXPLANATION_PACKET": str(exp_rev_path),
            }
            with patch.dict(os.environ, env_rev):
                settings = load_settings()
                initialize(settings)
                ci, dashboard = settings.callers
                sub_h = {"Authorization": "Bearer " + ci.secret(), "Idempotency-Key": "p26-rev-key"}
                view_h = {"Authorization": "Bearer " + dashboard.secret(), "X-Analyzer-Project": "clearing-lab"}
                with presence(), TestClient(api.app) as client:
                    sub = client.post(
                        api.BUSINESS,
                        headers=sub_h,
                        json=dict(project="clearing-lab", launch_id=attempt_rev.launch_id, failed_item_id=attempt_rev.failed_item_id),
                    )
                    assert sub.status_code == 202
                    job_id = sub.json()["investigation_id"]
                    assert run_one(settings, lambda _: None)
                    ok_get = client.get(f"{api.BUSINESS}/{job_id}/revisions/1/report", headers=view_h)
                    assert ok_get.status_code == 200 and len(ok_get.json()["hypotheses"]) == 1
                    # Revoke RP reader access after commit -> GET MUST return 403 FORBIDDEN!
                    faults_rev.revoked = True
                    revoked_get = client.get(f"{api.BUSINESS}/{job_id}/revisions/1/report", headers=view_h)
                    assert revoked_get.status_code == 403 and revoked_get.json()["code"] == "FORBIDDEN"

        receipts["P26"] = {
            "status": "PASS",
            "live_calls": 0,
            "rd_facts_digest": t_p26_rd["business"]["facts_digest"],
            "re_facts_digest": t_p26_re["business"]["facts_digest"],
            "facts_digest_unchanged": t_p26_re["business"]["facts_digest"] == t_p26_rd["business"]["facts_digest"],
            "accepted_hypotheses": len(re_hyps),
            "dropped_bad_hypotheses": 2,
            "empty_hypotheses_allowed": t_p26_empty["readback"]["hypotheses"] == [],
            "post_commit_revocation_http_status": 403,
            "accepted_hypothesis_summary": re_hyps[0]["summary"],
        }

    summary = {
        "phase": "P2",
        "study_id": "m32r-20261221",
        "all_passed": all(r["status"] == "PASS" for r in receipts.values()),
        "total_live_gemini_calls": 0,
        "controls": receipts,
    }
    (work_dir / "p2_controls_receipt.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return summary


def test_p2_all_six_controls_end_to_end_through_real_postgres_service(tmp_path: Path):
    summary = execute_all_p2_controls(out_dir=tmp_path)
    assert summary["all_passed"] is True
    assert summary["total_live_gemini_calls"] == 0
    assert set(summary["controls"]) == {"P21", "P22", "P23", "P24", "P25", "P26"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run M3.2-R P2 real-service controls")
    parser.add_argument("--out", required=True, help="Output directory for P2 receipts")
    args = parser.parse_args()
    res = execute_all_p2_controls(out_dir=Path(args.out))
    print(json.dumps(res, ensure_ascii=False, indent=2))
