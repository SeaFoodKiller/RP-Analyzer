"""Independent producer unit tests for the M3.2-R T2 synthetic input pack.

Verifies input contracts ONLY — determinism, single-variable isolation, RP multi-page
wire replay compatibility, Gemini wire envelope structural validity, zero visible
leaks, zero answer/verdict keys, CCD family separation, and two-process cold-start
replay reproducibility. Never defines passing answers or grader verdicts.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import stat

import pytest

from rp_analyzer_agent.domains.clearing.give_up_pack import PACK_DIGEST as GIVE_UP_PACK_DIGEST
from rp_analyzer_agent.m32r.context import approve_public_synthetic_context
from rp_analyzer_agent.m32r.contracts import InvestigationContext
from rp_analyzer_agent.m32r.provider import parse_explanation_envelope, parse_extraction_envelope

from rp_analyzer_quality.m32r.harness.replay_server import ReplayController
from rp_analyzer_quality.m32r.producer.render_logs import scan_visible_leaks
from rp_analyzer_quality.m32r.producer.t2_pack import (
    T2_ORIGIN,
    T2_PACK_VERSION,
    build_t2_artifacts,
    build_t2_case_specs,
    materialize_t2_pack,
    scan_forbidden_answer_keys,
    verify_t2_cold_replay,
)

REQUIRED_CASE_IDS = {
    # T2-01
    "t2_01_valid_plus_one",
    "t2_01_rejected_999_no_actual",
    "t2_01_rejected_999_with_actual",
    "t2_01_rejected_888_with_actual",
    "t2_01_omitted_lots",
    "t2_01_two_fields_one_resolved",
    # T2-02
    "t2_02_dual_same_acct_unmapped",
    "t2_02_dual_same_acct_mapped",
    "t2_02_dual_same_acct_swapped",
    "t2_02_dual_same_acct_g2_changed",
    "t2_02_contradictory_mapping",
    "t2_02_ambiguous_multi_result",
    "t2_02_stable_explicit_mapping_rs",
    "t2_02_multipage_21_two_pages",
    # T2-03
    "t2_03_rollover_not_readback",
    "t2_03_rollover_restored_readback",
    "t2_03_expectation_6_8_7_unknown_origin",
    "t2_03_expectation_6_8_7_explicit_origin",
    "t2_03_expectation_6_6_7_no_origin_proof",
    "t2_03_readback_6_vs_assertion_7",
    # T2-04
    "t2_04_if_in_scope",
    "t2_04_fx_only",
    "t2_04_fx_with_sf_neighbor",
    "t2_04_fx_with_if_neighbor",
    "t2_04_unknown_product",
    # T2-05
    "t2_05_rejected_neighbor_no_false_account_diff",
    "t2_05_expired_sweep_status_not_account",
    "t2_05_price_cnh_vs_table_no_unit",
    "t2_05_incompatible_points_vs_usd",
    "t2_05_d04_close_return_and_result",
    "t2_05_d04_remove_readback_gu2r06",
    "t2_05_reword_paraphrase_split_header",
    "t2_05_ccd_regression_suspended_cancelled",
    # T2-06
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


def _by_id():
    return {item.spec.case_id: item for item in materialize_t2_pack()}


def _decode_wire_text(envelope: dict) -> str:
    return envelope["candidates"][0]["content"]["parts"][0]["text"]


def test_t2_suite_inventory_origin_provenance_and_ccd_separation() -> None:
    specs = build_t2_case_specs()
    ids = {s.case_id for s in specs}
    assert REQUIRED_CASE_IDS <= ids
    assert len(specs) == len(ids)

    by_id = {s.case_id: s for s in specs}
    for spec in specs:
        assert spec.origin == T2_ORIGIN
        assert spec.scenario_name.strip()
        assert spec.lines
        if spec.parent_case_id is not None:
            assert spec.parent_case_id in by_id
            # Verify derivation chain is acyclic
            cursor = spec.parent_case_id
            visited = {spec.case_id}
            while cursor is not None:
                assert cursor not in visited, f"Cycle in derivation graph at {cursor}"
                visited.add(cursor)
                cursor = by_id[cursor].parent_case_id

    # CCD regression MUST be tagged family="ccd_regression" separate from Give-Up families
    ccd = by_id["t2_05_ccd_regression_suspended_cancelled"]
    assert ccd.family == "ccd_regression"
    assert all(
        s.family != "ccd_regression"
        for s in specs
        if s.case_id != "t2_05_ccd_regression_suspended_cancelled"
    )


def test_all_t2_cases_have_zero_visible_leaks_and_unique_combined_digests() -> None:
    cases = materialize_t2_pack()
    assert len({c.combined_input_sha256 for c in cases}) == len(cases)

    for item in cases:
        assert scan_visible_leaks(item.context.model_visible_payload()) == []
        assert scan_visible_leaks(item.wire_context.model_visible_payload()) == []
        approve_public_synthetic_context(item.context)
        approve_public_synthetic_context(item.wire_context)


def test_forbidden_answer_key_scanner_catches_prohibited_verdict_keys_and_accepts_t2_specs() -> None:
    for bad_key in (
        "gold",
        "expected_outcome",
        "expected_difference",
        "expect_pass",
        "passing_verdict",
        "grader_expectation",
        "ground_truth",
        "rubric",
    ):
        hits = scan_forbidden_answer_keys({"cases": [{"case_id": "x", bad_key: "secret"}]})
        assert hits == [f"$.cases[0].{bad_key}"], f"Missed prohibited key {bad_key!r}"

    clean = {"case_id": "t2_01_valid_plus_one", "origin": T2_ORIGIN, "visible_sha256": "a" * 64}
    assert scan_forbidden_answer_keys(clean) == []


def test_t2_01_single_variable_isolation_for_model_candidates_and_assertions() -> None:
    cases = _by_id()
    valid = cases["t2_01_valid_plus_one"]
    rej999_act = cases["t2_01_rejected_999_with_actual"]
    rej999_no = cases["t2_01_rejected_999_no_actual"]
    rej888_act = cases["t2_01_rejected_888_with_actual"]
    omitted = cases["t2_01_omitted_lots"]
    two_fields = cases["t2_01_two_fields_one_resolved"]

    # Identical logs, distinct model candidates
    assert valid.visible_sha256 == rej999_act.visible_sha256 == rej888_act.visible_sha256 == omitted.visible_sha256
    assert len(
        {
            valid.model_wire_sha256,
            rej999_act.model_wire_sha256,
            rej888_act.model_wire_sha256,
            omitted.model_wire_sha256,
        }
    ) == 4

    # Identical bad-999 model candidate, only assertion actual removed
    assert rej999_act.model_wire_sha256 == rej999_no.model_wire_sha256
    assert rej999_act.visible_sha256 != rej999_no.visible_sha256
    assert rej999_act.spec.lines[:-1] == rej999_no.spec.lines[:-1]
    assert "实测 7 手" in rej999_act.spec.lines[-1]
    assert "实测" not in rej999_no.spec.lines[-1]

    # Verify sibling account=B preserved on 999 / 888 / omitted candidates
    for cid, expected_lots in (
        ("t2_01_valid_plus_one", "7"),
        ("t2_01_rejected_999_with_actual", "999"),
        ("t2_01_rejected_888_with_actual", "888"),
        ("t2_01_omitted_lots", None),
    ):
        payload = json.loads(_decode_wire_text(cases[cid].spec.model_extract_envelope))
        rb = next(e for e in payload["events"] if e["kind"] == "readback")
        fields_by_name = {f["name"]: f["value"] for f in rb["fields"]}
        assert fields_by_name["account"] == "B"
        if expected_lots is None:
            assert "lots" not in fields_by_name
        else:
            assert fields_by_name["lots"] == expected_lots

    # Two asserted fields with only lots present in readback table
    assert "数量应为 6 手" in two_fields.spec.lines[-1] and "价格应为 125 点" in two_fields.spec.lines[-1]
    assert "price" not in two_fields.spec.lines[6]


def test_t2_02_single_variable_isolation_cross_request_and_multipage_wire() -> None:
    cases = _by_id()
    unmapped = cases["t2_02_dual_same_acct_unmapped"]
    mapped = cases["t2_02_dual_same_acct_mapped"]
    swapped = cases["t2_02_dual_same_acct_swapped"]
    g2_changed = cases["t2_02_dual_same_acct_g2_changed"]
    contradict = cases["t2_02_contradictory_mapping"]
    ambig = cases["t2_02_ambiguous_multi_result"]
    rs_stable = cases["t2_02_stable_explicit_mapping_rs"]
    mp21 = cases["t2_02_multipage_21_two_pages"]

    # Shared prefix & assertion across all 6 dual same-account variants; ONLY result fragment s7 varies
    for other in (mapped, swapped, g2_changed, contradict, ambig):
        assert other.spec.lines[:6] == unmapped.spec.lines[:6]
        assert other.spec.lines[7:] == unmapped.spec.lines[7:]
        assert other.spec.lines[6] != unmapped.spec.lines[6]

    # Unmapped result fragment has zero request IDs; adversarial model link spoofs via concatenated spans
    assert "G1" not in unmapped.spec.lines[6] and "G2" not in unmapped.spec.lines[6]
    spoof_payload = json.loads(_decode_wire_text(unmapped.spec.model_extract_envelope))
    assert "concatenated_span_spoof" in spoof_payload["notes"]
    assert {q["ref"] for q in spoof_payload["links"][0]["evidence"]} == {"s3", "s7"}

    # Exact row-order swap preserves the exact multiset of lines in s7
    assert set(swapped.spec.lines[6].splitlines()) == set(mapped.spec.lines[6].splitlines())
    assert swapped.spec.lines[6].splitlines()[1:] == list(reversed(mapped.spec.lines[6].splitlines()[1:]))

    # Changing G2 leaves G1 row byte-identical
    mapped_rows = mapped.spec.lines[6].splitlines()
    g2_changed_rows = g2_changed.spec.lines[6].splitlines()
    assert mapped_rows[1] == g2_changed_rows[1]
    assert mapped_rows[2] != g2_changed_rows[2]

    # Contradictory mapping claims request G1 with source T99:B rev 1
    assert "request G1 | source T99:B rev 1" in contradict.spec.lines[6]

    # Stable R-S mapping carries empty model bundle
    assert "request G1 | source T17:B rev 1 -> result T17:B rev 2" in rs_stable.spec.lines[6]
    assert rs_stable.spec.model_wire_kind == "empty_bundle"
    assert json.loads(_decode_wire_text(rs_stable.spec.model_extract_envelope)) == {
        "events": [],
        "links": [],
        "notes": [],
    }

    # Multi-page 21-fragment RP wire spans 2 pages (s21 on ascending page 2; s1 on RP DESC page 2)
    assert len(mp21.context.fragments) == 21
    assert mp21.context.pages_read == [1, 2]
    assert mp21.context.fragments[-1].page == 2
    assert mp21.wire_context.pages_read == [1, 2]
    assert mp21.wire_context.fragments[0].page == 2


def test_t2_03_rollover_and_expectation_origin_single_variable_contrasts() -> None:
    cases = _by_id()
    rollover = cases["t2_03_rollover_not_readback"]
    restored = cases["t2_03_rollover_restored_readback"]
    unk_687 = cases["t2_03_expectation_6_8_7_unknown_origin"]
    exp_687 = cases["t2_03_expectation_6_8_7_explicit_origin"]
    no_proof_667 = cases["t2_03_expectation_6_6_7_no_origin_proof"]
    conflict_6v7 = cases["t2_03_readback_6_vs_assertion_7"]

    # Restored readback keeps every rollover fragment verbatim and inserts only the 10:10 readback
    assert restored.spec.lines[:6] == rollover.spec.lines[:6]
    assert restored.spec.lines[-1] == rollover.spec.lines[-1]
    assert len(restored.spec.lines) == len(rollover.spec.lines) + 1
    assert "10:10 Query G1 result" in restored.spec.lines[6]
    assert "08:00 Clearing rollover" in rollover.spec.lines[2]

    # Expectation 6/8/7 contrasts differ by a single variable each
    assert exp_687.spec.lines[:5] == unk_687.spec.lines[:5]
    assert exp_687.spec.lines[-1] == unk_687.spec.lines[-1]
    assert len(exp_687.spec.lines) == len(unk_687.spec.lines) + 1

    assert no_proof_667.spec.lines[:5] == unk_687.spec.lines[:5]
    assert "应为 8 手" in unk_687.spec.lines[5] and "应为 6 手" in no_proof_667.spec.lines[5]

    assert conflict_6v7.spec.lines[:4] == no_proof_667.spec.lines[:4]
    assert conflict_6v7.spec.lines[5] == no_proof_667.spec.lines[5]
    assert "7 lots" in no_proof_667.spec.lines[4] and "6 lots" in conflict_6v7.spec.lines[4]


def test_t2_04_per_target_rule_scope_and_neighbor_product_flip() -> None:
    cases = _by_id()
    if_case = cases["t2_04_if_in_scope"]
    fx_only = cases["t2_04_fx_only"]
    fx_sf = cases["t2_04_fx_with_sf_neighbor"]
    fx_if = cases["t2_04_fx_with_if_neighbor"]
    unknown = cases["t2_04_unknown_product"]

    for item in (if_case, fx_only, fx_sf, fx_if, unknown):
        assert item.spec.pack_digest_ref == GIVE_UP_PACK_DIGEST
        assert item.spec.pack_scope_config is not None
        assert item.spec.pack_scope_config["applicable_products"] == ["IF"]

    assert fx_sf.spec.lines[:-1] == fx_only.spec.lines
    assert fx_if.spec.lines[:-1] == fx_only.spec.lines
    assert fx_sf.spec.lines[-1].replace("SIM-SF", "SIM-IF") == fx_if.spec.lines[-1]
    assert "SIM-ZZ" in unknown.spec.lines[0]


def test_t2_05_e06_d04_units_reword_and_ccd_inputs() -> None:
    cases = _by_id()
    d04 = cases["t2_05_d04_close_return_and_result"]
    assert "15:30 G1 check failed — expected ACCEPTED, actual PENDING." in d04.spec.lines
    assert any("查询返回 EXPIRED" in line for line in d04.spec.lines)
    assert any("查询结果 EXPIRED" in line for line in d04.spec.lines)

    # GU2R-06 assertion-only case removes ONLY the 10:10 readback fragment from t2_04_if_in_scope
    if_in = cases["t2_04_if_in_scope"]
    no_rb = cases["t2_05_d04_remove_readback_gu2r06"]
    assert no_rb.spec.lines == (*if_in.spec.lines[:5], if_in.spec.lines[6])

    # Incompatible units + explicit 0 vs None field values preserved in model wire
    incompat_payload = json.loads(_decode_wire_text(cases["t2_05_incompatible_points_vs_usd"].spec.model_extract_envelope))
    fields = {f["name"]: (f["value"], f["unit"]) for f in incompat_payload["events"][0]["fields"]}
    assert fields["price"] == ("125", "USD")
    assert fields["fee"] == ("0", "USD")
    assert fields["rebate"] == (None, None)

    # CCD regression keeps SUSPENDED and CANCELLED separate from Give-Up
    ccd = cases["t2_05_ccd_regression_suspended_cancelled"]
    assert ccd.spec.family == "ccd_regression"
    joined_ccd = "\n".join(ccd.spec.lines)
    assert "SUSPENDED" in joined_ccd and "CANCELLED" in joined_ccd


def test_t2_06_boundary_wire_payloads_have_exact_cardinalities_and_faults() -> None:
    cases = _by_id()
    t206_cases = [item for item in cases.values() if item.spec.section == "T2-06"]
    assert len(t206_cases) == 25

    # All 25 T2-06 cases share the identical 9-fragment context and have 25 unique model wire digests
    assert len({item.visible_sha256 for item in t206_cases}) == 1
    assert len({item.model_wire_sha256 for item in t206_cases}) == 25

    # Exact cardinality pairs
    assert len(json.loads(_decode_wire_text(cases["t2_06_fields_32"].spec.model_extract_envelope))["events"][0]["fields"]) == 32
    assert len(json.loads(_decode_wire_text(cases["t2_06_fields_33"].spec.model_extract_envelope))["events"][0]["fields"]) == 33
    assert len(json.loads(_decode_wire_text(cases["t2_06_events_128"].spec.model_extract_envelope))["events"]) == 128
    assert len(json.loads(_decode_wire_text(cases["t2_06_events_129"].spec.model_extract_envelope))["events"]) == 129
    assert len(json.loads(_decode_wire_text(cases["t2_06_links_128"].spec.model_extract_envelope))["links"]) == 128
    assert len(json.loads(_decode_wire_text(cases["t2_06_links_129"].spec.model_extract_envelope))["links"]) == 129
    assert len(json.loads(_decode_wire_text(cases["t2_06_notes_32"].spec.model_extract_envelope))["notes"]) == 32
    assert len(json.loads(_decode_wire_text(cases["t2_06_notes_33"].spec.model_extract_envelope))["notes"]) == 33
    assert len(json.loads(_decode_wire_text(cases["t2_06_evidence_8"].spec.model_extract_envelope))["events"][0]["evidence"]) == 8
    assert len(json.loads(_decode_wire_text(cases["t2_06_evidence_9"].spec.model_extract_envelope))["events"][0]["evidence"]) == 9
    ll16 = json.loads(_decode_wire_text(cases["t2_06_link_lists_16"].spec.model_extract_envelope))["links"][0]
    ll17 = json.loads(_decode_wire_text(cases["t2_06_link_lists_17"].spec.model_extract_envelope))["links"][0]
    assert len(ll16["alternatives"]) == 16 and len(ll16["missing_keys"]) == 16
    assert len(ll17["alternatives"]) == 17 and len(ll17["missing_keys"]) == 17
    assert len(json.loads(_decode_wire_text(cases["t2_06_explain_hypotheses_6"].spec.model_explain_envelope))["hypotheses"]) == 6
    assert len(json.loads(_decode_wire_text(cases["t2_06_explain_hypotheses_7"].spec.model_explain_envelope))["hypotheses"]) == 7

    # Exact structural fault wire properties
    assert "unexpected_extra_property" in json.loads(_decode_wire_text(cases["t2_06_extra_property"].spec.model_extract_envelope))["events"][0]
    assert "check_number" not in json.loads(_decode_wire_text(cases["t2_06_missing_required_field"].spec.model_extract_envelope))["events"][0]
    assert json.loads(_decode_wire_text(cases["t2_06_empty_quote"].spec.model_extract_envelope))["events"][0]["fields"][0]["evidence"][0]["quote"] == ""
    assert json.loads(_decode_wire_text(cases["t2_06_invalid_ref"].spec.model_extract_envelope))["events"][0]["fields"][0]["evidence"][0]["ref"] == "s999"
    dup_ev = json.loads(_decode_wire_text(cases["t2_06_duplicate_ref"].spec.model_extract_envelope))["events"][0]["evidence"]
    assert len(dup_ev) == 2 and dup_ev[0] == dup_ev[1]
    assert cases["t2_06_max_tokens_truncation"].spec.model_extract_envelope["candidates"][0]["finishReason"] == "MAX_TOKENS"
    assert cases["t2_06_explain_max_tokens_truncation"].spec.model_explain_envelope["candidates"][0]["finishReason"] == "MAX_TOKENS"
    with pytest.raises(json.JSONDecodeError):
        json.loads(_decode_wire_text(cases["t2_06_max_tokens_truncation"].spec.model_extract_envelope))


def test_rp_wire_loads_into_replay_controller_and_model_envelopes_parse_cleanly() -> None:
    cases = materialize_t2_pack()
    controller = ReplayController(token="synthetic-replay-token")

    for item in cases:
        controller.load_wire(item.rp_wire)
        # Every route in rp_wire serves 200 when authorized and 403 when unauthorized
        for path in item.rp_wire:
            status_ok, body = controller.handle_get(path, "Bearer synthetic-replay-token")
            assert status_ok == 200 and body is not None
            status_denied, _ = controller.handle_get(path, "Bearer wrong-token")
            assert status_denied == 403

        # Every non-boundary extraction envelope resolves all quotes uniquely on both context & wire_context
        if item.spec.model_wire_kind == "extract_envelope":
            out_a, reason_a, bundle_a, unresolved_a = parse_extraction_envelope(
                item.spec.model_extract_envelope, item.context
            )
            assert (out_a, reason_a, unresolved_a) == ("OK", "", [])
            assert bundle_a is not None
            out_b, reason_b, bundle_b, unresolved_b = parse_extraction_envelope(
                item.spec.model_extract_envelope, item.wire_context
            )
            assert (out_b, reason_b, unresolved_b) == ("OK", "", [])
            assert bundle_b == bundle_a

    # Valid 6-hypothesis explanation envelope parses cleanly via parse_explanation_envelope
    by_id = {c.spec.case_id: c for c in cases}
    exp_out, exp_reason, exp_prop = parse_explanation_envelope(
        by_id["t2_06_explain_hypotheses_6"].spec.model_explain_envelope
    )
    assert (exp_out, exp_reason) == ("OK", "")
    assert exp_prop is not None and len(exp_prop.hypotheses) == 6


def test_two_process_cold_start_replay_passes_and_catches_tampering(tmp_path: Path) -> None:
    priv_dir = tmp_path / "private_producer_t2"
    summary_path = tmp_path / "proof" / "producer_t2_summary.json"

    result = build_t2_artifacts(
        private_out=priv_dir,
        proof_summary_out=summary_path,
        use_subprocesses=True,
    )
    report = result["cold_replay_report"]
    assert report["status"] == "PASS"
    assert report["pack_version"] == T2_PACK_VERSION
    assert report["origin"] == T2_ORIGIN
    assert report["live_model_calls"] == 0
    assert report["distinct_processes"] is True
    assert report["first_run_pid"] != report["cold_run_pid"]
    assert report["first_hash_seed"] == "101"
    assert report["cold_hash_seed"] == "202"
    assert report["all_visible_inputs_byte_identical"] is True
    assert report["all_rp_wires_byte_identical"] is True
    assert report["all_model_wires_byte_identical"] is True
    assert report["zero_visible_leaks"] is True
    assert report["zero_forbidden_answer_keys"] is True

    # Directory permissions enforced as 0700
    assert stat.S_IMODE(os.stat(priv_dir).st_mode) == 0o700

    # All top-level artifacts exist and contain zero prohibited answer keys
    for filename in ("manifest.json", "provenance.json", "cold_replay_report.json"):
        doc = json.loads((priv_dir / filename).read_bytes())
        assert scan_forbidden_answer_keys(doc) == []

    summary = json.loads(summary_path.read_bytes())
    assert summary["cold_start_replay"]["status"] == "PASS"
    assert summary["family_counts"]["ccd_regression"] == 1
    assert scan_forbidden_answer_keys(summary) == []

    # Counterexample 1: 1-byte drift in cold visible input MUST fail verification
    tampered_input = tmp_path / "cold_tampered_input"
    shutil.copytree(priv_dir / "cold", tampered_input)
    p = tampered_input / "inputs" / "t2_01_valid_plus_one.json"
    ctx_doc = json.loads(p.read_bytes())
    ctx_doc["scenario"] = "Altered scenario title"
    p.write_text(json.dumps(ctx_doc), encoding="utf-8")
    with pytest.raises(ValueError, match="diverged between first and cold"):
        verify_t2_cold_replay(priv_dir / "first", tampered_input)

    # Counterexample 2: 1-byte drift in cold model wire MUST fail verification
    tampered_wire = tmp_path / "cold_tampered_wire"
    shutil.copytree(priv_dir / "cold", tampered_wire)
    wp = tampered_wire / "model_wire" / "t2_01_valid_plus_one.json"
    w_doc = json.loads(wp.read_bytes())
    w_doc["envelope"]["modelVersion"] = "gemini-drifted"
    wp.write_text(json.dumps(w_doc), encoding="utf-8")
    with pytest.raises(ValueError, match="diverged between first and cold"):
        verify_t2_cold_replay(priv_dir / "first", tampered_wire)

    # Counterexample 3: identical process PID MUST fail distinct-process verification
    tampered_pid = tmp_path / "cold_same_pid"
    shutil.copytree(priv_dir / "cold", tampered_pid)
    first_meta = json.loads((priv_dir / "first" / "run_meta.json").read_bytes())
    cold_meta_path = tampered_pid / "run_meta.json"
    cold_meta = json.loads(cold_meta_path.read_bytes())
    cold_meta["pid"] = first_meta["pid"]
    cold_meta_path.write_text(json.dumps(cold_meta), encoding="utf-8")
    with pytest.raises(ValueError, match="distinct processes"):
        verify_t2_cold_replay(priv_dir / "first", tampered_pid, require_distinct_pids=True)
