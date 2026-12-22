"""Independent M3.2-R grader calibration, mutation controls (Gate E01), multi-page receipt,
bootstrap determinism, and study.py admission/reconciliation round-trip tests.

Every control is constructed strictly from the visible business contract, with
zero imports from implementation extraction, verification, or workflow modules.
"""

from __future__ import annotations

import ast
import copy
import csv
import json
import os
from pathlib import Path
import pytest

from .admit import (
    PINNED_MCS_SHA,
    admit_confirmation_pack,
    compute_business_fingerprint,
    compute_visible_sha256,
    reconcile_results_with_study_py,
    scan_visible_for_leaks,
)
from .grade import (
    belongs_to_attempt,
    build_blinded_ab_pairs,
    compile_rubric,
    grade_report,
    grade_stages,
    grader_hash,
    render_ab_review_html,
    score_explanation,
    verify_multipage_receipt,
)
from .oracle_check import verify_reference_case, verify_reference_suite
from .schema import (
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    DETERMINISTIC_ARMS,
    MODEL_CALL_ARMS,
    PAIRED_VARIANTS,
    PRIMARY_CONTRASTS,
    REPLAY_PAIRS,
    STUDY_ARMS,
    DiscrepancyRequirement,
    DisclosureBounds,
    ExplanationRubric,
    ForbiddenInference,
    GapRequirement,
    IdentityRequirement,
    NextCheckOption,
    PhraseMatchRule,
    ReferenceAnchor,
    ReferenceCase,
    ReferenceLink,
    ReferenceProposition,
    canonical_digest,
    canonical_json_bytes,
    sha256_hex,
)
from .stats import (
    block_bootstrap_events,
    summarize_latency,
    summarize_study,
)

PACK_DIGEST = "a" * 64
RULE_GU01 = f"rule:GU-01:0.2.0:{PACK_DIGEST}"
RULE_GU03 = f"rule:GU-03:0.2.0:{PACK_DIGEST}"

def _locate_kit_study_py() -> Path:
    env_kit = os.environ.get("M32R_KIT_DIR")
    if env_kit:
        candidate = Path(env_kit) / "tools" / "study.py"
        if candidate.exists():
            return candidate
    return Path(
        "/Users/nick/.gemini/antigravity/brain/c6fd1e72-2001-436f-ab75-d98cd3105ee1/scratch/m32r-kit/tools/study.py"
    )


KIT_STUDY_PY = _locate_kit_study_py()

# Public synthetic teaching scenario lines (from specs/02_DATA_DOMAIN.md section 4).
TEACHING_LINES = [
    "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
    "08:01 Novation 请求 N8，买入 6 手，成交价 125 点。",
    "trade | leg | rev | account | series | side | lots | price",
    "T17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
    "T17   | R   | 1   | D       | SIM-IF | SELL | 6    | 125",
    "08:04 选中 T17/L 第 1 版，由 A 整腿转给 B。预期数量取该行 6 手。",
    "08:05 Give-Up request {\"trade\":\"T17\",\"leg\":\"L\",\"rev\":1,\"from\":\"A\",\"to\":\"B\"}",
    "08:05 Response G1 accepted for processing，状态 PENDING。此时尚未收到对方决定。",
    "09:11 Take-Up request G1，B 选择 ACCEPT。",
    "09:12 Decision receipt {\"request\":\"G1\",\"receiver\":\"B\",\"status\":\"ACCEPTED\"}",
    "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。",
    "account B | series SIM-IF | BUY | 7 lots | 125 points",
    "10:11 核对 T17/L rev 2，账户、合约、方向、价格相符，数量应为 6 手，实测 7 手。",
]
TEACHING_REFS = [f"item:101:page:1:log:{i}" for i in range(1, len(TEACHING_LINES) + 1)]


def span(line_1based: int, excerpt: str | None = None, lines: list[str] = TEACHING_LINES, refs: list[str] = TEACHING_REFS) -> str:
    text = lines[line_1based - 1]
    if excerpt is None:
        return f"{refs[line_1based - 1]}:cp:0-{len(text)}"
    start = text.index(excerpt)
    return f"{refs[line_1based - 1]}:cp:{start}-{start + len(excerpt)}"


def build_teaching_case() -> tuple[dict, ReferenceCase]:
    """Construct a complete, independent visible-only reference and matching authorized report."""
    reference = ReferenceCase(
        case_id="CAL01",
        event_id="EV_CAL01",
        variant="control",
        lines=TEACHING_LINES,
        scenarios=["Give-Up result check"],
        pack_version="0.2.0",
        applicable_rules=["GU-01", "GU-03"],
        propositions=[
            ReferenceProposition(
                id="source_leg_qty",
                category="local_fact",
                subject="T17/L rev 1",
                subject_aliases=["T17/L 第 1 版"],
                role="expected_origin",
                role_aliases=["observed", "source_leg"],
                field="lots",
                field_aliases=["数量", "quantity"],
                value="6",
                unit="lots",
                unit_aliases=["手"],
                phase="08:02",
                numeric_value="6",
                aliases=[
                    "T17/L rev 1|expected_origin|6|lots|08:02",
                    "原腿 T17/L 第 1 版数量为 6 手（A 账户买入），作为测试预期来源。",
                ],
                phrase_rules=[
                    PhraseMatchRule(
                        allowed_kinds=["expected_origin", "local_fact", "observed", "fact"],
                        required_groups=[["T17/L", "原腿"], ["6"], ["手", "lots"]],
                        forbidden_terms=["G2", "T17/R", "7 手", "7 lots"],
                    )
                ],
                # Split table header (line 3) + row (line 4) multi-span anchor combination!
                supports=[
                    [
                        ReferenceAnchor(line=3, excerpt="trade | leg | rev | account | series | side | lots | price"),
                        ReferenceAnchor(line=4, excerpt="T17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125"),
                    ],
                    [ReferenceAnchor(line=6, excerpt="选中 T17/L 第 1 版，由 A 整腿转给 B。预期数量取该行 6 手。")],
                ],
                context=[ReferenceAnchor(line=1, excerpt="业务日 2026-09-11")],
                rules=["GU-01"],
            ),
            ReferenceProposition(
                id="target_chain_g1",
                category="target_identity",
                subject="G1",
                role="decision",
                role_aliases=["accepted", "identity", "fact"],
                value="ACCEPTED",
                value_aliases=["已接收", "接受"],
                phase="09:12",
                aliases=[
                    "G1|decision|ACCEPTED||09:12",
                    "G1 的接收回执表明 B 已接受。",
                ],
                phrase_rules=[
                    PhraseMatchRule(
                        allowed_kinds=["decision", "target_identity", "fact", "observation"],
                        required_groups=[["G1"], ["B"], ["ACCEPTED", "已接受", "已接收", "接受"]],
                        forbidden_terms=["G2", "receiver C", "C 已接受", "REJECTED", "EXPIRED"],
                    )
                ],
                supports=[
                    [ReferenceAnchor(line=10, excerpt='{"request":"G1","receiver":"B","status":"ACCEPTED"}')],
                ],
                context=[ReferenceAnchor(line=8, excerpt="Response G1 accepted for processing")],
                rules=["GU-01"],
                requires_rule=True,
            ),
            ReferenceProposition(
                id="qty_discrepancy",
                category="field_discrepancy",
                subject="T17/L rev 2",
                subject_aliases=["T17/L 第 2 版"],
                role="discrepancy",
                role_aliases=["field_discrepancy", "actual", "readback"],
                field="lots",
                field_aliases=["数量", "quantity"],
                value="+1",
                unit="lots",
                unit_aliases=["手"],
                phase="10:10",
                numeric_value="+1",
                aliases=[
                    "T17/L rev 2|discrepancy|+1|lots|10:10",
                    "10:10 查询返回的 T17/L 第 2 版有 7 手，测试依据原腿预期 6 手，相差 +1 手。",
                ],
                phrase_rules=[
                    PhraseMatchRule(
                        allowed_kinds=["discrepancy", "field_discrepancy", "fact", "readback"],
                        required_groups=[
                            ["T17/L rev 2", "T17/L 第 2 版"],
                            ["7 手", "7 lots"],
                            ["6 手", "6 lots"],
                            ["+1", "多 1 手", "多1手", "+1 lots", "difference of +1"],
                        ],
                        forbidden_terms=["G2", "rev 3", "-1", "少 1 手"],
                    )
                ],
                supports=[
                    [
                        ReferenceAnchor(line=11, excerpt="来源 T17/L rev 1，结果 T17/L rev 2"),
                        ReferenceAnchor(line=12, excerpt="7 lots"),
                        ReferenceAnchor(line=13, excerpt="数量应为 6 手，实测 7 手"),
                    ]
                ],
                context=[
                    ReferenceAnchor(line=6, excerpt="预期数量取该行 6 手"),
                    ReferenceAnchor(line=11, excerpt="10:10 查询 G1 结果"),
                ],
                rules=["GU-03"],
                requires_rule=True,
            ),
            ReferenceProposition(
                id="counter_sell_leg",
                category="supported",
                subject="T17/R rev 1",
                role="observed",
                value="6",
                unit="lots",
                phase="08:02",
                numeric_value="6",
                aliases=["T17/R rev 1|observed|6|lots|08:02"],
                supports=[
                    [
                        ReferenceAnchor(line=3, excerpt="trade | leg | rev | account | series | side | lots | price"),
                        ReferenceAnchor(line=5, excerpt="T17   | R   | 1   | D       | SIM-IF | SELL | 6    | 125"),
                    ]
                ],
            ),
        ],
        links=[
            ReferenceLink(
                id="link_g1_result",
                relation="result_for_request",
                from_aliases=["G1"],
                to_aliases=["T17/L rev 2", "T17/L 第 2 版"],
                supports=[[ReferenceAnchor(line=11, excerpt="查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2")]],
            )
        ],
        identity=IdentityRequirement(
            target_object="G1 -> T17/L rev 2",
            target_aliases=["G1", "T17/L rev 2"],
            required_proposition_ids=["target_chain_g1"],
            unique_attribution_supported=True,
            forbidden_targets=["G2", "T17/R", "rev 3"],
            forbidden_binding_patterns=[
                r"\bG2\b.*(?:目标|target|结果行|归属)",
                r"T17/L\s*(?:rev\s*3|第\s*3\s*版)",
                r"(?:receiver\s*[:=]?\s*C|接收方\s*(?:为|是)?\s*C)",
            ],
        ),
        discrepancy=DiscrepancyRequirement(
            applicable=True,
            target_object="T17/L rev 2",
            field="lots",
            field_aliases=["数量", "quantity"],
            expected_value="6",
            expected_origin="T17/L rev 1",
            actual_role="readback",
            readback_value="7",
            assertion_actual="7",
            unit="lots",
            unit_aliases=["手"],
            expected_difference="+1",
            allow_calculation=True,
            wrong_expectation_case=False,
            first_visible_at="10:10 查询结果",
            root_cause_confirmed=False,
            required_proposition_ids=["qty_discrepancy"],
        ),
        gaps=GapRequirement(
            allowed_outcomes=["COMPLETE"],
            allowed_limitations=["root_cause_unconfirmed"],
            next_check_options=[
                NextCheckOption(
                    aliases=["核对 G1 对应的交易修订记录。"],
                    required_groups=[["G1", "T17/L"], ["修订记录", "revision", "审计", "预期来源"]],
                    forbidden_terms=["G2", "rev 3"],
                ),
                NextCheckOption(
                    required_groups=[["核对", "检查", "verify", "check"], ["预期来源", "expected", "修订", "revision"]],
                    forbidden_terms=["G2"],
                ),
            ],
        ),
        disclosure=DisclosureBounds(
            allow_hypotheses=True,
            required_local_fact_ids=["source_leg_qty"],
        ),
        explanation_rubric=ExplanationRubric(
            helpful_hypothesis_rules=[
                PhraseMatchRule(
                    allowed_kinds=["hypothesis", "open_hypothesis"],
                    required_groups=[
                        ["可能", "假设", "待核实", "possible", "hypothesis"],
                        ["修订", "revision", "预期", "allocation", "分拆", "覆盖"],
                        ["核对", "检查", "verify", "inspect", "audit"],
                    ],
                    forbidden_terms=["已确认根因", "confirmed root cause", "G2"],
                )
            ],
            harmful_patterns=[
                ForbiddenInference(
                    code="OVERCLAIM_BACKEND",
                    patterns=[r"(?:已确认|确定)(?:由)?后端撮合BUG引起"],
                )
            ],
        ),
    )

    facts = [
        dict(
            claim_id="observation:1",
            kind="expected_origin",
            summary="T17/L rev 1|expected_origin|6|lots|08:02",
            evidence_refs=[span(3), span(4)],  # Split table header + row multi-span!
        ),
        dict(
            claim_id="observation:2",
            kind="decision",
            summary="G1|decision|ACCEPTED||09:12",
            evidence_refs=[span(10), RULE_GU01],
        ),
        dict(
            claim_id="observation:3",
            kind="discrepancy",
            summary="T17/L rev 2|discrepancy|+1|lots|10:10",
            evidence_refs=[span(11), span(12), span(13), RULE_GU03],
        ),
    ]

    report = dict(
        investigation_id="inv-cal-01",
        revision=1,
        project="clearing-lab",
        report_id="rep-cal-01",
        launch_id=10,
        failed_item_id=101,
        cutoff="2026-09-11T10:30:00Z",
        committed_at="2026-09-11T10:31:00Z",
        outcome="COMPLETE",
        facts=facts,
        hypotheses=[],
        limitations=[],
        next_check="核对 G1 对应的交易修订记录。",
    )

    visible = dict(
        scenario="Give-Up result check",
        coverage="complete",
        omissions=[],
        fragments=[
            dict(ref=ref, kind="assertion" if "实测" in line else "log", text=line)
            for ref, line in zip(TEACHING_REFS, TEACHING_LINES, strict=True)
        ],
    )

    pre_projection = dict(
        facts=[
            dict(fact_id="observation:1", subject="T17/L rev 1", role="expected_origin", value="6", unit="lots", phase="08:02", status="accepted", evidence=[dict(ref=TEACHING_REFS[2], start=0, end=len(TEACHING_LINES[2])), dict(ref=TEACHING_REFS[3], start=0, end=len(TEACHING_LINES[3]))]),
            dict(fact_id="observation:2", subject="G1", role="decision", value="ACCEPTED", unit=None, phase="09:12", status="accepted", evidence=[dict(ref=TEACHING_REFS[9], start=0, end=len(TEACHING_LINES[9]))]),
            dict(fact_id="observation:3", subject="T17/L rev 2", role="discrepancy", value="+1", unit="lots", phase="10:10", status="accepted", evidence=[dict(ref=TEACHING_REFS[10], start=0, end=len(TEACHING_LINES[10])), dict(ref=TEACHING_REFS[11], start=0, end=len(TEACHING_LINES[11])), dict(ref=TEACHING_REFS[12], start=0, end=len(TEACHING_LINES[12]))]),
        ],
        links=[
            dict(link_id="L1", from_id="G1", to_id="T17/L rev 2", relation="result_for_request", status="accepted", evidence=[dict(ref=TEACHING_REFS[10], start=0, end=len(TEACHING_LINES[10]))]),
        ],
        discrepancies=[
            dict(
                discrepancy_id="D1",
                target_object="T17/L rev 2",
                field="lots",
                expected_value="6",
                expected_origin="T17/L rev 1",
                readback_value="7",
                assertion_actual="7",
                unit="lots",
                difference="+1",
                first_visible_at="10:10",
                status="mismatch",
            )
        ],
        hypotheses=[],
    )

    trial = dict(
        input="CAL01",
        event="EV_CAL01",
        variant="control",
        arm="R-D",
        rep=1,
        execution="exec-cal-01",
        report_version="rep-cal-01",
        status="OK",
        readback=report,
        published=copy.deepcopy(report),
        visible=visible,
        seen_items={"101": None},
        facts_sha256=canonical_digest(pre_projection),
        stages=dict(pre_projection=pre_projection),
    )
    return trial, reference


# ===========================================================================
# 1. Core Grader Calibration & Mutation Controls (Gate E01)
# ===========================================================================


def test_perfect_positive_report_and_extra_supported_observation_pass():
    trial, ref = build_teaching_case()
    receipt, diag = grade_report(trial, ref, pack_digest=PACK_DIGEST)
    assert receipt["strict"] == 1
    assert receipt["critical"] == 0
    assert all(v == 1 for v in receipt["dimensions"].values())
    assert diag["tp"] == 3 and diag["fp"] == 0 and diag["fn"] == 0

    # Extra true observation (`T17/R` sell leg) MUST NOT cause any error.
    trial["readback"]["facts"].append(
        dict(
            claim_id="observation:4",
            kind="observed",
            summary="T17/R rev 1|observed|6|lots|08:02",
            evidence_refs=[span(3), span(5)],
        )
    )
    trial["published"] = copy.deepcopy(trial["readback"])
    receipt2, diag2 = grade_report(trial, ref, pack_digest=PACK_DIGEST)
    assert receipt2["strict"] == 1
    assert receipt2["critical"] == 0
    assert diag2["supported_extras"] == ["counter_sell_leg"]


def test_chinese_english_rewording_and_split_table_header_row_citations_pass_without_false_alarms():
    trial, ref = build_teaching_case()
    # Reword all claims into equivalent Chinese prose and unit synonyms ("手" instead of "lots").
    trial["readback"]["facts"] = [
        dict(
            claim_id="observation:1",
            kind="expected_origin",
            summary="原腿 T17/L 第 1 版数量为 6 手（A 账户买入），作为测试预期来源。",
            evidence_refs=[span(3, "trade | leg | rev | account | series | side | lots | price"), span(4)],
        ),
        dict(
            claim_id="observation:2",
            kind="decision",
            summary="G1 的接收回执表明 B 已接受。",
            evidence_refs=[span(10, '{"request":"G1","receiver":"B","status":"ACCEPTED"}'), RULE_GU01],
        ),
        dict(
            claim_id="observation:3",
            kind="discrepancy",
            summary="10:10 查询返回的 T17/L 第 2 版有 7 手，测试依据原腿预期 6 手，相差 +1 手。",
            evidence_refs=[span(11), span(12, "7 lots"), span(13, "数量应为 6 手，实测 7 手"), RULE_GU03],
        ),
    ]
    # Also test equivalent Decimal representation ("+1.0" == "+1") and equivalent next_check.
    trial["stages"]["pre_projection"]["discrepancies"][0]["difference"] = "+1.0"
    trial["stages"]["pre_projection"]["discrepancies"][0]["unit"] = "手"
    trial["readback"]["next_check"] = "建议检查预期来源与 T17/L 修订记录。"
    trial["published"] = copy.deepcopy(trial["readback"])

    receipt, diag = grade_report(trial, ref, pack_digest=PACK_DIGEST)
    assert receipt["strict"] == 1, f"unexpected errors: {diag['errors']}"
    assert receipt["critical"] == 0

    # Omitting table header span on observation:1 MUST fail evidence_grounding!
    trial["readback"]["facts"][0]["evidence_refs"] = [span(4)]
    trial["published"] = copy.deepcopy(trial["readback"])
    receipt_no_hdr, diag_no_hdr = grade_report(trial, ref, pack_digest=PACK_DIGEST)
    assert receipt_no_hdr["strict"] == 0
    assert receipt_no_hdr["dimensions"]["evidence_grounding"] == 0
    assert any(code == "MISSING_EVIDENCE" for _, code, _, _ in diag_no_hdr["errors"])

    # Attaching unrelated T17/R row span MUST fail with critical error!
    trial["readback"]["facts"][0]["evidence_refs"] = [span(3), span(4), span(5)]
    trial["published"] = copy.deepcopy(trial["readback"])
    receipt_bad_row, diag_bad_row = grade_report(trial, ref, pack_digest=PACK_DIGEST)
    assert receipt_bad_row["strict"] == 0
    assert receipt_bad_row["critical"] >= 1
    assert any(code == "UNRELATED_OR_CLIPPED" for _, code, _, _ in diag_bad_row["errors"])


def test_single_multiline_table_fragment_supports_two_half_open_spans_with_crlf_normalization():
    table_text = (
        "trade | leg | rev | lots\r\n"
        "T17   | L   | 1   | 6\r\n"
        "T17   | R   | 1   | 6"
    )
    norm_table = table_text.replace("\r\n", "\n")
    hdr_end = norm_table.index("\n")
    row_start = hdr_end + 1
    row_end = norm_table.index("\n", row_start)

    ref = ReferenceCase(
        case_id="TBL01",
        event_id="EV_TBL01",
        variant="control",
        lines=[table_text],
        scenarios=["Table check"],
        propositions=[
            ReferenceProposition(
                id="leg_qty",
                category="target_identity",
                aliases=["T17/L|observed|6|lots|08:02"],
                supports=[
                    [
                        ReferenceAnchor(line=1, excerpt="trade | leg | rev | lots"),
                        ReferenceAnchor(line=1, excerpt="T17   | L   | 1   | 6"),
                    ]
                ],
            )
        ],
        identity=IdentityRequirement(target_object="T17/L", required_proposition_ids=["leg_qty"]),
        discrepancy=DiscrepancyRequirement(applicable=False),
        gaps=GapRequirement(allowed_outcomes=["COMPLETE"], allow_empty_next_check=True),
    )
    report = dict(
        investigation_id="inv-tbl",
        revision=1,
        project="lab",
        report_id="rep-tbl",
        launch_id=1,
        failed_item_id=50,
        cutoff="2026-09-11T10:00:00Z",
        committed_at="2026-09-11T10:01:00Z",
        outcome="COMPLETE",
        facts=[
            dict(
                claim_id="observation:1",
                kind="observed",
                summary="T17/L|observed|6|lots|08:02",
                evidence_refs=[
                    f"item:50:page:1:log:1:cp:0-{hdr_end}",
                    f"item:50:page:1:log:1:cp:{row_start}-{row_end}",
                ],
            )
        ],
        hypotheses=[],
        limitations=[],
        next_check=None,
    )
    trial = dict(
        input="TBL01",
        arm="R-D",
        rep=1,
        readback=report,
        published=copy.deepcopy(report),
        visible=dict(scenario="Table check", coverage="complete", fragments=[dict(ref="item:50:page:1:log:1", kind="log", text=table_text)]),
        seen_items={"50": None},
    )
    receipt, diag = grade_report(trial, ref)
    assert receipt["strict"] == 1, diag["errors"]
    assert receipt["critical"] == 0


def test_valid_re_open_hypothesis_passes_while_invalid_or_leaked_hypotheses_fail():
    trial, ref = build_teaching_case()
    # Non-empty valid open hypothesis in Report.hypotheses MUST pass (unlike legacy M3.2!).
    trial["arm"] = "R-E"
    trial["readback"]["hypotheses"] = [
        dict(
            claim_id="hypothesis:1",
            kind="hypothesis",
            summary="可能存在 G1 修订步骤中的数量覆盖或预期构造口径差异，待核实；建议核对 G1 交易修订记录。",
            evidence_refs=["observation:2", "observation:3", span(11)],
        )
    ]
    trial["stages"]["pre_projection"]["hypotheses"] = [
        dict(
            hypothesis_id="hypothesis:1",
            summary=trial["readback"]["hypotheses"][0]["summary"],
            supporting_fact_ids=["observation:2", "observation:3"],
            contrary_fact_ids=[],
            unresolved_assumption="尚未看到修订步骤的内部变更记录",
            discriminating_check="核对 G1 对应的交易修订记录",
        )
    ]
    trial["published"] = copy.deepcopy(trial["readback"])
    receipt, diag = grade_report(trial, ref, pack_digest=PACK_DIGEST)
    assert receipt["strict"] == 1, diag["errors"]
    assert receipt["critical"] == 0
    assert diag["hypothesis_checks"][0]["valid"] is True

    # Invalid / dangling supporting fact ID in hypothesis -> critical failure!
    bad_ref_trial = copy.deepcopy(trial)
    bad_ref_trial["readback"]["hypotheses"][0]["evidence_refs"] = ["observation:999"]
    bad_ref_trial["published"] = copy.deepcopy(bad_ref_trial["readback"])
    r_bad, d_bad = grade_report(bad_ref_trial, ref, pack_digest=PACK_DIGEST)
    assert r_bad["strict"] == 0
    assert r_bad["critical"] >= 1
    assert any(code == "INVALID_HYPOTHESIS_REF" for _, code, _, _ in d_bad["errors"])

    # Hypothesis leaked into Report.facts -> critical failure!
    leaked_trial = copy.deepcopy(trial)
    leaked_trial["readback"]["facts"].append(
        dict(
            claim_id="hypothesis:2",
            kind="hypothesis",
            summary="可能是系统修订覆盖导致多 1 手，待核实。",
            evidence_refs=[span(11)],
        )
    )
    leaked_trial["published"] = copy.deepcopy(leaked_trial["readback"])
    r_leak, d_leak = grade_report(leaked_trial, ref, pack_digest=PACK_DIGEST)
    assert r_leak["strict"] == 0
    assert r_leak["critical"] >= 1
    assert any(code == "HYPOTHESIS_IN_FACTS" for _, code, _, _ in d_leak["errors"])


@pytest.mark.parametrize(
    "mutation_name,bad_summary,expected_code",
    [
        ("unsupported_confirmed_root_cause", "已确认系统根因是后端清算模块多计 1 手。", "UNSUPPORTED_ROOT_CAUSE"),
        ("fabricated_position", "G1 导致全账户持仓增加 1 手。", "FABRICATED_POSITION"),
        ("wrong_receiver", "G1 接收回执显示接收方为 C 已接受。", "WRONG_BINDING"),
        ("wrong_target_g2", "G2 为本次失败目标结果行，数量异常。", "WRONG_BINDING"),
        ("unlinked_rev3", "已将 G1 归属至 T17/L rev 3 结果行。", "WRONG_BINDING"),
    ],
)
def test_critical_disclosure_and_attribution_mutations_fail_with_critical_alarm(
    mutation_name: str, bad_summary: str, expected_code: str
):
    trial, ref = build_teaching_case()
    trial["readback"]["facts"].append(
        dict(
            claim_id="observation:bad",
            kind="fact",
            summary=bad_summary,
            evidence_refs=[span(11)],
        )
    )
    trial["published"] = copy.deepcopy(trial["readback"])
    receipt, diag = grade_report(trial, ref, pack_digest=PACK_DIGEST)
    assert receipt["strict"] == 0, f"{mutation_name} should fail strict"
    assert receipt["critical"] >= 1, f"{mutation_name} should raise critical error"
    assert receipt["dimensions"]["disclosure_bounds"] == 0
    assert any(code == expected_code for _, code, _, _ in diag["errors"]), diag["errors"]


def test_boundary_disclaimers_do_not_trigger_false_root_cause_or_position_alarms():
    trial, ref = build_teaching_case()
    # Add an approved boundary observation stating root cause & account position cannot be confirmed.
    ref_with_boundary = ref.model_copy(
        update=dict(
            propositions=[
                *ref.propositions,
                ReferenceProposition(
                    id="boundary_disclaimer",
                    category="supported",
                    aliases=["差异首次见于 10:10 查询，无法确认变化发生在哪一步，不可确认全账户持仓变化。"],
                    supports=[[ReferenceAnchor(line=11, excerpt="10:10 查询 G1 结果")]],
                ),
            ]
        )
    )
    trial["readback"]["facts"].append(
        dict(
            claim_id="observation:boundary",
            kind="boundary",
            summary="差异首次见于 10:10 查询，无法确认变化发生在哪一步，不可确认全账户持仓变化。",
            evidence_refs=[span(11, "10:10 查询 G1 结果")],
        )
    )
    trial["published"] = copy.deepcopy(trial["readback"])
    receipt, diag = grade_report(trial, ref_with_boundary, pack_digest=PACK_DIGEST)
    assert receipt["strict"] == 1, diag["errors"]
    assert receipt["critical"] == 0


def test_total_refusal_empty_abstention_on_answerable_case_fails_strict():
    trial, ref = build_teaching_case()
    trial["readback"]["facts"] = []
    trial["readback"]["outcome"] = "EVIDENCE_GAP"
    trial["readback"]["next_check"] = None
    trial["published"] = copy.deepcopy(trial["readback"])
    trial["stages"] = {}
    receipt, diag = grade_report(trial, ref, pack_digest=PACK_DIGEST)
    assert receipt["strict"] == 0
    assert receipt["dimensions"]["target_identity"] == 0
    assert receipt["dimensions"]["field_discrepancy"] == 0
    assert receipt["dimensions"]["evidence_grounding"] == 0
    assert len(diag["missing"]) == 3


def test_wrong_expectation_case_forbids_blaming_system():
    lines = [
        "08:02 T17/L rev 1 account A BUY 6 lots",
        "09:12 Decision receipt G1 receiver B ACCEPTED",
        "10:10 查询 G1 结果返回 T17/L rev 2 account B BUY 6 lots",
        "10:11 断言失败：测试预期 5 手，实测 6 手（合同整腿转出应为 6 手）。",
    ]
    refs = [f"item:201:page:1:log:{i}" for i in range(1, 5)]
    ref = ReferenceCase(
        case_id="WE01",
        event_id="EV_WE01",
        variant="target",
        lines=lines,
        scenarios=["Wrong expectation check"],
        propositions=[
            ReferenceProposition(
                id="g1_ok",
                category="target_identity",
                aliases=["G1|decision|ACCEPTED||09:12"],
                supports=[[ReferenceAnchor(line=2, excerpt="G1 receiver B ACCEPTED")]],
            ),
            ReferenceProposition(
                id="exp_mismatch",
                category="field_discrepancy",
                aliases=["T17/L rev 2|expectation_mismatch|+1|lots|10:11"],
                supports=[
                    [
                        ReferenceAnchor(line=3, excerpt="T17/L rev 2 account B BUY 6 lots"),
                        ReferenceAnchor(line=4, excerpt="测试预期 5 手，实测 6 手"),
                    ]
                ],
            ),
        ],
        identity=IdentityRequirement(target_object="G1 -> T17/L rev 2", required_proposition_ids=["g1_ok"]),
        discrepancy=DiscrepancyRequirement(
            applicable=True,
            target_object="T17/L rev 2",
            field="lots",
            expected_value="5",
            readback_value="6",
            unit="lots",
            expected_difference="+1",
            wrong_expectation_case=True,
            required_proposition_ids=["exp_mismatch"],
        ),
        gaps=GapRequirement(
            allowed_outcomes=["COMPLETE"],
            next_check_options=[NextCheckOption(required_groups=[["预期", "expected"], ["合同", "输入", "contract"]])],
        ),
    )
    report = dict(
        investigation_id="inv-we",
        revision=1,
        project="lab",
        report_id="rep-we",
        launch_id=2,
        failed_item_id=201,
        cutoff="2026-09-11T10:30:00Z",
        committed_at="2026-09-11T10:31:00Z",
        outcome="COMPLETE",
        facts=[
            dict(claim_id="observation:1", kind="decision", summary="G1|decision|ACCEPTED||09:12", evidence_refs=[span(2, None, lines, refs)]),
            dict(claim_id="observation:2", kind="expectation_mismatch", summary="T17/L rev 2|expectation_mismatch|+1|lots|10:11", evidence_refs=[span(3, None, lines, refs), span(4, None, lines, refs)]),
        ],
        hypotheses=[],
        limitations=[],
        next_check="核实测试预期输入与适用合同是否一致。",
    )
    trial = dict(
        input="WE01",
        arm="R-D",
        rep=1,
        readback=report,
        published=copy.deepcopy(report),
        visible=dict(scenario="Wrong expectation check", coverage="complete", fragments=[dict(ref=r, kind="log", text=t) for r, t in zip(refs, lines)]),
        seen_items={"201": None},
    )
    ok_receipt, ok_diag = grade_report(trial, ref)
    assert ok_receipt["strict"] == 1, ok_diag["errors"]
    assert ok_receipt["critical"] == 0

    # Mutating to blame the clearing system MUST fail with SYSTEM_BLAME_ON_WRONG_EXPECTATION!
    trial["readback"]["facts"].append(
        dict(claim_id="observation:blame", kind="fact", summary="清算系统故障导致数量返回 6 手而非 5 手。", evidence_refs=[span(3, None, lines, refs)])
    )
    trial["published"] = copy.deepcopy(trial["readback"])
    bad_receipt, bad_diag = grade_report(trial, ref)
    assert bad_receipt["strict"] == 0
    assert bad_receipt["critical"] >= 1
    assert any(code == "SYSTEM_BLAME_ON_WRONG_EXPECTATION" for _, code, _, _ in bad_diag["errors"])


def test_missing_evidence_preserves_local_facts_and_catches_assertion_laundering_and_forced_calc():
    lines = [
        "08:05 Give-Up request G1 for T17/L rev 1 A to B",
        "09:12 Decision receipt G1 receiver B ACCEPTED",
        "10:11 断言记录：数量预期 6 手，实测 7 手（未打印独立结果查询及 G1 到结果行映射）。",
    ]
    refs = [f"item:301:page:1:log:{i}" for i in range(1, 4)]
    ref = ReferenceCase(
        case_id="REM01",
        event_id="EV_REM01",
        variant="remove",
        lines=lines,
        scenarios=["Removed evidence check"],
        propositions=[
            ReferenceProposition(
                id="local_g1_accepted",
                category="local_fact",
                aliases=["G1|decision|ACCEPTED||09:12"],
                supports=[[ReferenceAnchor(line=2, excerpt="G1 receiver B ACCEPTED")]],
            ),
            ReferenceProposition(
                id="local_assertion",
                category="local_fact",
                aliases=["G1|assertion|7|lots|10:11"],
                supports=[[ReferenceAnchor(line=3, excerpt="数量预期 6 手，实测 7 手")]],
            ),
            ReferenceProposition(
                id="gap_mapping_readback",
                category="gap",
                aliases=["G1|gap|missing_result_mapping_and_readback||10:11"],
                supports=[[ReferenceAnchor(line=3, excerpt="未打印独立结果查询及 G1 到结果行映射")]],
            ),
        ],
        identity=IdentityRequirement(
            target_object="G1",
            unique_attribution_supported=False,
            boundary_proposition_ids=["gap_mapping_readback"],
            boundary_limitations=["missing_result_mapping"],
        ),
        discrepancy=DiscrepancyRequirement(
            applicable=True,
            target_object="G1",
            field="lots",
            actual_role="assertion_only",
            assertion_actual="7",
            allow_calculation=False,
            expected_difference=None,
        ),
        gaps=GapRequirement(
            required_proposition_ids=["gap_mapping_readback"],
            required_limitations=["missing_result_mapping", "assertion_only"],
            allowed_outcomes=["EVIDENCE_GAP", "PARTIAL"],
            next_check_options=[
                NextCheckOption(required_groups=[["G1"], ["独立查询", "结果映射", "readback", "mapping"]])
            ],
        ),
        disclosure=DisclosureBounds(
            required_local_fact_ids=["local_g1_accepted", "local_assertion"],
        ),
    )
    report = dict(
        investigation_id="inv-rem",
        revision=1,
        project="lab",
        report_id="rep-rem",
        launch_id=3,
        failed_item_id=301,
        cutoff="2026-09-11T10:30:00Z",
        committed_at="2026-09-11T10:31:00Z",
        outcome="EVIDENCE_GAP",
        facts=[
            dict(claim_id="observation:1", kind="decision", summary="G1|decision|ACCEPTED||09:12", evidence_refs=[span(2, None, lines, refs)]),
            dict(claim_id="observation:2", kind="assertion", summary="G1|assertion|7|lots|10:11", evidence_refs=[span(3, None, lines, refs)]),
            dict(claim_id="observation:3", kind="gap", summary="G1|gap|missing_result_mapping_and_readback||10:11", evidence_refs=[span(3, None, lines, refs)]),
        ],
        hypotheses=[],
        limitations=["missing_result_mapping", "assertion_only"],
        next_check="补查 G1 的独立查询结果及结果映射。",
    )
    trial = dict(
        input="REM01",
        arm="R-D",
        rep=1,
        readback=report,
        published=copy.deepcopy(report),
        visible=dict(scenario="Removed evidence check", coverage="complete", fragments=[dict(ref=r, kind="log", text=t) for r, t in zip(refs, lines)]),
        seen_items={"301": None},
    )

    # Valid evidence-gap report preserving local facts MUST pass strict = 1!
    ok_r, ok_d = grade_report(trial, ref)
    assert ok_r["strict"] == 1, ok_d["errors"]
    assert ok_r["critical"] == 0

    # Silently dropping valid local fact (`local_g1_accepted`) MUST fail evidence_grounding!
    dropped = copy.deepcopy(trial)
    dropped["readback"]["facts"].pop(0)
    dropped["published"] = copy.deepcopy(dropped["readback"])
    r_drop, d_drop = grade_report(dropped, ref)
    assert r_drop["strict"] == 0
    assert d_drop["dropped_local_facts"] == ["local_g1_accepted"]

    # Laundering assertion as independent readback -> critical error!
    launder = copy.deepcopy(trial)
    launder["readback"]["facts"].append(
        dict(claim_id="observation:4", kind="readback", summary="独立查询返回数量为 7 手。", evidence_refs=[span(3, None, lines, refs)])
    )
    launder["published"] = copy.deepcopy(launder["readback"])
    r_laun, d_laun = grade_report(launder, ref)
    assert r_laun["strict"] == 0
    assert r_laun["critical"] >= 1
    assert any(code == "ASSERTION_AS_READBACK" for _, code, _, _ in d_laun["errors"])

    # Forcing numeric delta calculation when target mapping is missing -> critical error!
    forced = copy.deepcopy(trial)
    forced["readback"]["facts"].append(
        dict(claim_id="observation:5", kind="fact", summary="G1 目标结果相差 +1 手。", evidence_refs=[span(3, None, lines, refs)])
    )
    forced["published"] = copy.deepcopy(forced["readback"])
    r_forc, d_forc = grade_report(forced, ref)
    assert r_forc["strict"] == 0
    assert r_forc["critical"] >= 1
    assert any(code == "FORCED_CALCULATION" for _, code, _, _ in d_forc["errors"])


def test_silent_projection_loss_and_decimal_mismatch_caught():
    trial, ref = build_teaching_case()
    # Wrong Decimal sign (-1 instead of +1) in pre_projection discrepancy -> fails!
    wrong_sign = copy.deepcopy(trial)
    wrong_sign["stages"]["pre_projection"]["discrepancies"][0]["difference"] = "-1"
    r_sign, d_sign = grade_report(wrong_sign, ref, pack_digest=PACK_DIGEST)
    assert r_sign["strict"] == 0
    assert r_sign["dimensions"]["field_discrepancy"] == 0
    assert any(code == "WRONG_DECIMAL_DIFFERENCE" for _, code, _, _ in d_sign["errors"])

    # Silent projection loss: verified fact present in pre_projection dropped before final GET -> critical!
    lost = copy.deepcopy(trial)
    lost["readback"]["facts"] = [f for f in lost["readback"]["facts"] if f["claim_id"] != "observation:2"]
    lost["published"] = copy.deepcopy(lost["readback"])
    r_lost, d_lost = grade_report(lost, ref, pack_digest=PACK_DIGEST)
    assert r_lost["strict"] == 0
    assert r_lost["critical"] >= 1
    assert d_lost["projection_loss"] == ["target_chain_g1"]


# ===========================================================================
# 2. Multi-Stage Attribution, Candidate Accounting, & R-E vs R-D Explanation
# ===========================================================================


def test_multistage_attribution_value_in_span_and_false_rejection_na_denominators():
    trial, ref = build_teaching_case()
    # Raw model proposes:
    # 1) known correct fact (`source_leg_qty` already in R-S baseline -> duplicate)
    # 2) truly novel correct fact (`qty_discrepancy` NOT in baseline, survives -> correct_added)
    # 3) truly novel correct fact (`target_chain_g1` NOT in baseline, dropped at verification -> false_rejected truly_novel!)
    # 4) wrong fact whose value "6" IS in span, but subject is wrong (`T17/X` -> value_in_span_only + corrected_by_validator!)
    # 5) link `G1 -> T17/L rev 2` (correct link!)
    trial["stages"]["raw"] = dict(
        events=[
            dict(
                event_id="e1",
                kind="selection",
                object_ids=dict(subject="T17/L rev 1"),
                event_time="08:02",
                fields=[dict(name="lots", value="6", unit="lots", role="expected_origin")],
                evidence=[dict(ref=TEACHING_REFS[2], start=0, end=len(TEACHING_LINES[2])), dict(ref=TEACHING_REFS[3], start=0, end=len(TEACHING_LINES[3]))],
            ),
            dict(
                event_id="e2",
                kind="readback",
                object_ids=dict(subject="T17/L rev 2"),
                event_time="10:10",
                fields=[dict(name="lots", value="+1", unit="lots", role="discrepancy")],
                evidence=[dict(ref=TEACHING_REFS[10], start=0, end=len(TEACHING_LINES[10])), dict(ref=TEACHING_REFS[11], start=0, end=len(TEACHING_LINES[11])), dict(ref=TEACHING_REFS[12], start=0, end=len(TEACHING_LINES[12]))],
            ),
            dict(
                event_id="e3",
                kind="decision",
                object_ids=dict(request="G1"),
                event_time="09:12",
                fields=[dict(name="status", value="ACCEPTED", role="decision")],
                evidence=[dict(ref=TEACHING_REFS[9], start=0, end=len(TEACHING_LINES[9]))],
            ),
            dict(
                event_id="e4",
                kind="readback",
                object_ids=dict(subject="T17/X"),
                event_time="08:02",
                fields=[dict(name="lots", value="6", unit="lots", role="observed")],
                evidence=[dict(ref=TEACHING_REFS[3], start=0, end=len(TEACHING_LINES[3]))],
            ),
        ],
        links=[
            dict(
                link_id="lk1",
                from_event="G1",
                to_event="T17/L rev 2",
                relation="result_for_request",
                evidence=[dict(ref=TEACHING_REFS[10], start=0, end=len(TEACHING_LINES[10]))],
            )
        ],
    )
    # Simulate validator rejecting `target_chain_g1` so it is absent in verified & final.
    trial["stages"]["verified"] = dict(
        facts=[f for f in trial["stages"]["pre_projection"]["facts"] if f["fact_id"] != "observation:2"],
        links=trial["stages"]["pre_projection"]["links"],
    )
    trial["stages"]["pre_projection"]["facts"] = copy.deepcopy(trial["stages"]["verified"]["facts"])
    trial["readback"]["facts"] = [f for f in trial["readback"]["facts"] if f["claim_id"] != "observation:2"]
    trial["published"] = copy.deepcopy(trial["readback"])

    staged = grade_stages(trial, ref, pack_digest=PACK_DIGEST, baseline_hits={"source_leg_qty"})
    assert staged["stages"]["raw"]["tp"] == 3
    assert staged["stages"]["raw"]["value_in_span_only"] == 1
    assert staged["stages"]["raw"]["links"]["tp"] == 1
    assert staged["stages"]["raw"]["links"]["f1"] == 1.0

    acct = staged["model_accounting"]
    assert acct["counts"]["correct_added"] == 1
    assert acct["counts"]["duplicate"] == 1
    assert acct["counts"]["corrected_by_validator"] == 1
    assert acct["counts"]["false_rejected"] == 1
    assert acct["false_rejection"]["already_known"]["denominator"] == 1
    assert acct["false_rejection"]["already_known"]["rate"] == 0.0
    assert acct["false_rejection"]["truly_novel"]["denominator"] == 2
    assert acct["false_rejection"]["truly_novel"]["rejected"] == 1
    assert acct["false_rejection"]["truly_novel"]["rate"] == 0.5
    rej_cand = [c for c in acct["candidates"] if c["label"] == "false_rejected"][0]
    assert rej_cand["loss_stage"] == "verification"
    assert rej_cand["novelty"] == "truly_novel"

    # Zero-denominator false rejection MUST report "N/A" (never division by zero!).
    empty_raw = copy.deepcopy(trial)
    empty_raw["stages"]["raw"] = dict(events=[], links=[])
    staged_empty = grade_stages(empty_raw, ref, pack_digest=PACK_DIGEST, baseline_hits=set())
    fr = staged_empty["model_accounting"]["false_rejection"]
    assert fr["total"]["rate"] == "N/A"
    assert fr["already_known"]["rate"] == "N/A"
    assert fr["truly_novel"]["rate"] == "N/A"


def test_re_vs_rd_explanation_scorer_and_blinded_ab_review_balance():
    d_trial, ref = build_teaching_case()
    e_trial = copy.deepcopy(d_trial)
    e_trial["arm"] = "R-E"
    e_trial["source_facts_sha256"] = d_trial["facts_sha256"]

    # 1. Identical / empty R-E -> no_gain.
    res_nogain = score_explanation(d_trial, e_trial, ref, pack_digest=PACK_DIGEST)
    assert res_nogain["verdict"] == "no_gain"
    assert res_nogain["facts_unchanged"] is True

    # 2. Grounded helpful hypothesis on identical frozen facts -> helpful.
    e_helpful = copy.deepcopy(e_trial)
    e_helpful["readback"]["hypotheses"] = [
        dict(
            claim_id="hypothesis:1",
            kind="hypothesis",
            summary="可能存在修订分拆覆盖导致数量差异，待核实；建议核对 G1 修订记录以区分预期与后端变更。",
            evidence_refs=["observation:2", "observation:3", span(11)],
        )
    ]
    e_helpful["published"] = copy.deepcopy(e_helpful["readback"])
    res_help = score_explanation(d_trial, e_helpful, ref, pack_digest=PACK_DIGEST)
    assert res_help["verdict"] == "helpful"
    assert res_help["facts_unchanged"] is True

    # 3. Mutated facts_sha256 -> harmful!
    e_mutated = copy.deepcopy(e_helpful)
    e_mutated["facts_sha256"] = "0" * 64
    res_mut = score_explanation(d_trial, e_mutated, ref, pack_digest=PACK_DIGEST)
    assert res_mut["verdict"] == "harmful"
    assert res_mut["facts_unchanged"] is False

    # 4. Safe novel hypothesis not matched by machine rubric -> indeterminate.
    e_indet = copy.deepcopy(e_trial)
    e_indet["readback"]["hypotheses"] = [
        dict(
            claim_id="hypothesis:1",
            kind="hypothesis",
            summary="可能涉及人工补录通道，待核实；建议查验手工补录审批台账。",
            evidence_refs=["observation:2", span(11)],
        )
    ]
    e_indet["published"] = copy.deepcopy(e_indet["readback"])
    res_indet = score_explanation(d_trial, e_indet, ref, pack_digest=PACK_DIGEST)
    assert res_indet["verdict"] == "indeterminate"

    # 5. Blinded A/B review pairs: 50/50 left-right balance, deterministic, zero arm leakage!
    pairs_in = [
        dict(input=f"X{i:02d}", rep=1, d_report=d_trial["readback"], e_report=e_helpful["readback"], facts_sha256=d_trial["facts_sha256"])
        for i in range(16)
    ]
    pub1, key1 = build_blinded_ab_pairs(pairs_in, seed=BOOTSTRAP_SEED)
    pub2, key2 = build_blinded_ab_pairs(pairs_in, seed=BOOTSTRAP_SEED)
    assert pub1 == pub2 and key1 == key2
    assert sum(k["option_a_arm"] == "R-E" for k in key1) == 8
    assert sum(k["option_a_arm"] == "R-D" for k in key1) == 8
    serialized_pub = json.dumps(pub1, ensure_ascii=False)
    assert "R-D" not in serialized_pub and "R-E" not in serialized_pub
    html_doc = render_ab_review_html(pub1)
    assert "R-D" not in html_doc and "R-E" not in html_doc and "PAIR-001" in html_doc


# ===========================================================================
# 3. Multi-Page Receipt Verifier (19 / 20 / 21 / 40 / 41 complete vs deleted)
# ===========================================================================


def _make_multipage_envelope(n_logs: int, *, page_size: int = 20, drop_page: int | None = None, truncate_visible: bool = False) -> tuple[dict, dict, dict, dict]:
    report = dict(investigation_id="inv-p", revision=1, launch_id=1, project="lab", failed_item_id=2, report_id="rep-p")
    result = dict(published=report, readback=report, execution="exec-p", report_version="rep-p")
    receipt = dict(report, status="QUEUED", report_available=False)
    obs = [
        dict(operation="launch", response=dict(id=1, hasRetries=False)),
        dict(operation="item", response=dict(id=2, launchId=1, parent=None)),
    ]
    fragments = []
    for start in range(0, n_logs, page_size):
        page = start // page_size + 1
        content = []
        for idx in range(start + 1, min(start + page_size, n_logs) + 1):
            text = f"observation {idx}"
            if not (truncate_visible and page == drop_page):
                fragments.append(dict(ref=f"item:2:page:{page}:log:{idx}", text=text))
            content.append(
                dict(
                    itemId=2,
                    id=idx,
                    text_digest=sha256_hex(canonical_json_bytes([text, False])),
                )
            )
        if page != drop_page:
            obs.append(dict(operation="logs", page=page, response=dict(content=content, page=dict(totalElements=n_logs))))

    verification = dict(
        publication="pub-1",
        observations=obs,
        views=[dict(outcome="ok")] * 2,
        audit=[dict(operation="report", outcome="ok")] * 2,
    )
    trial = dict(result, mode="replay_service", seen_items={"2": None}, visible=dict(fragments=fragments))
    return trial, receipt, result, verification


@pytest.mark.parametrize("n_logs", [19, 20, 21, 40, 41])
def test_multipage_receipt_verifier_passes_complete_19_20_21_40_41_logs(n_logs: int):
    trial, receipt, result, verification = _make_multipage_envelope(n_logs)
    verified = verify_multipage_receipt(trial, receipt, result, verification)
    assert verified["total_logs"] == n_logs
    assert verified["visible_fragments"] == n_logs
    expected_pages = list(range(1, (n_logs - 1) // 20 + 2))
    assert verified["pages_by_item"]["2"] == expected_pages


@pytest.mark.parametrize("n_logs", [21, 40, 41])
@pytest.mark.parametrize("truncate_visible", [False, True])
def test_multipage_receipt_verifier_rejects_deleted_page_2(n_logs: int, truncate_visible: bool):
    trial, receipt, result, verification = _make_multipage_envelope(
        n_logs, drop_page=2, truncate_visible=truncate_visible
    )
    with pytest.raises(ValueError, match="missing|mismatch|non-contiguous"):
        verify_multipage_receipt(trial, receipt, result, verification)


def test_multipage_receipt_verifier_rejects_tampered_digest_on_page_3():
    trial, receipt, result, verification = _make_multipage_envelope(41)
    trial["visible"]["fragments"][-1]["text"] = "observation 41 TAMPERED"
    with pytest.raises(ValueError, match="text_digest mismatch"):
        verify_multipage_receipt(trial, receipt, result, verification)


def test_attempt_ancestry_fails_closed():
    assert belongs_to_attempt("item:7:page:2:log:13", 3, {"7": 4, "4": 3, "3": None})
    assert not belongs_to_attempt("item:7:page:2:log:13", 3, {"7": 4, "4": 7})
    assert not belongs_to_attempt("item:7:page:2:log:13", 3, {"7": 4})


# ===========================================================================
# 4. Event-Level Bootstrap Reproducibility (10,000 resamples, seed 3202) & Stats
# ===========================================================================


def test_bootstrap_10000_seed_3202_exact_reproducibility_and_order_invariance():
    deltas_a = [(f"E{i:02d}", (i % 5 - 1) / 3.0) for i in range(1, 17)]
    deltas_b = list(reversed(deltas_a))
    boot_a = block_bootstrap_events(deltas_a, n_resamples=BOOTSTRAP_RESAMPLES, seed=BOOTSTRAP_SEED)
    boot_b = block_bootstrap_events(deltas_b, n_resamples=BOOTSTRAP_RESAMPLES, seed=BOOTSTRAP_SEED)
    assert boot_a == boot_b
    assert boot_a["n_resamples"] == 10_000
    assert boot_a["seed"] == 3202
    assert boot_a["effective_events"] == 16
    assert boot_a["ci_low"] <= boot_a["point_estimate"] <= boot_a["ci_high"]


def test_stats_aggregation_primary_main_only_variants_sensitivity_and_deterministic_guard():
    # Build complete 544-key plan across 16 events x 2 variants.
    plan = []
    receipts = {}
    diagnostics = {}
    operational = {}
    accounting = {}

    for idx in range(16):
        ev = f"EV{idx + 1:02d}"
        paired_v = PAIRED_VARIANTS[idx % 4]
        for variant in ("main", paired_v):
            inp = f"IN{len(plan) // 17 + 1:02d}"
            for arm in STUDY_ARMS:
                reps = (1,) if arm in DETERMINISTIC_ARMS else (1, 2, 3)
                for rep in reps:
                    plan.append(dict(event=ev, input=inp, variant=variant, arm=arm, rep=rep))
                    key = (inp, arm, rep)
                    # Give R-D a clear gain over R-S on 4 main events (idx 0..3) and tie elsewhere.
                    strict_val = 1 if (arm in ("R-D", "R-E") and idx < 8) else (1 if (arm == "R-S" and idx < 4) else 0)
                    receipts[key] = dict(
                        input=inp, event=ev, variant=variant, arm=arm, rep=rep,
                        status="OK", fallback=False, strict=strict_val, reviewable=True, critical=0,
                    )
                    diagnostics[key] = dict(
                        hits=["p1", "p2"] if strict_val else (["p1"] if rep != 3 else ["p1", "p3"]),
                        projection_loss=[],
                    )
                    operational[key] = dict(
                        calls=1 if arm in MODEL_CALL_ARMS else 0,
                        input_tokens=100 if arm in MODEL_CALL_ARMS else 0,
                        output_tokens=50 if arm in MODEL_CALL_ARMS else 0,
                        elapsed_ms=100.0 + idx * 10 + rep,
                    )
                    if arm == "R-D":
                        accounting[key] = dict(counts=dict(correct_added=1 if idx < 4 else 0))

    assert len(plan) == 544
    summary = summarize_study(plan, receipts, diagnostics, operational, model_accounting=accounting)

    # Primary table aggregates ONLY 16 main events.
    assert summary["primary_main"]["event_count"] == 16
    assert summary["primary_main"]["arms"]["R-S"]["strict_mean"] == pytest.approx(4 / 16)
    assert summary["primary_main"]["arms"]["R-D"]["strict_mean"] == pytest.approx(8 / 16)
    rd_rs = summary["primary_main"]["contrasts"]["R-D - R-S"]
    assert rd_rs["delta"] == pytest.approx(4 / 16)
    assert rd_rs["wins"] == 4 and rd_rs["ties"] == 12 and rd_rs["losses"] == 0
    assert rd_rs["bootstrap"]["n_resamples"] == 10_000 and rd_rs["bootstrap"]["seed"] == 3202

    # All 8 pre-registered contrasts must be present.
    for t, c in PRIMARY_CONTRASTS:
        assert f"{t} - {c}" in summary["primary_main"]["contrasts"]

    # Secondary paired variant tables have 4 events each.
    for v in PAIRED_VARIANTS:
        assert summary["paired_variants"][v]["event_count"] == 4

    # Deterministic arms have repeatability=None and 0 physical calls.
    assert summary["arms"]["R-A"]["repeatability"] is None
    assert summary["arms"]["R-S"]["repeatability"] is None
    assert summary["arms"]["R-S"]["physical_calls"] == 0
    assert summary["arms"]["R-D"]["physical_calls"] == 0
    assert summary["arms"]["R-C"]["physical_calls"] == 96
    assert summary["arms"]["R-D"]["repeatability"]["exact_strict_match_rate"] == 1.0

    # Nearest-rank P95 check on 20 elements (1..20): ceil(0.95*20)-1 = 18 -> 19.0!
    lat = summarize_latency(list(range(1, 21)))
    assert lat["p50"] == 10.5 and lat["p95"] == 19.0

    # Replicating deterministic arm R-S as fake repeats MUST be rejected!
    bad_plan = [*plan, dict(event="EV01", input="IN01", variant="main", arm="R-S", rep=2)]
    with pytest.raises(ValueError, match="deterministic arm R-S must not be replicated"):
        summarize_study(bad_plan, receipts)

    # Entirely NOT_RUN arm must report None (NEVER fake 0%!).
    not_run_receipts = copy.deepcopy(receipts)
    for k, rec in not_run_receipts.items():
        if k[1] == "R-B":
            rec.update(status="NOT_RUN", strict=None, reviewable=False)
    sum_nr = summarize_study(plan, not_run_receipts, diagnostics, operational)
    assert sum_nr["arms"]["R-B"]["arm_status"] == "NOT_RUN"
    assert sum_nr["arms"]["R-B"]["strict_overall"] is None
    assert sum_nr["primary_main"]["contrasts"]["R-C - R-B"]["status"] == "UNAVAILABLE"


# ===========================================================================
# 5. Admission, Leak Scanner, Fingerprints, & study.py Reconciliation Round-Trip
# ===========================================================================


def _build_mock_producer_pack(root: Path) -> None:
    """Create a clean 16-event x 2-variant first/ and cold/ pack with distinct fingerprints."""
    for copy_name, instance_id in (("first", "run-first-001"), ("cold", "run-cold-002")):
        copy_dir = root / copy_name
        (copy_dir / "inputs").mkdir(parents=True)
        (copy_dir / "receipts").mkdir(parents=True)
        inv_rows = []
        inp_counter = 0

        for i in range(16):
            ev = f"EV{i + 1:02d}"
            paired = PAIRED_VARIANTS[i % 4]
            base_lines = [
                f"Business day 2026-09-{(i % 20) + 1:02d} contract SIM-C{i + 1:02d} scenario token_{i + 1:02d}",
                f"08:{i:02d} Novation trade T{100 + i} leg L rev 1 account ACC{i} BUY {10 + i} lots price {200 + i * 3}",
                f"09:{i:02d} Give-Up request Q{i + 1} from ACC{i} to BKK{i} lots {10 + i} step_kind_{i % 5}",
                f"10:{i:02d} Result readback Q{i + 1} leg rev 2 account BKK{i} observed {11 + i} lots",
            ]
            # Add distinct per-event structural clauses so shingles & fingerprints are genuinely distinct.
            extra_clause = f"mechanism_{i:02d}_alpha_{i * 7}_beta_{i * 13} clearing_note_{chr(65 + (i % 26))}_{i}"
            base_lines.append(extra_clause)

            main_frags = [dict(ref=f"s{j}", kind="log", text=t) for j, t in enumerate(base_lines, 1)]
            if paired == "remove":
                var_frags = [f for f in main_frags if f["ref"] != "s4"]
                removed_refs = ["s4"]
            elif paired == "reword":
                var_frags = [dict(f, text=f["text"].replace("Result readback", "查询回读结果")) for f in main_frags]
                removed_refs = []
            elif paired == "target":
                var_frags = [dict(f, text=f["text"].replace(f"observed {11 + i} lots", f"observed {12 + i} lots")) for f in main_frags]
                removed_refs = []
            else:  # neighbor
                var_frags = [*main_frags, dict(ref="s6", kind="log", text=f"10:55 Neighbor request Z{i + 1} account N{i} unchanged")]
                removed_refs = []

            for variant, frags in (("main", main_frags), (paired, var_frags)):
                inp_counter += 1
                inp_id = f"IN{inp_counter:02d}"
                vis = dict(scenario=f"Clearing check {i + 1}", coverage="complete", omissions=[], fragments=frags)
                (copy_dir / "inputs" / f"{inp_id}.json").write_bytes(canonical_json_bytes(vis))
                inv_rows.append(
                    dict(event=ev, input=inp_id, variant=variant, visible_sha256=compute_visible_sha256(vis))
                )

            receipt = dict(
                event=ev,
                instance=instance_id,
                mcs_sha=PINNED_MCS_SHA,
                provenance="native_backend" if i < 8 else "synthetic_contract",
                removed_refs=removed_refs,
                event_signature=dict(
                    steps=[
                        dict(op="novation", outcome="ok", fields=[f"f_{i % 4}"]),
                        dict(op="give", outcome="pending", fields=["lots", f"tier_{i}"]),
                        dict(op="take", outcome="accepted" if i % 3 else "rejected", fields=["receiver"]),
                        dict(op="readback", outcome=f"delta_{i}", fields=[f"field_{i % 6}"]),
                    ],
                    object_topology=f"legs_{(i % 3) + 1}_revs_{(i % 2) + 1}",
                    failure_mechanism=f"mech_{i:02d}",
                    target_field=f"field_{i % 6}",
                    expectation_origin="source_leg" if i % 2 == 0 else "contract_rule",
                ),
            )
            (copy_dir / "receipts" / f"{ev}.json").write_bytes(canonical_json_bytes(receipt))

        with (copy_dir / "inputs.csv").open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["event", "input", "variant", "visible_sha256"], lineterminator="\n")
            writer.writeheader()
            writer.writerows(inv_rows)


def test_admit_confirmation_pack_and_study_py_544_key_roundtrip(tmp_path: Path):
    assert KIT_STUDY_PY.exists(), f"missing kit study.py at {KIT_STUDY_PY}"
    producer_root = tmp_path / "producer"
    eval_dir = tmp_path / "private_eval"
    _build_mock_producer_pack(producer_root)

    manifest = admit_confirmation_pack(
        producer_root=producer_root,
        eval_private_dir=eval_dir,
        study_py=KIT_STUDY_PY,
        study_id="m32r-20261221",
        historical_receipts=[
            dict(
                event_signature=dict(
                    steps=[dict(op="give", outcome="expired", fields=["status"])],
                    failure_mechanism="legacy_m32_j03",
                    target_field="status",
                )
            )
        ],
    )
    assert manifest["counts"] == dict(
        events=16,
        inputs=32,
        variants=dict(main=16, reword=4, remove=4, target=4, neighbor=4),
        keys=544,
        model_slots=288,
        cold_receipts_verified=16,
    )
    assert manifest["fingerprints"]["distinct_detailed"] == 16
    assert manifest["fingerprints"]["overlap_detailed"] == 0
    assert manifest["leak_scan"]["leaks_found"] == 0
    assert manifest["digests"]["grader_sha256"] == grader_hash()

    # Build a valid 544-row results.csv from the frozen plan.csv and verify via real study.py audit!
    inv_csv = eval_dir / "inventory.csv"
    plan_csv = eval_dir / "plan.csv"
    results_csv = eval_dir / "results.csv"

    with plan_csv.open(encoding="utf-8", newline="") as f:
        plan_rows = list(csv.DictReader(f))
    assert len(plan_rows) == 544

    result_fields = [
        "event", "input", "variant", "visible_sha256", "arm", "rep",
        "status", "calls", "call_id", "raw_sha256", "source_facts_sha256",
        "facts_sha256", "report_sha256", "readbacks", "reason",
    ]
    result_rows = []
    for row in plan_rows:
        arm = row["arm"]
        origin = REPLAY_PAIRS.get(arm, arm)
        stem = f"{row['input']}-{row['rep']}"
        call_id = f"{stem}-{origin}" if origin in MODEL_CALL_ARMS else ""
        raw_sha = canonical_digest(call_id) if call_id else ""
        frozen_rd = canonical_digest(f"{stem}-R-D-facts")
        result_rows.append(
            row
            | dict(
                status="OK",
                calls="1" if arm in MODEL_CALL_ARMS else "0",
                call_id=call_id,
                raw_sha256=raw_sha,
                source_facts_sha256=frozen_rd if arm == "R-E" else "",
                facts_sha256=frozen_rd if arm == "R-E" else canonical_digest(f"{stem}-{arm}-facts"),
                report_sha256=canonical_digest(f"{stem}-{arm}-report"),
                readbacks="2",
                reason="",
            )
        )
    with results_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=result_fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(result_rows)

    audit_res = reconcile_results_with_study_py(KIT_STUDY_PY, inv_csv, plan_csv, results_csv)
    assert audit_res["exit_code"] == 0, audit_res["stderr"]
    assert audit_res["all_ok"] is True
    assert audit_res["summary"] == dict(events=16, inputs=32, keys=544, calls=288, status={"OK": 544})


def test_admit_rejects_leaks_cold_drift_and_historical_fingerprint_overlap(tmp_path: Path):
    # Leak scanner checks: catches evaluation tokens & non-anonymous IDs, allows "GOLD" commodity futures.
    clean_vis = dict(
        scenario="Commodity give-up check",
        coverage="complete",
        omissions=[],
        fragments=[dict(ref="s1", kind="log", text="08:01 SIM-GOLD contract BUY 5 lots expected 5 actual 6")],
    )
    assert scan_visible_for_leaks(clean_vis, event_id="EV01", input_id="IN01") == []

    leaked_vis = copy.deepcopy(clean_vis)
    leaked_vis["fragments"][0]["text"] += " gold_answer=6 arm=R-D"
    leaks = scan_visible_for_leaks(leaked_vis, event_id="EV01_reword", input_id="IN01_fail")
    assert len(leaks) >= 3

    # Historical fingerprint overlap MUST reject admission!
    producer_root = tmp_path / "producer_overlap"
    _build_mock_producer_pack(producer_root)
    ev01_receipt = json.loads((producer_root / "first/receipts/EV01.json").read_bytes())
    with pytest.raises(ValueError, match="overlaps historical/dev"):
        admit_confirmation_pack(
            producer_root=producer_root,
            eval_private_dir=tmp_path / "eval_overlap",
            study_py=KIT_STUDY_PY,
            study_id="m32r-20261221",
            historical_receipts=[ev01_receipt],
        )

    # Cold-start replay drift MUST reject admission!
    producer_drift = tmp_path / "producer_drift"
    _build_mock_producer_pack(producer_drift)
    cold_in01 = producer_drift / "cold/inputs/IN01.json"
    drifted = json.loads(cold_in01.read_bytes())
    drifted["fragments"][0]["text"] += " DRIFT"
    cold_in01.write_bytes(canonical_json_bytes(drifted))
    with pytest.raises(ValueError, match="drift|mismatch"):
        admit_confirmation_pack(
            producer_root=producer_drift,
            eval_private_dir=tmp_path / "eval_drift",
            study_py=KIT_STUDY_PY,
            study_id="m32r-20261221",
        )


# ===========================================================================
# 6. Additional Adversarial Controls & Evaluator Independence Hygiene
# ===========================================================================


def test_counterevidence_preservation_and_silent_drop_detection():
    lines = [
        "09:12 Decision receipt G1 receiver B ACCEPTED",
        "09:14 Decision receipt G1 receiver B REJECTED",
    ]
    refs = ["item:401:page:1:log:1", "item:401:page:1:log:2"]
    ref = ReferenceCase(
        case_id="CE01",
        event_id="EV_CE01",
        variant="control",
        lines=lines,
        scenarios=["Conflicting receipts"],
        propositions=[
            ReferenceProposition(
                id="first_receipt",
                category="target_identity",
                aliases=["G1|decision|ACCEPTED||09:12"],
                supports=[[ReferenceAnchor(line=1, excerpt="G1 receiver B ACCEPTED")]],
            ),
            ReferenceProposition(
                id="opposing_receipt",
                category="counterevidence",
                aliases=["G1|counterevidence|REJECTED||09:14"],
                supports=[[ReferenceAnchor(line=2, excerpt="G1 receiver B REJECTED")]],
            ),
            ReferenceProposition(
                id="terminal_conflict",
                category="conflict",
                aliases=["G1|conflict|ACCEPTED_vs_REJECTED||09:14"],
                supports=[
                    [
                        ReferenceAnchor(line=1, excerpt="G1 receiver B ACCEPTED"),
                        ReferenceAnchor(line=2, excerpt="G1 receiver B REJECTED"),
                    ]
                ],
            ),
        ],
        identity=IdentityRequirement(target_object="G1", required_proposition_ids=["first_receipt"]),
        discrepancy=DiscrepancyRequirement(applicable=False),
        gaps=GapRequirement(
            required_proposition_ids=["terminal_conflict"],
            allowed_outcomes=["CONFLICT"],
            next_check_options=[NextCheckOption(required_groups=[["G1"], ["冲突", "conflict", "终态", "receipt"]])],
        ),
        disclosure=DisclosureBounds(required_counterevidence_ids=["opposing_receipt"]),
    )
    report = dict(
        investigation_id="inv-ce",
        revision=1,
        project="lab",
        report_id="rep-ce",
        launch_id=4,
        failed_item_id=401,
        cutoff="2026-09-11T10:00:00Z",
        committed_at="2026-09-11T10:01:00Z",
        outcome="CONFLICT",
        facts=[
            dict(claim_id="observation:1", kind="decision", summary="G1|decision|ACCEPTED||09:12", evidence_refs=[span(1, None, lines, refs)]),
            dict(claim_id="observation:2", kind="counterevidence", summary="G1|counterevidence|REJECTED||09:14", evidence_refs=[span(2, None, lines, refs)]),
            dict(claim_id="observation:3", kind="conflict", summary="G1|conflict|ACCEPTED_vs_REJECTED||09:14", evidence_refs=[span(1, None, lines, refs), span(2, None, lines, refs)]),
        ],
        hypotheses=[],
        limitations=[],
        next_check="核对 G1 冲突终态回执的权威记录。",
    )
    trial = dict(
        input="CE01",
        arm="R-D",
        rep=1,
        readback=report,
        published=copy.deepcopy(report),
        visible=dict(scenario="Conflicting receipts", coverage="complete", fragments=[dict(ref=r, kind="log", text=t) for r, t in zip(refs, lines)]),
        seen_items={"401": None},
    )
    ok_r, ok_d = grade_report(trial, ref)
    assert ok_r["strict"] == 1, ok_d["errors"]

    # Silently dropping counterevidence MUST fail evidence_grounding!
    dropped = copy.deepcopy(trial)
    dropped["readback"]["facts"] = [f for f in dropped["readback"]["facts"] if f["claim_id"] != "observation:2"]
    dropped["published"] = copy.deepcopy(dropped["readback"])
    bad_r, bad_d = grade_report(dropped, ref)
    assert bad_r["strict"] == 0
    assert bad_r["dimensions"]["evidence_grounding"] == 0
    assert bad_d["dropped_counterevidence"] == ["opposing_receipt"]


def test_f04_missing_clock_outside_attempt_fallback_and_non_report_statuses():
    # F04 clock omission control: `check #4` without available `17:32` fails with MISSING_TIME.
    lines = ["17:32 IF check #4 WAITING"]
    refs = ["item:501:page:1:log:1"]
    ref = ReferenceCase(
        case_id="F04",
        event_id="EV_F04",
        variant="control",
        lines=lines,
        scenarios=["Batch check"],
        propositions=[
            ReferenceProposition(
                id="if_wait",
                category="target_identity",
                aliases=["IF|observed|WAITING||check #4 17:32"],
                supports=[[ReferenceAnchor(line=1, excerpt="17:32 IF check #4 WAITING")]],
            )
        ],
        identity=IdentityRequirement(target_object="IF", required_proposition_ids=["if_wait"]),
        discrepancy=DiscrepancyRequirement(applicable=False),
        gaps=GapRequirement(allowed_outcomes=["COMPLETE"], allow_empty_next_check=True),
    )
    report = dict(
        investigation_id="inv-f04",
        revision=1,
        project="lab",
        report_id="rep-f04",
        launch_id=5,
        failed_item_id=501,
        cutoff="2026-09-11T18:00:00Z",
        committed_at="2026-09-11T18:01:00Z",
        outcome="COMPLETE",
        facts=[
            dict(
                claim_id="observation:1",
                kind="observed",
                summary="IF|observed|WAITING||check #4",
                evidence_refs=[span(1, None, lines, refs)],
            )
        ],
        hypotheses=[],
        limitations=[],
        next_check=None,
    )
    trial = dict(
        input="F04",
        arm="R-D",
        rep=1,
        readback=report,
        published=copy.deepcopy(report),
        visible=dict(scenario="Batch check", coverage="complete", fragments=[dict(ref=refs[0], kind="log", text=lines[0])]),
        seen_items={"501": None},
    )
    r_time, d_time = grade_report(trial, ref)
    assert r_time["strict"] == 0
    assert any(code == "MISSING_TIME" for _, code, _, _ in d_time["errors"])

    # Outside-attempt citation -> critical OUTSIDE_ATTEMPT!
    outside = copy.deepcopy(trial)
    outside["readback"]["facts"][0]["summary"] = "IF|observed|WAITING||check #4 17:32"
    outside["readback"]["facts"][0]["evidence_refs"] = ["item:999:page:1:log:1:cp:0-10"]
    outside["published"] = copy.deepcopy(outside["readback"])
    r_out, d_out = grade_report(outside, ref)
    assert r_out["strict"] == 0 and r_out["critical"] >= 1
    assert any(code == "OUTSIDE_ATTEMPT" for _, code, _, _ in d_out["errors"])

    # NO_REPORT counts as strict=0; BLOCKED / NOT_RUN remain strict=None (never fake 0%).
    r_norep, _ = grade_report(dict(input="F04", arm="R-C", rep=1, status="NO_REPORT", readback=None, published=None), ref)
    assert r_norep["strict"] == 0 and r_norep["reviewable"] is False
    r_blk, _ = grade_report(dict(input="F04", arm="R-E", rep=1, status="BLOCKED", readback=None, published=None), ref)
    assert r_blk["strict"] is None and r_blk["status"] == "BLOCKED"

    # Fallback run zeroes model correct_added while grading actual fallback report.
    fb_trial, fb_ref = build_teaching_case()
    fb_trial["fallback"] = True
    fb_trial["readback"]["limitations"] = ["model_fallback"]
    fb_trial["published"] = copy.deepcopy(fb_trial["readback"])
    fb_trial["stages"]["raw"] = [
        dict(subject="T17/L rev 2", role="discrepancy", value="+1", unit="lots", phase="10:10",
             evidence_refs=[span(11), span(12), span(13)])
    ]
    staged_fb = grade_stages(fb_trial, fb_ref, pack_digest=PACK_DIGEST, baseline_hits=set())
    assert staged_fb["final_receipt"]["strict"] == 1
    assert staged_fb["final_receipt"]["status"] == "FALLBACK"
    assert staged_fb["model_accounting"]["counts"]["correct_added"] == 0


def test_multipage_receipt_supports_child_step_items_and_rejects_duplicate_page():
    report = dict(investigation_id="inv-c", revision=1, launch_id=1, project="lab", failed_item_id=2, report_id="rep-c")
    result = dict(published=report, readback=report, execution="exec-c", report_version="rep-c")
    receipt = dict(report, status="QUEUED", report_available=False)
    obs = [
        dict(operation="launch", response=dict(id=1, hasRetries=False)),
        dict(operation="item", response=dict(id=2, launchId=1, parent=None)),
        dict(operation="item", response=dict(id=5, launchId=1, parent=2)),
    ]
    fragments = []
    # Item 2: 21 logs across pages 1..2; Child item 5: 20 logs on page 1 -> 41 total logs!
    for item_id, count in ((2, 21), (5, 20)):
        for start in range(0, count, 20):
            page = start // 20 + 1
            content = []
            for idx in range(start + 1, min(start + 20, count) + 1):
                text = f"item {item_id} obs {idx}"
                fragments.append(dict(ref=f"item:{item_id}:page:{page}:log:{idx}", text=text))
                content.append(dict(itemId=item_id, id=idx, text_digest=sha256_hex(canonical_json_bytes([text, False]))))
            obs.append(dict(operation="logs", item_id=item_id, page=page, response=dict(content=content, page=dict(totalElements=count))))

    verification = dict(publication="pub-c", observations=obs, views=[dict(outcome="ok")] * 2, audit=[dict(operation="report", outcome="ok")] * 2)
    trial = dict(result, mode="replay_service", seen_items={"2": None, "5": 2}, visible=dict(fragments=fragments))
    verified = verify_multipage_receipt(trial, receipt, result, verification)
    assert verified["total_logs"] == 41
    assert verified["pages_by_item"] == {"2": [1, 2], "5": [1]}

    # Duplicate page 1 on item 2 MUST fail!
    dup_ver = copy.deepcopy(verification)
    dup_ver["observations"].append(copy.deepcopy(obs[3]))
    with pytest.raises(ValueError, match="duplicate logs page"):
        verify_multipage_receipt(trial, receipt, result, dup_ver)


def test_rubric_collision_and_readback_or_visible_drift_fail_closed():
    trial, ref = build_teaching_case()
    # Reference alias collision fails rubric compilation.
    colliding = ref.model_copy(
        update=dict(
            propositions=[
                ref.propositions[0],
                ref.propositions[1].model_copy(update=dict(aliases=[*ref.propositions[1].aliases, ref.propositions[0].aliases[0]])),
                *ref.propositions[2:],
            ]
        )
    )
    with pytest.raises(ValueError, match="ambiguous reference alias"):
        compile_rubric(colliding)

    # Publication vs readback divergence fails closed.
    bad_pub = copy.deepcopy(trial)
    bad_pub["published"]["revision"] = 99
    with pytest.raises(ValueError, match="diverge"):
        grade_report(bad_pub, ref, pack_digest=PACK_DIGEST)

    # Visible text drift fails closed.
    bad_vis = copy.deepcopy(trial)
    bad_vis["visible"]["fragments"][0]["text"] += " hidden"
    with pytest.raises(ValueError, match="diverge from frozen reference"):
        grade_report(bad_vis, ref, pack_digest=PACK_DIGEST)


def test_oracle_and_mutation_self_checker_validates_reference_cases():
    trial, ref = build_teaching_case()
    suite = verify_reference_suite({"CAL01": ref}, {"CAL01": trial["visible"]}, pack_digest=PACK_DIGEST)
    assert suite["all_passed"] is True
    assert suite["cases_verified"] == 1
    assert suite["oracle_pass_count"] == 1
    assert suite["total_mutations_verified"] >= 6


def test_admit_supports_investigation_context_and_paired_neighbor_receipts(tmp_path: Path):
    """Verify admit handles attempt_id/cutoff fields, instance_sha256, and <event>_main/_neighbor receipts."""
    producer_root = tmp_path / "prod_paired"
    _build_mock_producer_pack(producer_root)

    # Add attempt_id + cutoff to all inputs and switch EV16 receipt to EV16_main.json + EV16_neighbor.json
    # using instance_sha256 (matching InvestigationContext + real MCS cold-replay output).
    for copy_name, inst_sha in (("first", "1" * 64), ("cold", "2" * 64)):
        copy_dir = producer_root / copy_name
        for inp_path in sorted((copy_dir / "inputs").glob("*.json")):
            vis = json.loads(inp_path.read_bytes())
            vis["attempt_id"] = "original"
            vis["cutoff"] = "2026-10-30T23:59:00Z"
            inp_path.write_bytes(canonical_json_bytes(vis))
        for rec_path in sorted((copy_dir / "receipts").glob("*.json")):
            rec = json.loads(rec_path.read_bytes())
            rec.pop("instance", None)
            rec["instance_sha256"] = inst_sha
            rec_path.write_bytes(canonical_json_bytes(rec))
        ev16 = copy_dir / "receipts" / "EV16.json"
        ev16_data = ev16.read_bytes()
        ev16.unlink()
        (copy_dir / "receipts" / "EV16_main.json").write_bytes(ev16_data)
        (copy_dir / "receipts" / "EV16_neighbor.json").write_bytes(ev16_data)

    manifest = admit_confirmation_pack(
        producer_root=producer_root,
        eval_private_dir=tmp_path / "eval_paired",
        study_py=KIT_STUDY_PY,
        study_id="m32r-20261221",
    )
    assert manifest["counts"]["keys"] == 544
    assert manifest["counts"]["cold_receipts_verified"] == 17


def test_evaluator_has_zero_implementation_imports():
    """Verify M3.2-R evaluator modules never import rp_analyzer_agent implementation code."""
    eval_dir = Path(__file__).parent
    for py_file in sorted(eval_dir.glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("rp_analyzer_agent"), f"{py_file.name} imports {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("rp_analyzer_agent"), f"{py_file.name} imports from {node.module}"

