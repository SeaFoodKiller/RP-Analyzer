"""Independent Domain Review adversarial test suite for M3.2-R Gate T2-04.

Authored independently from rule authoring and implementation to verify:
1. Byte-level integrity and governance lock of `mcs_lab.give_up 0.2.0`
   (`PACK_DIGEST == 4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5`,
   `LAB_REVIEWED`, `owner_production_approval == "PENDING"`) and untouched legacy
   `MCS_LAB 0.1.2` (`bc20ab469f90252ce3b9a481e13dd8cf9161f60d4a16f279573d6d340a46ec2b`).
2. Real per-target rule selection, prompt-builder visibility, saved-packet
   prompt-digest diffing, and actual runtime execution across `IF`, `FX`, `SF`,
   unknown/contradictory products, wrong version/digest, unauthorized/denied
   coverage, unreadable coverage, and `CCD`.
3. Adversarial boundary counterexamples derived directly from the T2-04 and
   `GU2R-01..08` business contracts (independent of the implementation under test).

Strictly offline: zero live Gemini API calls.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from rp_analyzer_agent.domains.clearing import give_up_pack, give_up_review, lab
from rp_analyzer_agent.domains.clearing.give_up_pack import PACK_DIGEST, PACK_VERSION
from rp_analyzer_agent.m32r.contracts import (
    ContextFragment,
    FieldObservation,
    InvestigationContext,
    ProposalBundle,
    ProposedEvent,
    SpanRef,
    canonical_digest,
)
from rp_analyzer_agent.m32r.prompts import (
    build_extraction_request,
    diff_extraction_prompt_digests,
)
from rp_analyzer_agent.m32r.provider import (
    _packet_checksum,
    fetch_proposals,
    get_provider_dispatch_stats,
)
from rp_analyzer_agent.m32r.render import project_to_business
from rp_analyzer_agent.m32r.workflow import (
    resolve_pack_rules,
    rules_payload_for_arm,
    run_investigation,
)

EXPECTED_GIVE_UP_DIGEST = "4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5"
EXPECTED_LEGACY_MCS_LAB_DIGEST = "bc20ab469f90252ce3b9a481e13dd8cf9161f60d4a16f279573d6d340a46ec2b"
ALL_GU2R_IDS = {f"GU2R-0{i}" for i in range(1, 9)}

HEADER = "trade | leg | rev | account | series | side | lots | price"

IF_NO_ASSERTION_LINES = [
    "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
    "08:02 返回 clearing trades\n" + HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
    '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
    '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
    "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
    "        account B | series SIM-IF | BUY | 7 lots | 125 points",
]

IF_WITH_ASSERTION_LINES = [
    *IF_NO_ASSERTION_LINES,
    "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。",
]

FX_NO_ASSERTION_LINES = [
    "业务日 2026-09-11，FX 合约 SIM-FX，合约到期日 2026-12-18。",
    "08:02 返回 clearing trades\n" + HEADER + "\nT88   | L   | 1   | A       | SIM-FX | BUY  | 10   | 7.25",
    '08:05 Give-Up request {"request":"G8","trade":"T88","leg":"L","rev":1,"from":"A","to":"B"}',
    '09:12 Decision receipt {"request":"G8","receiver":"B","status":"ACCEPTED"}',
    "10:10 查询 G8 结果，返回 1 行，来源 T88/L rev 1，结果 T88/L rev 2。\n"
    "        account B | series SIM-FX | BUY | 12 lots | 7.25 points",
]

FX_WITH_ASSERTION_LINES = [
    *FX_NO_ASSERTION_LINES,
    "10:11 核对 T88/L rev 2，数量应为 10 手，实测 12 手。",
]


def _make_context(
    lines: list[str],
    *,
    scenario: str = "Give-Up domain review check",
    attempt_id: str = "2",
    coverage: str = "complete",
) -> InvestigationContext:
    fragments = [
        ContextFragment(
            ref=f"s{idx}",
            kind="assertion" if any(k in text.lower() for k in ("expected", "actual", "应为", "实测")) else "log",
            text=text,
            source_ref=f"item:2:page:1:log:{idx}",
            item_id=2,
            page=1,
            log_id=idx,
        )
        for idx, text in enumerate(lines, start=1)
    ]
    return InvestigationContext(
        scenario=scenario,
        attempt_id=attempt_id,
        coverage=coverage,
        fragments=fragments,
        pages_read=[1],
        complete_pages=(coverage == "complete"),
    )


def _all_cited_rule_ids(result: Any) -> set[str]:
    return (
        {rid for fact in result.facts for rid in fact.rule_ids}
        | {rid for disc in result.discrepancies for rid in disc.rule_ids}
        | {rid for gap in result.gaps for rid in gap.rule_ids}
        | {rid for conf in result.conflicts for rid in conf.rule_ids}
    )


def _decode_extraction_user_payload(request: dict[str, Any]) -> dict[str, Any]:
    raw_text = request["body"]["contents"][0]["parts"][0]["text"]
    return json.loads(raw_text)


# ===========================================================================
# 1. Pack Integrity & Governance Lock (mcs_lab.give_up 0.2.0 & MCS_LAB 0.1.2)
# ===========================================================================


def test_give_up_pack_0_2_0_and_legacy_0_1_2_integrity_and_governance_lock():
    """Confirm 0.2.0 manifest SHA-256, independent LAB_REVIEWED sign-off, pending owner
    production approval, and untouched legacy MCS_LAB 0.1.2 digest."""
    assert PACK_DIGEST == EXPECTED_GIVE_UP_DIGEST
    assert give_up_pack.pack_digest() == EXPECTED_GIVE_UP_DIGEST
    assert PACK_VERSION == "0.2.0"

    pack = give_up_pack.load_pack(expected_digest=EXPECTED_GIVE_UP_DIGEST)
    assert pack.meta.id == "mcs_lab.give_up"
    assert pack.meta.version == "0.2.0"
    assert pack.meta.product == "IF"
    assert pack.meta.operation == "trade_give_up"
    assert {c.id for c in pack.verification_contracts} == ALL_GU2R_IDS

    assert give_up_review.REVIEWED_PACK_DIGEST == EXPECTED_GIVE_UP_DIGEST
    assert give_up_review.OWNER_PRODUCTION_APPROVAL == "PENDING"
    assert give_up_review.REVIEW_METADATA["represents_owner_approval"] is False
    reviews = give_up_review.GIVE_UP_REVIEWS[EXPECTED_GIVE_UP_DIGEST]
    assert set(reviews) == ALL_GU2R_IDS
    for rule_id, (reviewer, status) in reviews.items():
        assert status == "LAB_REVIEWED", f"{rule_id} not LAB_REVIEWED"
        assert reviewer.strip().casefold() != pack.meta.author.strip().casefold()

    assert lab.PACK_DIGEST == EXPECTED_LEGACY_MCS_LAB_DIGEST
    assert get_provider_dispatch_stats()["live_network_calls"] == 0


# ===========================================================================
# 2. In-Scope IF Positive Controls (Derivation & Exact Category Citations)
# ===========================================================================


def test_in_scope_if_positive_retains_contract_derivation_and_category_citations():
    """In-scope IF retains whole-leg contract derivation and cites exact GU2R-* categories
    (GU2R-02/03 receipts, GU2R-03 expiry, GU2R-04/05/08 result, GU2R-06/08 expectation)."""
    # A. IF with assertion: +1 mismatch cites GU2R-04/05/08; receipt cites GU2R-02/03
    ctx_if = _make_context(IF_WITH_ASSERTION_LINES)
    res_if = run_investigation(ctx_if, arm="R-S", pack_digest=PACK_DIGEST)
    lots = [d for d in res_if.discrepancies if d.field == "lots"]
    assert len(lots) == 1
    assert lots[0].status == "mismatch"
    assert lots[0].difference == "+1"
    assert set(lots[0].rule_ids) == {"GU2R-04", "GU2R-05", "GU2R-08"}

    dec_facts = [f for f in res_if.facts if f.kind == "decision"]
    assert dec_facts and all(set(f.rule_ids) == {"GU2R-02", "GU2R-03"} for f in dec_facts)

    biz = project_to_business(res_if, ctx_if, pack_version=PACK_VERSION, pack_digest=PACK_DIGEST)
    disc_claim = next(c for c in biz["facts"] if c["kind"] == "discrepancy")
    assert f"rule:GU2R-04:{PACK_VERSION}:{PACK_DIGEST}" in disc_claim["evidence_refs"]
    assert f"rule:GU2R-05:{PACK_VERSION}:{PACK_DIGEST}" in disc_claim["evidence_refs"]
    assert f"rule:GU2R-08:{PACK_VERSION}:{PACK_DIGEST}" in disc_claim["evidence_refs"]

    # B. IF WITHOUT assertion: in-scope whole-leg contract derives expected 6 -> +1
    res_no_ast = run_investigation(_make_context(IF_NO_ASSERTION_LINES), arm="R-S", pack_digest=PACK_DIGEST)
    lots_derived = [d for d in res_no_ast.discrepancies if d.field == "lots"]
    assert len(lots_derived) == 1
    assert lots_derived[0].difference == "+1"
    assert (lots_derived[0].expected_origin or "").startswith("适用合同推导")
    assert set(lots_derived[0].rule_ids) == {"GU2R-04", "GU2R-05", "GU2R-08"}

    # C. IF wrong test expectation (source 6, readback 6, test expected 5) -> expectation_mismatch citing GU2R-06
    wrong_exp_lines = [
        *IF_NO_ASSERTION_LINES[:-1],
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 6 lots | 125 points",
        "10:11 核对 T17/L rev 2，数量应为 5 手，实测 6 手。",
    ]
    res_we = run_investigation(_make_context(wrong_exp_lines), arm="R-S", pack_digest=PACK_DIGEST)
    lots_we = [d for d in res_we.discrepancies if d.field == "lots"]
    assert len(lots_we) == 1
    assert lots_we[0].status == "expectation_mismatch"
    assert set(lots_we[0].rule_ids) == {"GU2R-04", "GU2R-05", "GU2R-06", "GU2R-08"}

    # D. IF assertion_only (readback removed) -> cites GU2R-06/08, NOT GU2R-04/05
    no_rb_lines = [*IF_NO_ASSERTION_LINES[:-1], "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。"]
    res_ao = run_investigation(_make_context(no_rb_lines), arm="R-S", pack_digest=PACK_DIGEST)
    lots_ao = [d for d in res_ao.discrepancies if d.field == "lots"]
    assert len(lots_ao) == 1
    assert lots_ao[0].status == "assertion_only"
    assert set(lots_ao[0].rule_ids) == {"GU2R-06", "GU2R-08"}

    # E. IF closing expiry -> cites GU2R-03 without receiving_confirmation gap
    exp_lines = [
        "业务日 2026-09-11 HKT | IF 成交转出 Trade Give-Up | 成交 M6",
        "08:00 G1 leg M6:B:1 | A to B. Submit accepted for processing, PENDING.",
        "15:30 G1 check failed — expected ACCEPTED, actual PENDING.",
        "20:31 收市后 G1 的期末查询返回 EXPIRED。",
    ]
    res_exp = run_investigation(_make_context(exp_lines), arm="R-S", pack_digest=PACK_DIGEST)
    assert not any(g.kind == "receiving_confirmation" for g in res_exp.gaps)
    exp_facts = [f for f in res_exp.facts if f.kind == "expiry"]
    assert exp_facts and all(f.rule_ids == ["GU2R-03"] for f in exp_facts)


# ===========================================================================
# 3. Out-of-Scope FX & Neighbor Isolation (Real PACK_DIGEST & Explicit Rules)
# ===========================================================================


def test_fx_target_retains_direct_plus_two_stops_derivation_and_attaches_zero_if_rules():
    """FX (10 -> 12 lots) keeps direct provable +2, stops IF whole-leg contract derivation,
    and attaches zero IF rule IDs."""
    # With assertion -> direct +2, rule_ids == []
    res_fx = run_investigation(_make_context(FX_WITH_ASSERTION_LINES), arm="R-D", proposals=ProposalBundle(), pack_digest=PACK_DIGEST)
    lots = [d for d in res_fx.discrepancies if d.field == "lots"]
    assert len(lots) == 1
    assert lots[0].status == "mismatch"
    assert lots[0].difference == "+2"
    assert lots[0].rule_ids == []
    assert _all_cited_rule_ids(res_fx) == set()

    # Without assertion -> NO out-of-scope contract derivation
    res_fx_no_ast = run_investigation(_make_context(FX_NO_ASSERTION_LINES), arm="R-S", pack_digest=PACK_DIGEST)
    assert res_fx_no_ast.discrepancies == []
    assert _all_cited_rule_ids(res_fx_no_ast) == set()

    # Wrong test expectation on FX (orig 10, readback 10, expected 8) -> direct mismatch +2, NOT IF contract expectation_mismatch
    fx_wrong_exp = [
        *FX_NO_ASSERTION_LINES[:-1],
        "10:10 查询 G8 结果，返回 1 行，来源 T88/L rev 1，结果 T88/L rev 2。\n"
        "        account B | series SIM-FX | BUY | 10 lots | 7.25 points",
        "10:11 核对 T88/L rev 2，数量应为 8 手，实测 10 手。",
    ]
    res_fx_we = run_investigation(_make_context(fx_wrong_exp), arm="R-S", pack_digest=PACK_DIGEST)
    lots_we = [d for d in res_fx_we.discrepancies if d.field == "lots"]
    assert len(lots_we) == 1
    assert lots_we[0].status == "mismatch"
    assert lots_we[0].difference == "+2"
    assert lots_we[0].rule_ids == []


def test_fixed_fx_target_invariant_when_neighbor_flips_sf_to_if_while_colocated_if_gets_rules():
    """Varying neighbor T99 from SIM-SF to SIM-IF leaves FX G8 identical under BOTH real
    PACK_DIGEST and explicit pack_rules; a co-located IF request G9 DOES receive IF rules."""
    explicit_pack = {
        "applicable_products": ["IF"],
        "give_up_receipt": ["GU-IF-RCP"],
        "give_up_result": ["GU-IF-ONLY"],
    }

    snapshots_real = []
    snapshots_explicit = []
    for neighbor_prod in ("SF", "IF"):
        neighbor = (
            "08:02 返回 clearing trades\n"
            + HEADER
            + f"\nT99   | L   | 1   | X       | SIM-{neighbor_prod} | BUY  | 10   | 7.25"
        )
        ctx = _make_context([*FX_WITH_ASSERTION_LINES, neighbor])

        res_real = run_investigation(ctx, arm="R-D", proposals=ProposalBundle(), pack_digest=PACK_DIGEST)
        lots_real = [d for d in res_real.discrepancies if d.field == "lots"]
        assert len(lots_real) == 1 and lots_real[0].difference == "+2" and lots_real[0].rule_ids == []
        assert _all_cited_rule_ids(res_real) == set()
        snapshots_real.append((lots_real[0].status, lots_real[0].difference, lots_real[0].rule_ids, res_real.outcome))

        res_exp = run_investigation(
            ctx,
            arm="R-D",
            proposals=ProposalBundle(),
            pack_rules=explicit_pack,
            pack_digest="c" * 64,
            pack_version="1.0.0",
        )
        lots_exp = [d for d in res_exp.discrepancies if d.field == "lots"]
        assert len(lots_exp) == 1 and lots_exp[0].difference == "+2" and lots_exp[0].rule_ids == []
        assert _all_cited_rule_ids(res_exp) == set()
        snapshots_explicit.append((lots_exp[0].status, lots_exp[0].difference, lots_exp[0].rule_ids, res_exp.outcome))

    assert snapshots_real[0] == snapshots_real[1]
    assert snapshots_explicit[0] == snapshots_explicit[1]

    # Co-located FX request G8 + IF request G9 in the SAME log -> ONLY G9 receives IF rules!
    colocated_lines = [
        *FX_WITH_ASSERTION_LINES,
        "08:02 返回 clearing trades\n" + HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:06 Give-Up request {"request":"G9","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:15 Decision receipt {"request":"G9","receiver":"B","status":"ACCEPTED"}',
        "10:12 查询 G9 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points",
        "10:13 核对 T17/L rev 2，数量应为 6 手，实测 7 手。",
    ]
    ctx_co = _make_context(colocated_lines)
    for kwargs in (
        {"pack_digest": PACK_DIGEST},
        {"pack_rules": explicit_pack, "pack_digest": "c" * 64, "pack_version": "1.0.0"},
    ):
        res_co = run_investigation(ctx_co, arm="R-S", **kwargs)
        g8_lots = [d for d in res_co.discrepancies if "T88/L" in d.target_object and d.field == "lots"][0]
        g9_lots = [d for d in res_co.discrepancies if "T17/L" in d.target_object and d.field == "lots"][0]
        g8_dec = [f for f in res_co.facts if f.kind == "decision" and f.subject == "G8"]
        g9_dec = [f for f in res_co.facts if f.kind == "decision" and f.subject == "G9"]

        assert g8_lots.difference == "+2" and g8_lots.rule_ids == []
        assert g8_dec and all(f.rule_ids == [] for f in g8_dec)
        assert g9_lots.difference == "+1" and len(g9_lots.rule_ids) >= 1
        assert g9_dec and all(len(f.rule_ids) >= 1 for f in g9_dec)


# ===========================================================================
# 4. Fail-Closed Scope Checks (Unknown, Contradictory, Digest, Unauth, CCD)
# ===========================================================================


def test_unknown_contradictory_wrong_digest_unauth_and_ccd_fail_closed_under_real_pack():
    """Unknown SIM-ZZ, missing series, contradictory SIM-FX+SIM-IF on the same leg, wrong
    digest, unauthorized scope, and CCD operation MUST fail closed under real PACK_DIGEST."""
    # 1. Unknown SIM-ZZ (with and without assertion)
    zz_no_ast = [
        "业务日 2026-09-11，ZZ 合约 SIM-ZZ，合约到期日 2026-12-18。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT89   | L   | 1   | A       | SIM-ZZ | BUY  | 10   | 7.25",
        '08:05 Give-Up request {"request":"G9","trade":"T89","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G9","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G9 结果，返回 1 行，来源 T89/L rev 1，结果 T89/L rev 2。\n"
        "        account B | series SIM-ZZ | BUY | 12 lots | 7.25 points",
    ]
    res_zz_no = run_investigation(_make_context(zz_no_ast), arm="R-S", pack_digest=PACK_DIGEST)
    assert res_zz_no.discrepancies == [] and _all_cited_rule_ids(res_zz_no) == set()
    res_zz = run_investigation(
        _make_context([*zz_no_ast, "10:11 核对 T89/L rev 2，数量应为 10 手，实测 12 手。"]),
        arm="R-S",
        pack_digest=PACK_DIGEST,
    )
    assert [d.difference for d in res_zz.discrepancies if d.field == "lots"] == ["+2"]
    assert _all_cited_rule_ids(res_zz) == set()

    # 2. Missing series (isolated)
    missing_no_ast = [
        "业务日 2026-09-11。",
        "08:02 返回 clearing trades\ntrade | leg | rev | account | side | lots | price\nT55   | L   | 1   | A       | BUY  | 10   | 100",
        '08:05 Give-Up request {"request":"G5","trade":"T55","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G5","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G5 结果，返回 1 行，来源 T55/L rev 1，结果 T55/L rev 2。\n        account B | BUY | 12 lots | 100 points",
    ]
    res_miss_no = run_investigation(_make_context(missing_no_ast), arm="R-S", pack_digest=PACK_DIGEST)
    assert res_miss_no.discrepancies == [] and _all_cited_rule_ids(res_miss_no) == set()

    # 3. Contradictory products on SAME target leg (SIM-IF source + SIM-FX readback)
    contra_no_ast = [
        "业务日 2026-09-11。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT66   | L   | 1   | A       | SIM-IF | BUY  | 10   | 100",
        '08:05 Give-Up request {"request":"G6","trade":"T66","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G6","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G6 结果，返回 1 行，来源 T66/L rev 1，结果 T66/L rev 2。\n"
        "        account B | series SIM-FX | BUY | 12 lots | 100 points",
    ]
    res_contra_no = run_investigation(_make_context(contra_no_ast), arm="R-S", pack_digest=PACK_DIGEST)
    assert res_contra_no.discrepancies == [] and _all_cited_rule_ids(res_contra_no) == set()
    res_contra = run_investigation(
        _make_context([*contra_no_ast, "10:11 核对 T66/L rev 2，数量应为 10 手，实测 12 手。"]),
        arm="R-S",
        pack_digest=PACK_DIGEST,
    )
    assert [d.difference for d in res_contra.discrepancies if d.field == "lots"] == ["+2"]
    assert _all_cited_rule_ids(res_contra) == set()

    # 4. Wrong pack digest -> fails closed (no contract derivation, zero rules)
    res_bad_dig = run_investigation(_make_context(IF_NO_ASSERTION_LINES), arm="R-S", pack_digest="0" * 64)
    assert res_bad_dig.discrepancies == [] and _all_cited_rule_ids(res_bad_dig) == set()

    # 5. Unauthorized scope (authorized=False) & denied coverage under real PACK_DIGEST
    res_unauth = run_investigation(
        _make_context(IF_NO_ASSERTION_LINES),
        arm="R-S",
        pack_digest=PACK_DIGEST,
        pack_scope={"authorized": False},
    )
    assert res_unauth.discrepancies == [] and _all_cited_rule_ids(res_unauth) == set()

    res_denied = run_investigation(
        _make_context(IF_NO_ASSERTION_LINES, coverage="denied"),
        arm="R-S",
        pack_digest=PACK_DIGEST,
    )
    assert res_denied.outcome == "DENIED"
    assert res_denied.discrepancies == [] and _all_cited_rule_ids(res_denied) == set()

    # 6. Wrong operation (CCD on target IF) under real PACK_DIGEST -> zero rules
    ccd_ctx = _make_context(
        [
            "业务日 2026-09-11 HKT | CCD C21 revision 1 | 目标 IF",
            "14:30 IF check #2 WAITING",
            "14:31 IF check #2 expected READY actual WAITING",
        ]
    )
    res_ccd = run_investigation(ccd_ctx, arm="R-S", pack_digest=PACK_DIGEST)
    assert _all_cited_rule_ids(res_ccd) == set()


# ===========================================================================
# 5. Prompt Builder & Saved-Packet Prompt-Diff Audit
# ===========================================================================


def test_extraction_prompt_includes_reviewed_clauses_for_pure_if_and_omits_for_out_of_scope():
    """Inspect exact JSON request built by prompts.build_extraction_request:
    pure IF gets GU2R-01..08 meanings/evidence only; FX, FX+IF mixed, unknown, denied,
    and CCD get reference_clauses == {}."""
    if_ctx = _make_context(IF_WITH_ASSERTION_LINES)
    fx_ctx = _make_context(FX_WITH_ASSERTION_LINES)
    mixed_ctx = _make_context(
        [
            *FX_WITH_ASSERTION_LINES,
            "08:02 返回 clearing trades\n" + HEADER + "\nT99   | L   | 1   | X       | SIM-IF | BUY  | 10   | 7.25",
        ]
    )
    unknown_ctx = _make_context(
        [
            "业务日 2026-09-11。",
            '08:05 Give-Up request {"request":"G5","trade":"T55","leg":"L","rev":1,"from":"A","to":"B"}',
        ]
    )
    denied_ctx = _make_context(IF_WITH_ASSERTION_LINES, coverage="denied")
    ccd_ctx = _make_context(
        [
            "业务日 2026-09-11 HKT | CCD C21 revision 1 | 目标 IF",
            "14:30 IF check #2 WAITING",
        ]
    )

    # Pure IF -> reviewed GU2R-01..08 meanings/evidence ONLY (no examples/tests/validators/sources)
    if_rules = rules_payload_for_arm("R-C", PACK_DIGEST, context=if_ctx)
    req_if = build_extraction_request(if_ctx, rules_payload=if_rules)
    decoded_if = _decode_extraction_user_payload(req_if)
    clauses = decoded_if["reference_clauses"]
    assert set(clauses) == ALL_GU2R_IDS
    for rule_id, body in clauses.items():
        assert set(body.keys()) == {"version", "scope", "meaning", "evidence"}, rule_id
        assert body["version"] == PACK_VERSION

    # R-B parity on pure IF -> empty {}
    rb_rules = rules_payload_for_arm("R-B", PACK_DIGEST, context=if_ctx)
    req_rb = build_extraction_request(if_ctx, rules_payload=rb_rules)
    assert _decode_extraction_user_payload(req_rb)["reference_clauses"] == {}
    assert req_rb["visible_digest"] == req_if["visible_digest"]
    assert req_rb["template_digest"] == req_if["template_digest"]
    assert req_rb["schema_digest"] == req_if["schema_digest"]
    assert req_rb["rules_digest"] != req_if["rules_digest"]

    # FX, FX+IF mixed, unknown, CCD -> reference_clauses == {} in build_extraction_request
    for label, ctx in (
        ("fx", fx_ctx),
        ("mixed_fx_if", mixed_ctx),
        ("unknown", unknown_ctx),
        ("ccd", ccd_ctx),
    ):
        payload = rules_payload_for_arm("R-C", PACK_DIGEST, context=ctx)
        assert payload == {}, f"Unexpected non-empty prompt clauses for {label}: {list(payload)}"
        req = build_extraction_request(ctx, rules_payload=payload)
        assert _decode_extraction_user_payload(req)["reference_clauses"] == {}, label
        assert req["rules_digest"] == canonical_digest({}), label

    # Denied context -> rules_payload_for_arm returns {} AND build_extraction_request blocks entirely
    assert rules_payload_for_arm("R-C", PACK_DIGEST, context=denied_ctx) == {}
    with pytest.raises(ValueError, match="No readable authorized context"):
        build_extraction_request(denied_ctx, rules_payload={})


def test_diff_extraction_prompt_digests_flags_legacy_if_rules_vs_new_omitted_rules_replay():
    """diff_extraction_prompt_digests cleanly flags legacy FX prompt (with IF rules) vs
    new T2-04 FX prompt (omitted rules {}) while visible/template/schema remain unchanged."""
    fx_ctx = _make_context(FX_WITH_ASSERTION_LINES)
    legacy_if_rules = rules_payload_for_arm("R-C", PACK_DIGEST, target_product="IF")
    current_omitted_rules = rules_payload_for_arm("R-C", PACK_DIGEST, context=fx_ctx)
    assert len(legacy_if_rules) == 8
    assert current_omitted_rules == {}

    recorded_legacy = build_extraction_request(fx_ctx, rules_payload=legacy_if_rules)
    current_prompt = build_extraction_request(fx_ctx, rules_payload=current_omitted_rules)
    diff = diff_extraction_prompt_digests(recorded_legacy, current_prompt)

    assert diff["prompt_changed"] is True
    assert diff["changed_fields"] == ["request_digest", "rules_digest"]
    assert diff["rules_omitted_in_recorded"] is False
    assert diff["rules_omitted_in_current"] is True
    assert diff["recorded_digests"]["visible_digest"] == diff["current_digests"]["visible_digest"]
    assert diff["recorded_digests"]["template_digest"] == diff["current_digests"]["template_digest"]
    assert diff["recorded_digests"]["schema_digest"] == diff["current_digests"]["schema_digest"]


# ===========================================================================
# 6. Adversarial T2-04 Boundary Counterexamples (Contract-Independent)
# ===========================================================================


def test_wrong_pack_version_must_fail_closed_without_derivation_or_forged_citation():
    """T2-04 B1: A mismatched pack_version (e.g. '0.1.2' against 0.2.0 digest) MUST fail
    closed: resolve_pack_rules returns None, contract derivation stops, rule_ids == [],
    and no forged 'rule:GU2R-*:0.1.2:<0.2.0-digest>' citation may be emitted."""
    resolved, _, _ = resolve_pack_rules(pack_digest=PACK_DIGEST, pack_version="0.1.2", product="IF")
    assert resolved is None

    ctx_no_ast = _make_context(IF_NO_ASSERTION_LINES)
    res_no_ast = run_investigation(ctx_no_ast, arm="R-S", pack_digest=PACK_DIGEST, pack_version="0.1.2")
    assert res_no_ast.discrepancies == []
    assert _all_cited_rule_ids(res_no_ast) == set()

    ctx_ast = _make_context(IF_WITH_ASSERTION_LINES)
    res_ast = run_investigation(ctx_ast, arm="R-S", pack_digest=PACK_DIGEST, pack_version="0.1.2")
    assert [d.difference for d in res_ast.discrepancies if d.field == "lots"] == ["+1"]
    assert _all_cited_rule_ids(res_ast) == set()
    biz = project_to_business(
        res_ast,
        ctx_ast,
        pack_version=res_ast.model_meta.get("pack_version"),
        pack_digest=PACK_DIGEST,
    )
    for claim in biz["facts"]:
        assert not any(ref.startswith("rule:") for ref in claim["evidence_refs"])


def test_unknown_product_target_must_not_inherit_if_rules_from_neighbor_in_tab_or_multiline_log():
    """T2-04 B2: Unknown-product target G5 (T55/L) co-logged with neighbor T99 in a
    tab-separated table or multi-line plain log MUST NOT inherit IF rules or IF contract
    derivation when neighbor T99 changes from SIM-SF to SIM-IF."""
    variants = [
        (
            "tab_table",
            lambda nb: (
                "08:02 返回 clearing trades\n"
                "trade\tleg\trev\taccount\tseries\tside\tlots\tprice\n"
                "T55\tL\t1\tA\t-\tBUY\t10\t100\n"
                f"T99\tL\t1\tX\tSIM-{nb}\tBUY\t6\t125"
            ),
        ),
        (
            "multiline_plain",
            lambda nb: (
                "08:02 Novation T55/L rev 1 account A BUY 10 lots\n"
                f"08:02 Novation T99/L rev 1 account X series SIM-{nb} BUY 6 lots"
            ),
        ),
    ]

    for label, make_nov_frag in variants:
        for nb in ("SF", "IF"):
            base_lines = [
                "业务日 2026-09-11。",
                make_nov_frag(nb),
                '08:05 Give-Up request {"request":"G5","trade":"T55","leg":"L","rev":1,"from":"A","to":"B"}',
                '09:12 Decision receipt {"request":"G5","receiver":"B","status":"ACCEPTED"}',
                "10:10 查询 G5 结果，返回 1 行，来源 T55/L rev 1，结果 T55/L rev 2。\n"
                "        account B | BUY | 12 lots | 100 points",
            ]
            # Without assertion: unknown target MUST NOT trigger IF contract derivation
            res_no_ast = run_investigation(_make_context(base_lines), arm="R-S", pack_digest=PACK_DIGEST)
            assert res_no_ast.discrepancies == [], f"{label} neighbor={nb} leaked contract derivation"
            assert _all_cited_rule_ids(res_no_ast) == set(), f"{label} neighbor={nb} leaked IF rules"

            # With assertion: direct +2 preserved, ZERO IF rules attached
            res_ast = run_investigation(
                _make_context([*base_lines, "10:11 核对 T55/L rev 2，数量应为 10 手，实测 12 手。"]),
                arm="R-S",
                pack_digest=PACK_DIGEST,
            )
            lots = [d for d in res_ast.discrepancies if d.field == "lots"]
            assert len(lots) == 1 and lots[0].difference == "+2", f"{label} neighbor={nb}"
            assert lots[0].rule_ids == [], f"{label} neighbor={nb} leaked {lots[0].rule_ids}"
            assert _all_cited_rule_ids(res_ast) == set(), f"{label} neighbor={nb} leaked fact rules"


def test_english_fx_give_up_with_if_neighbor_must_omit_unconfirmed_rules_from_prompt():
    """T2-04 B3a: Standard title-case 'FX Give-Up' co-logged with neighbor 'series SIM-IF'
    is ambiguous/mixed and MUST omit all IF reference clauses from build_extraction_request."""
    ctx = _make_context(
        [
            "Business date 2026-09-11: FX Give-Up for T88",
            '08:05 Give-Up request {"request":"G8","trade":"T88","leg":"L","rev":1,"from":"A","to":"B"}',
            "08:06 Neighbor trade T99 series SIM-IF",
        ],
        scenario="FX Give-Up with IF neighbor",
    )
    rules = rules_payload_for_arm("R-C", PACK_DIGEST, context=ctx)
    assert rules == {}, f"Leaked IF prompt rules onto FX Give-Up context: {sorted(rules)}"
    req = build_extraction_request(ctx, rules_payload=rules)
    assert _decode_extraction_user_payload(req)["reference_clauses"] == {}


def test_service_replay_fetch_proposals_must_expect_omitted_rules_on_fx_context(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """T2-04 B3b: provider.fetch_proposals MUST pass context into rules_payload_for_arm so
    FX / mixed / unknown / CCD contexts expect empty rules_digest and replay rules-omitted
    packets cleanly (while rejecting legacy IF-rules-leaked packets)."""
    fx_ctx = _make_context(FX_WITH_ASSERTION_LINES)
    project = SimpleNamespace(
        environment="m32r",
        lab_mode="replay_service",
        domain_digest=PACK_DIGEST,
        m32r_arm="R-D",
    )

    monkeypatch.delenv("M32R_REPLAY_PACKET", raising=False)
    monkeypatch.delenv("M32R_REPLAY_DIR", raising=False)
    _, meta_none = fetch_proposals(fx_ctx, arm="R-D", project=project)
    expected_empty_digest = canonical_digest({})
    assert meta_none["rules_digest"] == expected_empty_digest

    # Seal a valid T2-04 rules-omitted packet for FX and verify replay succeeds
    proposal = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_dec_fx",
                kind="decision",
                object_ids={"request_id": "G8", "receiver": "B"},
                fields=[
                    FieldObservation(
                        name="status",
                        value="ACCEPTED",
                        role="observed",
                        evidence=[SpanRef(ref="s4", start=0, end=len(fx_ctx.texts()["s4"]))],
                    )
                ],
                event_time="09:12",
                evidence=[SpanRef(ref="s4", start=0, end=len(fx_ctx.texts()["s4"]))],
            )
        ],
        links=[],
    )
    pkt_body: dict[str, Any] = {
        "operation": "extract",
        "visible_digest": fx_ctx.visible_digest(),
        "rules_digest": expected_empty_digest,
        "receipt": {
            "call_id": "call-fx-omitted-1",
            "study_key": "k-fx-1",
            "model_version": "gemini-3.8-flash",
            "outcome": "OK",
            "reason": "",
            "halt": False,
            "raw_sha256": "b" * 64,
            "visible_digest": fx_ctx.visible_digest(),
            "rules_digest": expected_empty_digest,
        },
        "proposal": proposal.model_dump(mode="json"),
        "unresolved": [],
    }
    pkt_body["packet_checksum"] = _packet_checksum(pkt_body)
    pkt_path = tmp_path / "fx_omitted.json"
    pkt_path.write_text(json.dumps(pkt_body), encoding="utf-8")
    monkeypatch.setenv("M32R_REPLAY_PACKET", str(pkt_path))

    replayed, meta = fetch_proposals(fx_ctx, arm="R-D", project=project)
    assert replayed is not None
    assert meta["live_calls"] == 0


def test_explicit_pack_rules_must_respect_authorization_denied_coverage_and_ccd_operation():
    """T2-04 B4: Explicit pack_rules MUST NOT bypass authorized=False, coverage='denied',
    or operation='ccd' (even when explicit pack_rules defines a 'default' category)."""
    explicit_pack = {
        "applicable_products": ["IF"],
        "give_up_result": ["GU-IF-ONLY"],
        "default": ["GU-IF-DEFAULT"],
    }

    # 1. authorized=False with explicit pack_rules -> zero derivation, zero rules
    res_unauth = run_investigation(
        _make_context(IF_NO_ASSERTION_LINES),
        arm="R-S",
        pack_rules=explicit_pack,
        pack_digest="c" * 64,
        pack_version="1.0.0",
        pack_scope={"authorized": False},
    )
    assert res_unauth.discrepancies == []
    assert _all_cited_rule_ids(res_unauth) == set()

    # 2. coverage='denied' with explicit pack_rules -> zero derivation, zero rules
    res_denied = run_investigation(
        _make_context(IF_NO_ASSERTION_LINES, coverage="denied"),
        arm="R-S",
        pack_rules=explicit_pack,
        pack_digest="c" * 64,
        pack_version="1.0.0",
    )
    assert res_denied.outcome == "DENIED"
    assert res_denied.discrepancies == []
    assert _all_cited_rule_ids(res_denied) == set()

    # 3. CCD operation on target IF with explicit pack_rules -> zero Give-Up default rules
    ccd_ctx = _make_context(
        [
            "业务日 2026-09-11 HKT | CCD C21 revision 1 | 目标 IF",
            "14:30 IF check #2 WAITING",
            "14:31 IF check #2 expected READY actual WAITING",
        ]
    )
    res_ccd = run_investigation(
        ccd_ctx,
        arm="R-S",
        pack_rules=explicit_pack,
        pack_digest="c" * 64,
        pack_version="1.0.0",
    )
    assert _all_cited_rule_ids(res_ccd) == set()


@pytest.mark.parametrize("coverage", ["changed", "invalid", "timeout", "unavailable"])
def test_unreadable_coverage_must_omit_prompt_rules_and_stop_contract_derivation(coverage: str):
    """T2-04 B5 (GU2R-08 & K02 Caveat 4): Unreadable/invalidated coverage states MUST omit
    prompt rule clauses and stop IF contract derivation + rule citation."""
    ctx_no_ast = _make_context(IF_NO_ASSERTION_LINES, coverage=coverage)
    assert rules_payload_for_arm("R-C", PACK_DIGEST, context=ctx_no_ast) == {}

    res = run_investigation(ctx_no_ast, arm="R-S", pack_digest=PACK_DIGEST)
    assert res.outcome in ("INVALID", "EVIDENCE_GAP", "DENIED")
    assert res.discrepancies == []
    assert _all_cited_rule_ids(res) == set()


def test_gu2r_04_revision_mismatch_must_not_bypass_via_result_revision_of():
    """T2-04 B6 (GU2R-04 execution alignment): When Decision receipt pins rev 2 while
    readback returns unlinked rev 3 ('来源 T17/L rev 1，结果 T17/L rev 3'), the workflow
    MUST NOT bind rev 3 via result_revision_of to compute +1 / COMPLETE."""
    rev_mismatch_lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED","rev":2}',
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 3。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points",
    ]
    res = run_investigation(_make_context(rev_mismatch_lines), arm="R-S", pack_digest=PACK_DIGEST)
    assert res.outcome != "COMPLETE"
    assert not any(d.field == "lots" and d.difference == "+1" for d in res.discrepancies)
    assert any(g.kind == "unbound_result" and g.reason == "REVISION_MISMATCH" for g in res.gaps)
