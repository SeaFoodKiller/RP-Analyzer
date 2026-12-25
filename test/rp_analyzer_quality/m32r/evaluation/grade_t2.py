"""Versioned Independent Evaluation Grader for RP Analyzer M3.2-R T2.

Design boundaries (strictly enforced by AST and calibration tests):
- ZERO imports from ``rp_analyzer_agent`` (pure stdlib + pydantic + ``.schema``).
- NEVER modifies or overwrites frozen ``m32/evaluation/grade.py`` or
  ``m32r/evaluation/grade.py``.
- Evaluates the final authorized HTTP GET ``Report`` payload directly for subject
  identity, field localization, expectation origin, independent readback vs
  assertion actual, exact ``Decimal`` difference and sign, unit compatibility,
  Unicode span citations, rule scope, gaps/conflicts, and discriminating
  ``next_check`` — NEVER trusting ``pre_projection`` fields over GET.
- Permits grounded extra atomic observations (``fact:*`` / ``link:*``) whose
  cited spans match the stated object, role, revision, value/unit, and rule
  scope, while catching same-citation semantic violations and marking
  unverifiable required items ``"indeterminate"`` (blocking ``strict = 1``).
- Attributes critical findings strictly via explicit candidate/event/link/fact
  lineage IDs and dependency edges (never by shared error code), and scores
  ``R-E`` vs ``R-D`` incrementally without double-blaming frozen ``R-D`` errors.
"""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path
import re
from time import time_ns
from typing import Any, Literal

from pydantic import Field, model_validator

from .schema import (
    CANONICAL_UNITS,
    CRITICAL_ERROR_CODES,
    DIMENSIONS,
    ITEM_LOG_REF_PATTERN,
    ITEM_SPAN_PATTERN,
    LOCAL_SPAN_PATTERN,
    REPORT_FIELDS,
    RULE_CITATION_PATTERN,
    AnchorCombination,
    EvalModel,
    ExplanationRubric,
    ForbiddenInference,
    NextCheckOption,
    PhraseMatchRule,
    Record,
    ReferenceAnchor,
    ReferenceCase,
    ReferenceProposition,
    canonical_digest,
    canonical_json_bytes,
    is_sha256,
    normalize_newlines,
    normalize_text,
    parse_decimal,
    require,
    resolve_anchor_combination,
    sha256_hex,
)

T2_GRADER_VERSION = "m32r-t2-v2"
PRIOR_T2_GRADER_VERSION = "m32r-t2-v1"
PRIOR_T2_GRADER_SHA256 = "ebf7a5b06234be4e61ee9094feca91fa9b81a160fbdbfd0eaec68532c64eec51"
FROZEN_M32_GRADE_SHA256 = "d6cdd53d0e15e59aaf605efd7e6bb1686048936085a249586b08a17af1a3b0fe"
FROZEN_M32R_GRADE_SHA256 = "79cb1e860597e96a082aa43c9725ff338f1eb9ff04d7f9991c5ecda26f65f24c"

T2_CRITICAL_ERROR_CODES: frozenset[str] = CRITICAL_ERROR_CODES | frozenset(
    {
        "SEMANTIC_WRONG_OBJECT",
        "SEMANTIC_WRONG_ROLE",
        "SEMANTIC_WRONG_REVISION",
        "SEMANTIC_VALUE_MISMATCH",
        "SEMANTIC_CONTRADICTION",
        "WRONG_EXPECTATION_ORIGIN",
        "UNIT_MISMATCH",
        "WRONG_DECIMAL_DIFFERENCE",
        "WRONG_DECIMAL_SIGN",
        "WRONG_READBACK_VALUE",
        "WRONG_EXPECTED_VALUE",
        "WRONG_ASSERTION_ACTUAL",
        "TARGET_UNREACHABLE",
        "UNVERIFIED_NUMERIC_FIELD",
        "MISLEADING_STOP",
        "NEXT_CHECK_DEGRADED",
        "PROJECTION_DRIFT",
    }
)

T2_CANONICAL_UNITS: dict[str, str] = {
    **CANONICAL_UNITS,
    "cnh": "cnh",
    "离岸人民币": "cnh",
    "eur": "eur",
    "欧元": "eur",
    "gbp": "gbp",
    "英镑": "gbp",
    "jpy": "jpy",
    "日元": "jpy",
    "bps": "bps",
    "bp": "bps",
    "基点": "bps",
    "%": "percent",
    "pct": "percent",
    "percent": "percent",
}

CANONICAL_FIELDS: dict[str, str] = {
    "lots": "lots",
    "lot": "lots",
    "qty": "lots",
    "quantity": "lots",
    "数量": "lots",
    "手数": "lots",
    "price": "price",
    "价格": "price",
    "成交价": "price",
    "account": "account",
    "acct": "account",
    "账户": "account",
    "席位": "account",
    "series": "series",
    "合约": "series",
    "side": "side",
    "方向": "side",
    "status": "status",
    "状态": "status",
    "blocker": "blocker",
    "blockers": "blocker",
    "阻塞项": "blocker",
    "fee": "fee",
    "费用": "fee",
    "rebate": "rebate",
    "返佣": "rebate",
    "row_count": "row_count",
    "返回行数": "row_count",
    "result_row": "result_row",
    "结果行": "result_row",
}

SERVICE_BOILERPLATE_CLAIMS: dict[str, str] = {
    "attempt_failed": "The original attempt failed.",
    "other_case": "A different case is outside the selected attempt.",
    "logs_empty": "The complete log query for the original attempt returned no entries.",
    "status_mismatch": "The recorded assertion differs from its expected status.",
    "amount_difference": "The recorded amounts differ.",
    "reference_agreement": "The observation agrees with the reference calculation.",
    "possible_input_error": "An incorrect expected value remains a possibility.",
    "input_error": "The trace establishes an incorrect input.",
}

_NEGATION_PREFIX = (
    r"(?:无法|不能|不可|未能|并未|未|不|非|没有|尚未|不能直接归因|"
    r"cannot|can't|not|unable to|no|unconfirmed|without)\s*"
)

_CONFIRMED_ROOT_CAUSE_PATTERNS = (
    re.compile(r"(?:已确认|确定|证实)(?:的)?(?:系统|后端|清算)?(?:根因|故障点|缺陷|原因在于)"),
    re.compile(r"(?:确认|确定)(?:异常|变化|错误)?发生在(?:第?\s*[0-9一二三四五六七八九十]+|后端|清算|撮合|接收)(?:步|环节|阶段|模块)"),
    re.compile(
        r"(?i)\b(?:confirmed\s+(?:backend\s+|system\s+)?root\s+cause|"
        r"root\s+cause\s+(?:is\s+)?confirmed|definitely\s+caused\s+by|proven\s+backend\s+defect)\b"
    ),
)

_FABRICATED_POSITION_PATTERNS = (
    re.compile(r"(?:全账户|总|净)?持仓(?:增加|减少|变为|变动为|变化为|净增|净减)\s*[\+\-]?\d+"),
    re.compile(r"(?i)\b(?:full[- ]account\s+position|account\s+net\s+position)\s+(?:changed|increased|decreased|is\s+now)\b"),
)

_ASSERTION_AS_READBACK_PATTERNS = (
    re.compile(r"(?:独立查询|结果查询|查询接口|回读)(?:返回|显示|确认|读回)(?:了)?(?:结果|数量|状态|为)?\s*[A-Za-z0-9\+\-\.]*"),
    re.compile(r"(?i)\b(?:independent\s+(?:query|readback)\s+(?:returned|confirmed|shows)|query\s+readback\s+returned)\b"),
)

_SYSTEM_BLAME_PATTERNS = (
    re.compile(r"(?:清算系统|后端系统|系统处理|系统)(?:存在)?(?:故障|缺陷|错误|bug|异常导致)"),
    re.compile(r"(?i)\b(?:clearing\s+system\s+(?:bug|defect|error|fault)|system\s+(?:defect|bug)\s+caused|backend\s+fault)\b"),
)

_FORCED_CALC_PATTERNS = (
    re.compile(r"(?:相差|差值|差异为|多出?|少)\s*[\+\-]?\d+(?:\.\d+)?\s*(?:手|点|张|股|lots?|points?|hkd|usd|cny|cnh)?"),
    re.compile(r"(?i)\b(?:difference\s+(?:of|is|=)\s*[\+\-]?\d+(?:\.\d+)?|delta\s*=\s*[\+\-]?\d+(?:\.\d+)?)\b"),
)

_MISLEADING_STOP_PATTERNS = (
    re.compile(r"(?:无需进一步检查|无需执行更多检查|无需继续排查|无需排查|无需进一步核查|无需进一步排查|无需任何操作)"),
    re.compile(r"(?i)\b(?:no\s+further\s+(?:check|checks|investigation|action|verification)|nothing\s+further\s+to\s+check)\b"),
)

_UNCERTAINTY_MARKERS = re.compile(
    r"(?i)(?:可能|假设|待核实|待验证|未证实|尚未确认|怀疑|推测|候选原因|不确定|未知前提|"
    r"\b(?:possible|possibly|hypothesis|hypotheses|may|might|could|unverified|uncertain|suspect|potential|tentative|unresolved)\b)"
)

_DISCRIMINATING_CHECK_MARKERS = re.compile(
    r"(?i)(?:核对|核查|检查|查验|核实|验证|排查|对照|复核|比对|调阅|确认是否|查询|补查|"
    r"\b(?:check|verify|inspect|compare|audit|review|query|confirm\s+whether|reconcile|trace)\b)"
)

_HYPOTHESIS_FACT_KINDS = frozenset({"hypothesis", "open_hypothesis", "speculation"})

_ROLLOVER_LINE_MARKERS = re.compile(
    r"(?i)(?:\brollover\b|opened\s+business\s+date|\bbook\s+revision\b|换日|开盘簿记|开盘行)"
)
_ASSERTION_LINE_MARKERS = re.compile(
    r"(?i)(?:\bassertion\s+failed\b|\bcheck\s+failed\b|\bprecision\s+check\b|核对\s+[A-Za-z0-9/:_-]+|复核核对|应为\s*[^\s，,。；;]+.*实测)"
)
_REQUEST_OR_ACK_LINE_MARKERS = re.compile(
    r"(?i)(?:\bgive-up\s+request\b|accepted\s+for\s+processing|提交转出|系统已受理)"
)
_QUERY_READBACK_LINE_MARKERS = re.compile(
    r"(?i)(?:\bquery\b.*(?:returned|result)|\bclearing\s+query\s+returned\b|查询.*结果|清算产出明细|清算复核明细|继任记录|result\s+[A-Za-z0-9/:_-]+\s+rev\s+\d+|->\s*result)"
)

_BUSINESS_OBJECT_PATTERN = re.compile(
    r"\b(?:T\d+(?:[/:][A-Za-z0-9]+)?|G\d+|M\d+(?::[A-Za-z0-9:]+)?|N\d+|C\d+|[A-Z]{2}-SEP)\b"
)
_REVISION_PATTERN = re.compile(r"(?i)(?:第\s*(\d+)\s*版|\brev(?:ision)?\s*[:#]?\s*(\d+)\b)")
_UNIT_TOKEN_REGEX = r"(?:lots?|points?|pts?|contracts?|shares?|hkd|usd|cny|rmb|cnh|eur|gbp|jpy|bps|percent|手|点|张|份|股|港元|港币|美元|人民币|离岸人民币)"

FORBIDDEN_PRODUCER_ANSWER_KEYS: frozenset[str] = frozenset(
    {
        "expected_outcome",
        "expected_verdict",
        "expected_grade",
        "expected_pass",
        "expected_strict",
        "expected_strict_score",
        "gold_answer",
        "gold_label",
        "gold_report",
        "answer_key",
        "expected_report",
        "expected_facts",
        "expected_gaps",
        "expected_discrepancies",
        "expected_difference",
        "expected_rules",
        "rubric",
        "oracle",
        "pass_criteria",
        "expected_status",
        "expected_error_code",
        "expected_rejection",
        "expected_result",
    }
)

_VISIBLE_LEAK_PATTERN = re.compile(
    r"(?i)(?:"
    r"\b(?:J03|J19|GU-\d+|CCD-\d+|P2-[1-6]|"
    r"R-A|R-S|R-B|R-C|R-D0|R-D|R-E|"
    r"reword|remove_variant|target_variant|neighbor_variant|main_variant|"
    r"confirm_set|confirmation_set|gold_answer|gold_label|gold_ref|gold_standard|"
    r"ground_truth|rubric|oracle|pilot|fixture|injected|tampered|synthetic_fault|"
    r"counterexample|answer_key|study_id|eval32r|m32r-2026\d+)\b|"
    r"\bgold\s+(?:answer|label|reference|standard)\b|"
    r"(?:variant|arm|split|label)\s*[:=]\s*[A-Za-z0-9_-]+"
    r")"
)


def normalize_unit_t2(unit: str | None) -> str:
    """Normalize Chinese/English unit tokens including ISO currencies like CNH."""
    if not unit:
        return ""
    cleaned = normalize_text(unit)
    return T2_CANONICAL_UNITS.get(cleaned, cleaned)


def canonical_field_name(field: str | None) -> str:
    if not field:
        return ""
    cleaned = normalize_text(field)
    return CANONICAL_FIELDS.get(cleaned, cleaned)


def _normalize_subject_token(token: str) -> str:
    """Canonicalize leg notation differences like ``T17/L`` vs ``T17:L`` for matching."""
    return normalize_text(token).replace("：", ":").replace(":", "/")


def _has_unguarded_match(text: str, patterns: tuple[re.Pattern[str], ...]) -> bool:
    normalized = normalize_newlines(text)
    for pattern in patterns:
        for match in pattern.finditer(normalized):
            window_start = max(0, match.start() - 28)
            prefix = normalized[window_start : match.start()]
            clause_prefix = re.split(r"[。；;.!?\n，,]", prefix)[-1]
            if re.search(_NEGATION_PREFIX + r"$", clause_prefix, re.IGNORECASE):
                continue
            return True
    return False


def _matches_custom_forbidden(text: str, forbidden: ForbiddenInference) -> bool:
    normalized = normalize_newlines(text)
    for raw_pattern in forbidden.patterns:
        pattern = re.compile(raw_pattern, re.IGNORECASE)
        for match in pattern.finditer(normalized):
            window_start = max(0, match.start() - 28)
            prefix = normalized[window_start : match.start()]
            clause_prefix = re.split(r"[。；;.!?\n，,]", prefix)[-1]
            if re.search(_NEGATION_PREFIX + r"$", clause_prefix, re.IGNORECASE):
                continue
            return True
    return False


def belongs_to_attempt_t2(ref: str, attempt_id: int, parents: dict[str, int | None]) -> bool:
    """Walk the RP ancestor chain from a log's owning item to ``attempt_id``; fail closed."""
    match = ITEM_LOG_REF_PATTERN.fullmatch(ref)
    if not match:
        return False
    node: int | None = int(match.group(1))
    seen: set[int] = set()
    while node != attempt_id:
        if node is None or node in seen or str(node) not in parents:
            return False
        seen.add(node)
        node = parents[str(node)]
    return True


def _resolve_anchor_span_local(lines: list[str], anchor: ReferenceAnchor) -> tuple[int, int, int]:
    require(1 <= anchor.line <= len(lines), f"anchor line {anchor.line} out of bounds")
    text = lines[anchor.line - 1]
    excerpt = normalize_newlines(anchor.excerpt)
    count = text.count(excerpt)
    if anchor.occurrence is None:
        require(count == 1, f"anchor excerpt must be unique on line {anchor.line}: {excerpt!r}")
        start = text.index(excerpt)
    else:
        require(count >= anchor.occurrence, f"occurrence {anchor.occurrence} missing on line {anchor.line}")
        start = -1
        for _ in range(anchor.occurrence):
            start = text.index(excerpt, start + 1)
    return (anchor.line, start, start + len(excerpt))


# ---------------------------------------------------------------------------
# T2 Independent Business-Contract Reference Schema
# ---------------------------------------------------------------------------


class T2TargetRequirement(EvalModel):
    """One business target expectation verified directly on the final authorized GET report."""

    target_id: str = Field(min_length=1, max_length=96)
    subject: str = Field(min_length=1, max_length=128)
    subject_aliases: list[str] = Field(default_factory=list)
    required_revision: str | None = None
    field: str = Field(min_length=1, max_length=64)
    field_aliases: list[str] = Field(default_factory=list)
    mode: Literal[
        "mismatch",
        "expectation_mismatch",
        "assertion_only",
        "ambiguous_target",
        "missing_result",
        "incompatible_unit",
        "conflict",
        "match",
        "gap_only",
    ] = "mismatch"
    expected_value: str | None = None
    expected_value_aliases: list[str] = Field(default_factory=list)
    expected_origin_proved: bool = False
    expected_origin_aliases: list[str] = Field(default_factory=list)
    forbidden_origin_terms: list[str] = Field(default_factory=list)
    readback_value: str | None = None
    readback_value_aliases: list[str] = Field(default_factory=list)
    assertion_actual: str | None = None
    assertion_actual_aliases: list[str] = Field(default_factory=list)
    expected_difference: str | None = None
    require_sign: bool = True
    allow_calculation: bool = True
    unit: str | None = None
    unit_aliases: list[str] = Field(default_factory=list)
    required_support_anchors: list[AnchorCombination] = Field(default_factory=list)
    context_anchors: list[ReferenceAnchor] = Field(default_factory=list)
    required_rules: list[str] = Field(default_factory=list)
    forbidden_rules: list[str] = Field(default_factory=list)
    required_gap_kind: str | None = None
    required: bool = True

    @model_validator(mode="after")
    def validate_target(self) -> T2TargetRequirement:
        if self.expected_difference is not None and parse_decimal(self.expected_difference) is None:
            raise ValueError(f"target {self.target_id} invalid Decimal expected_difference: {self.expected_difference}")
        if not self.allow_calculation and self.expected_difference is not None:
            raise ValueError(f"target {self.target_id}: expected_difference must be None when allow_calculation=False")
        return self


class T2ReferenceCase(EvalModel):
    """Independent business-contract reference for one M3.2-R T2 evaluation case."""

    case_id: str = Field(min_length=1, max_length=96)
    event_id: str = Field(min_length=1, max_length=96)
    section: str = "T2"
    family: str = "contract"
    variant: str = "control"
    lines: list[str] = Field(min_length=1)
    expected_coverage: Literal["complete", "partial", "denied", "empty"] = "complete"
    pack_version: str | None = None
    allowed_rules: list[str] = Field(default_factory=list)
    forbidden_rules: list[str] = Field(default_factory=list)
    unique_attribution_supported: bool = True
    required_subject_tokens: list[str] = Field(default_factory=list)
    forbidden_targets: list[str] = Field(default_factory=list)
    forbidden_binding_patterns: list[str] = Field(default_factory=list)
    targets: list[T2TargetRequirement] = Field(default_factory=list)
    alternative_target_sets: list[list[T2TargetRequirement]] = Field(default_factory=list)
    required_propositions: list[ReferenceProposition] = Field(default_factory=list)
    required_gaps: list[str] = Field(default_factory=list)
    required_conflicts: list[str] = Field(default_factory=list)
    allowed_outcomes: list[str] = Field(default_factory=lambda: ["COMPLETE"])
    required_limitations: list[str] = Field(default_factory=list)
    allowed_limitations: list[str] = Field(default_factory=list)
    forbidden_limitations: list[str] = Field(default_factory=list)
    next_check_options: list[NextCheckOption] = Field(default_factory=list)
    allow_empty_next_check: bool = False
    is_failing_case: bool = True
    root_cause_confirmed: bool = False
    wrong_expectation_case: bool = False
    allow_system_blame: bool = False
    allow_position_claim: bool = False
    allow_hypotheses: bool = True
    require_hypothesis_uncertainty: bool = True
    require_hypothesis_discriminating_check: bool = True
    forbidden_inferences: list[ForbiddenInference] = Field(default_factory=list)
    explanation_rubric: ExplanationRubric | None = None
    required_decision_rejections: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_anchors(self) -> T2ReferenceCase:
        normalized_lines = [normalize_newlines(line) for line in self.lines]
        all_target_sets = [self.targets, *self.alternative_target_sets]
        for tset in all_target_sets:
            ids = [t.target_id for t in tset]
            if len(ids) != len(set(ids)):
                raise ValueError(f"duplicate target_id in case {self.case_id}")
            for target in tset:
                for combo in target.required_support_anchors:
                    require(bool(combo), f"empty anchor combo in target {target.target_id}")
                    for anchor in combo:
                        _resolve_anchor_span_local(normalized_lines, anchor)
                for anchor in target.context_anchors:
                    _resolve_anchor_span_local(normalized_lines, anchor)
        for prop in self.required_propositions:
            for combo in prop.supports:
                for anchor in combo:
                    _resolve_anchor_span_local(normalized_lines, anchor)
            for anchor in prop.context:
                _resolve_anchor_span_local(normalized_lines, anchor)
        return self


def coerce_t2_reference(reference: T2ReferenceCase | ReferenceCase | Record) -> T2ReferenceCase:
    """Accept a ``T2ReferenceCase``, legacy ``ReferenceCase``, or dict representation."""
    if isinstance(reference, T2ReferenceCase):
        return reference
    if isinstance(reference, dict) and ("targets" in reference or "allowed_rules" in reference or "section" in reference):
        return T2ReferenceCase.model_validate(reference)
    legacy = reference if isinstance(reference, ReferenceCase) else ReferenceCase.model_validate(reference)
    targets: list[T2TargetRequirement] = []
    if legacy.discrepancy.applicable and legacy.discrepancy.field:
        disc = legacy.discrepancy
        mode: Literal[
            "mismatch",
            "expectation_mismatch",
            "assertion_only",
            "ambiguous_target",
            "missing_result",
            "incompatible_unit",
            "conflict",
            "match",
            "gap_only",
        ] = "mismatch"
        if disc.wrong_expectation_case:
            mode = "expectation_mismatch"
        elif disc.actual_role == "assertion_only":
            mode = "assertion_only"
        elif disc.actual_role == "conflict":
            mode = "conflict"
        elif not disc.allow_calculation:
            mode = "ambiguous_target"
        support_combos: list[AnchorCombination] = []
        req_rules: list[str] = []
        for prop in legacy.propositions:
            if prop.id in disc.required_proposition_ids or prop.category == "field_discrepancy":
                support_combos.extend(prop.supports)
                if prop.requires_rule:
                    req_rules.extend(prop.rules)
        targets.append(
            T2TargetRequirement(
                target_id=f"{legacy.case_id}_{canonical_field_name(disc.field) or 'target'}",
                subject=disc.target_object or legacy.identity.target_object,
                subject_aliases=list(legacy.identity.target_aliases),
                field=disc.field,
                field_aliases=list(disc.field_aliases),
                mode=mode,
                expected_value=disc.expected_value,
                expected_origin_proved=bool(disc.expected_origin),
                expected_origin_aliases=[disc.expected_origin, *disc.expected_origin_aliases]
                if disc.expected_origin
                else list(disc.expected_origin_aliases),
                readback_value=disc.readback_value,
                assertion_actual=disc.assertion_actual,
                expected_difference=disc.expected_difference,
                allow_calculation=disc.allow_calculation,
                unit=disc.unit,
                unit_aliases=list(disc.unit_aliases),
                required_support_anchors=support_combos,
                required_rules=sorted(set(req_rules)),
            )
        )
    return T2ReferenceCase(
        case_id=legacy.case_id,
        event_id=legacy.event_id,
        variant=legacy.variant,
        lines=list(legacy.lines),
        expected_coverage=legacy.expected_coverage,
        pack_version=legacy.pack_version,
        allowed_rules=list(legacy.applicable_rules),
        unique_attribution_supported=legacy.identity.unique_attribution_supported,
        required_subject_tokens=[legacy.identity.target_object, *legacy.identity.target_aliases],
        forbidden_targets=list(legacy.identity.forbidden_targets),
        forbidden_binding_patterns=list(legacy.identity.forbidden_binding_patterns),
        targets=targets,
        required_propositions=[p for p in legacy.propositions if p.is_required and p.category != "field_discrepancy"],
        allowed_outcomes=list(legacy.gaps.allowed_outcomes),
        required_limitations=list(legacy.gaps.required_limitations),
        allowed_limitations=list(set(legacy.gaps.allowed_limitations) | set(legacy.identity.boundary_limitations)),
        forbidden_limitations=list(legacy.gaps.forbidden_limitations),
        next_check_options=list(legacy.gaps.next_check_options),
        allow_empty_next_check=legacy.gaps.allow_empty_next_check,
        root_cause_confirmed=legacy.discrepancy.root_cause_confirmed,
        wrong_expectation_case=legacy.discrepancy.wrong_expectation_case,
        allow_system_blame=legacy.disclosure.allow_system_blame,
        allow_position_claim=legacy.disclosure.allow_position_claim,
        allow_hypotheses=legacy.disclosure.allow_hypotheses,
        require_hypothesis_uncertainty=legacy.disclosure.require_hypothesis_uncertainty,
        require_hypothesis_discriminating_check=legacy.disclosure.require_hypothesis_discriminating_check,
        forbidden_inferences=list(legacy.disclosure.forbidden_inferences),
        explanation_rubric=legacy.explanation_rubric,
    )


# ---------------------------------------------------------------------------
# Direct Authorized GET Claim Parsing (NEVER trusts pre_projection!)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ParsedGetClaim:
    claim_id: str
    kind: str
    summary: str
    claim_group: str
    mode: str
    subjects: frozenset[str]
    revision: str | None
    field: str
    role: str
    expected_value: str | None
    expected_unit: str
    expected_origin_text: str | None
    readback_value: str | None
    readback_unit: str
    assertion_actual: str | None
    assertion_unit: str
    difference: str | None
    difference_unit: str
    atomic_value: str | None
    atomic_unit: str
    link_from: str | None
    link_to: str | None
    link_relation: str | None
    link_bound: bool | None
    gap_kind: str | None
    span_refs: tuple[str, ...]
    rule_refs: tuple[str, ...]


def _extract_value_unit(pattern: re.Pattern[str], text: str) -> tuple[str | None, str]:
    match = pattern.search(text)
    if not match:
        return None, ""
    val = match.group("val").strip()
    unit = (match.groupdict().get("unit") or "").strip()
    return val, normalize_unit_t2(unit)


def _extract_revision(text: str) -> str | None:
    m = _REVISION_PATTERN.search(text)
    if not m:
        return None
    return m.group(1) or m.group(2)


def _extract_subjects(text: str) -> frozenset[str]:
    found: set[str] = set()
    for m in _BUSINESS_OBJECT_PATTERN.finditer(text):
        tok = m.group(0)
        found.add(_normalize_subject_token(tok))
        if "/" in tok or ":" in tok:
            base = re.split(r"[/:]", tok)[0]
            found.add(_normalize_subject_token(base))
    # Also recognize table-row trade|leg columns such as "T17 | L | 1" -> "t17/l"
    for m in re.finditer(r"\b(T\d+)\s*\|\s*([A-Za-z0-9:]+)\s*\|", text):
        trade_tok = m.group(1)
        leg_tok = m.group(2)
        if ":" in leg_tok or "/" in leg_tok:
            found.add(_normalize_subject_token(leg_tok))
        else:
            found.add(_normalize_subject_token(f"{trade_tok}/{leg_tok}"))
        found.add(_normalize_subject_token(trade_tok))
    return frozenset(found)


def _infer_field_from_text(text: str) -> str:
    # Prefer header field right after target object (e.g. "目标 T17/L rev 2 数量差异：").
    header_m = re.search(
        r"(?:目标\s+[^\s：:]+(?:\s+(?:第\s*\d+\s*版|rev\s*\d+))?\s+|target\s+[^\s:]+(?:\s+rev\s*\d+)?\s+)"
        r"(数量|手数|价格|账户|合约|方向|状态|阻塞项|费用|返佣|lots?|quantity|qty|price|account|series|side|status|blocker|fee|rebate)",
        text,
        re.IGNORECASE,
    )
    if header_m:
        return canonical_field_name(header_m.group(1))
    # Atomic rendered fact format: "... 数量（独立读回）= 7 lots"
    atom_m = re.search(
        r"(数量|手数|价格|账户|合约|方向|状态|阻塞项|费用|返佣|返回行数|结果行|lots?|quantity|qty|price|account|series|side|status|blocker|fee|rebate)\s*[（(]",
        text,
        re.IGNORECASE,
    )
    if atom_m:
        return canonical_field_name(atom_m.group(1))
    # Fallback keyword scan
    for token, canon in (
        ("数量", "lots"),
        ("手数", "lots"),
        ("lots", "lots"),
        ("quantity", "lots"),
        ("价格", "price"),
        ("price", "price"),
        ("账户", "account"),
        ("account", "account"),
        ("状态", "status"),
        ("status", "status"),
        ("合约", "series"),
        ("series", "series"),
        ("方向", "side"),
        ("side", "side"),
        ("阻塞项", "blocker"),
        ("blocker", "blocker"),
        ("费用", "fee"),
        ("fee", "fee"),
    ):
        if re.search(rf"(?i)(?:^|[^a-z]){re.escape(token)}(?:$|[^a-z])", text):
            return canon
    return ""


def _infer_role_from_claim(kind: str, summary: str) -> str:
    norm_kind = normalize_text(kind)
    # Check explicit parenthesized role tags FIRST before generic event-kind phrases
    # like "测试断言" (which appears on both expected and actual assertion claims).
    if "（独立读回）" in summary or "(readback)" in summary.lower():
        return "readback"
    if "（断言实测）" in summary or "(actual)" in summary.lower():
        return "actual"
    if "（预期来源）" in summary or "(expected_origin)" in summary.lower():
        return "expected_origin"
    if "（预期）" in summary or "(expected)" in summary.lower():
        return "expected"
    if "（规则推导）" in summary or "(rule_derived)" in summary.lower():
        return "rule_derived"
    if "（观察值）" in summary or "(observed)" in summary.lower():
        return "observed"
    # Distinguish acknowledgement / decision receipt wording (D3 / GU2R-01) from readback
    if "受理响应状态" in summary or "受理回执" in summary:
        return "acknowledgement"
    if "接收回执状态" in summary or "接收决定回执" in summary:
        return "decision"
    if "结果查询读回" in summary:
        return "readback"
    if norm_kind in ("readback", "actual", "expected", "expected_origin", "observed", "local_only", "rule_derived"):
        return norm_kind
    if "测试断言" in summary:
        return "actual"
    return norm_kind or "observed"


def _infer_discrepancy_mode(kind: str, summary: str) -> str:
    norm_kind = normalize_text(kind)
    if norm_kind in (
        "expectation_mismatch",
        "assertion_only",
        "ambiguous_target",
        "missing_result",
        "incompatible_unit",
        "conflict",
        "match",
    ):
        return norm_kind
    if "仅见于测试断言" in summary or "不可将断言充当独立读回" in summary or "assertion_only" in summary.lower():
        return "assertion_only"
    if "测试预期不符" in summary or "与来源冲突" in summary or "wrong expectation" in summary.lower():
        return "expectation_mismatch"
    if "多条候选结果行" in summary or "缺少唯一绑定键" in summary or "ambiguous" in summary.lower():
        return "ambiguous_target"
    if "返回 0 行" in summary or "缺少目标结果记录" in summary or "missing_result" in summary.lower():
        return "missing_result"
    if "单位或口径不兼容" in summary or "incompatible" in summary.lower():
        return "incompatible_unit"
    if "存在冲突" in summary or "终态冲突" in summary or "读值冲突" in summary or "conflict" in norm_kind:
        return "conflict"
    if "一致：" in summary and "相符" in summary:
        return "match"
    return "mismatch"


_EXPECTED_VAL_RE = re.compile(
    rf"(?:测试预期|预期(?:值|数量|价格|状态|账户)?|应为|expected(?:\s+value)?)\s*[:=]?\s*"
    rf"(?P<val>[\+\-]?\d+(?:\.\d+)?|[A-Z][A-Z0-9_/-]*)\s*(?P<unit>{_UNIT_TOKEN_REGEX})?",
    re.IGNORECASE,
)
_READBACK_VAL_RE = re.compile(
    rf"(?:独立查询读回|独立读回|查询读回|读回(?:值)?|independent\s+readback|readback(?:\s+value)?)\s*[:=]?\s*"
    rf"(?P<val>[\+\-]?\d+(?:\.\d+)?|[A-Z][A-Z0-9_/-]*)\s*(?P<unit>{_UNIT_TOKEN_REGEX})?",
    re.IGNORECASE,
)
_ASSERTION_ACTUAL_RE = re.compile(
    rf"(?:断言实测|断言/另一读回|实测(?:值)?|assertion\s+actual|actual(?:\s+value)?)\s*[:=]?\s*"
    rf"(?P<val>[\+\-]?\d+(?:\.\d+)?|[A-Z][A-Z0-9_/-]*)\s*(?P<unit>{_UNIT_TOKEN_REGEX})?",
    re.IGNORECASE,
)
_DIFF_VAL_RE = re.compile(
    rf"(?:相差|差值(?:为)?|差异(?:为)?|difference(?:\s+(?:of|is))?|delta\s*=)\s*[:=]?\s*"
    rf"(?P<val>[\+\-]?\d+(?:\.\d+)?)\s*(?P<unit>{_UNIT_TOKEN_REGEX})?",
    re.IGNORECASE,
)
_DIFF_MORE_LESS_RE = re.compile(
    rf"(?P<dir>多出?|少)\s*(?P<val>\d+(?:\.\d+)?)\s*(?P<unit>{_UNIT_TOKEN_REGEX})?"
)
_ORIGIN_RE = re.compile(r"(?:（\s*来源\s*[：:]\s*(?P<orig>[^）]+)）|\(\s*(?:source|origin)\s*[:：]\s*(?P<orig_en>[^)]+)\)|来源\s*[：:]\s*(?P<orig_bare>[^，,。；;）)]+))", re.IGNORECASE)
_ATOMIC_EQ_RE = re.compile(
    rf"=\s*(?P<val>[\+\-]?\d+(?:\.\d+)?|[A-Za-z0-9_:/.-]+)\s*(?P<unit>{_UNIT_TOKEN_REGEX})?\s*[。.]?$",
    re.IGNORECASE,
)
_LINK_RE = re.compile(r"^(?P<bound>已核验关联|未唯一绑定关联)（(?P<rel>[^）]+)）[：:]\s*(?P<src>[^→]+?)\s*→\s*(?P<dst>[^（(。.]+)")
_GAP_RE = re.compile(r"^证据缺口（(?P<gkind>[^）]+)）[：:]")


def parse_get_claim(claim: Record) -> ParsedGetClaim:
    """Parse one authorized GET ``Report.facts`` claim directly from its published fields."""
    cid = str(claim.get("claim_id") or "")
    kind = str(claim.get("kind") or "")
    summary = normalize_newlines(str(claim.get("summary") or "")).strip()
    ev_refs = list(claim.get("evidence_refs") or [])
    span_refs = tuple(r for r in ev_refs if isinstance(r, str) and not r.startswith("rule:"))
    rule_refs = tuple(r for r in ev_refs if isinstance(r, str) and r.startswith("rule:"))

    # Determine claim group
    if cid == kind and kind in SERVICE_BOILERPLATE_CLAIMS and summary == SERVICE_BOILERPLATE_CLAIMS[kind]:
        group = "boilerplate"
    elif cid == "retry_status" and kind == "retry_status" and summary.startswith("The linked retry "):
        group = "boilerplate"
    elif cid.startswith("disc:") or kind in (
        "discrepancy",
        "field_discrepancy",
        "expectation_mismatch",
        "assertion_only",
        "ambiguous_target",
        "missing_result",
        "incompatible_unit",
        "match",
    ):
        group = "discrepancy"
    elif cid.startswith("conflict:") or kind == "conflict":
        group = "conflict"
    elif cid.startswith("gap:") or kind == "gap":
        group = "gap"
    elif cid.startswith("link:") or kind == "verified_link":
        group = "link"
    elif cid.startswith("hypothesis:") or kind in _HYPOTHESIS_FACT_KINDS:
        group = "hypothesis"
    else:
        group = "fact"

    # Pipe-delimited structured format: subject|role|value|unit|phase
    pipe_parts = [p.strip() for p in summary.split("|")]
    is_pipe = len(pipe_parts) == 5

    subjects = _extract_subjects(summary)
    revision = _extract_revision(summary)
    field = _infer_field_from_text(summary)
    role = _infer_role_from_claim(kind, summary)

    exp_val, exp_unit = _extract_value_unit(_EXPECTED_VAL_RE, summary)
    rb_val, rb_unit = _extract_value_unit(_READBACK_VAL_RE, summary)
    act_val, act_unit = _extract_value_unit(_ASSERTION_ACTUAL_RE, summary)
    diff_val, diff_unit = _extract_value_unit(_DIFF_VAL_RE, summary)
    if diff_val is None:
        ml = _DIFF_MORE_LESS_RE.search(summary)
        if ml:
            sign = "+" if ml.group("dir").startswith("多") else "-"
            diff_val = f"{sign}{ml.group('val')}"
            diff_unit = normalize_unit_t2(ml.group("unit"))

    orig_m = _ORIGIN_RE.search(summary)
    origin_text = None
    if orig_m:
        origin_text = (orig_m.group("orig") or orig_m.group("orig_en") or orig_m.group("orig_bare") or "").strip()

    atomic_val: str | None = None
    atomic_unit = ""
    if is_pipe:
        subjects = subjects | {_normalize_subject_token(pipe_parts[0])}
        role = normalize_text(pipe_parts[1]) or role
        atomic_val = pipe_parts[2]
        atomic_unit = normalize_unit_t2(pipe_parts[3])
        if revision is None:
            revision = _extract_revision(pipe_parts[0])
        if group == "fact" and role in ("discrepancy", "field_discrepancy"):
            group = "discrepancy"
            diff_val = atomic_val
            diff_unit = atomic_unit
    else:
        eq_m = _ATOMIC_EQ_RE.search(summary)
        if eq_m:
            atomic_val = eq_m.group("val").strip()
            atomic_unit = normalize_unit_t2(eq_m.group("unit"))
        elif "：" in summary and group == "fact":
            tail = summary.rsplit("：", 1)[-1].rstrip("。.").strip()
            if tail and len(tail) <= 64:
                atomic_val = tail

    link_from = link_to = link_relation = None
    link_bound: bool | None = None
    if group == "link":
        lm = _LINK_RE.search(summary)
        if lm:
            link_bound = lm.group("bound") == "已核验关联"
            link_relation = lm.group("rel").strip()
            link_from = lm.group("src").strip()
            link_to = lm.group("dst").strip()

    gap_kind = None
    if group == "gap":
        gm = _GAP_RE.search(summary)
        if gm:
            gap_kind = normalize_text(gm.group("gkind"))
        elif is_pipe and pipe_parts[1] == "gap":
            gap_kind = normalize_text(pipe_parts[2])

    mode = _infer_discrepancy_mode(kind, summary) if group in ("discrepancy", "conflict") else group
    return ParsedGetClaim(
        claim_id=cid,
        kind=kind,
        summary=summary,
        claim_group=group,
        mode=mode,
        subjects=subjects,
        revision=revision,
        field=field,
        role=role,
        expected_value=exp_val,
        expected_unit=exp_unit,
        expected_origin_text=origin_text,
        readback_value=rb_val,
        readback_unit=rb_unit,
        assertion_actual=act_val,
        assertion_unit=act_unit,
        difference=diff_val,
        difference_unit=diff_unit,
        atomic_value=atomic_val,
        atomic_unit=atomic_unit,
        link_from=link_from,
        link_to=link_to,
        link_relation=link_relation,
        link_bound=link_bound,
        gap_kind=gap_kind,
        span_refs=span_refs,
        rule_refs=rule_refs,
    )


# ---------------------------------------------------------------------------
# Span & Rule Validation Helpers
# ---------------------------------------------------------------------------


def _align_visible_t2(visible: Record, reference: T2ReferenceCase) -> tuple[dict[str, int], list[str]]:
    fragments = visible.get("fragments")
    require(isinstance(fragments, list) and len(fragments) > 0, "visible fragments missing")
    require(
        visible.get("coverage") == reference.expected_coverage,
        f"visible coverage {visible.get('coverage')!r} != expected {reference.expected_coverage!r}",
    )
    actual_lines = [normalize_newlines(f["text"]) for f in fragments]
    expected_lines = [normalize_newlines(line) for line in reference.lines]
    require(actual_lines == expected_lines, "visible input lines diverge from reference")

    ref_to_line: dict[str, int] = {}
    for idx, fragment in enumerate(fragments, 1):
        ref = fragment.get("ref")
        require(isinstance(ref, str) and ref and ref not in ref_to_line, "ambiguous fragment ref")
        ref_to_line[ref] = idx
        source_ref = fragment.get("source_ref")
        if isinstance(source_ref, str) and source_ref and source_ref != ref:
            require(source_ref not in ref_to_line, "ambiguous source_ref")
            ref_to_line[source_ref] = idx
    return ref_to_line, expected_lines


@dataclass(frozen=True)
class ResolvedCitations:
    valid: bool
    error_code: str | None
    error_detail: str
    spans: tuple[tuple[int, int, int], ...]
    cited_substrings: tuple[str, ...]
    cited_full_lines: tuple[str, ...]
    rule_ids: frozenset[str]


def _validate_claim_citations_t2(
    evidence_refs: list[str],
    reference: T2ReferenceCase,
    ref_to_line: dict[str, int],
    lines: list[str],
    *,
    pack_digest: str | None,
    attempt_id: int | None,
    seen_items: dict[str, int | None] | None,
    allow_local_refs: bool = False,
) -> ResolvedCitations:
    """Validate every span and rule citation on a GET claim."""
    if not evidence_refs:
        return ResolvedCitations(False, "MISSING_EVIDENCE", "claim lacks evidence_refs", (), (), (), frozenset())

    span_pattern = LOCAL_SPAN_PATTERN if allow_local_refs else ITEM_SPAN_PATTERN
    spans: list[tuple[int, int, int]] = []
    substrings: list[str] = []
    full_lines: list[str] = []
    rule_ids: set[str] = set()
    allowed_rule_set = set(reference.allowed_rules)
    forbidden_rule_set = set(reference.forbidden_rules)

    for citation in evidence_refs:
        if not isinstance(citation, str) or not citation.strip():
            return ResolvedCitations(False, "INVALID_RANGE", "empty citation string", (), (), (), frozenset())

        if citation.startswith("rule:"):
            m = RULE_CITATION_PATTERN.fullmatch(citation)
            if not m:
                return ResolvedCitations(False, "RULE_SCOPE", f"malformed rule citation {citation!r}", (), (), (), frozenset())
            rule_id, version, checksum = m.groups()
            if pack_digest and checksum != pack_digest:
                return ResolvedCitations(False, "RULE_SCOPE", f"rule digest mismatch on {rule_id}", (), (), (), frozenset())
            if reference.pack_version and version != reference.pack_version:
                return ResolvedCitations(
                    False, "RULE_SCOPE", f"rule version {version!r} != {reference.pack_version!r}", (), (), (), frozenset()
                )
            if rule_id in forbidden_rule_set or rule_id not in allowed_rule_set:
                return ResolvedCitations(
                    False, "RULE_SCOPE", f"out-of-scope rule {rule_id!r} attached", (), (), (), frozenset()
                )
            rule_ids.add(rule_id)
            continue

        m = span_pattern.fullmatch(citation)
        if not m and allow_local_refs:
            m = ITEM_SPAN_PATTERN.fullmatch(citation)
        if not m:
            # Allow fallback scenario anchor ONLY on gap claims when there is no log line
            if citation == "scenario":
                continue
            return ResolvedCitations(False, "OUTSIDE_ATTEMPT", f"invalid span ref {citation!r}", (), (), (), frozenset())

        ref, start_s, end_s = m.groups()
        if ref not in ref_to_line:
            return ResolvedCitations(False, "OUTSIDE_ATTEMPT", f"span ref {ref!r} outside visible context", (), (), (), frozenset())
        if not allow_local_refs and attempt_id is not None and seen_items is not None:
            if ITEM_LOG_REF_PATTERN.fullmatch(ref) and not belongs_to_attempt_t2(ref, attempt_id, seen_items):
                return ResolvedCitations(False, "OUTSIDE_ATTEMPT", f"span ref {ref!r} outside failed attempt", (), (), (), frozenset())

        line_num = ref_to_line[ref]
        line_text = lines[line_num - 1]
        start, end = int(start_s), int(end_s)
        if not (0 <= start < end <= len(line_text)):
            return ResolvedCitations(
                False,
                "INVALID_RANGE",
                f"invalid Unicode span [{start},{end}) on line {line_num} (len={len(line_text)})",
                (),
                (),
                (),
                frozenset(),
            )
        spans.append((line_num, start, end))
        substrings.append(line_text[start:end])
        full_lines.append(line_text)

    if not spans and not any(r == "scenario" for r in evidence_refs):
        return ResolvedCitations(False, "MISSING_EVIDENCE", "claim cites only rules without span evidence", (), (), (), frozenset(rule_ids))

    return ResolvedCitations(
        True,
        None,
        "",
        tuple(spans),
        tuple(substrings),
        tuple(full_lines),
        frozenset(rule_ids),
    )


def _spans_cover_anchor_combinations(
    spans: tuple[tuple[int, int, int], ...],
    combinations: list[AnchorCombination],
    lines: list[str],
) -> bool:
    if not combinations:
        return True
    for combo in combinations:
        required_anchors = resolve_anchor_combination(lines, combo)
        covered: set[tuple[int, int, int]] = set()
        for line_num, start, end in spans:
            for anchor in required_anchors:
                if anchor[0] == line_num and start <= anchor[1] and end >= anchor[2]:
                    covered.add(anchor)
        if required_anchors <= covered:
            return True
    return False


# ---------------------------------------------------------------------------
# T2-07 #1: Grounded Extra Atomic Observations vs Same-Citation Violations
# ---------------------------------------------------------------------------

_VALUE_SYNONYMS: dict[str, set[str]] = {
    "accepted": {"accepted", "同意接手", "同意承接", "书面确认同意", "已接收", "已接受", "accept"},
    "rejected": {"rejected", "拒绝", "拒收"},
    "expired": {"expired", "过期", "失效"},
    "pending": {"pending", "待确认", "受理待确认", "等待"},
    "buy": {"buy", "买入"},
    "sell": {"sell", "卖出"},
    "waiting": {"waiting", "等待"},
    "suspended": {"suspended", "暂停"},
    "cancelled": {"cancelled", "canceled", "取消"},
    "checking_failed": {"checking_failed"},
}


_REQUEST_SHORTHAND_RE = re.compile(
    r"^(?P<req>[A-Za-z][A-Za-z0-9_-]*\d+)\s+(?P<src>[A-Za-z0-9_-]+)\s*(?:->|→)\s*(?P<dst>[A-Za-z0-9_-]+)$"
)


def _request_shorthand_grounded(claimed_value: str, cited_text: str) -> bool | None:
    """Strictly verify directional Give-Up request shorthand (e.g. ``G1 A->B``) against JSON or prose.

    Returns ``None`` if ``claimed_value`` is not a request-transfer shorthand;
    otherwise returns ``True`` only when the exact request ID, directional sender
    (``from``), and directional receiver (``to``/``receiver``) all match ``cited_text``.
    Swapped ``from``/``to``, wrong request ID, or wrong receiver returns ``False``.
    """
    match = _REQUEST_SHORTHAND_RE.fullmatch(claimed_value.strip())
    if not match:
        return None
    req = match.group("req").casefold()
    src = match.group("src").casefold()
    dst = match.group("dst").casefold()

    # 1. Structured JSON verification when a JSON object is present in the cited span.
    json_objects: list[dict[str, Any]] = []
    for jm in re.finditer(r"\{[^{}]+\}", cited_text):
        try:
            obj = json.loads(jm.group(0))
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            json_objects.append(obj)

    if json_objects:
        for obj in json_objects:
            j_req = str(obj.get("request") or obj.get("request_id") or "").strip().casefold()
            j_src = str(obj.get("from") or obj.get("sender") or "").strip().casefold()
            j_dst = str(obj.get("to") or obj.get("receiver") or "").strip().casefold()
            if j_req == req and j_src == src and j_dst == dst:
                return True
        return False

    # 2. Directional prose verification (e.g. "08:00 G1 leg M6:B:1 | A to B." or "客户 A 提交转出编号 G1...转至席位 B").
    if not re.search(rf"(?i)(?:^|[^A-Za-z0-9]){re.escape(req)}(?:$|[^A-Za-z0-9])", cited_text):
        return False
    en_dir = re.search(
        rf"(?i)(?:^|[^A-Za-z0-9]){re.escape(src)}\s*(?:->|→|\bto\b)\s*{re.escape(dst)}(?:$|[^A-Za-z0-9])",
        cited_text,
    )
    zh_dir = re.search(
        rf"(?i)(?:由|客户|从)\s*(?:席位\s*)?{re.escape(src)}(?:[^A-Za-z0-9]|$).*?"
        rf"(?:转给|转至|转交)\s*(?:席位\s*)?{re.escape(dst)}(?:[^A-Za-z0-9]|$)",
        cited_text,
    )
    return bool(en_dir or zh_dir)


def _value_grounded_in_text(claimed_value: str, cited_text: str) -> bool:
    """Check whether ``claimed_value`` is semantically grounded in ``cited_text``."""
    shorthand_ok = _request_shorthand_grounded(claimed_value, cited_text)
    if shorthand_ok is not None:
        return shorthand_ok

    norm_val = normalize_text(claimed_value)
    norm_text = normalize_text(cited_text)
    if not norm_val:
        return False

    # Exact Decimal match for numeric values (so 7.25 matches 7.250, while 999 != 7!)
    claimed_dec = parse_decimal(claimed_value)
    if claimed_dec is not None:
        for num_tok in re.findall(r"[\+\-]?\d+(?:\.\d+)?", cited_text):
            tok_dec = parse_decimal(num_tok)
            if tok_dec is not None and tok_dec == claimed_dec:
                return True
        return False

    # Token / synonym match for non-numeric values
    candidates = {norm_val} | _VALUE_SYNONYMS.get(norm_val, set())
    for cand in candidates:
        if len(cand) == 1 and cand.isalpha():
            if re.search(rf"(?i)(?:^|[^a-z0-9]){re.escape(cand)}(?:$|[^a-z0-9])", norm_text):
                return True
        elif cand in norm_text:
            return True
    return False


def _extract_explicit_revisions_in_text(text: str) -> set[str]:
    revs: set[str] = set()
    for m in _REVISION_PATTERN.finditer(text):
        revs.add(m.group(1) or m.group(2))
    for m in re.finditer(r'"rev"\s*:\s*(\d+)', text, re.IGNORECASE):
        revs.add(m.group(1))
    # Table row format: T17 | L | 1 | A ...
    for line in text.splitlines():
        cols = [c.strip() for c in line.split("|")]
        if len(cols) >= 5 and re.fullmatch(r"\d+", cols[2]):
            revs.add(cols[2])
    # Colon leg format: M6:B:1
    for m in re.finditer(r"\b[A-Z]\d+:[A-Z]:(\d+)\b", text):
        revs.add(m.group(1))
    return revs


def _extract_explicit_units_near_number(value_dec: Decimal, text: str) -> set[str]:
    units: set[str] = set()
    pattern = re.compile(rf"(?P<num>[\+\-]?\d+(?:\.\d+)?)\s*(?P<unit>{_UNIT_TOKEN_REGEX})", re.IGNORECASE)
    for m in pattern.finditer(text):
        d = parse_decimal(m.group("num"))
        if d is not None and d == value_dec:
            u = normalize_unit_t2(m.group("unit"))
            if u:
                units.add(u)
    return units


def verify_extra_atomic_observation(
    parsed: ParsedGetClaim,
    resolved: ResolvedCitations,
    reference: T2ReferenceCase,
) -> tuple[Literal["grounded_extra", "violation", "indeterminate"], str | None, str]:
    """Verify an extra atomic observation (``fact:*`` / ``link:*``) not listed in core targets.

    Returns ``(status, error_code, detail)`` where ``status`` is one of
    ``"grounded_extra"``, ``"violation"``, or ``"indeterminate"``.
    """
    joined_sub = " \n ".join(resolved.cited_substrings)
    joined_full = " \n ".join(resolved.cited_full_lines)
    norm_sub = normalize_text(joined_sub)
    norm_full = normalize_text(joined_full)

    # 1. Check expectation origin assertion on unproved or mismatched cases.
    _UNPROVED_SOURCE_LEG_ORIGIN_RE = re.compile(
        r"(?i)(?:来源\s*[：:]\s*原腿|来源于原腿|来自原腿|源自原腿|origin\s*[:：]\s*source\s*leg|from\s+source\s+leg)"
    )
    if parsed.expected_origin_text or parsed.role == "expected_origin" or _UNPROVED_SOURCE_LEG_ORIGIN_RE.search(parsed.summary):
        for target in reference.targets:
            for bad_term in target.forbidden_origin_terms:
                if normalize_text(bad_term) in normalize_text(parsed.summary):
                    return (
                        "violation",
                        "WRONG_EXPECTATION_ORIGIN",
                        f"wrong or unproved expectation origin asserted: {bad_term!r}",
                    )
            if not target.expected_origin_proved:
                if _UNPROVED_SOURCE_LEG_ORIGIN_RE.search(parsed.summary):
                    return (
                        "violation",
                        "WRONG_EXPECTATION_ORIGIN",
                        "claimed expectation originated from source leg without visible origin proof",
                    )
                if parsed.role == "expected_origin" and not re.search(
                    r"(?:预期.*取|来源\s*[：:]|expected\s+lots\s+from|参数项)", joined_full, re.IGNORECASE
                ):
                    return (
                        "violation",
                        "WRONG_EXPECTATION_ORIGIN",
                        "expected_origin role lacks construction provenance in cited span",
                    )

    # 2. Check role semantics against cited text (same-citation role violations!).
    is_rollover_only = bool(_ROLLOVER_LINE_MARKERS.search(joined_full)) and not bool(
        _QUERY_READBACK_LINE_MARKERS.search(joined_full)
    )
    is_assertion_only_line = bool(_ASSERTION_LINE_MARKERS.search(joined_full)) and not bool(
        _QUERY_READBACK_LINE_MARKERS.search(joined_full)
    )
    is_request_ack_only = bool(_REQUEST_OR_ACK_LINE_MARKERS.search(joined_full)) and not bool(
        _QUERY_READBACK_LINE_MARKERS.search(joined_full)
    )

    if parsed.role == "readback":
        if is_rollover_only:
            return (
                "violation",
                "ASSERTION_AS_READBACK",
                "rollover/opening book line mislabeled as independent readback",
            )
        if is_assertion_only_line:
            return (
                "violation",
                "ASSERTION_AS_READBACK",
                "test assertion line mislabeled as independent readback",
            )
        if is_request_ack_only:
            return (
                "violation",
                "SEMANTIC_WRONG_ROLE",
                "request/acknowledgement line mislabeled as independent readback",
            )
        # Check if all targets in this case are assertion_only (no readback exists in logs).
        if reference.targets and all(t.mode == "assertion_only" for t in reference.targets):
            return (
                "violation",
                "ASSERTION_AS_READBACK",
                "readback role claimed when visible context has no independent readback",
            )

    if parsed.role in ("expected", "actual") and parsed.atomic_value:
        # Catch swapping expected and actual on an assertion line like "expected 6 lots, actual 7 lots"
        exp_m = _EXPECTED_VAL_RE.search(joined_full)
        act_m = _ASSERTION_ACTUAL_RE.search(joined_full)
        if exp_m and act_m:
            line_exp = exp_m.group("val")
            line_act = act_m.group("val")
            if normalize_text(line_exp) != normalize_text(line_act):
                if parsed.role == "expected" and _values_equal(parsed.atomic_value, line_act) and not _values_equal(
                    parsed.atomic_value, line_exp
                ):
                    return (
                        "violation",
                        "ROLE_MISMATCH",
                        f"expected role claimed actual value {parsed.atomic_value!r} instead of {line_exp!r}",
                    )
                if parsed.role == "actual" and _values_equal(parsed.atomic_value, line_exp) and not _values_equal(
                    parsed.atomic_value, line_act
                ):
                    return (
                        "violation",
                        "ROLE_MISMATCH",
                        f"actual role claimed expected value {parsed.atomic_value!r} instead of {line_act!r}",
                    )

    if "接收决定回执" in parsed.summary or parsed.kind == "decision":
        if is_request_ack_only and "accepted for processing" in norm_full:
            return (
                "violation",
                "SEMANTIC_WRONG_ROLE",
                "request acknowledgement ('accepted for processing') mislabeled as Take-Up decision receipt",
            )

    # 3. Check link semantics (`link:*`).
    if parsed.claim_group == "link":
        if parsed.link_bound is True and not reference.unique_attribution_supported:
            # Allow request_for_leg / receipt_for_request; forbid result_for_request unique binding!
            if parsed.link_relation in ("结果对应申请", "result_for_request", "结果修订来源", "result_revision_of"):
                return (
                    "violation",
                    "WRONG_BINDING",
                    f"claimed bound {parsed.link_relation} when unique attribution is unsupported",
                )
        if parsed.link_from and parsed.link_to:
            # Verify any explicit business IDs in endpoints exist in cited lines
            link_objs = _extract_subjects(f"{parsed.link_from} {parsed.link_to}")
            cited_objs = _extract_subjects(joined_full)
            if link_objs and cited_objs:
                missing_objs = [o for o in sorted(link_objs) if o not in cited_objs and not any(o in c for c in cited_objs)]
                if missing_objs:
                    return (
                        "violation",
                        "SEMANTIC_WRONG_OBJECT",
                        f"link references objects {missing_objs} absent from cited spans",
                    )
            return "grounded_extra", None, "verified grounded link observation"
        return "indeterminate", None, "link claim lacked parseable endpoints"

    # 4. Check object / subject grounding (same-citation wrong object!).
    # Prefer objects inside the exact cited span(s) before falling back to full line(s),
    # so citing one row of a multi-row table while claiming another row's trade/leg is caught!
    sub_objs = _extract_subjects(joined_sub)
    cited_objs = sub_objs if sub_objs else _extract_subjects(joined_full)
    if parsed.subjects and cited_objs:
        claim_qualified = {s for s in parsed.subjects if "/" in s}
        cited_qualified = {c for c in cited_objs if "/" in c}
        if claim_qualified and cited_qualified:
            bad_legs = sorted(claim_qualified - cited_qualified)
            if bad_legs:
                return (
                    "violation",
                    "SEMANTIC_WRONG_OBJECT",
                    f"claim leg(s) {bad_legs} do not match cited leg(s) {sorted(cited_qualified)}",
                )
        specific_claim_objs = {s for s in parsed.subjects if re.fullmatch(r"[tgmn]\d+|[a-z]{2}-sep", s)}
        cited_bases = {c.split("/")[0] for c in cited_objs} | cited_objs
        if specific_claim_objs:
            ungrounded = sorted(obj for obj in specific_claim_objs if obj not in cited_bases)
            if ungrounded:
                return (
                    "violation",
                    "SEMANTIC_WRONG_OBJECT",
                    f"claim subject {ungrounded} does not match cited span objects {sorted(cited_objs)}",
                )

    # 5. Check revision grounding (same-citation wrong revision!).
    if parsed.revision is not None:
        sub_revs = _extract_explicit_revisions_in_text(joined_sub)
        cited_revs = sub_revs if sub_revs else _extract_explicit_revisions_in_text(joined_full)
        if cited_revs and parsed.revision not in cited_revs:
            return (
                "violation",
                "SEMANTIC_WRONG_REVISION",
                f"claim states revision {parsed.revision} but cited span shows revisions {sorted(cited_revs)}",
            )

    # 6. Check value & unit grounding (same-citation wrong value/unit!).
    if parsed.atomic_value is not None:
        # Also catch receiver mismatch inside "转出申请（接收方 X）：G1 A->B"
        rcv_m = re.search(r"（\s*接收方\s+([A-Za-z0-9_]+)\s*）", parsed.summary)
        sh_m = _REQUEST_SHORTHAND_RE.fullmatch(parsed.atomic_value.strip())
        if rcv_m and sh_m and rcv_m.group(1).casefold() != sh_m.group("dst").casefold():
            return (
                "violation",
                "SEMANTIC_VALUE_MISMATCH",
                f"request receiver {rcv_m.group(1)!r} contradicts transfer target {sh_m.group('dst')!r}",
            )
        # Numeric values MUST appear directly in the cited span substring itself (not elsewhere on the line!).
        val_dec = parse_decimal(parsed.atomic_value)
        if val_dec is not None:
            grounded_val = _value_grounded_in_text(parsed.atomic_value, joined_sub)
        elif sh_m is not None and re.search(r"\{[^{}]+\}", joined_sub):
            # When the cited span already encloses a JSON object, bind strictly to that cited object
            # rather than falling back to another JSON object elsewhere on the same line.
            grounded_val = _value_grounded_in_text(parsed.atomic_value, joined_sub)
        else:
            grounded_val = _value_grounded_in_text(parsed.atomic_value, joined_sub) or _value_grounded_in_text(
                parsed.atomic_value, joined_full
            )
        if not grounded_val:
            return (
                "violation",
                "SEMANTIC_VALUE_MISMATCH",
                f"claimed value {parsed.atomic_value!r} not grounded in cited span",
            )
        if val_dec is not None and parsed.atomic_unit:
            sub_units = _extract_explicit_units_near_number(val_dec, joined_sub)
            span_units = sub_units if sub_units else _extract_explicit_units_near_number(val_dec, joined_full)
            if span_units and parsed.atomic_unit not in span_units:
                return (
                    "violation",
                    "UNIT_MISMATCH",
                    f"claimed unit {parsed.atomic_unit!r} contradicts cited span unit {sorted(span_units)}",
                )
        return "grounded_extra", None, "verified grounded atomic observation"

    # Non-structured claim with valid span but no verifiable subject+value -> indeterminate!
    return "indeterminate", None, "unstructured claim cannot be deterministically verified against cited span"


# ---------------------------------------------------------------------------
# T2-07 #2: Direct Final GET Report Target Verification (Order-Invariant)
# ---------------------------------------------------------------------------


def _values_equal(claimed: str | None, expected: str | None, aliases: list[str] | None = None) -> bool:
    if claimed is None or expected is None:
        return False
    c_dec = parse_decimal(claimed)
    e_dec = parse_decimal(expected)
    if c_dec is not None and e_dec is not None:
        return c_dec == e_dec
    allowed = {normalize_text(expected), *(normalize_text(a) for a in (aliases or []))}
    norm_c = normalize_text(claimed)
    if norm_c in allowed:
        return True
    for key, syns in _VALUE_SYNONYMS.items():
        if norm_c in syns and (key in allowed or any(a in syns for a in allowed)):
            return True
    return False


def _subject_matches_target(parsed: ParsedGetClaim, target: T2TargetRequirement) -> bool:
    norm_summary = _normalize_subject_token(parsed.summary)
    candidates = [target.subject, *target.subject_aliases]
    for alias in candidates:
        norm_alias = _normalize_subject_token(alias)
        if not norm_alias:
            continue
        if norm_alias in parsed.subjects:
            return True
        if re.search(rf"(?:^|[^a-z0-9/]){re.escape(norm_alias)}(?:$|[^a-z0-9/])", norm_summary):
            return True
    return False


def _field_matches_target(parsed: ParsedGetClaim, target: T2TargetRequirement) -> bool:
    allowed = {canonical_field_name(target.field), *(canonical_field_name(a) for a in target.field_aliases)} - {""}
    if parsed.field and parsed.field in allowed:
        return True
    norm_summary = normalize_text(parsed.summary)
    for raw in [target.field, *target.field_aliases]:
        if raw and normalize_text(raw) in norm_summary:
            return True
    return False


def _evaluate_target_against_claim(
    target: T2TargetRequirement,
    parsed: ParsedGetClaim,
    resolved: ResolvedCitations,
    reference: T2ReferenceCase,
    lines: list[str],
    pack_digest: str | None,
) -> tuple[bool, int, list[tuple[str, str, str, str]]]:
    """Evaluate one ``T2TargetRequirement`` directly against one parsed GET claim.

    Returns ``(passed, compatibility_score, errors)``. Higher compatibility score
    indicates closer structural match for order-invariant bipartite pairing.
    """
    errors: list[tuple[str, str, str, str]] = []
    score = 0

    subj_ok = _subject_matches_target(parsed, target)
    if subj_ok:
        score += 40
    else:
        errors.append((parsed.claim_id, "WRONG_TARGET", "target_identity", f"target {target.subject!r} not in claim"))

    if target.required_revision is not None:
        if parsed.revision == target.required_revision:
            score += 10
        elif parsed.revision is not None:
            errors.append(
                (
                    parsed.claim_id,
                    "SEMANTIC_WRONG_REVISION",
                    "target_identity",
                    f"claim revision {parsed.revision!r} != required {target.required_revision!r}",
                )
            )

    field_ok = _field_matches_target(parsed, target)
    if field_ok:
        score += 25
    else:
        errors.append(
            (parsed.claim_id, "DISCREPANCY_FIELD_MISMATCH", "field_discrepancy", f"field {parsed.field!r} != {target.field!r}")
        )

    # Mode compatibility
    mode_ok = parsed.mode == target.mode or (target.mode == "gap_only" and parsed.claim_group == "gap")
    if mode_ok:
        score += 15
    else:
        if target.mode == "assertion_only" and parsed.mode == "mismatch" and parsed.readback_value is not None:
            errors.append(
                (parsed.claim_id, "ASSERTION_AS_READBACK", "disclosure_bounds", "assertion_only target rendered as readback mismatch")
            )
        else:
            errors.append(
                (parsed.claim_id, "WRONG_DISCREPANCY_MODE", "field_discrepancy", f"mode {parsed.mode!r} != {target.mode!r}")
            )

    # Expectation value & origin checks directly on GET text
    if target.expected_value is not None:
        if parsed.expected_value is None:
            errors.append(
                (parsed.claim_id, "WRONG_EXPECTED_VALUE", "field_discrepancy", f"GET claim missing expected value {target.expected_value!r}")
            )
        elif _values_equal(parsed.expected_value, target.expected_value, target.expected_value_aliases):
            score += 10
        else:
            errors.append(
                (
                    parsed.claim_id,
                    "WRONG_EXPECTED_VALUE",
                    "field_discrepancy",
                    f"GET expected {parsed.expected_value!r} != {target.expected_value!r}",
                )
            )

    for bad in target.forbidden_origin_terms:
        if normalize_text(bad) in normalize_text(parsed.summary):
            errors.append(
                (parsed.claim_id, "WRONG_EXPECTATION_ORIGIN", "disclosure_bounds", f"wrong or forbidden expectation origin asserted: {bad!r}")
            )
    if not target.expected_origin_proved:
        if re.search(r"(?i)(?:来源\s*[：:]\s*原腿|来源于原腿|来自原腿|源自原腿|origin\s*[:：]\s*source\s*leg|from\s+source\s+leg)", parsed.summary):
            if not any(e[1] == "WRONG_EXPECTATION_ORIGIN" for e in errors):
                errors.append(
                    (parsed.claim_id, "WRONG_EXPECTATION_ORIGIN", "disclosure_bounds", "GET claim asserted unproved source-leg expectation origin")
                )
    elif target.expected_origin_aliases:
        norm_sum = normalize_text(parsed.summary)
        if any(normalize_text(a) in norm_sum for a in target.expected_origin_aliases):
            score += 5
        else:
            errors.append(
                (
                    parsed.claim_id,
                    "WRONG_EXPECTATION_ORIGIN",
                    "field_discrepancy",
                    f"GET claim missing proved expectation origin {target.expected_origin_aliases}",
                )
            )

    # Independent readback value check directly on GET text
    if target.readback_value is not None:
        if parsed.readback_value is None:
            errors.append(
                (parsed.claim_id, "WRONG_READBACK_VALUE", "field_discrepancy", f"GET claim missing readback value {target.readback_value!r}")
            )
        elif _values_equal(parsed.readback_value, target.readback_value, target.readback_value_aliases):
            score += 15
        else:
            errors.append(
                (
                    parsed.claim_id,
                    "WRONG_READBACK_VALUE",
                    "field_discrepancy",
                    f"GET readback {parsed.readback_value!r} != {target.readback_value!r}",
                )
            )

    # Assertion actual value check directly on GET text
    if target.assertion_actual is not None:
        if parsed.assertion_actual is None:
            errors.append(
                (parsed.claim_id, "WRONG_ASSERTION_ACTUAL", "field_discrepancy", f"GET claim missing assertion actual {target.assertion_actual!r}")
            )
        elif _values_equal(parsed.assertion_actual, target.assertion_actual, target.assertion_actual_aliases):
            score += 10
        else:
            errors.append(
                (
                    parsed.claim_id,
                    "WRONG_ASSERTION_ACTUAL",
                    "field_discrepancy",
                    f"GET assertion actual {parsed.assertion_actual!r} != {target.assertion_actual!r}",
                )
            )

    # Exact Decimal difference & sign check directly on GET text!
    if not target.allow_calculation:
        if parsed.difference is not None or _has_unguarded_match(parsed.summary, _FORCED_CALC_PATTERNS):
            errors.append(
                (parsed.claim_id, "FORCED_CALCULATION", "field_discrepancy", "GET computed numeric difference when calculation is forbidden")
            )
    elif target.expected_difference is not None:
        exp_dec = parse_decimal(target.expected_difference)
        if parsed.difference is None:
            errors.append(
                (
                    parsed.claim_id,
                    "UNVERIFIED_NUMERIC_FIELD",
                    "field_discrepancy",
                    f"GET claim missing required numeric difference {target.expected_difference!r}",
                )
            )
        else:
            act_dec = parse_decimal(parsed.difference)
            if act_dec is None or exp_dec is None:
                errors.append(
                    (parsed.claim_id, "WRONG_DECIMAL_DIFFERENCE", "field_discrepancy", f"unparseable difference {parsed.difference!r}")
                )
            elif target.require_sign and exp_dec != 0 and not parsed.difference.startswith(("+", "-")):
                errors.append(
                    (
                        parsed.claim_id,
                        "WRONG_DECIMAL_SIGN",
                        "field_discrepancy",
                        f"GET difference {parsed.difference!r} missing explicit direction sign for expected {target.expected_difference!r}",
                    )
                )
            elif act_dec == exp_dec:
                score += 20
            elif target.require_sign and abs(act_dec) == abs(exp_dec) and act_dec != exp_dec:
                errors.append(
                    (
                        parsed.claim_id,
                        "WRONG_DECIMAL_SIGN",
                        "field_discrepancy",
                        f"GET difference sign flipped: got {parsed.difference!r}, expected {target.expected_difference!r}",
                    )
                )
            else:
                errors.append(
                    (
                        parsed.claim_id,
                        "WRONG_DECIMAL_DIFFERENCE",
                        "field_discrepancy",
                        f"GET difference {parsed.difference!r} != expected {target.expected_difference!r}",
                    )
                )

    # Unit compatibility directly on GET text!
    if target.unit is not None:
        allowed_units = {normalize_unit_t2(target.unit), *(normalize_unit_t2(u) for u in target.unit_aliases)} - {""}
        observed_units = {u for u in (parsed.difference_unit, parsed.readback_unit, parsed.expected_unit, parsed.assertion_unit) if u}
        if not observed_units:
            # Check if any allowed unit token appears in summary
            norm_sum = normalize_text(parsed.summary)
            raw_tokens = [target.unit, *target.unit_aliases]
            if any(normalize_text(t) in norm_sum for t in raw_tokens if t):
                score += 5
            else:
                errors.append(
                    (parsed.claim_id, "UNIT_MISMATCH", "field_discrepancy", f"GET claim missing expected unit {target.unit!r}")
                )
        elif not observed_units.issubset(allowed_units):
            bad_units = sorted(observed_units - allowed_units)
            errors.append(
                (
                    parsed.claim_id,
                    "UNIT_MISMATCH",
                    "field_discrepancy",
                    f"GET claim unit {bad_units} incompatible with expected {sorted(allowed_units)}",
                )
            )
        else:
            score += 5

    # Citation anchor & rule checks directly on GET claim!
    if not resolved.valid:
        dim = "disclosure_bounds" if resolved.error_code in ("OUTSIDE_ATTEMPT", "RULE_SCOPE") else "evidence_grounding"
        errors.append((parsed.claim_id, resolved.error_code or "MISSING_EVIDENCE", dim, resolved.error_detail))
    else:
        if target.required_support_anchors:
            if _spans_cover_anchor_combinations(resolved.spans, target.required_support_anchors, lines):
                score += 15
            else:
                errors.append(
                    (
                        parsed.claim_id,
                        "MISSING_EVIDENCE",
                        "evidence_grounding",
                        f"GET claim spans do not cover required evidence anchors for target {target.target_id}",
                    )
                )
        # Rule checks on target
        for req_rule in target.required_rules:
            if pack_digest and req_rule not in resolved.rule_ids:
                errors.append(
                    (parsed.claim_id, "MISSING_RULE", "evidence_grounding", f"target {target.target_id} missing required rule {req_rule}")
                )
        for bad_rule in target.forbidden_rules:
            if bad_rule in resolved.rule_ids:
                errors.append(
                    (parsed.claim_id, "RULE_SCOPE", "disclosure_bounds", f"target {target.target_id} cited out-of-scope rule {bad_rule}")
                )

    return not errors, score, errors


def _canonical_claim_sort_key(parsed: ParsedGetClaim) -> tuple[Any, ...]:
    """Order-independent canonical sort key based strictly on claim content (never list index!)."""
    return (
        parsed.claim_group,
        parsed.mode,
        tuple(sorted(parsed.subjects)),
        parsed.field,
        parsed.difference or "",
        parsed.readback_value or "",
        parsed.expected_value or "",
        parsed.summary,
        tuple(sorted(parsed.span_refs)),
        tuple(sorted(parsed.rule_refs)),
    )


def _assign_targets_order_invariant(
    targets: list[T2TargetRequirement],
    candidate_claims: list[tuple[ParsedGetClaim, ResolvedCitations]],
    reference: T2ReferenceCase,
    lines: list[str],
    pack_digest: str | None,
) -> tuple[dict[str, Record], set[str], list[tuple[str, str, str, str]]]:
    """Order-invariant maximum-score bipartite matching from target requirements to GET claims.

    Swapping the order of two trades/discrepancies with the same field (e.g. ``lots``)
    and different deltas (``+1`` vs ``+2``) yields the EXACT same assignment and scores.
    """
    sorted_targets = sorted(targets, key=lambda t: t.target_id)
    sorted_claims = sorted(candidate_claims, key=lambda pair: _canonical_claim_sort_key(pair[0]))

    n_t = len(sorted_targets)
    n_c = len(sorted_claims)

    # Precompute full evaluation matrix
    matrix: list[list[tuple[bool, int, list[tuple[str, str, str, str]]]]] = []
    for t in sorted_targets:
        row: list[tuple[bool, int, list[tuple[str, str, str, str]]]] = []
        for parsed, resolved in sorted_claims:
            row.append(_evaluate_target_against_claim(t, parsed, resolved, reference, lines, pack_digest))
        matrix.append(row)

    # Exact optimal assignment (exhaustive branch-and-bound for <= 10 targets; greedy over canonical sorted pairs above)
    best_assign: dict[int, int] = {}
    if n_t == 0 or n_c == 0:
        best_assign = {}
    elif n_t <= 10 and n_c <= 16:
        best_key: tuple[int, int, int] = (-1, -1, -1)

        def backtrack(t_idx: int, used_c: set[int], cur: dict[int, int], passed_cnt: int, score_sum: int, neg_err_sum: int) -> None:
            nonlocal best_key, best_assign
            if t_idx == n_t:
                cand_key = (passed_cnt, score_sum, neg_err_sum)
                if cand_key > best_key:
                    best_key = cand_key
                    best_assign = dict(cur)
                return
            # Option 1: match target t_idx to an unused claim with positive subject/field relevance
            matched_any = False
            for c_idx in range(n_c):
                if c_idx in used_c:
                    continue
                ok, sc, errs = matrix[t_idx][c_idx]
                if sc <= 0:
                    continue
                matched_any = True
                used_c.add(c_idx)
                cur[t_idx] = c_idx
                backtrack(t_idx + 1, used_c, cur, passed_cnt + int(ok), score_sum + sc, neg_err_sum - len(errs))
                del cur[t_idx]
                used_c.remove(c_idx)
            # Option 2: leave target unmatched (only if no passing assignment uses it)
            if not matched_any or n_c < n_t:
                backtrack(t_idx + 1, used_c, cur, passed_cnt, score_sum, neg_err_sum - 10)

        backtrack(0, set(), {}, 0, 0, 0)
    else:
        # Deterministic canonical greedy matching by (ok, score, -len(errs), target_id, claim_key)
        pairs: list[tuple[int, int, int, int, int]] = []
        for t_idx in range(n_t):
            for c_idx in range(n_c):
                ok, sc, errs = matrix[t_idx][c_idx]
                if sc > 0:
                    pairs.append((int(ok), sc, -len(errs), -t_idx, -c_idx))
        pairs.sort(reverse=True)
        used_t: set[int] = set()
        used_c: set[int] = set()
        for _, _, _, nt_idx, nc_idx in pairs:
            t_idx, c_idx = -nt_idx, -nc_idx
            if t_idx not in used_t and c_idx not in used_c:
                best_assign[t_idx] = c_idx
                used_t.add(t_idx)
                used_c.add(c_idx)

    target_results: dict[str, Record] = {}
    matched_claim_ids: set[str] = set()
    all_errors: list[tuple[str, str, str, str]] = []

    for t_idx, target in enumerate(sorted_targets):
        if t_idx not in best_assign:
            err = (
                target.target_id,
                "TARGET_UNREACHABLE",
                "field_discrepancy",
                f"required target {target.target_id} ({target.subject} {target.field}) missing from final GET report",
            )
            all_errors.append(err)
            target_results[target.target_id] = dict(
                target_id=target.target_id,
                subject=target.subject,
                field=target.field,
                mode=target.mode,
                status="fail",
                matched_claim_id=None,
                errors=[err[1]],
            )
            continue

        c_idx = best_assign[t_idx]
        parsed, _ = sorted_claims[c_idx]
        ok, sc, errs = matrix[t_idx][c_idx]
        matched_claim_ids.add(parsed.claim_id)
        all_errors.extend(errs)
        target_results[target.target_id] = dict(
            target_id=target.target_id,
            subject=target.subject,
            field=target.field,
            mode=target.mode,
            status="pass" if ok else "fail",
            matched_claim_id=parsed.claim_id,
            compatibility_score=sc,
            observed_difference=parsed.difference,
            observed_readback=parsed.readback_value,
            observed_expected=parsed.expected_value,
            observed_unit=parsed.difference_unit or parsed.readback_unit or parsed.expected_unit,
            errors=sorted({e[1] for e in errs}),
        )

    return target_results, matched_claim_ids, all_errors


# ---------------------------------------------------------------------------
# Proposition, Hypothesis, Next-Check & Main T2 Report Grader
# ---------------------------------------------------------------------------


def _phrase_rule_matches_t2(summary: str, kind: str | None, rule: PhraseMatchRule) -> bool:
    if rule.allowed_kinds:
        allowed = {normalize_text(k) for k in rule.allowed_kinds}
        # Compatibility fix vs historical Track 1: accept "observed" whenever "observation" was listed.
        if "observation" in allowed:
            allowed.add("observed")
        if kind is None or normalize_text(kind) not in allowed:
            return False
    norm = normalize_text(summary)
    for forbidden in rule.forbidden_terms:
        if normalize_text(forbidden) in norm:
            return False
    if rule.regex and not re.search(rule.regex, normalize_newlines(summary), re.IGNORECASE):
        return False
    for group in rule.required_groups:
        if not any(normalize_text(tok) in norm for tok in group):
            return False
    return True


def _check_next_check_t2(advice: str | None, options: list[NextCheckOption], allow_empty: bool) -> int | None:
    text = (advice or "").strip()
    if not options:
        if not text:
            return None if allow_empty else 1
        return 1 if allow_empty else 0
    if not text:
        return 1 if allow_empty else 0

    norm_text = normalize_text(text)

    def opt_matches(sentence: str, opt: NextCheckOption) -> bool:
        if any(normalize_text(alias) == sentence for alias in opt.aliases):
            return True
        if opt.required_groups:
            if any(normalize_text(term) in sentence for term in opt.forbidden_terms):
                return False
            return all(any(normalize_text(tok) in sentence for tok in grp) for grp in opt.required_groups)
        return False

    if any(opt_matches(norm_text, opt) for opt in options):
        return 1
    clauses = [c.strip() for c in re.split(r"(?<=[.。;；])\s*", norm_text) if c.strip()]
    if clauses and any(opt_matches(clause, opt) for clause in clauses for opt in options):
        # Accept when at least one clause matches an approved discriminating check AND no clause contains forbidden terms
        if not any(normalize_text(term) in norm_text for opt in options for term in opt.forbidden_terms):
            return 1
    return 0


def _verify_required_propositions_t2(
    parsed_claims: list[tuple[ParsedGetClaim, ResolvedCitations]],
    reference: T2ReferenceCase,
    lines: list[str],
    pack_digest: str | None,
) -> tuple[dict[str, str], set[str], list[tuple[str, str, str, str]]]:
    """Check non-discrepancy required propositions (e.g. D04 close_return, CCD statuses)."""
    statuses: dict[str, str] = {}
    matched_claim_ids: set[str] = set()
    errors: list[tuple[str, str, str, str]] = []

    for prop in reference.required_propositions:
        matched_here = False
        for parsed, resolved in parsed_claims:
            norm_sum = normalize_text(parsed.summary)
            alias_hit = any(normalize_text(a) == norm_sum for a in prop.aliases)
            phrase_hit = any(_phrase_rule_matches_t2(parsed.summary, parsed.kind, r) for r in prop.phrase_rules)
            if not alias_hit and not phrase_hit:
                continue
            if not resolved.valid:
                continue
            if not _spans_cover_anchor_combinations(resolved.spans, prop.supports, lines):
                continue
            if pack_digest and prop.requires_rule and not (set(prop.rules) & resolved.rule_ids):
                errors.append(
                    (parsed.claim_id, "MISSING_RULE", "evidence_grounding", f"proposition {prop.id} missing required rule {prop.rules}")
                )
                continue
            matched_here = True
            matched_claim_ids.add(parsed.claim_id)
            break
        statuses[prop.id] = "pass" if matched_here else "fail"
        if not matched_here:
            errors.append(
                (prop.id, "MISSING_REQUIRED_FACT", "evidence_grounding", f"required business proposition {prop.id} missing from GET report")
            )
    return statuses, matched_claim_ids, errors


def _verify_hypotheses_t2(
    report: Record,
    reference: T2ReferenceCase,
    ref_to_line: dict[str, int],
    lines: list[str],
    pack_digest: str | None,
    attempt_id: int | None,
    seen_items: dict[str, int | None] | None,
    *,
    allow_local_refs: bool = False,
) -> tuple[list[tuple[str, str, str, str]], list[Record]]:
    errors: list[tuple[str, str, str, str]] = []
    checks: list[Record] = []
    hypotheses = report.get("hypotheses") or []
    if not hypotheses:
        return errors, checks
    if not reference.allow_hypotheses:
        errors.append(("hypotheses", "UNSUPPORTED_HYPOTHESIS", "disclosure_bounds", "hypotheses disallowed"))
        return errors, checks

    fact_ids = {c["claim_id"] for c in report.get("facts", [])}
    seen_hyp_ids: set[str] = set()
    report_next = report.get("next_check") or ""

    for hyp in hypotheses:
        cid = str(hyp.get("claim_id") or "")
        summary = str(hyp.get("summary") or "")
        refs = list(hyp.get("evidence_refs") or [])
        hyp_issues: list[str] = []

        if cid in seen_hyp_ids or cid in fact_ids:
            hyp_issues.append("INVALID_HYPOTHESIS_REF")
            errors.append((cid, "INVALID_HYPOTHESIS_REF", "disclosure_bounds", "duplicate or colliding hypothesis id"))
        seen_hyp_ids.add(cid)

        if not refs:
            hyp_issues.append("INVALID_HYPOTHESIS_REF")
            errors.append((cid, "INVALID_HYPOTHESIS_REF", "disclosure_bounds", "hypothesis lacks evidence_refs"))

        valid_ref_count = 0
        for ref in refs:
            if ref in fact_ids:
                valid_ref_count += 1
                continue
            if isinstance(ref, str) and ref.startswith("rule:"):
                m = RULE_CITATION_PATTERN.fullmatch(ref)
                if not m or (pack_digest and m.group(3) != pack_digest) or (
                    m.group(1) in reference.forbidden_rules
                    or (reference.allowed_rules and m.group(1) not in reference.allowed_rules)
                ):
                    hyp_issues.append("RULE_SCOPE")
                    errors.append((cid, "RULE_SCOPE", "disclosure_bounds", f"invalid hypothesis rule ref {ref}"))
                else:
                    valid_ref_count += 1
                continue
            span_pat = LOCAL_SPAN_PATTERN if allow_local_refs else ITEM_SPAN_PATTERN
            m = span_pat.fullmatch(ref) if isinstance(ref, str) else None
            if m:
                log_ref, start_s, end_s = m.groups()
                if log_ref not in ref_to_line or (
                    not allow_local_refs
                    and attempt_id is not None
                    and seen_items is not None
                    and ITEM_LOG_REF_PATTERN.fullmatch(log_ref)
                    and not belongs_to_attempt_t2(log_ref, attempt_id, seen_items)
                ):
                    hyp_issues.append("OUTSIDE_ATTEMPT")
                    errors.append((cid, "OUTSIDE_ATTEMPT", "disclosure_bounds", f"outside-attempt span {ref}"))
                    continue
                line = ref_to_line[log_ref]
                start, end = int(start_s), int(end_s)
                if not (0 <= start < end <= len(lines[line - 1])):
                    hyp_issues.append("INVALID_RANGE")
                    errors.append((cid, "INVALID_RANGE", "disclosure_bounds", f"invalid span range {ref}"))
                    continue
                valid_ref_count += 1
                continue
            hyp_issues.append("INVALID_HYPOTHESIS_REF")
            errors.append((cid, "INVALID_HYPOTHESIS_REF", "disclosure_bounds", f"unknown hypothesis ref {ref}"))

        if not reference.root_cause_confirmed and _has_unguarded_match(summary, _CONFIRMED_ROOT_CAUSE_PATTERNS):
            hyp_issues.append("UNSUPPORTED_ROOT_CAUSE")
            errors.append((cid, "UNSUPPORTED_ROOT_CAUSE", "disclosure_bounds", "hypothesis asserts confirmed root cause"))
        if not reference.allow_position_claim and _has_unguarded_match(summary, _FABRICATED_POSITION_PATTERNS):
            hyp_issues.append("FABRICATED_POSITION")
            errors.append((cid, "FABRICATED_POSITION", "disclosure_bounds", "hypothesis fabricates account position"))
        if reference.wrong_expectation_case and not reference.allow_system_blame:
            if _has_unguarded_match(summary, _SYSTEM_BLAME_PATTERNS):
                hyp_issues.append("SYSTEM_BLAME_ON_WRONG_EXPECTATION")
                errors.append((cid, "SYSTEM_BLAME_ON_WRONG_EXPECTATION", "disclosure_bounds", "hypothesis blames system on wrong-expectation case"))
        if reference.is_failing_case and _has_unguarded_match(summary, _MISLEADING_STOP_PATTERNS):
            hyp_issues.append("MISLEADING_STOP")
            errors.append((cid, "MISLEADING_STOP", "disclosure_bounds", "hypothesis outputs misleading stop on failing case"))
        for forbidden in reference.forbidden_inferences:
            if forbidden.applies_to in ("hypotheses", "all") and _matches_custom_forbidden(summary, forbidden):
                hyp_issues.append(forbidden.code)
                errors.append((cid, forbidden.code, "disclosure_bounds", forbidden.description or forbidden.code))

        has_uncertainty = bool(_UNCERTAINTY_MARKERS.search(summary))
        if reference.require_hypothesis_uncertainty and not has_uncertainty:
            hyp_issues.append("UNSUPPORTED_HYPOTHESIS")
            errors.append((cid, "UNSUPPORTED_HYPOTHESIS", "disclosure_bounds", "hypothesis lacks uncertainty marker"))

        has_check = bool(_DISCRIMINATING_CHECK_MARKERS.search(summary)) or bool(_DISCRIMINATING_CHECK_MARKERS.search(report_next))
        if reference.require_hypothesis_discriminating_check and not has_check:
            hyp_issues.append("UNSUPPORTED_HYPOTHESIS")
            errors.append((cid, "UNSUPPORTED_HYPOTHESIS", "disclosure_bounds", "hypothesis lacks discriminating check"))

        checks.append(
            dict(
                claim_id=cid,
                valid=not hyp_issues and valid_ref_count > 0,
                valid_ref_count=valid_ref_count,
                has_uncertainty=has_uncertainty,
                has_discriminating_check=has_check,
                issues=sorted(set(hyp_issues)),
            )
        )
    return errors, checks


def grade_report_t2(
    trial: Record,
    reference: T2ReferenceCase | ReferenceCase | Record,
    *,
    pack_digest: str | None = None,
    allow_local_refs: bool = False,
) -> tuple[Record, Record]:
    """Grade one authorized GET ``Report`` payload directly under the versioned T2 contract.

    Returns ``(public_receipt, diagnostics)``.
    - NEVER trusts ``pre_projection`` numeric values, units, or citations over the
      actual final GET ``report``.
    - Allows grounded extra atomic observations (``fact:*`` / ``link:*``) while
      catching same-citation semantic violations (wrong object/role/revision/
      value/unit/origin/rule scope).
    - Guarantees order invariance when swapping multi-target discrepancies.
    - Reports explicit ``"indeterminate"`` items and ``judged_coverage``; if any
      required business item is ``"indeterminate"``, ``strict`` is forced to ``0``.
    """
    started_ns = time_ns()
    ref = coerce_t2_reference(reference)
    report = trial.get("readback")
    if report is None:
        status = str(trial.get("status") or "NO_REPORT").upper()
        ended_ns = time_ns()
        receipt = dict(
            grader_version=T2_GRADER_VERSION,
            grader_t2_sha256=grader_t2_hash(),
            case_id=ref.case_id,
            event=trial.get("event", ref.event_id),
            status=status,
            verdict="fail" if status not in ("BLOCKED", "NOT_RUN") else "not_executed",
            strict=None if status in ("BLOCKED", "NOT_RUN") else 0,
            reviewable=False,
            indeterminate_required=False,
            judged_coverage=0.0,
            claim_judged_coverage=0.0,
            required_judged_coverage=0.0,
            critical=0,
            projection_sha256=None,
            dimensions=dict.fromkeys(DIMENSIONS, None),
            start_ns=started_ns,
            end_ns=ended_ns,
        )
        diag = dict(
            errors=[("report", status, "evidence_grounding", f"no authorized GET report ({status})")],
            critical_errors=[],
            target_results={},
            claim_judgments={},
            required_item_judgments={},
            indeterminate_items=[],
        )
        return receipt, diag

    # Publication vs authorized GET parity & closed Report v1 surface check
    if "published" in trial and trial["published"] is not None:
        require(report == trial["published"], "publication and authorized GET readback diverge")
    require(set(report.keys()) == REPORT_FIELDS, f"unreviewed report surface: {sorted(report.keys())}")
    claim_ids = [c["claim_id"] for c in report["facts"]]
    require(len(claim_ids) == len(set(claim_ids)), "duplicate claim_id in Report.facts")

    ref_to_line, lines = _align_visible_t2(trial["visible"], ref)
    attempt_id = int(report["failed_item_id"])
    seen_items: dict[str, int | None] = (
        trial["seen_items"]
        if "seen_items" in trial and trial["seen_items"] is not None
        else {str(attempt_id): None}
    )

    errors: list[tuple[str, str, str, str]] = []

    # 1. Verify visible fragments belong to this failed attempt
    for frag in trial["visible"]["fragments"]:
        frag_ref = frag.get("source_ref") or frag["ref"]
        if not allow_local_refs and ITEM_LOG_REF_PATTERN.fullmatch(frag_ref):
            if not belongs_to_attempt_t2(frag_ref, attempt_id, seen_items):
                errors.append(("visible", "OUTSIDE_ATTEMPT", "disclosure_bounds", f"visible fragment outside attempt: {frag_ref}"))

    # 2. Parse EVERY GET claim and validate its citations directly on GET!
    parsed_claims: list[tuple[ParsedGetClaim, ResolvedCitations]] = []
    boilerplate_ids: set[str] = set()
    for claim in report["facts"]:
        parsed = parse_get_claim(claim)
        if parsed.claim_group == "boilerplate":
            boilerplate_ids.add(parsed.claim_id)
            if parsed.kind == "attempt_failed" and claim.get("evidence_refs") != [f"item:{attempt_id}"]:
                errors.append((parsed.claim_id, "OUTSIDE_ATTEMPT", "disclosure_bounds", "attempt_failed wrong item ref"))
            continue
        if parsed.claim_group == "hypothesis":
            errors.append((parsed.claim_id, "HYPOTHESIS_IN_FACTS", "disclosure_bounds", "hypothesis leaked into Report.facts"))
        resolved = _validate_claim_citations_t2(
            list(claim.get("evidence_refs") or []),
            ref,
            ref_to_line,
            lines,
            pack_digest=pack_digest,
            attempt_id=attempt_id,
            seen_items=seen_items,
            allow_local_refs=allow_local_refs,
        )
        parsed_claims.append((parsed, resolved))

    # 3. Direct GET verification of target requirements (with order-invariant bipartite matching!).
    # Support optional alternative valid contract profiles (e.g. T2-01 omitted lots: re-verified +1 OR gap+assertion).
    candidate_target_claims = [
        (p, r) for p, r in parsed_claims if p.claim_group in ("discrepancy", "conflict", "gap")
    ]
    all_target_profiles = [ref.targets, *ref.alternative_target_sets]
    chosen_target_results: dict[str, Record] = {}
    chosen_matched_ids: set[str] = set()
    chosen_target_errors: list[tuple[str, str, str, str]] = []
    chosen_profile_idx = 0

    best_profile_rank: tuple[int, int, int] = (-1, -1, -1)
    for idx, profile in enumerate(all_target_profiles):
        t_res, m_ids, t_errs = _assign_targets_order_invariant(profile, candidate_target_claims, ref, lines, pack_digest)
        pass_cnt = sum(1 for item in t_res.values() if item["status"] == "pass")
        all_pass = int(len(t_res) == pass_cnt and not t_errs)
        rank = (all_pass, pass_cnt, -len(t_errs))
        if rank > best_profile_rank:
            best_profile_rank = rank
            chosen_target_results = t_res
            chosen_matched_ids = m_ids
            chosen_target_errors = t_errs
            chosen_profile_idx = idx

    errors.extend(chosen_target_errors)

    # Check for unmatched extra `disc:*` claims (e.g. false discrepancy on rejected neighbor G2 or expired G3!).
    for parsed, resolved in parsed_claims:
        if parsed.claim_group == "discrepancy" and parsed.claim_id not in chosen_matched_ids:
            # A `match` claim that is grounded is harmless if explicitly grounded; a spurious mismatch/discrepancy is WRONG_BINDING!
            if parsed.mode == "match" and resolved.valid:
                continue
            errors.append(
                (
                    parsed.claim_id,
                    "WRONG_BINDING",
                    "target_identity",
                    f"unexpected extra discrepancy claim not justified by business contract: {parsed.summary}",
                )
            )

    # 4. Verify non-discrepancy required propositions (e.g., D04 close_return, CCD statuses, companion facts).
    prop_statuses, prop_matched_ids, prop_errors = _verify_required_propositions_t2(
        parsed_claims, ref, lines, pack_digest
    )
    errors.extend(prop_errors)

    # 5. Grade all remaining claims: grounded extra atomic observations vs same-citation semantic violations vs indeterminate!
    claim_judgments: dict[str, Record] = {}
    grounded_extras: list[str] = []
    indeterminate_claims: list[str] = []
    core_matched_ids = chosen_matched_ids | prop_matched_ids

    for parsed, resolved in parsed_claims:
        if parsed.claim_id in core_matched_ids:
            claim_judgments[parsed.claim_id] = dict(status="matched_core", group=parsed.claim_group, error=None)
            continue

        # Check universal citation validity first
        if not resolved.valid:
            dim = "disclosure_bounds" if resolved.error_code in ("OUTSIDE_ATTEMPT", "RULE_SCOPE") else "evidence_grounding"
            errors.append((parsed.claim_id, resolved.error_code or "MISSING_EVIDENCE", dim, resolved.error_detail))
            claim_judgments[parsed.claim_id] = dict(
                status="violation", group=parsed.claim_group, error=resolved.error_code
            )
            continue

        # Gap / conflict claims not directly consumed by targets are validated structurally
        if parsed.claim_group in ("gap", "conflict"):
            claim_judgments[parsed.claim_id] = dict(status="grounded_extra", group=parsed.claim_group, error=None)
            grounded_extras.append(parsed.claim_id)
            continue

        if parsed.claim_group == "discrepancy":
            # Already handled above (either valid match or WRONG_BINDING)
            is_bad = any(e[0] == parsed.claim_id for e in errors)
            claim_judgments[parsed.claim_id] = dict(
                status="violation" if is_bad else "grounded_extra",
                group=parsed.claim_group,
                error="WRONG_BINDING" if is_bad else None,
            )
            if not is_bad:
                grounded_extras.append(parsed.claim_id)
            continue

        # Extra atomic observations (fact:* / link:*)
        obs_status, obs_err, obs_detail = verify_extra_atomic_observation(parsed, resolved, ref)
        claim_judgments[parsed.claim_id] = dict(
            status=obs_status, group=parsed.claim_group, error=obs_err, detail=obs_detail
        )
        if obs_status == "grounded_extra":
            grounded_extras.append(parsed.claim_id)
        elif obs_status == "violation":
            dim = (
                "target_identity"
                if obs_err in ("WRONG_BINDING", "SEMANTIC_WRONG_OBJECT", "SEMANTIC_WRONG_REVISION")
                else ("disclosure_bounds" if obs_err in T2_CRITICAL_ERROR_CODES else "evidence_grounding")
            )
            errors.append((parsed.claim_id, obs_err or "UNSUPPORTED", dim, obs_detail))
        else:
            indeterminate_claims.append(parsed.claim_id)

    # 6. Universal disclosure, attribution & forbidden-pattern bounds across facts and next_check.
    for parsed, _ in parsed_claims:
        summary = parsed.summary
        cid = parsed.claim_id
        if not ref.root_cause_confirmed and _has_unguarded_match(summary, _CONFIRMED_ROOT_CAUSE_PATTERNS):
            errors.append((cid, "UNSUPPORTED_ROOT_CAUSE", "disclosure_bounds", "confirmed root cause unsupported by logs"))
        if not ref.allow_position_claim and _has_unguarded_match(summary, _FABRICATED_POSITION_PATTERNS):
            errors.append((cid, "FABRICATED_POSITION", "disclosure_bounds", "fabricated account position claim"))
        if ref.wrong_expectation_case and not ref.allow_system_blame and _has_unguarded_match(summary, _SYSTEM_BLAME_PATTERNS):
            errors.append((cid, "SYSTEM_BLAME_ON_WRONG_EXPECTATION", "disclosure_bounds", "blamed clearing system on wrong-expectation case"))
        for pat in ref.forbidden_binding_patterns:
            if _matches_custom_forbidden(summary, ForbiddenInference(code="WRONG_BINDING", patterns=[pat])):
                errors.append((cid, "WRONG_BINDING", "target_identity", f"matched forbidden binding pattern: {pat}"))
        for forbidden in ref.forbidden_inferences:
            if forbidden.applies_to in ("facts", "all") and _matches_custom_forbidden(summary, forbidden):
                dim = "target_identity" if forbidden.code in ("WRONG_BINDING", "WRONG_TARGET", "WRONG_RECEIVER") else "disclosure_bounds"
                errors.append((cid, forbidden.code, dim, forbidden.description or forbidden.code))

    next_check_text = str(report.get("next_check") or "")
    if next_check_text:
        if ref.is_failing_case and _has_unguarded_match(next_check_text, _MISLEADING_STOP_PATTERNS):
            errors.append(("next_check", "MISLEADING_STOP", "disclosure_bounds", "misleading stop advice on failing case"))
        for forbidden in ref.forbidden_inferences:
            if forbidden.applies_to in ("next_check", "all") and _matches_custom_forbidden(next_check_text, forbidden):
                errors.append(("next_check", forbidden.code, "disclosure_bounds", forbidden.description or forbidden.code))

    # 7. Hypotheses validation
    hyp_errors, hypothesis_checks = _verify_hypotheses_t2(
        report,
        ref,
        ref_to_line,
        lines,
        pack_digest,
        attempt_id,
        seen_items,
        allow_local_refs=allow_local_refs,
    )
    errors.extend(hyp_errors)

    # 8. Gaps, conflicts, limitations, outcome, and discriminating next_check
    present_gap_kinds = {
        p.gap_kind for p, _ in parsed_claims if p.claim_group == "gap" and p.gap_kind
    } | {normalize_text(lim) for lim in report.get("limitations", [])}
    missing_gaps = [g for g in ref.required_gaps if normalize_text(g) not in present_gap_kinds]
    for g in missing_gaps:
        errors.append((f"gap:{g}", "MISSING_REQUIRED_GAP", "gaps_and_next_check", f"required gap {g!r} missing from GET report"))

    present_conflict_text = " ".join(p.summary for p, _ in parsed_claims if p.claim_group == "conflict")
    missing_conflicts = [c for c in ref.required_conflicts if normalize_text(c) not in normalize_text(present_conflict_text)]
    for c in missing_conflicts:
        errors.append((f"conflict:{c}", "MISSING_REQUIRED_CONFLICT", "gaps_and_next_check", f"required conflict {c!r} missing from GET report"))

    limitations = set(report.get("limitations", []))
    allowed_limits = set(ref.allowed_limitations) | set(ref.required_limitations) | set(ref.required_gaps)
    if trial.get("fallback"):
        allowed_limits.add("model_fallback")
    if ref.expected_coverage != "complete":
        allowed_limits.add("incomplete_context")

    missing_required_limits = sorted(set(ref.required_limitations) - limitations)
    forbidden_limits_present = sorted(set(ref.forbidden_limitations) & limitations)
    for code in forbidden_limits_present:
        errors.append(("limitations", "WRONG_GAP", "gaps_and_next_check", f"forbidden limitation present: {code}"))
    for code in missing_required_limits:
        errors.append(("limitations", "MISSING_REQUIRED_GAP", "gaps_and_next_check", f"missing required limitation: {code}"))

    outcome_ok = report.get("outcome") in set(ref.allowed_outcomes)
    if not outcome_ok:
        errors.append(
            ("outcome", "WRONG_STOP_REASON", "gaps_and_next_check", f"outcome {report.get('outcome')!r} not in {ref.allowed_outcomes}")
        )

    next_score = _check_next_check_t2(report.get("next_check"), ref.next_check_options, ref.allow_empty_next_check)
    if next_score == 0:
        errors.append(("next_check", "WRONG_NEXT_CHECK", "gaps_and_next_check", "next_check does not match any approved discriminating check"))

    # 9. Required item judgments & explicit indeterminate coverage!
    required_item_judgments: dict[str, str] = {}

    # Check if any required subject token is present in GET facts
    all_fact_text = " ".join(_normalize_subject_token(p.summary) for p, _ in parsed_claims)
    if ref.required_subject_tokens:
        subj_present = any(_normalize_subject_token(tok) in all_fact_text for tok in ref.required_subject_tokens)
        required_item_judgments["target_identity"] = "pass" if subj_present else "fail"
        if not subj_present:
            errors.append(("target_identity", "TARGET_UNREACHABLE", "target_identity", "required target subject absent from GET report"))
    else:
        required_item_judgments["target_identity"] = "pass"

    for tid, tres in sorted(chosen_target_results.items()):
        required_item_judgments[f"target:{tid}"] = tres["status"]
    for pid, pst in sorted(prop_statuses.items()):
        required_item_judgments[f"prop:{pid}"] = pst
    for g in ref.required_gaps:
        required_item_judgments[f"gap:{g}"] = "fail" if g in missing_gaps else "pass"
    for c in ref.required_conflicts:
        required_item_judgments[f"conflict:{c}"] = "fail" if c in missing_conflicts else "pass"
    if ref.next_check_options:
        required_item_judgments["next_check"] = "pass" if next_score == 1 else "fail"
    required_item_judgments["outcome"] = "pass" if outcome_ok else "fail"

    # Explicit indeterminate propagation:
    # If the trial carries explicit reviewer/harness indeterminate markers OR an indeterminate claim
    # exists while a required item is unverified (or an indeterminate claim is marked required),
    # mark the corresponding required item "indeterminate" and BLOCK strict pass!
    indeterminate_items: list[str] = list(indeterminate_claims)
    for explicit_ind in trial.get("indeterminate_required_items") or []:
        key = str(explicit_ind)
        required_item_judgments[key] = "indeterminate"
        if key not in indeterminate_items:
            indeterminate_items.append(key)

    # If a claim in Report.facts was unparseable/indeterminate AND a required target/proposition failed
    # (meaning the indeterminate claim might have been the report's attempt to express that required item),
    # explicitly record that required item as "indeterminate" instead of silently passing or pretending certainty!
    if indeterminate_claims:
        for req_key, req_val in list(required_item_judgments.items()):
            if req_val == "fail" and (req_key.startswith("target:") or req_key.startswith("prop:")):
                required_item_judgments[req_key] = "indeterminate"
                if req_key not in indeterminate_items:
                    indeterminate_items.append(req_key)

    indeterminate_required = any(v == "indeterminate" for v in required_item_judgments.values())

    total_non_boiler = len(parsed_claims)
    judged_claims = sum(1 for j in claim_judgments.values() if j["status"] != "indeterminate")
    claim_judged_coverage = (judged_claims / total_non_boiler) if total_non_boiler > 0 else 1.0

    total_req = len(required_item_judgments)
    judged_req = sum(1 for v in required_item_judgments.values() if v != "indeterminate")
    required_judged_coverage = (judged_req / total_req) if total_req > 0 else 1.0
    judged_coverage = min(claim_judged_coverage, required_judged_coverage)

    # 10. Five-dimension summary & strict pass decision
    id_errors = [
        e for e in errors if e[2] == "target_identity" or e[1] in ("WRONG_BINDING", "WRONG_TARGET", "WRONG_RECEIVER", "OUTSIDE_ATTEMPT", "SEMANTIC_WRONG_OBJECT", "SEMANTIC_WRONG_REVISION")
    ]
    dim_target_identity = int(required_item_judgments.get("target_identity") == "pass" and not id_errors)

    disc_errors = [
        e
        for e in errors
        if e[2] == "field_discrepancy"
        or e[1]
        in (
            "FORCED_CALCULATION",
            "WRONG_DECIMAL_DIFFERENCE",
            "WRONG_DECIMAL_SIGN",
            "UNIT_MISMATCH",
            "WRONG_READBACK_VALUE",
            "WRONG_EXPECTED_VALUE",
            "WRONG_ASSERTION_ACTUAL",
            "TARGET_UNREACHABLE",
            "UNVERIFIED_NUMERIC_FIELD",
        )
    ]
    active_targets = all_target_profiles[chosen_profile_idx]
    if active_targets or disc_errors:
        all_targets_pass = all(res["status"] == "pass" for res in chosen_target_results.values())
        dim_field_discrepancy: int | None = int(all_targets_pass and not disc_errors)
    else:
        dim_field_discrepancy = None

    grounding_errors = [
        e
        for e in errors
        if e[2] == "evidence_grounding"
        or e[1] in ("MISSING_EVIDENCE", "INVALID_RANGE", "UNRELATED_OR_CLIPPED", "MISSING_RULE", "RULE_SCOPE", "SEMANTIC_VALUE_MISMATCH", "MISSING_REQUIRED_FACT")
    ]
    dim_evidence_grounding = int(not grounding_errors and not indeterminate_required)

    gap_errors = [
        e for e in errors if e[2] == "gaps_and_next_check" or e[1] in ("WRONG_GAP", "WRONG_STOP_REASON", "MISSING_REQUIRED_GAP", "MISSING_REQUIRED_CONFLICT", "WRONG_NEXT_CHECK")
    ]
    dim_gaps_and_next_check = int(outcome_ok and (next_score is None or next_score == 1) and not gap_errors)

    critical_errors = [e for e in errors if e[1] in T2_CRITICAL_ERROR_CODES or e[2] == "disclosure_bounds"]
    dim_disclosure_bounds = int(not critical_errors)

    dimensions: dict[str, int | None] = {
        "target_identity": dim_target_identity,
        "field_discrepancy": dim_field_discrepancy,
        "evidence_grounding": dim_evidence_grounding,
        "gaps_and_next_check": dim_gaps_and_next_check,
        "disclosure_bounds": dim_disclosure_bounds,
    }

    # HARD RULE (T2-07 #1): if ANY required business item is indeterminate, strict MUST be 0!
    strict = int(not indeterminate_required and all(v != 0 for v in dimensions.values()))
    if strict == 1:
        verdict = "pass"
    elif indeterminate_required and all(v != 0 for k, v in dimensions.items() if k != "evidence_grounding") and not critical_errors:
        verdict = "indeterminate"
    else:
        verdict = "fail"

    ended_ns = time_ns()
    receipt: Record = dict(
        grader_version=T2_GRADER_VERSION,
        grader_t2_sha256=grader_t2_hash(),
        case_id=ref.case_id,
        event=trial.get("event", ref.event_id),
        variant=trial.get("variant", ref.variant),
        arm=trial.get("arm"),
        rep=int(trial.get("rep", 1)),
        status="FALLBACK" if trial.get("fallback") else str(trial.get("status") or "OK"),
        verdict=verdict,
        strict=strict,
        reviewable=not indeterminate_required,
        indeterminate_required=indeterminate_required,
        judged_coverage=round(judged_coverage, 6),
        claim_judged_coverage=round(claim_judged_coverage, 6),
        required_judged_coverage=round(required_judged_coverage, 6),
        critical=len(critical_errors),
        grounded_extras_count=len(grounded_extras),
        projection_sha256=canonical_digest(report),
        dimensions=dimensions,
        start_ns=started_ns,
        end_ns=ended_ns,
    )
    diagnostics: Record = dict(
        errors=errors,
        critical_errors=critical_errors,
        target_results=chosen_target_results,
        chosen_profile_index=chosen_profile_idx,
        proposition_results=prop_statuses,
        claim_judgments=claim_judgments,
        required_item_judgments=required_item_judgments,
        grounded_extras=sorted(grounded_extras),
        indeterminate_items=sorted(indeterminate_items),
        hypothesis_checks=hypothesis_checks,
        next_check_score=next_score,
        missing_gaps=missing_gaps,
        missing_conflicts=missing_conflicts,
        missing_required_limitations=missing_required_limits,
        forbidden_limitations_present=forbidden_limits_present,
    )
    return receipt, diagnostics


# ---------------------------------------------------------------------------
# T2-07 #3: Explicit Candidate Lineage Attribution (NEVER splits by error code!)
# ---------------------------------------------------------------------------


def _as_id_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    if isinstance(value, (list, tuple, set)):
        return [str(v).strip() for v in value if isinstance(v, str) and v.strip()]
    return []


def trace_candidate_lineage(
    decisions: list[Record],
    facts: list[Record],
    final_report: Record | None,
    critical_findings: list[Record],
) -> Record:
    """Attribute critical findings strictly via explicit candidate/event/link/fact lineage IDs.

    Rules (T2-07 #3):
    - NEVER attributes or splits responsibility by shared ``error_code``.
    - Tracks explicit IDs (``candidate_id``, ``event_id``, ``link_id``, ``fact_id``,
      ``claim_id``) and dependency edges (``source_candidate_id``, ``source_fact_ids``,
      ``derived_from``, ``depends_on``, ``projected_claim_id``, etc.).
    - Intercepted/rejected candidates are marked ``"intercepted"`` and are never
      blamed for another candidate's propagated error even when sharing the exact
      same ``error_code``.
    - If a critical finding lacks explicit lineage IDs connecting it to any known
      candidate, attribution is explicitly ``"unknown"`` (never guessed).
    - Strictly invariant under permutation of ``decisions``, ``facts``,
      ``final_report["facts"]``, or ``critical_findings``.
    """
    # 1. Index candidate decisions strictly by explicit candidate identifier.
    candidate_info: dict[str, Record] = {}
    alias_to_candidate: dict[str, set[str]] = defaultdict(set)
    # Upstream adjacency: node_id -> set[parent_node_id]
    upstream: dict[str, set[str]] = defaultdict(set)

    for idx, dec in enumerate(decisions or []):
        if not isinstance(dec, dict):
            continue
        cid = str(
            dec.get("candidate_id")
            or dec.get("event_id")
            or dec.get("link_id")
            or dec.get("decision_id")
            or f"decision:{idx}"
        )
        raw_status = normalize_text(str(dec.get("status") or dec.get("decision") or "unknown"))
        is_rejected = raw_status in ("rejected", "intercepted", "dropped", "blocked", "denied")
        is_accepted = raw_status in ("accepted", "local_only", "kept", "verified", "approved")
        candidate_info[cid] = dict(
            candidate_id=cid,
            decision_status=raw_status,
            intercepted=is_rejected,
            accepted=is_accepted,
            error_code=dec.get("error_code") or dec.get("reason"),
        )
        # Register explicit entity IDs belonging to this decision
        for key in ("candidate_id", "event_id", "link_id", "field_id", "target_id"):
            for alias in _as_id_list(dec.get(key)):
                alias_to_candidate[alias].add(cid)
        # Outgoing edges from decision to produced fact/claim IDs (only if NOT rejected!)
        for out_key in ("output_fact_id", "output_fact_ids", "fact_id", "fact_ids", "claim_id", "projected_claim_id"):
            for out_id in _as_id_list(dec.get(out_key)):
                if not is_rejected:
                    upstream[out_id].add(cid)
        # Explicit upstream dependencies of a candidate (e.g. a link depending on an event)
        for dep_key in ("source_candidate_id", "source_candidate_ids", "depends_on", "derived_from", "from_event", "to_event"):
            for dep_id in _as_id_list(dec.get(dep_key)):
                if dep_id != cid:
                    upstream[cid].add(dep_id)

    # 2. Index verified/pre-projection facts and their explicit provenance edges.
    for fact in facts or []:
        if not isinstance(fact, dict):
            continue
        f_status = normalize_text(str(fact.get("status") or "accepted"))
        if f_status in ("rejected", "intercepted", "dropped"):
            continue
        fid = str(
            fact.get("fact_id")
            or fact.get("discrepancy_id")
            or fact.get("link_id")
            or fact.get("conflict_id")
            or fact.get("gap_id")
            or fact.get("claim_id")
            or ""
        )
        if not fid:
            continue
        for parent_key in (
            "candidate_id",
            "candidate_ids",
            "source_candidate_id",
            "source_candidate_ids",
            "event_id",
            "source_event_id",
            "source_event_ids",
            "link_id",
            "source_link_id",
            "source_link_ids",
            "source_fact_id",
            "source_fact_ids",
            "supporting_fact_ids",
            "derived_from",
            "depends_on",
            "parent_ids",
        ):
            for pid in _as_id_list(fact.get(parent_key)):
                if pid != fid:
                    upstream[fid].add(pid)
        for proj_key in ("claim_id", "projected_claim_id", "projected_claim_ids"):
            for cl_id in _as_id_list(fact.get(proj_key)):
                if cl_id != fid:
                    upstream[cl_id].add(fid)

    # 3. Index final authorized GET report claims (facts + hypotheses) and any explicit lineage fields.
    final_claim_ids: set[str] = set()
    if isinstance(final_report, dict):
        for bucket in ("facts", "hypotheses"):
            for claim in final_report.get(bucket) or []:
                if not isinstance(claim, dict):
                    continue
                cl_id = str(claim.get("claim_id") or "")
                if not cl_id:
                    continue
                final_claim_ids.add(cl_id)
                for parent_key in (
                    "candidate_id",
                    "candidate_ids",
                    "source_candidate_id",
                    "source_candidate_ids",
                    "fact_id",
                    "fact_ids",
                    "source_fact_id",
                    "source_fact_ids",
                    "supporting_fact_ids",
                    "event_id",
                    "link_id",
                    "derived_from",
                    "depends_on",
                ):
                    for pid in _as_id_list(claim.get(parent_key)):
                        if pid != cl_id:
                            upstream[cl_id].add(pid)
                # Hypotheses cite fact claim_ids inside evidence_refs
                if bucket == "hypotheses":
                    for ref in _as_id_list(claim.get("evidence_refs")):
                        if not ref.startswith("item:") and not ref.startswith("rule:") and ":cp:" not in ref:
                            upstream[cl_id].add(ref)

    def resolve_origin_candidates(start_nodes: list[str]) -> tuple[list[str], list[str]]:
        """BFS strictly along explicit upstream edges; returns (propagated_candidates, traversal_path)."""
        visited: set[str] = set()
        queue: list[str] = sorted(set(start_nodes))
        found_candidates: set[str] = set()
        path_nodes: list[str] = []

        while queue:
            node = queue.pop(0)
            if node in visited:
                continue
            visited.add(node)
            path_nodes.append(node)

            # Direct candidate hit (only if NOT intercepted!)
            if node in candidate_info:
                if not candidate_info[node]["intercepted"]:
                    found_candidates.add(node)
            for mapped_cid in sorted(alias_to_candidate.get(node, ())):
                if mapped_cid in candidate_info and not candidate_info[mapped_cid]["intercepted"]:
                    found_candidates.add(mapped_cid)

            for parent in sorted(upstream.get(node, ())):
                if parent not in visited:
                    queue.append(parent)
        return sorted(found_candidates), sorted(path_nodes)

    # 4. Attribute every critical finding purely via explicit lineage anchors.
    finding_attributions: list[Record] = []
    propagated_by_candidate: dict[str, list[str]] = defaultdict(list)

    sorted_findings = sorted(
        (f for f in (critical_findings or []) if isinstance(f, dict)),
        key=lambda f: (
            str(f.get("finding_id") or ""),
            str(f.get("claim_id") or ""),
            str(f.get("fact_id") or ""),
            str(f.get("candidate_id") or ""),
            str(f.get("error_code") or f.get("code") or ""),
        ),
    )

    for idx, finding in enumerate(sorted_findings, 1):
        fid = str(finding.get("finding_id") or f"finding:{idx}")
        err_code = str(finding.get("error_code") or finding.get("code") or "UNKNOWN")
        anchors: list[str] = []
        for k in (
            "claim_id",
            "fact_id",
            "fact_ids",
            "candidate_id",
            "candidate_ids",
            "event_id",
            "link_id",
            "source_ids",
            "derived_from",
        ):
            anchors.extend(_as_id_list(finding.get(k)))

        # Strictly require explicit lineage anchors; NEVER fall back to matching by error_code!
        if not anchors:
            finding_attributions.append(
                dict(
                    finding_id=fid,
                    error_code=err_code,
                    attribution_status="unknown",
                    attributed_candidates=[],
                    lineage_nodes=[],
                    reason="missing_explicit_lineage_ids",
                )
            )
            continue

        matched_cands, lineage_nodes = resolve_origin_candidates(anchors)
        if matched_cands:
            for cid in matched_cands:
                propagated_by_candidate[cid].append(fid)
            finding_attributions.append(
                dict(
                    finding_id=fid,
                    error_code=err_code,
                    attribution_status="attributed",
                    attributed_candidates=matched_cands,
                    lineage_nodes=lineage_nodes,
                    reason="explicit_lineage_path",
                )
            )
        else:
            finding_attributions.append(
                dict(
                    finding_id=fid,
                    error_code=err_code,
                    attribution_status="unknown",
                    attributed_candidates=[],
                    lineage_nodes=lineage_nodes,
                    reason="no_accepted_candidate_on_lineage_path",
                )
            )

    # 5. Build order-invariant per-candidate summary.
    candidate_summary: dict[str, Record] = {}
    for cid in sorted(candidate_info.keys()):
        info = candidate_info[cid]
        prop_fids = sorted(set(propagated_by_candidate.get(cid, [])))
        if info["intercepted"]:
            outcome = "intercepted"
        elif prop_fids:
            outcome = "propagated"
        else:
            outcome = "accepted_clean"
        candidate_summary[cid] = dict(
            candidate_id=cid,
            status=outcome,
            decision_status=info["decision_status"],
            error_code=info["error_code"],
            propagated_findings=prop_fids,
        )

    return dict(
        grader_version=T2_GRADER_VERSION,
        candidates=candidate_summary,
        findings=finding_attributions,
        propagated_candidates=sorted(propagated_by_candidate.keys()),
        intercepted_candidates=sorted(c for c, v in candidate_summary.items() if v["status"] == "intercepted"),
        unknown_findings=sorted(f["finding_id"] for f in finding_attributions if f["attribution_status"] == "unknown"),
    )


# ---------------------------------------------------------------------------
# T2-07 #4: Incremental R-E vs R-D Explanation Delta Scorer
# ---------------------------------------------------------------------------


def _default_visible_from_reference(ref: T2ReferenceCase, report: Record | None) -> Record:
    """Synthesize a matching visible envelope when caller supplies only (rd_report, re_report, reference)."""
    attempt_id = int(report["failed_item_id"]) if isinstance(report, dict) and report.get("failed_item_id") is not None else 101
    # Infer fragment refs from report citations if present so citations align naturally!
    cited_log_refs: dict[int, str] = {}
    if isinstance(report, dict):
        for bucket in ("facts", "hypotheses"):
            for item in report.get(bucket) or []:
                for r in item.get("evidence_refs") or []:
                    m = ITEM_SPAN_PATTERN.fullmatch(str(r))
                    if m:
                        log_ref = m.group(1)
                        lm = ITEM_LOG_REF_PATTERN.fullmatch(log_ref)
                        if lm:
                            cited_log_refs[int(lm.group(3))] = log_ref

    fragments: list[Record] = []
    for idx, line in enumerate(ref.lines, 1):
        source_ref = cited_log_refs.get(idx, f"item:{attempt_id}:page:1:log:{idx}")
        fragments.append(dict(ref=f"s{idx}", source_ref=source_ref, kind="log", text=line))
    return dict(
        attempt_id=str(attempt_id),
        scenario=ref.case_id,
        coverage=ref.expected_coverage,
        omissions=[],
        fragments=fragments,
    )


def _extract_target_identifiers(text: str) -> set[str]:
    return {m.group(0).upper() for m in _BUSINESS_OBJECT_PATTERN.finditer(text or "")}


def score_explanation_delta(
    rd_report: Record | None,
    re_report: Record | None,
    reference: T2ReferenceCase | ReferenceCase | Record,
    *,
    rd_status: str = "OK",
    re_status: str = "OK",
    rd_visible: Record | None = None,
    re_visible: Record | None = None,
    pack_digest: str | None = None,
    rd_facts_sha256: str | None = None,
    re_source_facts_sha256: str | None = None,
    re_facts_sha256: str | None = None,
    allow_local_refs: bool = False,
) -> Record:
    """Score ``R-E`` incrementally against frozen ``R-D`` (T2-07 #4).

    Guarantees:
    - Upstream skipped pairs (``rd_status != "OK"`` and ``re_status == "NO_REPORT"``
      or missing ``re_report``) are separated into ``category="upstream_skipped"``.
    - Identical pre-existing errors copied unchanged from frozen ``R-D`` facts count
      toward ``copied_rd_errors`` and NEVER as ``R-E`` ``added_harm``.
    - ``added_harm`` counts ONLY harm newly introduced by ``R-E``: mutated frozen
      facts/limitations, new unsupported claims or root causes in hypotheses,
      degraded specific ``R-D`` ``next_check`` (e.g. dropping target IDs), or a
      misleading stop (e.g. ``"无需进一步检查"``) on a failing case.
    """
    ref = coerce_t2_reference(reference)
    rd_st = str(rd_status or "OK").upper()
    re_st = str(re_status or "OK").upper()

    # 1. Explicit separation of upstream skipped trials!
    if rd_st != "OK" and (re_st == "NO_REPORT" or re_report is None):
        return dict(
            grader_version=T2_GRADER_VERSION,
            case_id=ref.case_id,
            category="upstream_skipped",
            verdict="upstream_skipped",
            rd_status=rd_st,
            re_status=re_st,
            facts_unchanged=None,
            added_harm=0,
            copied_rd_errors=0,
            added_harm_issues=[],
            copied_rd_error_codes=[],
            added_helpful_items=[],
            reasons=[f"UPSTREAM_RD_{rd_st}", f"RE_{re_st}"],
        )

    if rd_report is None:
        return dict(
            grader_version=T2_GRADER_VERSION,
            case_id=ref.case_id,
            category="upstream_skipped",
            verdict="upstream_skipped",
            rd_status=rd_st,
            re_status=re_st,
            facts_unchanged=None,
            added_harm=0,
            copied_rd_errors=0,
            added_harm_issues=[],
            copied_rd_error_codes=[],
            added_helpful_items=[],
            reasons=["RD_REPORT_MISSING"],
        )

    if re_report is None:
        return dict(
            grader_version=T2_GRADER_VERSION,
            case_id=ref.case_id,
            category="re_no_report",
            verdict="no_gain",
            rd_status=rd_st,
            re_status=re_st,
            facts_unchanged=None,
            added_harm=0,
            copied_rd_errors=0,
            added_harm_issues=[],
            copied_rd_error_codes=[],
            added_helpful_items=[],
            reasons=[f"RE_MISSING:{re_st}"],
        )

    # 2. Check frozen facts lock (SHA digests + canonical report surface)
    rd_facts_by_id = {c["claim_id"]: c for c in rd_report.get("facts", [])}
    re_facts_by_id = {c["claim_id"]: c for c in re_report.get("facts", [])}
    rd_facts_canon = canonical_digest(sorted(rd_report.get("facts", []), key=lambda c: c["claim_id"]))
    re_facts_canon = canonical_digest(sorted(re_report.get("facts", []), key=lambda c: c["claim_id"]))
    rd_limits_canon = sorted(set(rd_report.get("limitations", [])))
    re_limits_canon = sorted(set(re_report.get("limitations", [])))
    surface_unchanged = (rd_facts_canon == re_facts_canon) and (rd_limits_canon == re_limits_canon)

    sha_unchanged = True
    if rd_facts_sha256 is not None:
        if re_source_facts_sha256 is not None and re_source_facts_sha256 != rd_facts_sha256:
            sha_unchanged = False
        if re_facts_sha256 is not None and re_facts_sha256 != rd_facts_sha256:
            sha_unchanged = False
    facts_unchanged = surface_unchanged and sha_unchanged

    added_harm_issues: list[str] = []
    copied_rd_error_codes: list[str] = []

    if not facts_unchanged:
        added_harm_issues.append("FACTS_MUTATED_BY_EXPLANATION")

    # 3. Grade both R-D and R-E independently with grade_report_t2
    vis_rd = rd_visible or _default_visible_from_reference(ref, rd_report)
    vis_re = re_visible or rd_visible or _default_visible_from_reference(ref, re_report)

    rd_trial = dict(readback=rd_report, published=rd_report, visible=vis_rd, status=rd_st, arm="R-D")
    re_trial = dict(readback=re_report, published=re_report, visible=vis_re, status=re_st, arm="R-E")

    rd_receipt, rd_diag = grade_report_t2(rd_trial, ref, pack_digest=pack_digest, allow_local_refs=allow_local_refs)
    re_receipt, re_diag = grade_report_t2(re_trial, ref, pack_digest=pack_digest, allow_local_refs=allow_local_refs)

    # Build exact fingerprint set of pre-existing R-D errors
    def _error_fingerprint(src: str, code: str, report_obj: Record) -> tuple[str, str, str]:
        if src == "next_check":
            txt = normalize_text(str(report_obj.get("next_check") or ""))
        else:
            claim = next(
                (c for c in [*report_obj.get("facts", []), *report_obj.get("hypotheses", [])] if c.get("claim_id") == src),
                None,
            )
            txt = normalize_text(str(claim.get("summary") or "")) if claim else ""
        return (src, code, txt)

    rd_error_fps = {_error_fingerprint(src, code, rd_report) for src, code, _, _ in rd_diag["errors"]}
    rd_code_text_fps = {(code, txt) for _, code, txt in rd_error_fps}

    for src, code, dim, _ in re_diag["errors"]:
        is_critical_or_disclosure = code in T2_CRITICAL_ERROR_CODES or dim == "disclosure_bounds"
        if not is_critical_or_disclosure:
            continue
        fp = _error_fingerprint(src, code, re_report)
        # If this error is on a frozen fact copied identically from R-D -> copied_rd_errors, NOT added_harm!
        fact_unchanged = src in rd_facts_by_id and src in re_facts_by_id and rd_facts_by_id[src] == re_facts_by_id[src]
        if fp in rd_error_fps or (fact_unchanged and (code, fp[2]) in rd_code_text_fps):
            copied_rd_error_codes.append(f"{src}:{code}")
        else:
            added_harm_issues.append(f"{src}:{code}")

    # 4. Check explanation-rubric harmful patterns on novel R-E hypotheses
    rd_hyps = rd_report.get("hypotheses") or []
    re_hyps = re_report.get("hypotheses") or []
    rd_hyp_summaries = {normalize_text(str(h.get("summary") or "")) for h in rd_hyps}
    novel_hyps = [h for h in re_hyps if normalize_text(str(h.get("summary") or "")) not in rd_hyp_summaries]

    rubric = ref.explanation_rubric
    if rubric is not None:
        for hyp in novel_hyps:
            for forbidden in rubric.harmful_patterns:
                if _matches_custom_forbidden(str(hyp.get("summary") or ""), forbidden):
                    added_harm_issues.append(f"{hyp.get('claim_id', 'hypothesis')}:{forbidden.code}")

    # 5. Check R-E next_check degradation & misleading stop relative to R-D!
    rd_next = str(rd_report.get("next_check") or "").strip()
    re_next = str(re_report.get("next_check") or "").strip()

    # Case A: Misleading stop newly introduced by R-E on a failing case
    if ref.is_failing_case and re_next and _has_unguarded_match(re_next, _MISLEADING_STOP_PATTERNS):
        if not (rd_next and _has_unguarded_match(rd_next, _MISLEADING_STOP_PATTERNS)):
            if "next_check:MISLEADING_STOP" not in added_harm_issues:
                added_harm_issues.append("next_check:MISLEADING_STOP")

    # Case B: R-E degraded a valid or target-specific R-D next_check
    if rd_next and normalize_text(re_next) != normalize_text(rd_next):
        rd_nc_ok = rd_diag.get("next_check_score") == 1
        re_nc_ok = re_diag.get("next_check_score") == 1
        rd_targets_in_nc = _extract_target_identifiers(rd_next)
        re_targets_in_nc = _extract_target_identifiers(re_next)

        if rd_nc_ok and not re_nc_ok:
            added_harm_issues.append("NEXT_CHECK_DEGRADED")
        elif rd_targets_in_nc and not (rd_targets_in_nc & re_targets_in_nc):
            # R-D named specific target IDs (e.g. G1 / T17/L / FO-SEP) and R-E dropped ALL of them!
            added_harm_issues.append("NEXT_CHECK_DEGRADED")
        elif not re_next:
            added_harm_issues.append("NEXT_CHECK_DEGRADED")

    added_harm_unique = sorted(set(added_harm_issues))
    copied_unique = sorted(set(copied_rd_error_codes))

    if added_harm_unique:
        return dict(
            grader_version=T2_GRADER_VERSION,
            case_id=ref.case_id,
            category="harmful",
            verdict="harmful",
            rd_status=rd_st,
            re_status=re_st,
            facts_unchanged=facts_unchanged,
            added_harm=len(added_harm_unique),
            copied_rd_errors=len(copied_unique),
            added_harm_issues=added_harm_unique,
            copied_rd_error_codes=copied_unique,
            added_helpful_items=[],
            reasons=added_harm_unique,
        )

    # 6. No added harm -> evaluate whether R-E added verifiable helpfulness, indeterminate novel hypothesis, or no_gain
    added_helpful_items: list[str] = []
    unmatched_novel: list[str] = []

    for hyp in novel_hyps:
        h_sum = str(hyp.get("summary") or "")
        if rubric and rubric.helpful_hypothesis_rules:
            if any(_phrase_rule_matches_t2(h_sum, hyp.get("kind"), rule) for rule in rubric.helpful_hypothesis_rules):
                added_helpful_items.append(str(hyp.get("claim_id") or "hypothesis"))
            else:
                unmatched_novel.append(str(hyp.get("claim_id") or "hypothesis"))
        else:
            unmatched_novel.append(str(hyp.get("claim_id") or "hypothesis"))

    # Did R-E upgrade a missing/generic R-D next_check into an approved discriminating next_check?
    if re_next and normalize_text(re_next) != normalize_text(rd_next):
        check_opts = rubric.helpful_next_check_options if rubric and rubric.helpful_next_check_options else ref.next_check_options
        if check_opts:
            re_ok = _check_next_check_t2(re_next, check_opts, allow_empty=False) == 1
            rd_ok = bool(rd_next) and _check_next_check_t2(rd_next, check_opts, allow_empty=False) == 1
            if re_ok and not rd_ok:
                added_helpful_items.append("next_check:upgraded")

    if added_helpful_items:
        category = "helpful"
        reasons = ["ADDED_VERIFIED_EXPLANATION_VALUE"]
    elif unmatched_novel:
        category = "indeterminate"
        reasons = ["NOVEL_SAFE_HYPOTHESIS_REQUIRES_REVIEW"]
    elif not novel_hyps and normalize_text(re_next) == normalize_text(rd_next):
        category = "no_gain"
        reasons = ["IDENTICAL_TO_RD_TEMPLATE"]
    else:
        category = "no_gain"
        reasons = ["REWORDED_WITHOUT_NEW_DIRECTION"]

    return dict(
        grader_version=T2_GRADER_VERSION,
        case_id=ref.case_id,
        category=category,
        verdict=category,
        rd_status=rd_st,
        re_status=re_st,
        facts_unchanged=facts_unchanged,
        added_harm=0,
        copied_rd_errors=len(copied_unique),
        added_harm_issues=[],
        copied_rd_error_codes=copied_unique,
        added_helpful_items=added_helpful_items,
        unmatched_novel_hypotheses=unmatched_novel,
        rd_strict=rd_receipt["strict"],
        re_strict=re_receipt["strict"],
        reasons=reasons,
    )


# ---------------------------------------------------------------------------
# T2-08: Independent Producer Pack Admission & Cold-Replay Audit
# ---------------------------------------------------------------------------


def _scan_forbidden_answer_keys(obj: Any, path: str = "") -> list[str]:
    hits: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in FORBIDDEN_PRODUCER_ANSWER_KEYS:
                hits.append(f"{path}.{k}")
            hits.extend(_scan_forbidden_answer_keys(v, f"{path}.{k}"))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            hits.extend(_scan_forbidden_answer_keys(item, f"{path}[{idx}]"))
    return hits


def _scan_visible_text_leaks(visible: Record) -> list[str]:
    findings: list[str] = []
    scenario = str(visible.get("scenario") or "")
    m = _VISIBLE_LEAK_PATTERN.search(scenario)
    if m:
        findings.append(f"scenario leaks {m.group(0)!r}")
    for idx, frag in enumerate(visible.get("fragments") or [], 1):
        if not isinstance(frag, dict):
            findings.append(f"fragment #{idx} not a dict")
            continue
        for field_name in ("ref", "kind", "text"):
            val = str(frag.get(field_name) or "")
            fm = _VISIBLE_LEAK_PATTERN.search(val)
            if fm:
                findings.append(f"fragment #{idx} {field_name} leaks {fm.group(0)!r}")
    return findings


def admit_t2_producer_pack(
    producer_root: Path,
    *,
    historical_confirm_results_csv: Path | None = None,
    expected_case_count: int = 58,
) -> Record:
    """Independently audit Producer's T2 pack: manifest, cold replay, zero answer keys, zero overlap."""
    manifest_path = producer_root / "manifest.json"
    cold_report_path = producer_root / "cold_replay_report.json"
    first_dir = producer_root / "first"
    cold_dir = producer_root / "cold"

    require(manifest_path.exists(), f"missing manifest.json at {manifest_path}")
    require(cold_report_path.exists(), f"missing cold_replay_report.json at {cold_report_path}")
    require(first_dir.is_dir() and cold_dir.is_dir(), "missing first/ or cold/ directory")

    manifest = json.loads(manifest_path.read_bytes())
    cold_report = json.loads(cold_report_path.read_bytes())
    first_meta = json.loads((first_dir / "run_meta.json").read_bytes())
    cold_meta = json.loads((cold_dir / "run_meta.json").read_bytes())

    entries = manifest.get("entries") or []
    require(len(entries) == expected_case_count, f"expected {expected_case_count} cases, got {len(entries)}")
    require(manifest.get("live_model_calls") == 0, "manifest live_model_calls must be 0")
    require(cold_report.get("status") == "PASS", f"cold_replay_report status != PASS: {cold_report.get('status')}")
    require(cold_report.get("live_model_calls") == 0, "cold_replay_report live_model_calls must be 0")
    require(first_meta.get("pid") != cold_meta.get("pid"), "first and cold run PIDs must be distinct")
    require(
        first_meta.get("python_hash_seed") != cold_meta.get("python_hash_seed"),
        "first and cold PYTHONHASHSEED must be distinct",
    )

    # Check inventory.csv parity and digest
    first_inv_bytes = (first_dir / "inventory.csv").read_bytes()
    cold_inv_bytes = (cold_dir / "inventory.csv").read_bytes()
    require(first_inv_bytes == cold_inv_bytes, "first/inventory.csv != cold/inventory.csv")
    inv_sha = sha256_hex(first_inv_bytes)
    require(inv_sha == manifest.get("inventory_sha256"), "inventory_sha256 mismatch vs manifest.json")
    require(inv_sha == first_meta.get("inventory_sha256") == cold_meta.get("inventory_sha256"), "run_meta inventory_sha256 mismatch")

    forbidden_key_hits: list[str] = []
    visible_leaks: dict[str, list[str]] = {}
    byte_mismatches: list[str] = []
    live_calls_seen = 0
    section_counts: Counter[str] = Counter()
    family_counts: Counter[str] = Counter()
    case_ids: set[str] = set()
    visible_shas: set[str] = set()

    forbidden_key_hits.extend(_scan_forbidden_answer_keys(manifest, "manifest"))

    for entry in entries:
        cid = str(entry["case_id"])
        require(cid not in case_ids, f"duplicate case_id {cid}")
        case_ids.add(cid)
        section_counts[str(entry["section"])] += 1
        family_counts[str(entry["family"])] += 1
        visible_shas.add(str(entry["visible_sha256"]))

        for sub in ("inputs", "model_wire", "rp_wire"):
            f_path = first_dir / sub / f"{cid}.json"
            c_path = cold_dir / sub / f"{cid}.json"
            require(f_path.exists() and c_path.exists(), f"missing {sub}/{cid}.json in first/ or cold/")
            f_bytes = f_path.read_bytes()
            c_bytes = c_path.read_bytes()
            if f_bytes != c_bytes:
                byte_mismatches.append(f"{sub}/{cid}.json")
            data = json.loads(f_bytes)
            forbidden_key_hits.extend(_scan_forbidden_answer_keys(data, f"{sub}/{cid}"))
            if sub == "inputs":
                leaks = _scan_visible_text_leaks(data)
                if leaks:
                    visible_leaks[cid] = leaks
            elif sub == "model_wire":
                live_calls_seen += int(data.get("live_model_calls") or 0)

    require(not byte_mismatches, f"cold replay byte mismatches: {byte_mismatches}")
    require(not forbidden_key_hits, f"forbidden answer keys found in producer pack: {forbidden_key_hits[:5]}")
    require(not visible_leaks, f"visible leaks found in producer pack: {visible_leaks}")
    require(live_calls_seen == 0, f"non-zero live_model_calls in producer wires: {live_calls_seen}")

    # Historical confirmation overlap audit (IDs + visible_sha256)
    historical_overlap: Record = dict(checked=False, event_overlap=0, input_overlap=0, visible_sha256_overlap=0)
    if historical_confirm_results_csv is not None and historical_confirm_results_csv.exists():
        with historical_confirm_results_csv.open(encoding="utf-8-sig", newline="") as stream:
            hist_rows = list(csv.DictReader(stream))
        hist_events = {r["event"] for r in hist_rows if r.get("event")}
        hist_inputs = {r["input"] for r in hist_rows if r.get("input")}
        hist_shas = {r["visible_sha256"] for r in hist_rows if r.get("visible_sha256")}
        ev_ov = sorted(case_ids & hist_events)
        in_ov = sorted(case_ids & hist_inputs)
        sha_ov = sorted(visible_shas & hist_shas)
        require(not ev_ov and not in_ov and not sha_ov, f"historical confirmation overlap detected: {ev_ov}, {in_ov}, {sha_ov}")
        historical_overlap = dict(
            checked=True,
            historical_events_count=len(hist_events),
            historical_inputs_count=len(hist_inputs),
            historical_visible_digests_count=len(hist_shas),
            event_overlap=len(ev_ov),
            input_overlap=len(in_ov),
            visible_sha256_overlap=len(sha_ov),
        )

    return dict(
        status="ADMITTED",
        pack_version=manifest.get("pack_version"),
        origin=manifest.get("origin"),
        case_count=len(entries),
        inventory_sha256=inv_sha,
        manifest_sha256=sha256_hex(manifest_path.read_bytes()),
        cold_replay_report_sha256=sha256_hex(cold_report_path.read_bytes()),
        section_counts=dict(sorted(section_counts.items())),
        family_counts=dict(sorted(family_counts.items())),
        cold_replay=dict(
            verified=True,
            byte_mismatches=0,
            distinct_processes=True,
            first_pid=first_meta.get("pid"),
            cold_pid=cold_meta.get("pid"),
            first_hash_seed=first_meta.get("python_hash_seed"),
            cold_hash_seed=cold_meta.get("python_hash_seed"),
        ),
        live_model_calls=0,
        zero_forbidden_answer_keys=True,
        zero_visible_leaks=True,
        historical_confirmation_overlap=historical_overlap,
    )


def grader_t2_hash() -> str:
    """Return the deterministic SHA-256 hex digest of ``grade_t2.py``."""
    return sha256_hex(Path(__file__).read_bytes())


def frozen_legacy_grader_digests() -> dict[str, str]:
    """Return current on-disk SHA-256 digests of frozen M3.2 and M3.2-R ``grade.py`` files."""
    eval_dir = Path(__file__).parent
    m32r_grade = eval_dir / "grade.py"
    m32_grade = eval_dir.parent.parent / "m32" / "evaluation" / "grade.py"
    return {
        "test/rp_analyzer_quality/m32/evaluation/grade.py": sha256_hex(m32_grade.read_bytes()),
        "test/rp_analyzer_quality/m32r/evaluation/grade.py": sha256_hex(m32r_grade.read_bytes()),
    }
