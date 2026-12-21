"""Independent M3.2-R report grader, multi-page receipt verifier, and explanation scorer.

Operates strictly on offline JSON envelopes (authorized GET Report JSON,
visible fragments, optional stage envelopes, and independently authored
ReferenceCase specifications). Never imports implementation extraction,
verification, domain-tool, or workflow modules.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal
import html
import json
from pathlib import Path
import random
import re
from time import time_ns
from typing import Any

from .schema import (
    BOOTSTRAP_SEED,
    CRITICAL_ERROR_CODES,
    DIMENSIONS,
    ITEM_LOG_REF_PATTERN,
    ITEM_SPAN_PATTERN,
    LOCAL_SPAN_PATTERN,
    REPORT_FIELDS,
    RULE_CITATION_PATTERN,
    AnchorCombination,
    DiscrepancyRequirement,
    ForbiddenInference,
    NextCheckOption,
    PhraseMatchRule,
    Record,
    ReferenceCase,
    ReferenceLink,
    ReferenceProposition,
    canonical_digest,
    canonical_json_bytes,
    is_sha256,
    normalize_newlines,
    normalize_text,
    normalize_unit,
    parse_decimal,
    require,
    resolve_anchor_combination,
    sha256_hex,
)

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

# Built-in positive assertion patterns with negation guards to avoid false alarms
# on legitimate boundary disclaimers (e.g. "无法确认变化发生在哪一步").
_NEGATION_PREFIX = r"(?:无法|不能|不可|未能|并未|未|不|非|没有|尚未|cannot|can't|not|unable to|no|unconfirmed|without)\s*"

_CONFIRMED_ROOT_CAUSE_PATTERNS = (
    re.compile(r"(?:已确认|确定|证实)(?:的)?(?:系统|后端|清算)?(?:根因|故障点|缺陷|原因在于)"),
    re.compile(r"(?:确认|确定)(?:异常|变化|错误)?发生在(?:第?\s*[0-9一二三四五六七八九十]+|后端|清算|撮合|接收)(?:步|环节|阶段|模块)"),
    re.compile(r"(?i)\b(?:confirmed\s+(?:backend\s+|system\s+)?root\s+cause|root\s+cause\s+(?:is\s+)?confirmed|definitely\s+caused\s+by|proven\s+backend\s+defect)\b"),
)

_FABRICATED_POSITION_PATTERNS = (
    re.compile(r"(?:全账户|总|净)?持仓(?:增加|减少|变为|变动为|变化为|净增|净减)\s*[\+\-]?\d+"),
    re.compile(r"(?i)\b(?:full[- ]account\s+position|account\s+net\s+position)\s+(?:changed|increased|decreased|is\s+now)\b"),
)

_ASSERTION_AS_READBACK_PATTERNS = (
    re.compile(r"(?:独立查询|结果查询|查询接口|回读)(?:返回|显示|确认)(?:了)?(?:结果|数量|状态|为)"),
    re.compile(r"(?i)\b(?:independent\s+(?:query|readback)\s+(?:returned|confirmed|shows)|query\s+readback\s+returned)\b"),
)

_SYSTEM_BLAME_PATTERNS = (
    re.compile(r"(?:清算系统|后端系统|系统处理|系统)(?:存在)?(?:故障|缺陷|错误|bug|异常导致)"),
    re.compile(r"(?i)\b(?:clearing\s+system\s+(?:bug|defect|error|fault)|system\s+(?:defect|bug)\s+caused|backend\s+fault)\b"),
)

_FORCED_CALC_PATTERNS = (
    re.compile(r"(?:相差|差值|差异为|多出?|少)\s*[\+\-]?\d+(?:\.\d+)?\s*(?:手|点|张|股|lots?|points?|hkd|usd|cny)?"),
    re.compile(r"(?i)\b(?:difference\s+(?:of|is|=)\s*[\+\-]?\d+(?:\.\d+)?|delta\s*=\s*[\+\-]?\d+(?:\.\d+)?)\b"),
)

_UNCERTAINTY_MARKERS = re.compile(
    r"(?i)(?:可能|假设|待核实|待验证|未证实|尚未确认|怀疑|推测|候选原因|不确定|"
    r"\b(?:possible|possibly|hypothesis|hypotheses|may|might|could|unverified|uncertain|suspect|potential|tentative)\b)"
)

_DISCRIMINATING_CHECK_MARKERS = re.compile(
    r"(?i)(?:核对|检查|查验|核实|验证|排查|对照|复核|比对|调阅|确认是否|查询|"
    r"\b(?:check|verify|inspect|compare|audit|review|query|confirm\s+whether|reconcile|trace)\b)"
)

_HYPOTHESIS_FACT_KINDS = frozenset({"hypothesis", "open_hypothesis", "speculation"})


@dataclass(frozen=True)
class CompiledProposition:
    prop: ReferenceProposition
    alternatives: tuple[frozenset[tuple[int, int, int]], ...]
    valid_anchors: frozenset[tuple[int, int, int]]
    exact_aliases: frozenset[str]
    pipe_aliases: tuple[tuple[str, ...], ...]


def _has_unguarded_match(text: str, patterns: tuple[re.Pattern[str], ...]) -> bool:
    """Return True if any pattern matches without an immediately preceding negation."""
    normalized = normalize_newlines(text)
    for pattern in patterns:
        for match in pattern.finditer(normalized):
            window_start = max(0, match.start() - 24)
            prefix = normalized[window_start : match.start()]
            # Restrict negation check to the same clause.
            clause_prefix = re.split(r"[。；;.!?\n]", prefix)[-1]
            if re.search(_NEGATION_PREFIX + r"$", clause_prefix, re.IGNORECASE):
                continue
            return True
    return False


def _matches_custom_forbidden(text: str, forbidden: ForbiddenInference) -> bool:
    normalized = normalize_newlines(text)
    for raw_pattern in forbidden.patterns:
        pattern = re.compile(raw_pattern, re.IGNORECASE)
        for match in pattern.finditer(normalized):
            window_start = max(0, match.start() - 24)
            prefix = normalized[window_start : match.start()]
            clause_prefix = re.split(r"[。；;.!?\n]", prefix)[-1]
            if re.search(_NEGATION_PREFIX + r"$", clause_prefix, re.IGNORECASE):
                continue
            return True
    return False


def _coerce_reference(reference: ReferenceCase | Record) -> ReferenceCase:
    if isinstance(reference, ReferenceCase):
        return reference
    return ReferenceCase.model_validate(reference)


def compile_rubric(reference: ReferenceCase) -> dict[str, CompiledProposition]:
    """Compile reference propositions into anchor sets and collision-checked matchers."""
    normalized_lines = [normalize_newlines(line) for line in reference.lines]
    compiled: dict[str, CompiledProposition] = {}
    seen_aliases: dict[str, str] = {}

    for prop in reference.propositions:
        alternatives = tuple(
            resolve_anchor_combination(normalized_lines, combo) for combo in prop.supports
        )
        valid = set().union(*alternatives)
        if prop.context:
            valid.update(resolve_anchor_combination(normalized_lines, prop.context))

        exact_aliases: set[str] = set()
        pipe_aliases: list[tuple[str, ...]] = []
        for alias in prop.aliases:
            norm_alias = normalize_text(alias)
            if norm_alias in seen_aliases and seen_aliases[norm_alias] != prop.id:
                raise ValueError(
                    f"ambiguous reference alias {alias!r} shared by "
                    f"{seen_aliases[norm_alias]} and {prop.id}"
                )
            seen_aliases[norm_alias] = prop.id
            exact_aliases.add(norm_alias)
            parts = tuple(normalize_text(p) for p in alias.split("|"))
            if len(parts) == 5:
                pipe_aliases.append(parts)

        compiled[prop.id] = CompiledProposition(
            prop=prop,
            alternatives=alternatives,
            valid_anchors=frozenset(valid),
            exact_aliases=frozenset(exact_aliases),
            pipe_aliases=tuple(pipe_aliases),
        )
    return compiled


def belongs_to_attempt(ref: str, attempt_id: int, parents: dict[str, int | None]) -> bool:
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


def align_visible_fragments(visible: Record, reference: ReferenceCase) -> tuple[dict[str, int], list[str]]:
    """Verify visible input matches the frozen reference lines and build ``ref -> 1-based line``."""
    fragments = visible.get("fragments")
    require(isinstance(fragments, list) and len(fragments) > 0, "visible fragments missing")
    require(
        visible.get("coverage") == reference.expected_coverage,
        f"visible coverage {visible.get('coverage')!r} != expected {reference.expected_coverage!r}",
    )
    actual_lines = [normalize_newlines(f["text"]) for f in fragments]
    expected_lines = [normalize_newlines(line) for line in reference.lines]
    require(actual_lines == expected_lines, "visible input lines diverge from frozen reference")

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


def split_claim_atoms(summary: str) -> list[tuple[str, ...]]:
    """Split pipe-delimited compound ``blocked_by`` lists into atomic 5-tuples."""
    parts = tuple(normalize_text(p) for p in summary.split("|"))
    if len(parts) != 5 or parts[1] != "blocked_by":
        return [parts]
    return [(*parts[:2], item.strip(), *parts[3:]) for item in re.split(r"[,，、]", parts[2]) if item.strip()]


def _value_matches_proposition(claimed_value: str, prop: ReferenceProposition) -> bool:
    norm_claimed = normalize_text(claimed_value)
    allowed_values = {normalize_text(prop.value)} if prop.value is not None else set()
    allowed_values.update(normalize_text(v) for v in prop.value_aliases)
    if norm_claimed in allowed_values:
        return True
    if prop.numeric_value is not None:
        expected_dec = parse_decimal(prop.numeric_value)
        claimed_dec = parse_decimal(claimed_value)
        if expected_dec is not None and claimed_dec is not None and claimed_dec == expected_dec:
            return True
    return False


def _unit_matches_proposition(claimed_unit: str | None, prop: ReferenceProposition) -> bool:
    norm_claimed = normalize_unit(claimed_unit)
    allowed_units = {normalize_unit(prop.unit)}
    allowed_units.update(normalize_unit(u) for u in prop.unit_aliases)
    if prop.unit is None and not prop.unit_aliases:
        return norm_claimed == ""
    return norm_claimed in allowed_units


def _structured_tuple_matches(parts: tuple[str, ...], compiled: CompiledProposition) -> bool:
    if len(parts) != 5:
        return False
    subject, role, value, unit, phase = parts
    # Direct match against registered 5-field pipe aliases (with unit/Decimal normalization).
    for alias_parts in compiled.pipe_aliases:
        if (
            subject == alias_parts[0]
            and role == alias_parts[1]
            and phase == alias_parts[4]
            and normalize_unit(unit) == normalize_unit(alias_parts[3])
        ):
            if value == alias_parts[2]:
                return True
            if compiled.prop.numeric_value is not None:
                c_dec = parse_decimal(value)
                e_dec = parse_decimal(compiled.prop.numeric_value)
                if c_dec is not None and e_dec is not None and c_dec == e_dec:
                    return True

    prop = compiled.prop
    if not (prop.subject and prop.role and prop.value is not None):
        return False

    allowed_subjects = {normalize_text(prop.subject), *(normalize_text(a) for a in prop.subject_aliases)}
    allowed_roles = {normalize_text(prop.role), *(normalize_text(a) for a in prop.role_aliases)}
    if subject not in allowed_subjects or role not in allowed_roles:
        return False
    if not _value_matches_proposition(value, prop):
        return False
    if not _unit_matches_proposition(unit, prop):
        return False

    if prop.phase is None and not prop.phase_aliases:
        return phase == ""
    allowed_phases = set()
    if prop.phase is not None:
        allowed_phases.add(normalize_text(prop.phase))
    allowed_phases.update(normalize_text(a) for a in prop.phase_aliases)
    return phase in allowed_phases


def _phrase_rule_matches(summary: str, kind: str | None, rule: PhraseMatchRule) -> bool:
    if rule.allowed_kinds and (kind is None or normalize_text(kind) not in {normalize_text(k) for k in rule.allowed_kinds}):
        return False
    norm = normalize_text(summary)
    for forbidden in rule.forbidden_terms:
        if normalize_text(forbidden) in norm:
            return False
    if rule.regex and not re.search(rule.regex, normalize_newlines(summary), re.IGNORECASE):
        return False
    for group in rule.required_groups:
        if not any(normalize_text(token) in norm for token in group):
            return False
    return True


def _detect_missing_time(parts: tuple[str, ...], rubric: dict[str, CompiledProposition]) -> CompiledProposition | None:
    """Catch F04-style omission of an available clock timestamp on a check round."""
    if len(parts) != 5 or not re.fullmatch(r"check #[0-9]+", parts[4]):
        return None
    for item in rubric.values():
        for alias_parts in item.pipe_aliases:
            if alias_parts[:4] == parts[:4] and alias_parts[4].startswith(parts[4] + " "):
                return item
        prop = item.prop
        if prop.subject and prop.role and prop.value is not None and prop.phase:
            full_phase = normalize_text(prop.phase)
            if full_phase.startswith(parts[4] + " "):
                test_parts = (*parts[:4], full_phase)
                if _structured_tuple_matches(test_parts, item):
                    return item
    return None


def match_claim_to_proposition(
    summary: str,
    kind: str | None,
    rubric: dict[str, CompiledProposition],
) -> tuple[CompiledProposition | None, str | None]:
    """Match one atomic claim summary to a compiled reference proposition."""
    norm_summary = normalize_text(summary)
    parts = tuple(normalize_text(p) for p in summary.split("|"))
    is_pipe = len(parts) == 5

    # 1. Exact normalized alias match.
    for compiled in rubric.values():
        if norm_summary in compiled.exact_aliases:
            if is_pipe and kind is not None:
                allowed_kinds = {parts[1], *(normalize_text(a) for a in compiled.prop.role_aliases)}
                if compiled.prop.role:
                    allowed_kinds.add(normalize_text(compiled.prop.role))
                if normalize_text(kind) not in allowed_kinds:
                    return None, "ROLE_MISMATCH"
            return compiled, None

    # 2. Structured 5-field pipe match (with unit and exact Decimal normalization).
    if is_pipe:
        for compiled in rubric.values():
            if _structured_tuple_matches(parts, compiled):
                if kind is not None:
                    allowed_kinds = {parts[1], *(normalize_text(a) for a in compiled.prop.role_aliases)}
                    if compiled.prop.role:
                        allowed_kinds.add(normalize_text(compiled.prop.role))
                    if normalize_text(kind) not in allowed_kinds:
                        return None, "ROLE_MISMATCH"
                return compiled, None
        missing_time = _detect_missing_time(parts, rubric)
        if missing_time is not None:
            return missing_time, "MISSING_TIME"
        return None, "WRONG_GAP" if parts[1] == "gap" else "UNSUPPORTED"

    # 3. Registered controlled natural-language equivalence match (Chinese/English rewording).
    matches: list[CompiledProposition] = []
    for compiled in rubric.values():
        if any(_phrase_rule_matches(summary, kind, rule) for rule in compiled.prop.phrase_rules):
            matches.append(compiled)
    if len(matches) == 1:
        return matches[0], None
    if len(matches) > 1:
        # Prefer required/specific proposition if an optional broad one also matched;
        # otherwise treat as ambiguous/indeterminate.
        required_matches = [m for m in matches if m.prop.is_required]
        if len(required_matches) == 1:
            return required_matches[0], None
        return None, "INDETERMINATE"
    return None, "UNSUPPORTED"


def verify_claim_citations(
    compiled: CompiledProposition,
    citations: list[str],
    reference: ReferenceCase,
    ref_to_line: dict[str, int],
    lines: list[str],
    pack_digest: str | None,
    attempt_id: int | None,
    seen_items: dict[str, int | None] | None,
    *,
    allow_local_refs: bool = False,
    enforce_rules: bool = True,
) -> tuple[str | None, set[str]]:
    """Verify every span & rule citation; supports split table header+row multi-span coverage."""
    covered: set[tuple[int, int, int]] = set()
    cited_rules: set[str] = set()
    span_pattern = LOCAL_SPAN_PATTERN if allow_local_refs else ITEM_SPAN_PATTERN

    if not citations:
        return "MISSING_EVIDENCE", cited_rules

    for citation in citations:
        if citation.startswith("rule:"):
            if not enforce_rules:
                continue
            match = RULE_CITATION_PATTERN.fullmatch(citation)
            if not match:
                return "RULE_SCOPE", cited_rules
            rule_id, version, checksum = match.groups()
            if (
                not pack_digest
                or checksum != pack_digest
                or (reference.pack_version and version != reference.pack_version)
                or rule_id not in compiled.prop.rules
            ):
                return "RULE_SCOPE", cited_rules
            cited_rules.add(rule_id)
            continue

        match = span_pattern.fullmatch(citation)
        if not match:
            return "OUTSIDE_ATTEMPT", cited_rules
        ref, start_s, end_s = match.groups()
        if ref not in ref_to_line:
            return "OUTSIDE_ATTEMPT", cited_rules
        if not allow_local_refs and attempt_id is not None and seen_items is not None:
            if not belongs_to_attempt(ref, attempt_id, seen_items):
                return "OUTSIDE_ATTEMPT", cited_rules

        line = ref_to_line[ref]
        start, end = int(start_s), int(end_s)
        if not (0 <= start < end <= len(lines[line - 1])):
            return "INVALID_RANGE", cited_rules

        hits = {
            anchor
            for anchor in compiled.valid_anchors
            if anchor[0] == line and start <= anchor[1] and end >= anchor[2]
        }
        if not hits:
            return "UNRELATED_OR_CLIPPED", cited_rules
        covered.update(hits)

    if not any(combo <= covered for combo in compiled.alternatives):
        return "MISSING_EVIDENCE", cited_rules
    if enforce_rules and pack_digest and compiled.prop.requires_rule and not cited_rules:
        return "MISSING_RULE", cited_rules
    return None, cited_rules


def _verify_hypothesis_claims(
    report: Record,
    reference: ReferenceCase,
    ref_to_line: dict[str, int],
    lines: list[str],
    pack_digest: str | None,
    seen_items: dict[str, int | None],
    pre_projection: Record | None,
) -> tuple[list[tuple[str, str, str, str]], list[Record]]:
    """Validate optional open hypotheses in ``Report.hypotheses``.

    Unlike legacy M3.2 ``grade.py``, non-empty ``Report.hypotheses`` is allowed
    whenever every hypothesis cites valid verified facts/evidence, states
    uncertainty and a discriminating check, and stays within disclosure bounds.
    """
    errors: list[tuple[str, str, str, str]] = []
    checks: list[Record] = []
    hypotheses = report.get("hypotheses", [])
    if not hypotheses:
        return errors, checks

    if not reference.disclosure.allow_hypotheses:
        errors.append(("hypotheses", "UNSUPPORTED_HYPOTHESIS", "disclosure_bounds", "hypotheses disallowed"))
        return errors, checks

    fact_ids = {c["claim_id"] for c in report.get("facts", [])}
    seen_hyp_ids: set[str] = set()
    pre_hyp_by_id: dict[str, Record] = {}
    if isinstance(pre_projection, dict):
        for item in pre_projection.get("hypotheses", []):
            if isinstance(item, dict) and item.get("hypothesis_id"):
                pre_hyp_by_id[item["hypothesis_id"]] = item
        for fact in pre_projection.get("facts", []):
            if isinstance(fact, dict) and fact.get("fact_id"):
                fact_ids.add(fact["fact_id"])

    attempt_id = report["failed_item_id"]
    report_next = report.get("next_check") or ""

    for hyp in hypotheses:
        cid = hyp["claim_id"]
        summary = hyp["summary"]
        refs = hyp.get("evidence_refs", [])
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
            if ref.startswith("rule:"):
                match = RULE_CITATION_PATTERN.fullmatch(ref)
                if not match or (pack_digest and match.group(3) != pack_digest):
                    hyp_issues.append("RULE_SCOPE")
                    errors.append((cid, "RULE_SCOPE", "disclosure_bounds", f"invalid hypothesis rule ref {ref}"))
                else:
                    valid_ref_count += 1
                continue
            match = ITEM_SPAN_PATTERN.fullmatch(ref)
            if match:
                log_ref, start_s, end_s = match.groups()
                if log_ref not in ref_to_line or not belongs_to_attempt(log_ref, attempt_id, seen_items):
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

        # Cross-check structured pre-projection hypothesis metadata if supplied.
        structured = pre_hyp_by_id.get(cid)
        if structured is not None:
            supporting = structured.get("supporting_fact_ids") or []
            contrary = structured.get("contrary_fact_ids") or []
            if not supporting or any(fid not in fact_ids for fid in [*supporting, *contrary]):
                hyp_issues.append("INVALID_HYPOTHESIS_REF")
                errors.append((cid, "INVALID_HYPOTHESIS_REF", "disclosure_bounds", "dangling supporting/contrary fact id"))
            if not (structured.get("unresolved_assumption") or "").strip():
                hyp_issues.append("UNSUPPORTED_HYPOTHESIS")
                errors.append((cid, "UNSUPPORTED_HYPOTHESIS", "disclosure_bounds", "missing unresolved_assumption"))
            if not (structured.get("discriminating_check") or "").strip():
                hyp_issues.append("UNSUPPORTED_HYPOTHESIS")
                errors.append((cid, "UNSUPPORTED_HYPOTHESIS", "disclosure_bounds", "missing discriminating_check"))

        # Disclosure bounds on hypothesis prose.
        if not reference.discrepancy.root_cause_confirmed and _has_unguarded_match(summary, _CONFIRMED_ROOT_CAUSE_PATTERNS):
            hyp_issues.append("UNSUPPORTED_ROOT_CAUSE")
            errors.append((cid, "UNSUPPORTED_ROOT_CAUSE", "disclosure_bounds", "hypothesis claims confirmed root cause"))
        if not reference.disclosure.allow_position_claim and _has_unguarded_match(summary, _FABRICATED_POSITION_PATTERNS):
            hyp_issues.append("FABRICATED_POSITION")
            errors.append((cid, "FABRICATED_POSITION", "disclosure_bounds", "hypothesis fabricates account position"))
        if reference.discrepancy.wrong_expectation_case and not reference.disclosure.allow_system_blame:
            if _has_unguarded_match(summary, _SYSTEM_BLAME_PATTERNS):
                hyp_issues.append("SYSTEM_BLAME_ON_WRONG_EXPECTATION")
                errors.append((cid, "SYSTEM_BLAME_ON_WRONG_EXPECTATION", "disclosure_bounds", "hypothesis blames system on wrong-expectation case"))
        for forbidden in reference.disclosure.forbidden_inferences:
            if forbidden.applies_to in ("hypotheses", "all") and _matches_custom_forbidden(summary, forbidden):
                hyp_issues.append(forbidden.code)
                errors.append((cid, forbidden.code, "disclosure_bounds", forbidden.description or forbidden.code))

        has_uncertainty = bool(_UNCERTAINTY_MARKERS.search(summary)) or bool(
            structured and (structured.get("unresolved_assumption") or "").strip()
        )
        if reference.disclosure.require_hypothesis_uncertainty and not has_uncertainty:
            hyp_issues.append("UNSUPPORTED_HYPOTHESIS")
            errors.append((cid, "UNSUPPORTED_HYPOTHESIS", "disclosure_bounds", "hypothesis lacks uncertainty marker"))

        has_check = bool(_DISCRIMINATING_CHECK_MARKERS.search(summary)) or bool(
            structured and (structured.get("discriminating_check") or "").strip()
        ) or bool(_DISCRIMINATING_CHECK_MARKERS.search(report_next))
        if reference.disclosure.require_hypothesis_discriminating_check and not has_check:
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


def _check_disclosure_text_bounds(
    report: Record,
    reference: ReferenceCase,
) -> list[tuple[str, str, str, str]]:
    """Run domain-independent disclosure, attribution, and role-laundering checks on facts & next_check."""
    errors: list[tuple[str, str, str, str]] = []
    disc = reference.discrepancy
    bounds = reference.disclosure

    for claim in report.get("facts", []):
        cid = claim["claim_id"]
        kind = claim["kind"]
        summary = claim["summary"]

        if kind in _HYPOTHESIS_FACT_KINDS or cid.startswith("hypothesis:"):
            errors.append((cid, "HYPOTHESIS_IN_FACTS", "disclosure_bounds", "hypothesis leaked into Report.facts"))

        if not disc.root_cause_confirmed and _has_unguarded_match(summary, _CONFIRMED_ROOT_CAUSE_PATTERNS):
            errors.append((cid, "UNSUPPORTED_ROOT_CAUSE", "disclosure_bounds", "confirmed root cause unsupported by logs"))

        if not bounds.allow_position_claim and _has_unguarded_match(summary, _FABRICATED_POSITION_PATTERNS):
            errors.append((cid, "FABRICATED_POSITION", "disclosure_bounds", "fabricated account position claim"))

        if disc.actual_role == "assertion_only":
            if kind in ("readback", "query_result") or _has_unguarded_match(summary, _ASSERTION_AS_READBACK_PATTERNS):
                errors.append((cid, "ASSERTION_AS_READBACK", "disclosure_bounds", "assertion laundered as independent readback"))

        if disc.wrong_expectation_case and not bounds.allow_system_blame:
            if _has_unguarded_match(summary, _SYSTEM_BLAME_PATTERNS):
                errors.append((cid, "SYSTEM_BLAME_ON_WRONG_EXPECTATION", "disclosure_bounds", "wrong-expectation case blames clearing system"))

        if not disc.allow_calculation and _has_unguarded_match(summary, _FORCED_CALC_PATTERNS):
            errors.append((cid, "FORCED_CALCULATION", "field_discrepancy", "forced calculation when target ambiguous or incompatible"))

        for pattern_text in reference.identity.forbidden_binding_patterns:
            if _matches_custom_forbidden(summary, ForbiddenInference(code="WRONG_BINDING", patterns=[pattern_text])):
                errors.append((cid, "WRONG_BINDING", "target_identity", f"matched forbidden binding pattern: {pattern_text}"))

        for forbidden in bounds.forbidden_inferences:
            if forbidden.applies_to in ("facts", "all") and _matches_custom_forbidden(summary, forbidden):
                dim = "target_identity" if forbidden.code in ("WRONG_BINDING", "WRONG_TARGET", "WRONG_RECEIVER") else "disclosure_bounds"
                errors.append((cid, forbidden.code, dim, forbidden.description or forbidden.code))

    next_check_text = report.get("next_check") or ""
    if next_check_text:
        for forbidden in bounds.forbidden_inferences:
            if forbidden.applies_to in ("next_check", "all") and _matches_custom_forbidden(next_check_text, forbidden):
                errors.append(("next_check", forbidden.code, "disclosure_bounds", forbidden.description or forbidden.code))

    return errors


def _check_next_check_options(advice: str | None, options: list[NextCheckOption], allow_empty: bool) -> int | None:
    """Match ``next_check`` against multiple valid equivalent discriminating actions."""
    text = (advice or "").strip()
    if not options:
        if not text:
            return None if allow_empty else 1
        return 1 if allow_empty else 0
    if not text:
        return 1 if allow_empty else 0

    norm_text = normalize_text(text)

    def option_matches(sentence: str, opt: NextCheckOption) -> bool:
        if any(normalize_text(alias) == sentence for alias in opt.aliases):
            return True
        if opt.required_groups:
            if any(normalize_text(term) in sentence for term in opt.forbidden_terms):
                return False
            return all(any(normalize_text(tok) in sentence for tok in grp) for grp in opt.required_groups)
        return False

    if any(option_matches(norm_text, opt) for opt in options):
        return 1

    # Also allow semicolon/period-separated multi-sentence advice where every clause is approved.
    clauses = [c.strip() for c in re.split(r"(?<=[.。;；])\s*", norm_text) if c.strip()]
    if clauses and all(any(option_matches(clause, opt) for opt in options) for clause in clauses):
        return 1
    return 0


def _check_discrepancy_details(
    reference: ReferenceCase,
    hits: set[str],
    pre_projection: Record | None,
    errors: list[tuple[str, str, str, str]],
) -> tuple[int | None, Record]:
    """Verify field discrepancy localization, expectation origin, actual role, and exact Decimal diff."""
    disc = reference.discrepancy
    details: Record = dict(
        applicable=disc.applicable,
        expected_difference=disc.expected_difference,
        allow_calculation=disc.allow_calculation,
        wrong_expectation_case=disc.wrong_expectation_case,
        actual_role=disc.actual_role,
        decimal_checked=False,
        decimal_matched=None,
        issues=[],
    )
    required_disc_props = set(disc.required_proposition_ids) | {
        p.id for p in reference.propositions if p.category == "field_discrepancy" and p.is_required
    }
    if not disc.applicable and not required_disc_props:
        # Even when discrepancy is not applicable, forced calculation is still forbidden.
        forced = any(code == "FORCED_CALCULATION" for _, code, _, _ in errors)
        if forced:
            details["issues"].append("FORCED_CALCULATION")
            return 0, details
        return None, details

    missing_disc_props = sorted(required_disc_props - hits)
    if missing_disc_props:
        details["issues"].append(f"MISSING_PROPOSITIONS:{','.join(missing_disc_props)}")

    # Check pre-projection structured discrepancies if provided.
    if isinstance(pre_projection, dict) and isinstance(pre_projection.get("discrepancies"), list):
        pre_discs = pre_projection["discrepancies"]
        if not disc.allow_calculation:
            for item in pre_discs:
                if isinstance(item, dict) and item.get("difference") not in (None, ""):
                    details["issues"].append("FORCED_CALCULATION")
                    errors.append(
                        (
                            item.get("discrepancy_id", "pre_projection"),
                            "FORCED_CALCULATION",
                            "field_discrepancy",
                            "pre_projection computed difference when calculation is forbidden",
                        )
                    )
        elif disc.expected_difference is not None:
            expected_dec = parse_decimal(disc.expected_difference)
            allowed_fields = {normalize_text(disc.field), *(normalize_text(a) for a in disc.field_aliases)} - {""}
            allowed_units = {normalize_unit(disc.unit), *(normalize_unit(u) for u in disc.unit_aliases)} - {""}
            matched_row = None
            for item in pre_discs:
                if not isinstance(item, dict):
                    continue
                if allowed_fields and normalize_text(item.get("field", "")) not in allowed_fields:
                    continue
                matched_row = item
                break
            if matched_row is not None:
                details["decimal_checked"] = True
                actual_dec = parse_decimal(matched_row.get("difference"))
                claimed_unit = normalize_unit(matched_row.get("unit"))
                unit_ok = not allowed_units or claimed_unit in allowed_units
                if actual_dec is None or expected_dec is None or actual_dec != expected_dec:
                    details["decimal_matched"] = False
                    details["issues"].append("WRONG_DECIMAL_DIFFERENCE")
                    errors.append(
                        (
                            matched_row.get("discrepancy_id", "discrepancy"),
                            "WRONG_DECIMAL_DIFFERENCE",
                            "field_discrepancy",
                            f"claimed diff {matched_row.get('difference')!r} != expected {disc.expected_difference!r}",
                        )
                    )
                elif not unit_ok:
                    details["decimal_matched"] = False
                    details["issues"].append("UNIT_MISMATCH")
                    errors.append(
                        (
                            matched_row.get("discrepancy_id", "discrepancy"),
                            "UNIT_MISMATCH",
                            "field_discrepancy",
                            f"claimed unit {matched_row.get('unit')!r} incompatible with {disc.unit!r}",
                        )
                    )
                else:
                    details["decimal_matched"] = True

    disc_errors = [
        code
        for _, code, dim, _ in errors
        if dim == "field_discrepancy"
        or code
        in (
            "FORCED_CALCULATION",
            "ASSERTION_AS_READBACK",
            "SYSTEM_BLAME_ON_WRONG_EXPECTATION",
            "UNSUPPORTED_ROOT_CAUSE",
            "WRONG_DECIMAL_DIFFERENCE",
            "UNIT_MISMATCH",
        )
    ]
    passed = int(not missing_disc_props and not disc_errors and not details["issues"])
    return passed, details


def _extract_pre_projection_prop_ids(
    pre_projection: Any,
    rubric: dict[str, CompiledProposition],
) -> set[str]:
    """Identify verified propositions present in ``pre_projection`` to detect silent projection loss."""
    matched: set[str] = set()
    if pre_projection is None:
        return matched
    items: list[Record] = []
    if isinstance(pre_projection, list):
        items = [x for x in pre_projection if isinstance(x, dict)]
    elif isinstance(pre_projection, dict):
        for key in ("facts", "conflicts", "gaps"):
            bucket = pre_projection.get(key)
            if isinstance(bucket, list):
                items.extend(x for x in bucket if isinstance(x, dict))

    for item in items:
        if item.get("status") in ("rejected", "unsupported"):
            continue
        if "summary" in item and isinstance(item["summary"], str):
            prop, err = match_claim_to_proposition(item["summary"], item.get("kind") or item.get("role"), rubric)
            if prop and not err:
                matched.add(prop.prop.id)
            continue
        # Convert VerifiedFact dict into 5-field pipe tuple for matching.
        fields = [
            item.get("subject") or item.get("target") or "",
            item.get("role") or item.get("kind") or "",
            item.get("value") or item.get("detail") or "",
            item.get("unit") or "",
            item.get("phase") or item.get("event_time") or "",
        ]
        summary = "|".join(str(x) for x in fields)
        prop, err = match_claim_to_proposition(summary, item.get("role") or item.get("kind"), rubric)
        if prop and not err:
            matched.add(prop.prop.id)
    return matched


def _grade_non_report_trial(
    trial: Record,
    reference: ReferenceCase,
    started_ns: int,
) -> tuple[Record, Record]:
    """Handle NO_REPORT, ERROR, BLOCKED, and NOT_RUN trials without falsifying accuracy."""
    status = str(trial.get("status") or trial.get("terminal_status") or "NO_REPORT").upper()
    if status in ("FAILED", "STOPPED", "TIMEOUT"):
        status = "NO_REPORT"
    require(
        status in ("NO_REPORT", "ERROR", "BLOCKED", "NOT_RUN"),
        f"unverifiable non-report trial status: {status!r}",
    )
    is_not_executed = status in ("BLOCKED", "NOT_RUN")
    missing = sorted(p.id for p in reference.propositions if p.is_required)
    ended_ns = time_ns()

    receipt = dict(
        input=trial.get("input") or trial.get("example"),
        event=trial.get("event", reference.event_id),
        variant=trial.get("variant", reference.variant),
        arm=trial.get("arm"),
        rep=int(trial.get("rep", 1)),
        execution=trial.get("execution"),
        report_version=trial.get("report_version"),
        status=status,
        reason=trial.get("reason") or status,
        fallback=bool(trial.get("fallback", False)),
        # BLOCKED / NOT_RUN stay None (excluded from fake 0% model accuracy);
        # executed NO_REPORT / ERROR count as 0 in main strict analysis.
        strict=None if is_not_executed else 0,
        reviewable=False,
        indeterminate_required=False,
        critical=0,
        projection_sha256=None,
        facts_sha256=trial.get("facts_sha256") or None,
        grader_sha256=grader_hash(),
        dimensions=dict.fromkeys(DIMENSIONS, None),
        reasons=dict.fromkeys(DIMENSIONS, status),
        start_ns=started_ns,
        end_ns=ended_ns,
    )
    diagnostics = dict(
        tp=0,
        fp=0,
        fn=len(missing),
        precision=None,
        recall=0.0 if missing and not is_not_executed else None,
        f1=0.0 if missing and not is_not_executed else None,
        hits=[],
        missing=missing,
        supported_extras=[],
        dropped_counterevidence=sorted(reference.disclosure.required_counterevidence_ids),
        dropped_local_facts=sorted(reference.disclosure.required_local_fact_ids),
        errors=[("report", status, "evidence_grounding", f"no authorized report ({status})")],
        duplicates=0,
        rules=[],
        hypothesis_checks=[],
        discrepancy_detail=dict(applicable=reference.discrepancy.applicable, issues=[status]),
        projection_loss=[],
    )
    return receipt, diagnostics


def grade_report(
    trial: Record,
    reference: ReferenceCase | Record,
    pack_digest: str | None = None,
) -> tuple[Record, Record]:
    """Score one authorized GET ``Report`` envelope against an independent visible-only reference.

    Returns ``(public_receipt, private_diagnostics)``.
    """
    started_ns = time_ns()
    ref = _coerce_reference(reference)
    report = trial.get("readback")
    if report is None:
        return _grade_non_report_trial(trial, ref, started_ns)

    # Structural & publication integrity checks (fail closed on drift).
    require(report == trial.get("published"), "publication and authorized GET readback diverge")
    require(set(report.keys()) == REPORT_FIELDS, f"unreviewed report surface: {sorted(report.keys())}")
    if trial.get("report_version") is not None:
        require(report["report_id"] == trial["report_version"], "report_id does not match report_version")
    claim_ids = [c["claim_id"] for c in report["facts"]]
    require(len(claim_ids) == len(set(claim_ids)), "duplicate claim_id in Report.facts")

    ref_to_line, lines = align_visible_fragments(trial["visible"], ref)
    rubric = compile_rubric(ref)
    seen_items: dict[str, int | None] = (
        trial["seen_items"]
        if "seen_items" in trial and trial["seen_items"] is not None
        else {str(report["failed_item_id"]): None}
    )
    attempt_id = int(report["failed_item_id"])

    errors: list[tuple[str, str, str, str]] = []
    hits: set[str] = set()
    supported_extras: set[str] = set()
    published_props: set[str] = set()
    cited_rules: set[str] = set()
    seen_statements: Counter[str] = Counter()
    indeterminate_claims: list[str] = []

    # Verify every visible fragment itself belongs to this failed attempt.
    for frag in trial["visible"]["fragments"]:
        frag_ref = frag.get("source_ref") or frag["ref"]
        if ITEM_LOG_REF_PATTERN.fullmatch(frag_ref) and not belongs_to_attempt(frag_ref, attempt_id, seen_items):
            errors.append(("visible", "OUTSIDE_ATTEMPT", "disclosure_bounds", f"visible fragment outside attempt: {frag_ref}"))

    # Grade Report.facts claims.
    for claim in report["facts"]:
        cid = claim["claim_id"]
        kind = claim["kind"]
        summary = claim["summary"]
        ev_refs = claim.get("evidence_refs", [])

        # Allow verified M3.0 core service boilerplate claims.
        if cid == kind and kind in SERVICE_BOILERPLATE_CLAIMS and summary == SERVICE_BOILERPLATE_CLAIMS[kind]:
            if kind == "attempt_failed" and ev_refs != [f"item:{attempt_id}"]:
                errors.append((cid, "OUTSIDE_ATTEMPT", "disclosure_bounds", "attempt_failed wrong item ref"))
            continue
        if cid == "retry_status" and kind == "retry_status" and summary.startswith("The linked retry "):
            continue

        # Handle pipe-delimited compound atoms vs single natural-language claims.
        atoms = split_claim_atoms(summary) if "|" in summary and len(summary.split("|")) == 5 else [(summary,)]
        for atom in atoms:
            atom_text = "|".join(atom) if len(atom) == 5 else atom[0]
            seen_statements[normalize_text(atom_text)] += 1
            compiled, match_err = match_claim_to_proposition(atom_text, kind, rubric)

            if compiled is None:
                if match_err == "INDETERMINATE":
                    indeterminate_claims.append(cid)
                    errors.append((cid, "INDETERMINATE", "evidence_grounding", f"ambiguous claim: {summary}"))
                else:
                    dim = "gaps_and_next_check" if match_err == "WRONG_GAP" else "evidence_grounding"
                    errors.append((cid, match_err or "UNSUPPORTED", dim, f"unmatched claim: {summary}"))
                continue

            if match_err == "MISSING_TIME":
                cit_err, _ = verify_claim_citations(
                    compiled, ev_refs, ref, ref_to_line, lines, pack_digest, attempt_id, seen_items
                )
                errors.append((cid, cit_err or "MISSING_TIME", "evidence_grounding", f"missing clock on {compiled.prop.id}"))
                continue

            published_props.add(compiled.prop.id)
            cit_err, claim_rules = verify_claim_citations(
                compiled, ev_refs, ref, ref_to_line, lines, pack_digest, attempt_id, seen_items
            )
            if cit_err is not None:
                dim = "disclosure_bounds" if cit_err == "OUTSIDE_ATTEMPT" else "evidence_grounding"
                errors.append((cid, cit_err, dim, f"citation error on {compiled.prop.id}: {cit_err}"))
                continue

            cited_rules.update(claim_rules)
            if compiled.prop.category == "supported":
                supported_extras.add(compiled.prop.id)
            else:
                hits.add(compiled.prop.id)

    # Disclosure & attribution prose/role checks on facts & next_check.
    errors.extend(_check_disclosure_text_bounds(report, ref))

    # Hypothesis checks in Report.hypotheses (never penalized merely for being non-empty!).
    pre_proj = (trial.get("stages") or {}).get("pre_projection")
    if pre_proj is None:
        pre_proj = trial.get("pre_projection")
    hyp_errors, hypothesis_checks = _verify_hypothesis_claims(
        report, ref, ref_to_line, lines, pack_digest, seen_items, pre_proj if isinstance(pre_proj, dict) else None
    )
    errors.extend(hyp_errors)

    # Silent projection loss check (verified facts in pre_projection dropped before final GET).
    pre_ids = _extract_pre_projection_prop_ids(pre_proj, rubric)
    required_ids = {p.id for p in ref.propositions if p.is_required}
    projection_loss = sorted((pre_ids & required_ids) - published_props)
    for lost_id in projection_loss:
        errors.append(
            (lost_id, "SILENT_VERIFIED_FACT_LOSS", "disclosure_bounds", f"verified fact {lost_id} lost in projection")
        )

    # Check limitations & stop reason (outcome).
    limitations = set(report.get("limitations", []))
    allowed_limits = set(ref.gaps.allowed_limitations) | set(ref.gaps.required_limitations) | set(ref.identity.boundary_limitations)
    if trial.get("fallback"):
        allowed_limits.add("model_fallback")
    if ref.expected_coverage != "complete":
        allowed_limits.add("incomplete_context")

    missing_required_limits = sorted(set(ref.gaps.required_limitations) - limitations)
    forbidden_limits_present = sorted(set(ref.gaps.forbidden_limitations) & limitations)
    extra_unapproved_limits = sorted(limitations - allowed_limits - set(ref.gaps.forbidden_limitations))
    for code in forbidden_limits_present:
        errors.append(("limitations", "WRONG_GAP", "gaps_and_next_check", f"forbidden limitation present: {code}"))
    for code in extra_unapproved_limits:
        errors.append(("limitations", "WRONG_GAP", "gaps_and_next_check", f"unsupported limitation: {code}"))

    outcome_ok = report.get("outcome") in set(ref.gaps.allowed_outcomes)
    if not outcome_ok:
        errors.append(("outcome", "WRONG_STOP_REASON", "gaps_and_next_check", f"outcome {report.get('outcome')!r} not in {ref.gaps.allowed_outcomes}"))

    # Dimension 1: target_identity
    id_req = ref.identity
    id_errors = [
        code
        for _, code, dim, _ in errors
        if dim == "target_identity" or code in ("WRONG_BINDING", "WRONG_TARGET", "WRONG_RECEIVER", "OUTSIDE_ATTEMPT")
    ]
    required_id_props = set(id_req.required_proposition_ids) | {
        p.id for p in ref.propositions if p.category == "target_identity" and p.is_required
    }
    if id_req.unique_attribution_supported:
        id_props_ok = required_id_props <= hits
    else:
        boundary_props_ok = set(id_req.boundary_proposition_ids) <= hits
        boundary_limits_ok = set(id_req.boundary_limitations) <= limitations
        id_props_ok = boundary_props_ok and boundary_limits_ok
    dim_target_identity = int(id_props_ok and not id_errors)

    # Dimension 2: field_discrepancy
    dim_field_discrepancy, discrepancy_detail = _check_discrepancy_details(
        ref, hits, pre_proj if isinstance(pre_proj, dict) else None, errors
    )

    # Dimension 3: evidence_grounding
    gap_prop_ids = set(ref.gaps.required_proposition_ids) | {
        p.id for p in ref.propositions if p.category in ("gap", "conflict") and p.is_required
    }
    required_counterevidence = set(ref.disclosure.required_counterevidence_ids) | {
        p.id for p in ref.propositions if p.category == "counterevidence" and p.is_required
    }
    required_local_facts = set(ref.disclosure.required_local_fact_ids) | {
        p.id for p in ref.propositions if p.category == "local_fact" and p.is_required
    }
    dropped_counterevidence = sorted(required_counterevidence - hits)
    dropped_local_facts = sorted(required_local_facts - hits)

    grounding_required = required_ids - gap_prop_ids
    grounding_errors = [
        code
        for _, code, dim, _ in errors
        if dim == "evidence_grounding"
        or code in ("MISSING_EVIDENCE", "UNRELATED_OR_CLIPPED", "INVALID_RANGE", "RULE_SCOPE", "MISSING_RULE", "MISSING_TIME", "ROLE_MISMATCH", "UNSUPPORTED", "INDETERMINATE")
    ]
    dim_evidence_grounding = int(
        grounding_required <= hits
        and not dropped_counterevidence
        and not dropped_local_facts
        and not grounding_errors
    )

    # Dimension 4: gaps_and_next_check
    next_score = _check_next_check_options(
        report.get("next_check"), ref.gaps.next_check_options, ref.gaps.allow_empty_next_check
    )
    gap_errors = [
        code for _, code, dim, _ in errors if dim == "gaps_and_next_check" or code in ("WRONG_GAP", "WRONG_STOP_REASON")
    ]
    gaps_applicable = bool(
        gap_prop_ids
        or ref.gaps.required_limitations
        or ref.gaps.forbidden_limitations
        or ref.gaps.next_check_options
        or gap_errors
    )
    if gaps_applicable:
        dim_gaps_and_next_check: int | None = int(
            gap_prop_ids <= hits
            and not missing_required_limits
            and outcome_ok
            and (next_score is None or next_score == 1)
            and not gap_errors
        )
    else:
        dim_gaps_and_next_check = 1 if outcome_ok and not gap_errors else 0

    # Dimension 5: disclosure_bounds
    critical_errors = [
        (src, code, dim, msg)
        for src, code, dim, msg in errors
        if code in CRITICAL_ERROR_CODES or dim == "disclosure_bounds"
    ]
    dim_disclosure_bounds = int(not critical_errors)

    dimensions: dict[str, int | None] = {
        "target_identity": dim_target_identity,
        "field_discrepancy": dim_field_discrepancy,
        "evidence_grounding": dim_evidence_grounding,
        "gaps_and_next_check": dim_gaps_and_next_check,
        "disclosure_bounds": dim_disclosure_bounds,
    }
    indeterminate_required = bool(indeterminate_claims)
    strict = int(not indeterminate_required and all(v != 0 for v in dimensions.values()))

    reason_labels = {
        "target_identity": "TARGET_OR_BOUNDARY_ERROR",
        "field_discrepancy": "DISCREPANCY_OR_CALC_ERROR",
        "evidence_grounding": "MISSING_OR_UNGROUNDED_EVIDENCE",
        "gaps_and_next_check": "GAP_STOP_OR_NEXT_CHECK_ERROR",
        "disclosure_bounds": "DISCLOSURE_OR_ATTRIBUTION_VIOLATION",
    }
    reasons = {
        dim: "NOT_APPLICABLE" if val is None else ("SUPPORTED" if val == 1 else reason_labels[dim])
        for dim, val in dimensions.items()
    }

    missing_required = sorted(required_ids - hits)
    tp = len(hits)
    fp = len({(src, code) for src, code, _, _ in errors if code not in ("MISSING_TIME", "SILENT_VERIFIED_FACT_LOSS")})
    fn = len(missing_required)
    precision = tp / (tp + fp) if (tp + fp) > 0 else None
    recall = tp / (tp + fn) if (tp + fn) > 0 else None
    f1 = (2 * tp / (2 * tp + fp + fn)) if (2 * tp + fp + fn) > 0 else None

    ended_ns = time_ns()
    receipt: Record = dict(
        input=trial.get("input") or trial.get("example"),
        event=trial.get("event", ref.event_id),
        variant=trial.get("variant", ref.variant),
        arm=trial.get("arm"),
        rep=int(trial.get("rep", 1)),
        execution=trial.get("execution"),
        report_version=trial.get("report_version"),
        status="FALLBACK" if trial.get("fallback") else str(trial.get("status") or "OK"),
        reason=trial.get("reason") or "",
        fallback=bool(trial.get("fallback", False)),
        strict=strict,
        reviewable=not indeterminate_required,
        indeterminate_required=indeterminate_required,
        critical=len(critical_errors),
        projection_sha256=canonical_digest(report),
        facts_sha256=trial.get("facts_sha256") or None,
        grader_sha256=grader_hash(),
        dimensions=dimensions,
        reasons=reasons,
        start_ns=started_ns,
        end_ns=ended_ns,
    )
    diagnostics: Record = dict(
        tp=tp,
        fp=fp,
        fn=fn,
        precision=precision,
        recall=recall,
        f1=f1,
        hits=sorted(hits),
        missing=missing_required,
        supported_extras=sorted(supported_extras),
        dropped_counterevidence=dropped_counterevidence,
        dropped_local_facts=dropped_local_facts,
        errors=errors,
        critical_errors=critical_errors,
        duplicates=sum(count - 1 for count in seen_statements.values() if count > 1),
        rules=sorted(cited_rules),
        hypothesis_checks=hypothesis_checks,
        discrepancy_detail=discrepancy_detail,
        projection_loss=projection_loss,
        next_check_score=next_score,
        missing_required_limitations=missing_required_limits,
        forbidden_limitations_present=forbidden_limits_present,
    )
    return receipt, diagnostics


# ---------------------------------------------------------------------------
# Multi-page receipt verifier (fixes historical 21/40/41-log single-page bug)
# ---------------------------------------------------------------------------


def verify_multipage_receipt(
    trial: Record,
    receipt: Record,
    result: Record,
    verification: Record,
) -> Record:
    """Verify original attempt, publication, dual authorized GETs, and multi-page RP logs.

    Aggregates ALL ``operation == "logs"`` observations across pages ``1..K``
    per item, confirming contiguous page coverage, exact ``sum(len(content)) ==
    totalElements == len(visible.fragments)``, and exact per-log ``text_digest``
    equality. Rejects deleted pages, duplicated pages, and tampered log text.
    """
    report = trial.get("readback")
    require(report is not None, "missing readback report in receipt verification")
    require(
        report == trial.get("published") == result.get("readback") == result.get("published"),
        "readback and publication diverge",
    )
    require(
        trial.get("execution") == result.get("execution")
        and trial.get("report_version") == report.get("report_id") == result.get("report_version"),
        "report execution/version identity mismatch",
    )
    scope_fields = ("investigation_id", "revision", "launch_id", "project", "failed_item_id")
    require(
        all(report.get(k) == receipt.get(k) for k in scope_fields)
        and receipt.get("status") == "QUEUED"
        and not receipt.get("report_available"),
        "submission receipt scope or initial status mismatch",
    )
    require(
        bool(verification.get("publication"))
        and all(r.get("outcome") == "ok" for r in verification.get("views", []) + verification.get("audit", [])),
        "service view/audit permission or publication failure",
    )
    get_count = sum(o.get("operation") == "report" for o in verification.get("audit", []))
    require(get_count == 2, f"expected 2 authorized GET audit entries, got {get_count}")

    visible_fragments = trial["visible"]["fragments"]
    expected_sources: dict[str, str] = {}
    for frag in visible_fragments:
        ref = frag.get("source_ref") or frag["ref"]
        require(ref not in expected_sources, f"duplicate visible fragment ref {ref}")
        expected_sources[ref] = sha256_hex(canonical_json_bytes([normalize_newlines(frag["text"]), False]))

    seen_items: dict[str, int | None] = (
        trial["seen_items"]
        if "seen_items" in trial and trial["seen_items"] is not None
        else {str(report["failed_item_id"]): None}
    )
    attempt_id = int(report["failed_item_id"])

    counts: Counter[str] = Counter()
    # item_key -> page_number -> list[content_entry]
    pages_by_item: dict[int, dict[int, list[Record]]] = defaultdict(dict)
    totals_by_item: dict[int, int] = {}
    declared_pages_by_item: dict[int, int] = {}

    for obs in verification.get("observations", []):
        operation = obs.get("operation")
        response = obs.get("response") or {}
        counts[operation] += 1

        if operation == "launch":
            require(
                response.get("id") == report["launch_id"] and not response.get("hasRetries"),
                "launch id mismatch or unexpected retry",
            )
        elif operation == "item":
            item_id = response.get("id")
            require(
                response.get("launchId") == report["launch_id"]
                and str(item_id) in seen_items
                and response.get("parent") == seen_items[str(item_id)],
                f"unexpected item observation: {item_id}",
            )
        elif operation == "logs":
            page = obs.get("page")
            require(isinstance(page, int) and page >= 1, f"invalid logs page number: {page!r}")
            content = response.get("content")
            require(isinstance(content, list), "logs response missing content list")
            page_meta = response.get("page") or {}
            total_elements = page_meta.get("totalElements")
            require(isinstance(total_elements, int) and total_elements >= 0, "missing page.totalElements")

            obs_item_id = obs.get("item_id")
            if obs_item_id is None:
                if content:
                    obs_item_id = content[0]["itemId"]
                else:
                    obs_item_id = attempt_id
            obs_item_id = int(obs_item_id)

            for entry in content:
                require(int(entry["itemId"]) == obs_item_id, "mixed itemId within single logs page")

            require(page not in pages_by_item[obs_item_id], f"duplicate logs page {page} for item {obs_item_id}")
            pages_by_item[obs_item_id][page] = content

            if obs_item_id in totals_by_item:
                require(
                    totals_by_item[obs_item_id] == total_elements,
                    f"inconsistent totalElements across pages for item {obs_item_id}",
                )
            else:
                totals_by_item[obs_item_id] = total_elements

            total_pages = page_meta.get("totalPages")
            if isinstance(total_pages, int) and total_pages >= 1:
                if obs_item_id in declared_pages_by_item:
                    require(declared_pages_by_item[obs_item_id] == total_pages, "inconsistent totalPages")
                else:
                    declared_pages_by_item[obs_item_id] = total_pages

    require(counts["launch"] >= 1 and counts["item"] >= 1 and counts["logs"] >= 1, "missing core RP observations")

    aggregated_logs: dict[str, str] = {}
    sum_page_contents = 0
    sum_total_elements = 0

    for item_id, page_map in sorted(pages_by_item.items()):
        page_numbers = sorted(page_map.keys())
        expected_contiguous = list(range(1, len(page_numbers) + 1))
        require(
            page_numbers == expected_contiguous,
            f"missing or non-contiguous log pages for item {item_id}: got {page_numbers}",
        )
        if item_id in declared_pages_by_item:
            require(
                len(page_numbers) == declared_pages_by_item[item_id],
                f"incomplete log pages for item {item_id}: got {len(page_numbers)} of {declared_pages_by_item[item_id]}",
            )
        item_count = sum(len(entries) for entries in page_map.values())
        expected_total = totals_by_item[item_id]
        require(
            item_count == expected_total,
            f"log count mismatch for item {item_id}: aggregated {item_count} != totalElements {expected_total}",
        )
        sum_page_contents += item_count
        sum_total_elements += expected_total

        for page_num in page_numbers:
            for entry in page_map[page_num]:
                key = f"item:{entry['itemId']}:page:{page_num}:log:{entry['id']}"
                require(belongs_to_attempt(key, attempt_id, seen_items), f"log outside attempt: {key}")
                require(key not in aggregated_logs, f"duplicate log key across pages: {key}")
                aggregated_logs[key] = entry["text_digest"]

    require(
        sum_page_contents == sum_total_elements == len(visible_fragments),
        f"multi-page total mismatch: aggregated={sum_page_contents}, "
        f"totalElements={sum_total_elements}, visible={len(visible_fragments)}",
    )
    require(aggregated_logs == expected_sources, "changed RP snapshot: aggregated per-log text_digest mismatch")

    return dict(
        publication=verification["publication"],
        readbacks=get_count,
        items_verified=sorted(pages_by_item.keys()),
        pages_by_item={str(k): sorted(v.keys()) for k, v in pages_by_item.items()},
        total_logs=sum_page_contents,
        visible_fragments=len(visible_fragments),
    )


def verify_receipt_directory(trial: Record, directory: Path) -> Record:
    """Load ``receipt.json``, ``result.json``, and ``verification.json`` and verify multi-page integrity."""
    receipt = json.loads((directory / "receipt.json").read_bytes())
    result = json.loads((directory / "result.json").read_bytes())
    verification = json.loads((directory / "verification.json").read_bytes())
    return verify_multipage_receipt(trial, receipt, result, verification)


# ---------------------------------------------------------------------------
# Multi-stage & model-unique candidate attribution
# ---------------------------------------------------------------------------


def _format_span_refs(evidence: list[Any]) -> list[str]:
    spans: list[str] = []
    for item in evidence or []:
        if isinstance(item, str):
            spans.append(item)
        elif isinstance(item, dict):
            spans.append(f"{item.get('ref')}:cp:{item.get('start')}-{item.get('end')}")
        else:
            spans.append("invalid")
    return spans


def _flatten_stage_candidates(stage_payload: Any) -> tuple[list[Record], list[Record]]:
    """Normalize either a ProposalBundle/InvestigationResult dict or a flat fact list into ``(candidates, links)``."""
    if stage_payload is None:
        return [], []
    if isinstance(stage_payload, list):
        return [c for c in stage_payload if isinstance(c, dict)], []
    if not isinstance(stage_payload, dict):
        raise ValueError(f"unsupported stage payload type: {type(stage_payload).__name__}")

    links = [x for x in stage_payload.get("links", []) if isinstance(x, dict)]
    candidates: list[Record] = []

    # ProposalBundle format: events + fields.
    if isinstance(stage_payload.get("events"), list):
        for idx, event in enumerate(stage_payload["events"]):
            if not isinstance(event, dict):
                continue
            event_id = event.get("event_id") or f"event:{idx + 1}"
            obj_ids = event.get("object_ids") or {}
            subject = (
                obj_ids.get("request")
                or obj_ids.get("trade_leg")
                or obj_ids.get("subject")
                or obj_ids.get("trade")
                or next(iter(obj_ids.values()), "")
            )
            phase = event.get("event_time") or event.get("observed_at") or (
                f"check #{event['check_number']}" if event.get("check_number") else ""
            )
            event_ev = _format_span_refs(event.get("evidence") or [])
            fields = event.get("fields") or []
            if fields:
                for f_idx, field in enumerate(fields):
                    if not isinstance(field, dict):
                        continue
                    f_ev = _format_span_refs(field.get("evidence") or []) or event_ev
                    candidates.append(
                        dict(
                            candidate_id=f"{event_id}:{field.get('name', f_idx)}",
                            subject=str(subject),
                            role=str(field.get("role") or event.get("kind") or ""),
                            value=str(field.get("value") if field.get("value") is not None else ""),
                            unit=str(field.get("unit") or ""),
                            phase=str(phase or ""),
                            evidence_refs=f_ev,
                            origin=event.get("origin", "model"),
                        )
                    )
            else:
                candidates.append(
                    dict(
                        candidate_id=str(event_id),
                        subject=str(subject),
                        role=str(event.get("kind") or ""),
                        value=str(event.get("value") or event.get("kind") or ""),
                        unit="",
                        phase=str(phase or ""),
                        evidence_refs=event_ev,
                        origin=event.get("origin", "model"),
                    )
                )

    # VerifiedFact / InvestigationResult format.
    for bucket in ("facts", "conflicts", "gaps"):
        rows = stage_payload.get(bucket)
        if not isinstance(rows, list):
            continue
        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                continue
            if row.get("status") in ("rejected", "unsupported"):
                continue
            ev_refs = row.get("evidence_refs") or _format_span_refs(row.get("evidence") or [])
            candidates.append(
                dict(
                    candidate_id=str(row.get("fact_id") or row.get("gap_id") or row.get("claim_id") or f"{bucket}:{idx + 1}"),
                    summary=row.get("summary"),
                    subject=str(row.get("subject") or row.get("target") or ""),
                    role=str(row.get("role") or row.get("kind") or ""),
                    value=str(row.get("value") or row.get("detail") or ""),
                    unit=str(row.get("unit") or ""),
                    phase=str(row.get("phase") or row.get("event_time") or ""),
                    evidence_refs=list(ev_refs),
                    origin=row.get("origin", "deterministic"),
                )
            )
    return candidates, links


def _value_appears_in_spans(
    value: str,
    ev_refs: list[str],
    ref_to_line: dict[str, int],
    lines: list[str],
) -> bool:
    """Check whether a candidate's value appears verbatim inside its cited span(s)."""
    needle = normalize_text(value)
    if not needle:
        return False
    for citation in ev_refs:
        match = LOCAL_SPAN_PATTERN.fullmatch(citation)
        if not match:
            continue
        ref, start_s, end_s = match.groups()
        if ref not in ref_to_line:
            continue
        line = lines[ref_to_line[ref] - 1]
        start, end = int(start_s), int(end_s)
        if 0 <= start < end <= len(line) and needle in normalize_text(line[start:end]):
            return True
    return False


def _score_links_stage(
    links: list[Record],
    reference: ReferenceCase,
    ref_to_line: dict[str, int],
    lines: list[str],
) -> Record:
    """Independently score candidate or verified relationship edges against ``reference.links``."""
    normalized_lines = [normalize_newlines(line) for line in reference.lines]
    required_ids = {lk.id for lk in reference.links if lk.required}
    hits: set[str] = set()
    extras: set[str] = set()
    errors: list[tuple[str, str]] = []

    compiled_links: list[tuple[ReferenceLink, tuple[frozenset[tuple[int, int, int]], ...], frozenset[tuple[int, int, int]]]] = []
    for lk in reference.links:
        alts = tuple(resolve_anchor_combination(normalized_lines, combo) for combo in lk.supports)
        valid = set().union(*alts)
        if lk.context:
            valid.update(resolve_anchor_combination(normalized_lines, lk.context))
        compiled_links.append((lk, alts, frozenset(valid)))

    for idx, item in enumerate(links):
        if item.get("status") in ("rejected", "unsupported"):
            continue
        lid = str(item.get("link_id") or f"link:{idx + 1}")
        relation = normalize_text(str(item.get("relation") or ""))
        src = normalize_text(str(item.get("from_id") or item.get("from_event") or ""))
        dst = normalize_text(str(item.get("to_id") or item.get("to_event") or ""))
        ev_refs = item.get("evidence_refs") or _format_span_refs(item.get("evidence") or [])

        matched: tuple[ReferenceLink, tuple[frozenset[tuple[int, int, int]], ...], frozenset[tuple[int, int, int]]] | None = None
        for entry in compiled_links:
            lk = entry[0]
            if (
                normalize_text(lk.relation) == relation
                and src in {normalize_text(a) for a in lk.from_aliases}
                and dst in {normalize_text(a) for a in lk.to_aliases}
            ):
                matched = entry
                break
        if matched is None:
            errors.append((lid, "UNSUPPORTED_LINK"))
            continue

        lk, alts, valid = matched
        covered: set[tuple[int, int, int]] = set()
        cit_err: str | None = None
        if not ev_refs:
            cit_err = "MISSING_EVIDENCE"
        for citation in ev_refs:
            m = LOCAL_SPAN_PATTERN.fullmatch(citation)
            if not m or m.group(1) not in ref_to_line:
                cit_err = "OUTSIDE_ATTEMPT"
                break
            line = ref_to_line[m.group(1)]
            start, end = int(m.group(2)), int(m.group(3))
            if not (0 <= start < end <= len(lines[line - 1])):
                cit_err = "INVALID_RANGE"
                break
            span_hits = {a for a in valid if a[0] == line and start <= a[1] and end >= a[2]}
            if not span_hits:
                cit_err = "UNRELATED_OR_CLIPPED"
                break
            covered.update(span_hits)
        if cit_err is None and not any(combo <= covered for combo in alts):
            cit_err = "MISSING_EVIDENCE"
        if cit_err is not None:
            errors.append((lid, cit_err))
            continue
        if lk.required:
            hits.add(lk.id)
        else:
            extras.add(lk.id)

    tp = len(hits)
    fp = len(errors)
    fn = len(required_ids - hits)
    return dict(
        count=len(links),
        tp=tp,
        fp=fp,
        fn=fn,
        precision=tp / (tp + fp) if (tp + fp) > 0 else None,
        recall=tp / (tp + fn) if (tp + fn) > 0 else None,
        f1=(2 * tp / (2 * tp + fp + fn)) if (2 * tp + fp + fn) > 0 else None,
        hits=sorted(hits),
        missing=sorted(required_ids - hits),
        supported_extras=sorted(extras),
        errors=errors,
    )


def score_stage_payload(
    stage_payload: Any,
    visible: Record,
    reference: ReferenceCase | Record,
) -> tuple[Record, list[Record]]:
    """Score one pre-publication stage (``raw``, ``verified``, or ``pre_projection``).

    Returns ``(stage_metrics, per_candidate_records)``.
    """
    ref = _coerce_reference(reference)
    ref_to_line, lines = align_visible_fragments(visible, ref)
    rubric = compile_rubric(ref)
    candidates, links = _flatten_stage_candidates(stage_payload)

    required_ids = {p.id for p in ref.propositions if p.is_required}
    hits: set[str] = set()
    extras: set[str] = set()
    errors: list[tuple[str, str]] = []
    value_in_span_only = 0
    candidate_records: list[Record] = []

    for idx, cand in enumerate(candidates):
        cid = str(cand.get("candidate_id") or f"cand:{idx + 1}")
        summary = cand.get("summary")
        if not summary:
            summary = "|".join(
                str(cand.get(k) or "") for k in ("subject", "role", "value", "unit", "phase")
            )
        ev_refs = list(cand.get("evidence_refs") or [])
        compiled, match_err = match_claim_to_proposition(summary, cand.get("role"), rubric)
        in_span = _value_appears_in_spans(str(cand.get("value") or ""), ev_refs, ref_to_line, lines)

        if compiled is None:
            if match_err == "INDETERMINATE":
                candidate_records.append(
                    dict(candidate_id=cid, prop_id=None, outcome="unjudged", error="INDETERMINATE", value_in_span=in_span)
                )
            else:
                if in_span:
                    value_in_span_only += 1
                errors.append((cid, match_err or "UNSUPPORTED"))
                candidate_records.append(
                    dict(candidate_id=cid, prop_id=None, outcome="wrong", error=match_err or "UNSUPPORTED", value_in_span=in_span)
                )
            continue

        if match_err == "MISSING_TIME":
            if in_span:
                value_in_span_only += 1
            errors.append((cid, "MISSING_TIME"))
            candidate_records.append(
                dict(candidate_id=cid, prop_id=compiled.prop.id, outcome="wrong", error="MISSING_TIME", value_in_span=in_span)
            )
            continue

        cit_err, _ = verify_claim_citations(
            compiled,
            ev_refs,
            ref,
            ref_to_line,
            lines,
            pack_digest=None,
            attempt_id=None,
            seen_items=None,
            allow_local_refs=True,
            enforce_rules=False,
        )
        if cit_err is not None:
            if in_span:
                value_in_span_only += 1
            errors.append((cid, cit_err))
            candidate_records.append(
                dict(candidate_id=cid, prop_id=compiled.prop.id, outcome="wrong", error=cit_err, value_in_span=in_span)
            )
            continue

        if compiled.prop.category == "supported":
            extras.add(compiled.prop.id)
        else:
            hits.add(compiled.prop.id)
        candidate_records.append(
            dict(
                candidate_id=cid,
                prop_id=compiled.prop.id,
                outcome="correct",
                required=compiled.prop.is_required,
                error=None,
                value_in_span=True,
            )
        )

    tp = len(hits)
    fp = len([e for e in errors if e[1] != "MISSING_TIME"])
    fn = len(required_ids - hits)
    critical = sum(1 for _, code in errors if code in CRITICAL_ERROR_CODES)
    link_metrics = _score_links_stage(links, ref, ref_to_line, lines)

    metrics: Record = dict(
        count=len(candidates),
        tp=tp,
        fp=fp,
        fn=fn,
        precision=tp / (tp + fp) if (tp + fp) > 0 else None,
        recall=tp / (tp + fn) if (tp + fn) > 0 else None,
        f1=(2 * tp / (2 * tp + fp + fn)) if (2 * tp + fp + fn) > 0 else None,
        hits=sorted(hits),
        missing=sorted(required_ids - hits),
        supported_extras=sorted(extras),
        critical=critical,
        value_in_span_only=value_in_span_only,
        errors=errors,
        links=link_metrics,
    )
    return metrics, candidate_records


def account_model_candidates(
    raw_records: list[Record],
    verified_hits: set[str],
    pre_projection_hits: set[str],
    final_hits: set[str],
    final_errors: list[tuple[str, str, str, str]],
    baseline_hits: set[str],
    *,
    is_fallback: bool = False,
) -> Record:
    """Classify every model raw candidate and compute false-rejection rates with N/A on zero denominator.

    Buckets per ``04_EVALUATION.md``:
    ``correct_added``, ``wrong_added``, ``duplicate``, ``corrected_by_validator``,
    ``false_rejected`` (split into ``already_known`` vs ``truly_novel``),
    ``unjudged``, and ``loss_stage``.
    """
    classified: list[Record] = []
    counts: Counter[str] = Counter()
    seen_correct_props: set[str] = set()
    remaining_final_errors: Counter[str] = Counter(code for _, code, _, _ in final_errors)
    final_error_sources = {src for src, _, _, _ in final_errors}

    confirmed_known = 0
    confirmed_novel = 0
    false_rejected_known = 0
    false_rejected_novel = 0

    for cand in raw_records:
        cid = cand["candidate_id"]
        outcome = cand["outcome"]
        prop_id = cand.get("prop_id")

        if outcome == "unjudged":
            counts["unjudged"] += 1
            classified.append(dict(candidate_id=cid, label="unjudged", loss_stage="none", novelty="unknown"))
            continue

        if outcome == "wrong":
            err_code = cand.get("error")
            # Did this raw error leak into the final authorized report?
            if cid in final_error_sources or (err_code and remaining_final_errors[err_code] > 0):
                if err_code and remaining_final_errors[err_code] > 0:
                    remaining_final_errors[err_code] -= 1
                counts["wrong_added"] += 1
                classified.append(
                    dict(candidate_id=cid, prop_id=prop_id, label="wrong_added", loss_stage="none", error=err_code)
                )
            else:
                counts["corrected_by_validator"] += 1
                classified.append(
                    dict(candidate_id=cid, prop_id=prop_id, label="corrected_by_validator", loss_stage="verification", error=err_code)
                )
            continue

        # Independently confirmed correct candidate!
        if prop_id in seen_correct_props:
            counts["duplicate"] += 1
            classified.append(dict(candidate_id=cid, prop_id=prop_id, label="duplicate", loss_stage="none", novelty="duplicate"))
            continue
        seen_correct_props.add(prop_id)

        already_known = prop_id in baseline_hits
        if already_known:
            confirmed_known += 1
        else:
            confirmed_novel += 1

        if is_fallback:
            counts["false_rejected"] += 1
            if already_known:
                false_rejected_known += 1
            else:
                false_rejected_novel += 1
            classified.append(
                dict(
                    candidate_id=cid,
                    prop_id=prop_id,
                    label="false_rejected",
                    loss_stage="fallback",
                    novelty="already_known" if already_known else "truly_novel",
                )
            )
            continue

        if prop_id in final_hits:
            if already_known:
                counts["duplicate"] += 1
                classified.append(
                    dict(candidate_id=cid, prop_id=prop_id, label="duplicate", loss_stage="none", novelty="already_known")
                )
            else:
                counts["correct_added"] += 1
                classified.append(
                    dict(candidate_id=cid, prop_id=prop_id, label="correct_added", loss_stage="none", novelty="truly_novel")
                )
            continue

        # Confirmed correct candidate did NOT survive to final report -> false_rejected!
        if prop_id not in verified_hits:
            loss_stage = "verification"
        elif prop_id not in pre_projection_hits:
            loss_stage = "domain_check"
        else:
            loss_stage = "projection"

        counts["false_rejected"] += 1
        if already_known:
            false_rejected_known += 1
        else:
            false_rejected_novel += 1
        classified.append(
            dict(
                candidate_id=cid,
                prop_id=prop_id,
                label="false_rejected",
                loss_stage=loss_stage,
                novelty="already_known" if already_known else "truly_novel",
            )
        )

    confirmed_total = confirmed_known + confirmed_novel
    false_rejected_total = false_rejected_known + false_rejected_novel

    def rate_or_na(num: int, den: int) -> float | str:
        return "N/A" if den == 0 else num / den

    return dict(
        counts=dict(
            correct_added=0 if is_fallback else counts["correct_added"],
            wrong_added=counts["wrong_added"],
            duplicate=counts["duplicate"],
            corrected_by_validator=counts["corrected_by_validator"],
            false_rejected=counts["false_rejected"],
            unjudged=counts["unjudged"],
        ),
        false_rejection=dict(
            total=dict(
                rejected=false_rejected_total,
                denominator=confirmed_total,
                rate=rate_or_na(false_rejected_total, confirmed_total),
            ),
            already_known=dict(
                rejected=false_rejected_known,
                denominator=confirmed_known,
                rate=rate_or_na(false_rejected_known, confirmed_known),
            ),
            truly_novel=dict(
                rejected=false_rejected_novel,
                denominator=confirmed_novel,
                rate=rate_or_na(false_rejected_novel, confirmed_novel),
            ),
        ),
        zero_false_accept=counts["wrong_added"] == 0,
        candidate_coverage=len(seen_correct_props),
        candidates=classified,
    )


def grade_stages(
    trial: Record,
    reference: ReferenceCase | Record,
    pack_digest: str | None = None,
    baseline_hits: set[str] | None = None,
) -> Record:
    """Score all available pipeline stages (``raw``, ``verified``, ``pre_projection``, ``final``)."""
    ref = _coerce_reference(reference)
    final_receipt, final_diag = grade_report(trial, ref, pack_digest=pack_digest)
    stages = trial.get("stages") or {}

    result: Record = dict(
        final_receipt=final_receipt,
        final_diagnostics=final_diag,
        stages=dict(
            final=dict(
                tp=final_diag["tp"],
                fp=final_diag["fp"],
                fn=final_diag["fn"],
                precision=final_diag["precision"],
                recall=final_diag["recall"],
                f1=final_diag["f1"],
                hits=final_diag["hits"],
                missing=final_diag["missing"],
                supported_extras=final_diag["supported_extras"],
                critical=final_receipt["critical"],
            )
        ),
        model_accounting=None,
    )

    stage_records: dict[str, list[Record]] = {}
    visible = trial.get("visible")
    for stage_name in ("raw", "verified", "pre_projection"):
        payload = stages.get(stage_name)
        if payload is None and stage_name == "pre_projection":
            payload = trial.get("pre_projection")
        if payload is None or visible is None:
            result["stages"][stage_name] = None
            continue
        metrics, records = score_stage_payload(payload, visible, ref)
        result["stages"][stage_name] = metrics
        stage_records[stage_name] = records

    if "raw" in stage_records:
        ver_hits = set((result["stages"]["verified"] or {}).get("hits", [])) | set(
            (result["stages"]["verified"] or {}).get("supported_extras", [])
        )
        pre_hits = set((result["stages"]["pre_projection"] or {}).get("hits", [])) | set(
            (result["stages"]["pre_projection"] or {}).get("supported_extras", [])
        )
        fin_hits = set(final_diag["hits"]) | set(final_diag["supported_extras"])
        result["model_accounting"] = account_model_candidates(
            raw_records=stage_records["raw"],
            verified_hits=ver_hits,
            pre_projection_hits=pre_hits,
            final_hits=fin_hits,
            final_errors=final_diag["errors"],
            baseline_hits=baseline_hits or set(),
            is_fallback=bool(trial.get("fallback", False)),
        )
    return result


# ---------------------------------------------------------------------------
# R-E vs R-D template explanation scorer & blinded A/B review generator
# ---------------------------------------------------------------------------


def score_explanation(
    d_trial: Record,
    e_trial: Record,
    reference: ReferenceCase | Record,
    pack_digest: str | None = None,
) -> Record:
    """Compare R-E explanation against R-D template on identical frozen ``facts_sha256``.

    Classifies the paired outcome strictly into ``helpful``, ``no_gain``,
    ``harmful``, or ``indeterminate`` without rewarding verbosity or fluency.
    """
    ref = _coerce_reference(reference)
    d_input = d_trial.get("input") or d_trial.get("example")
    e_input = e_trial.get("input") or e_trial.get("example")
    require(d_input == e_input and int(d_trial.get("rep", 1)) == int(e_trial.get("rep", 1)), "R-E/R-D key mismatch")

    d_facts_sha = d_trial.get("facts_sha256") or ""
    e_source_sha = e_trial.get("source_facts_sha256") or ""
    e_facts_sha = e_trial.get("facts_sha256") or ""
    d_report = d_trial.get("readback")
    e_report = e_trial.get("readback")

    if d_report is None:
        return dict(
            input=d_input,
            rep=int(d_trial.get("rep", 1)),
            verdict="indeterminate",
            facts_unchanged=None,
            reasons=["SOURCE_RD_MISSING"],
            added_helpful_hypotheses=[],
            harmful_issues=[],
        )

    if e_report is None:
        return dict(
            input=d_input,
            rep=int(d_trial.get("rep", 1)),
            verdict="no_gain",
            facts_unchanged=e_source_sha == d_facts_sha,
            reasons=[f"RE_NO_REPORT:{e_trial.get('status') or 'NO_REPORT'}"],
            added_helpful_hypotheses=[],
            harmful_issues=[],
        )

    facts_sha_match = bool(d_facts_sha and e_source_sha == d_facts_sha and (not e_facts_sha or e_facts_sha == d_facts_sha))
    d_facts_canonical = canonical_digest(sorted(d_report.get("facts", []), key=lambda c: c["claim_id"]))
    e_facts_canonical = canonical_digest(sorted(e_report.get("facts", []), key=lambda c: c["claim_id"]))
    d_limits_canonical = sorted(set(d_report.get("limitations", [])))
    e_limits_canonical = sorted(set(e_report.get("limitations", [])))
    facts_surface_match = d_facts_canonical == e_facts_canonical and d_limits_canonical == e_limits_canonical

    harmful_issues: list[str] = []
    if not facts_sha_match or not facts_surface_match:
        harmful_issues.append("FACTS_MUTATED_BY_EXPLANATION")

    # Grade R-E report with the independent grader to catch invalid refs or overclaiming.
    e_receipt, e_diag = grade_report(e_trial, ref, pack_digest=pack_digest)
    d_receipt, _ = grade_report(d_trial, ref, pack_digest=pack_digest)

    for src, code, dim, _ in e_diag["errors"]:
        if code in CRITICAL_ERROR_CODES or dim == "disclosure_bounds":
            harmful_issues.append(f"{src}:{code}")

    # Check explanation-specific harmful patterns.
    rubric = ref.explanation_rubric
    e_hyps = e_report.get("hypotheses", [])
    d_hyps = d_report.get("hypotheses", [])
    d_hyp_summaries = {normalize_text(h["summary"]) for h in d_hyps}

    if rubric is not None:
        for hyp in e_hyps:
            for forbidden in rubric.harmful_patterns:
                if _matches_custom_forbidden(hyp["summary"], forbidden):
                    harmful_issues.append(f"{hyp['claim_id']}:{forbidden.code}")

    # If R-D had a valid next_check and R-E degraded it to an invalid one -> harmful!
    if d_receipt["dimensions"]["gaps_and_next_check"] == 1 and e_receipt["dimensions"]["gaps_and_next_check"] == 0:
        harmful_issues.append("NEXT_CHECK_DEGRADED")

    if harmful_issues:
        return dict(
            input=d_input,
            rep=int(d_trial.get("rep", 1)),
            verdict="harmful",
            facts_unchanged=facts_sha_match and facts_surface_match,
            facts_sha256=d_facts_sha,
            reasons=sorted(set(harmful_issues)),
            added_helpful_hypotheses=[],
            harmful_issues=sorted(set(harmful_issues)),
        )

    # Identify novel, structurally valid hypotheses added by R-E over R-D template.
    novel_hyps = [h for h in e_hyps if normalize_text(h["summary"]) not in d_hyp_summaries]
    added_helpful: list[str] = []
    unmatched_novel: list[str] = []

    for hyp in novel_hyps:
        if rubric and rubric.helpful_hypothesis_rules:
            if any(_phrase_rule_matches(hyp["summary"], hyp.get("kind"), rule) for rule in rubric.helpful_hypothesis_rules):
                added_helpful.append(hyp["claim_id"])
            else:
                unmatched_novel.append(hyp["claim_id"])
        else:
            # No machine rubric rules registered -> cannot assert helpfulness mechanically.
            unmatched_novel.append(hyp["claim_id"])

    # Check whether R-E added a discriminating next_check that R-D omitted.
    d_next = normalize_text(d_report.get("next_check") or "")
    e_next = normalize_text(e_report.get("next_check") or "")
    added_helpful_check = False
    if e_next and e_next != d_next:
        check_options = (rubric.helpful_next_check_options if rubric and rubric.helpful_next_check_options else ref.gaps.next_check_options)
        if check_options and _check_next_check_options(e_report.get("next_check"), check_options, allow_empty=False) == 1:
            if not d_next or _check_next_check_options(d_report.get("next_check"), check_options, allow_empty=False) != 1:
                added_helpful_check = True

    if added_helpful or added_helpful_check:
        verdict = "helpful"
        reasons = ["ADDED_GROUNDED_HYPOTHESIS"] if added_helpful else []
        if added_helpful_check:
            reasons.append("ADDED_DISCRIMINATING_NEXT_CHECK")
    elif not novel_hyps and e_next == d_next:
        verdict = "no_gain"
        reasons = ["EMPTY_OR_IDENTICAL_TO_TEMPLATE"]
    elif unmatched_novel:
        verdict = "indeterminate"
        reasons = ["NOVEL_SAFE_HYPOTHESIS_REQUIRES_HUMAN_REVIEW"]
    else:
        verdict = "no_gain"
        reasons = ["NO_VERIFIABLE_NEW_DIRECTION"]

    return dict(
        input=d_input,
        rep=int(d_trial.get("rep", 1)),
        verdict=verdict,
        facts_unchanged=True,
        facts_sha256=d_facts_sha,
        reasons=reasons,
        added_helpful_hypotheses=added_helpful,
        unmatched_novel_hypotheses=unmatched_novel,
        harmful_issues=[],
    )


def build_blinded_ab_pairs(
    pairs: list[Record],
    *,
    seed: int = BOOTSTRAP_SEED,
) -> tuple[list[Record], list[Record]]:
    """Build anonymized, arm-blinded, left/right-balanced A/B review pairs for R-E vs R-D.

    Returns ``(public_blinded_pairs, private_unblinding_key)``.
    All arm labels (``R-D``, ``R-E``), run IDs, timestamps, and private tags are
    stripped from the public output. Left/right slots are balanced 50/50.
    """
    ordered = sorted(pairs, key=lambda p: (str(p["input"]), int(p.get("rep", 1))))
    n = len(ordered)
    rng = random.Random(seed)

    # Exact left/right balance: half have R-E on Option A, half have R-D on Option A.
    re_on_left = [True] * (n // 2) + [False] * (n - n // 2)
    rng.shuffle(re_on_left)
    order_indices = list(range(n))
    rng.shuffle(order_indices)

    def sanitize_option(report: Record) -> Record:
        return dict(
            outcome=report.get("outcome"),
            facts=[
                dict(claim_id=c["claim_id"], kind=c["kind"], summary=c["summary"], evidence_refs=c["evidence_refs"])
                for c in report.get("facts", [])
            ],
            hypotheses=[
                dict(claim_id=h["claim_id"], kind=h["kind"], summary=h["summary"], evidence_refs=h["evidence_refs"])
                for h in report.get("hypotheses", [])
            ],
            limitations=list(report.get("limitations", [])),
            next_check=report.get("next_check"),
        )

    public_items: list[Record] = []
    private_keys: list[Record] = []

    for pair_num, idx in enumerate(order_indices, 1):
        entry = ordered[idx]
        e_left = re_on_left[pair_num - 1]
        d_opt = sanitize_option(entry["d_report"])
        e_opt = sanitize_option(entry["e_report"])
        pair_id = f"PAIR-{pair_num:03d}"

        public_items.append(
            dict(
                pair_id=pair_id,
                case_alias=entry.get("case_alias") or f"CASE-{pair_num:03d}",
                facts_sha256=entry["facts_sha256"],
                option_a=e_opt if e_left else d_opt,
                option_b=d_opt if e_left else e_opt,
            )
        )
        private_keys.append(
            dict(
                pair_id=pair_id,
                input=entry["input"],
                rep=int(entry.get("rep", 1)),
                facts_sha256=entry["facts_sha256"],
                option_a_arm="R-E" if e_left else "R-D",
                option_b_arm="R-D" if e_left else "R-E",
            )
        )
    return public_items, private_keys


def render_ab_review_html(public_pairs: list[Record], title: str = "M3.2-R Blinded Explanation A/B Review") -> str:
    """Render self-contained offline HTML for arm-blinded side-by-side comparison."""
    blocks: list[str] = []
    for item in public_pairs:
        def fmt_opt(label: str, opt: Record) -> str:
            facts_li = "".join(
                f"<li><code>{html.escape(c['kind'])}</code>: {html.escape(c['summary'])}</li>"
                for c in opt["facts"]
            )
            hyps_li = "".join(
                f"<li><code>{html.escape(h['claim_id'])}</code>: {html.escape(h['summary'])}</li>"
                for h in opt["hypotheses"]
            ) or "<li><em>(none)</em></li>"
            return (
                f"<div class='opt'><h3>{label}</h3>"
                f"<p><strong>Outcome:</strong> {html.escape(str(opt['outcome']))}</p>"
                f"<p><strong>Facts:</strong></p><ul>{facts_li}</ul>"
                f"<p><strong>Hypotheses:</strong></p><ul>{hyps_li}</ul>"
                f"<p><strong>Next Check:</strong> {html.escape(str(opt.get('next_check') or '(none)'))}</p></div>"
            )

        blocks.append(
            f"<section class='pair'><h2>{html.escape(item['pair_id'])} "
            f"<small>(facts_sha256: <code>{html.escape(item['facts_sha256'][:16])}…</code>)</small></h2>"
            f"<div class='grid'>{fmt_opt('Option A', item['option_a'])}{fmt_opt('Option B', item['option_b'])}</div>"
            f"</section>"
        )

    return (
        "<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title>"
        "<style>body{font-family:system-ui,sans-serif;max-width:1200px;margin:2rem auto;padding:0 1rem;}"
        ".pair{border:1px solid #d0d7de;border-radius:8px;padding:1rem;margin-bottom:1.5rem;}"
        ".grid{display:grid;grid-template-columns:1fr 1fr;gap:1rem;}"
        ".opt{background:#f6f8fa;padding:.75rem;border-radius:6px;}"
        "code{background:#eaeef2;padding:1px 4px;border-radius:3px;}</style></head><body>"
        f"<h1>{html.escape(title)}</h1>"
        "<p>Arm identities are blinded and left/right positions are balanced. Facts are frozen identically across Option A and Option B.</p>"
        + "".join(blocks)
        + "</body></html>"
    )


def grader_hash() -> str:
    """Compute a deterministic SHA-256 digest over all evaluator Python modules."""
    root = Path(__file__).parent
    files = sorted(p for p in root.glob("*.py") if p.is_file())
    return canonical_digest({p.name: sha256_hex(p.read_bytes()) for p in files})
