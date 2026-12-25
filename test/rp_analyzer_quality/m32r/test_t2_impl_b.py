"""Targeted T2 Implementation B tests (T2-01 downstream, T2-03 origin, T2-04 per-target rules, T2-05).

Business-readable regression and counterexample suite covering:
- T2-01: Downstream trusted-field projection (no rejected values leaking into discrepancies/reports),
  sibling-field survival, invariance across rejected bad values (999 vs 888), no silent COMPLETE
  on omitted or rejected assertion fields, deterministic recovery when independently verified,
  and two-assertion-field partial resolution.
- T2-03: Expectation origin discipline (never inventing '来源：原腿', numerical equality alone
  proving no origin, 6/8/7 test delta -1 separated from in-scope contract +1, readback 6 vs
  assertion 7 conflict without root-cause attribution).
- T2-04: Per-target rule selection through real `give_up_pack.select_pack_rules` (IF in-scope,
  FX/SF/unknown/contradictory/wrong-revision/unauthorized out-of-scope, neighbor isolation on both
  real PACK_DIGEST and explicit applicable_products, prompt-time rule omission when context scope
  is ambiguous/non-IF/CCD).
- T2-05: E06 rejected/expired/pending-only terminal guards (no false account discrepancy),
  exact Decimal arithmetic and unit hygiene (0 vs None, precision, CNH vs unstated table cell,
  points vs currency), D04 close_返回/close_结果 + actual=PENDING + remove-readback GU2R-06,
  and F03/F04/D05/CCD isolation.
"""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

from rp_analyzer_agent.domains.clearing import give_up_pack
from rp_analyzer_agent.domains.clearing.give_up_pack import PACK_DIGEST, PACK_VERSION
from rp_analyzer_agent.m32r.contracts import (
    ContextFragment,
    FieldObservation,
    InvestigationContext,
    ProposalBundle,
    ProposedEvent,
    ProposedLink,
    SpanRef,
)
from rp_analyzer_agent.m32r.render import project_to_business
from rp_analyzer_agent.m32r.workflow import (
    resolve_pack_rules,
    rules_payload_for_arm,
    run_investigation,
)
from rp_analyzer_agent.service.messages import Report
from rp_analyzer_agent.service.projection import render_saved

HEADER = "trade | leg | rev | account | series | side | lots | price"

PROSE_GIVE_UP_LINES = [
    "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
    HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
    '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
    "09:12 对手方 B 书面确认同意承接申请 G1。",
    "10:10 清算产出明细如下（对应先前转出申请 G1 的继任记录）",
    HEADER,
    "T17   | L   | 2   | B       | SIM-IF | BUY  | 7    | 125",
]

FX_GIVE_UP_LINES = [
    "业务日 2026-09-11，FX 合约 SIM-FX，合约到期日 2026-12-18。",
    "08:02 返回 clearing trades\n" + HEADER + "\nT88   | L   | 1   | A       | SIM-FX | BUY  | 10   | 7.25",
    '08:05 Give-Up request {"request":"G8","trade":"T88","leg":"L","rev":1,"from":"A","to":"B"}',
    '09:12 Decision receipt {"request":"G8","receiver":"B","status":"ACCEPTED"}',
    "10:10 查询 G8 结果，返回 1 行，来源 T88/L rev 1，结果 T88/L rev 2。\n"
    "        account B | series SIM-FX | BUY | 12 lots | 7.25 points",
    "10:11 核对 T88/L rev 2，数量应为 10 手，实测 12 手。",
]


def _make_context(
    lines: list[str],
    *,
    scenario: str = "Give-Up result field check",
    attempt_id: str = "2",
    coverage: str = "complete",
    ingested_at: str | None = None,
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
            ingested_at=ingested_at,
        )
        for idx, text in enumerate(lines, start=1)
    ]
    return InvestigationContext(
        scenario=scenario,
        attempt_id=attempt_id,
        coverage=coverage,
        fragments=fragments,
        pages_read=[1],
        complete_pages=coverage == "complete",
    )


def _all_result_rule_ids(res) -> list[str]:
    return sorted(
        {
            rid
            for bucket in (res.facts, res.discrepancies, res.gaps, res.conflicts)
            for item in bucket
            for rid in getattr(item, "rule_ids", [])
        }
    )


def _full_span(lines: list[str], index_1based: int, role_hint: str = "") -> SpanRef:
    return SpanRef(ref=f"s{index_1based}", start=0, end=len(lines[index_1based - 1]), role_hint=role_hint)


def _prose_proposal(lots_value: str | None, *, price_value: str | None = "125") -> ProposalBundle:
    raw_fields = [
        ("account", "B", None),
        ("series", "SIM-IF", None),
        ("side", "BUY", None),
        ("lots", lots_value, "lots"),
        ("price", price_value, "points"),
    ]
    fields = [
        FieldObservation(name=name, value=val, unit=unit, role="readback")
        for name, val, unit in raw_fields
        if val is not None
    ]
    return ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_dec_1",
                kind="decision",
                object_ids={"request_id": "G1", "receiver": "B"},
                fields=[FieldObservation(name="status", value="ACCEPTED", role="observed")],
                event_time="09:12",
                evidence=[_full_span(PROSE_GIVE_UP_LINES, 4)],
            ),
            ProposedEvent(
                event_id="m_rb_1",
                kind="readback",
                event_time="10:10",
                revision="2",
                object_ids={"request_id": "G1", "trade": "T17", "leg": "L", "account": "B", "series": "SIM-IF"},
                fields=fields,
                evidence=[
                    _full_span(PROSE_GIVE_UP_LINES, 5, "context"),
                    _full_span(PROSE_GIVE_UP_LINES, 6, "header"),
                    _full_span(PROSE_GIVE_UP_LINES, 7, "row"),
                ],
            ),
        ],
        links=[
            ProposedLink(
                link_id="m_lk_rcp",
                from_event="m_dec_1",
                to_event="G1",
                relation="receipt_for_request",
                evidence=[_full_span(PROSE_GIVE_UP_LINES, 4)],
            ),
            ProposedLink(
                link_id="m_lk_res",
                from_event="m_rb_1",
                to_event="G1",
                relation="result_for_request",
                evidence=[_full_span(PROSE_GIVE_UP_LINES, 5), _full_span(PROSE_GIVE_UP_LINES, 7)],
            ),
        ],
    )


def _to_api_report(business: dict) -> Report:
    now = datetime(2026, 9, 11, 10, 15, tzinfo=timezone.utc)
    row = dict(job="inv-t2", revision=1, launch_id=10, failed_item_id=2)
    saved = dict(
        report_id="rep-t2",
        committed_at=now,
        result=dict(
            report=dict(
                attemptId=2,
                cutoff=now.isoformat(),
                stopReason="complete",
                facts=["attempt_failed"],
                hypotheses=[],
                limitations=[],
                nextCheck=None,
            ),
            claims=[dict(id="attempt_failed", kind="attempt_failed", attemptId=2, support=["item:2"], oppose=[])],
            decisions=[
                dict(
                    claimId="attempt_failed",
                    published=True,
                    missing=[],
                    checked=["item:2"],
                    disposition="verified",
                )
            ],
            business=business,
        ),
    )
    return render_saved(row, SimpleNamespace(project="clearing-m32r"), saved)


# ===========================================================================
# T2-01: Downstream trusted-field view & no silent completion
# ===========================================================================


def test_t2_01_valid_7_produces_plus_one_while_rejected_999_and_888_never_leak():
    """Valid candidate 7 produces +1; rejected 999/888 (with or without assertion actual)
    never leak +993 or false conflict, keep valid sibling fields, and yield identical trusted
    outcomes for 999 vs 888."""
    # Positive control: candidate 7
    ctx_ok = _make_context([*PROSE_GIVE_UP_LINES, "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。"])
    res_ok = run_investigation(ctx_ok, arm="R-D", proposals=_prose_proposal("7"), pack_digest=PACK_DIGEST)
    biz_ok = project_to_business(res_ok, ctx_ok, pack_version=PACK_VERSION, pack_digest=PACK_DIGEST)
    lots_ok = [d for d in res_ok.discrepancies if d.field == "lots"]
    assert len(lots_ok) == 1
    assert lots_ok[0].status == "mismatch"
    assert lots_ok[0].difference == "+1"
    assert any("+1" in c["summary"] for c in biz_ok["facts"])

    # Counterexamples: rejected_no_actual and rejected_with_actual for BOTH 999 and 888
    for with_actual in (False, True):
        assertion = "10:11 核对 T17/L rev 2，数量应为 6 手" + ("，实测 7 手。" if with_actual else "。")
        ctx = _make_context([*PROSE_GIVE_UP_LINES, assertion])

        trusted_snapshots = []
        for bad_val in ("999", "888"):
            res = run_investigation(ctx, arm="R-D", proposals=_prose_proposal(bad_val), pack_digest=PACK_DIGEST)
            biz = project_to_business(res, ctx, pack_version=PACK_VERSION, pack_digest=PACK_DIGEST)
            report = _to_api_report(biz)
            all_summaries = [c.summary for c in report.facts]

            # Rejection decision is auditable on the exact lots field
            lots_decs = [
                d for d in res.decisions
                if d.get("origin") == "model" and d.get("field") == "lots"
            ]
            assert lots_decs and all(d["grade"] == "rejected" for d in lots_decs)

            # ZERO leakage of bad_val or +993/+882 or false readback-vs-assertion conflict
            assert res.conflicts == []
            assert all(bad_val not in s and "+993" not in s and "+882" not in s for s in all_summaries)
            assert res.next_check is not None and bad_val not in res.next_check

            # Valid sibling fields (account B, series SIM-IF, side BUY, price 125) survive intact
            rb_fields = {
                f.details.get("field"): f.value
                for f in res.facts
                if f.kind == "readback" and f.status == "accepted"
            }
            assert rb_fields.get("account") == "B"
            assert rb_fields.get("series") == "SIM-IF"
            assert rb_fields.get("side") == "BUY"
            assert rb_fields.get("price") == "125"
            assert "lots" not in rb_fields

            # Unresolved target assertion field emits assertion_only + specific gap + EVIDENCE_GAP (NOT COMPLETE!)
            lots_discs = [d for d in res.discrepancies if d.field == "lots"]
            assert len(lots_discs) == 1
            assert lots_discs[0].status == "assertion_only"
            assert lots_discs[0].readback_value is None
            assert lots_discs[0].difference is None
            assert lots_discs[0].expected_value == "6"
            assert lots_discs[0].assertion_actual == ("7" if with_actual else None)
            assert res.outcome == "EVIDENCE_GAP"
            assert any("T17/L" in g.target and "lots" in g.detail for g in res.gaps)
            assert "不存在" not in (res.next_check or "")
            assert not any("未知 手" in s for s in all_summaries)

            trusted_snapshots.append((
                res.outcome,
                [(d.field, d.status, d.expected_value, d.readback_value, d.assertion_actual, d.difference) for d in res.discrepancies],
                [(g.kind, g.target, g.reason) for g in res.gaps],
                res.next_check,
            ))

        # Swapping bad value 999 -> 888 leaves trusted judgement 100% identical
        assert trusted_snapshots[0] == trusted_snapshots[1]


def test_t2_01_omitted_lots_never_silently_completes_and_recovers_when_independently_verified():
    """Omitting lots from the sole bound readback MUST NOT return empty COMPLETE;
    when another independently verified readback fact exists, +1 is cleanly recovered."""
    # Case A: Prose readback where model omits lots -> assertion_only + targeted gap + EVIDENCE_GAP
    ctx_omit = _make_context([*PROSE_GIVE_UP_LINES, "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。"])
    res_omit = run_investigation(ctx_omit, arm="R-D", proposals=_prose_proposal(None), pack_digest=PACK_DIGEST)

    assert res_omit.outcome == "EVIDENCE_GAP"
    lots_discs = [d for d in res_omit.discrepancies if d.field == "lots"]
    assert len(lots_discs) == 1
    assert lots_discs[0].status == "assertion_only"
    assert lots_discs[0].expected_value == "6"
    assert lots_discs[0].assertion_actual == "7"
    assert lots_discs[0].readback_value is None
    assert any("T17/L" in g.target and ("lots" in g.detail or "数量" in g.detail) for g in res_omit.gaps)
    assert all("日志不存在" not in g.detail for g in res_omit.gaps)
    assert res_omit.next_check is not None and ("lots" in res_omit.next_check or "数量" in res_omit.next_check)

    # Case B: Structured readback where deterministic extraction independently verified lots=7
    # even though model proposal omitted lots -> +1 cleanly recovered!
    structured_lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points",
        "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。",
    ]
    ctx_rec = _make_context(structured_lines)
    model_omits_lots = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_rb_partial",
                kind="readback",
                event_time="10:10",
                revision="2",
                object_ids={"request_id": "G1", "trade": "T17", "leg": "L", "account": "B"},
                fields=[FieldObservation(name="account", value="B", role="readback")],
                evidence=[_full_span(structured_lines, 5)],
            )
        ],
        links=[
            ProposedLink(
                link_id="m_lk_partial",
                from_event="m_rb_partial",
                to_event="G1",
                relation="result_for_request",
                evidence=[_full_span(structured_lines, 5)],
            )
        ],
    )
    res_rec = run_investigation(ctx_rec, arm="R-D", proposals=model_omits_lots, pack_digest=PACK_DIGEST)
    lots_rec = [d for d in res_rec.discrepancies if d.field == "lots"]
    assert len(lots_rec) == 1
    assert lots_rec[0].status == "mismatch"
    assert lots_rec[0].difference == "+1"
    assert res_rec.outcome == "COMPLETE"


def test_t2_01_two_fields_one_resolved_emits_both_mismatch_and_unresolved_gap():
    """When assertions check BOTH lots and price and only lots is verified on readback
    (price omitted or rejected), lots emits +1 mismatch AND price emits assertion_only + gap."""
    lines = [
        *PROSE_GIVE_UP_LINES,
        "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。",
        "10:11 核对 T17/L rev 2，价格应为 125 点，实测 130 点。",
    ]
    ctx = _make_context(lines)
    # lots=7 accepted, price=999 rejected!
    res = run_investigation(ctx, arm="R-D", proposals=_prose_proposal("7", price_value="999"), pack_digest=PACK_DIGEST)

    by_field = {d.field: d for d in res.discrepancies}
    assert by_field["lots"].status == "mismatch"
    assert by_field["lots"].difference == "+1"
    assert by_field["price"].status == "assertion_only"
    assert by_field["price"].expected_value == "125"
    assert by_field["price"].assertion_actual == "130"
    assert by_field["price"].readback_value is None
    assert any("price" in g.detail or "价格" in g.detail for g in res.gaps)
    assert res.outcome == "EVIDENCE_GAP"

    # Also verify Case 3d (no readback at all) retains BOTH assertion fields rather than only the first
    lines_no_rb = [*PROSE_GIVE_UP_LINES[:4], lines[-2], lines[-1]]
    res_no_rb = run_investigation(_make_context(lines_no_rb), arm="R-S", pack_digest=PACK_DIGEST)
    no_rb_fields = {d.field: d.status for d in res_no_rb.discrepancies}
    assert no_rb_fields.get("lots") == "assertion_only"
    assert no_rb_fields.get("price") == "assertion_only"


# ===========================================================================
# T2-03: Expectation origin discipline
# ===========================================================================


def test_t2_03_unknown_origin_6_8_7_never_invents_source_leg_and_separates_contract_delta():
    """Original leg 6, test expectation 8, readback 7, assertion actual 7 (no origin proof):
    test difference is -1, expected_origin NEVER starts with '原腿', summary NEVER says '来源：原腿',
    and in-scope IF separately notes contract-derived +1 vs original leg 6."""
    ctx_if = _make_context([*PROSE_GIVE_UP_LINES, "10:11 核对 T17/L rev 2，数量应为 8 手，实测 7 手。"])
    res_if = run_investigation(ctx_if, arm="R-D", proposals=_prose_proposal("7"), pack_digest=PACK_DIGEST)
    biz_if = project_to_business(res_if, ctx_if, pack_version=PACK_VERSION, pack_digest=PACK_DIGEST)
    summaries_if = [c["summary"] for c in biz_if["facts"]]

    lots_if = [d for d in res_if.discrepancies if d.field == "lots"]
    assert len(lots_if) == 1
    assert lots_if[0].difference == "-1"
    assert lots_if[0].status == "mismatch"
    assert not (lots_if[0].expected_origin or "").startswith("原腿")
    assert all("来源：原腿" not in s for s in summaries_if)
    # In-scope IF separately records contract-derived +1 relative to original leg 6
    contract_facts = [f for f in res_if.facts if f.role == "rule_derived" and f.details.get("field") == "lots"]
    assert len(contract_facts) == 1
    assert "+1" in contract_facts[0].value

    # Counterexample: FX (out-of-scope) with 10 / 15 / 12 -> test delta -3, NO contract rule_derived!
    fx_687 = list(FX_GIVE_UP_LINES)
    fx_687[-1] = "10:11 核对 T88/L rev 2，数量应为 15 手，实测 12 手。"
    ctx_fx = _make_context(fx_687)
    res_fx = run_investigation(ctx_fx, arm="R-D", proposals=ProposalBundle(), pack_digest=PACK_DIGEST)
    lots_fx = [d for d in res_fx.discrepancies if d.field == "lots"]
    assert len(lots_fx) == 1
    assert lots_fx[0].difference == "-3"
    assert lots_fx[0].rule_ids == []
    assert not [f for f in res_fx.facts if f.role == "rule_derived"]


def test_t2_03_expectation_6_6_7_no_origin_proof_vs_explicit_origin_proof():
    """Numerical equality (source 6 == test expectation 6) does NOT prove expectation origin;
    only an explicit verified expected_origin statement populates expected_origin."""
    # Without explicit origin statement
    ctx_no = _make_context([*PROSE_GIVE_UP_LINES, "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。"])
    res_no = run_investigation(ctx_no, arm="R-D", proposals=_prose_proposal("7"), pack_digest=PACK_DIGEST)
    biz_no = project_to_business(res_no, ctx_no, pack_version=PACK_VERSION, pack_digest=PACK_DIGEST)
    lots_no = [d for d in res_no.discrepancies if d.field == "lots"][0]
    assert lots_no.difference == "+1"
    assert lots_no.expected_origin is None
    assert all("来源：原腿" not in c["summary"] for c in biz_no["facts"])

    # Contrast: WITH explicit expectation origin statement -> origin IS proven and preserved
    lines_yes = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        "08:04 选中 T17/L 第 1 版，由 A 整腿转给 B。预期数量取自原腿 6 手。",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points",
        "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。",
    ]
    res_yes = run_investigation(_make_context(lines_yes), arm="R-S", pack_digest=PACK_DIGEST)
    lots_yes = [d for d in res_yes.discrepancies if d.field == "lots"][0]
    assert lots_yes.difference == "+1"
    assert lots_yes.expected_origin is not None and "6" in lots_yes.expected_origin


def test_t2_03_readback_6_vs_assertion_7_retains_both_evidences_as_conflict_without_root_cause():
    """Independent readback 6 vs assertion actual 7 keeps BOTH observations as conflict and never blames root cause."""
    lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 6 lots | 125 points",
        "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。",
    ]
    ctx = _make_context(lines)
    res = run_investigation(ctx, arm="R-S", pack_digest=PACK_DIGEST)
    biz = project_to_business(res, ctx, pack_version=PACK_VERSION, pack_digest=PACK_DIGEST)

    lots = [d for d in res.discrepancies if d.field == "lots"]
    assert len(lots) == 1
    assert lots[0].status == "conflict"
    assert lots[0].readback_value == "6"
    assert lots[0].assertion_actual == "7"
    assert lots[0].difference is None
    assert res.outcome == "CONFLICT"
    assert any(c.reason == "VALUE_CONFLICT" and "6" in c.value and "7" in c.value for c in res.conflicts)
    assert all("根因" not in c["summary"] for c in biz["facts"])


# ===========================================================================
# T2-04: Per-target rule selection & prompt-time scope isolation
# ===========================================================================


def test_t2_04_fx_out_of_scope_with_reviewed_pack_and_neighbor_if_isolation():
    """FX target never receives IF pack rules under real PACK_DIGEST OR explicit applicable_products,
    even when a neighbor trade changes from SIM-SF to SIM-IF, while preserving direct +2."""
    # 1. FX with real reviewed PACK_DIGEST
    res_fx = run_investigation(_make_context(FX_GIVE_UP_LINES), arm="R-D", proposals=ProposalBundle(), pack_digest=PACK_DIGEST)
    lots_fx = [d for d in res_fx.discrepancies if d.field == "lots"]
    assert len(lots_fx) == 1
    assert lots_fx[0].difference == "+2"
    assert lots_fx[0].rule_ids == []
    assert all(f.rule_ids == [] for f in res_fx.facts)

    # 2. FX with neighbor SF vs IF under BOTH explicit pack_rules AND real PACK_DIGEST
    explicit_pack = {"applicable_products": ["IF"], "give_up_result": ["GU-IF-ONLY"]}
    for neighbor_prod in ("SF", "IF"):
        neighbor = (
            "08:02 返回 clearing trades\n"
            + HEADER
            + f"\nT99   | L   | 1   | X       | SIM-{neighbor_prod} | BUY  | 10   | 7.25"
        )
        ctx = _make_context([*FX_GIVE_UP_LINES, neighbor])

        res_exp = run_investigation(
            ctx, arm="R-D", proposals=ProposalBundle(),
            pack_digest="c" * 64, pack_version="1.0.0", pack_rules=explicit_pack,
        )
        lots_exp = [d for d in res_exp.discrepancies if d.field == "lots"][0]
        assert lots_exp.difference == "+2"
        assert lots_exp.rule_ids == []

        res_real = run_investigation(ctx, arm="R-D", proposals=ProposalBundle(), pack_digest=PACK_DIGEST)
        lots_real = [d for d in res_real.discrepancies if d.field == "lots"][0]
        assert lots_real.difference == "+2"
        assert lots_real.rule_ids == []
        assert all(f.rule_ids == [] for f in res_real.facts)

    # 3. Mixed log where G8 is FX and G9 is IF in the same attempt -> ONLY G9 gets IF rules!
    mixed_lines = [
        *FX_GIVE_UP_LINES,
        "08:02 返回 clearing trades\n" + HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:06 Give-Up request {"request":"G9","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:15 Decision receipt {"request":"G9","receiver":"B","status":"ACCEPTED"}',
        "10:12 查询 G9 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points",
        "10:13 核对 T17/L rev 2，数量应为 6 手，实测 7 手。",
    ]
    res_mixed = run_investigation(_make_context(mixed_lines), arm="R-S", pack_digest=PACK_DIGEST)
    g8_disc = [d for d in res_mixed.discrepancies if "T88/L" in d.target_object and d.field == "lots"][0]
    g9_disc = [d for d in res_mixed.discrepancies if "T17/L" in d.target_object and d.field == "lots"][0]
    assert g8_disc.difference == "+2" and g8_disc.rule_ids == []
    assert g9_disc.difference == "+1" and "GU2R-05" in g9_disc.rule_ids


def test_t2_04_unknown_contradictory_and_wrong_scope_never_default_pass():
    """Unknown product, contradictory product on same target, and wrong revision/unauthorized
    scope MUST NOT pass rule selection or execute out-of-scope contract derivation."""
    # 1. Unknown product (no series or product code anywhere)
    unknown_lines = [
        "业务日 2026-09-11。",
        "08:02 返回 clearing trades\n"
        "trade | leg | rev | account | side | lots | price\n"
        "T55   | L   | 1   | A       | BUY  | 10   | 100",
        '08:05 Give-Up request {"request":"G5","trade":"T55","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G5","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G5 结果，返回 1 行，来源 T55/L rev 1，结果 T55/L rev 2。\n"
        "        account B | BUY | 12 lots | 100 points",
        "10:11 核对 T55/L rev 2，数量应为 10 手，实测 12 手。",
    ]
    ctx_unk = _make_context(unknown_lines)
    res_unk_real = run_investigation(ctx_unk, arm="R-S", pack_digest=PACK_DIGEST)
    lots_unk_real = [d for d in res_unk_real.discrepancies if d.field == "lots"][0]
    assert lots_unk_real.difference == "+2"
    assert lots_unk_real.rule_ids == []

    explicit_pack = {"applicable_products": ["IF"], "give_up_result": ["GU-IF-ONLY"]}
    res_unk_exp = run_investigation(ctx_unk, arm="R-S", pack_rules=explicit_pack, pack_digest="c" * 64, pack_version="1.0.0")
    lots_unk_exp = [d for d in res_unk_exp.discrepancies if d.field == "lots"][0]
    assert lots_unk_exp.difference == "+2"
    assert lots_unk_exp.rule_ids == []

    # 2. Contradictory products on SAME target leg (SIM-IF on source, SIM-FX on readback)
    contra_lines = [
        "业务日 2026-09-11。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT66   | L   | 1   | A       | SIM-IF | BUY  | 10   | 100",
        '08:05 Give-Up request {"request":"G6","trade":"T66","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G6","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G6 结果，返回 1 行，来源 T66/L rev 1，结果 T66/L rev 2。\n"
        "        account B | series SIM-FX | BUY | 12 lots | 100 points",
        "10:11 核对 T66/L rev 2，数量应为 10 手，实测 12 手。",
    ]
    res_contra = run_investigation(_make_context(contra_lines), arm="R-S", pack_digest=PACK_DIGEST)
    lots_contra = [d for d in res_contra.discrepancies if d.field == "lots"][0]
    assert lots_contra.difference == "+2"
    assert lots_contra.rule_ids == []

    # 3. Direct resolve_pack_rules with explicit non-IF product or wrong revision / unauthorized
    fx_rules, _, _ = resolve_pack_rules(pack_digest=PACK_DIGEST, product="FX")
    assert fx_rules is None
    bad_rev_rules, _, _ = resolve_pack_rules(pack_digest=PACK_DIGEST, product="IF", revision="deadbeef")
    assert bad_rev_rules is None
    unauth_rules, _, _ = resolve_pack_rules(pack_digest=PACK_DIGEST, product="IF", authorized=False)
    assert unauth_rules is None
    if_rules, dig, ver = resolve_pack_rules(pack_digest=PACK_DIGEST, product="IF")
    assert if_rules is not None and dig == PACK_DIGEST and ver == PACK_VERSION
    assert give_up_pack.PACK_DIGEST == "4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5"


def test_t2_04_prompt_omits_unconfirmed_rules_when_scope_is_fx_ambiguous_unknown_or_ccd():
    """rules_payload_for_arm omits unconfirmed rule clauses whenever context scope cannot be
    uniquely confirmed as in-scope IF trade_give_up prior to prompt generation."""
    if_ctx = _make_context([*PROSE_GIVE_UP_LINES, "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。"])
    fx_ctx = _make_context(FX_GIVE_UP_LINES)
    mixed_ctx = _make_context([
        *FX_GIVE_UP_LINES,
        "08:02 返回 clearing trades\n" + HEADER + "\nT99   | L   | 1   | X       | SIM-IF | BUY  | 10   | 7.25",
    ])
    unknown_ctx = _make_context([
        "业务日 2026-09-11。",
        '08:05 Give-Up request {"request":"G5","trade":"T55","leg":"L","rev":1,"from":"A","to":"B"}',
    ])
    ccd_ctx = _make_context([
        "业务日 2026-09-11 HKT | CCD C21 revision 1 | 目标 IF",
        "14:30 IF check #2 WAITING",
    ])

    assert set(rules_payload_for_arm("R-C", PACK_DIGEST, context=if_ctx)) == {f"GU2R-0{i}" for i in range(1, 9)}
    assert rules_payload_for_arm("R-C", PACK_DIGEST, context=fx_ctx) == {}
    assert rules_payload_for_arm("R-C", PACK_DIGEST, context=mixed_ctx) == {}
    assert rules_payload_for_arm("R-C", PACK_DIGEST, context=unknown_ctx) == {}
    assert rules_payload_for_arm("R-C", PACK_DIGEST, context=ccd_ctx) == {}
    assert rules_payload_for_arm("R-B", PACK_DIGEST, context=if_ctx) == {}
    assert rules_payload_for_arm("R-C", PACK_DIGEST, target_product="FX") == {}
    assert set(rules_payload_for_arm("R-C", PACK_DIGEST, target_product="IF")) == {f"GU2R-0{i}" for i in range(1, 9)}


# ===========================================================================
# T2-05: E06 terminal/neighbor/unit bugs, D04 citations, F03/F04/D05/CCD
# ===========================================================================


def test_t2_05_rejected_neighbor_and_expired_sweep_never_fabricate_account_mismatch():
    """Rejected or expired requests legally retain sender account A and MUST NEVER emit
    an account discrepancy against receiver B."""
    # 1. REJECTED neighbor G2 remains in sender account A alongside ACCEPTED target G1
    lines_rej = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "08:02 返回 clearing trades\n"
        + HEADER
        + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125"
        + "\nT18   | L   | 1   | A       | SIM-IF | BUY  | 4    | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '08:06 Give-Up request {"request":"G2","trade":"T18","leg":"L","rev":1,"from":"A","to":"C"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        '09:13 Decision receipt {"request":"G2","receiver":"C","status":"REJECTED"}',
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points",
        "10:10 查询 G2 结果，返回 1 行，来源 T18/L rev 1，结果 T18/L rev 1。\n"
        "        account A | series SIM-IF | BUY | 4 lots | 125 points",
        "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。",
    ]
    res_rej = run_investigation(_make_context(lines_rej), arm="R-S", pack_digest=PACK_DIGEST)
    assert not any(d.field == "account" for d in res_rej.discrepancies)
    assert any("T17/L" in d.target_object and d.field == "lots" and d.difference == "+1" for d in res_rej.discrepancies)

    # 2. Pure EXPIRED request remaining in sender account A with status assertion expected ACCEPTED actual EXPIRED
    lines_exp = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT19   | L   | 1   | A       | SIM-IF | BUY  | 5    | 125",
        '08:05 Give-Up request {"request":"G3","trade":"T19","leg":"L","rev":1,"from":"A","to":"B"}',
        "08:05 Response G3 accepted for processing，状态 PENDING。",
        "20:31 收市后 G3 的期末查询返回 EXPIRED。",
        "20:32 G3 check failed — expected ACCEPTED, actual EXPIRED.",
        "20:33 查询 G3 结果，返回 1 行，来源 T19/L rev 1，结果 T19/L rev 1。\n"
        "        account A | series SIM-IF | BUY | 5 lots | 125 points",
    ]
    res_exp = run_investigation(_make_context(lines_exp), arm="R-S", pack_digest=PACK_DIGEST)
    assert not any(d.field == "account" for d in res_exp.discrepancies)
    assert not any(g.kind == "receiving_confirmation" for g in res_exp.gaps)
    status_discs = [d for d in res_exp.discrepancies if d.field == "status"]
    assert len(status_discs) == 1
    assert status_discs[0].status == "mismatch"
    assert status_discs[0].expected_value == "ACCEPTED"
    # 3. Expired sweep with colon-delimited assertion `for G3:` + model expiry -> status mismatch citing GU2R-03, zero account diff
    lines_exp_colon = [
        "Business date 2026-09-18 (HKT), HKCC IF series SIM-IF, contract expiry 2026-10-29.",
        "08:15 Returned clearing trades:\n" + HEADER + "\nT35 | T35:B | 1 | A | SIM-IF | BUY | 5 | 195",
        '08:40 Give-Up request {"request":"G3","trade":"T35","leg":"T35:B","rev":1,"from":"A","to":"B","lots":5}',
        "08:40 Give-Up response G3 accepted for processing, status PENDING.",
        "20:31 End-of-day close processed for G3: status EXPIRED.",
        "20:31 Clearing query returned 1 row:\n"
        "request G3 | source T35:B rev 1 -> result T35:B rev 1 | account A | series SIM-IF | BUY | 5 lots | 195 points",
        "20:32 Assertion failed for G3: status expected ACCEPTED, actual EXPIRED.",
    ]
    ctx_exp_colon = _make_context(lines_exp_colon)
    exp_prop = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_exp_g3",
                kind="expiry",
                event_time="20:31",
                object_ids={"request_id": "G3"},
                fields=[FieldObservation(name="status", value="EXPIRED", role="observed")],
                evidence=[_full_span(lines_exp_colon, 5)],
            )
        ]
    )
    res_exp_colon = run_investigation(ctx_exp_colon, arm="R-D", proposals=exp_prop, pack_digest=PACK_DIGEST)
    assert not any(d.field == "account" for d in res_exp_colon.discrepancies)
    assert not any(g.kind == "receiving_confirmation" for g in res_exp_colon.gaps)
    g3_status = [d for d in res_exp_colon.discrepancies if d.target_object == "G3" and d.field == "status"]
    assert len(g3_status) == 1
    assert g3_status[0].status == "mismatch"
    assert g3_status[0].expected_value == "ACCEPTED"
    assert g3_status[0].readback_value == "EXPIRED"
    assert "GU2R-03" in g3_status[0].rule_ids


def test_t2_03_explicit_request_tagged_expectation_origin_accepted_when_verified():
    """An explicitly verified expected_origin fact matching test expectation 8 populates expected_origin,
    while omitting it leaves expected_origin as None (never inventing '原腿')."""
    lines = [
        "Business date 2026-09-11 (HKT), HKCC IF series SIM-IF, contract expiry 2026-10-29.",
        "08:02 Returned clearing trades:\n" + HEADER + "\nT17 | L | 1 | A | SIM-IF | BUY | 6 | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        "10:10 Query G1 result, returned 1 row, source T17/L rev 1 -> result T17/L rev 2:\n"
        "account B | series SIM-IF | BUY | 7 lots | 125 points",
        "10:10 Test config table sets expected lots for G1 to 8 lots.",
        "10:11 Verification failed on T17/L rev 2: lots expected 8 lots, actual 7 lots.",
    ]
    ctx = _make_context(lines)
    origin_prop = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_exp_origin",
                kind="assertion",
                event_time="10:10",
                object_ids={"request_id": "G1"},
                fields=[FieldObservation(name="lots", value="8", unit="lots", role="expected_origin")],
                evidence=[_full_span(lines, 6)],
            )
        ]
    )
    res_with = run_investigation(ctx, arm="R-D", proposals=origin_prop, pack_digest=PACK_DIGEST)
    disc_with = [d for d in res_with.discrepancies if d.field == "lots"][0]
    assert disc_with.difference == "-1"
    assert disc_with.expected_origin is not None and "8" in disc_with.expected_origin
    assert not disc_with.expected_origin.startswith("原腿")

    # Contrast without verified expected_origin proposal -> expected_origin stays None!
    res_without = run_investigation(ctx, arm="R-D", proposals=ProposalBundle(), pack_digest=PACK_DIGEST)
    disc_without = [d for d in res_without.discrepancies if d.field == "lots"][0]
    assert disc_without.difference == "-1"
    assert disc_without.expected_origin is None


def test_t2_05_price_cnh_vs_table_no_unit_points_vs_usd_and_zero_precision():
    """Exact Decimal arithmetic & unit compatibility: CNH vs unstated table cell compares cleanly,
    7.25 == 7.250 matches with 0, 0 != None gives -6, points vs USD/CNH stops arithmetic."""
    # 1. CNH readback vs unstated table cell + Decimal precision 7.25 vs 7.250
    lines_cnh = [
        "Business date 2026-09-11 (HKT), FX series FX-CNH-NOV.",
        "08:01 Returned clearing trades:\n" + HEADER + "\nTR707 | TR707:B | 1 | A | FX-CNH-NOV | BUY | 4 | 7.1850",
        '08:05 Give-Up request {"request":"GU707","trade":"TR707","leg":"TR707:B","rev":1,"from":"A","to":"B"}',
        '09:12 GIVE_RECEIPT {"request":"GU707","receiver":"B","status":"ACCEPTED"}',
        "10:10 Query GU707 result (scope: FX-CNH-NOV clearing legs), returned 1 row(s):\n"
        "request GU707 | source TR707:B rev 1 -> result TR707:B rev 2 | account B | series FX-CNH-NOV | BUY | 4 lots | 7.250 CNH",
        "10:11 Verification failed on TR707:B rev 2 (GU707): price expected 7.185 CNH, actual 7.25 CNH.",
    ]
    res_cnh = run_investigation(_make_context(lines_cnh), arm="R-S", pack_digest=PACK_DIGEST)
    assert res_cnh.conflicts == []
    price_disc = [d for d in res_cnh.discrepancies if d.field == "price"][0]
    assert price_disc.status == "mismatch"
    assert price_disc.difference == "+0.065"
    assert price_disc.unit == "CNH"
    assert price_disc.rule_ids == []  # FX out-of-scope

    # 2. Equal precision match: 7.250 CNH readback vs 7.25 CNH expected -> match 0
    lines_eq = list(lines_cnh)
    lines_eq[-1] = "10:11 Verification passed on TR707:B rev 2 (GU707): price expected 7.25 CNH, actual 7.25 CNH."
    res_eq = run_investigation(_make_context(lines_eq), arm="R-S", pack_digest=PACK_DIGEST)
    price_eq = [d for d in res_eq.discrepancies if d.field == "price"][0]
    assert price_eq.status == "match"
    assert price_eq.difference == "0"

    # 3. 0 lots readback vs 6 expected -> -6 (0 is NEVER treated as missing/None!)
    lines_zero = [
        "业务日 2026-09-11，IF 合约 SIM-IF。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT20   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:05 Give-Up request {"request":"G20","trade":"T20","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G20","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G20 结果，返回 1 行，来源 T20/L rev 1，结果 T20/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 0 lots | 125 points",
        "10:11 核对 T20/L rev 2，数量应为 6 手，实测 0 手。",
    ]
    res_zero = run_investigation(_make_context(lines_zero), arm="R-S", pack_digest=PACK_DIGEST)
    lots_zero = [d for d in res_zero.discrepancies if d.field == "lots"][0]
    assert lots_zero.status == "mismatch"
    assert lots_zero.readback_value == "0"
    assert lots_zero.difference == "-6"

    # 4. points vs USD stops arithmetic with incompatible_unit
    lines_pts_usd = [
        "业务日 2026-09-11，IF 合约 SIM-IF。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT21   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:05 Give-Up request {"request":"G21","trade":"T21","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G21","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G21 结果，返回 1 行，来源 T21/L rev 1，结果 T21/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 6 lots | 125 USD",
        "10:11 核对 T21/L rev 2，价格应为 125 points，实测 125 USD。",
    ]
    res_pts = run_investigation(_make_context(lines_pts_usd), arm="R-S", pack_digest=PACK_DIGEST)
    price_pts = [d for d in res_pts.discrepancies if d.field == "price"][0]
    assert price_pts.status == "incompatible_unit"
    assert price_pts.difference is None


def test_t2_05_d04_close_return_and_result_preserve_actual_pending_and_gu2r03():
    """D04 end-to-end: both close_返回 and close_结果 keep expected=ACCEPTED and actual=PENDING
    in final project_to_business facts while 20:31 closing EXPIRED cites GU2R-03."""
    hdr = "业务日 2026-09-11 HKT | IF 成交转出 Trade Give-Up | 成交 M6"
    reg = "08:00 G1 leg M6:B:1 | A to B. Submit accepted for processing, PENDING."
    chk = "15:30 G1 check failed — expected ACCEPTED, actual PENDING."

    for closing_line in (
        "20:31 收市后 G1 的期末查询返回 EXPIRED。",
        "20:31 收市后 G1 的期末查询结果 EXPIRED。",
    ):
        ctx = _make_context([hdr, reg, chk, closing_line])
        res = run_investigation(ctx, arm="R-S", pack_digest=PACK_DIGEST)
        biz = project_to_business(res, ctx, pack_version=PACK_VERSION, pack_digest=PACK_DIGEST)
        report = _to_api_report(biz)

        assert res.conflicts == []
        assert not any(g.kind == "receiving_confirmation" for g in res.gaps)
        assert any(f.kind == "assertion" and f.role == "expected" and f.value == "ACCEPTED" for f in res.facts)
        assert any(f.kind == "assertion" and f.role == "actual" and f.value == "PENDING" for f in res.facts)
        assert any("预期" in c.summary and "ACCEPTED" in c.summary for c in report.facts)
        assert any("断言实测" in c.summary and "PENDING" in c.summary for c in report.facts)
        assert any(
            "EXPIRED" in c.summary
            and f"rule:GU2R-03:{PACK_VERSION}:{PACK_DIGEST}" in c.evidence_refs
            for c in report.facts
        )


def test_t2_05_d04_remove_readback_cites_gu2r06_not_result_rules():
    """dev-01-remove-readback: assertion_only discrepancy and missing_readback gap cite GU2R-06
    (give_up_expectation) rather than GU2R-04/GU2R-05 (give_up_result)."""
    lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        "08:04 选中 T17/L 第 1 版，由 A 整腿转给 B。预期数量取该行 6 手。",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。",
    ]
    ctx = _make_context(lines)
    res = run_investigation(ctx, arm="R-S", pack_digest=PACK_DIGEST)
    biz = project_to_business(res, ctx, pack_version=PACK_VERSION, pack_digest=PACK_DIGEST)

    lots = [d for d in res.discrepancies if d.field == "lots"]
    assert len(lots) == 1
    assert lots[0].status == "assertion_only"
    assert "GU2R-06" in lots[0].rule_ids
    assert "GU2R-04" not in lots[0].rule_ids
    assert "GU2R-05" not in lots[0].rule_ids

    gap = [g for g in res.gaps if g.kind == "missing_readback"][0]
    assert "GU2R-06" in gap.rule_ids
    assert any(
        c["kind"] == "gap" and f"rule:GU2R-06:{PACK_VERSION}:{PACK_DIGEST}" in c["evidence_refs"]
        for c in biz["facts"]
    )
    assert res.outcome == "EVIDENCE_GAP"


def test_t2_05_f03_terminal_conflict_gu2r03_and_ccd_isolation():
    """F03 terminal conflict involving EXPIRED cites GU2R-03 on IF (not FX);
    CCD regression (SUSPENDED/CANCELLED/IF-SEP/FO-SEP) never attaches Give-Up rules."""
    # F03 IF terminal conflict with EXPIRED cites GU2R-03
    f03_lines = [
        "业务日 2026-09-11 HKT | IF 成交转出 Trade Give-Up | 成交 M6",
        "08:00 G1 leg M6:B:1 | A to B. Submit accepted for processing, PENDING.",
        "09:12 GIVE_RECEIPT G1 receiver B returned ACCEPTED.",
        "20:31 收市后 G1 的期末查询返回 EXPIRED。",
    ]
    res_f03 = run_investigation(_make_context(f03_lines), arm="R-S", pack_digest=PACK_DIGEST)
    assert res_f03.outcome == "CONFLICT"
    term_conf = [c for c in res_f03.conflicts if c.reason == "TERMINAL_CONFLICT"][0]
    assert "GU2R-03" in term_conf.rule_ids

    # CCD regression with PACK_DIGEST passed -> ZERO Give-Up rules!
    ccd_lines = [
        "业务日 2026-09-11 HKT | CCD C21 revision 1 | 目标 IF-SEP",
        "14:30 IF-SEP check #2 WAITING (blockers: TIME, FO-SEP:SCHEDULED)",
        "14:35 IF-SEP check #3 expected PROCESSING actual SUSPENDED",
        "14:40 FO-SEP check #1 expected WAITING actual CANCELLED",
    ]
    ctx_ccd = _make_context(ccd_lines, scenario="CCD readiness check", ingested_at="2026-09-11T14:30:05Z")
    res_ccd = run_investigation(ctx_ccd, arm="R-S", pack_digest=PACK_DIGEST)
    assert any(d.target_object == "IF-SEP check #3" and d.assertion_actual == "SUSPENDED" for d in res_ccd.discrepancies)
    assert any(d.target_object == "FO-SEP check #1" and d.assertion_actual == "CANCELLED" for d in res_ccd.discrepancies)
    assert all(d.rule_ids == [] for d in res_ccd.discrepancies)
    assert all(f.rule_ids == [] for f in res_ccd.facts)
    assert all(g.rule_ids == [] for g in res_ccd.gaps)


# =====================================================================
# Round 2 Domain Review Regression Suite (B1, B2, B3a/O5, B4, B5, B6/O3/O4)
# =====================================================================


def test_b1_mismatched_pack_version_fails_closed_without_derivation_or_forged_citation():
    """B1: Supplying a wrong pack_version alongside valid 0.2.0 PACK_DIGEST MUST fail
    closed — zero rule loading, zero IF contract derivation, and zero forged rule URIs.
    Paired with exact PACK_VERSION positive control."""
    wrong_resolved, _, _ = resolve_pack_rules(pack_digest=PACK_DIGEST, pack_version="0.1.2")
    assert wrong_resolved is None

    right_resolved, _, right_ver = resolve_pack_rules(pack_digest=PACK_DIGEST, pack_version=PACK_VERSION)
    assert isinstance(right_resolved, dict) and right_ver == PACK_VERSION

    lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points",
    ]
    ctx = _make_context(lines)

    res_wrong = run_investigation(ctx, arm="R-S", pack_digest=PACK_DIGEST, pack_version="0.1.2")
    assert _all_result_rule_ids(res_wrong) == []
    assert not any(d.field == "lots" and d.difference == "+1" for d in res_wrong.discrepancies)
    biz_wrong = project_to_business(res_wrong, ctx, pack_version="0.1.2", pack_digest=PACK_DIGEST)
    assert all(not ref.startswith("rule:") for c in biz_wrong["facts"] for ref in c["evidence_refs"])

    res_right = run_investigation(ctx, arm="R-S", pack_digest=PACK_DIGEST, pack_version=PACK_VERSION)
    assert any(d.field == "lots" and d.difference == "+1" and "GU2R-05" in d.rule_ids for d in res_right.discrepancies)


def test_b2_unknown_product_target_isolated_from_tab_multiline_and_unextracted_neighbor():
    """B2: Unknown-product target T55/L MUST NOT inherit IF rules or contract derivation
    from a neighbor T99 SIM-IF inside a tab-separated table, a multi-line plain log,
    or an unextracted neighbor line sharing a multi-line evidence span."""
    tab_header = "trade\tleg\trev\taccount\tseries\tside\tlots\tprice"
    tab_lines = [
        "08:02 返回 clearing trades\n"
        + tab_header
        + "\nT99\tL\t1\tA\tSIM-IF\tBUY\t10\t125"
        + "\nT55\tL\t1\tA\t-\tBUY\t6\t125",
        '08:05 Give-Up request {"request":"G5","trade":"T55","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G5","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G5 结果，返回 1 行，来源 T55/L rev 1，结果 T55/L rev 2。\n"
        "        account B | BUY | 7 lots | 125 points",
    ]
    res_tab = run_investigation(_make_context(tab_lines), arm="R-S", pack_digest=PACK_DIGEST)
    assert _all_result_rule_ids(res_tab) == []
    assert not any(d.field == "lots" and d.difference == "+1" for d in res_tab.discrepancies)

    multiline_plain = [
        "08:02 log summary:\n"
        "neighbor T99/L series SIM-IF BUY 10 lots\n"
        '08:05 Give-Up request {"request":"G5","trade":"T55","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G5","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G5 结果，返回 1 行，来源 T55/L rev 1，结果 T55/L rev 2。\n"
        "        account B | BUY | 7 lots | 125 points",
    ]
    res_plain = run_investigation(_make_context(multiline_plain), arm="R-S", pack_digest=PACK_DIGEST)
    assert _all_result_rule_ids(res_plain) == []
    assert not any(d.field == "lots" and d.difference == "+1" for d in res_plain.discrepancies)


def test_b3a_o5_title_case_fx_omits_prompt_rules_while_english_if_prose_retains_rules():
    """B3a + O5: Title-case 'FX Give-Up' alongside an IF neighbor MUST omit unconfirmed
    rules from extraction prompts; meanwhile ordinary lowercase English prose like
    'contract is SIM-IF' / 'contract info' MUST NOT misparse stopwords as foreign
    products, so pure English IF still receives all 8 reviewed GU2R clauses."""
    mixed_ctx = _make_context(
        [
            "Business date 2026-09-11 | FX Give-Up for T88/L",
            "08:02 neighbor T99 series SIM-IF lots 10",
            '08:05 Give-Up request {"request":"G8","trade":"T88","leg":"L","rev":1,"from":"A","to":"B"}',
        ],
        scenario="FX Give-Up T88 with IF neighbor",
    )
    assert rules_payload_for_arm("R-C", PACK_DIGEST, context=mixed_ctx) == {}
    assert rules_payload_for_arm("R-D", PACK_DIGEST, context=mixed_ctx) == {}

    pure_english_if_ctx = _make_context(
        [
            "Business date 2026-09-11 | contract info for trade give-up",
            "08:02 Target T17/L contract is SIM-IF, side BUY, 6 lots.",
            '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        ],
        scenario="English IF Trade Give-Up contract info",
    )
    if_payload = rules_payload_for_arm("R-C", PACK_DIGEST, context=pure_english_if_ctx)
    assert set(if_payload) == {f"GU2R-0{i}" for i in range(1, 9)}


def test_b4_b5_unreadable_coverages_and_denied_without_pack_stop_derivation_and_rules():
    """B4 + B5:
    - Unauthorized scope or unreadable coverage ('denied', 'changed', 'invalid', 'timeout',
      'unavailable') MUST omit prompt rules and stop contract derivation/rule attachment
      for BOTH PACK_DIGEST and explicit pack_rules AND default (no-pack) IF checks.
    - Explicit pack_rules with a 'default' bucket MUST NOT leak onto operation='ccd'."""
    if_lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points",
    ]
    explicit_pack = {"applicable_products": ["IF"], "give_up_result": ["GU-CUSTOM"], "default": ["GU-DEF"]}

    # Explicit pack_rules must respect authorized=False
    unauth_rules, _, _ = resolve_pack_rules(pack_rules=explicit_pack, authorized=False)
    assert unauth_rules is None

    # coverage="denied" WITHOUT pack_rules or pack_digest must still stop built-in IF contract derivation
    denied_ctx = _make_context(if_lines, coverage="denied")
    res_denied_no_pack = run_investigation(denied_ctx, arm="R-S")
    assert _all_result_rule_ids(res_denied_no_pack) == []
    assert not any(d.field == "lots" and d.difference == "+1" for d in res_denied_no_pack.discrepancies)

    # All unreadable coverages must omit prompt rules and stop derivation + citations
    for bad_cov in ("denied", "changed", "invalid", "timeout", "unavailable"):
        bad_ctx = _make_context(if_lines, coverage=bad_cov)
        assert rules_payload_for_arm("R-C", PACK_DIGEST, context=bad_ctx) == {}
        assert rules_payload_for_arm("R-D", PACK_DIGEST, context=bad_ctx, target_product="IF") == {}

        res_pack = run_investigation(bad_ctx, arm="R-S", pack_digest=PACK_DIGEST)
        assert _all_result_rule_ids(res_pack) == []
        assert not any(d.field == "lots" and d.difference == "+1" for d in res_pack.discrepancies)

        res_explicit = run_investigation(bad_ctx, arm="R-S", pack_rules=explicit_pack)
        assert _all_result_rule_ids(res_explicit) == []
        assert not any(d.field == "lots" and d.difference == "+1" for d in res_explicit.discrepancies)

    # Explicit pack_rules with default bucket must not leak onto CCD
    ccd_ctx = _make_context(
        [
            "业务日 2026-09-11 HKT | CCD C21 revision 1 | 目标 IF-SEP",
            "14:35 IF-SEP check #3 expected PROCESSING actual SUSPENDED",
        ],
        scenario="CCD explicit pack isolation",
        ingested_at="2026-09-11T14:30:05Z",
    )
    res_ccd = run_investigation(ccd_ctx, arm="R-S", pack_rules=explicit_pack)
    assert _all_result_rule_ids(res_ccd) == []
    assert all(d.rule_ids == [] for d in res_ccd.discrepancies)


def test_b6_o3_o4_revision_mismatch_defense_and_gap_conflict_rule_citations():
    """B6 defense-in-depth + O3 + O4:
    - A rev 3 readback with a rev 2 decision receipt MUST NOT bind via result_revision_of;
      emits unbound_result(REVISION_MISMATCH) carrying GU2R-04 on IF (and [] on FX).
    - O3: Unbound result row gap carries GU2R-04 when in-scope IF.
    - O4: Readback 6 vs assertion actual 7 conflict carries GU2R-06 alongside GU2R-04/05 on IF
      (and [] on FX)."""
    # B6 + O3 on IF
    rev_mismatch_if = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED","rev":2}',
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 3。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points",
    ]
    res_b6_if = run_investigation(_make_context(rev_mismatch_if), arm="R-S", pack_digest=PACK_DIGEST)
    assert res_b6_if.outcome == "EVIDENCE_GAP"
    assert not any(d.field == "lots" and d.difference == "+1" for d in res_b6_if.discrepancies)
    gap_b6 = [g for g in res_b6_if.gaps if g.kind == "unbound_result" and g.reason == "REVISION_MISMATCH"][0]
    assert "GU2R-04" in gap_b6.rule_ids

    # O3: Unbound result row gap on IF carries GU2R-04
    unbound_if = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询结果，返回 1 行，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points",
    ]
    res_unbound = run_investigation(_make_context(unbound_if), arm="R-S", pack_digest=PACK_DIGEST)
    unbound_gaps = [g for g in res_unbound.gaps if g.kind == "unbound_result" and g.reason == "UNBOUND_RESULT_ROW"]
    assert unbound_gaps and "GU2R-04" in unbound_gaps[0].rule_ids

    # O4: Readback 6 vs assertion actual 7 conflict carries GU2R-06 on IF, [] on FX
    conflict_if = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 6 lots | 125 points",
        "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。",
    ]
    res_conf_if = run_investigation(_make_context(conflict_if), arm="R-S", pack_digest=PACK_DIGEST)
    conf_disc_if = [d for d in res_conf_if.discrepancies if d.field == "lots" and d.status == "conflict"][0]
    assert "GU2R-06" in conf_disc_if.rule_ids
    assert "GU2R-04" in conf_disc_if.rule_ids

    conflict_fx = [
        "业务日 2026-09-11，FX 合约 SIM-FX，合约到期日 2026-12-18。",
        "08:02 返回 clearing trades\n" + HEADER + "\nT88   | L   | 1   | A       | SIM-FX | BUY  | 10   | 7.25",
        '08:05 Give-Up request {"request":"G8","trade":"T88","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G8","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G8 结果，返回 1 行，来源 T88/L rev 1，结果 T88/L rev 2。\n"
        "        account B | series SIM-FX | BUY | 10 lots | 7.25 points",
        "10:11 核对 T88/L rev 2，数量应为 10 手，实测 12 手。",
    ]
    res_conf_fx = run_investigation(_make_context(conflict_fx), arm="R-S", pack_digest=PACK_DIGEST)
    conf_disc_fx = [d for d in res_conf_fx.discrepancies if d.field == "lots" and d.status == "conflict"][0]
    assert conf_disc_fx.rule_ids == []
    assert _all_result_rule_ids(res_conf_fx) == []


# =====================================================================
# Round 3 Independent Eval Phase 2 Fixes (D3, #27, #12, and D1 downstream)
# =====================================================================


def test_d3_acknowledgement_status_not_labeled_as_readback_and_emits_next_check():
    """D3 + #27:
    - A submit acknowledgement ('PENDING') MUST render as '受理响应状态 PENDING' (NOT
      '独立查询读回 PENDING') and emit a concrete target-specific next_check citing G1.
    - Paired counterexample (#27): an end-of-day expiry query ('EXPIRED') keeps
      '独立查询读回 EXPIRED' and ALSO emits a concrete next_check citing G3.
    - Decision receipt ('REJECTED') renders '接收回执状态 REJECTED' (not '独立查询读回')
      with a concrete next_check; assertion-only status also emits a concrete next_check."""
    # Case 1 (D3 / #30): D04 submit acknowledgement PENDING + closing EXPIRED
    d04_lines = [
        "业务日 2026-09-11 HKT | IF 成交转出 Trade Give-Up | 成交 M6",
        "08:00 G1 leg M6:B:1 | A to B. Submit accepted for processing, PENDING.",
        "15:30 G1 check failed — expected ACCEPTED, actual PENDING.",
        "20:31 收市后 G1 的期末查询返回 EXPIRED。",
        "20:32 收市后 G1 的期末查询结果 EXPIRED。",
    ]
    ctx_d04 = _make_context(d04_lines)
    res_d04 = run_investigation(ctx_d04, arm="R-S", pack_digest=PACK_DIGEST)
    biz_d04 = project_to_business(res_d04, ctx_d04, pack_version=PACK_VERSION, pack_digest=PACK_DIGEST)

    disc_claims_d04 = [c for c in biz_d04["facts"] if c["kind"] == "discrepancy"]
    assert len(disc_claims_d04) == 1
    assert "独立查询读回 PENDING" not in disc_claims_d04[0]["summary"]
    assert "受理响应状态 PENDING" in disc_claims_d04[0]["summary"]
    assert res_d04.next_check is not None
    assert biz_d04["next_check"]
    assert "G1" in res_d04.next_check and "PENDING" in res_d04.next_check and "EXPIRED" in res_d04.next_check

    # Case 2 (#27): Pure end-of-day EXPIRED sweep keeps 独立查询读回 EXPIRED + concrete next_check
    exp_lines = [
        "Business date 2026-09-18 (HKT), HKCC IF series SIM-IF, contract expiry 2026-10-29.",
        "08:15 Returned clearing trades:\n" + HEADER + "\nT35 | T35:B | 1 | A | SIM-IF | BUY | 5 | 195",
        '08:40 Give-Up request {"request":"G3","trade":"T35","leg":"T35:B","rev":1,"from":"A","to":"B","lots":5}',
        "08:40 Give-Up response G3 accepted for processing, status PENDING.",
        "20:31 收市后 G3 的期末查询返回 EXPIRED。",
        "20:32 Assertion failed for G3: status expected ACCEPTED, actual EXPIRED.",
    ]
    ctx_exp = _make_context(exp_lines)
    res_exp = run_investigation(ctx_exp, arm="R-S", pack_digest=PACK_DIGEST)
    biz_exp = project_to_business(res_exp, ctx_exp, pack_version=PACK_VERSION, pack_digest=PACK_DIGEST)

    disc_claims_exp = [c for c in biz_exp["facts"] if c["kind"] == "discrepancy"]
    assert len(disc_claims_exp) == 1
    assert "独立查询读回 EXPIRED" in disc_claims_exp[0]["summary"]
    assert res_exp.next_check is not None
    assert biz_exp["next_check"]
    assert "G3" in res_exp.next_check and "EXPIRED" in res_exp.next_check and "ACCEPTED" in res_exp.next_check

    # Case 3: Decision receipt REJECTED renders 接收回执状态 REJECTED + concrete next_check
    rej_lines = [
        "Business date 2026-09-18 (HKT), HKCC IF series SIM-IF, contract expiry 2026-10-29.",
        "08:15 Returned clearing trades:\n" + HEADER + "\nT35 | T35:B | 1 | A | SIM-IF | BUY | 5 | 195",
        '08:40 Give-Up request {"request":"G4","trade":"T35","leg":"T35:B","rev":1,"from":"A","to":"B","lots":5}',
        '09:12 Decision receipt {"request":"G4","receiver":"B","status":"REJECTED"}',
        "09:15 Assertion failed for G4: status expected ACCEPTED, actual REJECTED.",
    ]
    ctx_rej = _make_context(rej_lines)
    res_rej = run_investigation(ctx_rej, arm="R-S", pack_digest=PACK_DIGEST)
    biz_rej = project_to_business(res_rej, ctx_rej, pack_version=PACK_VERSION, pack_digest=PACK_DIGEST)

    disc_claims_rej = [c for c in biz_rej["facts"] if c["kind"] == "discrepancy"]
    assert len(disc_claims_rej) == 1
    assert "独立查询读回 REJECTED" not in disc_claims_rej[0]["summary"]
    assert "接收回执状态 REJECTED" in disc_claims_rej[0]["summary"]
    assert res_rej.next_check is not None and "G4" in res_rej.next_check and "REJECTED" in res_rej.next_check

    # Case 4: Assertion-only status mismatch (no independent expiry/decision) also emits next_check
    ast_only_lines = [
        "Business date 2026-09-18 (HKT), HKCC IF series SIM-IF, contract expiry 2026-10-29.",
        '08:40 Give-Up request {"request":"G5","trade":"T35","leg":"T35:B","rev":1,"from":"A","to":"B","lots":5}',
        "20:32 Assertion failed for G5: status expected ACCEPTED, actual EXPIRED.",
    ]
    ctx_ao = _make_context(ast_only_lines)
    res_ao = run_investigation(ctx_ao, arm="R-S", pack_digest=PACK_DIGEST)
    assert any(d.field == "status" and d.status == "assertion_only" for d in res_ao.discrepancies)
    assert res_ao.next_check is not None and "G5" in res_ao.next_check


def test_issue12_duplicate_conflict_claims_deduplicated_in_business_projection_without_losing_refs():
    """#12: Deterministic + model duplicate conflict facts for the same ambiguous multi-row
    conflict MUST project into ONE deduplicated conflict claim while preserving all evidence
    refs, CONFLICT outcome, and ambiguous_target discrepancy; distinct conflicts stay separate."""
    lines = [
        "Business date 2026-09-11 (HKT), HKCC IF series SIM-IF, contract expiry 2026-10-29.",
        "08:02 Returned clearing trades:\n"
        + HEADER
        + "\nT17 | T17:B | 1 | A | SIM-IF | BUY | 6 | 125\n"
        + "T18 | T18:B | 1 | A | SIM-IF | BUY | 6 | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"T17:B","rev":1,"from":"A","to":"B","lots":6}',
        '08:05 Give-Up request {"request":"G2","trade":"T18","leg":"T18:B","rev":1,"from":"A","to":"B","lots":6}',
        '09:12:00 GIVE_RECEIPT {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        '09:12:00 GIVE_RECEIPT {"request":"G2","receiver":"B","status":"ACCEPTED"}',
        "10:10 Clearing query returned 2 rows for G1:\n"
        "request G1 | account B | series SIM-IF | BUY | 6 lots | 125 points\n"
        "request G1 | account B | series SIM-IF | BUY | 7 lots | 125 points",
        "10:11 Assertion failed for G1: lots expected 6 lots, actual 7 lots.",
    ]
    ctx = _make_context(lines)
    s7 = ctx.texts()["s7"]
    row2_start = s7.index("request G1 | account B | series SIM-IF | BUY | 7 lots")
    row2_end = len(s7)
    proposal = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_rb_ambig_2",
                kind="readback",
                object_ids={"request_id": "G1", "account": "B"},
                event_time="10:10",
                observed_at="10:10",
                business_date="2026-09-11",
                fields=[FieldObservation(name="lots", value="7", unit="lots", role="readback")],
                evidence=[SpanRef(ref="s7", start=row2_start, end=row2_end, role_hint="row")],
            )
        ],
        links=[
            ProposedLink(
                link_id="m_lk_ambig_2",
                from_event="m_rb_ambig_2",
                to_event="det_req_3",
                relation="result_for_request",
                evidence=[SpanRef(ref="s7", start=row2_start, end=row2_end, role_hint="row")],
            )
        ],
    )
    res = run_investigation(ctx, arm="R-D", proposals=proposal, pack_digest=PACK_DIGEST)
    biz = project_to_business(res, ctx, pack_version=PACK_VERSION, pack_digest=PACK_DIGEST)

    assert res.outcome == "CONFLICT"
    assert any(d.status == "ambiguous_target" for d in res.discrepancies)
    conflict_claims = [c for c in biz["facts"] if c["kind"] == "conflict"]
    assert len(conflict_claims) == 1
    assert "6 vs 7" in conflict_claims[0]["summary"]
    # Both conflicting row spans preserved in evidence_refs
    assert any(ref.endswith(f":cp:{row2_start}-{row2_end}") for ref in conflict_claims[0]["evidence_refs"])
    assert len(conflict_claims[0]["evidence_refs"]) >= 2

    # Paired check: two genuinely distinct conflicts remain separate claims
    from rp_analyzer_agent.m32r.contracts import VerifiedFact

    extra_distinct = VerifiedFact(
        fact_id="conflict:distinct_price",
        kind="conflict",
        subject="G1",
        role="conflict",
        value="125 vs 130",
        unit="points",
        event_time="10:10",
        status="conflict",
        reason="VALUE_CONFLICT",
        evidence=[SpanRef(ref="s7", start=row2_start, end=row2_end, role_hint="row")],
        origin="deterministic",
        details={"field": "price"},
    )
    res_two = res.model_copy(update={"conflicts": [*res.conflicts, extra_distinct]})
    biz_two = project_to_business(res_two, ctx, pack_version=PACK_VERSION, pack_digest=PACK_DIGEST)
    two_conflict_claims = [c for c in biz_two["facts"] if c["kind"] == "conflict"]
    assert len(two_conflict_claims) == 2


def test_d1_two_fields_one_resolved_downstream_surfaces_both_mismatch_and_unresolved_price_gap():
    """D1 downstream verification: when an assertion checks BOTH lots (6 vs 7, resolved
    by readback=7) AND price (125 vs 130, omitted from readback), domain_tools MUST surface
    BOTH the lots +1 mismatch AND the price assertion_only + concrete unverified_readback_field
    gap + EVIDENCE_GAP + price next_check — whether emitted as 1 combined assertion event
    or 2 separate assertion events."""
    from rp_analyzer_agent.m32r.contracts import VerifiedFact
    from rp_analyzer_agent.m32r.domain_tools import run_domain_checks
    from rp_analyzer_agent.m32r.simple import extract_structured
    from rp_analyzer_agent.m32r.verify import VerifiedEventRecord, verify_proposals

    lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        "08:04 选中 T17/L 第 1 版，由 A 整腿转给 B。预期数量取原腿 T17/L 第 1 版 6 手。",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        "09:12 对手方 B 书面确认同意承接申请 G1。",
        "10:10 清算产出明细如下（对应先前转出申请 G1 的继任记录）",
        "trade | leg | rev | account | series | side | lots",
        "T17   | L   | 2   | B       | SIM-IF | BUY  | 7",
        "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手；价格应为 125 点，实测 130 点。",
    ]
    ctx = _make_context(lines)
    resolved_rules, resolved_digest, resolved_version = resolve_pack_rules(pack_digest=PACK_DIGEST)

    det_probe = extract_structured(ctx)
    req_ev_id = next(e.event_id for e in det_probe.events if e.kind == "request")

    for mode in ("combined_event", "split_events"):
        proposal = ProposalBundle(
            events=[
                ProposedEvent(
                    event_id="m_dec_1",
                    kind="decision",
                    object_ids={"request_id": "G1", "receiver": "B"},
                    event_time="09:12",
                    fields=[FieldObservation(name="status", value="ACCEPTED", role="observed")],
                    evidence=[_full_span(lines, 5, "decision")],
                ),
                ProposedEvent(
                    event_id="m_rb_1",
                    kind="readback",
                    object_ids={"request_id": "G1", "trade": "T17", "leg": "L", "account": "B", "series": "SIM-IF"},
                    revision="2",
                    event_time="10:10",
                    fields=[
                        FieldObservation(name="account", value="B", role="readback"),
                        FieldObservation(name="series", value="SIM-IF", role="readback"),
                        FieldObservation(name="side", value="BUY", role="readback"),
                        FieldObservation(name="lots", value="7", unit="lots", role="readback"),
                    ],
                    evidence=[
                        _full_span(lines, 6, "context"),
                        _full_span(lines, 7, "header"),
                        _full_span(lines, 8, "row"),
                    ],
                ),
            ],
            links=[
                ProposedLink(
                    link_id="m_lk_dec_1",
                    from_event="m_dec_1",
                    to_event=req_ev_id,
                    relation="receipt_for_request",
                    evidence=[_full_span(lines, 5, "decision")],
                ),
                ProposedLink(
                    link_id="m_lk_rb_1",
                    from_event="m_rb_1",
                    to_event=req_ev_id,
                    relation="result_for_request",
                    evidence=[_full_span(lines, 6, "context"), _full_span(lines, 8, "row")],
                ),
            ],
        )
        det = extract_structured(ctx)
        verified = verify_proposals(ctx, deterministic_bundle=det, model_bundle=proposal, check_business_rules=True)
        ast_rec = next(r for r in verified.events.values() if r.event.kind == "assertion" and r.event.event_time == "10:11")
        s9_span = ast_rec.event.evidence[0]

        # Simulate Impl A's simple.py + verify.py extraction of the price assertion alongside lots
        target_ev_id = ast_rec.event_id if mode == "combined_event" else "det_ast_price_split"
        f_exp = VerifiedFact(
            fact_id=f"fact:price_exp_{mode}",
            kind="assertion",
            subject="T17/L",
            role="expected",
            value="125",
            unit="points",
            event_time="10:11",
            revision="2",
            status="accepted",
            evidence=[s9_span],
            origin="deterministic",
            details={"field": "price", "event_id": target_ev_id},
        )
        f_act = VerifiedFact(
            fact_id=f"fact:price_act_{mode}",
            kind="assertion",
            subject="T17/L",
            role="actual",
            value="130",
            unit="points",
            event_time="10:11",
            revision="2",
            status="accepted",
            evidence=[s9_span],
            origin="deterministic",
            details={"field": "price", "event_id": target_ev_id},
        )
        if mode == "combined_event":
            ast_rec.accepted_facts.extend([f_exp, f_act])
        else:
            split_ev = ProposedEvent(
                event_id=target_ev_id,
                kind="assertion",
                object_ids={"trade": "T17", "leg": "T17/L"},
                revision="2",
                event_time="10:11",
                fields=[
                    FieldObservation(name="price", value="125", unit="points", role="expected"),
                    FieldObservation(name="price", value="130", unit="points", role="actual"),
                ],
                evidence=[s9_span],
            )
            verified.events[target_ev_id] = VerifiedEventRecord(
                event_id=target_ev_id,
                event=split_ev,
                status="accepted",
                reason="VERIFIED",
                origin="deterministic",
                accepted_facts=[f_exp, f_act],
            )
        verified.facts.extend([f_exp, f_act])

        dom = run_domain_checks(
            ctx,
            verified,
            pack_rules=resolved_rules,
            pack_digest=resolved_digest,
            pack_version=resolved_version,
        )
        assert dom.outcome == "EVIDENCE_GAP", mode
        lots_disc = [d for d in dom.discrepancies if d.field == "lots"]
        price_disc = [d for d in dom.discrepancies if d.field == "price"]
        assert len(lots_disc) == 1 and lots_disc[0].status == "mismatch" and lots_disc[0].difference == "+1"
        assert len(price_disc) == 1
        assert price_disc[0].status == "assertion_only"
        assert price_disc[0].readback_value is None
        assert price_disc[0].difference is None
        assert price_disc[0].expected_value == "125" and price_disc[0].assertion_actual == "130"
        assert any(g.kind == "unverified_readback_field" and "price" in g.detail for g in dom.gaps)
        assert any("price" in chk and "T17/L rev 2" in chk for chk in dom.next_checks)


