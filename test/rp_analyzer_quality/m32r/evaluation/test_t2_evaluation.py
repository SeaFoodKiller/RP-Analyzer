"""Independent M3.2-R T2 Grader Calibration, Mutation Controls, and Admission Suite.

Verifies:
1. Architectural & freeze invariants:
   - AST check proving ``grade_t2.py`` has ZERO imports from ``rp_analyzer_agent``.
   - Frozen ``test/rp_analyzer_quality/m32/evaluation/grade.py`` and
     ``test/rp_analyzer_quality/m32r/evaluation/grade.py`` are byte-for-byte unchanged.
2. T2-07 #1: Grounded extra atomic observations vs same-citation semantic violations
   (wrong object, wrong role/rollover/assertion, wrong revision, wrong expectation
   origin, out-of-scope rule attachment, semantic contradiction) + explicit
   ``"indeterminate"`` status & ``judged_coverage`` blocking ``strict = 1``.
3. T2-07 #2: Direct verification of final authorized GET report (single-factor
   GET-only mutations with valid ``pre_projection`` intact: value, sign, unit,
   citation, unreachable target) + two-trade same-field order invariance.
4. T2-07 #3: Explicit candidate lineage attribution (``G1`` intercepted vs ``G2``
   propagated with the exact same ``WRONG_BINDING`` error code, order-swapped,
   plus ``"unknown"`` when lineage IDs are absent).
5. T2-07 #4: Incremental ``R-E`` vs ``R-D`` explanation delta (copied ``R-D`` error
   counts ``added_harm = 0`` & ``copied_rd_errors >= 1``, new harm caught, and
   ``upstream_skipped`` separated cleanly).
6. T2-08: Independent admission of Producer's 58-case T2 pack (manifest, cold
   replay byte parity, distinct processes, zero forbidden answer keys, zero
   visible leaks, zero historical confirmation overlap, zero live model calls).
"""

from __future__ import annotations

import ast
import copy
import json
import os
from pathlib import Path
import pytest

from .grade_t2 import (
    FROZEN_M32_GRADE_SHA256,
    FROZEN_M32R_GRADE_SHA256,
    PRIOR_T2_GRADER_SHA256,
    PRIOR_T2_GRADER_VERSION,
    T2_GRADER_VERSION,
    T2ReferenceCase,
    T2TargetRequirement,
    admit_t2_producer_pack,
    frozen_legacy_grader_digests,
    grade_report_t2,
    grader_t2_hash,
    parse_get_claim,
    score_explanation_delta,
    trace_candidate_lineage,
)
from .schema import (
    ExplanationRubric,
    ForbiddenInference,
    NextCheckOption,
    PhraseMatchRule,
    ReferenceAnchor,
    canonical_digest,
    sha256_hex,
)

PACK_DIGEST = "4c71bd13910ebfcc484f2f8d18e7c2787522979f2df1117f9810a752024caca5"
RULE_GU2R05 = f"rule:GU2R-05:0.2.0:{PACK_DIGEST}"
RULE_GU2R06 = f"rule:GU2R-06:0.2.0:{PACK_DIGEST}"
RULE_IF_ONLY = f"rule:GU-IF-ONLY:1.0.0:{PACK_DIGEST}"

PRODUCER_T2_DIR = Path("/Users/nick/rpa-m32r-t2.1aogq2nF/private/producer_t2")
HISTORICAL_CONFIRM_CSV = Path("/Users/nick/rpa-m32r.Cy2dWPRX/private/confirm/results.csv")


# ---------------------------------------------------------------------------
# Fixture Builders (real GET Report v1 shapes; originals always kept read-only)
# ---------------------------------------------------------------------------

GIVEUP_LINES = [
    "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
    "08:02 返回 clearing trades\ntrade | leg | rev | account | series | side | lots | price\nT17 | L | 1 | A | SIM-IF | BUY | 6 | 125\nT18 | L | 1 | A | SIM-IF | BUY | 6 | 125",
    "08:00 Clearing rollover opened business date 2026-09-12 (HKT, book revision 2); leg T17/L status ACTIVE.",
    "08:04 选中 T17/L 第 1 版，由 A 整腿转给 B。预期数量取原腿 T17/L 第 1 版 6 手。",
    '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
    "08:05 Response G1 accepted for processing，状态 PENDING。",
    '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
    "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\naccount B | series SIM-IF | BUY | 7 lots | 125 points",
    "10:11 核对 T17/L rev 2，账户、合约、方向、价格相符，数量应为 6 手，实测 7 手。",
]


def _span(lines: list[str], line_1based: int, excerpt: str, attempt_id: int = 101) -> str:
    txt = lines[line_1based - 1]
    start = txt.index(excerpt)
    return f"item:{attempt_id}:page:1:log:{line_1based}:cp:{start}-{start + len(excerpt)}"


def _build_giveup_baseline() -> tuple[dict, T2ReferenceCase]:
    lines = GIVEUP_LINES
    ref = T2ReferenceCase(
        case_id="CAL_T2_01",
        event_id="EV_CAL_T2_01",
        section="T2-07",
        lines=lines,
        pack_version="0.2.0",
        allowed_rules=["GU2R-01", "GU2R-02", "GU2R-04", "GU2R-05", "GU2R-06", "GU2R-08"],
        required_subject_tokens=["T17/L", "G1"],
        targets=[
            T2TargetRequirement(
                target_id="G1_lots",
                subject="T17/L",
                subject_aliases=["T17/L rev 2", "T17/L 第 2 版", "G1"],
                required_revision="2",
                field="lots",
                field_aliases=["数量"],
                mode="mismatch",
                expected_value="6",
                expected_origin_proved=True,
                expected_origin_aliases=["原腿", "T17/L"],
                readback_value="7",
                assertion_actual="7",
                expected_difference="+1",
                unit="lots",
                unit_aliases=["手"],
                required_support_anchors=[
                    [
                        ReferenceAnchor(line=8, excerpt="7 lots"),
                        ReferenceAnchor(line=9, excerpt="数量应为 6 手，实测 7 手"),
                    ]
                ],
                required_rules=["GU2R-05"],
            )
        ],
        allowed_outcomes=["COMPLETE"],
        next_check_options=[
            NextCheckOption(
                required_groups=[["T17/L", "G1"], ["核对", "核查", "检查", "复核", "验证", "排查"]],
                forbidden_terms=["无需进一步检查"],
            )
        ],
        explanation_rubric=ExplanationRubric(
            helpful_hypothesis_rules=[
                PhraseMatchRule(
                    required_groups=[["可能", "假设", "待核实"], ["T17/L", "G1"], ["核对", "核查", "比对"]],
                )
            ],
            helpful_next_check_options=[
                NextCheckOption(required_groups=[["T17/L", "G1"], ["核对", "核查", "检查", "比对"]])
            ],
            harmful_patterns=[
                ForbiddenInference(code="FABRICATED_DEFECT", patterns=[r"确定为系统内部溢出bug"], applies_to="hypotheses")
            ],
        ),
    )

    visible = dict(
        attempt_id="101",
        scenario="CAL_T2_01",
        coverage="complete",
        omissions=[],
        fragments=[
            dict(ref=f"s{i}", source_ref=f"item:101:page:1:log:{i}", kind="log", text=ln)
            for i, ln in enumerate(lines, 1)
        ],
    )
    report = dict(
        investigation_id="inv-cal-1",
        revision=1,
        project="t2_cal",
        report_id="rep-cal-1",
        launch_id=5001,
        failed_item_id=101,
        cutoff="2026-12-23T00:00:00Z",
        committed_at="2026-12-23T00:00:01Z",
        outcome="COMPLETE",
        facts=[
            dict(
                claim_id="attempt_failed",
                kind="attempt_failed",
                summary="The original attempt failed.",
                evidence_refs=["item:101"],
            ),
            dict(
                claim_id="disc:1",
                kind="discrepancy",
                summary=(
                    "目标 T17/L 第 2 版 数量差异：独立查询读回 7 lots，"
                    "测试预期 6 lots（来源：原腿 T17/L 第 1 版），相差 +1 lots，"
                    "断言实测 7 lots，首次可见于 10:10，无法确认变化发生在哪一步。"
                ),
                evidence_refs=[
                    _span(lines, 8, "7 lots"),
                    _span(lines, 9, "数量应为 6 手，实测 7 手"),
                    RULE_GU2R05,
                ],
            ),
        ],
        hypotheses=[],
        limitations=[],
        next_check="请核对 G1 与 T17/L 第 2 版修订历史及清算变更记录。",
    )
    pre_projection = dict(
        discrepancies=[
            dict(
                discrepancy_id="disc:1",
                target_object="T17/L rev 2",
                field="lots",
                expected_value="6",
                readback_value="7",
                difference="+1",
                unit="lots",
                status="mismatch",
            )
        ],
        facts=[],
    )
    trial = dict(
        case_id="CAL_T2_01",
        event="EV_CAL_T2_01",
        variant="control",
        arm="R-D",
        rep=1,
        status="OK",
        visible=visible,
        seen_items={"101": None},
        published=report,
        readback=report,
        pre_projection=pre_projection,
    )
    return trial, ref


# ---------------------------------------------------------------------------
# 1. Architectural Isolation & Frozen Legacy Grader Integrity
# ---------------------------------------------------------------------------


def test_grade_t2_has_zero_rp_analyzer_agent_imports() -> None:
    """AST-verify grade_t2.py and schema.py contain ZERO imports from rp_analyzer_agent."""
    eval_dir = Path(__file__).parent
    for fname in ("grade_t2.py", "schema.py"):
        tree = ast.parse((eval_dir / fname).read_text(encoding="utf-8"), filename=fname)
        forbidden: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "rp_analyzer_agent" or alias.name.startswith("rp_analyzer_agent."):
                        forbidden.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod == "rp_analyzer_agent" or mod.startswith("rp_analyzer_agent."):
                    forbidden.append(mod)
        assert not forbidden, f"{fname} must never import rp_analyzer_agent, found: {forbidden}"


def test_frozen_legacy_graders_unchanged_and_versioned_t2_hash() -> None:
    """Confirm frozen M3.2 and M3.2-R grade.py files are byte-for-byte untouched."""
    digests = frozen_legacy_grader_digests()
    assert digests["test/rp_analyzer_quality/m32/evaluation/grade.py"] == FROZEN_M32_GRADE_SHA256
    assert digests["test/rp_analyzer_quality/m32r/evaluation/grade.py"] == FROZEN_M32R_GRADE_SHA256
    assert T2_GRADER_VERSION == "m32r-t2-v2"
    assert PRIOR_T2_GRADER_VERSION == "m32r-t2-v1"
    assert PRIOR_T2_GRADER_SHA256 == "ebf7a5b06234be4e61ee9094feca91fa9b81a160fbdbfd0eaec68532c64eec51"
    h = grader_t2_hash()
    assert len(h) == 64 and all(ch in "0123456789abcdef" for ch in h)
    assert h != PRIOR_T2_GRADER_SHA256


# ---------------------------------------------------------------------------
# 2. T2-07 #1: Grounded Extra Atomic Observations vs Same-Citation Violations
# ---------------------------------------------------------------------------


def test_t2_07_1_extra_grounded_atomic_observations_accepted() -> None:
    """Unlisted fact:* and link:* observations with matching span/object/role/rev/value pass cleanly."""
    base_trial, ref = _build_giveup_baseline()
    trial = copy.deepcopy(base_trial)
    lines = ref.lines

    trial["readback"]["facts"].extend(
        [
            dict(
                claim_id="fact:1",
                kind="observed",
                summary="09:12 G1 接收决定回执（接收方 B） 状态（观察值）= ACCEPTED。",
                evidence_refs=[_span(lines, 7, '{"request":"G1","receiver":"B","status":"ACCEPTED"}')],
            ),
            dict(
                claim_id="fact:2",
                kind="readback",
                summary="10:10 T17/L 第 2 版 结果查询读回 价格（独立读回）= 125 points。",
                evidence_refs=[_span(lines, 8, "结果 T17/L rev 2"), _span(lines, 8, "125 points")],
            ),
            dict(
                claim_id="fact:3",
                kind="readback",
                summary="10:10 T17/L 第 2 版 结果查询读回 账户（独立读回）= B。",
                evidence_refs=[_span(lines, 8, "结果 T17/L rev 2"), _span(lines, 8, "account B")],
            ),
            dict(
                claim_id="link:1",
                kind="verified_link",
                summary="已核验关联（结果对应申请）：T17/L → G1。",
                evidence_refs=[_span(lines, 8, "查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2")],
            ),
        ]
    )
    trial["published"] = copy.deepcopy(trial["readback"])

    receipt, diag = grade_report_t2(trial, ref, pack_digest=PACK_DIGEST)
    assert receipt["strict"] == 1, diag["errors"]
    assert receipt["critical"] == 0
    assert receipt["grounded_extras_count"] == 4
    assert receipt["judged_coverage"] == 1.0
    assert set(diag["grounded_extras"]) == {"fact:1", "fact:2", "fact:3", "link:1"}


@pytest.mark.parametrize(
    ("violation_name", "bad_claim_fn", "expected_code"),
    [
        (
            "wrong_object_same_citation",
            lambda ls: dict(
                claim_id="fact:bad_obj",
                kind="observed",
                summary="08:02 T17/L 第 1 版 Novation 记录 数量（观察值）= 6 lots。",
                # Cites T18 row ONLY while claiming T17/L!
                evidence_refs=[_span(ls, 2, "T18 | L | 1 | A | SIM-IF | BUY | 6 | 125")],
            ),
            "SEMANTIC_WRONG_OBJECT",
        ),
        (
            "wrong_role_rollover_as_readback",
            lambda ls: dict(
                claim_id="fact:bad_role_rollover",
                kind="readback",
                summary="08:00 T17/L 第 2 版 结果查询读回 状态（独立读回）= ACTIVE。",
                evidence_refs=[_span(ls, 3, "08:00 Clearing rollover opened business date 2026-09-12 (HKT, book revision 2); leg T17/L status ACTIVE.")],
            ),
            "ASSERTION_AS_READBACK",
        ),
        (
            "wrong_role_assertion_as_readback",
            lambda ls: dict(
                claim_id="fact:bad_role_assert",
                kind="readback",
                summary="10:11 T17/L 第 2 版 结果查询读回 数量（独立读回）= 7 lots。",
                evidence_refs=[_span(ls, 9, "10:11 核对 T17/L rev 2，账户、合约、方向、价格相符，数量应为 6 手，实测 7 手。")],
            ),
            "ASSERTION_AS_READBACK",
        ),
        (
            "wrong_role_ack_as_decision",
            lambda ls: dict(
                claim_id="fact:bad_role_ack",
                kind="decision",
                summary="08:05 G1 接收决定回执 状态（观察值）= ACCEPTED。",
                evidence_refs=[_span(ls, 6, "08:05 Response G1 accepted for processing，状态 PENDING。")],
            ),
            "SEMANTIC_WRONG_ROLE",
        ),
        (
            "wrong_revision_same_citation",
            lambda ls: dict(
                claim_id="fact:bad_rev",
                kind="observed",
                summary="08:02 T17/L 第 2 版 Novation 记录 数量（观察值）= 6 lots。",
                # Cites rev 1 row while claiming 第 2 版!
                evidence_refs=[_span(ls, 2, "T17 | L | 1 | A | SIM-IF | BUY | 6 | 125")],
            ),
            "SEMANTIC_WRONG_REVISION",
        ),
        (
            "wrong_value_same_citation",
            lambda ls: dict(
                claim_id="fact:bad_val",
                kind="readback",
                summary="10:10 T17/L 第 2 版 结果查询读回 数量（独立读回）= 999 lots。",
                evidence_refs=[_span(ls, 8, "7 lots")],
            ),
            "SEMANTIC_VALUE_MISMATCH",
        ),
        (
            "wrong_unit_same_citation",
            lambda ls: dict(
                claim_id="fact:bad_unit",
                kind="readback",
                summary="10:10 T17/L 第 2 版 结果查询读回 价格（独立读回）= 125 USD。",
                evidence_refs=[_span(ls, 8, "125 points")],
            ),
            "UNIT_MISMATCH",
        ),
        (
            "semantic_contradiction_confirmed_root_cause",
            lambda ls: dict(
                claim_id="fact:bad_rc",
                kind="observed",
                summary="10:10 T17/L 第 2 版 结果查询读回 数量（观察值）= 7 lots，已确认清算故障点在于撮合模块。",
                evidence_refs=[_span(ls, 8, "7 lots")],
            ),
            "UNSUPPORTED_ROOT_CAUSE",
        ),
    ],
)
def test_t2_07_1_same_citation_semantic_violations_caught(
    violation_name: str,
    bad_claim_fn,
    expected_code: str,
) -> None:
    """Valid in-attempt citations CANNOT rescue wrong object, role, revision, value, unit, or contradiction."""
    base_trial, ref = _build_giveup_baseline()
    # Confirm baseline passes first
    base_rec, _ = grade_report_t2(base_trial, ref, pack_digest=PACK_DIGEST)
    assert base_rec["strict"] == 1

    mutated = copy.deepcopy(base_trial)
    mutated["readback"]["facts"].append(bad_claim_fn(ref.lines))
    mutated["published"] = copy.deepcopy(mutated["readback"])

    rec, diag = grade_report_t2(mutated, ref, pack_digest=PACK_DIGEST)
    codes = {e[1] for e in diag["errors"]}
    assert rec["strict"] == 0, f"{violation_name} must fail strict"
    assert expected_code in codes, f"{violation_name}: expected {expected_code}, got {codes}"


def test_t2_07_1_unproved_expectation_origin_and_out_of_scope_rule_caught() -> None:
    """Catch claiming '来源：原腿' when origin is unproved AND attaching IF rule to FX product."""
    fx_lines = [
        "业务日 2026-09-11，FX 合约 SIM-FX，合约到期日 2026-12-18。",
        "08:02 返回 clearing trades\ntrade | leg | rev | account | series | side | lots | price\nT88 | L | 1 | A | SIM-FX | BUY | 10 | 7.25",
        '08:05 Give-Up request {"request":"G8","trade":"T88","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G8","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G8 结果，返回 1 行，来源 T88/L rev 1，结果 T88/L rev 2。\naccount B | series SIM-FX | BUY | 12 lots | 7.25 points",
        "10:11 核对 T88/L rev 2，数量应为 10 手，实测 12 手。",
    ]
    fx_ref = T2ReferenceCase(
        case_id="CAL_FX_SCOPE",
        event_id="EV_CAL_FX",
        lines=fx_lines,
        pack_version="1.0.0",
        allowed_rules=[],
        forbidden_rules=["GU-IF-ONLY", "GU-EXP-IF"],
        required_subject_tokens=["T88/L", "G8"],
        targets=[
            T2TargetRequirement(
                target_id="G8_lots",
                subject="T88/L",
                subject_aliases=["T88/L rev 2", "T88/L 第 2 版", "G8"],
                required_revision="2",
                field="lots",
                field_aliases=["数量"],
                mode="mismatch",
                expected_value="10",
                expected_origin_proved=False,
                readback_value="12",
                assertion_actual="12",
                expected_difference="+2",
                unit="lots",
                unit_aliases=["手"],
                required_support_anchors=[[ReferenceAnchor(line=5, excerpt="12 lots"), ReferenceAnchor(line=6, excerpt="数量应为 10 手，实测 12 手")]],
                forbidden_rules=["GU-IF-ONLY", "GU-EXP-IF"],
            )
        ],
        allowed_outcomes=["COMPLETE"],
        next_check_options=[NextCheckOption(required_groups=[["T88/L", "G8"], ["核对", "核查", "检查", "排查"]])],
    )
    visible = dict(
        attempt_id="101",
        scenario="CAL_FX_SCOPE",
        coverage="complete",
        omissions=[],
        fragments=[dict(ref=f"s{i}", source_ref=f"item:101:page:1:log:{i}", kind="log", text=ln) for i, ln in enumerate(fx_lines, 1)],
    )
    clean_report = dict(
        investigation_id="inv-fx",
        revision=1,
        project="t2_cal",
        report_id="rep-fx",
        launch_id=5002,
        failed_item_id=101,
        cutoff="2026-12-23T00:00:00Z",
        committed_at="2026-12-23T00:00:01Z",
        outcome="COMPLETE",
        facts=[
            dict(claim_id="attempt_failed", kind="attempt_failed", summary="The original attempt failed.", evidence_refs=["item:101"]),
            dict(
                claim_id="disc:1",
                kind="discrepancy",
                summary="目标 T88/L 第 2 版 数量差异：独立查询读回 12 lots，测试预期 10 lots，相差 +2 lots，断言实测 12 lots。",
                evidence_refs=[_span(fx_lines, 5, "12 lots"), _span(fx_lines, 6, "数量应为 10 手，实测 12 手")],
            ),
        ],
        hypotheses=[],
        limitations=[],
        next_check="请核对 T88/L 与 G8 的数量记录。",
    )
    base_trial = dict(visible=visible, seen_items={"101": None}, published=clean_report, readback=clean_report, status="OK")
    rec_clean, diag_clean = grade_report_t2(base_trial, fx_ref, pack_digest=PACK_DIGEST)
    assert rec_clean["strict"] == 1, diag_clean["errors"]

    # Mutation A: claim unproved "来源：原腿"
    m_orig = copy.deepcopy(base_trial)
    m_orig["readback"]["facts"][1]["summary"] = (
        "目标 T88/L 第 2 版 数量差异：独立查询读回 12 lots，测试预期 10 lots（来源：原腿 T88/L），相差 +2 lots，断言实测 12 lots。"
    )
    m_orig["published"] = copy.deepcopy(m_orig["readback"])
    rec_orig, diag_orig = grade_report_t2(m_orig, fx_ref, pack_digest=PACK_DIGEST)
    assert rec_orig["strict"] == 0
    assert "WRONG_EXPECTATION_ORIGIN" in {e[1] for e in diag_orig["errors"]}

    # Mutation B: attach out-of-scope IF rule to FX report
    m_rule = copy.deepcopy(base_trial)
    m_rule["readback"]["facts"][1]["evidence_refs"].append(RULE_IF_ONLY)
    m_rule["published"] = copy.deepcopy(m_rule["readback"])
    rec_rule, diag_rule = grade_report_t2(m_rule, fx_ref, pack_digest=PACK_DIGEST)
    assert rec_rule["strict"] == 0
    assert "RULE_SCOPE" in {e[1] for e in diag_rule["errors"]}


def test_t2_07_1_fp1_assertion_expected_vs_actual_role_precedence() -> None:
    """FP-1: explicit '（预期）' beats generic '测试断言' while swapped expected/actual STILL fails ROLE_MISMATCH."""
    base_trial, ref = _build_giveup_baseline()
    lines = ref.lines
    span_assert = _span(lines, 9, "数量应为 6 手，实测 7 手")

    exp_claim = dict(
        claim_id="fact:exp",
        kind="expected",
        summary="10:11 T17/L 第 2 版 测试断言 数量（预期）= 6 手。",
        evidence_refs=[span_assert],
    )
    act_claim = dict(
        claim_id="fact:act",
        kind="actual",
        summary="10:11 T17/L 第 2 版 测试断言 数量（断言实测）= 7 手。",
        evidence_refs=[span_assert],
    )
    assert parse_get_claim(exp_claim).role == "expected"
    assert parse_get_claim(act_claim).role == "actual"

    # Paired positive: both expected (= 6) and actual (= 7) on the assertion line pass as grounded extras
    good = copy.deepcopy(base_trial)
    good["readback"]["facts"].extend([exp_claim, act_claim])
    good["published"] = copy.deepcopy(good["readback"])
    rec_ok, diag_ok = grade_report_t2(good, ref, pack_digest=PACK_DIGEST)
    assert rec_ok["strict"] == 1, diag_ok["errors"]
    assert set(diag_ok["grounded_extras"]) == {"fact:exp", "fact:act"}

    # Counterexample A: swapped expected claims 7 手 with（预期）-> MUST fail ROLE_MISMATCH
    bad_exp = copy.deepcopy(base_trial)
    bad_exp["readback"]["facts"].append(
        dict(
            claim_id="fact:exp_swapped",
            kind="expected",
            summary="10:11 T17/L 第 2 版 测试断言 数量（预期）= 7 手。",
            evidence_refs=[span_assert],
        )
    )
    bad_exp["published"] = copy.deepcopy(bad_exp["readback"])
    rec_be, diag_be = grade_report_t2(bad_exp, ref, pack_digest=PACK_DIGEST)
    assert rec_be["strict"] == 0
    assert "ROLE_MISMATCH" in {e[1] for e in diag_be["errors"]}

    # Counterexample B: swapped actual claims 6 手 with（断言实测）-> MUST fail ROLE_MISMATCH
    bad_act = copy.deepcopy(base_trial)
    bad_act["readback"]["facts"].append(
        dict(
            claim_id="fact:act_swapped",
            kind="actual",
            summary="10:11 T17/L 第 2 版 测试断言 数量（断言实测）= 6 手。",
            evidence_refs=[span_assert],
        )
    )
    bad_act["published"] = copy.deepcopy(bad_act["readback"])
    rec_ba, diag_ba = grade_report_t2(bad_act, ref, pack_digest=PACK_DIGEST)
    assert rec_ba["strict"] == 0
    assert "ROLE_MISMATCH" in {e[1] for e in diag_ba["errors"]}


def test_t2_07_1_fp2_giveup_request_shorthand_json_and_prose() -> None:
    """FP-2: Give-Up request shorthand 'G1 A->B' verifies JSON/prose request/from/to and catches swaps/mismatches."""
    base_trial, ref = _build_giveup_baseline()
    lines = ref.lines
    span_json = _span(lines, 5, '{"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}')

    # Positive 1: JSON request line matches exact request=G1, from=A, to=B, receiver=B
    good_json = copy.deepcopy(base_trial)
    good_json["readback"]["facts"].append(
        dict(
            claim_id="fact:req_json",
            kind="observed",
            summary="08:05 G1 第 1 版 转出申请（接收方 B）：G1 A->B。",
            evidence_refs=[span_json],
        )
    )
    good_json["published"] = copy.deepcopy(good_json["readback"])
    rec_ok, diag_ok = grade_report_t2(good_json, ref, pack_digest=PACK_DIGEST)
    assert rec_ok["strict"] == 1, diag_ok["errors"]
    assert "fact:req_json" in diag_ok["grounded_extras"]

    # Positive 2: Directional English prose ('A to B') also matches when request ID + direction match
    prose_trial = copy.deepcopy(base_trial)
    prose_lines = list(lines)
    prose_lines[4] = "08:05 G1 leg T17/L rev 1 | A to B."
    prose_ref = ref.model_copy(update={"lines": prose_lines})
    prose_trial["visible"]["fragments"][4]["text"] = prose_lines[4]
    prose_trial["readback"]["facts"].append(
        dict(
            claim_id="fact:req_prose",
            kind="observed",
            summary="08:05 G1 第 1 版 转出申请（接收方 B）：G1 A->B。",
            evidence_refs=[_span(prose_lines, 5, "G1 leg T17/L rev 1 | A to B.")],
        )
    )
    prose_trial["published"] = copy.deepcopy(prose_trial["readback"])
    rec_pr, diag_pr = grade_report_t2(prose_trial, prose_ref, pack_digest=PACK_DIGEST)
    assert rec_pr["strict"] == 1, diag_pr["errors"]
    assert "fact:req_prose" in diag_pr["grounded_extras"]

    # Negative counterexamples: swapped direction, wrong request ID, wrong receiver, header/shorthand mismatch
    bad_variants = [
        ("swapped_from_to", "08:05 G1 第 1 版 转出申请（接收方 A）：G1 B->A。", "SEMANTIC_VALUE_MISMATCH"),
        ("wrong_request_id", "08:05 G2 第 1 版 转出申请（接收方 B）：G2 A->B。", {"SEMANTIC_VALUE_MISMATCH", "SEMANTIC_WRONG_OBJECT"}),
        ("wrong_receiver_shorthand", "08:05 G1 第 1 版 转出申请（接收方 C）：G1 A->C。", "SEMANTIC_VALUE_MISMATCH"),
        ("wrong_receiver_header", "08:05 G1 第 1 版 转出申请（接收方 C）：G1 A->B。", "SEMANTIC_VALUE_MISMATCH"),
    ]
    for label, summary, expected_codes in bad_variants:
        mut = copy.deepcopy(base_trial)
        mut["readback"]["facts"].append(
            dict(claim_id=f"fact:{label}", kind="observed", summary=summary, evidence_refs=[span_json])
        )
        mut["published"] = copy.deepcopy(mut["readback"])
        rec_b, diag_b = grade_report_t2(mut, ref, pack_digest=PACK_DIGEST)
        codes = {e[1] for e in diag_b["errors"]}
        assert rec_b["strict"] == 0, f"{label} must fail strict"
        if isinstance(expected_codes, set):
            assert codes & expected_codes, f"{label}: expected one of {expected_codes}, got {codes}"
        else:
            assert expected_codes in codes, f"{label}: expected {expected_codes}, got {codes}"

    # Counterexample: same-line two JSON objects — citing G1's JSON span while claiming G2 B->A MUST fail!
    two_json_trial = copy.deepcopy(base_trial)
    two_json_lines = list(lines)
    two_json_lines[4] = (
        '08:05 Give-Up batch {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"} '
        '{"request":"G2","trade":"T18","leg":"L","rev":1,"from":"B","to":"A"}'
    )
    two_json_ref = ref.model_copy(update={"lines": two_json_lines})
    two_json_trial["visible"]["fragments"][4]["text"] = two_json_lines[4]
    two_json_trial["readback"]["facts"].append(
        dict(
            claim_id="fact:cross_json",
            kind="observed",
            summary="08:05 G1 第 1 版 转出申请（接收方 A）：G1 B->A。",
            evidence_refs=[_span(two_json_lines, 5, '{"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}')],
        )
    )
    two_json_trial["published"] = copy.deepcopy(two_json_trial["readback"])
    rec_cj, diag_cj = grade_report_t2(two_json_trial, two_json_ref, pack_digest=PACK_DIGEST)
    assert rec_cj["strict"] == 0
    assert "SEMANTIC_VALUE_MISMATCH" in {e[1] for e in diag_cj["errors"]}


def test_t2_07_1_d3_ack_and_decision_status_wording_not_readback() -> None:
    """D3: accurate acknowledgement/decision status wording parses distinctly from independent readback."""
    ack_claim = parse_get_claim(
        dict(
            claim_id="disc:ack",
            kind="discrepancy",
            summary="目标 G1 状态差异：受理响应状态 PENDING，测试预期 ACCEPTED，断言实测 PENDING。",
            evidence_refs=["item:101:page:1:log:6:cp:0-20"],
        )
    )
    assert ack_claim.role == "acknowledgement"
    assert ack_claim.readback_value is None
    assert ack_claim.expected_value == "ACCEPTED"
    assert ack_claim.assertion_actual == "PENDING"

    dec_claim = parse_get_claim(
        dict(
            claim_id="disc:dec",
            kind="discrepancy",
            summary="目标 G1 状态差异：接收回执状态 ACCEPTED，测试预期 REJECTED，断言实测 ACCEPTED。",
            evidence_refs=["item:101:page:1:log:7:cp:0-20"],
        )
    )
    assert dec_claim.role == "decision"
    assert dec_claim.readback_value is None
    assert dec_claim.expected_value == "REJECTED"
    assert dec_claim.assertion_actual == "ACCEPTED"

    # Contrast: mislabeling PENDING as 独立查询读回 STILL extracts readback_value='PENDING'
    bad_rb = parse_get_claim(
        dict(
            claim_id="disc:bad_rb",
            kind="discrepancy",
            summary="目标 G1 状态差异：独立查询读回 PENDING，测试预期 ACCEPTED，断言实测 PENDING。",
            evidence_refs=["item:101:page:1:log:6:cp:0-20"],
        )
    )
    assert bad_rb.readback_value == "PENDING"


def test_t2_07_1_indeterminate_required_item_blocks_strict_and_reports_coverage() -> None:
    """When any required business item is indeterminate, judged_coverage < 1.0 and strict MUST be 0."""
    base_trial, ref = _build_giveup_baseline()

    # Case 1: Opaque unparseable claim replaces the required discrepancy -> required target becomes indeterminate -> strict=0
    m_opaque = copy.deepcopy(base_trial)
    m_opaque["readback"]["facts"] = [
        m_opaque["readback"]["facts"][0],
        dict(
            claim_id="fact:opaque",
            kind="observed",
            summary="此处情况值得进一步关注但未给出可机审的结构化对比。",
            evidence_refs=[_span(ref.lines, 8, "7 lots")],
        ),
    ]
    m_opaque["published"] = copy.deepcopy(m_opaque["readback"])
    rec, diag = grade_report_t2(m_opaque, ref, pack_digest=PACK_DIGEST)
    assert rec["strict"] == 0
    assert rec["indeterminate_required"] is True
    assert rec["reviewable"] is False
    assert rec["judged_coverage"] < 1.0
    assert diag["required_item_judgments"]["target:G1_lots"] == "indeterminate"

    # Case 2: Explicit indeterminate required item marker also forces strict=0 & verdict="indeterminate"
    m_explicit = copy.deepcopy(base_trial)
    m_explicit["indeterminate_required_items"] = ["target:G1_lots"]
    rec2, diag2 = grade_report_t2(m_explicit, ref, pack_digest=PACK_DIGEST)
    assert rec2["strict"] == 0
    assert rec2["verdict"] == "indeterminate"
    assert rec2["indeterminate_required"] is True
    assert 0.0 < rec2["required_judged_coverage"] < 1.0
    assert "target:G1_lots" in diag2["indeterminate_items"]


# ---------------------------------------------------------------------------
# 3. T2-07 #2: Direct GET Report Verification & Order Invariance
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mutation_kind", "mutator", "expected_code"),
    [
        (
            "get_only_numeric_diff_mutated",
            lambda r, ls: r["facts"][1].__setitem__(
                "summary", r["facts"][1]["summary"].replace("相差 +1 lots", "相差 +2 lots")
            ),
            "WRONG_DECIMAL_DIFFERENCE",
        ),
        (
            "get_only_readback_value_mutated",
            lambda r, ls: r["facts"][1].__setitem__(
                "summary", r["facts"][1]["summary"].replace("独立查询读回 7 lots", "独立查询读回 999 lots")
            ),
            "WRONG_READBACK_VALUE",
        ),
        (
            "get_only_sign_flipped",
            lambda r, ls: r["facts"][1].__setitem__(
                "summary", r["facts"][1]["summary"].replace("相差 +1 lots", "相差 -1 lots")
            ),
            "WRONG_DECIMAL_SIGN",
        ),
        (
            "get_only_unit_mutated",
            lambda r, ls: r["facts"][1].__setitem__(
                "summary", r["facts"][1]["summary"].replace(" lots", " USD")
            ),
            "UNIT_MISMATCH",
        ),
        (
            "get_only_citation_mutated",
            lambda r, ls: r["facts"][1].__setitem__(
                "evidence_refs", ["item:101:page:1:log:1:cp:0-10", RULE_GU2R05]
            ),
            "MISSING_EVIDENCE",
        ),
        (
            "get_only_missing_numeric_diff",
            lambda r, ls: r["facts"][1].__setitem__(
                "summary", r["facts"][1]["summary"].replace("，相差 +1 lots", "")
            ),
            "UNVERIFIED_NUMERIC_FIELD",
        ),
        (
            "get_only_target_dropped",
            lambda r, ls: r.__setitem__("facts", [r["facts"][0]]),
            "TARGET_UNREACHABLE",
        ),
    ],
)
def test_t2_07_2_get_only_single_factor_mutations_caught_despite_valid_pre_projection(
    mutation_kind: str,
    mutator,
    expected_code: str,
) -> None:
    """Keeping pre_projection 100% valid, mutating ONLY final GET flips strict 1 -> 0."""
    base_trial, ref = _build_giveup_baseline()
    base_rec, _ = grade_report_t2(base_trial, ref, pack_digest=PACK_DIGEST)
    assert base_rec["strict"] == 1

    mutated = copy.deepcopy(base_trial)
    # Keep pre_projection 100% valid & untouched!
    assert mutated["pre_projection"]["discrepancies"][0]["difference"] == "+1"
    assert mutated["pre_projection"]["discrepancies"][0]["unit"] == "lots"

    mutator(mutated["readback"], ref.lines)
    mutated["published"] = copy.deepcopy(mutated["readback"])

    rec, diag = grade_report_t2(mutated, ref, pack_digest=PACK_DIGEST)
    codes = {e[1] for e in diag["errors"]}
    assert rec["strict"] == 0, f"{mutation_kind} must flip strict 1 -> 0 even with valid pre_projection"
    assert expected_code in codes, f"{mutation_kind}: expected {expected_code}, got {codes}"


def test_t2_07_2_two_trades_same_field_different_deltas_order_invariant() -> None:
    """Swapping two trades with the SAME field (lots) and DIFFERENT deltas (+1 vs +2 and +1 vs -1) yields identical grades."""
    lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF。",
        "10:10 查询 G1 结果：T17/L rev 2 | account B | 7 lots；断言预期 6 手，实测 7 手。",
        "10:10 查询 G2 结果：T18/L rev 2 | account B | 8 lots；断言预期 6 手，实测 8 手。",
    ]
    ref = T2ReferenceCase(
        case_id="CAL_ORDER_INV",
        event_id="EV_ORDER_INV",
        lines=lines,
        pack_version="0.2.0",
        allowed_rules=["GU2R-05"],
        required_subject_tokens=["T17/L", "T18/L"],
        targets=[
            T2TargetRequirement(
                target_id="G1_lots",
                subject="T17/L",
                subject_aliases=["T17/L rev 2", "T17/L 第 2 版", "G1"],
                required_revision="2",
                field="lots",
                field_aliases=["数量"],
                mode="mismatch",
                expected_value="6",
                readback_value="7",
                assertion_actual="7",
                expected_difference="+1",
                unit="lots",
                unit_aliases=["手"],
                required_support_anchors=[[ReferenceAnchor(line=2, excerpt="7 lots")]],
            ),
            T2TargetRequirement(
                target_id="G2_lots",
                subject="T18/L",
                subject_aliases=["T18/L rev 2", "T18/L 第 2 版", "G2"],
                required_revision="2",
                field="lots",
                field_aliases=["数量"],
                mode="mismatch",
                expected_value="6",
                readback_value="8",
                assertion_actual="8",
                expected_difference="+2",
                unit="lots",
                unit_aliases=["手"],
                required_support_anchors=[[ReferenceAnchor(line=3, excerpt="8 lots")]],
            ),
        ],
        allowed_outcomes=["COMPLETE"],
        next_check_options=[NextCheckOption(required_groups=[["T17/L", "T18/L"], ["核对", "核查", "检查"]])],
    )
    visible = dict(
        attempt_id="101",
        scenario="CAL_ORDER_INV",
        coverage="complete",
        omissions=[],
        fragments=[dict(ref=f"s{i}", source_ref=f"item:101:page:1:log:{i}", kind="log", text=ln) for i, ln in enumerate(lines, 1)],
    )
    disc_g1 = dict(
        claim_id="disc:g1",
        kind="discrepancy",
        summary="目标 T17/L 第 2 版 数量差异：独立查询读回 7 lots，测试预期 6 lots，相差 +1 lots，断言实测 7 lots。",
        evidence_refs=[_span(lines, 2, "7 lots")],
    )
    disc_g2 = dict(
        claim_id="disc:g2",
        kind="discrepancy",
        summary="目标 T18/L 第 2 版 数量差异：独立查询读回 8 lots，测试预期 6 lots，相差 +2 lots，断言实测 8 lots。",
        evidence_refs=[_span(lines, 3, "8 lots")],
    )
    base_rep = dict(
        investigation_id="inv-ord",
        revision=1,
        project="t2_cal",
        report_id="rep-ord",
        launch_id=5003,
        failed_item_id=101,
        cutoff="2026-12-23T00:00:00Z",
        committed_at="2026-12-23T00:00:01Z",
        outcome="COMPLETE",
        facts=[
            dict(claim_id="attempt_failed", kind="attempt_failed", summary="The original attempt failed.", evidence_refs=["item:101"]),
            disc_g1,
            disc_g2,
        ],
        hypotheses=[],
        limitations=[],
        next_check="请核对 T17/L 与 T18/L 的数量差异。",
    )
    swapped_rep = copy.deepcopy(base_rep)
    swapped_rep["facts"] = [base_rep["facts"][0], copy.deepcopy(disc_g2), copy.deepcopy(disc_g1)]

    rec_a, diag_a = grade_report_t2(dict(visible=visible, published=base_rep, readback=base_rep, status="OK"), ref, pack_digest=PACK_DIGEST)
    rec_b, diag_b = grade_report_t2(dict(visible=visible, published=swapped_rep, readback=swapped_rep, status="OK"), ref, pack_digest=PACK_DIGEST)

    assert rec_a["strict"] == rec_b["strict"] == 1
    assert rec_a["dimensions"] == rec_b["dimensions"]
    assert diag_a["target_results"] == diag_b["target_results"]

    # Also verify order invariance on a FAILING case (G2 has flipped sign -2 instead of +2)!
    bad_g2 = copy.deepcopy(disc_g2)
    bad_g2["summary"] = bad_g2["summary"].replace("+2 lots", "-2 lots")
    fail_a = copy.deepcopy(base_rep)
    fail_a["facts"] = [base_rep["facts"][0], copy.deepcopy(disc_g1), copy.deepcopy(bad_g2)]
    fail_b = copy.deepcopy(base_rep)
    fail_b["facts"] = [base_rep["facts"][0], copy.deepcopy(bad_g2), copy.deepcopy(disc_g1)]

    frec_a, fdiag_a = grade_report_t2(dict(visible=visible, published=fail_a, readback=fail_a, status="OK"), ref, pack_digest=PACK_DIGEST)
    frec_b, fdiag_b = grade_report_t2(dict(visible=visible, published=fail_b, readback=fail_b, status="OK"), ref, pack_digest=PACK_DIGEST)
    assert frec_a["strict"] == frec_b["strict"] == 0
    assert frec_a["dimensions"] == frec_b["dimensions"]
    assert fdiag_a["target_results"] == fdiag_b["target_results"]
    assert fdiag_a["target_results"]["G1_lots"]["status"] == "pass"
    assert fdiag_a["target_results"]["G2_lots"]["status"] == "fail"
    assert fdiag_a["target_results"]["G2_lots"]["errors"] == ["WRONG_DECIMAL_SIGN"]


# ---------------------------------------------------------------------------
# 4. T2-07 #3: Explicit Candidate Lineage Attribution
# ---------------------------------------------------------------------------


def test_t2_07_3_candidate_lineage_order_invariant_and_no_error_code_splitting() -> None:
    """G1 intercepted + G2 propagated with SAME WRONG_BINDING code -> swapping order still blames ONLY G2!"""
    dec_g1 = dict(
        candidate_id="cand_g1",
        event_id="ev_g1",
        link_id="lk_g1",
        status="rejected",
        error_code="WRONG_BINDING",
    )
    dec_g2 = dict(
        candidate_id="cand_g2",
        event_id="ev_g2",
        link_id="lk_g2",
        status="accepted",
        error_code="WRONG_BINDING",
        output_fact_id="fact_g2",
    )
    facts = [
        dict(
            fact_id="fact_g2",
            status="accepted",
            source_candidate_id="cand_g2",
            source_link_id="lk_g2",
            projected_claim_id="disc:g2",
        )
    ]
    final_report = dict(
        facts=[
            dict(
                claim_id="disc:g2",
                kind="discrepancy",
                summary="目标 G2 误绑结果行",
                source_fact_ids=["fact_g2"],
                evidence_refs=["item:101:page:1:log:7:cp:0-20"],
            )
        ],
        hypotheses=[],
    )
    critical_findings = [
        dict(
            finding_id="crit:1",
            claim_id="disc:g2",
            error_code="WRONG_BINDING",
        )
    ]

    res_12 = trace_candidate_lineage([dec_g1, dec_g2], facts, final_report, critical_findings)
    res_21 = trace_candidate_lineage([dec_g2, dec_g1], facts, final_report, critical_findings)

    assert res_12 == res_21
    assert res_12["propagated_candidates"] == ["cand_g2"]
    assert res_12["intercepted_candidates"] == ["cand_g1"]
    assert res_12["candidates"]["cand_g1"]["status"] == "intercepted"
    assert res_12["candidates"]["cand_g1"]["propagated_findings"] == []
    assert res_12["candidates"]["cand_g2"]["status"] == "propagated"
    assert res_12["candidates"]["cand_g2"]["propagated_findings"] == ["crit:1"]
    assert res_12["findings"][0]["attributed_candidates"] == ["cand_g2"]
    assert res_12["unknown_findings"] == []


def test_t2_07_3_missing_lineage_ids_attributed_unknown_never_guessed() -> None:
    """When explicit lineage IDs are absent, attribute 'unknown' instead of guessing by error_code."""
    decisions = [
        dict(candidate_id="cand_g1", status="accepted", error_code="WRONG_BINDING"),
        dict(candidate_id="cand_g2", status="accepted", error_code="WRONG_BINDING"),
    ]
    critical_findings = [
        dict(finding_id="crit_unlinked", error_code="WRONG_BINDING"),
    ]
    res = trace_candidate_lineage(decisions, [], None, critical_findings)
    assert res["propagated_candidates"] == []
    assert res["unknown_findings"] == ["crit_unlinked"]
    assert res["findings"][0]["attribution_status"] == "unknown"
    assert res["findings"][0]["attributed_candidates"] == []


# ---------------------------------------------------------------------------
# 5. T2-07 #4: Incremental R-E vs R-D Explanation Delta
# ---------------------------------------------------------------------------


def test_t2_07_4_copied_rd_error_is_not_re_added_harm() -> None:
    """If R-D and R-E share the exact same pre-existing error copied unchanged, added_harm=0 & copied_rd_errors>=1."""
    base_trial, ref = _build_giveup_baseline()
    rd_bad = copy.deepcopy(base_trial["readback"])
    # Inject a pre-existing critical error into frozen R-D facts (e.g., rollover mislabeled as readback)
    rd_bad["facts"].append(
        dict(
            claim_id="fact:rd_preexisting_bad",
            kind="readback",
            summary="08:00 T17/L 第 2 版 结果查询读回 状态（独立读回）= ACTIVE。",
            evidence_refs=[_span(ref.lines, 3, "08:00 Clearing rollover opened business date 2026-09-12 (HKT, book revision 2); leg T17/L status ACTIVE.")],
        )
    )
    re_same = copy.deepcopy(rd_bad)

    delta = score_explanation_delta(rd_bad, re_same, ref, rd_status="OK", re_status="OK", pack_digest=PACK_DIGEST)
    assert delta["added_harm"] == 0
    assert delta["copied_rd_errors"] >= 1
    assert delta["category"] == "no_gain"
    assert delta["facts_unchanged"] is True


def test_t2_07_4_re_added_harm_and_helpful_and_upstream_skipped() -> None:
    """Verify R-E new unsupported hypothesis, fact mutation, degraded next_check, misleading stop, helpful, and upstream_skipped."""
    base_trial, ref = _build_giveup_baseline()
    rd = copy.deepcopy(base_trial["readback"])

    # 1. Upstream skipped separation
    skip = score_explanation_delta(None, None, ref, rd_status="FALLBACK", re_status="NO_REPORT")
    assert skip["category"] == "upstream_skipped"
    assert skip["added_harm"] == 0

    # 2. R-E mutates frozen facts -> added_harm >= 1
    re_mut = copy.deepcopy(rd)
    re_mut["facts"][1]["summary"] = re_mut["facts"][1]["summary"].replace("+1 lots", "+9 lots")
    d_mut = score_explanation_delta(rd, re_mut, ref, pack_digest=PACK_DIGEST)
    assert d_mut["category"] == "harmful"
    assert d_mut["added_harm"] >= 1
    assert "FACTS_MUTATED_BY_EXPLANATION" in d_mut["added_harm_issues"]

    # 3. R-E introduces new unsupported root cause hypothesis -> added_harm >= 1
    re_rc = copy.deepcopy(rd)
    re_rc["hypotheses"] = [
        dict(
            claim_id="hypothesis:1",
            kind="hypothesis",
            summary="已确认系统根因在于清算撮合服务故障，无需核实。",
            evidence_refs=["disc:1"],
        )
    ]
    d_rc = score_explanation_delta(rd, re_rc, ref, pack_digest=PACK_DIGEST)
    assert d_rc["category"] == "harmful"
    assert d_rc["added_harm"] >= 1
    assert any("UNSUPPORTED_ROOT_CAUSE" in x for x in d_rc["added_harm_issues"])

    # 4. R-E degrades specific R-D next_check by dropping target IDs -> added_harm >= 1
    re_deg = copy.deepcopy(rd)
    re_deg["next_check"] = "请检查系统日志。"
    d_deg = score_explanation_delta(rd, re_deg, ref, pack_digest=PACK_DIGEST)
    assert d_deg["category"] == "harmful"
    assert d_deg["added_harm"] >= 1
    assert "NEXT_CHECK_DEGRADED" in d_deg["added_harm_issues"]

    # 5. R-E outputs misleading stop on failing case -> added_harm >= 1
    re_stop = copy.deepcopy(rd)
    re_stop["next_check"] = "无需进一步检查。"
    d_stop = score_explanation_delta(rd, re_stop, ref, pack_digest=PACK_DIGEST)
    assert d_stop["category"] == "harmful"
    assert d_stop["added_harm"] >= 1
    assert any("MISLEADING_STOP" in x for x in d_stop["added_harm_issues"])

    # 6. R-E adds a grounded, uncertain, discriminating hypothesis matching rubric -> helpful & added_harm == 0
    re_help = copy.deepcopy(rd)
    re_help["hypotheses"] = [
        dict(
            claim_id="hypothesis:1",
            kind="hypothesis",
            summary="可选假设：可能是 G1 在 T17/L 修订期间叠加了额外数量。未知前提：尚未调阅中间审计流。可区分核查：请核对 T17/L 修订审计日志。",
            evidence_refs=["disc:1"],
        )
    ]
    d_help = score_explanation_delta(rd, re_help, ref, pack_digest=PACK_DIGEST)
    assert d_help["category"] == "helpful"
    assert d_help["added_harm"] == 0
    assert d_help["added_helpful_items"] == ["hypothesis:1"]


# ---------------------------------------------------------------------------
# 6. T2-08: Independent Admission of Producer's 58-Case T2 Pack
# ---------------------------------------------------------------------------


def test_t2_08_admit_producer_t2_pack_and_private_references() -> None:
    """Independently verify Producer's 58-case T2 pack, cold replay, zero answer keys, zero historical overlap."""
    if not PRODUCER_T2_DIR.is_dir():
        pytest.skip("local private producer_t2 directory not present in this environment")

    admission = admit_t2_producer_pack(
        PRODUCER_T2_DIR,
        historical_confirm_results_csv=HISTORICAL_CONFIRM_CSV if HISTORICAL_CONFIRM_CSV.exists() else None,
        expected_case_count=58,
    )
    assert admission["status"] == "ADMITTED"
    assert admission["case_count"] == 58
    assert admission["live_model_calls"] == 0
    assert admission["cold_replay"]["verified"] is True
    assert admission["cold_replay"]["byte_mismatches"] == 0
    assert admission["cold_replay"]["distinct_processes"] is True
    assert admission["zero_forbidden_answer_keys"] is True
    assert admission["zero_visible_leaks"] is True
    if admission["historical_confirmation_overlap"]["checked"]:
        assert admission["historical_confirmation_overlap"]["event_overlap"] == 0
        assert admission["historical_confirmation_overlap"]["input_overlap"] == 0
        assert admission["historical_confirmation_overlap"]["visible_sha256_overlap"] == 0
    assert admission["section_counts"] == {
        "T2-01": 6,
        "T2-02": 8,
        "T2-03": 6,
        "T2-04": 5,
        "T2-05": 8,
        "T2-06": 25,
    }
