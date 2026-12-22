"""Unit and contract tests for M3.2-R Give-Up Pack v0.2.0.

Tests manifest integrity, three-layer separation, independent review gating
(author can never self-approve), source verification against pinned MCS 3e7fe9f,
preservation of legacy MCS_LAB 0.1.2, and executable validators GU2R-01..GU2R-08.
"""

from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
import os
from pathlib import Path
import runpy
import sys
import tomllib

import pytest

from rp_analyzer_agent.domains.clearing import give_up_pack as pack_mod
from rp_analyzer_agent.domains.clearing import lab as legacy_lab


ROOT = Path(__file__).resolve().parents[3]
DOCS_M32R = ROOT / "docs" / "domains" / "m32r"
DEFAULT_MCS_SRC = Path(os.environ.get("MCS_SRC", "/Users/nick/rpa-m32r.Cy2dWPRX/lab/mcs-src"))

EXPECTED_RULE_IDS = (
    "GU2R-01",
    "GU2R-02",
    "GU2R-03",
    "GU2R-04",
    "GU2R-05",
    "GU2R-06",
    "GU2R-07",
    "GU2R-08",
)
EXPECTED_ACTIONS = (
    "novation",
    "split",
    "give",
    "take",
    "close",
    "result_query",
    "assertion",
)
EXPECTED_IDENTITY_KEYS = (
    "trade",
    "leg",
    "revision",
    "request",
    "sender",
    "receiver",
    "account",
    "series",
    "side",
    "lots",
    "price",
    "business_date",
    "expiry_date",
)

AUTHORIZED_SCOPE = pack_mod.PackScope(
    project="m32r-dev",
    attempt="attempt-orig-1",
    run="run-1",
    product="IF",
    operation="trade_give_up",
    business_date="2026-09-11",
    authorized=True,
)


def _independent_test_reviews(digest: str | None = None) -> dict[str, dict[str, tuple[str, str]]]:
    """In-memory review map used ONLY inside unit tests; never activates production."""
    pin = pack_mod.PACK_DIGEST if digest is None else digest
    return {pin: {rid: ("IndependentReviewerUnitTest", "LAB_REVIEWED") for rid in EXPECTED_RULE_IDS}}


# ============================================================================
# PACK STRUCTURE, INTEGRITY, THREE LAYERS & LEGACY PRESERVATION
# ============================================================================


def test_manifest_parses_cleanly_and_digest_matches_pack_digest():
    raw_bytes = pack_mod.manifest_bytes()
    assert raw_bytes == pack_mod.TOML.encode("utf-8")
    assert sha256(raw_bytes).hexdigest() == pack_mod.PACK_DIGEST
    assert pack_mod.pack_digest() == pack_mod.PACK_DIGEST

    parsed = tomllib.loads(raw_bytes.decode("utf-8"))
    assert parsed["pack"]["id"] == "mcs_lab.give_up"
    assert parsed["pack"]["version"] == "0.2.0"
    assert parsed["pack"]["revision"] == "3e7fe9fe614fe2e626ae763e67066646aaaccd67"
    assert parsed["pack"]["review_state"] == "PENDING_INDEPENDENT_REVIEW"


def test_all_three_layers_and_synthetic_contract_are_separated_and_complete():
    pack = pack_mod.load_pack()
    assert pack.digest == pack_mod.PACK_DIGEST

    # Layer 1: Business Meanings
    meaning_ids = tuple(m.id for m in pack.business_meanings)
    assert meaning_ids == tuple(f"BM-0{i}" for i in range(1, 9))
    assert any(m.scope == "MCS_LAB" for m in pack.business_meanings)
    assert any(m.scope == "SYNTHETIC_EXTENDED_CONTRACT" for m in pack.business_meanings)

    # Layer 2: Functional Mappings + explicit SYNTH-GU-EXT contract
    fm = pack.functional_mappings
    assert tuple(a.action for a in fm.actions) == EXPECTED_ACTIONS
    assert tuple(k.key for k in fm.identity_keys) == EXPECTED_IDENTITY_KEYS
    non_joinable = {k.key for k in fm.identity_keys if not k.can_join_under_test}
    assert {"account", "lots", "price", "side", "expiry_date"} <= non_joinable
    assert fm.source_roles and fm.clocks and fm.link_relations

    sc = fm.synthetic_contract
    assert sc.id == "SYNTH-GU-EXT"
    assert sc.label == "SYNTHETIC_EXTENDED_CONTRACT"
    assert sc.never_implies_native_mcs is True
    assert {ext.code for ext in sc.extensions} == {
        "new_result_trade_id",
        "explicit_revision_chain",
        "injected_field_anomaly",
        "wrong_test_expectation",
    }

    # Layer 3: Executable Verification Contracts GU2R-01..GU2R-08
    assert tuple(c.id for c in pack.verification_contracts) == EXPECTED_RULE_IDS
    for contract in pack.verification_contracts:
        assert contract.version == "0.2.0"
        assert contract.status == "DRAFT"
        assert contract.product == "IF"
        assert contract.operation == "trade_give_up"
        assert contract.sources
        assert contract.allowed_conclusions and contract.forbidden_inferences
        assert callable(getattr(pack_mod, contract.validator))
        assert callable(globals()[contract.test])


def test_rendered_chinese_walkthrough_matches_manifest_and_stays_pending_review(tmp_path):
    render_ns = runpy.run_path(str(DOCS_M32R / "render_review.py"))
    rendered = render_ns["render"](pack_mod.manifest_bytes())
    on_disk = (DOCS_M32R / "GIVE_UP_PACK_0_2_0.zh-CN.md").read_text(encoding="utf-8")
    assert rendered == on_disk
    assert "PENDING_INDEPENDENT_REVIEW" in on_disk
    assert pack_mod.PACK_DIGEST in on_disk

    # Verify optional independent review CSV binding works for exact digest and rejects stale digest
    csv_path = tmp_path / "RULE_REVIEW.csv"
    header = "review_id,pack_digest,rule_ids,independent_reviewer,decision,owner_state,objection_and_resolution,trace_or_reason\n"
    rows = [
        f"{rid},{pack_mod.PACK_DIGEST},{rid},DomainReviewer32R,LAB_REVIEWED,PENDING,Checked,unit-test\n"
        for rid in EXPECTED_RULE_IDS
    ]
    csv_path.write_text(header + "".join(rows), encoding="utf-8")
    reviewed_md = render_ns["render"](pack_mod.manifest_bytes(), review_csv=csv_path)
    assert "**独立审阅结论**：DomainReviewer32R · `LAB_REVIEWED`" in reviewed_md
    assert "LAB_REVIEWED (DomainReviewer32R)" in reviewed_md
    assert "**独立审阅状态**：`PENDING_INDEPENDENT_REVIEW`" not in reviewed_md

    stale_csv = tmp_path / "STALE_REVIEW.csv"
    stale_csv.write_text(
        header + "".join(r.replace(pack_mod.PACK_DIGEST, "0" * 64) for r in rows), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="Unmatched review"):
        render_ns["render"](pack_mod.manifest_bytes(), review_csv=stale_csv)


def test_source_checker_passes_against_pinned_mcs_checkout():
    assert DEFAULT_MCS_SRC.is_dir(), f"Pinned MCS checkout missing at {DEFAULT_MCS_SRC}"
    sys.path.insert(0, str(DOCS_M32R))
    try:
        checker = runpy.run_path(str(DOCS_M32R / "check_sources.py"))
        report = checker["check_sources"](DEFAULT_MCS_SRC, pack_mod.MANIFEST)
    finally:
        if str(DOCS_M32R) in sys.path:
            sys.path.remove(str(DOCS_M32R))
    assert report["digest"] == pack_mod.PACK_DIGEST
    assert report["revision"] == pack_mod.MCS_REVISION
    assert tuple(report["rules_checked"]) == EXPECTED_RULE_IDS


def test_legacy_mcs_lab_0_1_2_remains_completely_untouched():
    assert legacy_lab.PACK_VERSION == "0.1.2"
    assert legacy_lab.PACK_DIGEST == "bc20ab469f90252ce3b9a481e13dd8cf9161f60d4a16f279573d6d340a46ec2b"
    assert sha256(legacy_lab.manifest_bytes()).hexdigest() == legacy_lab.PACK_DIGEST
    # Author must NEVER self-sign give_up_review.py; when signed by Independent Domain Reviewer,
    # every entry must use an independent reviewer identity keyed by literal PACK_DIGEST.
    review_module_path = Path(pack_mod.__file__).with_name("give_up_review.py")
    if review_module_path.exists():
        reviews = pack_mod._load_independent_review_map().get(pack_mod.PACK_DIGEST, {})
        assert set(reviews.keys()) == set(EXPECTED_RULE_IDS)
        for reviewer, _decision in reviews.values():
            assert reviewer.strip().casefold() != pack_mod.PACK_AUTHOR.strip().casefold()


# ============================================================================
# INDEPENDENT REVIEW GATING, TAMPER DETECTION & R-C MODEL PROJECTION
# ============================================================================


def test_unreviewed_rules_return_review_required_and_block_self_approval(monkeypatch):
    # Default state without an independent review map MUST block with REVIEW_REQUIRED
    monkeypatch.setattr(pack_mod, "_load_independent_review_map", lambda: {})
    default_sel = pack_mod.select_pack_rules(AUTHORIZED_SCOPE, "decision")
    assert default_sel.reason == "REVIEW_REQUIRED"
    assert default_sel.rules == ()
    assert pack_mod.rules_for_model(default_sel) == []

    # Author self-approval (exact or case-folded) MUST be rejected
    for self_name in ("DomainAuthor32R", "domainauthor32r", "  DOMAINAUTHOR32R  "):
        self_map = {pack_mod.PACK_DIGEST: {rid: (self_name, "LAB_REVIEWED") for rid in EXPECTED_RULE_IDS}}
        self_sel = pack_mod.select_pack_rules(AUTHORIZED_SCOPE, "decision", review_map=self_map)
        assert self_sel.reason == "REVIEW_REQUIRED"
        assert self_sel.rules == ()

    # Review signed for a stale digest cannot admit current pack
    stale_map = _independent_test_reviews(digest="0" * 64)
    stale_sel = pack_mod.select_pack_rules(AUTHORIZED_SCOPE, "readback", review_map=stale_map)
    assert stale_sel.reason == "REVIEW_REQUIRED"
    assert stale_sel.rules == ()

    # Disputed or withdrawn review blocks dependent event selection
    for bad_decision in ("DISPUTED", "WITHDRAWN"):
        bad_map = _independent_test_reviews()
        bad_map[pack_mod.PACK_DIGEST]["GU2R-04"] = ("IndependentReviewerUnitTest", bad_decision)
        blocked = pack_mod.select_pack_rules(AUTHORIZED_SCOPE, "readback", review_map=bad_map)
        assert blocked.reason == bad_decision
        assert blocked.rules == ()


def test_independent_review_selects_rules_and_model_projection_strips_examples():
    reviews = _independent_test_reviews()
    all_sel = pack_mod.select_pack_rules(AUTHORIZED_SCOPE, "*", review_map=reviews)
    assert all_sel.reason == "SELECTED"
    assert tuple(r.id for r in all_sel.rules) == EXPECTED_RULE_IDS

    rc_rules = pack_mod.rules_for_model(all_sel)
    assert len(rc_rules) == len(EXPECTED_RULE_IDS)
    for item in rc_rules:
        # Strictly ONLY approved definitions & evidence requirements for R-C!
        assert set(item.keys()) == {"id", "version", "scope", "meaning", "evidence"}
        assert item["meaning"] and item["evidence"]

    # Event-specific selection returns only rules bound to that event
    dec_sel = pack_mod.select_pack_rules(AUTHORIZED_SCOPE, "decision", review_map=reviews)
    assert tuple(r.id for r in dec_sel.rules) == ("GU2R-02", "GU2R-03", "GU2R-08")
    unknown_sel = pack_mod.select_pack_rules(AUTHORIZED_SCOPE, "position_transfer", review_map=reviews)
    assert unknown_sel.reason == "NO_APPLICABLE_RULE"
    assert unknown_sel.rules == ()


def test_tampered_manifest_or_digest_returns_pack_mismatch(monkeypatch, tmp_path):
    reviews = _independent_test_reviews()
    # Explicit wrong expected_digest
    mismatch = pack_mod.select_pack_rules(
        AUTHORIZED_SCOPE, "readback", review_map=reviews, expected_digest="a" * 64
    )
    assert mismatch.reason == "PACK_MISMATCH"
    assert mismatch.rules == ()

    # Tampered TOML bytes on disk (still valid markers, edited 1 byte)
    tampered_file = tmp_path / "give_up_pack.py"
    original_bytes = pack_mod.MANIFEST.read_bytes()
    tampered_bytes = original_bytes.replace(b'product = "IF"', b'product = "FO"', 1)
    assert tampered_bytes != original_bytes
    tampered_file.write_bytes(tampered_bytes)
    monkeypatch.setattr(pack_mod, "MANIFEST", tampered_file)

    assert pack_mod.select_pack_rules(AUTHORIZED_SCOPE, "readback", review_map=reviews).reason == "PACK_MISMATCH"
    with pytest.raises(pack_mod.PackIntegrityError, match="PACK_MISMATCH"):
        pack_mod.load_pack(tampered_file)

    # Corrupted container missing markers -> PACK_INVALID
    corrupt_file = tmp_path / "corrupt_pack.py"
    corrupt_file.write_bytes(b"not a manifest container\n")
    monkeypatch.setattr(pack_mod, "MANIFEST", corrupt_file)
    assert pack_mod.select_pack_rules(AUTHORIZED_SCOPE, "readback", review_map=reviews).reason == "PACK_INVALID"


@pytest.mark.parametrize(
    ("changes", "expected_reason"),
    [
        ({"authorized": False}, "ACCESS_DENIED"),
        ({"authorized": 1}, "ACCESS_DENIED"),
        ({"attempt": ""}, "RUN_UNPROVEN"),
        ({"run": "   "}, "RUN_UNPROVEN"),
        ({"environment": "PROD"}, "OTHER_LAB_REVISION"),
        ({"revision": "0" * 40}, "OTHER_LAB_REVISION"),
        ({"product": "FO"}, "OUT_OF_SCOPE"),
        ({"operation": "position_transfer"}, "OUT_OF_SCOPE"),
        ({"business_date": "2026-02-30"}, "BUSINESS_DAY_UNPROVEN"),
    ],
)
def test_scope_guards_block_out_of_scope_or_unauthorized_selection(changes, expected_reason):
    reviews = _independent_test_reviews()
    bad_scope = replace(AUTHORIZED_SCOPE, **changes)
    sel = pack_mod.select_pack_rules(bad_scope, "readback", review_map=reviews)
    assert sel.reason == expected_reason
    assert sel.rules == ()
    assert pack_mod.select_pack_rules(AUTHORIZED_SCOPE, "readback", review_map=reviews, enabled=False).reason == "DISABLED"


# ============================================================================
# EXECUTABLE VALIDATORS: GU2R-01 .. GU2R-08 (POSITIVE, COUNTEREXAMPLE, DELETION)
# ============================================================================


def test_gu2r_01_request_acknowledgement_and_whole_leg_selection():
    # Positive: whole active OPEN leg + accepted for processing + explicit PENDING
    ok = pack_mod.validate_request_acknowledgement(
        AUTHORIZED_SCOPE,
        "G1",
        leg_id="T17:B",
        acknowledged_phrase="accepted for processing",
        explicit_status="PENDING",
    )
    assert ok.admitted and ok.acknowledged and ok.pending_proven and not ok.ownership_changed

    # Deletion: removing explicit PENDING retains acknowledgement only
    ack_only = pack_mod.validate_request_acknowledgement(
        AUTHORIZED_SCOPE,
        "G1",
        leg_id="T17:B",
        acknowledged_phrase="accepted for processing",
        explicit_status=None,
    )
    assert ack_only.admitted and ack_only.acknowledged and not ack_only.pending_proven
    assert ack_only.reason == "ACKNOWLEDGED_ONLY"

    # Counterexamples: bare "accepted", non-OPEN leg, spent SPLIT leg, partial without split
    bare = pack_mod.validate_request_acknowledgement(
        AUTHORIZED_SCOPE, "G1", leg_id="T17:B", acknowledged_phrase="accepted"
    )
    assert not bare.admitted and bare.reason == "AMBIGUOUS_ACCEPTED_PHRASE"

    partial = pack_mod.validate_request_acknowledgement(
        AUTHORIZED_SCOPE,
        "G1",
        leg_id="T17:B",
        acknowledged_phrase="accepted for processing",
        partial_without_split=True,
    )
    assert not partial.admitted and partial.reason == "PARTIAL_WITHOUT_SPLIT_UNSUPPORTED"

    close_leg = pack_mod.validate_request_acknowledgement(
        AUTHORIZED_SCOPE, "G1", leg_id="T17:B", acknowledged_phrase="accepted for processing", leg_flag="CLOSE"
    )
    assert not close_leg.admitted and close_leg.reason == "NOT_OPEN_LEG"


def test_gu2r_02_receiver_decision_and_short_receipt_binding():
    reg_g1 = pack_mod.GiveUpRegistration(AUTHORIZED_SCOPE, "G1", "T17:B", "SIM-IF", "A", "B")
    # Positive: MCS short receipt (no receiver field) inherits from unique G1 registration
    short_receipt = pack_mod.GiveUpDecision(
        AUTHORIZED_SCOPE, "G1", "ACCEPTED", source_role="decision", event_time="09:12"
    )
    bound = pack_mod.validate_receiver_decision(short_receipt, [reg_g1, reg_g1])
    assert bound.bound and bound.status == "ACCEPTED" and bound.inherited_receiver and bound.action_time_proven

    # Snapshot proves status but NOT exact action time
    snap = pack_mod.GiveUpDecision(AUTHORIZED_SCOPE, "G1", "REJECTED", source_role="snapshot", observed_at="10:00")
    snap_bound = pack_mod.validate_receiver_decision(snap, [reg_g1])
    assert snap_bound.bound and snap_bound.status == "REJECTED" and not snap_bound.action_time_proven

    # Counterexamples: take command alone, wrong request ID (G2 same receiver B), wrong receiver, conflicting duplicate ID
    cmd_only = pack_mod.GiveUpDecision(AUTHORIZED_SCOPE, "G1", "ACCEPTED", source_role="request")
    assert not pack_mod.validate_receiver_decision(cmd_only, [reg_g1]).bound

    other_req = pack_mod.GiveUpDecision(AUTHORIZED_SCOPE, "G2", "ACCEPTED", receiver="B")
    assert pack_mod.validate_receiver_decision(other_req, [reg_g1]).reason == "NO_MATCHING_REQUEST"

    wrong_receiver = pack_mod.GiveUpDecision(AUTHORIZED_SCOPE, "G1", "ACCEPTED", receiver="C")
    assert pack_mod.validate_receiver_decision(wrong_receiver, [reg_g1]).reason == "RECEIVER_MISMATCH"

    ambiguous = pack_mod.validate_receiver_decision(short_receipt, [reg_g1, replace(reg_g1, leg="T18:B")])
    assert not ambiguous.bound and ambiguous.reason == "AMBIGUOUS_REQUEST_ID"


def test_gu2r_03_close_expiry_retains_earlier_assertion_and_flags_conflict():
    early_exp = pack_mod.LifecycleObservation("G1", "expected", "ACCEPTED", observed_at="09:00", reference="s1")
    early_act = pack_mod.LifecycleObservation("G1", "actual", "PENDING", observed_at="09:00", reference="s1")
    close_only = pack_mod.LifecycleObservation("G1", "close_only", "CLOSED", observed_at="20:30", reference="s2")
    other_exp = pack_mod.LifecycleObservation("G2", "expiry", "EXPIRED", observed_at="20:31", reference="s3")

    # Deletion: without explicit G1 EXPIRED readback, close marker and G2 expiry leave G1 terminal unknown
    unknown = pack_mod.validate_terminal_lifecycle("G1", [early_exp, early_act, close_only, other_exp])
    assert unknown.terminal_status is None and not unknown.conflict and len(unknown.retained_earlier) == 2

    # Positive: adding explicit G1 EXPIRED confirms expiry while retaining earlier 09:00 mismatch
    g1_exp = pack_mod.LifecycleObservation("G1", "expiry", "EXPIRED", observed_at="20:31", reference="s4")
    expired = pack_mod.validate_terminal_lifecycle("G1", [early_exp, early_act, g1_exp])
    assert expired.terminal_status == "EXPIRED" and not expired.conflict and len(expired.retained_earlier) == 2

    # Counterexample: ACCEPTED + EXPIRED on same request -> TERMINAL_CONFLICT (never overridden by timestamp)
    g1_acc = pack_mod.LifecycleObservation("G1", "decision", "ACCEPTED", event_time="09:12", reference="s5")
    conflict = pack_mod.validate_terminal_lifecycle("G1", [early_exp, early_act, g1_acc, g1_exp])
    assert conflict.conflict and conflict.terminal_status is None
    assert conflict.conflicting_statuses == {"ACCEPTED", "EXPIRED"}


def test_gu2r_04_result_row_identity_and_revision_binding():
    target = pack_mod.ResultTarget(
        scope=AUTHORIZED_SCOPE,
        request="G1",
        source_trade="T17",
        source_leg="L",
        source_revision="1",
        expected_result_revision="2",
    )
    g1_row = pack_mod.ResultRow(
        row_id="row-g1",
        scope=AUTHORIZED_SCOPE,
        trade="T17",
        leg="L",
        revision="2",
        request="G1",
        source_trade="T17",
        source_leg="L",
        source_revision="1",
        account="B",
        series="SIM-IF",
        side="BUY",
        lots="7",
        price="125",
        contract="SYNTH-GU-EXT",
    )
    g2_row = replace(g1_row, row_id="row-g2", request="G2", trade="T18", source_trade="T18", lots="6")

    # Positive + neighbor invariance: G2 row change or reordering does not affect G1
    bound_a = pack_mod.validate_result_row_binding(target, [g1_row, g2_row])
    bound_b = pack_mod.validate_result_row_binding(target, [replace(g2_row, lots="99"), g1_row])
    assert bound_a.bound and bound_b.bound
    assert bound_a.matched_row == g1_row and bound_b.matched_row == g1_row

    # Deletion: removing request + source lineage mapping MUST withhold binding (never join on account/lots!)
    unmapped = replace(g1_row, request="", source_trade="", source_leg="", source_revision=None)
    no_map = pack_mod.validate_result_row_binding(target, [unmapped])
    assert not no_map.bound and no_map.reason == "MAPPING_MISSING"

    # Counterexample: receipt expects rev 2, readback only has unlinked rev 3 -> UNLINKED_REVISION
    rev3 = replace(g1_row, row_id="row-rev3", revision="3")
    stale = pack_mod.validate_result_row_binding(target, [rev3])
    assert not stale.bound and stale.reason == "UNLINKED_REVISION"

    # Counterexample: two distinct matching candidate rows -> AMBIGUOUS_TARGET
    dup_conflict = pack_mod.validate_result_row_binding(target, [g1_row, replace(g1_row, row_id="row-g1-b", lots="8")])
    assert not dup_conflict.bound and dup_conflict.reason == "AMBIGUOUS_TARGET"
    assert set(dup_conflict.candidate_ids) == {"row-g1", "row-g1-b"}

    # Synthetic contract isolation: new result trade ID requires allow_synthetic_contract=True
    new_tid_row = replace(g1_row, trade="T17R")
    assert pack_mod.validate_result_row_binding(target, [new_tid_row]).bound
    pure_mcs_target = replace(target, scope=replace(AUTHORIZED_SCOPE, allow_synthetic_contract=False))
    assert not pack_mod.validate_result_row_binding(pure_mcs_target, [new_tid_row]).bound


def test_gu2r_05_exact_field_comparison_and_unit_compatibility():
    target = pack_mod.ResultTarget(AUTHORIZED_SCOPE, "G1", "T17", "L", "1", "2")
    row = pack_mod.ResultRow("row-g1", AUTHORIZED_SCOPE, "T17", "L", "2", request="G1")
    bound = pack_mod.validate_result_row_binding(target, [row])
    assert bound.bound

    # Positive worked example: expected 6 手 vs readback 7 lots -> +1 lots
    r_seven = pack_mod.FieldReading("row-g1", "lots", "7", unit="lots", reference="q1")
    diff_plus_1 = pack_mod.validate_field_comparison(bound, "lots", "6", "手", [r_seven])
    assert diff_plus_1.status == "mismatch" and diff_plus_1.difference == "+1" and diff_plus_1.unit == "lots"

    # Single-factor contrast: 7 -> 6 changes outcome to exact match (difference 0)
    r_six = pack_mod.FieldReading("row-g1", "lots", "6", unit="lots", reference="q1")
    matched = pack_mod.validate_field_comparison(bound, "lots", "6", "lots", [r_six])
    assert matched.status == "match" and matched.difference == "0"

    # Zero vs missing (None) must stay distinct
    r_zero = pack_mod.FieldReading("row-g1", "lots", "0", unit="lots", reference="q1")
    zero_cmp = pack_mod.validate_field_comparison(bound, "lots", "6", "lots", [r_zero])
    assert zero_cmp.status == "mismatch" and zero_cmp.difference == "-6"
    null_cmp = pack_mod.validate_field_comparison(
        bound, "lots", "6", "lots", [pack_mod.FieldReading("row-g1", "lots", None, unit="lots", reference="q1")]
    )
    assert null_cmp.status == "missing_result" and null_cmp.difference is None

    # Counterexamples: incompatible unit, missing unit, conflicting readback, unbound target
    bad_unit = pack_mod.validate_field_comparison(
        bound, "lots", "6", "lots", [pack_mod.FieldReading("row-g1", "lots", "7", unit="shares", reference="q1")]
    )
    assert bad_unit.status == "incompatible_unit" and bad_unit.difference is None

    conflict = pack_mod.validate_field_comparison(bound, "lots", "6", "lots", [r_six, r_seven])
    assert conflict.status == "conflict" and conflict.difference is None

    unbound = pack_mod.ResultBinding(False, "MAPPING_MISSING")
    assert pack_mod.validate_field_comparison(unbound, "lots", "6", "lots", [r_seven]).status == "ambiguous_target"


def test_gu2r_06_expectation_mismatch_and_assertion_only_boundary():
    # Worked contrast 1: result=6 and contract=6, test expectation=5 -> expectation_mismatch, never blame system
    wrong_exp = pack_mod.validate_expectation_and_evidence_roles(
        field="lots",
        expected_value="5",
        expected_origin="hardcoded_test_expectation",
        contract_value="6",
        readback_value="6",
        readback_ref="s_query",
        assertion_actual="6",
        assertion_ref="s_assert",
        assertion_derived_from_readback=True,
    )
    assert wrong_exp.status == "expectation_mismatch"
    assert wrong_exp.blame_system_allowed is False
    assert wrong_exp.independent_actual_count == 1  # derived assertion NOT double-counted!

    # Worked contrast 2: delete independent query, retain assertion only -> assertion_only
    assert_only = pack_mod.validate_expectation_and_evidence_roles(
        field="lots",
        expected_value="6",
        expected_origin="T17/L rev 1",
        readback_value=None,
        readback_ref=None,
        assertion_actual="7",
        assertion_ref="s_assert",
    )
    assert assert_only.status == "assertion_only"
    assert not assert_only.independent_readback_proven
    assert assert_only.independent_actual_count == 0

    # Counterexample: readback says 6 while assertion says 7 -> conflict
    clash = pack_mod.validate_expectation_and_evidence_roles(
        field="lots",
        expected_value="6",
        expected_origin="T17/L rev 1",
        readback_value="6",
        readback_ref="s_query",
        assertion_actual="7",
        assertion_ref="s_assert",
    )
    assert clash.status == "conflict"


def test_gu2r_07_result_row_and_available_lots_cannot_prove_holding():
    expected = pack_mod.HoldingSpec(
        scope=AUTHORIZED_SCOPE,
        account="B",
        series="SIM-IF",
        direction="long",
        unit="lots",
        basis="gross",
        observed_at="2026-09-11T16:30:00+08:00",
        lots=6,
        role="expected",
        reference="plan-1",
    )
    # Positive: same-basis independent holding readback proves +1 holding delta, still does NOT attribute all change to G1
    actual_holding = replace(expected, role="readback", lots=7, reference="close-readback")
    ok = pack_mod.validate_holding_vs_result_boundary(expected, [actual_holding])
    assert ok.proven and ok.difference == 1 and ok.attributes_all_change_to_give_up is False

    # Counterexamples: available lots, reserved lots, result_row observation, wrong basis (positions vs gross)
    avail = replace(actual_holding, basis="available", lots=6)
    avail_check = pack_mod.validate_holding_vs_result_boundary(expected, [avail])
    assert not avail_check.proven and avail_check.reason == "AVAILABLE_OR_RESERVED_NOT_HOLDING"

    res_row = replace(actual_holding, basis="result_row", lots=7)
    row_check = pack_mod.validate_holding_vs_result_boundary(expected, [res_row])
    assert not row_check.proven and row_check.reason == "RESULT_ROW_NOT_HOLDING"

    # Deletion: no holding readback -> HOLDING_READBACK_MISSING
    missing = pack_mod.validate_holding_vs_result_boundary(expected, [])
    assert not missing.proven and missing.reason == "HOLDING_READBACK_MISSING"

    # Conflict: two contradicting independent holding readbacks
    conflict = pack_mod.validate_holding_vs_result_boundary(
        expected, [actual_holding, replace(actual_holding, lots=6, reference="close-readback-2")]
    )
    assert not conflict.proven and conflict.reason == "HOLDING_CONFLICT"


def test_gu2r_08_first_visible_discrepancy_clock_and_causal_boundary():
    # Positive: acceptance + field discrepancy coexist; business_date != expiry_date preserved cleanly
    ok = pack_mod.validate_causal_and_clock_boundaries(
        acceptance_confirmed=True,
        discrepancy_status="mismatch",
        business_date="2026-09-11",
        expiry_date="2026-10-29",
        event_time="09:12",
        observed_at="10:10",
        coverage="complete",
        source_role="readback",
    )
    assert ok.allowed and ok.acceptance_and_discrepancy_compatible and ok.first_visible_only and not ok.partial_warning

    # Counterexamples: claiming root cause or mutation step is strictly forbidden
    root_claim = pack_mod.validate_causal_and_clock_boundaries(
        acceptance_confirmed=True, discrepancy_status="mismatch", claimed_root_cause=True
    )
    assert not root_claim.allowed and root_claim.reason == "FORBIDDEN_CAUSAL_EXTRAPOLATION"

    step_claim = pack_mod.validate_causal_and_clock_boundaries(
        acceptance_confirmed=True, discrepancy_status="mismatch", claimed_mutation_step=True
    )
    assert not step_claim.allowed and step_claim.reason == "FORBIDDEN_CAUSAL_EXTRAPOLATION"

    # Denied coverage and non-completed roles (plan / counterevidence) cannot establish completed facts
    denied = pack_mod.validate_causal_and_clock_boundaries(
        acceptance_confirmed=False, discrepancy_status=None, coverage="denied"
    )
    assert not denied.allowed and denied.reason == "COVERAGE_DENIED"

    planned = pack_mod.validate_causal_and_clock_boundaries(
        acceptance_confirmed=True, discrepancy_status="mismatch", source_role="plan"
    )
    assert not planned.allowed and planned.reason == "NON_COMPLETED_ROLE"

    # Business date strictly after contract expiry date is rejected
    after_exp = pack_mod.validate_causal_and_clock_boundaries(
        acceptance_confirmed=True,
        discrepancy_status="mismatch",
        business_date="2026-11-01",
        expiry_date="2026-10-29",
    )
    assert not after_exp.allowed and after_exp.reason == "BUSINESS_DATE_AFTER_EXPIRY"
