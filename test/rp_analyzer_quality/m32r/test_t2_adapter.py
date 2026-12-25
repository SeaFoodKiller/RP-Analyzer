"""T2-06 boundary tests for Gemini wire contract, unpacker, offline guard, replay, and harness config.

Covers every one of the 25 T2-06 boundary wire payloads produced by
``producer/t2_pack.py``, paired legal-vs-overflow cardinality checks,
locatable failure stage/path diagnostics, dangling-link re-verification on
partial subsets, zero-live-call offline guards, prompt/schema alignment, and
isolated harness path/digest configurability.
"""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import inspect
import json
import os
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from rp_analyzer_agent.domains.clearing import give_up_pack
from rp_analyzer_agent.m32r.context import build_context_from_fragments
from rp_analyzer_agent.m32r.contracts import (
    ProposalBundle,
    canonical_bytes,
    canonical_digest,
)
from rp_analyzer_agent.m32r.prompts import (
    EXPLANATION_LOCAL_BOUNDS,
    EXPLANATION_WIRE_SCHEMA,
    EXTRACTION_LOCAL_BOUNDS,
    EXTRACTION_WIRE_SCHEMA,
    build_extraction_request,
    diff_extraction_prompt_digests,
    verify_wire_schema_alignment,
)
from rp_analyzer_agent.m32r.provider import (
    API_VERSION,
    DEFAULT_MODEL,
    ORIGIN,
    DispatchIneligibleError,
    DispatchOfflineError,
    EnvelopeParseReport,
    GeminiDispatcher,
    PinnedGeminiTransport,
    _packet_checksum,
    call_gemini_sdk,
    diagnose_explanation_envelope,
    diagnose_extraction_envelope,
    get_provider_dispatch_stats,
    is_offline_only,
    parse_explanation_envelope,
    parse_extraction_envelope,
    replay_recorded_explanation,
    replay_recorded_proposal,
    reset_provider_dispatch_stats,
)

from rp_analyzer_quality.m32r.harness import run_historical_ra, service_runner
from rp_analyzer_quality.m32r.producer.t2_pack import (
    MaterializedT2Case,
    materialize_t2_pack,
    wrap_gemini_wire_envelope,
)


@pytest.fixture(scope="module")
def t2_06_cases() -> dict[str, MaterializedT2Case]:
    cases = {c.spec.case_id: c for c in materialize_t2_pack() if c.spec.section == "T2-06"}
    assert len(cases) == 25
    return cases


@pytest.fixture(autouse=True)
def forbid_live_sockets():
    with patch("socket.socket.connect", side_effect=AssertionError("live socket forbidden in adapter tests")):
        yield


def _extract_payload(case: MaterializedT2Case) -> dict:
    assert case.spec.model_extract_envelope is not None
    return json.loads(case.spec.model_extract_envelope["candidates"][0]["content"]["parts"][0]["text"])


# ---------------------------------------------------------------------------
# 1. All 25 T2-06 boundary wire payloads from producer/t2_pack.py
# ---------------------------------------------------------------------------


def test_t2_06_inventory_covers_all_25_producer_boundary_cases(t2_06_cases: dict[str, MaterializedT2Case]):
    expected_ids = {
        "t2_06_minimal_envelope",
        "t2_06_fields_32",
        "t2_06_fields_33",
        "t2_06_events_128",
        "t2_06_events_129",
        "t2_06_links_128",
        "t2_06_links_129",
        "t2_06_notes_32",
        "t2_06_notes_33",
        "t2_06_evidence_8",
        "t2_06_evidence_9",
        "t2_06_link_lists_16",
        "t2_06_link_lists_17",
        "t2_06_extra_property",
        "t2_06_missing_required_field",
        "t2_06_empty_quote",
        "t2_06_invalid_ref",
        "t2_06_duplicate_ref",
        "t2_06_ambiguous_repeated_quote",
        "t2_06_max_tokens_truncation",
        "t2_06_explain_hypotheses_6",
        "t2_06_explain_hypotheses_7",
        "t2_06_explain_extra_property",
        "t2_06_explain_missing_required_field",
        "t2_06_explain_max_tokens_truncation",
    }
    assert set(t2_06_cases.keys()) == expected_ids


@pytest.mark.parametrize(
    ("case_id", "expected_events", "expected_links", "expected_notes", "expected_fields", "expected_ev_spans", "expected_link_list_len"),
    [
        ("t2_06_minimal_envelope", 1, 1, 1, 1, 1, 0),
        ("t2_06_fields_32", 1, 0, 0, 32, 1, None),
        ("t2_06_events_128", 128, 0, 0, 1, 1, None),
        ("t2_06_links_128", 1, 128, 0, 0, 1, 0),
        ("t2_06_notes_32", 1, 1, 32, 1, 1, 0),
        ("t2_06_evidence_8", 1, 0, 0, 0, 8, None),
        ("t2_06_link_lists_16", 1, 1, 1, 1, 1, 16),
    ],
)
def test_legal_exact_extraction_bounds_pass_cleanly_as_ok(
    t2_06_cases: dict[str, MaterializedT2Case],
    case_id: str,
    expected_events: int,
    expected_links: int,
    expected_notes: int,
    expected_fields: int,
    expected_ev_spans: int,
    expected_link_list_len: int | None,
):
    case = t2_06_cases[case_id]
    assert case.spec.model_extract_envelope is not None

    for ctx in (case.context, case.wire_context):
        report = diagnose_extraction_envelope(case.spec.model_extract_envelope, ctx)
        assert isinstance(report, EnvelopeParseReport)
        assert report.outcome == "OK"
        assert report.reason == ""
        assert report.diagnostics == []
        assert report.omitted_ranges == []
        assert isinstance(report.proposal, ProposalBundle)
        assert len(report.proposal.events) == expected_events
        assert len(report.proposal.links) == expected_links
        assert len(report.proposal.notes) == expected_notes
        assert len(report.proposal.events[0].fields) == expected_fields
        assert len(report.proposal.events[0].evidence) == expected_ev_spans
        if expected_link_list_len is not None:
            assert len(report.proposal.links[0].alternatives) == expected_link_list_len
            assert len(report.proposal.links[0].missing_keys) == expected_link_list_len

        outcome, reason, bundle, unresolved = parse_extraction_envelope(case.spec.model_extract_envelope, ctx)
        assert (outcome, reason, unresolved) == ("OK", "", [])
        assert bundle == report.proposal


@pytest.mark.parametrize(
    ("case_id", "expected_paths", "expected_limit", "expected_actual", "expected_omitted"),
    [
        ("t2_06_fields_33", ["$.events[0].fields"], 32, 33, ["events[0].fields[32:33]"]),
        ("t2_06_events_129", ["$.events"], 128, 129, ["events[128:129]"]),
        ("t2_06_links_129", ["$.links"], 128, 129, ["links[128:129]"]),
        ("t2_06_notes_33", ["$.notes"], 32, 33, ["notes[32:33]"]),
        ("t2_06_evidence_9", ["$.events[0].evidence"], 8, 9, ["events[0].evidence[8:9]"]),
        (
            "t2_06_link_lists_17",
            ["$.links[0].alternatives", "$.links[0].missing_keys"],
            16,
            17,
            ["links[0].alternatives[16:17]", "links[0].missing_keys[16:17]"],
        ),
    ],
)
def test_extraction_overflow_bounds_never_silently_slice_or_return_ok(
    t2_06_cases: dict[str, MaterializedT2Case],
    case_id: str,
    expected_paths: list[str],
    expected_limit: int,
    expected_actual: int,
    expected_omitted: list[str],
):
    case = t2_06_cases[case_id]
    assert case.spec.model_extract_envelope is not None

    report = diagnose_extraction_envelope(case.spec.model_extract_envelope, case.context)
    assert report.outcome == "PARTIAL", f"{case_id} must never silently return OK"
    assert report.reason == "bound_exceeded"
    assert isinstance(report.proposal, ProposalBundle)
    assert report.omitted_ranges == expected_omitted

    bound_diags = [d for d in report.diagnostics if d.reason == "bound_exceeded"]
    assert [d.path for d in bound_diags] == expected_paths
    for diag, omitted in zip(bound_diags, expected_omitted, strict=True):
        assert diag.stage == "local_bounds"
        assert diag.limit == expected_limit
        assert diag.actual_count == expected_actual
        assert diag.omitted_range == omitted

    outcome, reason, bundle, unresolved = parse_extraction_envelope(case.spec.model_extract_envelope, case.context)
    assert (outcome, reason) == ("PARTIAL", "bound_exceeded")
    assert bundle == report.proposal
    assert [u["path"] for u in unresolved if u.get("reason") == "bound_exceeded"] == expected_paths
    assert [u["omitted_range"] for u in unresolved if u.get("reason") == "bound_exceeded"] == expected_omitted


@pytest.mark.parametrize(
    ("case_id", "expected_stage", "expected_path", "expected_diag_reason", "expected_key_field", "expected_keys"),
    [
        (
            "t2_06_extra_property",
            "schema_keys",
            "$.events[0]",
            "unexpected_keys",
            "extra_keys",
            ["unexpected_extra_property"],
        ),
        (
            "t2_06_missing_required_field",
            "schema_keys",
            "$.events[0]",
            "missing_keys",
            "missing_keys",
            ["check_number"],
        ),
    ],
)
def test_extraction_schema_key_faults_report_locatable_stage_and_path(
    t2_06_cases: dict[str, MaterializedT2Case],
    case_id: str,
    expected_stage: str,
    expected_path: str,
    expected_diag_reason: str,
    expected_key_field: str,
    expected_keys: list[str],
):
    case = t2_06_cases[case_id]
    assert case.spec.model_extract_envelope is not None

    report = diagnose_extraction_envelope(case.spec.model_extract_envelope, case.context)
    assert (report.outcome, report.reason, report.proposal) == ("INVALID", "schema", None)
    assert len(report.diagnostics) == 1
    diag = report.diagnostics[0]
    assert diag.stage == expected_stage
    assert diag.path == expected_path
    assert diag.reason == expected_diag_reason
    assert getattr(diag, expected_key_field) == expected_keys

    outcome, reason, bundle, unresolved = parse_extraction_envelope(case.spec.model_extract_envelope, case.context)
    assert (outcome, reason, bundle) == ("INVALID", "schema", None)
    assert len(unresolved) == 1
    assert unresolved[0]["stage"] == expected_stage
    assert unresolved[0]["path"] == expected_path
    assert unresolved[0][expected_key_field] == expected_keys


@pytest.mark.parametrize(
    ("case_id", "expected_path", "expected_diag_reason", "expected_surviving_fields", "expected_event_spans"),
    [
        ("t2_06_empty_quote", "$.events[0].fields[0].evidence[0].quote", "empty_quote", 0, 1),
        ("t2_06_invalid_ref", "$.events[0].fields[0].evidence[0].ref", "unknown_ref", 0, 1),
        ("t2_06_duplicate_ref", "$.events[0].evidence[1]", "duplicate_evidence_ref", 1, 1),
        ("t2_06_ambiguous_repeated_quote", "$.events[0].fields[0].evidence[0].quote", "ambiguous_quote", 0, 1),
    ],
)
def test_extraction_quote_and_reference_faults_report_locatable_grounding_diagnostics(
    t2_06_cases: dict[str, MaterializedT2Case],
    case_id: str,
    expected_path: str,
    expected_diag_reason: str,
    expected_surviving_fields: int,
    expected_event_spans: int,
):
    case = t2_06_cases[case_id]
    assert case.spec.model_extract_envelope is not None

    report = diagnose_extraction_envelope(case.spec.model_extract_envelope, case.context)
    assert report.outcome == "PARTIAL"
    assert report.reason == "invalid_reference"
    assert isinstance(report.proposal, ProposalBundle)
    assert len(report.proposal.events) == 1
    assert len(report.proposal.events[0].fields) == expected_surviving_fields
    assert len(report.proposal.events[0].evidence) == expected_event_spans

    matching = [d for d in report.diagnostics if d.reason == expected_diag_reason]
    assert len(matching) == 1
    assert matching[0].stage == "quote_grounding"
    assert matching[0].path == expected_path

    outcome, reason, bundle, unresolved = parse_extraction_envelope(case.spec.model_extract_envelope, case.context)
    assert (outcome, reason) == ("PARTIAL", "invalid_reference")
    assert bundle == report.proposal
    assert any(
        u.get("stage") == "quote_grounding"
        and u.get("path") == expected_path
        and u.get("reason") == expected_diag_reason
        for u in unresolved
    )


def test_extraction_max_tokens_truncation_reports_transport_stage_and_path(
    t2_06_cases: dict[str, MaterializedT2Case],
):
    case = t2_06_cases["t2_06_max_tokens_truncation"]
    assert case.spec.model_extract_envelope is not None

    report = diagnose_extraction_envelope(case.spec.model_extract_envelope, case.context)
    assert (report.outcome, report.reason, report.proposal) == ("INVALID", "truncated", None)
    assert len(report.diagnostics) == 1
    assert report.diagnostics[0].stage == "transport_envelope"
    assert report.diagnostics[0].path == "$.candidates[0].finishReason"
    assert report.diagnostics[0].reason == "truncated"

    outcome, reason, bundle, unresolved = parse_extraction_envelope(case.spec.model_extract_envelope, case.context)
    assert (outcome, reason, bundle) == ("INVALID", "truncated", None)
    assert unresolved[0]["stage"] == "transport_envelope"
    assert unresolved[0]["path"] == "$.candidates[0].finishReason"


def test_explanation_t2_06_cases_cover_6_vs_7_hypotheses_schema_faults_and_truncation(
    t2_06_cases: dict[str, MaterializedT2Case],
):
    # Legal exact bound: 6 hypotheses -> OK
    env_6 = t2_06_cases["t2_06_explain_hypotheses_6"].spec.model_explain_envelope
    assert env_6 is not None
    rep_6 = diagnose_explanation_envelope(env_6)
    assert (rep_6.outcome, rep_6.reason, rep_6.diagnostics) == ("OK", "", [])
    assert rep_6.proposal is not None and len(rep_6.proposal.hypotheses) == 6
    assert parse_explanation_envelope(env_6) == ("OK", "", rep_6.proposal)

    # Overflow bound: 7 hypotheses -> INVALID with bound_exceeded & exact path
    env_7 = t2_06_cases["t2_06_explain_hypotheses_7"].spec.model_explain_envelope
    assert env_7 is not None
    rep_7 = diagnose_explanation_envelope(env_7)
    assert (rep_7.outcome, rep_7.reason, rep_7.proposal) == ("INVALID", "bound_exceeded", None)
    assert rep_7.omitted_ranges == ["hypotheses[6:7]"]
    assert len(rep_7.diagnostics) == 1
    assert rep_7.diagnostics[0].stage == "local_bounds"
    assert rep_7.diagnostics[0].path == "$.hypotheses"
    assert (rep_7.diagnostics[0].limit, rep_7.diagnostics[0].actual_count) == (6, 7)
    assert rep_7.diagnostics[0].omitted_range == "hypotheses[6:7]"
    assert parse_explanation_envelope(env_7) == ("INVALID", "bound_exceeded", None)

    # Extra property on explanation payload
    env_extra = t2_06_cases["t2_06_explain_extra_property"].spec.model_explain_envelope
    assert env_extra is not None
    rep_extra = diagnose_explanation_envelope(env_extra)
    assert (rep_extra.outcome, rep_extra.reason, rep_extra.proposal) == ("INVALID", "schema", None)
    assert rep_extra.diagnostics[0].stage == "schema_keys"
    assert rep_extra.diagnostics[0].path == "$"
    assert rep_extra.diagnostics[0].extra_keys == ["unexpected_extra_property"]

    # Missing required property on explanation payload
    env_missing = t2_06_cases["t2_06_explain_missing_required_field"].spec.model_explain_envelope
    assert env_missing is not None
    rep_missing = diagnose_explanation_envelope(env_missing)
    assert (rep_missing.outcome, rep_missing.reason, rep_missing.proposal) == ("INVALID", "schema", None)
    assert rep_missing.diagnostics[0].stage == "schema_keys"
    assert rep_missing.diagnostics[0].path == "$"
    assert rep_missing.diagnostics[0].missing_keys == ["next_check"]

    # MAX_TOKENS truncation on explanation envelope
    env_trunc = t2_06_cases["t2_06_explain_max_tokens_truncation"].spec.model_explain_envelope
    assert env_trunc is not None
    rep_trunc = diagnose_explanation_envelope(env_trunc)
    assert (rep_trunc.outcome, rep_trunc.reason, rep_trunc.proposal) == ("INVALID", "truncated", None)
    assert rep_trunc.diagnostics[0].stage == "transport_envelope"
    assert rep_trunc.diagnostics[0].path == "$.candidates[0].finishReason"


# ---------------------------------------------------------------------------
# 2. Additional Unpacker Edge Cases & Dangling Link Re-Verification
# ---------------------------------------------------------------------------


def test_whitespace_quote_duplicate_ids_and_field_link_evidence_overflow(
    t2_06_cases: dict[str, MaterializedT2Case],
):
    base_case = t2_06_cases["t2_06_minimal_envelope"]
    ctx = base_case.context
    minimal = _extract_payload(base_case)

    # Whitespace-only quote is rejected as empty_quote even if whitespace substring exists uniquely in fragment
    ws_payload = deepcopy(minimal)
    ws_payload["events"][0]["fields"][0]["evidence"][0] = {"ref": "s8", "quote": "   ", "role_hint": "row"}
    ws_report = diagnose_extraction_envelope(wrap_gemini_wire_envelope(ws_payload), ctx)
    assert (ws_report.outcome, ws_report.reason) == ("PARTIAL", "invalid_reference")
    assert any(
        d.stage == "quote_grounding"
        and d.path == "$.events[0].fields[0].evidence[0].quote"
        and d.reason == "empty_quote"
        for d in ws_report.diagnostics
    )

    # Duplicate event_id is rejected with exact path
    dup_ev = deepcopy(minimal)
    dup_ev["events"].append(deepcopy(dup_ev["events"][0]))
    dup_ev_rep = diagnose_extraction_envelope(wrap_gemini_wire_envelope(dup_ev), ctx)
    assert (dup_ev_rep.outcome, dup_ev_rep.reason, dup_ev_rep.proposal) == ("INVALID", "schema", None)
    assert dup_ev_rep.diagnostics[0].stage == "schema_integrity"
    assert dup_ev_rep.diagnostics[0].path == "$.events[1].event_id"
    assert dup_ev_rep.diagnostics[0].reason == "duplicate_event_id"

    # Duplicate link_id is rejected with exact path
    dup_lk = deepcopy(minimal)
    dup_lk["links"].append(deepcopy(dup_lk["links"][0]))
    dup_lk_rep = diagnose_extraction_envelope(wrap_gemini_wire_envelope(dup_lk), ctx)
    assert (dup_lk_rep.outcome, dup_lk_rep.reason, dup_lk_rep.proposal) == ("INVALID", "schema", None)
    assert dup_lk_rep.diagnostics[0].stage == "schema_integrity"
    assert dup_lk_rep.diagnostics[0].path == "$.links[1].link_id"
    assert dup_lk_rep.diagnostics[0].reason == "duplicate_link_id"

    # Field evidence > 8 and link evidence > 8 trigger PARTIAL + bound_exceeded (never silent slice)
    nine_spans = _extract_payload(t2_06_cases["t2_06_evidence_9"])["events"][0]["evidence"]
    assert len(nine_spans) == 9
    ev_overflow = deepcopy(minimal)
    ev_overflow["events"][0]["fields"][0]["evidence"] = deepcopy(nine_spans)
    ev_overflow["links"][0]["evidence"] = deepcopy(nine_spans)
    ov_rep = diagnose_extraction_envelope(wrap_gemini_wire_envelope(ev_overflow), ctx)
    assert (ov_rep.outcome, ov_rep.reason) == ("PARTIAL", "bound_exceeded")
    assert ov_rep.proposal is not None
    assert len(ov_rep.proposal.events[0].fields[0].evidence) == 8
    assert len(ov_rep.proposal.links[0].evidence) == 8
    assert set(ov_rep.omitted_ranges) == {
        "events[0].fields[0].evidence[8:9]",
        "links[0].evidence[8:9]",
    }

    # Truncated JSON with finishReason='STOP' reports json_decode stage & truncated_json reason
    trunc_stop_env = wrap_gemini_wire_envelope('{"events":[{"event_id":"e1"')
    trunc_stop_rep = diagnose_extraction_envelope(trunc_stop_env, ctx)
    assert (trunc_stop_rep.outcome, trunc_stop_rep.reason, trunc_stop_rep.proposal) == ("INVALID", "schema", None)
    assert trunc_stop_rep.diagnostics[0].stage == "json_decode"
    assert trunc_stop_rep.diagnostics[0].path == "$"
    assert trunc_stop_rep.diagnostics[0].reason == "truncated_json"

    # Explanation duplicate hypothesis_id & supporting_fact_ids > 16 report exact stage/path
    exp_base = json.loads(
        t2_06_cases["t2_06_explain_hypotheses_6"].spec.model_explain_envelope["candidates"][0]["content"]["parts"][0]["text"]
    )
    dup_hyp = deepcopy(exp_base)
    dup_hyp["hypotheses"] = dup_hyp["hypotheses"][:2]
    dup_hyp["hypotheses"][1]["hypothesis_id"] = dup_hyp["hypotheses"][0]["hypothesis_id"]
    dup_hyp_rep = diagnose_explanation_envelope(wrap_gemini_wire_envelope(dup_hyp))
    assert (dup_hyp_rep.outcome, dup_hyp_rep.reason, dup_hyp_rep.proposal) == ("INVALID", "schema", None)
    assert dup_hyp_rep.diagnostics[0].stage == "schema_integrity"
    assert dup_hyp_rep.diagnostics[0].path == "$.hypotheses[1].hypothesis_id"
    assert dup_hyp_rep.diagnostics[0].reason == "duplicate_hypothesis_id"

    too_many_fids = deepcopy(exp_base)
    too_many_fids["hypotheses"] = too_many_fids["hypotheses"][:1]
    too_many_fids["hypotheses"][0]["supporting_fact_ids"] = [f"fact:{i}" for i in range(1, 18)]
    fids_rep = diagnose_explanation_envelope(wrap_gemini_wire_envelope(too_many_fids))
    assert (fids_rep.outcome, fids_rep.reason, fids_rep.proposal) == ("INVALID", "bound_exceeded", None)
    assert fids_rep.diagnostics[0].stage == "local_bounds"
    assert fids_rep.diagnostics[0].path == "$.hypotheses[0].supporting_fact_ids"
    assert (fids_rep.diagnostics[0].limit, fids_rep.diagnostics[0].actual_count) == (16, 17)
    assert fids_rep.diagnostics[0].omitted_range == "hypotheses[0].supporting_fact_ids[16:17]"


def test_dropped_or_omitted_events_prune_dangling_links_and_alternatives(
    t2_06_cases: dict[str, MaterializedT2Case],
):
    base_case = t2_06_cases["t2_06_minimal_envelope"]
    ctx = base_case.context
    minimal = _extract_payload(base_case)

    # Case A: Event dropped due to unresolved evidence -> links referencing it MUST be pruned
    payload_drop = deepcopy(minimal)
    dropped_event = deepcopy(payload_drop["events"][0])
    dropped_event["event_id"] = "m_ev_dropped"
    dropped_event["evidence"] = [{"ref": "s999", "quote": "nonexistent", "role_hint": "row"}]
    dropped_event["fields"] = []
    payload_drop["events"].append(dropped_event)
    payload_drop["links"] = [
        # Valid link (m_ev_001 survives, G1 is external scope)
        {
            "link_id": "m_lk_keep",
            "from_event": "m_ev_001",
            "to_event": "G1",
            "relation": "result_for_request",
            "evidence": deepcopy(minimal["links"][0]["evidence"]),
            "alternatives": ["m_ev_dropped", "alt_external"],
            "missing_keys": [],
        },
        # Dangling from_event referencing dropped event
        {
            "link_id": "m_lk_dangle_from",
            "from_event": "m_ev_dropped",
            "to_event": "G1",
            "relation": "result_for_request",
            "evidence": deepcopy(minimal["links"][0]["evidence"]),
            "alternatives": [],
            "missing_keys": [],
        },
        # Dangling to_event referencing dropped event
        {
            "link_id": "m_lk_dangle_to",
            "from_event": "m_ev_001",
            "to_event": "m_ev_dropped",
            "relation": "result_revision_of",
            "evidence": deepcopy(minimal["links"][0]["evidence"]),
            "alternatives": [],
            "missing_keys": [],
        },
    ]

    rep_a = diagnose_extraction_envelope(wrap_gemini_wire_envelope(payload_drop), ctx)
    assert rep_a.outcome == "PARTIAL"
    assert isinstance(rep_a.proposal, ProposalBundle)
    assert [e.event_id for e in rep_a.proposal.events] == ["m_ev_001"]
    assert [lk.link_id for lk in rep_a.proposal.links] == ["m_lk_keep"]
    # Dropped event also pruned from surviving link's alternatives
    assert rep_a.proposal.links[0].alternatives == ["alt_external"]
    dangling_diags = [d for d in rep_a.diagnostics if d.reason == "dangling_event_reference"]
    assert {d.path for d in dangling_diags} == {
        "$.links[0].alternatives",
        "$.links[1]",
        "$.links[2]",
    }
    assert all(d.stage == "reference_integrity" and d.missing_event_ids == ["m_ev_dropped"] for d in dangling_diags)

    # Case B: Event omitted by 128-event overflow -> link referencing 129th event MUST be pruned
    payload_129 = _extract_payload(t2_06_cases["t2_06_events_129"])
    payload_129["links"] = [
        {
            "link_id": "m_lk_ev_001",
            "from_event": "m_ev_001",
            "to_event": "G1",
            "relation": "result_for_request",
            "evidence": deepcopy(minimal["links"][0]["evidence"]),
            "alternatives": [],
            "missing_keys": [],
        },
        {
            "link_id": "m_lk_ev_129",
            "from_event": "m_ev_129",
            "to_event": "G1",
            "relation": "result_for_request",
            "evidence": deepcopy(minimal["links"][0]["evidence"]),
            "alternatives": [],
            "missing_keys": [],
        },
    ]
    rep_b = diagnose_extraction_envelope(wrap_gemini_wire_envelope(payload_129), ctx)
    assert (rep_b.outcome, rep_b.reason) == ("PARTIAL", "bound_exceeded")
    assert isinstance(rep_b.proposal, ProposalBundle)
    assert len(rep_b.proposal.events) == 128
    assert [lk.link_id for lk in rep_b.proposal.links] == ["m_lk_ev_001"]
    assert any(
        d.stage == "reference_integrity"
        and d.path == "$.links[1]"
        and d.reason == "dangling_event_reference"
        and d.missing_event_ids == ["m_ev_129"]
        for d in rep_b.diagnostics
    )


# ---------------------------------------------------------------------------
# 3. Offline Replay Round-Trip & Tamper Rejection
# ---------------------------------------------------------------------------


def test_replay_round_trip_preserves_partial_bound_diagnostics_and_rejects_inconsistent_ok(
    t2_06_cases: dict[str, MaterializedT2Case],
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("M32R_OFFLINE_ONLY", "1")
    reset_provider_dispatch_stats()

    case = t2_06_cases["t2_06_fields_33"]
    assert case.spec.model_extract_envelope is not None
    outcome, reason, bundle, unresolved = parse_extraction_envelope(case.spec.model_extract_envelope, case.context)
    assert (outcome, reason) == ("PARTIAL", "bound_exceeded")
    assert bundle is not None

    vis = case.context.visible_digest()
    rules = canonical_digest({})
    raw_sha = sha256(canonical_bytes(case.spec.model_extract_envelope)).hexdigest()
    pkt = {
        "operation": "extract",
        "visible_digest": vis,
        "rules_digest": rules,
        "receipt": {
            "call_id": "t2-06-fields-33",
            "study_key": "k-fields-33",
            "model_version": DEFAULT_MODEL,
            "outcome": outcome,
            "reason": reason,
            "halt": False,
            "calls": 0,
            "raw_sha256": raw_sha,
            "visible_digest": vis,
            "rules_digest": rules,
        },
        "proposal": bundle.model_dump(mode="json"),
        "unresolved": unresolved,
    }
    pkt["packet_checksum"] = _packet_checksum(pkt)

    replayed, meta = replay_recorded_proposal(pkt, vis, rules)
    assert replayed == bundle
    assert meta["live_calls"] == 0
    assert meta["usable"] is True
    assert meta["replay_reason"] == "replayed_partial"
    assert meta["bound_exceeded"] is True
    assert meta["omitted_ranges"] == ["events[0].fields[32:33]"]
    assert meta["offline_guard_active"] is True
    assert meta["live_network_calls_observed"] == 0

    # A packet claiming outcome='OK' while carrying unresolved diagnostics MUST be rejected
    bad_ok_pkt = deepcopy(pkt)
    bad_ok_pkt.pop("packet_checksum")
    bad_ok_pkt["receipt"]["outcome"] = "OK"
    bad_ok_pkt["receipt"]["reason"] = ""
    bad_ok_pkt["packet_checksum"] = _packet_checksum(bad_ok_pkt)
    with pytest.raises(ValueError, match="OK outcome with non-empty unresolved"):
        replay_recorded_proposal(bad_ok_pkt, vis, rules)

    # Even with reason='empty_candidate', hiding bound_exceeded or non-empty events MUST be rejected
    spoof_empty_pkt = deepcopy(bad_ok_pkt)
    spoof_empty_pkt.pop("packet_checksum")
    spoof_empty_pkt["receipt"]["reason"] = "empty_candidate"
    spoof_empty_pkt["packet_checksum"] = _packet_checksum(spoof_empty_pkt)
    with pytest.raises(ValueError, match="OK outcome with non-empty unresolved"):
        replay_recorded_proposal(spoof_empty_pkt, vis, rules)

    # Paired valid explicit empty-candidate control (0 events, 0 links, only empty_bundle diagnostic) replays cleanly
    empty_ctrl_pkt = {
        "operation": "extract",
        "visible_digest": vis,
        "rules_digest": rules,
        "receipt": {
            "call_id": "t2-06-empty-ctrl",
            "study_key": "k-empty-ctrl",
            "model_version": DEFAULT_MODEL,
            "outcome": "OK",
            "reason": "empty_candidate",
            "halt": False,
            "calls": 0,
            "raw_sha256": raw_sha,
            "visible_digest": vis,
            "rules_digest": rules,
        },
        "proposal": {"events": [], "links": [], "notes": []},
        "unresolved": [{"stage": "schema_integrity", "path": "$", "reason": "empty_bundle"}],
    }
    empty_ctrl_pkt["packet_checksum"] = _packet_checksum(empty_ctrl_pkt)
    empty_bundle, empty_meta = replay_recorded_proposal(empty_ctrl_pkt, vis, rules)
    assert empty_bundle == ProposalBundle(events=[], links=[], notes=[])
    assert empty_meta["usable"] is True and empty_meta["live_calls"] == 0

    # Duplicate event_id in replayed proposal MUST be rejected
    dup_replay_pkt = deepcopy(pkt)
    dup_replay_pkt.pop("packet_checksum")
    dup_replay_pkt["proposal"]["events"].append(deepcopy(dup_replay_pkt["proposal"]["events"][0]))
    dup_replay_pkt["packet_checksum"] = _packet_checksum(dup_replay_pkt)
    with pytest.raises(ValueError, match="duplicate event_id"):
        replay_recorded_proposal(dup_replay_pkt, vis, rules)

    # Explanation replay: 6 hypotheses OK vs 7 hypotheses INVALID (bound_exceeded)
    exp_6 = t2_06_cases["t2_06_explain_hypotheses_6"].spec.model_explain_envelope
    exp_7 = t2_06_cases["t2_06_explain_hypotheses_7"].spec.model_explain_envelope
    assert exp_6 is not None and exp_7 is not None
    rep_6 = diagnose_explanation_envelope(exp_6)
    rep_7 = diagnose_explanation_envelope(exp_7)
    facts_digest = "a" * 64
    exp_vis = "b" * 64

    pkt_6 = {
        "operation": "explain",
        "facts_digest": facts_digest,
        "visible_digest": exp_vis,
        "receipt": {
            "call_id": "t2-exp-6",
            "study_key": "k-exp-6",
            "model_version": DEFAULT_MODEL,
            "outcome": rep_6.outcome,
            "reason": rep_6.reason,
            "halt": False,
            "raw_sha256": "c" * 64,
            "visible_digest": exp_vis,
        },
        "proposal": rep_6.proposal.model_dump(mode="json") if rep_6.proposal else None,
        "unresolved": [],
    }
    pkt_6["packet_checksum"] = _packet_checksum(pkt_6)
    replayed_6, meta_6 = replay_recorded_explanation(pkt_6, facts_digest, expected_visible_digest=exp_vis)
    assert replayed_6 == rep_6.proposal
    assert meta_6["usable"] is True
    assert meta_6["live_calls"] == 0

    pkt_7 = {
        "operation": "explain",
        "facts_digest": facts_digest,
        "visible_digest": exp_vis,
        "receipt": {
            "call_id": "t2-exp-7",
            "study_key": "k-exp-7",
            "model_version": DEFAULT_MODEL,
            "outcome": rep_7.outcome,
            "reason": rep_7.reason,
            "halt": False,
            "raw_sha256": "d" * 64,
            "visible_digest": exp_vis,
        },
        "proposal": None,
        "unresolved": [d.to_unresolved_entry() for d in rep_7.diagnostics],
    }
    pkt_7["packet_checksum"] = _packet_checksum(pkt_7)
    replayed_7, meta_7 = replay_recorded_explanation(pkt_7, facts_digest, expected_visible_digest=exp_vis)
    assert replayed_7 is None
    assert meta_7["usable"] is False
    assert meta_7["replay_reason"] == "bound_exceeded"
    assert meta_7["omitted_ranges"] == ["hypotheses[6:7]"]
    assert meta_7["live_calls"] == 0

    stats = get_provider_dispatch_stats()
    assert stats["live_network_calls"] == 0
    assert stats["recorded_replays"] >= 2


# ---------------------------------------------------------------------------
# 4. Schema Alignment & T2-04 Omitted-Rules Boundary in prompts.py
# ---------------------------------------------------------------------------


def test_prompts_wire_schemas_align_with_contracts_and_preserve_omitted_rules_boundary(
    t2_06_cases: dict[str, MaterializedT2Case],
):
    alignment = verify_wire_schema_alignment()
    assert alignment["aligned"] is True
    assert EXTRACTION_LOCAL_BOUNDS["events"] == 128
    assert EXTRACTION_LOCAL_BOUNDS["links"] == 128
    assert EXTRACTION_LOCAL_BOUNDS["notes"] == 32
    assert EXTRACTION_LOCAL_BOUNDS["event_fields"] == 32
    assert EXTRACTION_LOCAL_BOUNDS["evidence_spans"] == 8
    assert EXTRACTION_LOCAL_BOUNDS["link_alternatives"] == 16
    assert EXTRACTION_LOCAL_BOUNDS["link_missing_keys"] == 16
    assert EXPLANATION_LOCAL_BOUNDS["hypotheses"] == 6
    assert EXPLANATION_LOCAL_BOUNDS["supporting_fact_ids_max"] == 16
    assert EXPLANATION_LOCAL_BOUNDS["contrary_fact_ids_max"] == 16
    assert EXTRACTION_WIRE_SCHEMA["required"] == ["events", "links", "notes"]
    assert EXPLANATION_WIRE_SCHEMA["required"] == ["summary", "first_discrepancy_note", "hypotheses", "next_check"]

    ctx = t2_06_cases["t2_06_minimal_envelope"].context
    req_empty = build_extraction_request(ctx, rules_payload={})
    req_none = build_extraction_request(ctx, rules_payload=None)
    assert req_empty["request_digest"] == req_none["request_digest"]
    assert req_empty["rules_digest"] == canonical_digest({})
    decoded_empty = json.loads(req_empty["body"]["contents"][0]["parts"][0]["text"])
    assert decoded_empty["reference_clauses"] == {}

    req_with_rules = build_extraction_request(
        ctx,
        rules_payload={"GU2R-05": {"meaning": "Whole-leg quantity check", "evidence": ["readback"]}},
    )
    diff = diff_extraction_prompt_digests(req_with_rules, req_empty)
    assert diff["prompt_changed"] is True
    assert diff["rules_omitted_in_current"] is True
    assert diff["changed_fields"] == ["request_digest", "rules_digest"]


# ---------------------------------------------------------------------------
# 5. Zero-Live-Call Offline Guard & Verifiable Counter
# ---------------------------------------------------------------------------


def test_offline_guard_blocks_all_send_entry_points_and_tracks_verifiable_counters(
    tmp_path: Path,
    t2_06_cases: dict[str, MaterializedT2Case],
    monkeypatch: pytest.MonkeyPatch,
):
    case = t2_06_cases["t2_06_minimal_envelope"]
    ctx = case.context
    ledger = tmp_path / "offline_ledger.sqlite"

    # First seed one completed ledger entry offline via MockTransport (with guard temporarily off)
    monkeypatch.delenv("M32R_OFFLINE_ONLY", raising=False)
    reset_provider_dispatch_stats()
    raw_reply = canonical_bytes(case.spec.model_extract_envelope)
    mock_wire = httpx.MockTransport(lambda _req: httpx.Response(200, content=raw_reply))
    seed_dispatcher = GeminiDispatcher(ledger, api_key="synthetic-test-key", wire=mock_wire)
    seeded = seed_dispatcher.dispatch_extraction(study_key="seed:cached", context=ctx, rules_payload={})
    assert seeded.receipt.outcome == "OK"
    assert get_provider_dispatch_stats()["live_network_calls"] == 0
    assert get_provider_dispatch_stats()["mock_transport_calls"] == 1

    # Now enable M32R_OFFLINE_ONLY=1 -> ALL send entry points must block with DispatchOfflineError!
    monkeypatch.setenv("M32R_OFFLINE_ONLY", "1")
    assert is_offline_only() is True
    offline_dispatcher = GeminiDispatcher(ledger, api_key="synthetic-test-key", wire=None)

    # Cached completed key still rehydrates read-only with 0 network calls
    rehydrated = offline_dispatcher.dispatch_extraction(study_key="seed:cached", context=ctx, rules_payload={})
    assert rehydrated.receipt.from_ledger is True
    assert rehydrated.proposal == seeded.proposal

    # Uncached extraction dispatch is blocked before ledger reservation or network I/O
    with pytest.raises(DispatchOfflineError) as exc_info:
        offline_dispatcher.dispatch_extraction(study_key="blocked:extract", context=ctx, rules_payload={})
    assert isinstance(exc_info.value, DispatchIneligibleError)

    # Uncached explanation dispatch is blocked
    with pytest.raises(DispatchOfflineError):
        offline_dispatcher.dispatch_explanation(
            study_key="blocked:explain",
            frozen_facts_payload={
                "facts_digest": "a" * 64,
                "coverage": "complete",
                "facts": [{"fact_id": "f1", "value": "7"}],
            },
        )

    # Direct PinnedGeminiTransport send is blocked
    req = build_extraction_request(ctx, rules_payload={})
    endpoint = f"{ORIGIN}/{API_VERSION}/models/{DEFAULT_MODEL}:generateContent"
    transport = PinnedGeminiTransport(
        mock_wire,
        model=DEFAULT_MODEL,
        api_key="synthetic-test-key",
        expected_body=req["body"],
        before_send=lambda: None,
    )
    with pytest.raises(DispatchOfflineError):
        transport.handle_request(
            httpx.Request("POST", endpoint, headers={"x-goog-api-key": "synthetic-test-key"}, json=req["body"])
        )

    # Direct call_gemini_sdk entry is blocked
    with httpx.Client(transport=mock_wire) as client, pytest.raises(DispatchOfflineError):
        call_gemini_sdk(client, model=DEFAULT_MODEL, body=req["body"], api_key="synthetic-test-key")

    stats = get_provider_dispatch_stats()
    assert stats["offline_only_env"] is True
    assert stats["live_network_calls"] == 0
    assert stats["offline_blocked_calls"] >= 4


# ---------------------------------------------------------------------------
# 6. Harness Environment Configurability (No Hardcoded Old Paths or Digests)
# ---------------------------------------------------------------------------


def test_harness_removes_hardcoded_old_paths_and_resolves_env_and_pack_digest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    sr_source = inspect.getsource(service_runner)
    ra_source = inspect.getsource(run_historical_ra)
    for forbidden in ("Cy2dWPRX", "bc20ab469f90252ce3b9a481e13dd8cf9161f60d4a16f279573d6d340a46ec2b"):
        assert forbidden not in sr_source, f"Hardcoded legacy token {forbidden!r} still in service_runner.py"
        assert forbidden not in ra_source, f"Hardcoded legacy token {forbidden!r} still in run_historical_ra.py"

    assert service_runner.DEFAULT_PACK_DIGEST == give_up_pack.PACK_DIGEST

    # Resolve from M32R_LAB_DIR
    custom_lab = tmp_path / "t2_lab"
    monkeypatch.setenv("M32R_LAB_DIR", str(custom_lab))
    monkeypatch.delenv("M32R_PG32R", raising=False)
    lab_dir, helper = service_runner.resolve_pg32r_paths()
    assert lab_dir == custom_lab
    assert helper == custom_lab / "bin" / "pg32r"

    # Resolve from M32R_PG32R alone
    alt_lab = tmp_path / "alt_lab"
    alt_helper = alt_lab / "bin" / "pg32r"
    monkeypatch.delenv("M32R_LAB_DIR", raising=False)
    monkeypatch.setenv("M32R_PG32R", str(alt_helper))
    lab_dir2, helper2 = service_runner.resolve_pg32r_paths()
    assert helper2 == alt_helper
    assert lab_dir2 == alt_lab.resolve()

    # Explicit arguments override env vars
    explicit_lab = tmp_path / "explicit_lab"
    explicit_helper = explicit_lab / "bin" / "pg32r"
    lab_dir3, helper3 = service_runner.resolve_pg32r_paths(lab_dir=explicit_lab, pg32r_bin=explicit_helper)
    assert (lab_dir3, helper3) == (explicit_lab, explicit_helper)

    # run_historical_ra exposes matching dynamic resolver without hardcoded old paths
    ra_lab, ra_helper = run_historical_ra.resolve_pg32r_paths()
    assert ra_helper == alt_helper
    assert ra_lab == alt_lab.resolve()


# ---------------------------------------------------------------------------
# 7. T2-04 B3b: Service Replay fetch_proposals Context-Scoped Rules Digest
# ---------------------------------------------------------------------------


def test_fetch_proposals_scopes_expected_rules_digest_by_context_for_if_vs_fx_mixed_unknown_ccd(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    from types import SimpleNamespace

    from rp_analyzer_agent.m32r.provider import fetch_proposals
    from rp_analyzer_agent.m32r.workflow import rules_payload_for_arm
    from rp_analyzer_quality.m32r.producer.t2_pack import build_t2_case_specs, materialize_t2_case

    specs = {s.case_id: s for s in build_t2_case_specs()}
    project = SimpleNamespace(
        environment="m32r",
        lab_mode="replay_service",
        domain_digest=give_up_pack.PACK_DIGEST,
        m32r_arm="R-D",
    )

    monkeypatch.delenv("M32R_REPLAY_PACKET", raising=False)
    monkeypatch.delenv("M32R_REPLAY_DIR", raising=False)

    # Pure IF context expects reviewed IF rules digest
    if_case = materialize_t2_case(specs["t2_04_if_in_scope"])
    if_expected_rules = canonical_digest(
        rules_payload_for_arm("R-D", give_up_pack.PACK_DIGEST, context=if_case.wire_context)
    )
    assert if_expected_rules != canonical_digest({})
    _, if_meta = fetch_proposals(if_case.wire_context, arm="R-D", project=project)
    assert if_meta["rules_digest"] == if_expected_rules
    assert if_meta["live_calls"] == 0

    # Out-of-scope / mixed / unknown / CCD contexts MUST expect empty rules digest {}
    empty_rules_digest = canonical_digest({})
    for case_id in (
        "t2_04_fx_only",
        "t2_04_fx_with_if_neighbor",
        "t2_04_unknown_product",
        "t2_05_ccd_regression_suspended_cancelled",
    ):
        mat = materialize_t2_case(specs[case_id])
        _, meta_none = fetch_proposals(mat.wire_context, arm="R-D", project=project)
        assert meta_none["rules_digest"] == empty_rules_digest, case_id
        assert meta_none["live_calls"] == 0

    # FX rules-omitted packet replays cleanly; legacy IF-rules packet on FX is rejected
    fx_case = materialize_t2_case(specs["t2_04_fx_only"])
    assert fx_case.spec.model_extract_envelope is not None
    out, reason, bundle, unres = parse_extraction_envelope(
        fx_case.spec.model_extract_envelope, fx_case.wire_context
    )
    assert (out, reason, unres) == ("OK", "", [])
    assert bundle is not None

    def _write_pkt(filename: str, r_digest: str) -> Path:
        pkt = {
            "operation": "extract",
            "visible_digest": fx_case.wire_context.visible_digest(),
            "rules_digest": r_digest,
            "receipt": {
                "call_id": f"call-{filename}",
                "study_key": f"key-{filename}",
                "model_version": DEFAULT_MODEL,
                "outcome": "OK",
                "reason": "",
                "halt": False,
                "calls": 0,
                "raw_sha256": sha256(canonical_bytes(fx_case.spec.model_extract_envelope)).hexdigest(),
                "visible_digest": fx_case.wire_context.visible_digest(),
                "rules_digest": r_digest,
            },
            "proposal": bundle.model_dump(mode="json"),
            "unresolved": [],
        }
        pkt["packet_checksum"] = _packet_checksum(pkt)
        p = tmp_path / filename
        p.write_text(json.dumps(pkt), encoding="utf-8")
        return p

    omitted_pkt = _write_pkt("fx_omitted.json", empty_rules_digest)
    monkeypatch.setenv("M32R_REPLAY_PACKET", str(omitted_pkt))
    replayed, meta = fetch_proposals(fx_case.wire_context, arm="R-D", project=project)
    assert replayed == bundle
    assert meta["usable"] is True
    assert meta["live_calls"] == 0

    legacy_if_pkt = _write_pkt("fx_legacy_if.json", if_expected_rules)
    monkeypatch.setenv("M32R_REPLAY_PACKET", str(legacy_if_pkt))
    with pytest.raises(ValueError, match="rules_digest mismatch"):
        fetch_proposals(fx_case.wire_context, arm="R-D", project=project)
