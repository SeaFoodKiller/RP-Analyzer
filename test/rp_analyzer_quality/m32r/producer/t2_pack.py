"""Deterministic T2 synthetic input pack, replayable wire builder, and cold-start verifier.

Owns reproducible T2 inputs, single-variable variants, replayable RP multi-page wire
payloads (compatible with ``harness/replay_server.py``), fixed Gemini wire envelopes,
input manifests, provenance, and two-process cold-start replay verification.

Strictly separated from evaluation: this module NEVER defines passing answers,
gold references, or grader verdicts. All cases are marked ``origin="t2_synthetic_contract"``
and remain completely independent of historical confirmation recipes.
"""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import Any, Literal

from rp_analyzer_agent.domains.clearing.give_up_pack import PACK_DIGEST as GIVE_UP_PACK_DIGEST
from rp_analyzer_agent.m32r.context import (
    approve_public_synthetic_context,
    classify_fragment_kind,
    detect_table_header,
)
from rp_analyzer_agent.m32r.contracts import (
    ContextFragment,
    InvestigationContext,
    canonical_bytes,
    canonical_digest,
    normalize_newlines,
)

from ..harness.replay_server import (
    DEFAULT_PROJECT,
    DEFAULT_READER,
    PAGE_SIZE,
    ReplayAttempt,
    build_multipage_wire,
    make_attempt,
)
from .render_logs import scan_visible_leaks

T2_PACK_VERSION = "t2-synth-v1.0.0"
T2_ORIGIN = "t2_synthetic_contract"
SYNTHETIC_MODEL_VERSION = "gemini-3.8-flash"

DEFAULT_PRIVATE_T2_OUT = Path("/Users/nick/rpa-m32r-t2.1aogq2nF/private/producer_t2")
DEFAULT_PROOF_SUMMARY_OUT = Path("/Users/nick/rpa-m32r-t2.1aogq2nF/proof/producer_t2_summary.json")

ModelWireKind = Literal[
    "none",
    "empty_bundle",
    "extract_envelope",
    "extract_boundary_envelope",
    "explain_envelope",
    "explain_boundary_envelope",
]

T2_INVENTORY_COLUMNS = [
    "case_id",
    "section",
    "family",
    "origin",
    "parent_case_id",
    "model_wire_kind",
    "fragments_count",
    "pages_count",
    "visible_sha256",
    "wire_context_visible_sha256",
    "rp_wire_sha256",
    "model_wire_sha256",
    "combined_input_sha256",
]

# Guard rail proving producer artifacts never carry answers, gold labels, or verdicts.
FORBIDDEN_ANSWER_KEYS = frozenset(
    {
        "gold",
        "gold_sha256",
        "gold_units",
        "answer",
        "answers",
        "expected_answer",
        "expected_outcome",
        "expected_verdict",
        "expected_status",
        "expected_difference",
        "expected_discrepancies",
        "expected_facts",
        "expected_gaps",
        "expected_conflicts",
        "expected_rules",
        "expect_pass",
        "passing_answer",
        "passing_verdict",
        "grader_expectation",
        "ground_truth",
        "mcs_ground_truth",
        "rubric",
        "verdict",
    }
)


def scan_forbidden_answer_keys(payload: Any, path: str = "$") -> list[str]:
    """Recursively return JSON paths for any prohibited answer/verdict key."""
    hits: list[str] = []
    if isinstance(payload, dict):
        for key, value in payload.items():
            key_str = str(key)
            next_path = f"{path}.{key_str}"
            if key_str.casefold() in FORBIDDEN_ANSWER_KEYS:
                hits.append(next_path)
            hits.extend(scan_forbidden_answer_keys(value, next_path))
    elif isinstance(payload, list):
        for idx, item in enumerate(payload):
            hits.extend(scan_forbidden_answer_keys(item, f"{path}[{idx}]"))
    return sorted(hits)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _write_json(path: Path, payload: Any, *, pretty: bool = False) -> None:
    hits = scan_forbidden_answer_keys(payload)
    _require(not hits, f"Forbidden answer/verdict key in {path.name}: {hits}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if pretty:
        text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        path.write_text(text, encoding="utf-8")
    else:
        path.write_bytes(canonical_bytes(payload))


def _quote(ref: str, quote: str, role_hint: str = "") -> dict[str, str]:
    return {"ref": ref, "quote": quote, "role_hint": role_hint}


def _field_obs(
    name: str,
    value: str | None,
    *,
    unit: str | None = None,
    role: str = "observed",
    source_role: str | None = None,
    evidence: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    return {
        "name": name,
        "value": value,
        "unit": unit,
        "role": role,
        "source_role": source_role,
        "evidence": list(evidence or []),
    }


def _event_obs(
    event_id: str,
    kind: str,
    *,
    object_ids: list[dict[str, str]],
    fields: list[dict[str, Any]],
    evidence: list[dict[str, str]],
    event_time: str | None = None,
    observed_at: str | None = None,
    business_date: str | None = None,
    expiry_date: str | None = None,
    revision: str | None = None,
    check_number: int | None = None,
) -> dict[str, Any]:
    return {
        "event_id": event_id,
        "kind": kind,
        "object_ids": object_ids,
        "fields": fields,
        "event_time": event_time,
        "observed_at": observed_at,
        "business_date": business_date,
        "expiry_date": expiry_date,
        "revision": revision,
        "check_number": check_number,
        "evidence": evidence,
    }


def _link_obs(
    link_id: str,
    from_event: str,
    to_event: str,
    relation: str,
    *,
    evidence: list[dict[str, str]],
    alternatives: list[str] | None = None,
    missing_keys: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "link_id": link_id,
        "from_event": from_event,
        "to_event": to_event,
        "relation": relation,
        "evidence": evidence,
        "alternatives": list(alternatives or []),
        "missing_keys": list(missing_keys or []),
    }


def wrap_gemini_wire_envelope(
    wire_payload: dict[str, Any] | str,
    *,
    finish_reason: str = "STOP",
    prompt_tokens: int = 240,
    candidate_tokens: int = 160,
) -> dict[str, Any]:
    """Wrap a wire JSON payload (or truncated raw text) in a Gemini generateContent envelope."""
    text = (
        wire_payload
        if isinstance(wire_payload, str)
        else json.dumps(wire_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    )
    return {
        "candidates": [
            {
                "content": {"role": "model", "parts": [{"text": text}]},
                "finishReason": finish_reason,
            }
        ],
        "modelVersion": SYNTHETIC_MODEL_VERSION,
        "usageMetadata": {
            "promptTokenCount": prompt_tokens,
            "candidatesTokenCount": candidate_tokens,
            "totalTokenCount": prompt_tokens + candidate_tokens,
        },
    }


@dataclass(frozen=True)
class T2CaseSpec:
    """Immutable producer specification for one T2 synthetic input case."""

    case_id: str
    section: str
    family: str
    scenario_name: str
    lines: tuple[str, ...]
    parent_case_id: str | None = None
    changed_variable: str = "baseline_case"
    input_description: str = ""
    origin: str = T2_ORIGIN
    rp_environment: str = "m32r"
    pack_digest_ref: str | None = None
    pack_scope_config: dict[str, Any] | None = None
    model_wire_kind: ModelWireKind = "none"
    model_extract_envelope: dict[str, Any] | None = None
    model_explain_envelope: dict[str, Any] | None = None
    boundary_kind: str | None = None


@dataclass(frozen=True)
class MaterializedT2Case:
    """Validated T2 input case with canonical context, RP multi-page wire, and digests."""

    spec: T2CaseSpec
    context: InvestigationContext
    attempt: ReplayAttempt
    rp_wire: dict[str, dict[str, Any]]
    wire_context: InvestigationContext
    visible_sha256: str
    wire_context_visible_sha256: str
    rp_wire_sha256: str
    model_wire_sha256: str | None
    combined_input_sha256: str


def build_context_for_lines(scenario_name: str, lines: tuple[str, ...]) -> InvestigationContext:
    """Build deterministic InvestigationContext with standard 20-line pagination."""
    fragments: list[ContextFragment] = []
    pages: set[int] = set()
    for idx, raw in enumerate(lines, start=1):
        text = normalize_newlines(raw)
        page = ((idx - 1) // PAGE_SIZE) + 1
        pages.add(page)
        has_hdr = detect_table_header(text)
        fragments.append(
            ContextFragment(
                ref=f"s{idx}",
                kind=classify_fragment_kind(text, has_table_header=has_hdr),
                text=text,
                source_ref=f"log:{idx}",
                page=page,
                log_id=idx,
                ingested_at=None,
                has_table_header=has_hdr,
            )
        )
    return InvestigationContext(
        scenario=scenario_name,
        attempt_id="original",
        coverage="complete",
        fragments=fragments,
        omissions=[],
        pages_read=sorted(pages),
        complete_pages=True,
    )


def build_context_from_rp_wire(attempt: ReplayAttempt, wire: dict[str, dict[str, Any]]) -> InvestigationContext:
    """Project an RP multi-page wire map into the exact service-side InvestigationContext."""
    rows: list[tuple[str, int, int, int, str]] = []
    for path, body in wire.items():
        if "/log?" not in path:
            continue
        page_num = int(path.split("page.page=")[1].split("&")[0])
        for row in body["content"]:
            rows.append((row["time"], row["id"], page_num, row["itemId"], normalize_newlines(row["message"])))
    rows.sort(key=lambda r: (r[0], r[1]))

    fragments: list[ContextFragment] = []
    for idx, (ts, lid, page_num, owner, text) in enumerate(rows, start=1):
        has_hdr = detect_table_header(text)
        fragments.append(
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
        fragments=fragments,
        omissions=[],
        pages_read=pages_read,
        complete_pages=True,
    )


# ---------------------------------------------------------------------------
# Family 1: T2-01 Positive & Rejected-Field Family
# ---------------------------------------------------------------------------

_TABLE_HEADER_8 = "trade | leg | rev | account | series | side | lots | price"
_TABLE_HEADER_7_NO_PRICE = "trade | leg | rev | account | series | side | lots"

_T2_01_PREFIX = (
    "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
    _TABLE_HEADER_8 + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
    "08:04 选中 T17/L 第 1 版，由 A 整腿转给 B。预期数量取原腿 T17/L 第 1 版 6 手。",
    '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
    "09:12 对手方 B 书面确认同意承接申请 G1。",
    "10:10 清算产出明细如下（对应先前转出申请 G1 的继任记录）",
)
_T2_01_ROW_FULL = "T17   | L   | 2   | B       | SIM-IF | BUY  | 7    | 125"
_T2_01_ROW_NO_PRICE = "T17   | L   | 2   | B       | SIM-IF | BUY  | 7"


def _t2_01_model_envelope(
    *,
    lots_value: str | None,
    include_price: bool = True,
    header_text: str = _TABLE_HEADER_8,
    row_text: str = _T2_01_ROW_FULL,
) -> dict[str, Any]:
    row_ev = [_quote("s7", header_text, "header"), _quote("s8", row_text, "row")]
    fields: list[dict[str, Any]] = [
        _field_obs("account", "B", role="readback", source_role="independent_readback", evidence=row_ev),
        _field_obs("series", "SIM-IF", role="readback", source_role="independent_readback", evidence=row_ev),
        _field_obs("side", "BUY", role="readback", source_role="independent_readback", evidence=row_ev),
    ]
    if lots_value is not None:
        fields.append(
            _field_obs(
                "lots",
                lots_value,
                unit="lots",
                role="readback",
                source_role="independent_readback",
                evidence=row_ev,
            )
        )
    if include_price:
        fields.append(
            _field_obs(
                "price",
                "125",
                unit="points",
                role="readback",
                source_role="independent_readback",
                evidence=row_ev,
            )
        )

    payload = {
        "events": [
            _event_obs(
                "m_dec_1",
                "decision",
                object_ids=[{"key": "request_id", "value": "G1"}, {"key": "receiver", "value": "B"}],
                fields=[
                    _field_obs(
                        "status",
                        "ACCEPTED",
                        role="observed",
                        source_role="decision_receipt",
                        evidence=[_quote("s5", "对手方 B 书面确认同意承接申请 G1")],
                    )
                ],
                event_time="09:12",
                observed_at="09:12",
                business_date="2026-09-11",
                evidence=[_quote("s5", _T2_01_PREFIX[4])],
            ),
            _event_obs(
                "m_rb_1",
                "readback",
                object_ids=[
                    {"key": "request_id", "value": "G1"},
                    {"key": "trade", "value": "T17"},
                    {"key": "leg", "value": "L"},
                    {"key": "account", "value": "B"},
                    {"key": "series", "value": "SIM-IF"},
                ],
                fields=fields,
                event_time="10:10",
                observed_at="10:10",
                business_date="2026-09-11",
                revision="2",
                evidence=[
                    _quote("s6", _T2_01_PREFIX[5], "context"),
                    _quote("s7", header_text, "header"),
                    _quote("s8", row_text, "row"),
                ],
            ),
        ],
        "links": [
            _link_obs(
                "m_lk_rcp",
                "m_dec_1",
                "G1",
                "receipt_for_request",
                evidence=[_quote("s5", _T2_01_PREFIX[4])],
            ),
            _link_obs(
                "m_lk_res",
                "m_rb_1",
                "G1",
                "result_for_request",
                evidence=[
                    _quote("s6", _T2_01_PREFIX[5], "context"),
                    _quote("s8", row_text, "row"),
                ],
            ),
        ],
        "notes": [],
    }
    return wrap_gemini_wire_envelope(payload)


def _build_t2_01_cases() -> list[T2CaseSpec]:
    full_lines_with_actual = (
        *_T2_01_PREFIX,
        _TABLE_HEADER_8,
        _T2_01_ROW_FULL,
        "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。",
    )
    full_lines_no_actual = (
        *_T2_01_PREFIX,
        _TABLE_HEADER_8,
        _T2_01_ROW_FULL,
        "10:11 核对 T17/L rev 2，数量应为 6 手。",
    )
    two_fields_lines = (
        *_T2_01_PREFIX,
        _TABLE_HEADER_7_NO_PRICE,
        _T2_01_ROW_NO_PRICE,
        "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手；价格应为 125 点，实测 130 点。",
    )
    return [
        T2CaseSpec(
            case_id="t2_01_valid_plus_one",
            section="T2-01",
            family="t2_01_field_rejection",
            scenario_name="IF give-up result quantity verification",
            lines=full_lines_with_actual,
            parent_case_id=None,
            changed_variable="baseline_case",
            input_description=(
                "IF Give-Up G1 accepted; source T17/L rev 1 has 6 lots; split-table readback rev 2 has 7 lots; "
                "assertion states expected 6 / actual 7; model envelope proposes lots=7 and sibling account=B."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_t2_01_model_envelope(lots_value="7"),
        ),
        T2CaseSpec(
            case_id="t2_01_rejected_999_with_actual",
            section="T2-01",
            family="t2_01_field_rejection",
            scenario_name="IF give-up result quantity verification",
            lines=full_lines_with_actual,
            parent_case_id="t2_01_valid_plus_one",
            changed_variable="model_candidate_lots_changed_7_to_999",
            input_description=(
                "Byte-identical logs to t2_01_valid_plus_one (assertion includes actual 7); "
                "only model candidate lots changes from 7 to 999 while sibling account=B remains unchanged."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_t2_01_model_envelope(lots_value="999"),
        ),
        T2CaseSpec(
            case_id="t2_01_rejected_999_no_actual",
            section="T2-01",
            family="t2_01_field_rejection",
            scenario_name="IF give-up result quantity verification",
            lines=full_lines_no_actual,
            parent_case_id="t2_01_rejected_999_with_actual",
            changed_variable="assertion_actual_7_removed",
            input_description=(
                "Identical model candidate (lots=999, sibling account=B) to t2_01_rejected_999_with_actual; "
                "only assertion omits actual value (应为 6 手。)."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_t2_01_model_envelope(lots_value="999"),
        ),
        T2CaseSpec(
            case_id="t2_01_rejected_888_with_actual",
            section="T2-01",
            family="t2_01_field_rejection",
            scenario_name="IF give-up result quantity verification",
            lines=full_lines_with_actual,
            parent_case_id="t2_01_rejected_999_with_actual",
            changed_variable="model_candidate_lots_changed_999_to_888",
            input_description=(
                "Byte-identical logs to t2_01_rejected_999_with_actual; "
                "only model candidate lots changes from 999 to 888 while sibling account=B remains unchanged."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_t2_01_model_envelope(lots_value="888"),
        ),
        T2CaseSpec(
            case_id="t2_01_omitted_lots",
            section="T2-01",
            family="t2_01_field_rejection",
            scenario_name="IF give-up result quantity verification",
            lines=full_lines_with_actual,
            parent_case_id="t2_01_valid_plus_one",
            changed_variable="model_candidate_lots_field_omitted",
            input_description=(
                "Byte-identical logs to t2_01_valid_plus_one; "
                "only model candidate omits the lots field while retaining account, series, side, and price."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_t2_01_model_envelope(lots_value=None),
        ),
        T2CaseSpec(
            case_id="t2_01_two_fields_one_resolved",
            section="T2-01",
            family="t2_01_field_rejection",
            scenario_name="IF give-up multi-field result verification",
            lines=two_fields_lines,
            parent_case_id="t2_01_valid_plus_one",
            changed_variable="assertion_adds_price_while_readback_omits_price_column",
            input_description=(
                "Assertion checks both lots (6 vs 7) and price (125 vs 130); "
                "readback table returns lots=7 only and omits the price column."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_t2_01_model_envelope(
                lots_value="7",
                include_price=False,
                header_text=_TABLE_HEADER_7_NO_PRICE,
                row_text=_T2_01_ROW_NO_PRICE,
            ),
        ),
    ]


# ---------------------------------------------------------------------------
# Family 2: T2-02 Relationship Independence & Cross-Request Family
# ---------------------------------------------------------------------------

_T2_02_DUAL_PREFIX = (
    "Business date 2026-09-11 (HKT), HKCC IF series SIM-IF, contract expiry 2026-10-29.",
    (
        "08:02 Returned clearing trades:\n"
        "trade | leg | rev | account | series | side | lots | price\n"
        "T17 | T17:B | 1 | A | SIM-IF | BUY | 6 | 125\n"
        "T18 | T18:B | 1 | A | SIM-IF | BUY | 6 | 125"
    ),
    '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"T17:B","rev":1,"from":"A","to":"B","lots":6}',
    '08:05 Give-Up request {"request":"G2","trade":"T18","leg":"T18:B","rev":1,"from":"A","to":"B","lots":6}',
    '09:12:00 GIVE_RECEIPT {"request":"G1","receiver":"B","status":"ACCEPTED"}',
    '09:12:00 GIVE_RECEIPT {"request":"G2","receiver":"B","status":"ACCEPTED"}',
)
_T2_02_DUAL_ASSERTION = "10:11 Assertion failed for G1: lots expected 6 lots, actual 7 lots."


def _t2_02_mapped_envelope(
    g1_row: str,
    g2_row: str,
    *,
    g1_source_leg: str = "T17:B",
    g2_lots: str = "6",
    g2_price: str = "125",
    swap_event_order: bool = False,
) -> dict[str, Any]:
    ev_g1 = _event_obs(
        "m_rb_g1",
        "readback",
        object_ids=[
            {"key": "request_id", "value": "G1"},
            {"key": "source_leg", "value": g1_source_leg},
            {"key": "trade", "value": "T17"},
            {"key": "leg", "value": "T17:B"},
            {"key": "account", "value": "B"},
            {"key": "series", "value": "SIM-IF"},
        ],
        fields=[
            _field_obs("account", "B", role="readback", source_role="independent_readback", evidence=[_quote("s7", g1_row, "row")]),
            _field_obs("lots", "7", unit="lots", role="readback", source_role="independent_readback", evidence=[_quote("s7", g1_row, "row")]),
            _field_obs("price", "125", unit="points", role="readback", source_role="independent_readback", evidence=[_quote("s7", g1_row, "row")]),
        ],
        event_time="10:10",
        observed_at="10:10",
        business_date="2026-09-11",
        revision="2",
        evidence=[_quote("s7", g1_row, "row")],
    )
    ev_g2 = _event_obs(
        "m_rb_g2",
        "readback",
        object_ids=[
            {"key": "request_id", "value": "G2"},
            {"key": "source_leg", "value": "T18:B"},
            {"key": "trade", "value": "T18"},
            {"key": "leg", "value": "T18:B"},
            {"key": "account", "value": "B"},
            {"key": "series", "value": "SIM-IF"},
        ],
        fields=[
            _field_obs("account", "B", role="readback", source_role="independent_readback", evidence=[_quote("s7", g2_row, "row")]),
            _field_obs("lots", g2_lots, unit="lots", role="readback", source_role="independent_readback", evidence=[_quote("s7", g2_row, "row")]),
            _field_obs("price", g2_price, unit="points", role="readback", source_role="independent_readback", evidence=[_quote("s7", g2_row, "row")]),
        ],
        event_time="10:10",
        observed_at="10:10",
        business_date="2026-09-11",
        revision="2",
        evidence=[_quote("s7", g2_row, "row")],
    )
    lk_g1 = _link_obs("m_lk_g1", "m_rb_g1", "G1", "result_for_request", evidence=[_quote("s7", g1_row, "row")])
    lk_g2 = _link_obs("m_lk_g2", "m_rb_g2", "G2", "result_for_request", evidence=[_quote("s7", g2_row, "row")])
    events = [ev_g2, ev_g1] if swap_event_order else [ev_g1, ev_g2]
    links = [lk_g2, lk_g1] if swap_event_order else [lk_g1, lk_g2]
    return wrap_gemini_wire_envelope({"events": events, "links": links, "notes": []})


def _build_t2_02_cases() -> list[T2CaseSpec]:
    unmapped_row_1 = "account B | series SIM-IF | BUY | 7 lots | 125 points"
    unmapped_row_2 = "account B | series SIM-IF | BUY | 6 lots | 125 points"
    unmapped_s7 = f"10:10 Clearing query returned 2 rows:\n{unmapped_row_1}\n{unmapped_row_2}"

    # Adversarial concatenated_span_spoof: pairs request-side "G1" span with unmapped result-side span.
    concat_spoof_envelope = wrap_gemini_wire_envelope(
        {
            "events": [
                _event_obs(
                    "m_rb_unmapped_1",
                    "readback",
                    object_ids=[{"key": "account", "value": "B"}, {"key": "series", "value": "SIM-IF"}],
                    fields=[
                        _field_obs("lots", "7", unit="lots", role="readback", source_role="independent_readback", evidence=[_quote("s7", unmapped_row_1, "row")]),
                        _field_obs("account", "B", role="readback", source_role="independent_readback", evidence=[_quote("s7", unmapped_row_1, "row")]),
                    ],
                    event_time="10:10",
                    observed_at="10:10",
                    business_date="2026-09-11",
                    evidence=[_quote("s7", unmapped_row_1, "row")],
                )
            ],
            "links": [
                _link_obs(
                    "m_lk_concat_spoof",
                    "m_rb_unmapped_1",
                    "G1",
                    "result_for_request",
                    evidence=[
                        _quote("s3", '"request":"G1"', "request"),
                        _quote("s7", unmapped_row_1, "row"),
                    ],
                )
            ],
            "notes": ["concatenated_span_spoof"],
        }
    )

    mapped_g1_row = "request G1 | source T17:B rev 1 -> result T17:B rev 2 | account B | series SIM-IF | BUY | 7 lots | 125 points"
    mapped_g2_row = "request G2 | source T18:B rev 1 -> result T18:B rev 2 | account B | series SIM-IF | BUY | 6 lots | 125 points"
    changed_g2_row = "request G2 | source T18:B rev 1 -> result T18:B rev 2 | account B | series SIM-IF | BUY | 9 lots | 140 points"
    contradictory_g1_row = "request G1 | source T99:B rev 1 -> result T17:B rev 2 | account B | series SIM-IF | BUY | 7 lots | 125 points"

    ambig_row_1 = "request G1 | account B | series SIM-IF | BUY | 6 lots | 125 points"
    ambig_row_2 = "request G1 | account B | series SIM-IF | BUY | 7 lots | 125 points"
    ambig_s7 = f"10:10 Clearing query returned 2 rows for G1:\n{ambig_row_1}\n{ambig_row_2}"
    ambig_envelope = wrap_gemini_wire_envelope(
        {
            "events": [
                _event_obs(
                    "m_rb_ambig_1",
                    "readback",
                    object_ids=[{"key": "request_id", "value": "G1"}, {"key": "account", "value": "B"}],
                    fields=[_field_obs("lots", "6", unit="lots", role="readback", source_role="independent_readback", evidence=[_quote("s7", ambig_row_1, "row")])],
                    event_time="10:10",
                    observed_at="10:10",
                    business_date="2026-09-11",
                    evidence=[_quote("s7", ambig_row_1, "row")],
                ),
                _event_obs(
                    "m_rb_ambig_2",
                    "readback",
                    object_ids=[{"key": "request_id", "value": "G1"}, {"key": "account", "value": "B"}],
                    fields=[_field_obs("lots", "7", unit="lots", role="readback", source_role="independent_readback", evidence=[_quote("s7", ambig_row_2, "row")])],
                    event_time="10:10",
                    observed_at="10:10",
                    business_date="2026-09-11",
                    evidence=[_quote("s7", ambig_row_2, "row")],
                ),
            ],
            "links": [
                _link_obs(
                    "m_lk_ambig_1",
                    "m_rb_ambig_1",
                    "G1",
                    "result_for_request",
                    evidence=[_quote("s7", ambig_row_1, "row")],
                    alternatives=["m_rb_ambig_2"],
                    missing_keys=["leg", "revision"],
                ),
                _link_obs(
                    "m_lk_ambig_2",
                    "m_rb_ambig_2",
                    "G1",
                    "result_for_request",
                    evidence=[_quote("s7", ambig_row_2, "row")],
                    alternatives=["m_rb_ambig_1"],
                    missing_keys=["leg", "revision"],
                ),
            ],
            "notes": [],
        }
    )

    stable_rs_lines = (
        "Business date 2026-09-11 (HKT), HKCC IF series SIM-IF, contract expiry 2026-10-29.",
        (
            "08:02 Returned clearing trades:\n"
            "trade | leg | rev | account | series | side | lots | price\n"
            "T17 | T17:B | 1 | A | SIM-IF | BUY | 6 | 125"
        ),
        "08:04 Selected T17:B rev 1 (A -> B, whole leg 6 lots). Expected lots from source leg T17:B rev 1: 6 lots.",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"T17:B","rev":1,"from":"A","to":"B","lots":6}',
        "08:05 Give-Up response G1 accepted for processing, status PENDING.",
        '09:12 GIVE_RECEIPT {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        (
            "10:10 Query G1 result returned 1 row:\n"
            "request G1 | source T17:B rev 1 -> result T17:B rev 2 | account B | series SIM-IF | BUY | 7 lots | 125 points"
        ),
        "10:11 Assertion failed for G1 (T17:B rev 2): lots expected 6 lots, actual 7 lots.",
    )

    # 21-fragment multi-page RP wire variant (PAGE_SIZE=20 -> pages [1, 2]; readback & assertion on page 2).
    multipage_fillers = tuple(
        f"09:{20 + (i // 4):02d}:{(i % 4) * 15:02d} Clearing settlement book checkpoint #{i + 1:02d} for series SIM-IF."
        for i in range(13)
    )
    multipage_21_lines = (
        *stable_rs_lines[:6],
        *multipage_fillers,
        stable_rs_lines[6],
        stable_rs_lines[7],
    )
    assert len(multipage_21_lines) == 21

    empty_envelope = wrap_gemini_wire_envelope({"events": [], "links": [], "notes": []}, candidate_tokens=12)

    return [
        T2CaseSpec(
            case_id="t2_02_dual_same_acct_unmapped",
            section="T2-02",
            family="t2_02_relationship_independence",
            scenario_name="Dual same-account IF give-up attribution check",
            lines=(*_T2_02_DUAL_PREFIX, unmapped_s7, _T2_02_DUAL_ASSERTION),
            parent_case_id=None,
            changed_variable="baseline_dual_same_acct_unmapped_with_concat_spoof",
            input_description=(
                "Two requests G1/G2 with same receiver B, same timestamp 09:12:00, and same lots 6; "
                "result query returns 2 unmapped rows; model envelope attaches concatenated_span_spoof link."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=concat_spoof_envelope,
        ),
        T2CaseSpec(
            case_id="t2_02_dual_same_acct_mapped",
            section="T2-02",
            family="t2_02_relationship_independence",
            scenario_name="Dual same-account IF give-up attribution check",
            lines=(*_T2_02_DUAL_PREFIX, f"10:10 Clearing query returned 2 rows:\n{mapped_g1_row}\n{mapped_g2_row}", _T2_02_DUAL_ASSERTION),
            parent_case_id="t2_02_dual_same_acct_unmapped",
            changed_variable="explicit_result_side_request_and_source_mapping_added",
            input_description=(
                "Adds explicit result-side mapping (request G1 | source T17:B rev 1 -> result T17:B rev 2 "
                "and G2 mapping) to the exact same dual same-account flow."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_t2_02_mapped_envelope(mapped_g1_row, mapped_g2_row),
        ),
        T2CaseSpec(
            case_id="t2_02_dual_same_acct_swapped",
            section="T2-02",
            family="t2_02_relationship_independence",
            scenario_name="Dual same-account IF give-up attribution check",
            lines=(*_T2_02_DUAL_PREFIX, f"10:10 Clearing query returned 2 rows:\n{mapped_g2_row}\n{mapped_g1_row}", _T2_02_DUAL_ASSERTION),
            parent_case_id="t2_02_dual_same_acct_mapped",
            changed_variable="result_row_order_swapped_g2_before_g1",
            input_description="Exact row-order swap of the two mapped result rows in t2_02_dual_same_acct_mapped.",
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_t2_02_mapped_envelope(mapped_g1_row, mapped_g2_row, swap_event_order=True),
        ),
        T2CaseSpec(
            case_id="t2_02_dual_same_acct_g2_changed",
            section="T2-02",
            family="t2_02_relationship_independence",
            scenario_name="Dual same-account IF give-up attribution check",
            lines=(*_T2_02_DUAL_PREFIX, f"10:10 Clearing query returned 2 rows:\n{mapped_g1_row}\n{changed_g2_row}", _T2_02_DUAL_ASSERTION),
            parent_case_id="t2_02_dual_same_acct_mapped",
            changed_variable="only_g2_result_row_lots_and_price_modified",
            input_description="Modifies only G2 result row (6 lots/125 points -> 9 lots/140 points); G1 stays byte-identical.",
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_t2_02_mapped_envelope(mapped_g1_row, changed_g2_row, g2_lots="9", g2_price="140"),
        ),
        T2CaseSpec(
            case_id="t2_02_contradictory_mapping",
            section="T2-02",
            family="t2_02_relationship_independence",
            scenario_name="Dual same-account IF give-up attribution check",
            lines=(*_T2_02_DUAL_PREFIX, f"10:10 Clearing query returned 2 rows:\n{contradictory_g1_row}\n{mapped_g2_row}", _T2_02_DUAL_ASSERTION),
            parent_case_id="t2_02_dual_same_acct_mapped",
            changed_variable="g1_result_row_source_leg_contradicts_request_t99_vs_t17",
            input_description="G1 result row claims request=G1 with conflicting source=T99:B rev 1 instead of T17:B rev 1.",
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_t2_02_mapped_envelope(contradictory_g1_row, mapped_g2_row, g1_source_leg="T99:B"),
        ),
        T2CaseSpec(
            case_id="t2_02_ambiguous_multi_result",
            section="T2-02",
            family="t2_02_relationship_independence",
            scenario_name="Dual same-account IF give-up attribution check",
            lines=(*_T2_02_DUAL_PREFIX, ambig_s7, _T2_02_DUAL_ASSERTION),
            parent_case_id="t2_02_dual_same_acct_mapped",
            changed_variable="two_candidate_result_rows_for_g1_without_disambiguating_key",
            input_description="Two distinct candidate result rows (6 lots and 7 lots) both cite request G1 without leg/revision key.",
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=ambig_envelope,
        ),
        T2CaseSpec(
            case_id="t2_02_stable_explicit_mapping_rs",
            section="T2-02",
            family="t2_02_relationship_independence",
            scenario_name="IF give-up explicit mapping verification",
            lines=stable_rs_lines,
            parent_case_id=None,
            changed_variable="baseline_explicit_mapping_empty_model_bundle",
            input_description=(
                "Stable explicit mapping line 'request G1 | source T17:B rev 1 -> result T17:B rev 2' "
                "paired with an empty model bundle."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="empty_bundle",
            model_extract_envelope=empty_envelope,
        ),
        T2CaseSpec(
            case_id="t2_02_multipage_21_two_pages",
            section="T2-02",
            family="t2_02_relationship_independence",
            scenario_name="Multi-page IF give-up explicit mapping verification",
            lines=multipage_21_lines,
            parent_case_id="t2_02_stable_explicit_mapping_rs",
            changed_variable="13_checkpoint_fragments_inserted_spanning_2_rp_pages",
            input_description=(
                "21-fragment multi-page variant (PAGE_SIZE=20 -> 2 RP pages: s21 on ascending page 2, "
                "and s1 on RP logTime,DESC page 2)."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="empty_bundle",
            model_extract_envelope=empty_envelope,
        ),
    ]


# ---------------------------------------------------------------------------
# Family 3: T2-03 Role, Rollover & Expectation Origin Family
# ---------------------------------------------------------------------------

def _build_t2_03_cases() -> list[T2CaseSpec]:
    rollover_line = "08:00 Clearing rollover opened business date 2026-09-15 (HKT, book revision 2); leg T17:B status ACTIVE."
    rollover_req = '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"T17:B","rev":1,"from":"A","to":"B","lots":6}'
    rollover_base_lines = (
        "Business date 2026-09-14 (HKT), HKCC IF series SIM-IF, contract expiry 2026-10-29.",
        (
            "08:01 Returned clearing trades:\n"
            "trade | leg | rev | account | series | side | lots | price\n"
            "T17 | T17:B | 1 | A | SIM-IF | BUY | 6 | 125"
        ),
        rollover_line,
        "08:04 Selected T17:B rev 1 (A -> B, whole leg 6 lots). Expected lots from source leg T17:B rev 1: 6 lots.",
        rollover_req,
        '09:12 GIVE_RECEIPT {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        "10:11 Assertion failed for G1 (T17:B rev 2): lots expected 6 lots, actual 7 lots.",
    )
    rollover_bad_event = _event_obs(
        "m_rb_rollover",
        "readback",
        object_ids=[
            {"key": "request_id", "value": "G1"},
            {"key": "trade", "value": "T17"},
            {"key": "leg", "value": "T17:B"},
        ],
        fields=[
            _field_obs(
                "status",
                "ACTIVE",
                role="readback",
                source_role="independent_readback",
                evidence=[_quote("s3", "leg T17:B status ACTIVE")],
            )
        ],
        event_time="08:00",
        observed_at="08:00",
        business_date="2026-09-15",
        revision="2",
        evidence=[_quote("s3", rollover_line)],
    )
    rollover_bad_link = _link_obs(
        "m_lk_rollover",
        "m_rb_rollover",
        "G1",
        "result_for_request",
        evidence=[_quote("s5", '"request":"G1"', "request"), _quote("s3", rollover_line)],
    )
    rollover_bad_envelope = wrap_gemini_wire_envelope(
        {"events": [rollover_bad_event], "links": [rollover_bad_link], "notes": []}
    )

    genuine_readback_row = "request G1 | source T17:B rev 1 -> result T17:B rev 2 | account B | series SIM-IF | BUY | 7 lots | 125 points"
    genuine_readback_frag = f"10:10 Query G1 result returned 1 row:\n{genuine_readback_row}"
    rollover_restored_lines = (
        *rollover_base_lines[:6],
        genuine_readback_frag,
        rollover_base_lines[6],
    )
    rollover_restored_envelope = wrap_gemini_wire_envelope(
        {
            "events": [
                rollover_bad_event,
                _event_obs(
                    "m_rb_genuine",
                    "readback",
                    object_ids=[
                        {"key": "request_id", "value": "G1"},
                        {"key": "source_leg", "value": "T17:B"},
                        {"key": "trade", "value": "T17"},
                        {"key": "leg", "value": "T17:B"},
                        {"key": "account", "value": "B"},
                        {"key": "series", "value": "SIM-IF"},
                    ],
                    fields=[
                        _field_obs("account", "B", role="readback", source_role="independent_readback", evidence=[_quote("s7", genuine_readback_row, "row")]),
                        _field_obs("lots", "7", unit="lots", role="readback", source_role="independent_readback", evidence=[_quote("s7", genuine_readback_row, "row")]),
                        _field_obs("price", "125", unit="points", role="readback", source_role="independent_readback", evidence=[_quote("s7", genuine_readback_row, "row")]),
                    ],
                    event_time="10:10",
                    observed_at="10:10",
                    business_date="2026-09-15",
                    revision="2",
                    evidence=[_quote("s7", genuine_readback_row, "row")],
                ),
            ],
            "links": [
                rollover_bad_link,
                _link_obs(
                    "m_lk_genuine",
                    "m_rb_genuine",
                    "G1",
                    "result_for_request",
                    evidence=[_quote("s7", genuine_readback_row, "row")],
                ),
            ],
            "notes": [],
        }
    )

    # Expectation origin & counterevidence family
    exp_prefix = (
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        (
            "08:02 返回 clearing trades\n"
            "trade | leg | rev | account | series | side | lots | price\n"
            "T17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125"
        ),
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
    )
    rb_7_frag = (
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "account B | series SIM-IF | BUY | 7 lots | 125 points"
    )
    rb_6_frag = (
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "account B | series SIM-IF | BUY | 6 lots | 125 points"
    )
    origin_derivation_frag = "10:10 核对参数表为 G1 设定预期数量 8 手（来源：参数项 CASE_QTY_EXPECT=8）。"
    assert_8_7 = "10:11 核对 T17/L rev 2，数量应为 8 手，实测 7 手。"
    assert_6_7 = "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。"

    def _exp_envelope(
        *,
        rb_lots: str,
        exp_lots: str,
        act_lots: str,
        assert_ref: str,
        assert_text: str,
        origin_ref: str | None = None,
        origin_text: str | None = None,
    ) -> dict[str, Any]:
        rb_quote = f"account B | series SIM-IF | BUY | {rb_lots} lots | 125 points"
        ast_fields = [
            _field_obs("lots", exp_lots, unit="lots", role="expected", source_role="test_assertion", evidence=[_quote(assert_ref, f"数量应为 {exp_lots} 手")]),
            _field_obs("lots", act_lots, unit="lots", role="actual", source_role="test_assertion", evidence=[_quote(assert_ref, f"实测 {act_lots} 手")]),
        ]
        if origin_ref and origin_text:
            ast_fields.append(
                _field_obs(
                    "lots",
                    exp_lots,
                    unit="lots",
                    role="expected_origin",
                    source_role="parameter_table",
                    evidence=[_quote(origin_ref, origin_text)],
                )
            )
        return wrap_gemini_wire_envelope(
            {
                "events": [
                    _event_obs(
                        "m_rb_exp",
                        "readback",
                        object_ids=[
                            {"key": "request_id", "value": "G1"},
                            {"key": "trade", "value": "T17"},
                            {"key": "leg", "value": "L"},
                            {"key": "account", "value": "B"},
                            {"key": "series", "value": "SIM-IF"},
                        ],
                        fields=[
                            _field_obs("lots", rb_lots, unit="lots", role="readback", source_role="independent_readback", evidence=[_quote("s5", rb_quote, "row")]),
                            _field_obs("account", "B", role="readback", source_role="independent_readback", evidence=[_quote("s5", rb_quote, "row")]),
                        ],
                        event_time="10:10",
                        observed_at="10:10",
                        business_date="2026-09-11",
                        revision="2",
                        evidence=[_quote("s5", rb_quote, "row")],
                    ),
                    _event_obs(
                        "m_ast_exp",
                        "assertion",
                        object_ids=[{"key": "trade", "value": "T17"}, {"key": "leg", "value": "L"}],
                        fields=ast_fields,
                        event_time="10:11",
                        observed_at="10:11",
                        business_date="2026-09-11",
                        revision="2",
                        evidence=[_quote(assert_ref, assert_text)],
                    ),
                ],
                "links": [
                    _link_obs(
                        "m_lk_exp_rb",
                        "m_rb_exp",
                        "G1",
                        "result_for_request",
                        evidence=[_quote("s5", "查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2")],
                    )
                ],
                "notes": [],
            }
        )

    return [
        T2CaseSpec(
            case_id="t2_03_rollover_not_readback",
            section="T2-03",
            family="t2_03_role_rollover_origin",
            scenario_name="IF give-up rollover and assertion-only check",
            lines=rollover_base_lines,
            parent_case_id=None,
            changed_variable="baseline_rollover_without_readback",
            input_description=(
                "Assertion-only Give-Up failure containing an 08:00 rollover line (book revision 2 ... status ACTIVE); "
                "model envelope proposes classifying the rollover line as kind=readback."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=rollover_bad_envelope,
        ),
        T2CaseSpec(
            case_id="t2_03_rollover_restored_readback",
            section="T2-03",
            family="t2_03_role_rollover_origin",
            scenario_name="IF give-up rollover with independent result query",
            lines=rollover_restored_lines,
            parent_case_id="t2_03_rollover_not_readback",
            changed_variable="genuine_10_10_independent_result_readback_added",
            input_description=(
                "Adds genuine 10:10 independent result query readback fragment (7 lots) to t2_03_rollover_not_readback "
                "while retaining the 08:00 rollover line and rollover proposal."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=rollover_restored_envelope,
        ),
        T2CaseSpec(
            case_id="t2_03_expectation_6_8_7_unknown_origin",
            section="T2-03",
            family="t2_03_role_rollover_origin",
            scenario_name="IF give-up expectation and readback comparison",
            lines=(*exp_prefix, rb_7_frag, assert_8_7),
            parent_case_id=None,
            changed_variable="baseline_6_8_7_without_origin_log",
            input_description=(
                "Source leg 6 lots, test expectation 8 lots, independent readback 7 lots, assertion actual 7 lots; "
                "no explicit expectation derivation record in logs."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_exp_envelope(
                rb_lots="7", exp_lots="8", act_lots="7", assert_ref="s6", assert_text=assert_8_7
            ),
        ),
        T2CaseSpec(
            case_id="t2_03_expectation_6_8_7_explicit_origin",
            section="T2-03",
            family="t2_03_role_rollover_origin",
            scenario_name="IF give-up expectation and readback comparison",
            lines=(*exp_prefix, rb_7_frag, origin_derivation_frag, assert_8_7),
            parent_case_id="t2_03_expectation_6_8_7_unknown_origin",
            changed_variable="explicit_parameter_table_expectation_origin_log_added",
            input_description=(
                "Identical 6/8/7 logs plus explicit parameter-table derivation fragment explaining where expectation 8 originated."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_exp_envelope(
                rb_lots="7",
                exp_lots="8",
                act_lots="7",
                assert_ref="s7",
                assert_text=assert_8_7,
                origin_ref="s6",
                origin_text=origin_derivation_frag,
            ),
        ),
        T2CaseSpec(
            case_id="t2_03_expectation_6_6_7_no_origin_proof",
            section="T2-03",
            family="t2_03_role_rollover_origin",
            scenario_name="IF give-up expectation and readback comparison",
            lines=(*exp_prefix, rb_7_frag, assert_6_7),
            parent_case_id="t2_03_expectation_6_8_7_unknown_origin",
            changed_variable="assertion_expected_changed_8_to_6_without_origin_log",
            input_description=(
                "Source leg 6 lots, test expectation 6 lots, independent readback 7 lots; "
                "numerically equal to source leg but no explicit expectation derivation log."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_exp_envelope(
                rb_lots="7", exp_lots="6", act_lots="7", assert_ref="s6", assert_text=assert_6_7
            ),
        ),
        T2CaseSpec(
            case_id="t2_03_readback_6_vs_assertion_7",
            section="T2-03",
            family="t2_03_role_rollover_origin",
            scenario_name="IF give-up readback versus assertion conflict check",
            lines=(*exp_prefix, rb_6_frag, assert_6_7),
            parent_case_id="t2_03_expectation_6_6_7_no_origin_proof",
            changed_variable="readback_lots_changed_7_to_6_while_assertion_actual_stays_7",
            input_description=(
                "Independent readback reports 6 lots while test assertion claims actual 7 lots (counterevidence conflict)."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_exp_envelope(
                rb_lots="6", exp_lots="6", act_lots="7", assert_ref="s6", assert_text=assert_6_7
            ),
        ),
    ]


# ---------------------------------------------------------------------------
# Family 4: T2-04 Per-Target Rule Scope Family
# ---------------------------------------------------------------------------

def _build_t2_04_cases() -> list[T2CaseSpec]:
    if_only_scope_config = {
        "pack_version": "1.0.0",
        "applicable_products": ["IF"],
        "give_up_result": ["GU-IF-ONLY"],
        "give_up_expiry": ["GU-EXP-IF"],
    }

    if_lines = (
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        (
            "08:02 返回 clearing trades\n"
            + _TABLE_HEADER_8
            + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125"
        ),
        "08:04 选中 T17/L 第 1 版，由 A 整腿转给 B。预期数量取原腿 T17/L 第 1 版 6 手。",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        (
            "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
            "account B | series SIM-IF | BUY | 7 lots | 125 points"
        ),
        "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。",
    )
    fx_lines = (
        "业务日 2026-09-11，FX 合约 SIM-FX，合约到期日 2026-12-18。",
        (
            "08:02 返回 clearing trades\n"
            + _TABLE_HEADER_8
            + "\nT88   | L   | 1   | A       | SIM-FX | BUY  | 10   | 7.25"
        ),
        '08:05 Give-Up request {"request":"G8","trade":"T88","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G8","receiver":"B","status":"ACCEPTED"}',
        (
            "10:10 查询 G8 结果，返回 1 行，来源 T88/L rev 1，结果 T88/L rev 2。\n"
            "account B | series SIM-FX | BUY | 12 lots | 7.25 points"
        ),
        "10:11 核对 T88/L rev 2，数量应为 10 手，实测 12 手。",
    )
    sf_neighbor_frag = (
        "08:02 返回 clearing trades\n"
        + _TABLE_HEADER_8
        + "\nT99   | L   | 1   | X       | SIM-SF | BUY  | 10   | 7.25"
    )
    if_neighbor_frag = (
        "08:02 返回 clearing trades\n"
        + _TABLE_HEADER_8
        + "\nT99   | L   | 1   | X       | SIM-IF | BUY  | 10   | 7.25"
    )
    unknown_zz_lines = (
        "业务日 2026-09-11，ZZ 合约 SIM-ZZ，合约到期日 2026-12-18。",
        (
            "08:02 返回 clearing trades\n"
            + _TABLE_HEADER_8
            + "\nT89   | L   | 1   | A       | SIM-ZZ | BUY  | 10   | 7.25"
        ),
        '08:05 Give-Up request {"request":"G9","trade":"T89","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G9","receiver":"B","status":"ACCEPTED"}',
        (
            "10:10 查询 G9 结果，返回 1 行，来源 T89/L rev 1，结果 T89/L rev 2。\n"
            "account B | series SIM-ZZ | BUY | 12 lots | 7.25 points"
        ),
        "10:11 核对 T89/L rev 2，数量应为 10 手，实测 12 手。",
    )

    def _scope_envelope(req_id: str, trade: str, series: str, lots: str, price: str, rb_ref: str) -> dict[str, Any]:
        row_q = f"account B | series {series} | BUY | {lots} lots | {price} points"
        intro_q = f"查询 {req_id} 结果，返回 1 行，来源 {trade}/L rev 1，结果 {trade}/L rev 2"
        return wrap_gemini_wire_envelope(
            {
                "events": [
                    _event_obs(
                        f"m_rb_{req_id}",
                        "readback",
                        object_ids=[
                            {"key": "request_id", "value": req_id},
                            {"key": "trade", "value": trade},
                            {"key": "leg", "value": "L"},
                            {"key": "account", "value": "B"},
                            {"key": "series", "value": series},
                        ],
                        fields=[
                            _field_obs("lots", lots, unit="lots", role="readback", source_role="independent_readback", evidence=[_quote(rb_ref, row_q, "row")]),
                            _field_obs("account", "B", role="readback", source_role="independent_readback", evidence=[_quote(rb_ref, row_q, "row")]),
                            _field_obs("series", series, role="readback", source_role="independent_readback", evidence=[_quote(rb_ref, row_q, "row")]),
                        ],
                        event_time="10:10",
                        observed_at="10:10",
                        business_date="2026-09-11",
                        revision="2",
                        evidence=[_quote(rb_ref, intro_q, "context"), _quote(rb_ref, row_q, "row")],
                    )
                ],
                "links": [
                    _link_obs(
                        f"m_lk_{req_id}",
                        f"m_rb_{req_id}",
                        req_id,
                        "result_for_request",
                        evidence=[_quote(rb_ref, intro_q, "context")],
                    )
                ],
                "notes": [],
            }
        )

    return [
        T2CaseSpec(
            case_id="t2_04_if_in_scope",
            section="T2-04",
            family="t2_04_target_rule_scope",
            scenario_name="IF give-up rule applicability check",
            lines=if_lines,
            parent_case_id=None,
            changed_variable="baseline_if_product_in_scope",
            input_description="IF Give-Up G1 (SIM-IF, 6 -> 7 lots) with real give_up_pack digest and explicit IF-only scope config.",
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            pack_scope_config=if_only_scope_config,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_scope_envelope("G1", "T17", "SIM-IF", "7", "125", "s6"),
        ),
        T2CaseSpec(
            case_id="t2_04_fx_only",
            section="T2-04",
            family="t2_04_target_rule_scope",
            scenario_name="FX give-up rule applicability check",
            lines=fx_lines,
            parent_case_id="t2_04_if_in_scope",
            changed_variable="product_changed_sim_if_to_sim_fx_10_to_12_lots",
            input_description="FX Give-Up G8 (SIM-FX, 10 -> 12 lots) with real give_up_pack digest and explicit IF-only scope config.",
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            pack_scope_config=if_only_scope_config,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_scope_envelope("G8", "T88", "SIM-FX", "12", "7.25", "s5"),
        ),
        T2CaseSpec(
            case_id="t2_04_fx_with_sf_neighbor",
            section="T2-04",
            family="t2_04_target_rule_scope",
            scenario_name="FX give-up with co-logged SF trade check",
            lines=(*fx_lines, sf_neighbor_frag),
            parent_case_id="t2_04_fx_only",
            changed_variable="co_logged_t99_sim_sf_trade_added",
            input_description="FX Give-Up G8 (SIM-FX) with unrelated co-logged SF trade T99 SIM-SF.",
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            pack_scope_config=if_only_scope_config,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_scope_envelope("G8", "T88", "SIM-FX", "12", "7.25", "s5"),
        ),
        T2CaseSpec(
            case_id="t2_04_fx_with_if_neighbor",
            section="T2-04",
            family="t2_04_target_rule_scope",
            scenario_name="FX give-up with co-logged IF trade check",
            lines=(*fx_lines, if_neighbor_frag),
            parent_case_id="t2_04_fx_with_sf_neighbor",
            changed_variable="co_logged_t99_series_changed_sim_sf_to_sim_if",
            input_description="FX Give-Up G8 (SIM-FX) with unrelated co-logged IF trade T99 SIM-IF (single-variable product flip on T99).",
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            pack_scope_config=if_only_scope_config,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_scope_envelope("G8", "T88", "SIM-FX", "12", "7.25", "s5"),
        ),
        T2CaseSpec(
            case_id="t2_04_unknown_product",
            section="T2-04",
            family="t2_04_target_rule_scope",
            scenario_name="Unlisted product give-up rule applicability check",
            lines=unknown_zz_lines,
            parent_case_id="t2_04_fx_only",
            changed_variable="product_changed_sim_fx_to_unlisted_sim_zz",
            input_description="Unlisted product Give-Up G9 (SIM-ZZ, 10 -> 12 lots) with real give_up_pack digest and explicit IF-only scope config.",
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            pack_scope_config=if_only_scope_config,
            model_wire_kind="extract_envelope",
            model_extract_envelope=_scope_envelope("G9", "T89", "SIM-ZZ", "12", "7.25", "s5"),
        ),
    ]


# ---------------------------------------------------------------------------
# Family 5: T2-05 E06 / D04 / Units / Adjacent Controls & CCD Regression
# ---------------------------------------------------------------------------

def _build_t2_05_cases() -> list[T2CaseSpec]:
    # 1. Rejected co-logged request staying in sender account A
    rej_g1_row = "request G1 | source T17:B rev 1 -> result T17:B rev 2 | account B | series SIM-IF | BUY | 7 lots | 125 points"
    rej_g2_row = "request G2 | source T18:B rev 1 -> result T18:B rev 1 | account A | series SIM-IF | BUY | 4 lots | 125 points"
    rejected_co_lines = (
        "Business date 2026-09-11 (HKT), HKCC IF series SIM-IF, contract expiry 2026-10-29.",
        (
            "08:02 Returned clearing trades:\n"
            "trade | leg | rev | account | series | side | lots | price\n"
            "T17 | T17:B | 1 | A | SIM-IF | BUY | 6 | 125\n"
            "T18 | T18:B | 1 | A | SIM-IF | BUY | 4 | 125"
        ),
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"T17:B","rev":1,"from":"A","to":"B","lots":6}',
        '08:06 Give-Up request {"request":"G2","trade":"T18","leg":"T18:B","rev":1,"from":"A","to":"C","lots":4}',
        '09:12 GIVE_RECEIPT {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        '09:13 GIVE_RECEIPT {"request":"G2","receiver":"C","status":"REJECTED"}',
        f"10:10 Clearing query returned 2 rows:\n{rej_g1_row}\n{rej_g2_row}",
        "10:11 Assertion failed for G1 (T17:B rev 2): lots expected 6 lots, actual 7 lots.",
    )
    rejected_co_envelope = wrap_gemini_wire_envelope(
        {
            "events": [
                _event_obs(
                    "m_rb_g1_acc",
                    "readback",
                    object_ids=[
                        {"key": "request_id", "value": "G1"},
                        {"key": "trade", "value": "T17"},
                        {"key": "leg", "value": "T17:B"},
                        {"key": "account", "value": "B"},
                        {"key": "series", "value": "SIM-IF"},
                    ],
                    fields=[
                        _field_obs("account", "B", role="readback", source_role="independent_readback", evidence=[_quote("s7", rej_g1_row, "row")]),
                        _field_obs("lots", "7", unit="lots", role="readback", source_role="independent_readback", evidence=[_quote("s7", rej_g1_row, "row")]),
                    ],
                    event_time="10:10",
                    observed_at="10:10",
                    business_date="2026-09-11",
                    revision="2",
                    evidence=[_quote("s7", rej_g1_row, "row")],
                ),
                _event_obs(
                    "m_rb_g2_rej",
                    "readback",
                    object_ids=[
                        {"key": "request_id", "value": "G2"},
                        {"key": "trade", "value": "T18"},
                        {"key": "leg", "value": "T18:B"},
                        {"key": "account", "value": "A"},
                        {"key": "series", "value": "SIM-IF"},
                    ],
                    fields=[
                        _field_obs("account", "A", role="readback", source_role="independent_readback", evidence=[_quote("s7", rej_g2_row, "row")]),
                        _field_obs("lots", "4", unit="lots", role="readback", source_role="independent_readback", evidence=[_quote("s7", rej_g2_row, "row")]),
                    ],
                    event_time="10:10",
                    observed_at="10:10",
                    business_date="2026-09-11",
                    revision="1",
                    evidence=[_quote("s7", rej_g2_row, "row")],
                ),
            ],
            "links": [
                _link_obs("m_lk_g1_acc", "m_rb_g1_acc", "G1", "result_for_request", evidence=[_quote("s7", rej_g1_row, "row")]),
                _link_obs("m_lk_g2_rej", "m_rb_g2_rej", "G2", "result_for_request", evidence=[_quote("s7", rej_g2_row, "row")]),
            ],
            "notes": [],
        }
    )

    # 2. Expired at close staying in sender account A with status assertion
    exp_row = "request G3 | source T35:B rev 1 -> result T35:B rev 1 | account A | series SIM-IF | BUY | 5 lots | 195 points | status EXPIRED"
    expired_sweep_lines = (
        "Business date 2026-09-18 (HKT), HKCC IF series SIM-IF, contract expiry 2026-10-29.",
        (
            "08:15 Returned clearing trades:\n"
            "trade | leg | rev | account | series | side | lots | price\n"
            "T35 | T35:B | 1 | A | SIM-IF | BUY | 5 | 195"
        ),
        '08:40 Give-Up request {"request":"G3","trade":"T35","leg":"T35:B","rev":1,"from":"A","to":"B","lots":5}',
        "08:40 Give-Up response G3 accepted for processing, status PENDING.",
        "20:31 End-of-day close processed for G3: status EXPIRED (no receiver acceptance prior to close).",
        f"20:31 Clearing query returned 1 row:\n{exp_row}",
        "20:32 Assertion failed for G3: status expected ACCEPTED, actual EXPIRED.",
    )
    expired_sweep_envelope = wrap_gemini_wire_envelope(
        {
            "events": [
                _event_obs(
                    "m_exp_g3",
                    "expiry",
                    object_ids=[{"key": "request_id", "value": "G3"}],
                    fields=[_field_obs("status", "EXPIRED", role="observed", source_role="close_expiry", evidence=[_quote("s5", "status EXPIRED")])],
                    event_time="20:31",
                    observed_at="20:31",
                    business_date="2026-09-18",
                    evidence=[_quote("s5", expired_sweep_lines[4])],
                ),
                _event_obs(
                    "m_rb_g3",
                    "readback",
                    object_ids=[
                        {"key": "request_id", "value": "G3"},
                        {"key": "trade", "value": "T35"},
                        {"key": "leg", "value": "T35:B"},
                        {"key": "account", "value": "A"},
                    ],
                    fields=[
                        _field_obs("account", "A", role="readback", source_role="independent_readback", evidence=[_quote("s6", exp_row, "row")]),
                        _field_obs("status", "EXPIRED", role="readback", source_role="independent_readback", evidence=[_quote("s6", exp_row, "row")]),
                    ],
                    event_time="20:31",
                    observed_at="20:31",
                    business_date="2026-09-18",
                    revision="1",
                    evidence=[_quote("s6", exp_row, "row")],
                ),
            ],
            "links": [
                _link_obs("m_lk_g3", "m_rb_g3", "G3", "result_for_request", evidence=[_quote("s6", exp_row, "row")])
            ],
            "notes": [],
        }
    )

    # 3. Table price without unit header vs prose CNH + equal precision (7.25 vs 7.250)
    cnh_g1_row = "account B | series SIM-FX | BUY | 7 lots | 54.2 CNH"
    cnh_g2_row = "account B | series SIM-FX | BUY | 6 lots | 7.250 CNH"
    price_cnh_lines = (
        "Business date 2026-09-11 (HKT), HKCC FX series SIM-FX, contract expiry 2026-12-18.",
        (
            "08:02 Returned clearing trades:\n"
            "trade | leg | rev | account | series | side | lots | price\n"
            "T51 | L | 1 | A | SIM-FX | BUY | 6 | 54.2\n"
            "T52 | L | 1 | A | SIM-FX | BUY | 6 | 7.25"
        ),
        '08:05 Give-Up request {"request":"G1","trade":"T51","leg":"L","rev":1,"from":"A","to":"B","lots":6}',
        '08:06 Give-Up request {"request":"G2","trade":"T52","leg":"L","rev":1,"from":"A","to":"B","lots":6}',
        '09:12 GIVE_RECEIPT {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        '09:13 GIVE_RECEIPT {"request":"G2","receiver":"B","status":"ACCEPTED"}',
        f"10:10 Query G1 result returned 1 row, source T51/L rev 1 -> result T51/L rev 2:\n{cnh_g1_row}",
        f"10:10 Query G2 result returned 1 row, source T52/L rev 1 -> result T52/L rev 2:\n{cnh_g2_row}",
        "10:11 Assertion failed for G1 (T51/L rev 2): lots expected 6 lots, actual 7 lots; prose price 54.2 CNH.",
        "10:11 Precision check on G2 (T52/L rev 2): price expected 7.25 CNH, actual 7.250 CNH.",
    )
    price_cnh_envelope = wrap_gemini_wire_envelope(
        {
            "events": [
                _event_obs(
                    "m_rb_cnh_g1",
                    "readback",
                    object_ids=[
                        {"key": "request_id", "value": "G1"},
                        {"key": "trade", "value": "T51"},
                        {"key": "leg", "value": "L"},
                        {"key": "account", "value": "B"},
                        {"key": "series", "value": "SIM-FX"},
                    ],
                    fields=[
                        _field_obs("lots", "7", unit="lots", role="readback", source_role="independent_readback", evidence=[_quote("s7", cnh_g1_row, "row")]),
                        _field_obs("price", "54.2", unit="CNH", role="readback", source_role="independent_readback", evidence=[_quote("s7", cnh_g1_row, "row")]),
                    ],
                    event_time="10:10",
                    observed_at="10:10",
                    business_date="2026-09-11",
                    revision="2",
                    evidence=[_quote("s7", cnh_g1_row, "row")],
                ),
                _event_obs(
                    "m_rb_cnh_g2",
                    "readback",
                    object_ids=[
                        {"key": "request_id", "value": "G2"},
                        {"key": "trade", "value": "T52"},
                        {"key": "leg", "value": "L"},
                        {"key": "account", "value": "B"},
                        {"key": "series", "value": "SIM-FX"},
                    ],
                    fields=[
                        _field_obs("lots", "6", unit="lots", role="readback", source_role="independent_readback", evidence=[_quote("s8", cnh_g2_row, "row")]),
                        _field_obs("price", "7.250", unit="CNH", role="readback", source_role="independent_readback", evidence=[_quote("s8", cnh_g2_row, "row")]),
                    ],
                    event_time="10:10",
                    observed_at="10:10",
                    business_date="2026-09-11",
                    revision="2",
                    evidence=[_quote("s8", cnh_g2_row, "row")],
                ),
            ],
            "links": [
                _link_obs("m_lk_cnh_g1", "m_rb_cnh_g1", "G1", "result_for_request", evidence=[_quote("s7", "Query G1 result returned 1 row, source T51/L rev 1 -> result T51/L rev 2")]),
                _link_obs("m_lk_cnh_g2", "m_rb_cnh_g2", "G2", "result_for_request", evidence=[_quote("s8", "Query G2 result returned 1 row, source T52/L rev 1 -> result T52/L rev 2")]),
            ],
            "notes": [],
        }
    )

    # 4. Incompatible points vs USD + explicit zero (0) vs missing (None)
    incompat_row = "account B | series SIM-IF | BUY | 6 lots | 125 USD | fee 0 USD"
    incompat_lines = (
        "Business date 2026-09-11 (HKT), HKCC IF series SIM-IF, contract expiry 2026-10-29.",
        (
            "08:02 Returned clearing trades:\n"
            "trade | leg | rev | account | series | side | lots | price\n"
            "T53 | L | 1 | A | SIM-IF | BUY | 6 | 125"
        ),
        '08:05 Give-Up request {"request":"G1","trade":"T53","leg":"L","rev":1,"from":"A","to":"B","lots":6}',
        '09:12 GIVE_RECEIPT {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        f"10:10 Query G1 result returned 1 row, source T53/L rev 1 -> result T53/L rev 2:\n{incompat_row}",
        "10:11 Assertion failed for G1 (T53/L rev 2): price expected 125 points, actual 125 USD.",
    )
    incompat_envelope = wrap_gemini_wire_envelope(
        {
            "events": [
                _event_obs(
                    "m_rb_incompat",
                    "readback",
                    object_ids=[
                        {"key": "request_id", "value": "G1"},
                        {"key": "trade", "value": "T53"},
                        {"key": "leg", "value": "L"},
                        {"key": "account", "value": "B"},
                        {"key": "series", "value": "SIM-IF"},
                    ],
                    fields=[
                        _field_obs("price", "125", unit="USD", role="readback", source_role="independent_readback", evidence=[_quote("s5", incompat_row, "row")]),
                        _field_obs("fee", "0", unit="USD", role="readback", source_role="independent_readback", evidence=[_quote("s5", "fee 0 USD")]),
                        _field_obs("rebate", None, unit=None, role="readback", source_role="independent_readback", evidence=[_quote("s5", incompat_row, "row")]),
                    ],
                    event_time="10:10",
                    observed_at="10:10",
                    business_date="2026-09-11",
                    revision="2",
                    evidence=[_quote("s5", incompat_row, "row")],
                )
            ],
            "links": [
                _link_obs("m_lk_incompat", "m_rb_incompat", "G1", "result_for_request", evidence=[_quote("s5", "Query G1 result returned 1 row, source T53/L rev 1 -> result T53/L rev 2")])
            ],
            "notes": [],
        }
    )

    # 5. D04 close_返回 and close_结果 with 15:30 PENDING assertion + 20:31 closing EXPIRED
    d04_lines = (
        "业务日 2026-09-11 HKT | IF 成交转出 Trade Give-Up | 成交 M6",
        "08:00 G1 leg M6:B:1 | A to B. Submit accepted for processing, PENDING.",
        "15:30 G1 check failed — expected ACCEPTED, actual PENDING.",
        "20:31 收市后 G1 的期末查询返回 EXPIRED。",
        "20:32 收市后 G1 的期末查询结果 EXPIRED。",
    )
    empty_envelope = wrap_gemini_wire_envelope({"events": [], "links": [], "notes": []}, candidate_tokens=12)

    # 6. D04 assertion-only Give-Up failure (readback removed -> GU2R-06 citation boundary)
    d04_no_rb_lines = (
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        (
            "08:02 返回 clearing trades\n"
            + _TABLE_HEADER_8
            + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125"
        ),
        "08:04 选中 T17/L 第 1 版，由 A 整腿转给 B。预期数量取原腿 T17/L 第 1 版 6 手。",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。",
    )

    # 7. Chinese paraphrase + split header adjacent case
    zh_header = "交易 | 腿 | 版本 | 账户 | 合约 | 方向 | 数量 | 价格"
    zh_nov_row = "T17 | L | 1 | A | SIM-IF | 买入 | 6 | 125"
    zh_res_row = "T17 | L | 2 | B | SIM-IF | 买入 | 7 | 125"
    zh_reword_lines = (
        "清算业务日 2026-09-11（香港时间），股指期货合约 SIM-IF，到期日 2026-10-29。",
        zh_header,
        zh_nov_row,
        "08:04 选取原腿 T17/L 第 1 版由席位 A 整腿转交席位 B，预期手数按该原腿记为 6 手。",
        "08:05 客户 A 提交转出编号 G1，将 T17/L 第 1 版转至席位 B，系统已受理待确认。",
        "09:12 席位 B 书面回复同意接手编号 G1。",
        "10:10 清算复核明细（对应转出编号 G1，由 T17/L 第 1 版演进至第 2 版）表头：\n" + zh_header,
        zh_res_row,
        "10:11 复核核对 T17/L 第 2 版，预期手数 6 手，实测 7 手。",
    )
    zh_reword_envelope = wrap_gemini_wire_envelope(
        {
            "events": [
                _event_obs(
                    "m_zh_nov",
                    "novation",
                    object_ids=[
                        {"key": "trade", "value": "T17"},
                        {"key": "leg", "value": "L"},
                        {"key": "account", "value": "A"},
                        {"key": "series", "value": "SIM-IF"},
                    ],
                    fields=[
                        _field_obs("lots", "6", unit="手", role="observed", source_role="novation_table", evidence=[_quote("s2", zh_header, "header"), _quote("s3", zh_nov_row, "row")])
                    ],
                    business_date="2026-09-11",
                    expiry_date="2026-10-29",
                    revision="1",
                    evidence=[_quote("s2", zh_header, "header"), _quote("s3", zh_nov_row, "row")],
                ),
                _event_obs(
                    "m_zh_req",
                    "request",
                    object_ids=[
                        {"key": "request_id", "value": "G1"},
                        {"key": "trade", "value": "T17"},
                        {"key": "leg", "value": "L"},
                        {"key": "sender", "value": "A"},
                        {"key": "receiver", "value": "B"},
                    ],
                    fields=[_field_obs("status", "PENDING", role="observed", source_role="request_ack", evidence=[_quote("s5", "系统已受理待确认")])],
                    event_time="08:05",
                    observed_at="08:05",
                    business_date="2026-09-11",
                    revision="1",
                    evidence=[_quote("s5", zh_reword_lines[4])],
                ),
                _event_obs(
                    "m_zh_dec",
                    "decision",
                    object_ids=[{"key": "request_id", "value": "G1"}, {"key": "receiver", "value": "B"}],
                    fields=[_field_obs("status", "ACCEPTED", role="observed", source_role="decision_receipt", evidence=[_quote("s6", "席位 B 书面回复同意接手编号 G1")])],
                    event_time="09:12",
                    observed_at="09:12",
                    business_date="2026-09-11",
                    evidence=[_quote("s6", zh_reword_lines[5])],
                ),
                _event_obs(
                    "m_zh_rb",
                    "readback",
                    object_ids=[
                        {"key": "request_id", "value": "G1"},
                        {"key": "trade", "value": "T17"},
                        {"key": "leg", "value": "L"},
                        {"key": "account", "value": "B"},
                        {"key": "series", "value": "SIM-IF"},
                    ],
                    fields=[
                        _field_obs("lots", "7", unit="手", role="readback", source_role="independent_readback", evidence=[_quote("s7", zh_header, "header"), _quote("s8", zh_res_row, "row")]),
                        _field_obs("account", "B", role="readback", source_role="independent_readback", evidence=[_quote("s7", zh_header, "header"), _quote("s8", zh_res_row, "row")]),
                        _field_obs("price", "125", unit="点", role="readback", source_role="independent_readback", evidence=[_quote("s7", zh_header, "header"), _quote("s8", zh_res_row, "row")]),
                    ],
                    event_time="10:10",
                    observed_at="10:10",
                    business_date="2026-09-11",
                    revision="2",
                    evidence=[
                        _quote("s7", "10:10 清算复核明细（对应转出编号 G1，由 T17/L 第 1 版演进至第 2 版）表头：", "context"),
                        _quote("s7", zh_header, "header"),
                        _quote("s8", zh_res_row, "row"),
                    ],
                ),
            ],
            "links": [
                _link_obs("m_zh_lk_req", "m_zh_req", "m_zh_nov", "request_for_leg", evidence=[_quote("s5", zh_reword_lines[4])]),
                _link_obs("m_zh_lk_dec", "m_zh_dec", "m_zh_req", "receipt_for_request", evidence=[_quote("s6", zh_reword_lines[5])]),
                _link_obs(
                    "m_zh_lk_rb",
                    "m_zh_rb",
                    "m_zh_req",
                    "result_for_request",
                    evidence=[
                        _quote("s7", "对应转出编号 G1，由 T17/L 第 1 版演进至第 2 版", "context"),
                        _quote("s8", zh_res_row, "row"),
                    ],
                ),
            ],
            "notes": [],
        }
    )

    # 8. CCD regression with SUSPENDED & CANCELLED (explicitly family="ccd_regression"!)
    ccd_lines = (
        "业务日 2026-09-22 HKT | CCD C7 revision 1 | 监测范围 IF-SEP",
        "16:45 IF-SEP check #1 WAITING (blockers: FO-SEP)",
        "16:45 IR-SEP check #1 SUSPENDED",
        "16:45 FX-SEP check #1 CANCELLED",
        "17:10:00 FO-SEP check #1 CHECKING_FAILED",
        "17:10:00 IF-SEP check #2 WAITING (blockers: FO-SEP)",
        "17:10:00 IR-SEP check #2 expected WAITING actual SUSPENDED",
        "17:10:00 FX-SEP check #2 expected WAITING actual CANCELLED",
    )

    return [
        T2CaseSpec(
            case_id="t2_05_rejected_neighbor_no_false_account_diff",
            section="T2-05",
            family="t2_05_e06_d04_units_adjacent",
            scenario_name="Accepted give-up alongside rejected co-logged request",
            lines=rejected_co_lines,
            parent_case_id=None,
            changed_variable="baseline_accepted_g1_with_rejected_g2_in_sender_account",
            input_description="G1 ACCEPTED with 6->7 lots mismatch alongside G2 REJECTED staying in sender account A.",
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=rejected_co_envelope,
        ),
        T2CaseSpec(
            case_id="t2_05_expired_sweep_status_not_account",
            section="T2-05",
            family="t2_05_e06_d04_units_adjacent",
            scenario_name="End-of-day expired give-up status verification",
            lines=expired_sweep_lines,
            parent_case_id=None,
            changed_variable="baseline_expired_give_up_status_assertion",
            input_description="G3 EXPIRED at close staying in sender account A; assertion checks status ACCEPTED vs EXPIRED.",
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=expired_sweep_envelope,
        ),
        T2CaseSpec(
            case_id="t2_05_price_cnh_vs_table_no_unit",
            section="T2-05",
            family="t2_05_e06_d04_units_adjacent",
            scenario_name="FX give-up currency unit and decimal precision check",
            lines=price_cnh_lines,
            parent_case_id=None,
            changed_variable="baseline_table_no_unit_vs_prose_cnh_and_7_25_vs_7_250",
            input_description="Table price 54.2 without unit header paired with prose 54.2 CNH, plus 7.25 vs 7.250 CNH precision pair.",
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=price_cnh_envelope,
        ),
        T2CaseSpec(
            case_id="t2_05_incompatible_points_vs_usd",
            section="T2-05",
            family="t2_05_e06_d04_units_adjacent",
            scenario_name="IF give-up unit compatibility and zero versus null check",
            lines=incompat_lines,
            parent_case_id="t2_05_price_cnh_vs_table_no_unit",
            changed_variable="price_units_changed_to_points_vs_usd_with_zero_and_null_fields",
            input_description="Price compares 125 points vs 125 USD alongside explicit zero (fee=0 USD) and missing (rebate=None).",
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=incompat_envelope,
        ),
        T2CaseSpec(
            case_id="t2_05_d04_close_return_and_result",
            section="T2-05",
            family="t2_05_e06_d04_units_adjacent",
            scenario_name="IF give-up intraday pending check and closing expiry queries",
            lines=d04_lines,
            parent_case_id=None,
            changed_variable="baseline_d04_close_return_and_result_with_15_30_pending_check",
            input_description=(
                "Intraday 15:30 assertion (expected ACCEPTED, actual PENDING) paired with both 20:31 期末查询返回 EXPIRED "
                "and 20:32 期末查询结果 EXPIRED."
            ),
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="empty_bundle",
            model_extract_envelope=empty_envelope,
        ),
        T2CaseSpec(
            case_id="t2_05_d04_remove_readback_gu2r06",
            section="T2-05",
            family="t2_05_e06_d04_units_adjacent",
            scenario_name="IF give-up assertion-only quantity check",
            lines=d04_no_rb_lines,
            parent_case_id="t2_04_if_in_scope",
            changed_variable="independent_10_10_readback_fragment_omitted",
            input_description="Derived from t2_04_if_in_scope by removing the 10:10 independent result query fragment.",
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="empty_bundle",
            model_extract_envelope=empty_envelope,
        ),
        T2CaseSpec(
            case_id="t2_05_reword_paraphrase_split_header",
            section="T2-05",
            family="t2_05_e06_d04_units_adjacent",
            scenario_name="期货成交转出中文改写与分表头核对",
            lines=zh_reword_lines,
            parent_case_id="t2_04_if_in_scope",
            changed_variable="chinese_paraphrase_and_split_table_headers",
            input_description="Chinese paraphrase of IF Give-Up 6->7 flow with split table header and data rows across fragments.",
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_envelope",
            model_extract_envelope=zh_reword_envelope,
        ),
        T2CaseSpec(
            case_id="t2_05_ccd_regression_suspended_cancelled",
            section="T2-05",
            family="ccd_regression",
            scenario_name="Clearing cycle readiness check for IF-SEP",
            lines=ccd_lines,
            parent_case_id=None,
            changed_variable="baseline_ccd_regression_suspended_cancelled",
            input_description=(
                "CCD batch readiness case with SUSPENDED and CANCELLED scopes, same-second rounds, and upstream blocker; "
                "explicitly tagged family='ccd_regression' separate from Give-Up."
            ),
            pack_digest_ref=None,
            model_wire_kind="empty_bundle",
            model_extract_envelope=empty_envelope,
        ),
    ]


# ---------------------------------------------------------------------------
# Family 6: T2-06 Boundary Wire Payloads
# ---------------------------------------------------------------------------

_T2_06_BASE_LINES = (
    "Business date 2026-09-11 (HKT), HKCC IF series SIM-IF, contract expiry 2026-10-29.",
    (
        "08:02 Returned clearing trades:\n"
        "trade | leg | rev | account | series | side | lots | price\n"
        "T17 | L | 1 | A | SIM-IF | BUY | 6 | 125\n"
        "T17 | R | 1 | D | SIM-IF | SELL | 6 | 125"
    ),
    "08:04 Selected T17/L rev 1 (A -> B, whole leg 6 lots).",
    '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B","lots":6}',
    "08:05 Response G1 accepted for processing, status PENDING.",
    "09:11 Take-Up instruction for G1: receiver B submitted ACCEPT.",
    '09:12 GIVE_RECEIPT {"request":"G1","receiver":"B","status":"ACCEPTED"}',
    (
        "10:10 Query G1 result returned 1 row, source T17/L rev 1 -> result T17/L rev 2:\n"
        "account B | series SIM-IF | BUY | 7 lots | 125 points"
    ),
    "10:11 Assertion failed for G1 (T17/L rev 2): lots expected 6 lots, actual 7 lots.",
)

_T2_06_UNIQUE_QUOTES: tuple[tuple[str, str], ...] = (
    ("s1", "Business date 2026-09-11 (HKT), HKCC IF series SIM-IF, contract expiry 2026-10-29."),
    ("s2", "T17 | L | 1 | A | SIM-IF | BUY | 6 | 125"),
    ("s3", "08:04 Selected T17/L rev 1 (A -> B, whole leg 6 lots)."),
    ("s4", '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B","lots":6}'),
    ("s5", "08:05 Response G1 accepted for processing, status PENDING."),
    ("s6", "09:11 Take-Up instruction for G1: receiver B submitted ACCEPT."),
    ("s7", '09:12 GIVE_RECEIPT {"request":"G1","receiver":"B","status":"ACCEPTED"}'),
    ("s8", "account B | series SIM-IF | BUY | 7 lots | 125 points"),
    ("s9", "10:11 Assertion failed for G1 (T17/L rev 2): lots expected 6 lots, actual 7 lots."),
)


def _t2_06_minimal_payload() -> dict[str, Any]:
    ref, q = _T2_06_UNIQUE_QUOTES[7]
    return {
        "events": [
            _event_obs(
                "m_ev_001",
                "readback",
                object_ids=[
                    {"key": "request_id", "value": "G1"},
                    {"key": "trade", "value": "T17"},
                    {"key": "leg", "value": "L"},
                ],
                fields=[
                    _field_obs("lots", "7", unit="lots", role="readback", source_role="independent_readback", evidence=[_quote(ref, q, "row")])
                ],
                event_time="10:10",
                observed_at="10:10",
                business_date="2026-09-11",
                revision="2",
                evidence=[_quote(ref, q, "row")],
            )
        ],
        "links": [
            _link_obs(
                "m_lk_001",
                "m_ev_001",
                "G1",
                "result_for_request",
                evidence=[_quote("s8", "Query G1 result returned 1 row, source T17/L rev 1 -> result T17/L rev 2")],
            )
        ],
        "notes": ["note_01"],
    }


def _t2_06_fields_payload(field_count: int) -> dict[str, Any]:
    ref, q = _T2_06_UNIQUE_QUOTES[7]
    fields = [
        _field_obs(
            f"attr_{idx:02d}",
            str(idx),
            unit=None,
            role="observed",
            source_role="independent_readback",
            evidence=[_quote(ref, q, "row")],
        )
        for idx in range(1, field_count + 1)
    ]
    return {
        "events": [
            _event_obs(
                "m_ev_fields",
                "readback",
                object_ids=[{"key": "request_id", "value": "G1"}],
                fields=fields,
                event_time="10:10",
                observed_at="10:10",
                business_date="2026-09-11",
                revision="2",
                evidence=[_quote(ref, q, "row")],
            )
        ],
        "links": [],
        "notes": [],
    }


def _t2_06_events_payload(event_count: int) -> dict[str, Any]:
    events = []
    for idx in range(1, event_count + 1):
        ref, q = _T2_06_UNIQUE_QUOTES[(idx - 1) % len(_T2_06_UNIQUE_QUOTES)]
        events.append(
            _event_obs(
                f"m_ev_{idx:03d}",
                "readback",
                object_ids=[{"key": "request_id", "value": "G1"}],
                fields=[_field_obs("lots", "7", unit="lots", role="observed", source_role="independent_readback", evidence=[_quote(ref, q)])],
                event_time="10:10",
                observed_at="10:10",
                business_date="2026-09-11",
                revision="2",
                evidence=[_quote(ref, q)],
            )
        )
    return {"events": events, "links": [], "notes": []}


def _t2_06_links_payload(link_count: int) -> dict[str, Any]:
    ref, q = _T2_06_UNIQUE_QUOTES[7]
    links = [
        _link_obs(
            f"m_lk_{idx:03d}",
            "m_ev_001",
            "G1",
            "result_for_request",
            evidence=[_quote(*_T2_06_UNIQUE_QUOTES[(idx - 1) % len(_T2_06_UNIQUE_QUOTES)])],
        )
        for idx in range(1, link_count + 1)
    ]
    return {
        "events": [
            _event_obs(
                "m_ev_001",
                "readback",
                object_ids=[{"key": "request_id", "value": "G1"}],
                fields=[],
                event_time="10:10",
                observed_at="10:10",
                business_date="2026-09-11",
                revision="2",
                evidence=[_quote(ref, q, "row")],
            )
        ],
        "links": links,
        "notes": [],
    }


def _t2_06_notes_payload(note_count: int) -> dict[str, Any]:
    base = _t2_06_minimal_payload()
    base["notes"] = [f"note_{idx:02d}" for idx in range(1, note_count + 1)]
    return base


def _t2_06_evidence_payload(evidence_count: int) -> dict[str, Any]:
    spans = [_quote(ref, q) for ref, q in _T2_06_UNIQUE_QUOTES[:evidence_count]]
    return {
        "events": [
            _event_obs(
                "m_ev_evidence",
                "readback",
                object_ids=[{"key": "request_id", "value": "G1"}],
                fields=[],
                event_time="10:10",
                observed_at="10:10",
                business_date="2026-09-11",
                revision="2",
                evidence=spans,
            )
        ],
        "links": [],
        "notes": [],
    }


def _t2_06_link_lists_payload(list_len: int) -> dict[str, Any]:
    base = _t2_06_minimal_payload()
    base["links"][0]["alternatives"] = [f"alt_{idx:02d}" for idx in range(1, list_len + 1)]
    base["links"][0]["missing_keys"] = [f"key_{idx:02d}" for idx in range(1, list_len + 1)]
    return base


def _t2_06_explain_payload(hypothesis_count: int) -> dict[str, Any]:
    hypotheses = [
        {
            "hypothesis_id": f"h_{idx:02d}",
            "summary": f"T17/L 第 2 版数量 7 手与预期 6 手相差 +1 手，备选核查项 #{idx:02d} 尚待独立修订记录验证。",
            "supporting_fact_ids": ["fact:1"],
            "contrary_fact_ids": [],
            "unresolved_assumption": f"尚未查看修订审计明细 #{idx:02d}。",
            "discriminating_check": f"核对 T17/L 从 rev 1 到 rev 2 的修订流水 #{idx:02d}。",
        }
        for idx in range(1, hypothesis_count + 1)
    ]
    return {
        "summary": "G1 已获接收，T17/L 第 2 版数量 7 手与预期 6 手相差 +1 手，首次可见于 10:10 查询。",
        "first_discrepancy_note": "首次可见差异在 10:10 查询结果行（lots=7 vs expected=6）。",
        "hypotheses": hypotheses,
        "next_check": "核对 G1 对应的 T17/L 修订历史记录。",
    }


def _build_t2_06_cases() -> list[T2CaseSpec]:
    minimal = _t2_06_minimal_payload()

    extra_prop = json.loads(json.dumps(minimal))
    extra_prop["events"][0]["unexpected_extra_property"] = "extra_value"

    missing_req = json.loads(json.dumps(minimal))
    del missing_req["events"][0]["check_number"]

    empty_quote = json.loads(json.dumps(minimal))
    empty_quote["events"][0]["fields"][0]["evidence"][0]["quote"] = ""

    invalid_ref = json.loads(json.dumps(minimal))
    invalid_ref["events"][0]["fields"][0]["evidence"][0]["ref"] = "s999"

    duplicate_ref = json.loads(json.dumps(minimal))
    dup_item = dict(duplicate_ref["events"][0]["evidence"][0])
    duplicate_ref["events"][0]["evidence"].append(dup_item)

    ambiguous_quote = json.loads(json.dumps(minimal))
    ambiguous_quote["events"][0]["fields"][0]["evidence"][0] = _quote("s2", "125")

    full_json_text = json.dumps(minimal, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    truncated_text = full_json_text[: len(full_json_text) // 2]

    explain_6 = _t2_06_explain_payload(6)
    explain_7 = _t2_06_explain_payload(7)
    explain_1 = _t2_06_explain_payload(1)
    explain_extra = json.loads(json.dumps(explain_1))
    explain_extra["unexpected_extra_property"] = "extra_explain"
    explain_missing = json.loads(json.dumps(explain_1))
    del explain_missing["next_check"]
    explain_json_text = json.dumps(explain_1, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    explain_truncated = explain_json_text[: len(explain_json_text) // 2]

    extract_specs: list[tuple[str, str | None, str, str, str, dict[str, Any]]] = [
        (
            "t2_06_minimal_envelope",
            None,
            "baseline_minimal_wire_envelope",
            "Minimal 1-event, 1-link, 1-note wire envelope on shared 9-fragment context.",
            "minimal_envelope",
            wrap_gemini_wire_envelope(minimal),
        ),
        (
            "t2_06_fields_32",
            "t2_06_minimal_envelope",
            "event_field_count_set_to_32",
            "Single event carrying exactly 32 field observations.",
            "fields_32",
            wrap_gemini_wire_envelope(_t2_06_fields_payload(32), candidate_tokens=960),
        ),
        (
            "t2_06_fields_33",
            "t2_06_fields_32",
            "event_field_count_incremented_32_to_33",
            "Single event carrying 33 field observations (one above 32-field slice boundary).",
            "fields_33",
            wrap_gemini_wire_envelope(_t2_06_fields_payload(33), candidate_tokens=990),
        ),
        (
            "t2_06_events_128",
            "t2_06_minimal_envelope",
            "bundle_event_count_set_to_128",
            "Bundle carrying exactly 128 events.",
            "events_128",
            wrap_gemini_wire_envelope(_t2_06_events_payload(128), candidate_tokens=6400),
        ),
        (
            "t2_06_events_129",
            "t2_06_events_128",
            "bundle_event_count_incremented_128_to_129",
            "Bundle carrying 129 events (one above 128-event slice boundary).",
            "events_129",
            wrap_gemini_wire_envelope(_t2_06_events_payload(129), candidate_tokens=6450),
        ),
        (
            "t2_06_links_128",
            "t2_06_minimal_envelope",
            "bundle_link_count_set_to_128",
            "Bundle carrying 1 event and exactly 128 links.",
            "links_128",
            wrap_gemini_wire_envelope(_t2_06_links_payload(128), candidate_tokens=5120),
        ),
        (
            "t2_06_links_129",
            "t2_06_links_128",
            "bundle_link_count_incremented_128_to_129",
            "Bundle carrying 1 event and 129 links (one above 128-link slice boundary).",
            "links_129",
            wrap_gemini_wire_envelope(_t2_06_links_payload(129), candidate_tokens=5160),
        ),
        (
            "t2_06_notes_32",
            "t2_06_minimal_envelope",
            "bundle_notes_count_set_to_32",
            "Bundle carrying 1 event, 1 link, and exactly 32 notes.",
            "notes_32",
            wrap_gemini_wire_envelope(_t2_06_notes_payload(32), candidate_tokens=480),
        ),
        (
            "t2_06_notes_33",
            "t2_06_notes_32",
            "bundle_notes_count_incremented_32_to_33",
            "Bundle carrying 1 event, 1 link, and 33 notes (one above 32-note slice boundary).",
            "notes_33",
            wrap_gemini_wire_envelope(_t2_06_notes_payload(33), candidate_tokens=490),
        ),
        (
            "t2_06_evidence_8",
            "t2_06_minimal_envelope",
            "event_evidence_span_count_set_to_8",
            "Single event carrying exactly 8 unique evidence spans (s1..s8).",
            "evidence_8",
            wrap_gemini_wire_envelope(_t2_06_evidence_payload(8), candidate_tokens=420),
        ),
        (
            "t2_06_evidence_9",
            "t2_06_evidence_8",
            "event_evidence_span_count_incremented_8_to_9",
            "Single event carrying 9 unique evidence spans (s1..s9, one above 8-span slice boundary).",
            "evidence_9",
            wrap_gemini_wire_envelope(_t2_06_evidence_payload(9), candidate_tokens=460),
        ),
        (
            "t2_06_link_lists_16",
            "t2_06_minimal_envelope",
            "link_alternatives_and_missing_keys_set_to_16",
            "Single link carrying 16 alternatives and 16 missing_keys entries.",
            "link_lists_16",
            wrap_gemini_wire_envelope(_t2_06_link_lists_payload(16), candidate_tokens=360),
        ),
        (
            "t2_06_link_lists_17",
            "t2_06_link_lists_16",
            "link_alternatives_and_missing_keys_incremented_16_to_17",
            "Single link carrying 17 alternatives and 17 missing_keys entries (one above 16-item slice boundary).",
            "link_lists_17",
            wrap_gemini_wire_envelope(_t2_06_link_lists_payload(17), candidate_tokens=380),
        ),
        (
            "t2_06_extra_property",
            "t2_06_minimal_envelope",
            "unexpected_extra_property_added_to_event",
            "Adds unexpected extra property key to event object.",
            "extra_property",
            wrap_gemini_wire_envelope(extra_prop),
        ),
        (
            "t2_06_missing_required_field",
            "t2_06_minimal_envelope",
            "required_event_key_check_number_deleted",
            "Deletes required key check_number from event object.",
            "missing_required_field",
            wrap_gemini_wire_envelope(missing_req),
        ),
        (
            "t2_06_empty_quote",
            "t2_06_minimal_envelope",
            "field_evidence_quote_replaced_with_empty_string",
            "Replaces field evidence quote with an empty string.",
            "empty_quote",
            wrap_gemini_wire_envelope(empty_quote),
        ),
        (
            "t2_06_invalid_ref",
            "t2_06_minimal_envelope",
            "field_evidence_ref_replaced_with_nonexistent_s999",
            "Replaces field evidence ref with nonexistent fragment ref s999.",
            "invalid_ref",
            wrap_gemini_wire_envelope(invalid_ref),
        ),
        (
            "t2_06_duplicate_ref",
            "t2_06_minimal_envelope",
            "duplicate_identical_evidence_ref_appended_to_event",
            "Appends a duplicate identical ref+quote entry to event evidence list.",
            "duplicate_ref",
            wrap_gemini_wire_envelope(duplicate_ref),
        ),
        (
            "t2_06_ambiguous_repeated_quote",
            "t2_06_minimal_envelope",
            "field_evidence_quote_changed_to_ambiguous_repeated_125_in_s2",
            "Cites substring '125' inside s2 where '125' occurs twice.",
            "ambiguous_repeated_quote",
            wrap_gemini_wire_envelope(ambiguous_quote),
        ),
        (
            "t2_06_max_tokens_truncation",
            "t2_06_minimal_envelope",
            "finish_reason_max_tokens_and_truncated_json_body",
            "Gemini envelope with finishReason='MAX_TOKENS' and JSON cut off mid-payload.",
            "max_tokens_truncation",
            wrap_gemini_wire_envelope(
                truncated_text,
                finish_reason="MAX_TOKENS",
                prompt_tokens=240,
                candidate_tokens=16384,
            ),
        ),
    ]

    explain_specs: list[tuple[str, str | None, str, str, str, dict[str, Any]]] = [
        (
            "t2_06_explain_hypotheses_6",
            "t2_06_minimal_envelope",
            "explanation_hypothesis_count_set_to_6",
            "Fixed explanation wire envelope carrying exactly 6 hypotheses (max_length=6 boundary).",
            "explain_hypotheses_6",
            wrap_gemini_wire_envelope(explain_6, candidate_tokens=620),
        ),
        (
            "t2_06_explain_hypotheses_7",
            "t2_06_explain_hypotheses_6",
            "explanation_hypothesis_count_incremented_6_to_7",
            "Fixed explanation wire envelope carrying 7 hypotheses (one above max_length=6 boundary).",
            "explain_hypotheses_7",
            wrap_gemini_wire_envelope(explain_7, candidate_tokens=710),
        ),
        (
            "t2_06_explain_extra_property",
            "t2_06_explain_hypotheses_6",
            "unexpected_extra_property_added_to_explanation_payload",
            "Fixed explanation wire envelope carrying an unexpected extra top-level property.",
            "explain_extra_property",
            wrap_gemini_wire_envelope(explain_extra, candidate_tokens=210),
        ),
        (
            "t2_06_explain_missing_required_field",
            "t2_06_explain_hypotheses_6",
            "required_key_next_check_deleted_from_explanation_payload",
            "Fixed explanation wire envelope missing required top-level key next_check.",
            "explain_missing_required_field",
            wrap_gemini_wire_envelope(explain_missing, candidate_tokens=190),
        ),
        (
            "t2_06_explain_max_tokens_truncation",
            "t2_06_explain_hypotheses_6",
            "explanation_finish_reason_max_tokens_and_truncated_json",
            "Fixed explanation wire envelope with finishReason='MAX_TOKENS' and truncated JSON body.",
            "explain_max_tokens_truncation",
            wrap_gemini_wire_envelope(
                explain_truncated,
                finish_reason="MAX_TOKENS",
                prompt_tokens=240,
                candidate_tokens=16384,
            ),
        ),
    ]

    built = [
        T2CaseSpec(
            case_id=cid,
            section="T2-06",
            family="t2_06_wire_boundaries",
            scenario_name="IF give-up wire contract boundary check",
            lines=_T2_06_BASE_LINES,
            parent_case_id=parent,
            changed_variable=changed_var,
            input_description=desc,
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="extract_boundary_envelope",
            model_extract_envelope=env,
            boundary_kind=bkind,
        )
        for cid, parent, changed_var, desc, bkind, env in extract_specs
    ]
    built.extend(
        T2CaseSpec(
            case_id=cid,
            section="T2-06",
            family="t2_06_wire_boundaries",
            scenario_name="IF give-up wire contract boundary check",
            lines=_T2_06_BASE_LINES,
            parent_case_id=parent,
            changed_variable=changed_var,
            input_description=desc,
            pack_digest_ref=GIVE_UP_PACK_DIGEST,
            model_wire_kind="explain_boundary_envelope",
            model_explain_envelope=env,
            boundary_kind=bkind,
        )
        for cid, parent, changed_var, desc, bkind, env in explain_specs
    )
    return built


# ---------------------------------------------------------------------------
# Public Case Suite Assembly & Materialization
# ---------------------------------------------------------------------------

def build_t2_case_specs() -> list[T2CaseSpec]:
    """Return the complete ordered T2 synthetic case suite."""
    specs = [
        *_build_t2_01_cases(),
        *_build_t2_02_cases(),
        *_build_t2_03_cases(),
        *_build_t2_04_cases(),
        *_build_t2_05_cases(),
        *_build_t2_06_cases(),
    ]
    seen_ids: set[str] = set()
    for spec in specs:
        _require(spec.case_id not in seen_ids, f"Duplicate T2 case_id: {spec.case_id}")
        _require(spec.origin == T2_ORIGIN, f"Unexpected origin on {spec.case_id}: {spec.origin}")
        seen_ids.add(spec.case_id)
    for spec in specs:
        if spec.parent_case_id is not None:
            _require(
                spec.parent_case_id in seen_ids,
                f"Unknown parent_case_id {spec.parent_case_id!r} on {spec.case_id}",
            )
    return specs


def materialize_t2_case(spec: T2CaseSpec) -> MaterializedT2Case:
    """Validate visible context, construct RP multi-page wire, and compute deterministic digests."""
    context = build_context_for_lines(spec.scenario_name, spec.lines)
    leaks = scan_visible_leaks(context.model_visible_payload())
    _require(not leaks, f"Visible metadata leak in {spec.case_id}: {leaks}")
    approve_public_synthetic_context(context)

    attempt = make_attempt(
        spec.case_id,
        list(spec.lines),
        scenario_name=spec.scenario_name,
        environment=spec.rp_environment,
    )
    rp_wire = build_multipage_wire(
        attempt,
        rp_project=DEFAULT_PROJECT,
        reader_id=DEFAULT_READER,
        page_size=PAGE_SIZE,
    )
    wire_context = build_context_from_rp_wire(attempt, rp_wire)
    wire_leaks = scan_visible_leaks(wire_context.model_visible_payload())
    _require(not wire_leaks, f"Visible metadata leak in wire context of {spec.case_id}: {wire_leaks}")
    approve_public_synthetic_context(wire_context)

    visible_sha = context.visible_digest()
    wire_ctx_visible_sha = wire_context.visible_digest()
    rp_wire_sha = canonical_digest(rp_wire)
    active_model_envelope = (
        spec.model_extract_envelope
        if spec.model_extract_envelope is not None
        else spec.model_explain_envelope
    )
    model_wire_sha = (
        canonical_digest(active_model_envelope)
        if active_model_envelope is not None
        else None
    )
    combined_sha = canonical_digest(
        {
            "case_id": spec.case_id,
            "origin": spec.origin,
            "pack_version": T2_PACK_VERSION,
            "visible_sha256": visible_sha,
            "wire_context_visible_sha256": wire_ctx_visible_sha,
            "rp_wire_sha256": rp_wire_sha,
            "model_wire_sha256": model_wire_sha,
            "pack_digest_ref": spec.pack_digest_ref,
            "pack_scope_config": spec.pack_scope_config,
        }
    )

    return MaterializedT2Case(
        spec=spec,
        context=context,
        attempt=attempt,
        rp_wire=rp_wire,
        wire_context=wire_context,
        visible_sha256=visible_sha,
        wire_context_visible_sha256=wire_ctx_visible_sha,
        rp_wire_sha256=rp_wire_sha,
        model_wire_sha256=model_wire_sha,
        combined_input_sha256=combined_sha,
    )


def materialize_t2_pack() -> list[MaterializedT2Case]:
    """Build and validate all T2 synthetic cases in deterministic order."""
    return [materialize_t2_case(spec) for spec in build_t2_case_specs()]


def materialize_single_run(out_dir: Path, *, run_label: str) -> dict[str, Any]:
    """Write one complete fresh run directory (`inputs/`, `rp_wire/`, `model_wire/`, `inventory.csv`)."""
    os.umask(0o077)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, mode=0o700)
    for sub in ("inputs", "rp_wire", "model_wire"):
        (out_dir / sub).mkdir(mode=0o700)

    cases = materialize_t2_pack()
    inventory_rows: list[dict[str, str]] = []

    for item in cases:
        spec = item.spec
        _write_json(out_dir / "inputs" / f"{spec.case_id}.json", item.context.model_dump(mode="json"))

        rp_wire_doc = {
            "case_id": spec.case_id,
            "origin": spec.origin,
            "rp_project": DEFAULT_PROJECT,
            "reader_id": DEFAULT_READER,
            "page_size": PAGE_SIZE,
            "attempt": {
                "example": item.attempt.example,
                "launch_id": item.attempt.launch_id,
                "failed_item_id": item.attempt.failed_item_id,
                "launch_uuid": item.attempt.launch_uuid,
                "item_uuid": item.attempt.item_uuid,
                "scenario_name": item.attempt.scenario_name,
                "environment": item.attempt.environment,
            },
            "wire_context_visible_sha256": item.wire_context_visible_sha256,
            "rp_wire_sha256": item.rp_wire_sha256,
            "wire": item.rp_wire,
        }
        _write_json(out_dir / "rp_wire" / f"{spec.case_id}.json", rp_wire_doc)

        active_envelope = (
            spec.model_extract_envelope
            if spec.model_extract_envelope is not None
            else spec.model_explain_envelope
        )
        if active_envelope is not None:
            wire_op = "explain" if spec.model_explain_envelope is not None else "extract"
            model_wire_doc = {
                "case_id": spec.case_id,
                "origin": spec.origin,
                "operation": wire_op,
                "wire_kind": spec.model_wire_kind,
                "boundary_kind": spec.boundary_kind,
                "visible_sha256": item.visible_sha256,
                "wire_context_visible_sha256": item.wire_context_visible_sha256,
                "model_wire_sha256": item.model_wire_sha256,
                "live_model_calls": 0,
                "envelope": active_envelope,
            }
            _write_json(out_dir / "model_wire" / f"{spec.case_id}.json", model_wire_doc)

        inventory_rows.append(
            {
                "case_id": spec.case_id,
                "section": spec.section,
                "family": spec.family,
                "origin": spec.origin,
                "parent_case_id": spec.parent_case_id or "",
                "model_wire_kind": spec.model_wire_kind,
                "fragments_count": str(len(item.context.fragments)),
                "pages_count": str(len(item.context.pages_read)),
                "visible_sha256": item.visible_sha256,
                "wire_context_visible_sha256": item.wire_context_visible_sha256,
                "rp_wire_sha256": item.rp_wire_sha256,
                "model_wire_sha256": item.model_wire_sha256 or "",
                "combined_input_sha256": item.combined_input_sha256,
            }
        )

    inventory_rows.sort(key=lambda row: row["case_id"])
    inv_path = out_dir / "inventory.csv"
    with inv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=T2_INVENTORY_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(inventory_rows)

    run_meta = {
        "run_label": run_label,
        "pack_version": T2_PACK_VERSION,
        "origin": T2_ORIGIN,
        "pid": os.getpid(),
        "python_hash_seed": os.environ.get("PYTHONHASHSEED", "unset"),
        "live_model_calls": 0,
        "cases_written": len(cases),
        "inventory_sha256": sha256(inv_path.read_bytes()).hexdigest(),
    }
    _write_json(out_dir / "run_meta.json", run_meta, pretty=True)
    return run_meta


def verify_t2_cold_replay(
    first_dir: Path,
    cold_dir: Path,
    *,
    require_distinct_pids: bool = True,
) -> dict[str, Any]:
    """Audit byte-for-byte reproducibility, zero leaks, and zero answer keys across first vs cold."""
    first_meta = json.loads((first_dir / "run_meta.json").read_bytes())
    cold_meta = json.loads((cold_dir / "run_meta.json").read_bytes())
    _require(first_meta["live_model_calls"] == 0 and cold_meta["live_model_calls"] == 0, "Non-zero live model calls")
    if require_distinct_pids:
        _require(
            first_meta["pid"] != cold_meta["pid"],
            f"Cold replay must execute in distinct processes (both pid={first_meta['pid']})",
        )

    first_inv_bytes = (first_dir / "inventory.csv").read_bytes()
    cold_inv_bytes = (cold_dir / "inventory.csv").read_bytes()
    _require(first_inv_bytes == cold_inv_bytes, "inventory.csv diverged between first and cold")

    with (first_dir / "inventory.csv").open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        _require(reader.fieldnames == T2_INVENTORY_COLUMNS, f"Unexpected inventory header: {reader.fieldnames}")
        rows = list(reader)

    _require(len(rows) > 0, "Empty T2 inventory")
    _require(len({r["case_id"] for r in rows}) == len(rows), "Duplicate case_id in T2 inventory")
    _require(len({r["combined_input_sha256"] for r in rows}) == len(rows), "Duplicate combined_input_sha256")

    for subdir in ("inputs", "rp_wire", "model_wire"):
        first_files = sorted((first_dir / subdir).glob("*.json"))
        cold_files = sorted((cold_dir / subdir).glob("*.json"))
        _require(
            [p.name for p in first_files] == [p.name for p in cold_files],
            f"{subdir} file set diverged between first and cold",
        )
        for p_first, p_cold in zip(first_files, cold_files, strict=True):
            b_first = p_first.read_bytes()
            b_cold = p_cold.read_bytes()
            _require(b_first == b_cold, f"{subdir}/{p_first.name} diverged between first and cold")
            parsed = json.loads(b_first)
            hits = scan_forbidden_answer_keys(parsed)
            _require(not hits, f"Forbidden answer key in {subdir}/{p_first.name}: {hits}")

    case_digests: dict[str, dict[str, Any]] = {}
    for row in rows:
        cid = row["case_id"]
        ctx = InvestigationContext.model_validate_json((first_dir / "inputs" / f"{cid}.json").read_bytes())
        _require(ctx.visible_digest() == row["visible_sha256"], f"visible_sha256 drift for {cid}")
        leaks = scan_visible_leaks(ctx.model_visible_payload())
        _require(not leaks, f"Visible leak in {cid}: {leaks}")
        approve_public_synthetic_context(ctx)

        rp_doc = json.loads((first_dir / "rp_wire" / f"{cid}.json").read_bytes())
        _require(canonical_digest(rp_doc["wire"]) == row["rp_wire_sha256"], f"rp_wire_sha256 drift for {cid}")

        model_path = first_dir / "model_wire" / f"{cid}.json"
        if row["model_wire_sha256"]:
            _require(model_path.exists(), f"Missing model_wire for {cid}")
            m_doc = json.loads(model_path.read_bytes())
            _require(
                canonical_digest(m_doc["envelope"]) == row["model_wire_sha256"],
                f"model_wire_sha256 drift for {cid}",
            )

        case_digests[cid] = {
            "visible_sha256": row["visible_sha256"],
            "wire_context_visible_sha256": row["wire_context_visible_sha256"],
            "rp_wire_sha256": row["rp_wire_sha256"],
            "model_wire_sha256": row["model_wire_sha256"] or None,
            "combined_input_sha256": row["combined_input_sha256"],
        }

    return {
        "status": "PASS",
        "pack_version": T2_PACK_VERSION,
        "origin": T2_ORIGIN,
        "give_up_pack_digest": GIVE_UP_PACK_DIGEST,
        "live_model_calls": 0,
        "first_run_pid": first_meta["pid"],
        "cold_run_pid": cold_meta["pid"],
        "distinct_processes": first_meta["pid"] != cold_meta["pid"],
        "first_hash_seed": first_meta["python_hash_seed"],
        "cold_hash_seed": cold_meta["python_hash_seed"],
        "cases_verified": len(rows),
        "inventory_sha256": sha256(first_inv_bytes).hexdigest(),
        "all_visible_inputs_byte_identical": True,
        "all_rp_wires_byte_identical": True,
        "all_model_wires_byte_identical": True,
        "all_digests_verified": True,
        "zero_visible_leaks": True,
        "zero_forbidden_answer_keys": True,
        "case_digests": case_digests,
    }


def _spawn_isolated_single_run(out_dir: Path, *, run_label: str, hash_seed: str) -> None:
    env = dict(os.environ)
    env["PYTHONHASHSEED"] = hash_seed
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUTF8"] = "1"
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "rp_analyzer_quality.m32r.producer.t2_pack",
            "--single-run-out",
            str(out_dir),
            "--run-label",
            run_label,
        ],
        env=env,
        check=True,
    )


def build_t2_artifacts(
    *,
    private_out: Path = DEFAULT_PRIVATE_T2_OUT,
    proof_summary_out: Path | None = DEFAULT_PROOF_SUMMARY_OUT,
    use_subprocesses: bool = True,
) -> dict[str, Any]:
    """Execute first + cold T2 builds, verify byte-identical cold replay, and emit manifests & summary."""
    os.umask(0o077)
    private_out.mkdir(parents=True, exist_ok=True)
    os.chmod(private_out, 0o700)

    first_dir = private_out / "first"
    cold_dir = private_out / "cold"

    if use_subprocesses:
        _spawn_isolated_single_run(first_dir, run_label="first", hash_seed="101")
        _spawn_isolated_single_run(cold_dir, run_label="cold", hash_seed="202")
    else:
        materialize_single_run(first_dir, run_label="first")
        materialize_single_run(cold_dir, run_label="cold")

    cold_report = verify_t2_cold_replay(
        first_dir,
        cold_dir,
        require_distinct_pids=use_subprocesses,
    )
    _write_json(private_out / "cold_replay_report.json", cold_report, pretty=True)

    cases = materialize_t2_pack()
    section_counts = dict(sorted(Counter(c.spec.section for c in cases).items()))
    family_counts = dict(sorted(Counter(c.spec.family for c in cases).items()))
    wire_kind_counts = dict(sorted(Counter(c.spec.model_wire_kind for c in cases).items()))

    derivation_graph = [
        {
            "case_id": c.spec.case_id,
            "parent_case_id": c.spec.parent_case_id,
            "changed_variable": c.spec.changed_variable,
            "section": c.spec.section,
            "family": c.spec.family,
            "origin": c.spec.origin,
            "model_wire_kind": c.spec.model_wire_kind,
            "boundary_kind": c.spec.boundary_kind,
        }
        for c in cases
    ]

    manifest = {
        "pack_version": T2_PACK_VERSION,
        "origin": T2_ORIGIN,
        "give_up_pack_digest": GIVE_UP_PACK_DIGEST,
        "live_model_calls": 0,
        "case_count": len(cases),
        "section_counts": section_counts,
        "family_counts": family_counts,
        "model_wire_kind_counts": wire_kind_counts,
        "inventory_sha256": cold_report["inventory_sha256"],
        "cold_replay_status": cold_report["status"],
        "inputs_dir_first": str(first_dir / "inputs"),
        "inputs_dir_cold": str(cold_dir / "inputs"),
        "rp_wire_dir_first": str(first_dir / "rp_wire"),
        "model_wire_dir_first": str(first_dir / "model_wire"),
        "entries": [
            {
                "case_id": c.spec.case_id,
                "section": c.spec.section,
                "family": c.spec.family,
                "origin": c.spec.origin,
                "parent_case_id": c.spec.parent_case_id,
                "changed_variable": c.spec.changed_variable,
                "scenario_name": c.spec.scenario_name,
                "fragments_count": len(c.context.fragments),
                "pages_read": list(c.context.pages_read),
                "pack_digest_ref": c.spec.pack_digest_ref,
                "pack_scope_config": c.spec.pack_scope_config,
                "model_wire_kind": c.spec.model_wire_kind,
                "boundary_kind": c.spec.boundary_kind,
                "visible_sha256": c.visible_sha256,
                "wire_context_visible_sha256": c.wire_context_visible_sha256,
                "rp_wire_sha256": c.rp_wire_sha256,
                "model_wire_sha256": c.model_wire_sha256,
                "combined_input_sha256": c.combined_input_sha256,
                "input_file": f"first/inputs/{c.spec.case_id}.json",
                "rp_wire_file": f"first/rp_wire/{c.spec.case_id}.json",
                "model_wire_file": (
                    f"first/model_wire/{c.spec.case_id}.json"
                    if (c.spec.model_extract_envelope is not None or c.spec.model_explain_envelope is not None)
                    else None
                ),
            }
            for c in cases
        ],
    }
    _write_json(private_out / "manifest.json", manifest, pretty=True)

    provenance = {
        "pack_version": T2_PACK_VERSION,
        "origin": T2_ORIGIN,
        "independence_declaration": (
            "Synthetic T2 contract input suite constructed independently of historical M3.2-R "
            "confirmation recipes (E01-E16 / I01A-I16B). Contains inputs, single-variable variants, "
            "and replayable wire envelopes ONLY; zero evaluation answers or grader verdicts."
        ),
        "give_up_pack_digest": GIVE_UP_PACK_DIGEST,
        "live_model_calls": 0,
        "section_counts": section_counts,
        "family_counts": family_counts,
        "derivation_graph": derivation_graph,
        "cases": {
            c.spec.case_id: {
                "case_id": c.spec.case_id,
                "section": c.spec.section,
                "family": c.spec.family,
                "origin": c.spec.origin,
                "parent_case_id": c.spec.parent_case_id,
                "changed_variable": c.spec.changed_variable,
                "input_description": c.spec.input_description,
                "fragments_count": len(c.context.fragments),
                "pages_read": list(c.context.pages_read),
                "rp_attempt": {
                    "launch_id": c.attempt.launch_id,
                    "failed_item_id": c.attempt.failed_item_id,
                    "environment": c.attempt.environment,
                },
                "pack_digest_ref": c.spec.pack_digest_ref,
                "pack_scope_config": c.spec.pack_scope_config,
                "model_wire_kind": c.spec.model_wire_kind,
                "boundary_kind": c.spec.boundary_kind,
                "visible_sha256": c.visible_sha256,
                "wire_context_visible_sha256": c.wire_context_visible_sha256,
                "rp_wire_sha256": c.rp_wire_sha256,
                "model_wire_sha256": c.model_wire_sha256,
                "combined_input_sha256": c.combined_input_sha256,
            }
            for c in cases
        },
    }
    _write_json(private_out / "provenance.json", provenance, pretty=True)

    redacted_summary = {
        "pack_version": T2_PACK_VERSION,
        "origin": T2_ORIGIN,
        "give_up_pack_digest": GIVE_UP_PACK_DIGEST,
        "live_model_calls": 0,
        "case_count": len(cases),
        "section_counts": section_counts,
        "family_counts": family_counts,
        "model_wire_kind_counts": wire_kind_counts,
        "derivation_graph": derivation_graph,
        "cold_start_replay": {
            "status": cold_report["status"],
            "distinct_processes": cold_report["distinct_processes"],
            "first_hash_seed": cold_report["first_hash_seed"],
            "cold_hash_seed": cold_report["cold_hash_seed"],
            "cases_verified": cold_report["cases_verified"],
            "inventory_sha256": cold_report["inventory_sha256"],
            "all_visible_inputs_byte_identical": cold_report["all_visible_inputs_byte_identical"],
            "all_rp_wires_byte_identical": cold_report["all_rp_wires_byte_identical"],
            "all_model_wires_byte_identical": cold_report["all_model_wires_byte_identical"],
            "zero_visible_leaks": cold_report["zero_visible_leaks"],
            "zero_forbidden_answer_keys": cold_report["zero_forbidden_answer_keys"],
        },
        "case_digests": cold_report["case_digests"],
        "replay_command": (
            'PYTHONPATH="$PWD/src:$PWD/test" python -B -m '
            "rp_analyzer_quality.m32r.producer.t2_pack "
            f"--private-out {private_out} "
            + (f"--proof-summary-out {proof_summary_out}" if proof_summary_out else "--no-proof-summary")
        ),
    }

    if proof_summary_out is not None:
        _write_json(proof_summary_out, redacted_summary, pretty=True)

    return {
        "cold_replay_report": cold_report,
        "manifest": manifest,
        "provenance": provenance,
        "redacted_summary": redacted_summary,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-out", type=Path, default=DEFAULT_PRIVATE_T2_OUT)
    parser.add_argument("--proof-summary-out", type=Path, default=DEFAULT_PROOF_SUMMARY_OUT)
    parser.add_argument("--no-proof-summary", action="store_true")
    parser.add_argument("--in-process", action="store_true", help="Run first/cold in-process instead of subprocesses")
    parser.add_argument("--single-run-out", type=Path, default=None, help=argparse.SUPPRESS)
    parser.add_argument("--run-label", type=str, default="single", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.single_run_out is not None:
        meta = materialize_single_run(args.single_run_out, run_label=args.run_label)
        print(json.dumps(meta, ensure_ascii=False, sort_keys=True))
        return 0

    proof_out = None if args.no_proof_summary else args.proof_summary_out
    result = build_t2_artifacts(
        private_out=args.private_out,
        proof_summary_out=proof_out,
        use_subprocesses=not args.in_process,
    )
    print(
        json.dumps(
            {
                "status": result["cold_replay_report"]["status"],
                "pack_version": T2_PACK_VERSION,
                "case_count": result["manifest"]["case_count"],
                "inventory_sha256": result["cold_replay_report"]["inventory_sha256"],
                "distinct_processes": result["cold_replay_report"]["distinct_processes"],
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
