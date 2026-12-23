"""Comprehensive unit & contract tests for M3.2-R Implementation B.

Covers:
- All 6 P2 pre-live controls (P2-1 through P2-6)
- Worked Give-Up example and contrasts from 02_DATA_DOMAIN.md
- Legacy defect fixes (F03, F04, D04, D05) and M32_L2_PROBES counterexamples
- Arm semantics (R-S, R-B, R-C, R-D0, R-D, R-E), fallback, and revocation withdrawal
- Minimal opt-in service wiring preserving 100% M3.0/M3.1/M3.2 compatibility
"""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from rp_analyzer_agent.m32r.contracts import (
    ContextFragment,
    ExplanationProposal,
    FieldObservation,
    HypothesisItem,
    InvestigationContext,
    ProposalBundle,
    ProposedEvent,
    ProposedLink,
    SpanRef,
)
from rp_analyzer_agent.m32r.render import format_qa_summary, project_to_business, withdraw_denied_owners
from rp_analyzer_agent.m32r.simple import extract_structured
from rp_analyzer_agent.m32r.verify import verify_explanation, verify_proposals
from rp_analyzer_agent.m32r.workflow import attach_m32r, run_investigation
from rp_analyzer_agent.service.config import Project
from rp_analyzer_agent.service.messages import Claim, Report
from rp_analyzer_agent.service.projection import render_saved
from rp_analyzer_agent.service import trace
from rp_analyzer_agent.understanding.contract import Fragment, Visible


def make_context(
    lines: list[str],
    *,
    scenario: str = "Give-Up result field check",
    item_id: int = 2,
    coverage: str = "complete",
    ingested_at: str | None = None,
    item_ids: list[int] | None = None,
) -> InvestigationContext:
    fragments: list[ContextFragment] = []
    for idx, text in enumerate(lines, start=1):
        owner = item_ids[idx - 1] if item_ids is not None else item_id
        kind = "assertion" if any(k in text.lower() for k in ("expected", "actual", "应为", "实测")) else "log"
        fragments.append(
            ContextFragment(
                ref=f"s{idx}",
                kind=kind,
                text=text,
                source_ref=f"item:{owner}:page:1:log:{idx}",
                item_id=owner,
                page=1,
                log_id=idx,
                ingested_at=ingested_at,
            )
        )
    return InvestigationContext(
        scenario=scenario,
        attempt_id=str(item_id),
        coverage=coverage,
        fragments=fragments,
        pages_read=[1],
        complete_pages=(coverage == "complete"),
    )


def worked_give_up_lines(*, readback_lots: int = 7, expected_lots: int = 6, actual_lots: int = 7) -> list[str]:
    """Public worked Give-Up example from 02_DATA_DOMAIN.md."""
    return [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "08:01 Novation 请求 N8，买入 6 手，成交价 125 点。",
        "08:02 返回 clearing trades\n"
        "trade | leg | rev | account | series | side | lots | price\n"
        "T17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125\n"
        "T17   | R   | 1   | D       | SIM-IF | SELL | 6    | 125",
        f"08:04 选中 T17/L 第 1 版，由 A 整腿转给 B。预期数量取该行 {expected_lots} 手。",
        '08:05 Give-Up request {"trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        "08:05 Response G1 accepted for processing，状态 PENDING。此时尚未收到对方决定。",
        "09:11 Take-Up request G1，B 选择 ACCEPT。",
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        f"        account B | series SIM-IF | BUY | {readback_lots} lots | 125 points",
        f"10:11 核对 T17/L rev 2，账户、合约、方向、价格相符，数量应为 {expected_lots} 手，实测 {actual_lots} 手。",
    ]


def project_as_api_report(business: dict, *, project_name: str = "clearing-m32r") -> Report:
    """Validate projection through the real service ``render_saved`` into closed API ``Report`` v1."""
    now = datetime(2026, 9, 11, 10, 15, tzinfo=timezone.utc)
    row = dict(job="inv1", revision=1, launch_id=10, failed_item_id=2)
    saved = dict(
        report_id="rep-1",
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
            claims=[
                dict(id="attempt_failed", kind="attempt_failed", attemptId=2, support=["item:2"], oppose=[])
            ],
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
    proj = SimpleNamespace(project=project_name)
    return render_saved(row, proj, saved)


# ===========================================================================
# 1. Worked Give-Up Example & Contrasts (02_DATA_DOMAIN.md)
# ===========================================================================


def test_worked_give_up_6_to_7_lots_pinpoints_plus_one_at_readback():
    ctx = make_context(worked_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7))
    res = run_investigation(ctx, arm="R-S")

    assert res.outcome == "COMPLETE"
    lots_discs = [d for d in res.discrepancies if d.field == "lots"]
    assert len(lots_discs) == 1
    d = lots_discs[0]
    assert d.status == "mismatch"
    assert d.expected_value == "6"
    assert d.readback_value == "7"
    assert d.assertion_actual == "7"
    assert d.difference == "+1"
    assert d.first_visible_at is not None and "10:10" in d.first_visible_at
    assert d.expected_origin is not None and "6" in d.expected_origin
    assert not any(g.kind == "receiving_confirmation" for g in res.gaps)

    # Project through real API Report v1 validation
    business = project_to_business(res, ctx)
    report = project_as_api_report(business)
    assert any("相差 +1" in c.summary and "10:10" in c.summary for c in report.facts)
    assert all(len(c.summary) <= 512 and len(c.evidence_refs) >= 1 for c in report.facts)
    assert report.hypotheses == []
    qa_text = format_qa_summary(res)
    assert "相差 +1" in qa_text and "无法确认变化发生在哪一步" in qa_text


def test_worked_give_up_6_lots_matching_produces_zero_diff_and_no_mismatch():
    ctx = make_context(worked_give_up_lines(readback_lots=6, expected_lots=6, actual_lots=6))
    res = run_investigation(ctx, arm="R-S")
    lots_discs = [d for d in res.discrepancies if d.field == "lots"]
    assert len(lots_discs) == 1
    assert lots_discs[0].status == "match"
    assert lots_discs[0].difference == "0"
    assert not any(d.status == "mismatch" for d in res.discrepancies)


def test_wrong_test_expectation_5_vs_6_identifies_expectation_mismatch_not_system_bug():
    # Source leg = 6, independent readback = 6, test expectation = 5 -> wrong test expectation!
    ctx = make_context(worked_give_up_lines(readback_lots=6, expected_lots=5, actual_lots=6))
    res = run_investigation(ctx, arm="R-S")

    lots_discs = [d for d in res.discrepancies if d.field == "lots"]
    assert len(lots_discs) == 1
    d = lots_discs[0]
    assert d.status == "expectation_mismatch"
    assert d.expected_value == "5"
    assert d.readback_value == "6"
    assert d.difference == "+1"
    assert d.expected_origin is not None and "不一致" in d.expected_origin
    assert res.next_check is not None and "不能直接归因系统缺陷" in res.next_check

    business = project_to_business(res, ctx)
    report = project_as_api_report(business)
    assert any(c.kind == "expectation_mismatch" and "不能直接归因系统缺陷" in c.summary for c in report.facts)


def test_g2_neighbor_change_and_line_reordering_do_not_contaminate_g1():
    base_lines = worked_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7)
    g2_normal = [
        '08:06 Give-Up request {"request":"G2","trade":"T17","leg":"R","rev":1,"from":"D","to":"E"}',
        '09:15 Decision receipt {"request":"G2","receiver":"E","status":"ACCEPTED"}',
        "10:12 查询 G2 结果，返回 1 行，来源 T17/R rev 1，结果 T17/R rev 2。\n"
        "        account E | series SIM-IF | SELL | 6 lots | 125 points",
    ]
    g2_mutated = [
        '08:06 Give-Up request {"request":"G2","trade":"T17","leg":"R","rev":1,"from":"D","to":"E"}',
        '09:15 Decision receipt {"request":"G2","receiver":"E","status":"REJECTED"}',
        "10:12 查询 G2 结果，返回 1 行，来源 T17/R rev 1，结果 T17/R rev 2。\n"
        "        account E | series SIM-IF | SELL | 99 lots | 999 points",
    ]

    res1 = run_investigation(make_context(base_lines + g2_normal), arm="R-S")
    # Also test reordered table rows (R before L) with mutated G2
    reordered = list(base_lines)
    reordered[2] = (
        "08:02 返回 clearing trades\n"
        "trade | leg | rev | account | series | side | lots | price\n"
        "T17   | R   | 1   | D       | SIM-IF | SELL | 6    | 125\n"
        "T17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125"
    )
    res2 = run_investigation(make_context(reordered + g2_mutated), arm="R-S")

    g1_disc1 = [d for d in res1.discrepancies if "T17/L" in d.target_object and d.field == "lots"]
    g1_disc2 = [d for d in res2.discrepancies if "T17/L" in d.target_object and d.field == "lots"]
    assert len(g1_disc1) == 1 and len(g1_disc2) == 1
    assert g1_disc1[0].difference == g1_disc2[0].difference == "+1"
    assert g1_disc1[0].status == g1_disc2[0].status == "mismatch"
    assert g1_disc1[0].readback_value == g1_disc2[0].readback_value == "7"


def test_removing_mapping_preserves_local_readback_without_forced_binding():
    lines = worked_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7)
    # Remove G1 and `来源 T17/L rev 1` from the result query
    lines[8] = (
        "10:10 查询结果，返回 1 行，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points"
    )
    ctx = make_context(lines)
    res = run_investigation(ctx, arm="R-S")

    # Local readback retained as local_only, NO forced +1 mismatch!
    assert any(f.kind == "readback" and f.value == "7" and f.status == "local_only" for f in res.facts)
    assert any(g.kind == "unbound_result" for g in res.gaps)
    assert not any(d.status == "mismatch" and d.difference == "+1" for d in res.discrepancies)
    assert res.outcome == "EVIDENCE_GAP"


def test_revision_mismatch_receipt_rev2_vs_readback_rev3_rejects_binding_and_keeps_local_reading():
    lines = worked_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7)
    # Receipt explicitly binds rev 2, while readback returns unlinked rev 3!
    lines[7] = '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED","result_rev":2}'
    lines[8] = (
        "10:10 查询 G1 结果，返回 1 行，结果 T17/L rev 3。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points"
    )
    lines[9] = "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。"
    ctx = make_context(lines)
    res = run_investigation(ctx, arm="R-S")

    assert any(lk.status == "rejected" and lk.reason == "REVISION_MISMATCH" for lk in res.links)
    assert any(f.kind == "readback" and f.revision == "3" and f.status == "local_only" for f in res.facts)
    assert any(g.kind == "unbound_result" and g.reason == "REVISION_MISMATCH" for g in res.gaps)
    assert not any(d.status == "mismatch" and d.difference == "+1" for d in res.discrepancies)


def test_removing_independent_readback_limits_finding_to_assertion_only():
    lines = worked_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7)
    del lines[8]  # Remove the 10:10 independent result query completely
    ctx = make_context(lines)
    res = run_investigation(ctx, arm="R-S")

    lots_discs = [d for d in res.discrepancies if d.field == "lots"]
    assert len(lots_discs) == 1
    assert lots_discs[0].status == "assertion_only"
    assert lots_discs[0].readback_value is None
    assert lots_discs[0].assertion_actual == "7"
    assert lots_discs[0].difference is None
    assert any(g.kind == "missing_readback" for g in res.gaps)
    assert res.outcome == "EVIDENCE_GAP"


def test_readback_6_vs_assertion_7_raises_conflict_not_system_mismatch():
    # Matches M32_L2_PROBES `assertion_only_change`: readback=6, assertion actual=7
    ctx = make_context(worked_give_up_lines(readback_lots=6, expected_lots=6, actual_lots=7))
    res = run_investigation(ctx, arm="R-S")

    lots_discs = [d for d in res.discrepancies if d.field == "lots"]
    assert len(lots_discs) == 1
    assert lots_discs[0].status == "conflict"
    assert lots_discs[0].difference is None
    assert res.outcome == "CONFLICT"
    assert any(c.reason == "VALUE_CONFLICT" for c in res.conflicts)


def test_missing_result_zero_rows_and_duplicate_candidate_rows_stop_arithmetic():
    # Case A: explicit 0 rows returned
    zero_lines = worked_give_up_lines()
    zero_lines[8] = "10:10 查询 G1 结果，返回 0 行。"
    del zero_lines[9]
    res_zero = run_investigation(make_context(zero_lines), arm="R-S")
    assert any(d.status == "missing_result" for d in res_zero.discrepancies)
    assert any(g.kind == "missing_result" for g in res_zero.gaps)

    # Case B: 2 ambiguous candidate rows returned for G1 -> STOP arithmetic, keep both local readings!
    dup_lines = worked_give_up_lines()
    dup_lines[8] = (
        "10:10 查询 G1 结果，返回 2 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 6 lots | 125 points\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points"
    )
    res_dup = run_investigation(make_context(dup_lines), arm="R-S")
    assert any(d.status == "ambiguous_target" and d.difference is None for d in res_dup.discrepancies)
    assert any(g.kind == "ambiguous_result" for g in res_dup.gaps)
    assert not any(d.status == "mismatch" and d.difference == "+1" for d in res_dup.discrepancies)


def test_incompatible_units_and_currencies_stop_arithmetic():
    # Lots expected in points vs readback in lots (or USD vs HKD price)
    lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF。",
        "08:02 返回 clearing trades\n"
        "trade | leg | rev | account | series | side | lots | price\n"
        "T17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 USD",
        "10:11 核对 T17/L rev 2，价格应为 125 HKD，实测 125 USD。",
    ]
    res = run_investigation(make_context(lines), arm="R-S")
    price_discs = [d for d in res.discrepancies if d.field == "price"]
    assert len(price_discs) == 1
    assert price_discs[0].status == "incompatible_unit"
    assert price_discs[0].difference is None


# ===========================================================================
# 2. All 6 P2 Pre-Live Controls (01_IMPLEMENTATION.md §3)
# ===========================================================================


def test_p2_1_novel_prose_j03_relation_and_table_changes_authorized_report_vs_empty_candidate():
    """P2-1: Unstructured prose confirmation & cross-fragment result link missed by R-S,
    added by valid ProposalBundle, absent under empty ProposalBundle, changing API Report."""
    lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        "trade | leg | rev | account | series | side | lots | price\n"
        "T17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        "09:12 对手方 B 书面确认同意承接申请 G1。",  # Prose confirmation NOT matched by simple.py
        "10:10 清算产出明细如下（对应先前转出申请 G1 的继任记录）",  # Prose result link NOT matched by simple.py
        "trade | leg | rev | account | series | side | lots | price",  # Split table header!
        "T17   | L   | 2   | B       | SIM-IF | BUY  | 7    | 125",  # Split table row!
        "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。",
    ]
    ctx = make_context(lines)

    # Empty candidate (same input, only proposals differ!)
    empty_res = run_investigation(ctx, arm="R-D", proposals=ProposalBundle())
    empty_report = project_as_api_report(project_to_business(empty_res, ctx))

    # Valid proposal bundle proposing the prose confirmation + linked result row + links
    valid_proposals = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_dec_1",
                kind="decision",
                object_ids={"request_id": "G1", "receiver": "B"},
                fields=[FieldObservation(name="status", value="ACCEPTED", role="observed")],
                event_time="09:12",
                evidence=[SpanRef(ref="s4", start=0, end=len(lines[3]))],
            ),
            ProposedEvent(
                event_id="m_rb_1",
                kind="readback",
                object_ids={"request_id": "G1", "trade": "T17", "leg": "L", "account": "B", "series": "SIM-IF"},
                fields=[
                    FieldObservation(name="account", value="B", role="readback"),
                    FieldObservation(name="series", value="SIM-IF", role="readback"),
                    FieldObservation(name="side", value="BUY", role="readback"),
                    FieldObservation(name="lots", value="7", unit="lots", role="readback"),
                    FieldObservation(name="price", value="125", unit="points", role="readback"),
                ],
                event_time="10:10",
                revision="2",
                evidence=[
                    SpanRef(ref="s5", start=0, end=len(lines[4]), role_hint="context"),
                    SpanRef(ref="s6", start=0, end=len(lines[5]), role_hint="header"),
                    SpanRef(ref="s7", start=0, end=len(lines[6]), role_hint="row"),
                ],
            ),
        ],
        links=[
            ProposedLink(
                link_id="m_lk_rcp",
                from_event="m_dec_1",
                to_event="G1",
                relation="receipt_for_request",
                evidence=[SpanRef(ref="s4", start=0, end=len(lines[3]))],
            ),
            ProposedLink(
                link_id="m_lk_res",
                from_event="m_rb_1",
                to_event="G1",
                relation="result_for_request",
                evidence=[
                    SpanRef(ref="s5", start=0, end=len(lines[4])),
                    SpanRef(ref="s7", start=0, end=len(lines[6])),
                ],
            ),
        ],
    )
    filled_res = run_investigation(ctx, arm="R-D", proposals=valid_proposals)
    filled_report = project_as_api_report(project_to_business(filled_res, ctx))

    # Empty candidate misses the prose confirmation & result link
    assert any(g.kind == "receiving_confirmation" for g in empty_res.gaps)
    assert not any(d.status == "mismatch" and d.difference == "+1" for d in empty_res.discrepancies)

    # Valid proposal resolves confirmation gap AND adds verified +1 discrepancy in authorized Report!
    assert not any(g.kind == "receiving_confirmation" for g in filled_res.gaps)
    assert any(d.field == "lots" and d.status == "mismatch" and d.difference == "+1" for d in filled_res.discrepancies)
    assert filled_res.facts_digest != empty_res.facts_digest
    assert any("相差 +1" in c.summary for c in filled_report.facts)
    assert not any("相差 +1" in c.summary for c in empty_report.facts)


def test_p2_2_wrong_subject_citation_receiver_or_revision_rejected_and_restored_with_valid_identity():
    """P2-2: Same source sentence with wrong subject, wrong citation, wrong receiver, or wrong revision
    is rejected while local facts are retained; valid identity restores confirmation."""
    lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF。",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        "09:12 GIVE_RECEIPT G1 receiver C returned ACCEPTED.",  # Wrong receiver C (expected B!)
    ]
    ctx_wrong_rcv = make_context(lines)
    res_wrong_rcv = run_investigation(ctx_wrong_rcv, arm="R-S")
    assert any(lk.relation == "receipt_for_request" and lk.status == "rejected" and lk.reason == "RECEIVER_MISMATCH" for lk in res_wrong_rcv.links)
    # Local receipt observation is STILL retained as local_only!
    assert any(f.kind == "decision" and f.value == "ACCEPTED" and f.status == "local_only" for f in res_wrong_rcv.facts)
    assert any(g.kind == "receiving_confirmation" and g.reason == "RECEIVER_MISMATCH" for g in res_wrong_rcv.gaps)

    # Now also test bad model proposals on the valid sentence (wrong subject G2, wrong citation s1, wrong rev 9)
    valid_lines = list(lines)
    valid_lines[2] = "09:12 GIVE_RECEIPT G1 receiver B returned ACCEPTED."
    ctx_valid = make_context(valid_lines)

    bad_proposals = ProposalBundle(
        events=[
            # Wrong subject G2 citing G1 sentence
            ProposedEvent(
                event_id="bad_subj",
                kind="decision",
                object_ids={"request_id": "G2", "receiver": "B"},
                fields=[FieldObservation(name="status", value="ACCEPTED", role="observed")],
                evidence=[SpanRef(ref="s3", start=0, end=len(valid_lines[2]))],
            ),
            # Wrong citation (s1 header does not contain G1 ACCEPTED)
            ProposedEvent(
                event_id="bad_cite",
                kind="decision",
                object_ids={"request_id": "G1", "receiver": "B"},
                fields=[FieldObservation(name="status", value="ACCEPTED", role="observed")],
                evidence=[SpanRef(ref="s1", start=0, end=len(valid_lines[0]))],
            ),
            # Wrong receiver C citing receiver B sentence
            ProposedEvent(
                event_id="bad_rcv",
                kind="decision",
                object_ids={"request_id": "G1", "receiver": "C"},
                fields=[FieldObservation(name="status", value="ACCEPTED", role="observed")],
                evidence=[SpanRef(ref="s3", start=0, end=len(valid_lines[2]))],
            ),
            # Wrong revision 9 citing sentence without rev 9
            ProposedEvent(
                event_id="bad_rev",
                kind="decision",
                object_ids={"request_id": "G1", "receiver": "B"},
                fields=[FieldObservation(name="status", value="ACCEPTED", role="observed")],
                revision="9",
                evidence=[SpanRef(ref="s3", start=0, end=len(valid_lines[2]))],
            ),
        ]
    )
    res_restored = run_investigation(ctx_valid, arm="R-D", proposals=bad_proposals)
    rejected_ids = {d["candidate_id"]: d["reason"] for d in res_restored.decisions if d.get("grade") == "rejected"}
    assert rejected_ids["bad_subj"] == "SUBJECT_MISMATCH"
    assert rejected_ids["bad_cite"] == "SUBJECT_MISMATCH"
    assert rejected_ids["bad_rcv"] == "RECEIVER_MISMATCH"
    assert rejected_ids["bad_rev"] == "REVISION_MISMATCH"
    # Valid identity on s3 restores clean confirmation!
    assert not any(g.kind == "receiving_confirmation" for g in res_restored.gaps)
    assert any(lk.relation == "receipt_for_request" and lk.status == "accepted" for lk in res_restored.links)


def test_p2_3_same_slot_duplicate_ungrounded_and_grounded_conflict_handled_separately():
    """P2-3: Same slot receives (1) duplicate -> duplicate, (2) ungrounded different value -> rejected,
    (3) grounded different counterevidence -> explicit conflict (never swallowed by R-S!)."""
    lines = worked_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7)
    # Add an independent prose line reporting a conflicting grounded reading of 8 lots at same slot!
    lines.append("10:10 备用回报副本显示 T17/L 第 2 版数量为 8 手。")
    ctx = make_context(lines)

    proposals = ProposalBundle(
        events=[
            # 1. Duplicate of 7 lots at same slot
            ProposedEvent(
                event_id="m_dup",
                kind="readback",
                object_ids={"request_id": "G1", "trade": "T17", "leg": "L"},
                fields=[FieldObservation(name="lots", value="7", unit="lots", role="readback")],
                event_time="10:10",
                revision="2",
                evidence=[SpanRef(ref="s9", start=0, end=len(lines[8]))],
            ),
            # 2. Ungrounded different value 9 lots citing line that only has 7 lots
            ProposedEvent(
                event_id="m_ungrounded",
                kind="readback",
                object_ids={"request_id": "G1", "trade": "T17", "leg": "L"},
                fields=[FieldObservation(name="lots", value="9", unit="lots", role="readback")],
                event_time="10:10",
                revision="2",
                evidence=[SpanRef(ref="s9", start=0, end=len(lines[8]))],
            ),
            # 3. Grounded different value 8 lots citing independent fragment s11
            ProposedEvent(
                event_id="m_conflict",
                kind="readback",
                object_ids={"trade": "T17", "leg": "L"},
                fields=[FieldObservation(name="lots", value="8", unit="手", role="readback")],
                event_time="10:10",
                revision="2",
                evidence=[SpanRef(ref="s11", start=0, end=len(lines[10]))],
            ),
        ]
    )

    res = run_investigation(ctx, arm="R-D", proposals=proposals)
    # Legacy contract note (H0 -> T2-01/T2-07):
    # Pre-T2 field decisions keyed candidate_id on ev.event_id (colliding across fields of one event).
    # Under T2-01/T2-07, stage="field" decisions key candidate_id on f"{ev.event_id}:{field}" while
    # preserving event_id == ev.event_id for exact field-level rejection/conflict lineage.
    by_cand = {
        (d["candidate_id"], d.get("stage")): d["grade"]
        for d in res.decisions
        if d.get("origin") == "model"
    }
    by_event = {
        (d.get("event_id"), d.get("stage")): d["grade"]
        for d in res.decisions
        if d.get("origin") == "model"
    }
    assert by_cand[("m_dup:lots", "field")] == "duplicate"
    assert by_cand[("m_ungrounded:lots", "field")] == "rejected"
    assert by_cand[("m_conflict:lots", "field")] == "conflict"
    assert by_event[("m_dup", "field")] == "duplicate"
    assert by_event[("m_ungrounded", "field")] == "rejected"
    assert by_event[("m_conflict", "field")] == "conflict"

    # Explicit conflict emitted citing BOTH observations, unique +1 withdrawn!
    assert any(c.reason == "VALUE_CONFLICT" and "7" in c.value and "8" in c.value for c in res.conflicts)
    lots_discs = [d for d in res.discrepancies if d.field == "lots"]
    assert lots_discs and lots_discs[0].status == "conflict"
    assert res.outcome == "CONFLICT"

    # Counterexample: WITHOUT grounded s11 (only m_dup + m_ungrounded), original 7 lots +1 survives intact!
    ctx_clean = make_context(worked_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7))
    weak_only = ProposalBundle(events=proposals.events[:2])
    res_clean = run_investigation(ctx_clean, arm="R-D", proposals=weak_only)
    assert res_clean.conflicts == []
    assert any(d.field == "lots" and d.status == "mismatch" and d.difference == "+1" for d in res_clean.discrepancies)


def test_p2_4_four_way_sensitivity_6_to_7_remove_mapping_remove_readback_change_g2():
    """P2-4: Single-factor sensitivity across +1, remove mapping, remove readback, and G2 mutation."""
    # 1) 6 -> 7 => +1
    r_plus1 = run_investigation(make_context(worked_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7)), arm="R-S")
    assert any(d.field == "lots" and d.status == "mismatch" and d.difference == "+1" for d in r_plus1.discrepancies)

    # 2) Remove mapping => unbound attribution
    no_map = worked_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7)
    no_map[8] = "10:10 查询结果，返回 1 行，结果 T17/L rev 2。\n        account B | series SIM-IF | BUY | 7 lots | 125 points"
    r_nomap = run_investigation(make_context(no_map), arm="R-S")
    assert any(g.kind == "unbound_result" for g in r_nomap.gaps)

    # 3) Remove readback => assertion_only
    no_rb = worked_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7)
    del no_rb[8]
    r_norb = run_investigation(make_context(no_rb), arm="R-S")
    assert any(d.field == "lots" and d.status == "assertion_only" for d in r_norb.discrepancies)

    # 4) Only change G2 => G1 unaffected
    g2_a = worked_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7) + [
        '08:06 Give-Up request {"request":"G2","trade":"T17","leg":"R","rev":1,"from":"D","to":"E"}',
        "10:12 查询 G2 结果，返回 1 行，来源 T17/R rev 1，结果 T17/R rev 2。\n        account E | series SIM-IF | SELL | 6 lots | 125 points",
    ]
    g2_b = list(g2_a[:-1]) + [
        "10:12 查询 G2 结果，返回 1 行，来源 T17/R rev 1，结果 T17/R rev 2。\n        account E | series SIM-IF | SELL | 12 lots | 125 points",
    ]
    r_g2a = run_investigation(make_context(g2_a), arm="R-S")
    r_g2b = run_investigation(make_context(g2_b), arm="R-S")
    assert [d.difference for d in r_g2a.discrepancies if "T17/L" in d.target_object] == ["+1"]
    assert [d.difference for d in r_g2b.discrepancies if "T17/L" in d.target_object] == ["+1"]


def test_p2_5_reworded_prose_split_table_headers_newlines_and_synonyms_preserve_equivalent_facts():
    """P2-5: Paraphrased wording, split table headers, CRLF newlines, and Chinese/English synonyms
    are verified independently without depending on simple.py or legacy baseline.py."""
    # Intentionally written in non-standard prose + CRLF + Chinese header table that simple.py doesn't know
    lines = [
        "业务日 2026-09-11\r\n合约到期日 2026-10-29",
        "08:05 客户 A 将 T17/L 首版提交转出给席位 B，申请编号 G1。",
        "09:12 席位 B 确认接收编号 G1。",
        "交易\t腿\t版本\t账户\t合约\t方向\t数量\t价格",
        "T17\tL\t2\tB\tSIM-IF\t买入\t7\t125",
        "10:10 后续清算记录对应申请 G1，原腿 T17/L 第一版为六手，结果 T17/L 第二版为七手。",
    ]
    ctx = make_context(lines)
    # Confirm simple.py does NOT extract the prose decision or prose request (proving zero hidden dependency!)
    simple_bundle = extract_structured(ctx)
    assert not any(e.kind == "decision" for e in simple_bundle.events)

    proposals = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="p_req",
                kind="request",
                object_ids={"request_id": "G1", "trade": "T17", "leg": "L", "sender": "A", "receiver": "B"},
                event_time="08:05",
                revision="1",
                business_date="2026-09-11",
                expiry_date="2026-10-29",
                evidence=[SpanRef(ref="s2", start=0, end=len(lines[1]))],
            ),
            ProposedEvent(
                event_id="p_dec",
                kind="decision",
                object_ids={"request_id": "G1", "receiver": "B"},
                fields=[FieldObservation(name="status", value="ACCEPTED", role="observed")],
                event_time="09:12",
                evidence=[SpanRef(ref="s3", start=0, end=len(lines[2]))],
            ),
            ProposedEvent(
                event_id="p_nov",
                kind="novation",
                object_ids={"trade": "T17", "leg": "L"},
                fields=[FieldObservation(name="lots", value="6", unit="手", role="observed")],
                revision="1",
                evidence=[SpanRef(ref="s6", start=0, end=len(lines[5]))],
            ),
            ProposedEvent(
                event_id="p_rb",
                kind="readback",
                object_ids={"request_id": "G1", "trade": "T17", "leg": "L", "account": "B", "series": "SIM-IF"},
                fields=[
                    FieldObservation(name="side", value="BUY", role="readback"),
                    FieldObservation(name="lots", value="7", unit="手", role="readback"),
                    FieldObservation(name="price", value="125", unit="点", role="readback"),
                ],
                revision="2",
                event_time="10:10",
                evidence=[
                    SpanRef(ref="s4", start=0, end=len(lines[3]), role_hint="header"),
                    SpanRef(ref="s5", start=0, end=len(lines[4]), role_hint="row"),
                    SpanRef(ref="s6", start=0, end=len(lines[5]), role_hint="context"),
                ],
            ),
        ],
        links=[
            ProposedLink(
                link_id="p_lk1",
                from_event="p_req",
                to_event="p_nov",
                relation="request_for_leg",
                evidence=[SpanRef(ref="s2", start=0, end=len(lines[1]))],
            ),
            ProposedLink(
                link_id="p_lk2",
                from_event="p_dec",
                to_event="p_req",
                relation="receipt_for_request",
                evidence=[SpanRef(ref="s3", start=0, end=len(lines[2]))],
            ),
            ProposedLink(
                link_id="p_lk3",
                from_event="p_rb",
                to_event="p_req",
                relation="result_for_request",
                evidence=[SpanRef(ref="s6", start=0, end=len(lines[5]))],
            ),
        ],
    )
    res = run_investigation(ctx, arm="R-D", proposals=proposals)
    assert any(d.field == "lots" and d.status == "mismatch" and d.difference == "+1" for d in res.discrepancies)
    assert not any(g.kind == "receiving_confirmation" for g in res.gaps)


def test_p2_6_re_explanation_accepts_valid_drops_bad_preserves_frozen_facts_and_withdraws_on_revocation():
    """P2-6: R-E accepts grounded hypothesis into Report.hypotheses ONLY, drops unverified root cause,
    altered values, and bad fact IDs, preserves frozen R-D facts_digest, allows empty hypotheses,
    and cascades withdrawal on revocation."""
    ctx = make_context(worked_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7))
    rd = run_investigation(ctx, arm="R-D", proposals=ProposalBundle())
    valid_fact_ids = [f.fact_id for f in rd.facts if f.status == "accepted"][:2]
    assert len(valid_fact_ids) >= 2

    mixed_proposal = ExplanationProposal(
        summary="G1 接收成功后结果行数量多 1 手，差异首见于 10:10 查询。",
        hypotheses=[
            # 1. VALID open hypothesis
            HypothesisItem(
                hypothesis_id="h_valid",
                summary="T17/L 第 2 版数量 7 手与预期 6 手相差 +1 手，可能由修订生成或测试构造偏差引起，尚无法确认系统根因。",
                supporting_fact_ids=[valid_fact_ids[0]],
                contrary_fact_ids=[valid_fact_ids[1]],
                unresolved_assumption="尚未查看 G1 受理至第 2 版生成之间的修订审计记录。",
                discriminating_check="核对 T17/L 从 rev 1 到 rev 2 的修订记录与预期来源脚本。",
            ),
            # 2. INVALID: asserts unverified backend root cause
            HypothesisItem(
                hypothesis_id="h_root_cause",
                summary="根因是后台 bug 导致 T17/L 第 2 版数量变成 7 手。",
                supporting_fact_ids=[valid_fact_ids[0]],
                unresolved_assumption="假定后台代码有误。",
                discriminating_check="修后台代码。",
            ),
            # 3. INVALID: alters numeric value from frozen facts (claims 9 手 instead of 7 手)
            HypothesisItem(
                hypothesis_id="h_altered_num",
                summary="T17/L 第 2 版实测 9 手，与预期 6 手不符。",
                supporting_fact_ids=[valid_fact_ids[0]],
                unresolved_assumption="尚未核对修订记录。",
                discriminating_check="核对修订记录。",
            ),
            # 4. INVALID: cites nonexistent fact ID
            HypothesisItem(
                hypothesis_id="h_bad_id",
                summary="可能是修订版本未同步所致。",
                supporting_fact_ids=["fact:999999"],
                unresolved_assumption="尚未核对修订记录。",
                discriminating_check="核对修订记录。",
            ),
            # 5. INVALID: alters status token (REJECTED not in frozen facts)
            HypothesisItem(
                hypothesis_id="h_altered_status",
                summary="由于 G1 状态为 REJECTED，因此可能未正确更新。",
                supporting_fact_ids=[valid_fact_ids[0]],
                unresolved_assumption="尚未核对回执。",
                discriminating_check="核对回执。",
            ),
        ],
        next_check="核对 G1 对应的 T17/L 交易修订记录及预期数量构造来源。",
    )

    re_res = run_investigation(ctx, arm="R-E", rd_result=rd, explanation=mixed_proposal)
    # Frozen R-D facts_digest MUST be 100% identical!
    assert re_res.facts_digest == rd.facts_digest
    assert re_res.facts == rd.facts
    assert re_res.discrepancies == rd.discrepancies

    # Only h_valid survives!
    assert [h.hypothesis_id for h in re_res.hypotheses] == ["h_valid"]
    assert len(re_res.hypotheses[0].evidence_refs) >= 1
    drop_reasons = {d["hypothesis_id"]: d["reason"] for d in re_res.decisions if d.get("stage") == "explanation"}
    assert drop_reasons["h_root_cause"] == "UNVERIFIED_ROOT_CAUSE"
    assert drop_reasons["h_altered_num"] == "ALTERED_FACT_VALUE"
    assert drop_reasons["h_bad_id"] == "INVALID_FACT_ID"
    assert drop_reasons["h_altered_status"] == "ALTERED_FACT_VALUE"

    # Project into closed API Report v1 -> hypotheses ONLY in Report.hypotheses, NEVER in Report.facts!
    business = project_to_business(re_res, ctx)
    report = project_as_api_report(business)
    assert len(report.hypotheses) == 1
    assert report.hypotheses[0].kind == "hypothesis"
    assert not any(c.kind == "hypothesis" for c in report.facts)

    # Empty hypotheses allowed cleanly!
    empty_exp = ExplanationProposal(summary="当前证据充分，无需额外假设。", hypotheses=[])
    re_empty = run_investigation(ctx, arm="R-E", rd_result=rd, explanation=empty_exp)
    assert re_empty.facts_digest == rd.facts_digest
    assert re_empty.hypotheses == []

    # Revocation withdrawal (denied_owners={2}) withdraws BOTH facts AND dependent hypotheses!
    withdrawn = withdraw_denied_owners(re_res, ctx, denied_owners={2})
    assert withdrawn.facts == []
    assert withdrawn.hypotheses == []
    assert withdrawn.outcome == "DENIED"
    assert "comparison_withheld" in withdrawn.limitations
    withdrawn_report = project_as_api_report(project_to_business(re_res, ctx, denied_owners={2}))
    assert withdrawn_report.hypotheses == []
    assert not any(c.claim_id.startswith(("fact:", "disc:")) for c in withdrawn_report.facts)


# ===========================================================================
# 3. Legacy Defect Fixes (F03, F04, D04, D05) & M32_L2_PROBES Counterexamples
# ===========================================================================


def test_f03_terminal_conflict_and_explicit_expiry_no_confirmation_gap():
    hdr = "业务日 2026-09-11 HKT | IF 成交转出 Trade Give-Up | 成交 M6"
    reg = "08:00 G1 leg M6:B:1 | A to B. Submit accepted for processing, PENDING."
    ack = "09:12 GIVE_RECEIPT G1 receiver B returned ACCEPTED."
    exp = "20:31 收市后 G1 的期末查询返回 EXPIRED。"

    # Explicit EXPIRED alone -> NO confirmation gap!
    res_exp = run_investigation(make_context([hdr, reg, exp]), arm="R-S")
    assert not any(g.kind == "receiving_confirmation" for g in res_exp.gaps)
    assert any(f.kind == "expiry" and f.role == "observed" and f.value == "EXPIRED" for f in res_exp.facts)

    # ACCEPTED + EXPIRED for same G1 -> explicit TERMINAL_CONFLICT + reconcile next check!
    res_conf = run_investigation(make_context([hdr, reg, ack, exp]), arm="R-S")
    assert res_conf.outcome == "CONFLICT"
    assert any(c.reason == "TERMINAL_CONFLICT" and "ACCEPTED" in c.value and "EXPIRED" in c.value for c in res_conf.conflicts)
    assert res_conf.next_check is not None and "冲突" in res_conf.next_check

    # Snapshots conflict (M32_L2_PROBES `snapshots`)
    res_snap = run_investigation(make_context([hdr, "G1 10:00 snapshot ACCEPTED", "G1 20:00 snapshot EXPIRED"]), arm="R-S")
    assert res_snap.outcome == "CONFLICT"
    assert any(c.reason == "TERMINAL_CONFLICT" for c in res_snap.conflicts)


def test_f04_preserves_subject_event_time_observed_at_check_number_and_revision():
    lines = [
        "业务日 2026-09-11 HKT | CCD C21 revision 1 | 目标 IF",
        "14:30 IF check #2 WAITING",
        "14:30 IF check #2 expected PROCESSING actual WAITING",
    ]
    ctx = make_context(lines, ingested_at="2026-09-11T14:30:05Z")
    res = run_investigation(ctx, arm="R-S")
    obs = [f for f in res.facts if f.kind == "batch_status" and f.subject == "IF"]
    assert len(obs) == 1
    assert obs[0].event_time == "14:30"
    assert obs[0].observed_at == "2026-09-11T14:30:05Z"
    assert obs[0].check_number == 2
    assert obs[0].revision == "1"

    business = project_to_business(res, ctx)
    report = project_as_api_report(business)
    assert any("14:30" in c.summary and "第 2 轮" in c.summary and "第 1 版" in c.summary for c in report.facts)


def test_d04_closing_query_zh_verbs_are_observed_expiry_and_missing_receipt_keeps_gap():
    hdr = "业务日 2026-09-11 HKT | IF 成交转出 Trade Give-Up | 成交 M6"
    reg = "08:00 G1 leg M6:B:1 | A to B. Submit accepted for processing, PENDING."
    chk = "15:30 G1 check failed — expected ACCEPTED, actual PENDING."

    for closing_line in (
        "20:31 收市后 G1 的期末查询返回 EXPIRED。",
        "20:31 收市后 G1 的期末查询结果 EXPIRED。",
        "收市状态：G1 查询结果 EXPIRED",
        "收市状态：G1 查询返回 EXPIRED",
    ):
        res = run_investigation(make_context([hdr, reg, chk, closing_line]), arm="R-S")
        exp_facts = [f for f in res.facts if f.value == "EXPIRED"]
        assert exp_facts, f"Missing EXPIRED fact for: {closing_line}"
        assert all(f.kind == "expiry" and f.role == "observed" for f in exp_facts)
        assert not any(g.kind == "receiving_confirmation" for g in res.gaps)

    # Missing receipt + assertion claiming `actual ACCEPTED` MUST STILL emit receiving_confirmation gap!
    missing = [hdr, reg, "09:15 G1 check expected PENDING, actual ACCEPTED."]
    res_missing = run_investigation(make_context(missing), arm="R-S")
    assert any(g.kind == "receiving_confirmation" and g.target == "G1" for g in res_missing.gaps)


def test_d05_ccd_suspended_cancelled_merged_if_fo_and_same_second_distinct_rounds():
    ccd = "业务日 2026-09-11 HKT | CCD C21 revision 1 | 目标 IF"

    # 1. SUSPENDED & CANCELLED in assertions AND tabular #2 observed status
    for state in ("SUSPENDED", "CANCELLED", "FAILED"):
        res_ast = run_investigation(make_context([ccd, f"IF check #2 08:00 expected WAITING actual {state}"]), arm="R-S")
        assert any(f.role == "actual" and f.value == state and f.check_number == 2 for f in res_ast.facts)
        assert any(d.field == "status" and d.assertion_actual == state for d in res_ast.discrepancies)

        tbl = "target | check | time  | status\n" f"IF     | #2    | 08:00 | {state}"
        res_tbl = run_investigation(make_context([ccd, tbl]), arm="R-S")
        assert any(f.kind == "batch_status" and f.value == state and f.check_number == 2 for f in res_tbl.facts)

    # 2. Merged IF\nFO rows AND pipe-mixed `17:14 IF check #7 WAITING | FO CHECKING_FAILED`
    merged = "IF check #2 08:00 WAITING\nFO check #1 07:55 expected WAITING actual CHECKING_FAILED"
    res_merged = run_investigation(make_context([ccd, merged]), arm="R-S")
    assert any(f.subject == "IF" and f.check_number == 2 and f.value == "WAITING" for f in res_merged.facts)
    assert any(f.subject == "FO" and f.check_number == 1 and f.value == "CHECKING_FAILED" for f in res_merged.facts)

    mixed = "17:14 IF check #7 WAITING | FO CHECKING_FAILED"
    res_mixed = run_investigation(make_context([ccd, mixed]), arm="R-S")
    fo_facts = [f for f in res_mixed.facts if f.subject == "FO"]
    assert fo_facts and fo_facts[0].check_number is None  # FO must NOT inherit IF's #7!
    assert any(g.kind == "blockers" and g.target == "IF check #7" for g in res_mixed.gaps)

    # 3. Same-second distinct rounds stay separate (#1 WAITING vs #2 PROCESSING at 14:30:00)
    same_sec = [ccd, "14:30:00 IF check #1 WAITING", "14:30:00 IF check #2 PROCESSING"]
    res_sec = run_investigation(make_context(same_sec), arm="R-S")
    assert res_sec.conflicts == []
    assert {(f.check_number, f.value) for f in res_sec.facts if f.kind == "batch_status"} == {
        (1, "WAITING"),
        (2, "PROCESSING"),
    }

    # 4. Blockers: `none` on COMPLETED is valid; `none` on WAITING is EMPTY_WHILE_WAITING conflict
    res_ok = run_investigation(
        make_context([ccd, "17:14 IF check #7 returned COMPLETED.", "C21 / IF check #7 — blockers: none"]), arm="R-S"
    )
    assert res_ok.conflicts == []
    assert not any(g.kind == "blockers" for g in res_ok.gaps)

    res_empty_wait = run_investigation(
        make_context([ccd, "17:14 IF check #7 returned WAITING.", "C21 / IF check #7 — blockers: none"]), arm="R-S"
    )
    assert any(c.reason == "EMPTY_WHILE_WAITING" for c in res_empty_wait.conflicts)


def test_receiver_formats_space_equals_colon_and_json_and_k_prefix_ids():
    hdr = "业务日 2026-09-11 HKT | IF 成交转出 Trade Give-Up | 成交 M6"
    reg = "08:00 IF give-up G1 leg M6:B:1 | A to B, 6 lots. Submit accepted for processing, PENDING."

    # Valid receiver B confirms
    res_b = run_investigation(make_context([hdr, reg, "09:12 GIVE_RECEIPT for G1 — receiver B returned ACCEPTED."]), arm="R-S")
    assert not any(g.kind == "receiving_confirmation" for g in res_b.gaps)

    # All 5 wrong-receiver C formats reject receipt_for_request and keep gap!
    for fmt in ("receiver C", "receiver=C", "receiver:C", "receiver: C", '{"receiver":"C"}'):
        res_c = run_investigation(
            make_context([hdr, reg, f"09:12 GIVE_RECEIPT for G1 — {fmt} returned ACCEPTED."]), arm="R-S"
        )
        assert any(
            lk.relation == "receipt_for_request" and lk.status == "rejected" and lk.reason == "RECEIVER_MISMATCH"
            for lk in res_c.links
        ), f"Failed to reject receiver mismatch for format: {fmt}"
        assert any(g.kind == "receiving_confirmation" for g in res_c.gaps)

    # K7 request ID supported identically to G7
    res_k7 = run_investigation(
        make_context([hdr, "08:00 IF Give-Up K7 registered A to C", "09:12 GIVE_RECEIPT K7 REJECTED"]), arm="R-S"
    )
    assert any(f.subject == "K7" and f.kind == "decision" and f.value == "REJECTED" for f in res_k7.facts)
    assert not any(g.kind == "receiving_confirmation" for g in res_k7.gaps)


def test_business_date_and_expiry_date_coexist_without_confusion():
    lines = [
        "业务日 2026-09-11 HKT | IF 成交转出 Trade Give-Up | series IF expiry 2026-10-29",
        "08:00 G1 leg M6:B:1 | A to B. Submit accepted for processing, PENDING.",
        "09:12 GIVE_RECEIPT G1 receiver B returned ACCEPTED.",
    ]
    ctx = make_context(lines)
    res = run_investigation(ctx, arm="R-S")
    assert all(f.business_date == "2026-09-11" and f.expiry_date == "2026-10-29" for f in res.facts)

    # Proposing expiry date (2026-10-29) as business_date MUST be rejected by verify.py!
    bad = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="bad_date",
                kind="decision",
                object_ids={"request_id": "G1", "receiver": "B"},
                fields=[FieldObservation(name="status", value="ACCEPTED", role="observed")],
                business_date="2026-10-29",
                evidence=[SpanRef(ref="s3", start=0, end=len(lines[2]))],
            )
        ]
    )
    verified = verify_proposals(ctx, deterministic_bundle=ProposalBundle(), model_bundle=bad)
    assert any(d["candidate_id"] == "bad_date" and d["grade"] == "rejected" for d in verified.decisions)


def test_chronological_inversion_receipt_before_request_raises_conflict():
    lines = [
        "业务日 2026-09-11 HKT | IF 成交转出 Trade Give-Up | 成交 M6",
        "08:00 G1 leg M6:B:1 | A to B. Submit accepted for processing, PENDING.",
        "07:12 GIVE_RECEIPT G1 receiver B ACCEPTED",
    ]
    res = run_investigation(make_context(lines), arm="R-S")
    assert res.outcome == "CONFLICT"
    assert any(c.reason == "CHRONOLOGICAL_INVERSION" for c in res.conflicts)
    assert any(f.kind == "decision" and f.status == "local_only" for f in res.facts)


def test_plan_and_negation_cannot_prove_completed_decision_but_plan_kind_allowed():
    lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF。",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        "08:05 Response G1 accepted for processing，状态 PENDING。此时尚未收到对方决定。",
        "09:11 Take-Up request G1，B 选择 ACCEPT。",
        "Plan: B will accept G1 later.",
    ]
    ctx = make_context(lines)
    bad = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="fake_from_ack",
                kind="decision",
                object_ids={"request_id": "G1"},
                fields=[FieldObservation(name="status", value="ACCEPTED", role="observed")],
                evidence=[SpanRef(ref="s3", start=0, end=len(lines[2]))],
            ),
            ProposedEvent(
                event_id="fake_from_takeup",
                kind="decision",
                object_ids={"request_id": "G1", "receiver": "B"},
                fields=[FieldObservation(name="status", value="ACCEPTED", role="observed")],
                evidence=[SpanRef(ref="s4", start=0, end=len(lines[3]))],
            ),
            ProposedEvent(
                event_id="fake_from_plan",
                kind="decision",
                object_ids={"request_id": "G1", "receiver": "B"},
                fields=[FieldObservation(name="status", value="ACCEPTED", role="observed")],
                evidence=[SpanRef(ref="s5", start=0, end=len(lines[4]))],
            ),
            ProposedEvent(
                event_id="valid_plan",
                kind="plan",
                object_ids={"request_id": "G1", "receiver": "B"},
                fields=[FieldObservation(name="status", value="ACCEPTED", role="observed")],
                evidence=[SpanRef(ref="s5", start=0, end=len(lines[4]))],
            ),
        ]
    )
    res = run_investigation(ctx, arm="R-D", proposals=bad)
    grades = {d["candidate_id"]: d["grade"] for d in res.decisions if d.get("stage") == "event" and d.get("origin") == "model"}
    assert grades["fake_from_ack"] == "rejected"
    assert grades["fake_from_takeup"] == "rejected"
    assert grades["fake_from_plan"] == "rejected"
    assert grades["valid_plan"] == "accepted"
    assert any(g.kind == "receiving_confirmation" for g in res.gaps)


# ===========================================================================
# 4. Arm Semantics, Fallback, Pack Rules & Opt-In Service Wiring
# ===========================================================================


def test_arm_semantics_rb_rc_skip_domain_recalc_while_rd0_rd_apply_domain_tools():
    ctx = make_context(worked_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7))
    empty = ProposalBundle()

    # R-B / R-C: base verification ONLY, no domain recalculation discrepancies!
    rb = run_investigation(ctx, arm="R-B", proposals=empty)
    rc = run_investigation(ctx, arm="R-C", proposals=empty)
    assert rb.discrepancies == []
    assert rc.discrepancies == []
    assert rb.facts and rc.facts

    # R-D0 / R-D: full domain_tools on exact same proposals -> +1 discrepancy!
    rd0 = run_investigation(ctx, arm="R-D0", proposals=empty)
    rd = run_investigation(ctx, arm="R-D", proposals=empty)
    assert any(d.field == "lots" and d.difference == "+1" for d in rd0.discrepancies)
    assert any(d.field == "lots" and d.difference == "+1" for d in rd.discrepancies)

    # Provider failure (proposals=None) -> clean fallback=True preserving deterministic facts!
    fb = run_investigation(ctx, arm="R-D", proposals=None)
    assert fb.fallback is True
    assert "model_fallback" in fb.limitations
    assert any(d.field == "lots" and d.difference == "+1" for d in fb.discrepancies)


def test_dynamic_pack_rules_attach_rule_evidence_refs():
    ctx = make_context(worked_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7))
    digest = "a" * 64
    pack_rules = {"give_up_result": ["GU-R03"], "give_up_expectation": ["GU-R04"]}
    res = run_investigation(ctx, arm="R-D", proposals=ProposalBundle(), pack_rules=pack_rules, pack_digest=digest, pack_version="1.0.0")
    business = project_to_business(res, ctx, pack_version="1.0.0", pack_digest=digest)
    report = project_as_api_report(business)
    assert any(f"rule:GU-R03:1.0.0:{digest}" in c.evidence_refs for c in report.facts)


def test_service_wiring_m32r_opt_in_and_m30_default_untouched():
    base = dict(
        project="lab-m32r",
        reader_id="reader",
        instance="local",
        rp_project="rp",
        origin="http://127.0.0.1:23456",
        credential_ref="LAB_READER",
        binding_id="binding-m32r",
    )

    # 1. Default M3.0 config (log_profile="off") unchanged
    m30 = Project(**(base | dict(environment="prod")))
    assert not {"fixture_mode", "domain_digest", "lab_mode", "log_profile", "m32r_arm"} & m30.scope().keys()

    # 2. M3.2-R opt-in config accepted cleanly
    m32r = Project(
        **(
            base
            | dict(
                environment="m32r",
                lab_mode="replay_service",
                log_profile="A",
                m32r_arm="R-E",
                domain_digest="b" * 64,
            )
        )
    )
    assert m32r.scope()["interpretation_version"] == "m32r-v1"
    assert m32r.scope()["m32r_arm"] == "R-E"

    # 3. m32r_arm rejected on non-m32r environments
    with pytest.raises(ValueError):
        Project(**(base | dict(environment="m32", lab_mode="replay_service", log_profile="A", m32r_arm="R-S")))

    # 4. End-to-end attach_m32r + render_saved (including R-E hypothesis projection)
    lines = worked_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7)
    visible = Visible(
        scenario="Give-Up 数量检查",
        coverage="complete",
        fragments=[Fragment(ref=f"s{i}", kind="log", text=t) for i, t in enumerate(lines, start=1)],
    )
    refs = {"scenario": "item:2", **{f"s{i}": f"item:2:page:1:log:{i}" for i in range(1, len(lines) + 1)}}
    row = dict(failed_item_id=2, job="inv-m32r", revision=1, launch_id=10)
    result = dict(report=dict(cutoff="2026-09-11T10:15:00+00:00"))
    source = SimpleNamespace(denied_owners=set())

    def fixed_explainer(context, rd_res, project):
        fid = next(f.fact_id for f in rd_res.facts if f.status == "accepted")
        return ExplanationProposal(
            summary="建议核对修订记录。",
            hypotheses=[
                HypothesisItem(
                    hypothesis_id="h1",
                    summary="结果行 7 手与预期 6 手相差 +1 手，可能发生在第 2 版生成环节。",
                    supporting_fact_ids=[fid],
                    unresolved_assumption="尚缺修订审计明细。",
                    discriminating_check="核对 T17/L 修订历史。",
                )
            ],
        )

    attach_m32r(
        SimpleNamespace(journal=lambda: []),
        m32r,
        row,
        result,
        source,
        visible,
        refs,
        [],
        proposal_provider=lambda ctx, arm, proj: ProposalBundle(),
        explanation_provider=fixed_explainer,
    )
    report = project_as_api_report(result["business"], project_name="lab-m32r")
    assert any("相差 +1" in c.summary for c in report.facts)
    assert len(report.hypotheses) == 1
    assert not any(c.kind == "hypothesis" for c in report.facts)

    # 5. New trace codes accepted cleanly by trace.allowed
    assert "verify_link" in trace.OPERATIONS
    assert "verify_explanation" in trace.OPERATIONS
    assert trace.allowed("arm", "R-E")
    assert trace.allowed("reason", "EXPECTATION_MISMATCH")
    assert trace.allowed("role", "hypothesis")


def test_arbitrary_clearing_series_and_pack_applicability_do_not_hardcode_if():
    """Arbitrary series/products (e.g. FX / SIM-FX) work end-to-end; IF-only pack rules do not falsely attach."""
    lines = [
        "业务日 2026-09-11，FX 合约 SIM-FX，合约到期日 2026-12-18。",
        "08:02 返回 clearing trades\n"
        "trade | leg | rev | account | series | side | lots | price\n"
        "T88   | L   | 1   | A       | SIM-FX | BUY  | 10   | 7.25",
        '08:05 Give-Up request {"request":"G8","trade":"T88","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G8","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G8 结果，返回 1 行，来源 T88/L rev 1，结果 T88/L rev 2。\n"
        "        account B | series SIM-FX | BUY | 12 lots | 7.25 points",
        "10:11 核对 T88/L rev 2，数量应为 10 手，实测 12 手。",
    ]
    ctx = make_context(lines)
    if_only_pack = {
        "applicable_products": ["IF"],
        "give_up_result": ["GU-IF-ONLY"],
        "give_up_expiry": ["GU-EXP-IF"],
    }
    digest = "c" * 64
    res = run_investigation(ctx, arm="R-D", proposals=ProposalBundle(), pack_rules=if_only_pack, pack_digest=digest, pack_version="1.0.0")

    # Observations and +2 lots discrepancy still work cleanly on non-IF product SIM-FX!
    lots_discs = [d for d in res.discrepancies if d.field == "lots"]
    assert len(lots_discs) == 1
    assert lots_discs[0].status == "mismatch"
    assert lots_discs[0].difference == "+2"
    # Out-of-pack IF-only rule MUST NOT attach to SIM-FX!
    assert lots_discs[0].rule_ids == []

    # Contrast: when pack applies to FX / SIM-FX, rule attaches cleanly!
    fx_pack = {"applicable_products": ["FX", "SIM-FX"], "give_up_result": ["GU-FX-01"]}
    res_fx = run_investigation(ctx, arm="R-D", proposals=ProposalBundle(), pack_rules=fx_pack, pack_digest=digest, pack_version="1.0.0")
    assert [d for d in res_fx.discrepancies if d.field == "lots"][0].rule_ids == ["GU-FX-01"]


def test_d04_closing_expiry_cites_expiry_rule_and_never_assertion_rule():
    """D04: Closing query EXPIRED attaches give_up_expiry rule on observed expiry fact."""
    lines = [
        "业务日 2026-09-11 HKT | IF 成交转出 Trade Give-Up | 成交 M6",
        "08:00 G1 leg M6:B:1 | A to B. Submit accepted for processing, PENDING.",
        "15:30 G1 check failed — expected ACCEPTED, actual PENDING.",
        "20:31 收市后 G1 的期末查询结果 EXPIRED。",
    ]
    ctx = make_context(lines)
    digest = "d" * 64
    pack = {"give_up_expiry": ["GU-EXP-03"], "give_up_receipt": ["GU-RCP-02"], "give_up_result": ["GU-RES-04"]}
    res = run_investigation(ctx, arm="R-S", pack_rules=pack, pack_digest=digest, pack_version="1.0.0")

    exp_facts = [f for f in res.facts if f.kind == "expiry" and f.value == "EXPIRED"]
    assert len(exp_facts) == 1
    assert exp_facts[0].role == "observed"
    assert exp_facts[0].rule_ids == ["GU-EXP-03"]
    business = project_to_business(res, ctx, pack_version="1.0.0", pack_digest=digest)
    report = project_as_api_report(business)
    assert any(
        "EXPIRED" in c.summary and f"rule:GU-EXP-03:1.0.0:{digest}" in c.evidence_refs
        for c in report.facts
    )


def test_v01_multipage_19_20_21_40_41_complete_and_deleted_page_controls():
    """V01: Complete multi-page reads (19/20/21/40/41 entries) find facts on page 2/3;
    deleted pages or truncated totalElements surface explicit page-gap limitations."""
    from rp_analyzer_agent.m32r.workflow import build_context_from_service

    for total_entries in (19, 20, 21, 40, 41):
        # Put decisive Give-Up request on page 1 and decisive receipt on the VERY LAST entry (page 1/2/3)!
        raw_lines = [f"08:{i // 60:02d}:{i % 60:02d} filler log entry {i}" for i in range(1, total_entries + 1)]
        raw_lines[0] = "业务日 2026-09-11 HKT | IF 成交转出 Trade Give-Up | 成交 M6"
        raw_lines[1] = "08:00 G1 leg M6:B:1 | A to B. Submit accepted for processing, PENDING."
        raw_lines[-1] = "09:12 GIVE_RECEIPT G1 receiver B returned ACCEPTED."

        frags = [Fragment(ref=f"s{i}", kind="log", text=t) for i, t in enumerate(raw_lines, start=1)]
        refs = {
            "scenario": "item:2",
            **{f"s{i}": f"item:2:page:{(i - 1) // 20 + 1}:log:{i}" for i in range(1, total_entries + 1)},
        }
        journal_entries = []
        for start in range(0, total_entries, 20):
            page = start // 20 + 1
            content = [
                {"id": i, "time": "2026-09-11T09:12:00+08:00"}
                for i in range(start + 1, min(start + 20, total_entries) + 1)
            ]
            journal_entries.append(
                dict(
                    purpose="observe",
                    outcome="ok",
                    operation="logs",
                    target=2,
                    page=page,
                    response=dict(content=content, page=dict(totalElements=total_entries)),
                )
            )
        visible = Visible(scenario="Multi-page check", coverage="complete", fragments=frags)
        ctx_full = build_context_from_service(
            visible, refs, [], attempt_id="2", ledger=SimpleNamespace(journal=lambda: journal_entries)
        )
        assert ctx_full.complete_pages is True
        assert ctx_full.pages_read == list(range(1, (total_entries - 1) // 20 + 2))
        res_full = run_investigation(ctx_full, arm="R-S")
        assert res_full.outcome == "COMPLETE"
        assert not any(g.kind == "receiving_confirmation" for g in res_full.gaps)

    # Deleted page 2 out of 3 pages (41 totalElements, pages 1 & 3 read, page 2 missing!)
    frags_gap = [
        Fragment(ref="s1", kind="log", text="业务日 2026-09-11 HKT | IF 成交转出 Trade Give-Up | 成交 M6"),
        Fragment(ref="s2", kind="log", text="08:00 G1 leg M6:B:1 | A to B. Submit accepted for processing, PENDING."),
        Fragment(ref="s41", kind="log", text="09:12 GIVE_RECEIPT G1 receiver B returned ACCEPTED."),
    ]
    refs_gap = {
        "scenario": "item:2",
        "s1": "item:2:page:1:log:1",
        "s2": "item:2:page:1:log:2",
        "s41": "item:2:page:3:log:41",
    }
    journal_gap = [
        dict(purpose="observe", outcome="ok", operation="logs", target=2, page=1,
             response=dict(content=[{"id": i, "time": "2026-09-11T08:00:00Z"} for i in range(1, 21)], page=dict(totalElements=41))),
        dict(purpose="observe", outcome="ok", operation="logs", target=2, page=3,
             response=dict(content=[{"id": 41, "time": "2026-09-11T09:12:00Z"}], page=dict(totalElements=41))),
    ]
    ctx_gap = build_context_from_service(
        Visible(scenario="Deleted page check", coverage="complete", fragments=frags_gap),
        refs_gap,
        [],
        attempt_id="2",
        ledger=SimpleNamespace(journal=lambda: journal_gap),
    )
    assert ctx_gap.complete_pages is False
    assert "missing_page_2" in ctx_gap.omissions
    assert "incomplete_pages" in ctx_gap.omissions
    res_gap = run_investigation(ctx_gap, arm="R-S")
    assert res_gap.outcome == "PARTIAL"
    assert "missing_page_2" in res_gap.limitations


def test_partial_owner_revocation_withdraws_only_revoked_facts_and_dependent_hypotheses():
    """Revoking owner 3 removes facts and hypotheses citing owner 3 while keeping owner 2's authorized facts/hypotheses."""
    lines = worked_give_up_lines(readback_lots=7, expected_lots=6, actual_lots=7)
    # Assign fragments 1..8 to owner 2, and fragments 9..10 (readback & assertion) to owner 3
    owners = [2] * 8 + [3, 3]
    ctx = make_context(lines, item_ids=owners)
    rd = run_investigation(ctx, arm="R-D", proposals=ProposalBundle())

    owner2_fact = next(f for f in rd.facts if f.status == "accepted" and all(s.ref in {f"s{i}" for i in range(1, 9)} for s in f.evidence))
    owner3_fact = next(f for f in rd.facts if f.status == "accepted" and any(s.ref in {"s9", "s10"} for s in f.evidence))

    exp = ExplanationProposal(
        summary="两条假设分别依赖不同授权主体。",
        hypotheses=[
            HypothesisItem(
                hypothesis_id="h_owner2_only",
                summary="G1 的接收回执已确认 ACCEPTED，可以保留接收事实。",
                supporting_fact_ids=[owner2_fact.fact_id],
                unresolved_assumption="尚需核对后续清算读回。",
                discriminating_check="核对清算结果行。",
            ),
            HypothesisItem(
                hypothesis_id="h_owner3_dep",
                summary="T17/L 第 2 版数量 7 手与预期 6 手相差 +1 手，可能源于修订偏差。",
                supporting_fact_ids=[owner3_fact.fact_id],
                unresolved_assumption="尚缺修订记录。",
                discriminating_check="核对修订历史。",
            ),
        ],
    )
    re_res = run_investigation(ctx, arm="R-E", rd_result=rd, explanation=exp)
    assert len(re_res.hypotheses) == 2

    # Revoke owner 3 ONLY -> h_owner3_dep and owner 3 facts are withdrawn; h_owner2_only and owner 2 facts survive!
    partial = withdraw_denied_owners(re_res, ctx, denied_owners={3})
    assert [h.hypothesis_id for h in partial.hypotheses] == ["h_owner2_only"]
    assert partial.outcome == "PARTIAL"
    assert "comparison_withheld" in partial.limitations
    assert all(all(s.ref not in {"s9", "s10"} for s in f.evidence) for f in partial.facts)
    report = project_as_api_report(project_to_business(re_res, ctx, denied_owners={3}))
    assert len(report.hypotheses) == 1
    assert all(not r.startswith("item:3:") for c in report.facts + report.hypotheses for r in c.evidence_refs)

