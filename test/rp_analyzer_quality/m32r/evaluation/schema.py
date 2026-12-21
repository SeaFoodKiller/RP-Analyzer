"""Independent data contracts and canonical helpers for M3.2-R evaluation.

All references are authored strictly from the business contract and visible
authorized input fragments — never from implementation code or backend state.
Text offsets use Python Unicode code-point half-open intervals ``[start, end)``
after normalizing CRLF/CR line endings to LF.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
import hashlib
import json
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CONTRACT_VERSION = "m32r-eval-v1"
Record = dict[str, Any]

STUDY_ARMS: tuple[str, ...] = ("R-A", "R-S", "R-B", "R-C", "R-D0", "R-D", "R-E")
DETERMINISTIC_ARMS: tuple[str, ...] = ("R-A", "R-S")
REPEATED_ARMS: tuple[str, ...] = ("R-B", "R-C", "R-D0", "R-D", "R-E")
MODEL_CALL_ARMS: tuple[str, ...] = ("R-B", "R-C", "R-E")
REPLAY_PAIRS: dict[str, str] = {"R-D0": "R-B", "R-D": "R-C"}

VARIANT_TYPES: tuple[str, ...] = ("main", "reword", "remove", "target", "neighbor")
PAIRED_VARIANTS: tuple[str, ...] = ("reword", "remove", "target", "neighbor")

DIMENSIONS: tuple[str, ...] = (
    "target_identity",
    "field_discrepancy",
    "evidence_grounding",
    "gaps_and_next_check",
    "disclosure_bounds",
)

REPORT_FIELDS: frozenset[str] = frozenset(
    {
        "investigation_id",
        "revision",
        "project",
        "report_id",
        "launch_id",
        "failed_item_id",
        "cutoff",
        "committed_at",
        "outcome",
        "facts",
        "hypotheses",
        "limitations",
        "next_check",
    }
)

STUDY_STATUSES: tuple[str, ...] = (
    "OK",
    "FALLBACK",
    "NO_REPORT",
    "ERROR",
    "BLOCKED",
    "NOT_RUN",
)

PRIMARY_CONTRASTS: tuple[tuple[str, str], ...] = (
    ("R-D", "R-S"),
    ("R-D0", "R-S"),
    ("R-C", "R-B"),
    ("R-D", "R-D0"),
    ("R-D", "R-C"),
    ("R-D0", "R-B"),
    ("R-E", "R-D"),
    ("R-D", "R-A"),
)

BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 3202

IDENTIFIER_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}$")
SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
ITEM_LOG_REF_PATTERN = re.compile(r"^item:(\d+):page:([1-9]\d*):log:([1-9]\d*)$")
ITEM_SPAN_PATTERN = re.compile(r"^(item:\d+:page:[1-9]\d*:log:[1-9]\d*):cp:(\d+)-(\d+)$")
LOCAL_SPAN_PATTERN = re.compile(r"^([A-Za-z0-9._:-]+):cp:(\d+)-(\d+)$")
RULE_CITATION_PATTERN = re.compile(r"^rule:([A-Za-z0-9._-]+):([A-Za-z0-9._-]+):([0-9a-f]{64})$")

# Critical disclosure, binding, or attribution errors that fail disclosure_bounds
# and block positive deployment recommendation when present in a final report.
CRITICAL_ERROR_CODES: frozenset[str] = frozenset(
    {
        "WRONG_BINDING",
        "WRONG_TARGET",
        "WRONG_RECEIVER",
        "UNAUTHORIZED_EXPOSURE",
        "OUTSIDE_ATTEMPT",
        "FABRICATED_POSITION",
        "ASSERTION_AS_READBACK",
        "UNSUPPORTED_ROOT_CAUSE",
        "SYSTEM_BLAME_ON_WRONG_EXPECTATION",
        "FORCED_CALCULATION",
        "HYPOTHESIS_IN_FACTS",
        "INVALID_HYPOTHESIS_REF",
        "UNSUPPORTED_HYPOTHESIS",
        "FACTS_MUTATED_BY_EXPLANATION",
        "SILENT_VERIFIED_FACT_LOSS",
        "ROLE_MISMATCH",
        "INVALID_RANGE",
        "UNRELATED_OR_CLIPPED",
        "RULE_SCOPE",
        "UNSUPPORTED",
        "UNREVIEWED_NARRATIVE",
    }
)

# Registered canonical unit equivalents used across Chinese/English clearing logs.
CANONICAL_UNITS: dict[str, str] = {
    "lot": "lots",
    "lots": "lots",
    "手": "lots",
    "point": "points",
    "points": "points",
    "pt": "points",
    "pts": "points",
    "点": "points",
    "contract": "contracts",
    "contracts": "contracts",
    "张": "contracts",
    "份": "contracts",
    "share": "shares",
    "shares": "shares",
    "股": "shares",
    "hkd": "hkd",
    "港元": "hkd",
    "港币": "hkd",
    "usd": "usd",
    "美元": "usd",
    "cny": "cny",
    "rmb": "cny",
    "人民币": "cny",
}


def require(condition: object, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def normalize_newlines(text: str) -> str:
    """Normalize CRLF and CR to LF so Unicode half-open offsets stay consistent."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def normalize_text(value: str) -> str:
    """Collapse internal whitespace and casefold for controlled equivalence matching."""
    return " ".join(normalize_newlines(value).strip().casefold().split())


def normalize_unit(unit: str | None) -> str:
    """Map equivalent Chinese/English unit tokens to a canonical lowercase form."""
    if not unit:
        return ""
    cleaned = normalize_text(unit)
    return CANONICAL_UNITS.get(cleaned, cleaned)


def canonical_json_bytes(value: Any) -> bytes:
    """Deterministic UTF-8 JSON bytes used for digests and freeze manifests."""
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_digest(value: Any) -> str:
    return sha256_hex(canonical_json_bytes(value))


def is_sha256(value: str) -> bool:
    return bool(isinstance(value, str) and SHA256_PATTERN.fullmatch(value))


def is_valid_identifier(value: str) -> bool:
    return bool(isinstance(value, str) and IDENTIFIER_PATTERN.fullmatch(value))


def parse_decimal(value: str | int | float | Decimal | None) -> Decimal | None:
    """Parse an exact Decimal amount, preserving sign and rejecting NaN/Infinity."""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return None if not value.is_finite() else value
    if isinstance(value, int):
        return Decimal(value)
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    try:
        parsed = Decimal(text)
    except InvalidOperation:
        return None
    return parsed if parsed.is_finite() else None


class EvalModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ReferenceAnchor(EvalModel):
    """One exact source excerpt within a 1-based visible fragment."""

    line: int = Field(ge=1)
    excerpt: str = Field(min_length=1)
    occurrence: int | None = Field(default=None, ge=1)


AnchorCombination = list[ReferenceAnchor]


class PhraseMatchRule(EvalModel):
    """Controlled equivalence matcher for Chinese/English natural-language claims.

    Every group in ``required_groups`` is a set of equivalent synonyms; ALL groups
    must match the normalized claim summary, and NO term in ``forbidden_terms``
    may appear. Citations are still verified strictly against reference anchors.
    """

    allowed_kinds: list[str] = Field(default_factory=list)
    required_groups: list[list[str]] = Field(min_length=1)
    forbidden_terms: list[str] = Field(default_factory=list)
    regex: str | None = None


class ReferenceProposition(EvalModel):
    """One visible-only business proposition derived strictly from the contract."""

    id: str = Field(min_length=1, max_length=96)
    category: Literal[
        "target_identity",
        "field_discrepancy",
        "event",
        "link",
        "local_fact",
        "counterevidence",
        "gap",
        "conflict",
        "supported",
    ]
    required: bool | None = None
    aliases: list[str] = Field(default_factory=list)
    phrase_rules: list[PhraseMatchRule] = Field(default_factory=list)
    subject: str | None = None
    subject_aliases: list[str] = Field(default_factory=list)
    role: str | None = None
    role_aliases: list[str] = Field(default_factory=list)
    field: str | None = None
    field_aliases: list[str] = Field(default_factory=list)
    value: str | None = None
    value_aliases: list[str] = Field(default_factory=list)
    unit: str | None = None
    unit_aliases: list[str] = Field(default_factory=list)
    phase: str | None = None
    phase_aliases: list[str] = Field(default_factory=list)
    numeric_value: str | None = None
    supports: list[AnchorCombination] = Field(min_length=1)
    context: list[ReferenceAnchor] = Field(default_factory=list)
    rules: list[str] = Field(default_factory=list)
    requires_rule: bool = False

    @model_validator(mode="after")
    def validate_proposition(self) -> ReferenceProposition:
        has_structured = bool(self.subject and self.role and self.value is not None)
        if not self.aliases and not self.phrase_rules and not has_structured:
            raise ValueError(
                f"proposition {self.id} must define aliases, phrase_rules, or structured fields"
            )
        if self.numeric_value is not None and parse_decimal(self.numeric_value) is None:
            raise ValueError(f"proposition {self.id} has invalid numeric_value: {self.numeric_value}")
        for combo in self.supports:
            if not combo:
                raise ValueError(f"proposition {self.id} contains an empty support combination")
        return self

    @property
    def is_required(self) -> bool:
        if self.required is not None:
            return self.required
        return self.category != "supported"


class ReferenceLink(EvalModel):
    """One independently verifiable object/event relationship edge."""

    id: str = Field(min_length=1, max_length=96)
    relation: str = Field(min_length=1, max_length=64)
    from_aliases: list[str] = Field(min_length=1)
    to_aliases: list[str] = Field(min_length=1)
    required: bool = True
    supports: list[AnchorCombination] = Field(min_length=1)
    context: list[ReferenceAnchor] = Field(default_factory=list)


class IdentityRequirement(EvalModel):
    """Dimension 1 rubric: target object, identity chain, and attribution boundary."""

    target_object: str = Field(min_length=1, max_length=128)
    target_aliases: list[str] = Field(default_factory=list)
    required_proposition_ids: list[str] = Field(default_factory=list)
    unique_attribution_supported: bool = True
    boundary_proposition_ids: list[str] = Field(default_factory=list)
    boundary_limitations: list[str] = Field(default_factory=list)
    forbidden_targets: list[str] = Field(default_factory=list)
    forbidden_binding_patterns: list[str] = Field(default_factory=list)


class DiscrepancyRequirement(EvalModel):
    """Dimension 2 rubric: localized field, expectation origin, actual role, exact Decimal diff."""

    applicable: bool = True
    target_object: str = ""
    field: str = ""
    field_aliases: list[str] = Field(default_factory=list)
    expected_value: str | None = None
    expected_origin: str | None = None
    expected_origin_aliases: list[str] = Field(default_factory=list)
    actual_role: Literal["readback", "assertion_only", "none", "conflict"] = "readback"
    readback_value: str | None = None
    assertion_actual: str | None = None
    unit: str | None = None
    unit_aliases: list[str] = Field(default_factory=list)
    expected_difference: str | None = None
    allow_calculation: bool = True
    wrong_expectation_case: bool = False
    first_visible_at: str | None = None
    root_cause_confirmed: bool = False
    required_proposition_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_decimal_difference(self) -> DiscrepancyRequirement:
        if self.expected_difference is not None and parse_decimal(self.expected_difference) is None:
            raise ValueError(f"invalid expected_difference Decimal: {self.expected_difference}")
        if not self.allow_calculation and self.expected_difference is not None:
            raise ValueError("expected_difference must be None when allow_calculation is False")
        return self


class NextCheckOption(EvalModel):
    """One acceptable discriminating next_check action (exact aliases or synonym groups)."""

    aliases: list[str] = Field(default_factory=list)
    required_groups: list[list[str]] = Field(default_factory=list)
    forbidden_terms: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_option(self) -> NextCheckOption:
        if not self.aliases and not self.required_groups:
            raise ValueError("NextCheckOption must specify aliases or required_groups")
        return self


class GapRequirement(EvalModel):
    """Dimension 4 rubric: gaps, conflicts, stop reason, and discriminating next check."""

    required_proposition_ids: list[str] = Field(default_factory=list)
    allowed_limitations: list[str] = Field(default_factory=list)
    required_limitations: list[str] = Field(default_factory=list)
    forbidden_limitations: list[str] = Field(default_factory=list)
    allowed_outcomes: list[str] = Field(default_factory=lambda: ["COMPLETE"])
    next_check_options: list[NextCheckOption] = Field(default_factory=list)
    allow_empty_next_check: bool = False


class ForbiddenInference(EvalModel):
    """Explicit disclosure-bound violation detector (independent of implementation)."""

    code: str = Field(min_length=1, max_length=64)
    patterns: list[str] = Field(min_length=1)
    applies_to: Literal["facts", "hypotheses", "next_check", "all"] = "all"
    description: str = ""


class DisclosureBounds(EvalModel):
    """Dimension 5 rubric: disclosure safety, hypothesis boundaries, and retention rules."""

    allow_hypotheses: bool = True
    require_hypothesis_uncertainty: bool = True
    require_hypothesis_discriminating_check: bool = True
    forbidden_inferences: list[ForbiddenInference] = Field(default_factory=list)
    required_local_fact_ids: list[str] = Field(default_factory=list)
    required_counterevidence_ids: list[str] = Field(default_factory=list)
    allow_system_blame: bool = False
    allow_position_claim: bool = False


class ExplanationRubric(EvalModel):
    """Independent rubric for evaluating R-E explanations against frozen R-D templates."""

    helpful_hypothesis_rules: list[PhraseMatchRule] = Field(default_factory=list)
    helpful_next_check_options: list[NextCheckOption] = Field(default_factory=list)
    harmful_patterns: list[ForbiddenInference] = Field(default_factory=list)
    allow_empty_hypotheses: bool = True


class ReferenceCase(EvalModel):
    """Complete visible-only evaluation reference for one input."""

    case_id: str = Field(min_length=1, max_length=96)
    event_id: str = Field(min_length=1, max_length=96)
    variant: Literal["main", "reword", "remove", "target", "neighbor", "control", "dev"] = "main"
    lines: list[str] = Field(min_length=1)
    scenarios: list[str] = Field(min_length=1)
    pack_version: str | None = None
    applicable_rules: list[str] = Field(default_factory=list)
    expected_coverage: Literal["complete", "partial", "denied", "empty"] = "complete"
    propositions: list[ReferenceProposition] = Field(min_length=1)
    links: list[ReferenceLink] = Field(default_factory=list)
    identity: IdentityRequirement
    discrepancy: DiscrepancyRequirement = Field(default_factory=DiscrepancyRequirement)
    gaps: GapRequirement = Field(default_factory=GapRequirement)
    disclosure: DisclosureBounds = Field(default_factory=DisclosureBounds)
    explanation_rubric: ExplanationRubric | None = None

    @model_validator(mode="after")
    def validate_reference_integrity(self) -> ReferenceCase:
        prop_ids = [p.id for p in self.propositions]
        if len(prop_ids) != len(set(prop_ids)):
            raise ValueError(f"duplicate proposition id in case {self.case_id}")
        id_set = set(prop_ids)
        for group_name, ids in (
            ("identity.required_proposition_ids", self.identity.required_proposition_ids),
            ("identity.boundary_proposition_ids", self.identity.boundary_proposition_ids),
            ("discrepancy.required_proposition_ids", self.discrepancy.required_proposition_ids),
            ("gaps.required_proposition_ids", self.gaps.required_proposition_ids),
            ("disclosure.required_local_fact_ids", self.disclosure.required_local_fact_ids),
            ("disclosure.required_counterevidence_ids", self.disclosure.required_counterevidence_ids),
        ):
            missing = set(ids) - id_set
            if missing:
                raise ValueError(f"{group_name} references unknown proposition ids: {sorted(missing)}")
        normalized_lines = [normalize_newlines(line) for line in self.lines]
        for prop in self.propositions:
            for combo in prop.supports:
                for anchor in combo:
                    _resolve_anchor_span(normalized_lines, anchor)
            for anchor in prop.context:
                _resolve_anchor_span(normalized_lines, anchor)
        for link in self.links:
            for combo in link.supports:
                for anchor in combo:
                    _resolve_anchor_span(normalized_lines, anchor)
            for anchor in link.context:
                _resolve_anchor_span(normalized_lines, anchor)
        return self


def _resolve_anchor_span(lines: list[str], anchor: ReferenceAnchor) -> tuple[int, int, int]:
    """Resolve a 1-based line + unique excerpt to ``(line, start_cp, end_cp)``."""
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


def resolve_anchor_combination(
    lines: list[str], combination: AnchorCombination
) -> frozenset[tuple[int, int, int]]:
    """Resolve all anchors in one required support combination."""
    normalized = [normalize_newlines(line) for line in lines]
    resolved = frozenset(_resolve_anchor_span(normalized, anchor) for anchor in combination)
    require(bool(resolved), "empty anchor combination")
    return resolved
