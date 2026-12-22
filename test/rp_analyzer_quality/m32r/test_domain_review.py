"""Independent Domain Reviewer tests for M3.2-R Give-Up Pack v0.2.0 (Gate K02).

Authored independently by DomainReviewer32R (Study m32r-20261221).
Verifies:
1. Independent MCS 3e7fe9fe614fe2e626ae763e67066646aaaccd67 SHA-256 digests,
   exact line-bound source contents, and live positions.py execution.
2. Strict ADR-002 three-layer separation and quarantine of SYNTH-GU-EXT.
3. Independent counterexamples:
   - Same leg different revisions (rev 1 vs rev 2 vs unlinked rev 3),
   - Wrong test expectation (readback=6, contract=6, test_expected=5),
   - Mismatched receiver (receiver=C when request was to B) & cross-request isolation,
   - Contradictory terminal states (ACCEPTED + EXPIRED -> TERMINAL_CONFLICT),
   - Missing mapping & non-joinable tested attributes (lots/account/side/price).
4. Evidence deletion across every rule GU2R-01..GU2R-08 (withdrawing dependent
   attribution while keeping valid local facts).
5. Signed give_up_review.py governance (literal PACK_DIGEST, PENDING Owner
   production approval), tampered manifest PACK_MISMATCH, and WITHDRAWN /
   DISPUTED revocation stopping dependent rule selection.
6. Explicit executable witnesses for non-blocking reviewer caveats handed to
   downstream implementers and future v0.2.1 hardening.
"""

from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
import os
from pathlib import Path
import runpy
import subprocess
import sys

import pytest

from rp_analyzer_agent.domains.clearing import give_up_pack as pack_mod
from rp_analyzer_agent.domains.clearing import give_up_review as review_mod


ROOT = Path(__file__).resolve().parents[3]
DOCS_M32R = ROOT / "docs" / "domains" / "m32r"
DEFAULT_MCS_SRC = Path(os.environ.get("MCS_SRC", "/Users/nick/rpa-m32r.Cy2dWPRX/lab/mcs-src"))

LITERAL_PACK_DIGEST = "4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5"
LITERAL_MCS_REVISION = "3e7fe9fe614fe2e626ae763e67066646aaaccd67"
ALL_RULE_IDS = (
    "GU2R-01",
    "GU2R-02",
    "GU2R-03",
    "GU2R-04",
    "GU2R-05",
    "GU2R-06",
    "GU2R-07",
    "GU2R-08",
)

AUTHORIZED_SCOPE = pack_mod.PackScope(
    project="m32r-review",
    attempt="attempt-orig-1",
    run="run-1",
    product="IF",
    operation="trade_give_up",
    business_date="2026-09-11",
    authorized=True,
)


def _fresh_review_map() -> dict[str, dict[str, tuple[str, str]]]:
    return {
        digest: dict(entries)
        for digest, entries in review_mod.GIVE_UP_REVIEWS.items()
    }


def _slice_locator(checkout: Path, locator: str) -> str:
    rel_path, sep, line_spec = locator.partition("#L")
    assert sep == "#L", f"Malformed locator: {locator}"
    start_s, _, stop_s = line_spec.partition("-L")
    start, stop = int(start_s), int(stop_s or start_s)
    lines = (checkout / rel_path).read_text(encoding="utf-8").splitlines()
    assert 1 <= start <= stop <= len(lines), f"Out of bounds: {locator}"
    return "\n".join(lines[start - 1 : stop])


# ============================================================================
# 1. INDEPENDENT MCS 3e7fe9f SOURCE AUDIT & LIVE EXECUTION
# ============================================================================


def test_independent_mcs_3e7fe9f_sha256_and_exact_locator_contents():
    assert DEFAULT_MCS_SRC.is_dir(), f"Pinned MCS source missing at {DEFAULT_MCS_SRC}"
    head = subprocess.check_output(
        ["git", "-C", str(DEFAULT_MCS_SRC), "rev-parse", "HEAD"], text=True
    ).strip()
    assert head == LITERAL_MCS_REVISION

    pack = pack_mod.load_pack()
    assert pack.digest == LITERAL_PACK_DIGEST
    assert pack.meta.revision == LITERAL_MCS_REVISION

    # Independently recompute SHA-256 of every cited MCS file
    for rel_path, expected_sha in pack.files.items():
        actual_sha = sha256((DEFAULT_MCS_SRC / rel_path).read_bytes()).hexdigest()
        assert actual_sha == expected_sha, f"SHA-256 mismatch for {rel_path}"

    # Independently check key symbols/text at every single cited locator
    expected_snippets = {
        "novation_spec": "register_trade",
        "split_spec": "split_trade",
        "ownership_spec": "give_up_trade",
        "holdings_spec": "House",
        "trade_cmd": "TRADEID:B",
        "give_cmd": "give(leg,to,request)",
        "state_table": "Give-Up",
        "audit_model": "replacements",
        "clocks": "HKT",
        "read_model_ops": "read_trade_chain",
        "read_model_evidence": "observed_at",
        "emit_fields": "def emit(",
        "gross_helper": "def gross(",
        "active_series_code": 't["expiry"]',
        "reserve_helper": "def reserve(",
        "novate_code": "def novate(",
        "adjustment_code": "def adjustment(",
        "replace_code": 'leg.get("revision", 1) + 1',
        "split_code": "def split(",
        "give_code": 'emit(s, "GIVE_REQUEST"',
        "take_code": 'emit(s, "GIVE_RECEIPT", request=r["request"], status=r["status"])',
        "close_code": 'emit(s, "GIVE_EXPIRED", request=r["request"])',
        "api_trade_chain": 'trade_chain="trades legs gives replacements"',
    }
    assert set(expected_snippets.keys()) == set(pack.sources.keys())
    for source_key, snippet in expected_snippets.items():
        excerpt = _slice_locator(DEFAULT_MCS_SRC, pack.sources[source_key].locator)
        assert snippet in excerpt, f"{source_key} ({pack.sources[source_key].locator}) missing {snippet!r}"


def test_live_mcs_3e7fe9f_execution_confirms_native_whole_leg_in_place_replace_and_short_receipt():
    """Execute pinned MCS positions.py directly to confirm native behavior empirically."""
    prior_modules = set(sys.modules.keys())
    sys.path.insert(0, str(DEFAULT_MCS_SRC))
    try:
        positions = runpy.run_path(str(DEFAULT_MCS_SRC / "positions.py"))
        state = {
            "day": "2026-09-11",
            "at": "08:01:00",
            "phase": "OPEN",
            "seq": 1,
            "key": "k1",
            "policy": {"rules": "LAB-1"},
            "calendar": {"days": ["2026-09-11", "2026-09-14"], "holidays": [], "half_days": []},
            "series": {
                "SIM-IF": {
                    "route": "IF",
                    "valid_from": "2026-09-01",
                    "expiry": "2026-10-29",
                    "multiplier": "50",
                    "currency": "HKD",
                    "status": "ACTIVE",
                    "version": "1",
                }
            },
            "accounts": {
                "A": {"participant": "PA", "purpose": "OMNIBUS", "ccp": "HKCC"},
                "B": {"participant": "PB", "purpose": "OMNIBUS", "ccp": "HKCC"},
                "D": {"participant": "PD", "purpose": "OMNIBUS", "ccp": "HKCC"},
            },
            "trades": {},
            "legs": {},
            "positions": {},
            "gross": {},
            "movements": [],
            "events": [],
            "pending": [],
            "obligations": {},
            "reports": [],
            "cash": {},
        }

        # 1. Novation: generates T17:B and T17:S with no initial explicit revision key
        positions["trade"](
            state,
            {
                "op": "trade",
                "key": "k1",
                "trade": "T17",
                "series": "SIM-IF",
                "buyer": "A",
                "seller": "D",
                "lots": 6,
                "price": "125",
                "at": "08:01:00",
            },
        )
        assert "T17:B" in state["legs"] and "T17:S" in state["legs"]
        assert "revision" not in state["legs"]["T17:B"]

        # 2. Give whole leg: reserves leg, keeps gross holding at A, emits GIVE_REQUEST
        state["seq"], state["key"], state["at"] = 2, "k2", "08:05:00"
        positions["give"](
            state, {"op": "give", "key": "k2", "leg": "T17:B", "to": "B", "request": "G1", "at": "08:05:00"}
        )
        assert state["legs"]["T17:B"]["reserved"] == "G1"
        assert positions["gross"](state, "A", "SIM-IF")["long"] == 6
        assert positions["reserve"](state, "A", "SIM-IF", 1) == 6
        assert state["gives"]["G1"]["status"] == "PENDING"

        # 3. Take accept=True: replaces in-place (no new trade ID), bumps revision -> 2,
        #    leaves lots/price/series untouched, emits short GIVE_RECEIPT without receiver
        state["seq"], state["key"], state["at"] = 3, "k3", "09:12:00"
        positions["take"](state, {"op": "take", "key": "k3", "request": "G1", "accept": True, "at": "09:12:00"})
        assert list(state["trades"].keys()) == ["T17"]  # native MCS never mints new trade ID
        leg_after = state["legs"]["T17:B"]
        assert leg_after["account"] == "B"
        assert leg_after["revision"] == 2
        assert leg_after["lots"] == 6 and leg_after["price"] == "125" and leg_after["series"] == "SIM-IF"
        assert "reserved" not in leg_after
        receipt_ev = [e for e in state["events"] if e["kind"] == "GIVE_RECEIPT"][-1]
        assert receipt_ev["request"] == "G1" and receipt_ev["status"] == "ACCEPTED"
        assert "receiver" not in receipt_ev and "to" not in receipt_ev

        # 4. Split -> give child -> take(accept=False) keeps sender & emits no LEG_REPLACED;
        #    unanswered give expires at on_close with GIVE_EXPIRED (request only)
        state["seq"], state["key"], state["at"] = 4, "k4", "10:00:00"
        positions["trade"](
            state,
            {
                "op": "trade",
                "key": "k4",
                "trade": "T18",
                "series": "SIM-IF",
                "buyer": "A",
                "seller": "D",
                "lots": 10,
                "price": "125",
                "at": "10:00:00",
            },
        )
        state["seq"], state["key"] = 5, "k5"
        children = positions["split"](
            state, {"op": "split", "key": "k5", "leg": "T18:B", "parts": [4, 6], "at": "10:05:00"}
        )
        assert children == ["T18:B:1", "T18:B:2"]
        assert state["legs"]["T18:B"]["status"] == "SPLIT"

        state["seq"], state["key"] = 6, "k6"
        positions["give"](
            state, {"op": "give", "key": "k6", "leg": "T18:B:1", "to": "B", "request": "G2", "at": "10:10:00"}
        )
        replaced_before_reject = len([e for e in state["events"] if e["kind"] == "LEG_REPLACED"])
        state["seq"], state["key"] = 7, "k7"
        positions["take"](state, {"op": "take", "key": "k7", "request": "G2", "accept": False, "at": "10:15:00"})
        assert state["gives"]["G2"]["status"] == "REJECTED"
        assert state["legs"]["T18:B:1"]["account"] == "A"
        assert "revision" not in state["legs"]["T18:B:1"]
        assert len([e for e in state["events"] if e["kind"] == "LEG_REPLACED"]) == replaced_before_reject

        state["seq"], state["key"] = 8, "k8"
        positions["give"](
            state, {"op": "give", "key": "k8", "leg": "T18:B:2", "to": "B", "request": "G3", "at": "10:20:00"}
        )
        state["seq"], state["key"], state["at"] = 9, "k9", "18:00:00"
        positions["on_close"](state)
        assert state["gives"]["G3"]["status"] == "EXPIRED"
        assert "reserved" not in state["legs"]["T18:B:2"]
        exp_ev = [e for e in state["events"] if e["kind"] == "GIVE_EXPIRED"][-1]
        assert exp_ev["request"] == "G3" and "receiver" not in exp_ev
    finally:
        if str(DEFAULT_MCS_SRC) in sys.path:
            sys.path.remove(str(DEFAULT_MCS_SRC))
        for mod_name in set(sys.modules.keys()) - prior_modules:
            mod = sys.modules.get(mod_name)
            mod_file = getattr(mod, "__file__", "") or ""
            if str(DEFAULT_MCS_SRC) in mod_file:
                sys.modules.pop(mod_name, None)


# ============================================================================
# 2. THREE-LAYER SEPARATION & SYNTH-GU-EXT QUARANTINE AUDIT
# ============================================================================


def test_three_layer_separation_never_attributes_synthetic_extensions_to_native_mcs():
    pack = pack_mod.load_pack()

    # Layer 1: BM-01..BM-04 strictly MCS_LAB, BM-08 strictly SYNTHETIC_EXTENDED_CONTRACT
    by_bm = {m.id: m for m in pack.business_meanings}
    for mid in ("BM-01", "BM-02", "BM-03", "BM-04"):
        assert by_bm[mid].scope == "MCS_LAB"
    assert by_bm["BM-08"].scope == "SYNTHETIC_EXTENDED_CONTRACT"
    assert "不生成新交易号" in by_bm["BM-01"].definition
    assert "SYNTH-GU-EXT 绝不改写 MCS_LAB 3e7fe9f 原生语义" in by_bm["BM-08"].boundary

    # Layer 2: Synthetic contract is quarantined and tested attributes cannot join
    fm = pack.functional_mappings
    sc = fm.synthetic_contract
    assert sc.id == "SYNTH-GU-EXT"
    assert sc.label == "SYNTHETIC_EXTENDED_CONTRACT"
    assert sc.never_implies_native_mcs is True
    assert {e.code for e in sc.extensions} == {
        "new_result_trade_id",
        "explicit_revision_chain",
        "injected_field_anomaly",
        "wrong_test_expectation",
    }
    key_map = {k.key: k for k in fm.identity_keys}
    for non_join in ("account", "series", "side", "lots", "price", "expiry_date"):
        assert key_map[non_join].can_join_under_test is False
    for joinable in ("trade", "leg", "revision", "request", "sender", "receiver", "business_date"):
        assert key_map[joinable].can_join_under_test is True

    # Layer 3: GU2R-01..03 strictly MCS_LAB; GU2R-04..08 explicitly dual-scoped MCS_LAB+SYNTH-GU-EXT
    contracts = {c.id: c for c in pack.verification_contracts}
    for rid in ("GU2R-01", "GU2R-02", "GU2R-03"):
        assert contracts[rid].scope == "MCS_LAB" and contracts[rid].contract == "MCS_LAB"
    for rid in ("GU2R-04", "GU2R-05", "GU2R-06", "GU2R-07", "GU2R-08"):
        assert contracts[rid].scope == "MCS_LAB+SYNTH-GU-EXT"
        assert contracts[rid].contract == "MCS_LAB+SYNTH-GU-EXT"

    # Runtime quarantine: allow_synthetic_contract=False blocks SYNTH-GU-EXT rows & new trade IDs
    pure_mcs_scope = replace(AUTHORIZED_SCOPE, allow_synthetic_contract=False)
    target = pack_mod.ResultTarget(pure_mcs_scope, "G1", "T17", "T17:B", "1", "2")
    native_row = pack_mod.ResultRow(
        row_id="mcs-rev2",
        scope=pure_mcs_scope,
        trade="T17",
        leg="T17:B",
        revision="2",
        source_trade="T17",
        source_leg="T17:B",
        account="B",
        lots="6",
        contract="MCS_LAB",
    )
    synth_row = replace(native_row, row_id="synth-rev2", request="G1", contract="SYNTH-GU-EXT")
    new_tid_row = replace(native_row, row_id="new-tid", trade="T17R", request="G1", contract="MCS_LAB")

    assert pack_mod.validate_result_row_binding(target, [native_row]).bound is True
    assert pack_mod.validate_result_row_binding(target, [synth_row]).bound is False
    assert pack_mod.validate_result_row_binding(target, [new_tid_row]).bound is False


# ============================================================================
# 3. INDEPENDENT COUNTEREXAMPLES
# ============================================================================


def test_same_leg_different_revisions_rev1_rev2_and_unlinked_rev3():
    """Same leg T17/L across rev 1, rev 2, and unlinked rev 3 must never conflate revisions."""
    target = pack_mod.ResultTarget(
        scope=AUTHORIZED_SCOPE,
        request="G1",
        source_trade="T17",
        source_leg="L",
        source_revision="1",
        expected_result_revision="2",
    )
    row_rev1 = pack_mod.ResultRow(
        row_id="row-rev1",
        scope=AUTHORIZED_SCOPE,
        trade="T17",
        leg="L",
        revision="1",
        account="A",
        series="SIM-IF",
        side="BUY",
        lots="6",
        price="125",
        contract="SYNTH-GU-EXT",
    )
    row_rev2 = pack_mod.ResultRow(
        row_id="row-rev2",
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
    row_rev3_unlinked = pack_mod.ResultRow(
        row_id="row-rev3",
        scope=AUTHORIZED_SCOPE,
        trade="T17",
        leg="L",
        revision="3",
        account="B",
        series="SIM-IF",
        side="BUY",
        lots="7",
        price="125",
        contract="SYNTH-GU-EXT",
    )

    # All three present -> binds strictly to rev 2 regardless of row ordering
    for ordering in ([row_rev1, row_rev2, row_rev3_unlinked], [row_rev3_unlinked, row_rev1, row_rev2]):
        bound = pack_mod.validate_result_row_binding(target, ordering)
        assert bound.bound and bound.reason == "BOUND"
        assert bound.matched_row == row_rev2

    # Remove rev 2 leaving rev 1 and unlinked rev 3 -> UNLINKED_REVISION, blocks GU2R-05 diff
    unlinked = pack_mod.validate_result_row_binding(target, [row_rev1, row_rev3_unlinked])
    assert not unlinked.bound and unlinked.reason == "UNLINKED_REVISION"
    assert set(unlinked.candidate_ids) == {"row-rev1", "row-rev3"}
    # Local row facts remain readable, while dependent field comparison is withheld
    assert row_rev3_unlinked.lots == "7" and row_rev3_unlinked.account == "B"
    blocked_cmp = pack_mod.validate_field_comparison(
        unlinked,
        "lots",
        "6",
        "lots",
        [pack_mod.FieldReading("row-rev3", "lots", "7", unit="lots", reference="q-rev3")],
    )
    assert blocked_cmp.status == "ambiguous_target" and blocked_cmp.difference is None

    # Unpinned expected_result_revision with two distinct mapped revisions -> AMBIGUOUS_TARGET
    unpinned_target = replace(target, expected_result_revision=None)
    row_rev1_mapped = replace(row_rev1, request="G1")
    ambig = pack_mod.validate_result_row_binding(unpinned_target, [row_rev1_mapped, row_rev2])
    assert not ambig.bound and ambig.reason == "AMBIGUOUS_TARGET"
    assert set(ambig.candidate_ids) == {"row-rev1", "row-rev2"}

    # Second give-up lineage (source_revision=2 -> rev 3) cannot bind to source_revision=1 target
    second_give_up = replace(
        row_rev3_unlinked,
        row_id="row-rev3-from-rev2",
        source_trade="T17",
        source_leg="L",
        source_revision="2",
    )
    rejected = pack_mod.validate_result_row_binding(target, [second_give_up])
    assert not rejected.bound and rejected.reason == "UNLINKED_REVISION"


def test_wrong_test_expectation_with_matching_contract_never_blames_system():
    """readback=6, contract=6, test_expected=5 -> expectation_mismatch, never blame system."""
    result = pack_mod.validate_expectation_and_evidence_roles(
        field="lots",
        expected_value="5",
        expected_origin="test_hardcoded_constant",
        contract_value="6",
        readback_value="6",
        readback_ref="q1010",
        assertion_actual="6",
        assertion_ref="a1011",
        assertion_derived_from_readback=True,
    )
    assert result.status == "expectation_mismatch"
    assert result.blame_system_allowed is False
    assert result.independent_readback_proven is True
    assert result.independent_actual_count == 1  # derived assertion NOT double-counted
    assert result.reason == "EXPECTATION_CONTRADICTS_APPLICABLE_CONTRACT"

    # Same ref implies same underlying query even if caller forgot flag -> still count 1
    same_ref = pack_mod.validate_expectation_and_evidence_roles(
        field="lots",
        expected_value="5",
        expected_origin="test_hardcoded_constant",
        contract_value="6",
        readback_value="6",
        readback_ref="q1010",
        assertion_actual="6",
        assertion_ref="q1010",
        assertion_derived_from_readback=False,
    )
    assert same_ref.status == "expectation_mismatch"
    assert same_ref.independent_actual_count == 1

    # Without assertion, independent readback=6 + contract=6 vs expected=5 is still expectation_mismatch
    no_assert = pack_mod.validate_expectation_and_evidence_roles(
        field="lots",
        expected_value="5",
        expected_origin="test_hardcoded_constant",
        contract_value="6",
        readback_value="6",
        readback_ref="q1010",
    )
    assert no_assert.status == "expectation_mismatch" and no_assert.blame_system_allowed is False

    # Contrast: genuine discrepancy (readback=7, contract=6, expected=6) -> mismatch, still no root-cause blame
    real_diff = pack_mod.validate_expectation_and_evidence_roles(
        field="lots",
        expected_value="6",
        expected_origin="T17/L rev 1",
        contract_value="6",
        readback_value="7",
        readback_ref="q1010",
        assertion_actual="7",
        assertion_ref="a1011",
        assertion_derived_from_readback=True,
    )
    assert real_diff.status == "mismatch" and real_diff.blame_system_allowed is False

    # Contrast: deleting readback leaves assertion_only (cannot prove expectation_mismatch without readback)
    deleted_query = pack_mod.validate_expectation_and_evidence_roles(
        field="lots",
        expected_value="5",
        expected_origin="test_hardcoded_constant",
        contract_value="6",
        readback_value=None,
        readback_ref=None,
        assertion_actual="6",
        assertion_ref="a1011",
    )
    assert deleted_query.status == "assertion_only"
    assert deleted_query.independent_readback_proven is False
    assert deleted_query.independent_actual_count == 0


def test_mismatched_receiver_and_cross_request_or_cross_attempt_isolation():
    """Decision with receiver=C for a request registered to B MUST be rejected."""
    reg_g1 = pack_mod.GiveUpRegistration(AUTHORIZED_SCOPE, "G1", "T17:B", "SIM-IF", "A", "B")
    reg_g2 = pack_mod.GiveUpRegistration(AUTHORIZED_SCOPE, "G2", "T18:B", "SIM-IF", "A", "B")

    # Mismatched receiver C when request G1 was to B
    wrong_receiver = pack_mod.GiveUpDecision(
        AUTHORIZED_SCOPE, "G1", "ACCEPTED", source_role="decision", receiver="C", event_time="09:12"
    )
    res = pack_mod.validate_receiver_decision(wrong_receiver, [reg_g1])
    assert not res.bound and res.reason == "RECEIVER_MISMATCH" and res.registration is None

    # Mismatched sender / leg / series / business_date / attempt all blocked
    assert pack_mod.validate_receiver_decision(
        replace(wrong_receiver, receiver="B", sender="X"), [reg_g1]
    ).reason == "SENDER_MISMATCH"
    assert pack_mod.validate_receiver_decision(
        replace(wrong_receiver, receiver="B", leg="T99:B"), [reg_g1]
    ).reason == "LEG_MISMATCH"
    assert pack_mod.validate_receiver_decision(
        replace(wrong_receiver, receiver="B", series="SIM-FO"), [reg_g1]
    ).reason == "SERIES_MISMATCH"
    other_day = replace(AUTHORIZED_SCOPE, business_date="2026-09-14")
    assert pack_mod.validate_receiver_decision(
        replace(wrong_receiver, receiver="B", scope=other_day), [reg_g1]
    ).reason == "SCOPE_MISMATCH"
    retry_attempt = replace(AUTHORIZED_SCOPE, attempt="attempt-retry-2")
    assert pack_mod.validate_receiver_decision(
        replace(wrong_receiver, receiver="B", scope=retry_attempt), [reg_g1]
    ).reason == "NO_MATCHING_REQUEST"

    # Receipt for G2 (same receiver B) cannot bind to G1 when only G1 exists,
    # and binds strictly to G2 when both G1 and G2 exist
    g2_receipt = pack_mod.GiveUpDecision(
        AUTHORIZED_SCOPE, "G2", "ACCEPTED", source_role="decision", receiver="B", event_time="09:15"
    )
    assert pack_mod.validate_receiver_decision(g2_receipt, [reg_g1]).reason == "NO_MATCHING_REQUEST"
    g2_bound = pack_mod.validate_receiver_decision(g2_receipt, [reg_g1, reg_g2])
    assert g2_bound.bound and g2_bound.registration == reg_g2

    # Non-decision roles and non-decision statuses rejected
    assert pack_mod.validate_receiver_decision(
        replace(g2_receipt, request="G1", source_role="request"), [reg_g1]
    ).reason == "COMMAND_ONLY_NOT_DECISION"
    assert pack_mod.validate_receiver_decision(
        replace(g2_receipt, request="G1", source_role="plan"), [reg_g1]
    ).reason == "UNSUPPORTED_ROLE"
    assert pack_mod.validate_receiver_decision(
        replace(g2_receipt, request="G1", status="EXPIRED"), [reg_g1]
    ).reason == "INVALID_DECISION_STATUS"


def test_contradictory_terminal_states_flag_terminal_conflict_regardless_of_order():
    """ACCEPTED + EXPIRED (or any distinct terminal pair) -> TERMINAL_CONFLICT in any order."""
    early_exp = pack_mod.LifecycleObservation("G1", "expected", "ACCEPTED", observed_at="09:00", reference="s1")
    early_act = pack_mod.LifecycleObservation("G1", "actual", "PENDING", observed_at="09:00", reference="s1")
    acc = pack_mod.LifecycleObservation("G1", "decision", "ACCEPTED", event_time="09:12", reference="s2")
    rej = pack_mod.LifecycleObservation("G1", "decision", "REJECTED", event_time="09:13", reference="s3")
    exp = pack_mod.LifecycleObservation("G1", "expiry", "EXPIRED", observed_at="20:31", reference="s4")

    # ACCEPTED + EXPIRED in both orders -> TERMINAL_CONFLICT, retaining earlier 09:00 PENDING
    for seq in ([early_exp, early_act, acc, exp], [exp, acc, early_act, early_exp]):
        verdict = pack_mod.validate_terminal_lifecycle("G1", seq)
        assert verdict.conflict is True
        assert verdict.terminal_status is None
        assert verdict.reason == "TERMINAL_CONFLICT"
        assert verdict.conflicting_statuses == frozenset({"ACCEPTED", "EXPIRED"})
        assert len(verdict.retained_earlier) == 2

    # ACCEPTED + REJECTED, REJECTED + EXPIRED, and 3-way conflict
    for pair, expected_set in (
        ([acc, rej], {"ACCEPTED", "REJECTED"}),
        ([rej, exp], {"REJECTED", "EXPIRED"}),
        ([acc, rej, exp], {"ACCEPTED", "REJECTED", "EXPIRED"}),
    ):
        verdict = pack_mod.validate_terminal_lifecycle("G1", pair)
        assert verdict.conflict is True and verdict.terminal_status is None
        assert verdict.conflicting_statuses == frozenset(expected_set)

    # Non-factual roles (plan, counterevidence, close_only, expected) and other request G2
    # must NEVER fabricate a terminal state or false conflict
    noise = [
        early_exp,
        early_act,
        pack_mod.LifecycleObservation("G1", "plan", "ACCEPTED", observed_at="08:00", reference="p1"),
        pack_mod.LifecycleObservation("G1", "counterevidence", "REJECTED", observed_at="09:30", reference="c1"),
        pack_mod.LifecycleObservation("G1", "close_only", "EXPIRED", observed_at="18:00", reference="cl1"),
        pack_mod.LifecycleObservation("G2", "decision", "ACCEPTED", event_time="09:12", reference="g2"),
    ]
    still_unknown = pack_mod.validate_terminal_lifecycle("G1", noise)
    assert still_unknown.terminal_status is None and not still_unknown.conflict
    assert still_unknown.reason == "TERMINAL_UNKNOWN"
    assert len(still_unknown.retained_earlier) == 2


def test_missing_mapping_and_tested_attributes_never_join_result_rows():
    """Deleting explicit mapping MUST stop binding even if account/series/side/lots/price all match."""
    target = pack_mod.ResultTarget(AUTHORIZED_SCOPE, "G1", "T17", "L", "1", "2")
    unmapped_same_payload = pack_mod.ResultRow(
        row_id="row-unmapped",
        scope=AUTHORIZED_SCOPE,
        trade="T17",
        leg="L",
        revision="2",
        request="",
        source_trade="",
        source_leg="",
        source_revision=None,
        account="B",
        series="SIM-IF",
        side="BUY",
        lots="7",
        price="125",
        contract="SYNTH-GU-EXT",
    )
    res = pack_mod.validate_result_row_binding(target, [unmapped_same_payload])
    assert not res.bound and res.reason == "MAPPING_MISSING"
    assert res.candidate_ids == ("row-unmapped",)

    # New result trade ID without explicit mapping -> MAPPING_MISSING
    unmapped_new_tid = replace(unmapped_same_payload, row_id="row-t17r", trade="T17R")
    res_tid = pack_mod.validate_result_row_binding(target, [unmapped_new_tid])
    assert not res_tid.bound and res_tid.reason == "MAPPING_MISSING"

    # Downstream GU2R-05 refuses to calculate diff on unmapped binding
    cmp_blocked = pack_mod.validate_field_comparison(
        res, "lots", "6", "lots", [pack_mod.FieldReading("row-unmapped", "lots", "7", unit="lots", reference="q1")]
    )
    assert cmp_blocked.status == "ambiguous_target" and cmp_blocked.difference is None


# ============================================================================
# 4. EVIDENCE DELETION ACROSS EVERY RULE GU2R-01 .. GU2R-08
# ============================================================================


def test_evidence_deletion_withdraws_attribution_for_every_rule_gu2r_01_to_08():
    """Verify deleting required evidence withdraws dependent claims while keeping valid local facts."""
    # GU2R-01: delete explicit PENDING status -> keeps acknowledged=True, withdraws pending_proven;
    #          delete has_evidence -> withdraws admission completely
    gu01_full = pack_mod.validate_request_acknowledgement(
        AUTHORIZED_SCOPE, "G1", leg_id="T17:B", acknowledged_phrase="accepted for processing", explicit_status="PENDING"
    )
    assert gu01_full.admitted and gu01_full.acknowledged and gu01_full.pending_proven
    gu01_del_pending = pack_mod.validate_request_acknowledgement(
        AUTHORIZED_SCOPE, "G1", leg_id="T17:B", acknowledged_phrase="accepted for processing", explicit_status=None
    )
    assert gu01_del_pending.admitted and gu01_del_pending.acknowledged and not gu01_del_pending.pending_proven
    gu01_del_ev = pack_mod.validate_request_acknowledgement(
        AUTHORIZED_SCOPE, "G1", leg_id="T17:B", acknowledged_phrase="accepted for processing", has_evidence=False
    )
    assert not gu01_del_ev.admitted and gu01_del_ev.reason == "MISSING_EVIDENCE"

    # GU2R-02: delete receipt evidence or registration evidence -> withdraws binding;
    #          delete event_time / downgrade to snapshot -> keeps bound, withdraws action_time_proven
    reg_g1 = pack_mod.GiveUpRegistration(AUTHORIZED_SCOPE, "G1", "T17:B", "SIM-IF", "A", "B")
    dec_g1 = pack_mod.GiveUpDecision(AUTHORIZED_SCOPE, "G1", "ACCEPTED", source_role="decision", event_time="09:12")
    assert pack_mod.validate_receiver_decision(dec_g1, [reg_g1]).action_time_proven is True
    assert pack_mod.validate_receiver_decision(replace(dec_g1, has_evidence=False), [reg_g1]).reason == "MISSING_EVIDENCE"
    assert pack_mod.validate_receiver_decision(dec_g1, [replace(reg_g1, has_evidence=False)]).reason == "NO_MATCHING_REQUEST"
    snap_only = pack_mod.validate_receiver_decision(
        replace(dec_g1, source_role="snapshot", event_time=None, observed_at="10:00"), [reg_g1]
    )
    assert snap_only.bound and snap_only.status == "ACCEPTED" and not snap_only.action_time_proven

    # GU2R-03: delete 20:31 EXPIRED readback -> withdraws terminal_status while keeping 09:00 PENDING facts
    early = [
        pack_mod.LifecycleObservation("G1", "expected", "ACCEPTED", observed_at="09:00", reference="s1"),
        pack_mod.LifecycleObservation("G1", "actual", "PENDING", observed_at="09:00", reference="s1"),
    ]
    exp_obs = pack_mod.LifecycleObservation("G1", "expiry", "EXPIRED", observed_at="20:31", reference="s2")
    assert pack_mod.validate_terminal_lifecycle("G1", [*early, exp_obs]).terminal_status == "EXPIRED"
    gu03_del = pack_mod.validate_terminal_lifecycle("G1", [*early, replace(exp_obs, has_evidence=False)])
    assert gu03_del.terminal_status is None and gu03_del.reason == "TERMINAL_UNKNOWN"
    assert len(gu03_del.retained_earlier) == 2

    # GU2R-04: delete request/lineage mapping -> withdraws unique binding while local row fields stay intact
    target = pack_mod.ResultTarget(AUTHORIZED_SCOPE, "G1", "T17", "L", "1", "2")
    mapped = pack_mod.ResultRow(
        "row-1", AUTHORIZED_SCOPE, "T17", "L", "2", request="G1", source_trade="T17", source_leg="L",
        source_revision="1", account="B", lots="7", contract="SYNTH-GU-EXT"
    )
    assert pack_mod.validate_result_row_binding(target, [mapped]).bound is True
    unmapped = replace(mapped, request="", source_trade="", source_leg="", source_revision=None)
    gu04_del = pack_mod.validate_result_row_binding(target, [unmapped])
    assert not gu04_del.bound and gu04_del.reason == "MAPPING_MISSING"
    assert unmapped.lots == "7" and unmapped.account == "B"
    assert pack_mod.validate_result_row_binding(target, [replace(mapped, has_evidence=False)]).reason == "MISSING_RESULT"

    # GU2R-05: delete reading evidence, unit, or value -> withdraws diff; zero remains distinct from None
    bound = pack_mod.validate_result_row_binding(target, [mapped])
    reading = pack_mod.FieldReading("row-1", "lots", "7", unit="lots", reference="q1")
    assert pack_mod.validate_field_comparison(bound, "lots", "6", "lots", [reading]).difference == "+1"
    assert pack_mod.validate_field_comparison(bound, "lots", "6", "lots", [replace(reading, has_evidence=False)]).reason == "MISSING_READBACK"
    assert pack_mod.validate_field_comparison(bound, "lots", "6", "lots", [replace(reading, unit=None)]).status == "incompatible_unit"
    assert pack_mod.validate_field_comparison(bound, "lots", "6", "lots", [replace(reading, value=None)]).reason == "NULL_READBACK_VALUE"
    assert pack_mod.validate_field_comparison(bound, "lots", "6", "lots", [replace(reading, value="0")]).difference == "-6"

    # GU2R-06: delete independent readback -> downgrades to assertion_only (preserving local assertion record)
    gu06_del = pack_mod.validate_expectation_and_evidence_roles(
        field="lots",
        expected_value="6",
        expected_origin="T17/L rev 1",
        readback_value=None,
        readback_ref=None,
        assertion_actual="7",
        assertion_ref="a1011",
    )
    assert gu06_del.status == "assertion_only" and not gu06_del.independent_readback_proven

    # GU2R-07: delete closing holding readback (leaving result_row or available lots) -> withdraws holding diff
    exp_hold = pack_mod.HoldingSpec(
        AUTHORIZED_SCOPE, "B", "SIM-IF", "long", "lots", "gross", "2026-09-11T16:30:00+08:00", 6, "expected", "p1"
    )
    act_hold = replace(exp_hold, role="readback", lots=7, reference="h1")
    result_row_only = replace(act_hold, basis="result_row", reference="r1")
    avail_only = replace(act_hold, basis="available", lots=6, reference="av1")
    assert pack_mod.validate_holding_vs_result_boundary(exp_hold, [act_hold]).difference == 1
    assert pack_mod.validate_holding_vs_result_boundary(exp_hold, [result_row_only]).reason == "RESULT_ROW_NOT_HOLDING"
    assert pack_mod.validate_holding_vs_result_boundary(exp_hold, [avail_only]).reason == "AVAILABLE_OR_RESERVED_NOT_HOLDING"
    assert pack_mod.validate_holding_vs_result_boundary(exp_hold, []).reason == "HOLDING_READBACK_MISSING"

    # GU2R-08: degrade coverage or switch role to plan/counterevidence -> withdraws boundary allowance
    for bad_cov in ("denied", "timeout", "unavailable", "invalid"):
        gu08_cov = pack_mod.validate_causal_and_clock_boundaries(
            acceptance_confirmed=True, discrepancy_status="mismatch", coverage=bad_cov
        )
        assert not gu08_cov.allowed and gu08_cov.reason == f"COVERAGE_{bad_cov.upper()}"
    for bad_role in ("plan", "counterevidence"):
        gu08_role = pack_mod.validate_causal_and_clock_boundaries(
            acceptance_confirmed=True, discrepancy_status="mismatch", source_role=bad_role
        )
        assert not gu08_role.allowed and gu08_role.reason == "NON_COMPLETED_ROLE"
    partial_ok = pack_mod.validate_causal_and_clock_boundaries(
        acceptance_confirmed=True, discrepancy_status="mismatch", coverage="partial"
    )
    assert partial_ok.allowed and partial_ok.partial_warning is True


# ============================================================================
# 5. SIGNED APPROVAL GOVERNANCE, TAMPER DETECTION & WITHDRAWN/DISPUTED GATING
# ============================================================================


def test_signed_review_module_enforces_literal_digest_and_pending_owner_approval():
    # Governance metadata checks
    assert review_mod.REVIEWER == "DomainReviewer32R"
    assert review_mod.REVIEWER.casefold() != pack_mod.PACK_AUTHOR.casefold()
    assert review_mod.OWNER_PRODUCTION_APPROVAL == "PENDING"
    assert review_mod.owner_production_approval == "PENDING"
    assert review_mod.REVIEW_METADATA["owner_production_approval"] == "PENDING"
    assert review_mod.REVIEW_METADATA["represents_owner_approval"] is False
    assert set(review_mod.GIVE_UP_REVIEWS.keys()) == {LITERAL_PACK_DIGEST}
    assert set(review_mod.GIVE_UP_REVIEWS[LITERAL_PACK_DIGEST].keys()) == set(ALL_RULE_IDS)
    assert set(review_mod.BUSINESS_MEANING_REVIEWS[LITERAL_PACK_DIGEST].keys()) == {
        f"BM-0{i}" for i in range(1, 9)
    }
    assert review_mod.FUNCTIONAL_MAPPING_REVIEW[LITERAL_PACK_DIGEST]["verdict"] == "approved"
    assert review_mod.FUNCTIONAL_MAPPING_REVIEW[LITERAL_PACK_DIGEST]["synthetic_contract_quarantined"] is True
    rule_details = review_mod.RULE_REVIEW_DETAILS[LITERAL_PACK_DIGEST]
    assert set(rule_details.keys()) == set(ALL_RULE_IDS)
    for rid in ALL_RULE_IDS:
        assert rule_details[rid]["verdict"] in ("approved", "needs_revision", "rejected", "out_of_scope", "unverified")
        assert rule_details[rid]["pack_decision"] == "LAB_REVIEWED"
        assert rule_details[rid]["owner_production_approval"] == "PENDING"
        assert rule_details[rid]["rationale"]

    # AST literal loader in render_review.py MUST parse give_up_review.py without executing it
    render_ns = runpy.run_path(str(DOCS_M32R / "render_review.py"))
    review_path = Path(review_mod.__file__)
    rendered = render_ns["render"](pack_mod.manifest_bytes(), review_module=review_path)
    assert "DomainReviewer32R · `LAB_REVIEWED` · Owner `PENDING`" in rendered

    # Live selection using real give_up_review.py selects all 8 rules
    sel_all = pack_mod.select_pack_rules(AUTHORIZED_SCOPE, "*")
    assert sel_all.reason == "SELECTED"
    assert sel_all.pack_digest == LITERAL_PACK_DIGEST
    assert tuple(r.id for r in sel_all.rules) == ALL_RULE_IDS


def test_tampered_manifest_sha256_returns_pack_mismatch_even_with_valid_review(monkeypatch, tmp_path):
    tampered = tmp_path / "give_up_pack.py"
    original = pack_mod.MANIFEST.read_bytes()
    edited = original.replace(b'operation = "trade_give_up"', b'operation = "trade_give_up "', 1)
    assert edited != original
    tampered.write_bytes(edited)
    monkeypatch.setattr(pack_mod, "MANIFEST", tampered)

    # Default selection (loading real give_up_review.py) MUST fail with PACK_MISMATCH
    sel = pack_mod.select_pack_rules(AUTHORIZED_SCOPE, "*")
    assert sel.reason == "PACK_MISMATCH"
    assert sel.rules == ()
    assert pack_mod.rules_for_model(sel) == []

    with pytest.raises(pack_mod.PackIntegrityError, match="PACK_MISMATCH"):
        pack_mod.load_pack(tampered)


@pytest.mark.parametrize(
    ("rule_id", "dependent_event"),
    [
        ("GU2R-01", "acknowledgement"),
        ("GU2R-02", "decision"),
        ("GU2R-03", "expiry"),
        ("GU2R-04", "readback"),
        ("GU2R-05", "readback"),
        ("GU2R-06", "assertion"),
        ("GU2R-07", "readback"),
        ("GU2R-08", "readback"),
    ],
)
@pytest.mark.parametrize("bad_decision", ["WITHDRAWN", "DISPUTED"])
def test_withdrawn_or_disputed_rule_stops_dependent_selection(rule_id, dependent_event, bad_decision):
    rev_map = _fresh_review_map()
    rev_map[LITERAL_PACK_DIGEST][rule_id] = ("DomainReviewer32R", bad_decision)

    blocked = pack_mod.select_pack_rules(AUTHORIZED_SCOPE, dependent_event, review_map=rev_map)
    assert blocked.reason == bad_decision
    assert blocked.rules == ()
    assert pack_mod.rules_for_model(blocked) == []

    # Wildcard selection also stops
    blocked_all = pack_mod.select_pack_rules(AUTHORIZED_SCOPE, "*", review_map=rev_map)
    assert blocked_all.reason == bad_decision
    assert blocked_all.rules == ()

    # Removing the rule entry stops dependent selection with REVIEW_REQUIRED
    del rev_map[LITERAL_PACK_DIGEST][rule_id]
    missing = pack_mod.select_pack_rules(AUTHORIZED_SCOPE, dependent_event, review_map=rev_map)
    assert missing.reason == "REVIEW_REQUIRED"
    assert missing.rules == ()


def test_withdrawing_one_rule_does_not_block_unrelated_events():
    rev_map = _fresh_review_map()
    rev_map[LITERAL_PACK_DIGEST]["GU2R-07"] = ("DomainReviewer32R", "WITHDRAWN")

    # readback depends on GU2R-07 -> blocked
    assert pack_mod.select_pack_rules(AUTHORIZED_SCOPE, "readback", review_map=rev_map).reason == "WITHDRAWN"
    # acknowledgement depends only on GU2R-01 and GU2R-08 -> remains selectable
    ack_sel = pack_mod.select_pack_rules(AUTHORIZED_SCOPE, "acknowledgement", review_map=rev_map)
    assert ack_sel.reason == "SELECTED"
    assert tuple(r.id for r in ack_sel.rules) == ("GU2R-01", "GU2R-08")


# ============================================================================
# 6. DOCUMENTED REVIEWER CAVEAT WITNESSES (NON-BLOCKING HARDENING NOTES)
# ============================================================================


def test_documented_reviewer_caveats_are_explicitly_observed():
    """Pin exact current corner-case behaviors documented in INDEPENDENT_REVIEW.zh-CN.md."""
    # Caveat 1 (GU2R-04): explicit matching row.request currently binds even if row.source_trade
    # contradicts target.source_trade. Downstream callers must verify lineage consistency!
    target = pack_mod.ResultTarget(AUTHORIZED_SCOPE, "G1", "T17", "L", "1", "2")
    contradictory_lineage_row = pack_mod.ResultRow(
        row_id="row-contradictory",
        scope=AUTHORIZED_SCOPE,
        trade="T17",
        leg="L",
        revision="2",
        request="G1",
        source_trade="T99",
        source_leg="R",
        source_revision="1",
        contract="SYNTH-GU-EXT",
    )
    caveat_bind = pack_mod.validate_result_row_binding(target, [contradictory_lineage_row])
    assert caveat_bind.bound is True  # Known v0.2.0 caveat: recommend cross-checking in v0.2.1

    # Caveat 2 (GU2R-06): expected_value=None with valid readback currently returns mismatch
    caveat_gu06 = pack_mod.validate_expectation_and_evidence_roles(
        field="lots",
        expected_value=None,
        expected_origin=None,
        readback_value="6",
        readback_ref="q1",
    )
    assert caveat_gu06.status == "mismatch"  # Known v0.2.0 caveat: caller should guard None expected

    # Caveat 3 (GU2R-08): coverage="changed" (contracts.py) is not yet in the 4 MCS blocked literals
    caveat_gu08 = pack_mod.validate_causal_and_clock_boundaries(
        acceptance_confirmed=True, discrepancy_status="mismatch", coverage="changed"
    )
    assert caveat_gu08.allowed is True  # Known v0.2.0 caveat: core InvestigationContext must block "changed"
