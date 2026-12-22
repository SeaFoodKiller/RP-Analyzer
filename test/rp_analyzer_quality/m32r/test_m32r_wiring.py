"""Integration wiring tests across give_up_pack, give_up_review, prompts, provider, workflow, and projection."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from rp_analyzer_agent.domains.clearing import give_up_pack
from rp_analyzer_agent.m32r.context import build_context_from_fragments
from rp_analyzer_agent.m32r.contracts import (
    ExplanationProposal,
    FieldObservation,
    HypothesisItem,
    ProposalBundle,
    ProposedEvent,
    SpanRef,
    canonical_digest,
)
from rp_analyzer_agent.m32r.prompts import (
    build_explanation_request,
    build_extraction_request,
)
from rp_analyzer_agent.m32r.provider import (
    _packet_checksum,
    fetch_explanation,
    fetch_proposals,
)
from rp_analyzer_agent.m32r.workflow import (
    build_frozen_facts_payload,
    resolve_pack_rules,
    rules_payload_for_arm,
    run_investigation,
)
from rp_analyzer_agent.service.config import Project
from rp_analyzer_agent.service.projection import render_saved


def _sample_give_up_context():
    lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "08:01 Novation 请求 N8，买入 6 手，成交价 125 点。",
        "08:02 返回 clearing trades\ntrade | leg | rev | account | series | side | lots | price\nT17 | L | 1 | A | SIM-IF | BUY | 6 | 125",
        "08:04 选中 T17/L 第 1 版，由 A 整腿转给 B。预期数量取该行 6 手。",
        '08:05 Give-Up request {"trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        "08:05 Response G1 accepted for processing，状态 PENDING。",
        "09:11 Take-Up request G1，B 选择 ACCEPT。",
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\naccount B | series SIM-IF | BUY | 7 lots | 125 points",
        "10:11 核对 T17/L rev 2，账户、合约、方向、价格相符，数量应为 6 手，实测 7 手。",
    ]
    return build_context_from_fragments("Give-Up T17/L G1 lots mismatch", lines)


def test_resolve_pack_rules_loads_reviewed_give_up_pack_and_rejects_mismatch():
    rules, digest, version = resolve_pack_rules(pack_digest=give_up_pack.PACK_DIGEST)
    assert digest == give_up_pack.PACK_DIGEST
    assert version == give_up_pack.PACK_VERSION
    assert isinstance(rules, dict)
    assert set(rules["give_up_result"]) == {"GU2R-04", "GU2R-05", "GU2R-08"}
    assert set(rules["give_up_expectation"]) == {"GU2R-06", "GU2R-08"}
    assert rules["applicable_products"] == ["IF"]

    bad_rules, _, _ = resolve_pack_rules(pack_digest="0" * 64)
    assert bad_rules is None


def test_rules_payload_for_arm_maintains_bc_parity_and_validates_against_prompts():
    ctx = _sample_give_up_context()
    rb_rules = rules_payload_for_arm("R-B", give_up_pack.PACK_DIGEST)
    rd0_rules = rules_payload_for_arm("R-D0", give_up_pack.PACK_DIGEST)
    rc_rules = rules_payload_for_arm("R-C", give_up_pack.PACK_DIGEST)

    assert rb_rules == {}
    assert rd0_rules == {}
    assert set(rc_rules) == {f"GU2R-0{i}" for i in range(1, 9)}

    req_b = build_extraction_request(ctx, rules_payload=rb_rules)
    req_c = build_extraction_request(ctx, rules_payload=rc_rules)
    assert req_b["visible_digest"] == req_c["visible_digest"]
    assert req_b["template_digest"] == req_c["template_digest"]
    assert req_b["schema_digest"] == req_c["schema_digest"]
    assert req_b["rules_digest"] != req_c["rules_digest"]


def test_build_frozen_facts_payload_passes_explanation_prompt_contract():
    ctx = _sample_give_up_context()
    rd = run_investigation(ctx, arm="R-D", pack_digest=give_up_pack.PACK_DIGEST)
    assert any(d.status == "mismatch" and d.difference == "+1" for d in rd.discrepancies)
    assert any("GU2R-05" in d.rule_ids for d in rd.discrepancies)

    frozen = build_frozen_facts_payload(ctx, rd)
    req = build_explanation_request(frozen)
    assert req["operation"] == "explain"
    assert req["visible_digest"] == canonical_digest(frozen)


def test_coverage_changed_never_reports_complete():
    ctx = _sample_give_up_context().model_copy(update={"coverage": "changed"})
    res = run_investigation(ctx, arm="R-S", pack_digest=give_up_pack.PACK_DIGEST)
    assert res.outcome == "INVALID"
    assert "source_changed" in res.limitations


def test_fetch_proposals_and_explanation_replay_packets_round_trip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    ctx = _sample_give_up_context()
    project = SimpleNamespace(
        environment="m32r",
        lab_mode="replay_service",
        domain_digest=give_up_pack.PACK_DIGEST,
        m32r_arm="R-D",
    )

    # Default (no env var): clean fallback with 0 live calls
    monkeypatch.delenv("M32R_REPLAY_PACKET", raising=False)
    monkeypatch.delenv("M32R_REPLAY_EXPLANATION_PACKET", raising=False)
    monkeypatch.delenv("M32R_REPLAY_DIR", raising=False)
    bundle_none, meta_none = fetch_proposals(ctx, arm="R-D", project=project)
    assert bundle_none is None
    assert meta_none["live_calls"] == 0

    # Valid sealed extraction packet replays cleanly
    rules_digest = canonical_digest(rules_payload_for_arm("R-D", give_up_pack.PACK_DIGEST))
    proposal = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_dec_1",
                kind="decision",
                object_ids={"request": "G1", "receiver": "B"},
                fields=[
                    FieldObservation(
                        name="status",
                        value="ACCEPTED",
                        role="observed",
                        evidence=[SpanRef(ref="s8", start=0, end=len(ctx.texts()["s8"]))],
                    )
                ],
                event_time="09:12",
                evidence=[SpanRef(ref="s8", start=0, end=len(ctx.texts()["s8"]))],
            )
        ],
        links=[],
    )
    pkt_body = {
        "operation": "extract",
        "visible_digest": ctx.visible_digest(),
        "rules_digest": rules_digest,
        "receipt": {
            "call_id": "call-extract-1",
            "study_key": "k-1",
            "model_version": "gemini-3.8-flash",
            "outcome": "OK",
            "reason": "",
            "halt": False,
            "raw_sha256": "a" * 64,
            "visible_digest": ctx.visible_digest(),
            "rules_digest": rules_digest,
        },
        "proposal": proposal.model_dump(mode="json"),
        "unresolved": [],
    }
    pkt_body["packet_checksum"] = _packet_checksum(pkt_body)
    pkt_path = tmp_path / "extract.json"
    pkt_path.write_text(json.dumps(pkt_body), encoding="utf-8")
    monkeypatch.setenv("M32R_REPLAY_PACKET", str(pkt_path))

    replayed, meta = fetch_proposals(ctx, arm="R-D", project=project)
    assert replayed is not None
    assert meta["live_calls"] == 0
    assert meta["original_call_id"] == "call-extract-1"

    # Mismatched arm rules_digest (R-D0 expects empty rules) raises ValueError
    with pytest.raises(ValueError, match="rules_digest mismatch"):
        fetch_proposals(ctx, arm="R-D0", project=project)

    # Valid sealed explanation packet replays cleanly for R-E
    rd = run_investigation(ctx, arm="R-D", proposals=replayed, pack_digest=give_up_pack.PACK_DIGEST)
    frozen = build_frozen_facts_payload(ctx, rd)
    accepted_fact_id = next(f.fact_id for f in rd.facts if f.status == "accepted")
    exp_prop = ExplanationProposal(
        summary="G1 接收已确认，结果行数量 7 手较预期 6 手多 1 手。",
        hypotheses=[
            HypothesisItem(
                hypothesis_id="h1",
                summary="结果行修订过程可能发生了数量调整或合并。",
                supporting_fact_ids=[accepted_fact_id],
                contrary_fact_ids=[],
                unresolved_assumption="尚无修订明细审计日志。",
                discriminating_check="核对 T17/L rev 1 至 rev 2 的修订变更记录。",
            )
        ],
    )
    exp_body = {
        "operation": "explain",
        "visible_digest": canonical_digest(frozen),
        "facts_digest": rd.facts_digest,
        "receipt": {
            "call_id": "call-explain-1",
            "study_key": "k-e-1",
            "model_version": "gemini-3.8-flash",
            "outcome": "OK",
            "reason": "",
            "halt": False,
            "raw_sha256": "b" * 64,
            "visible_digest": canonical_digest(frozen),
        },
        "proposal": exp_prop.model_dump(mode="json"),
    }
    exp_body["packet_checksum"] = _packet_checksum(exp_body)
    exp_path = tmp_path / "explain.json"
    exp_path.write_text(json.dumps(exp_body), encoding="utf-8")
    monkeypatch.setenv("M32R_REPLAY_EXPLANATION_PACKET", str(exp_path))

    replayed_exp, exp_meta = fetch_explanation(ctx, rd_result=rd, project=project)
    assert replayed_exp is not None
    assert exp_meta["explanation_call_id"] == "call-explain-1"
    assert exp_meta["live_calls"] == 0


def test_render_saved_reflects_m32r_business_outcome_without_changing_m30():
    now = datetime(2026, 9, 11, 10, 15, tzinfo=timezone.utc)
    base_saved = {
        "report_id": "rep_1",
        "committed_at": now,
        "result": {
            "report": {
                "attemptId": 100,
                "cutoff": now.isoformat(),
                "stopReason": "complete",
                "facts": [],
                "hypotheses": [],
                "limitations": [],
                "nextCheck": None,
            },
            "claims": [],
            "decisions": [],
            "business": {
                "facts": [],
                "hypotheses": [],
                "omissions": [],
                "gaps": ["missing_readback"],
                "coverage": "complete",
                "fallback": False,
                "reason": None,
                "next_check": ["补查独立查询读回。"],
                "outcome": "EVIDENCE_GAP",
            },
        },
    }
    row = {"job": "inv_1", "revision": 1, "launch_id": 10, "failed_item_id": 100}

    m32r_proj = Project(
        project="lab-m32r",
        rp_project="rp_m32r",
        binding_id="bind-m32r-1",
        instance="rp_local",
        origin="http://127.0.0.1:18081",
        reader_id="m32rreader",
        credential_ref="M32R_READER_TOKEN",
        environment="m32r",
        log_profile="A",
        lab_mode="replay_service",
        m32r_arm="R-D",
    )
    m30_proj = Project(
        project="prod-m30",
        rp_project="rp_m30",
        binding_id="bind-m30-1",
        instance="rp_local",
        origin="http://127.0.0.1:18081",
        reader_id="m30reader",
        credential_ref="M30_READER_TOKEN",
        environment="staging",
    )

    rep_m32r = render_saved(row, m32r_proj, base_saved)
    rep_m30 = render_saved(row, m30_proj, base_saved)
    assert rep_m32r.outcome == "EVIDENCE_GAP"
    assert rep_m30.outcome == "COMPLETE"
