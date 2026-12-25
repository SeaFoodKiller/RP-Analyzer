"""Executable Give-Up and CCD business checks with exact Decimal field localization.

Separates five distinct evidence roles on every checked field:
1. ``test_expectation`` (what the test asserted it expected)
2. ``expectation_origin`` (where that expectation came from, only when explicitly verified)
3. ``rule_derivation`` (what an applicable, in-scope LAB contract derives from source leg)
4. ``independent_readback`` (what an independent result query returned)
5. ``assertion_actual`` (what the test assertion logged as actual)

Reads field values strictly from ``VerifiedEventRecord.trusted_field_facts()`` so
rejected or conflicted candidates never leak into discrepancies, hypotheses, or reports.
Never treats an assertion alone as an independent readback, never guesses among
ambiguous or unlinked result rows, and never runs arithmetic across incompatible
units or currencies.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
import re
from typing import Any

from .contracts import (
    Discrepancy,
    GapItem,
    InvestigationContext,
    SpanRef,
    VerifiedFact,
)
from .verify import (
    TERMINAL_STATUSES,
    VerificationOutcome,
    VerifiedEventRecord,
    _canonical_field_name,
    _primary_row_spans,
    _spans_overlap,
    _token_in_text,
    parse_decimal,
    units_compatible,
)

CHECKED_TRADE_FIELDS = ("account", "series", "side", "lots", "price", "status")
NUMERIC_FIELDS = frozenset({"lots", "price", "amount"})

# Coverages where authorized log content is denied, invalidated, or unreadable:
# both prompt rule injection and contract derivation MUST fail closed.
UNREADABLE_COVERAGES: frozenset[str] = frozenset(
    {"denied", "changed", "invalid", "timeout", "unavailable"}
)

_FIELD_LABELS_ZH: dict[str, str] = {
    "account": "账户",
    "series": "合约",
    "side": "方向",
    "lots": "数量",
    "price": "价格",
    "status": "状态",
}

_GENERIC_PRODUCT_WORDS = frozenset(
    {
        "TRADE",
        "SIM",
        "HKCC",
        "HKEX",
        "SEOCH",
        "MCS",
        "LAB",
        "CCD",
        "BUY",
        "SELL",
        "OPEN",
        "CLOSE",
        "PENDING",
        "ACCEPTED",
        "REJECTED",
        "EXPIRED",
        "HKT",
        "UTC",
        "JSON",
        "HTTP",
        "API",
        "EXPIRY",
        "DATE",
        "TO",
        "FROM",
        "NEW",
        "OLD",
        "ALL",
        "NONE",
        "NULL",
        "CHECK",
        "ROUND",
        "TARGET",
        "SCOPE",
        "SERIES",
        "CONTRACT",
        "LEG",
        "REV",
        "ROW",
        "ROWS",
        "LOTS",
        "PRICE",
        "SIDE",
        "ACCOUNT",
        "STATUS",
        "REQUEST",
        "SOURCE",
        "RESULT",
        "IS",
        "ARE",
        "WAS",
        "THE",
        "AND",
        "FOR",
        "NOT",
        "WITH",
        "INFO",
        "NAME",
        "TYPE",
        "CODE",
        "VALUE",
        "DATA",
        "FILE",
        "LINE",
        "TEXT",
        "TRUE",
        "FALSE",
        "ONLY",
        "BOTH",
        "EACH",
        "SAME",
        "OTHER",
        "PRIOR",
        "AFTER",
        "BEFORE",
        "UNDER",
        "OVER",
        "INTO",
        "ONTO",
        "THIS",
        "THAT",
    }
)

# Case-insensitive keyword prefix with strictly uppercase series/product capture so
# ordinary lowercase English prose (e.g. "contract is SIM-IF", "contract info") never
# gets misparsed as a clearing product code.
_EXPLICIT_SERIES_TOKEN_RE = re.compile(
    r"(?:(?i:\bseries|\bcontract)(?:\s+(?i:is))?|(?:[A-Z]{2,6}\s*)?合约)\s*[:：=]?\s*([A-Z][A-Z0-9_-]+)",
)
_EXPLICIT_PRODUCT_CUE_RE = re.compile(
    r"\b([A-Z]{2,6})\s*(?:[Gg]ive[- ]?[Uu]p|GIVE[- ]?UP|成交转出|合约|[Ss]eries\b|SERIES\b)",
)
_CCD_HEADER_CUE_RE = re.compile(r"\bCCD\s+[A-Z]\d+\b", re.I)
_CCD_BATCH_CUE_RE = re.compile(
    r"\b(?:WAITING|PROCESSING|SUSPENDED|CANCELLED|CHECKING_FAILED|SCHEDULED)\b"
)
_GIVE_UP_CUE_RE = re.compile(
    r"(?:\bGive-Up\b|\bGIVE_REQUEST\b|\bGIVE_RECEIPT\b|\bGIVE_SUBMIT\b|成交转出|转出申请)",
    re.I,
)


@dataclass(frozen=True)
class TrustedFieldView:
    """One verified field reading projected strictly from ``VerifiedEventRecord.accepted_facts``."""

    fact_id: str
    field: str
    subject: str
    role: str
    value: str
    unit: str | None
    event_time: str | None
    observed_at: str | None
    revision: str | None
    evidence: list[SpanRef]
    origin: str
    source_role: str | None = None


@dataclass(frozen=True)
class TargetProductScope:
    """Resolved product scope for one specific target request/leg (never a whole-log union)."""

    product_codes: frozenset[str]
    raw_series: frozenset[str]

    @property
    def single_product(self) -> str | None:
        if len(self.product_codes) == 1:
            return next(iter(self.product_codes))
        return None

    @property
    def is_unknown(self) -> bool:
        return len(self.product_codes) == 0

    @property
    def is_contradictory(self) -> bool:
        return len(self.product_codes) > 1


@dataclass
class _MergedReadback:
    """One physical bound result row collapsed across agreeing deterministic + model records."""

    primary: VerifiedEventRecord
    records: list[VerifiedEventRecord] = field(default_factory=list)
    fields: dict[str, TrustedFieldView] = field(default_factory=dict)
    rejected_fields: dict[str, str] = field(default_factory=dict)
    evidence: list[SpanRef] = field(default_factory=list)


@dataclass
class DomainCheckResult:
    target_summary: str
    object_chain: list[str] = field(default_factory=list)
    first_visible_discrepancy: str | None = None
    discrepancies: list[Discrepancy] = field(default_factory=list)
    gaps: list[GapItem] = field(default_factory=list)
    extra_conflicts: list[VerifiedFact] = field(default_factory=list)
    next_checks: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    outcome: str = "COMPLETE"
    rule_ids_applied: list[str] = field(default_factory=list)


def _format_signed_decimal(delta: Decimal) -> str:
    norm = delta.normalize()
    text = format(norm, "f")
    if text == "-0":
        text = "0"
    if delta > 0 and not text.startswith("+"):
        return f"+{text}"
    return text


def extract_product_code(raw: str | None) -> str | None:
    """Extract canonical clearing product code (e.g. ``SIM-IF`` -> ``IF``, ``FX-CNH-NOV`` -> ``FX``)."""
    if not raw or not raw.strip():
        return None
    tokens = [tok for tok in re.split(r"[-_:/\s]+", raw.strip().upper()) if tok]
    if not tokens:
        return None
    candidate = tokens[1] if tokens[0] == "SIM" and len(tokens) >= 2 else tokens[0]
    if m := re.fullmatch(r"([A-Z]{2,6})\d+", candidate):
        candidate = m.group(1)
    if not re.fullmatch(r"[A-Z]{2,6}", candidate):
        return None
    if candidate in _GENERIC_PRODUCT_WORDS:
        return None
    return candidate


def _extract_products_from_text(text: str) -> tuple[set[str], set[str]]:
    """Extract explicit product codes and series tokens from one scoped text snippet."""
    codes: set[str] = set()
    raw_series: set[str] = set()
    for m in _EXPLICIT_SERIES_TOKEN_RE.finditer(text):
        ser = m.group(1).strip().upper()
        if ser in _GENERIC_PRODUCT_WORDS:
            continue
        raw_series.add(ser)
        if code := extract_product_code(ser):
            codes.add(code)
    for m in _EXPLICIT_PRODUCT_CUE_RE.finditer(text):
        tok = m.group(1).strip().upper()
        if tok not in _GENERIC_PRODUCT_WORDS:
            codes.add(tok)
    # Also scan pipe/tab table `series`/`contract` columns directly
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    header_series_idx: int | None = None
    header_delim: str | None = None
    for ln in lines:
        if header_series_idx is None:
            for delim in ("|", "\t"):
                if delim not in ln:
                    continue
                cells = [c.strip() for c in ln.split(delim)]
                if delim == "|" and cells and cells[0] == "":
                    cells = cells[1:]
                if delim == "|" and cells and cells[-1] == "":
                    cells = cells[:-1]
                lowered = [c.casefold() for c in cells]
                for col_name in ("series", "contract", "合约"):
                    if col_name in lowered and len(cells) >= 3:
                        header_series_idx = lowered.index(col_name)
                        header_delim = delim
                        break
                if header_series_idx is not None:
                    break
            continue
        if header_delim and header_delim in ln:
            cells = [c.strip() for c in ln.split(header_delim)]
            if header_delim == "|" and cells and cells[0] == "":
                cells = cells[1:]
            if header_delim == "|" and cells and cells[-1] == "":
                cells = cells[:-1]
            if header_series_idx < len(cells):
                cell = cells[header_series_idx].strip().upper()
                if cell and cell != "-" and not re.fullmatch(r":?-{2,}:?", cell):
                    raw_series.add(cell)
                    if code := extract_product_code(cell):
                        codes.add(code)
        else:
            header_series_idx = None
            header_delim = None
    return codes, raw_series


def infer_context_clearing_scope(context: InvestigationContext) -> tuple[str | None, str]:
    """Determine whether the attempt's clearing product and operation are uniquely known pre-prompt.

    Returns ``(unique_product, operation)``. When the context is unreadable, mixes
    multiple products (e.g. FX + IF), has no identifiable product in fragments, or
    belongs to CCD rather than ``trade_give_up``, returns ``(None, operation)`` so
    unconfirmed rule prompts are omitted.
    """
    if context.coverage in UNREADABLE_COVERAGES:
        return None, "trade_give_up"

    full_text = "\n".join(frag.text for frag in context.fragments)
    has_give_up = bool(_GIVE_UP_CUE_RE.search(full_text) or _GIVE_UP_CUE_RE.search(context.scenario))
    has_ccd = bool(
        _CCD_HEADER_CUE_RE.search(full_text)
        or _CCD_HEADER_CUE_RE.search(context.scenario)
        or (_CCD_BATCH_CUE_RE.search(full_text) and not has_give_up)
    )
    if has_ccd and not has_give_up:
        return None, "ccd"

    frag_codes: set[str] = set()
    for frag in context.fragments:
        c, _ = _extract_products_from_text(frag.text)
        frag_codes.update(c)
    if not frag_codes:
        # Never authorize a product from scenario title alone when fragments carry none
        return None, "trade_give_up"

    # Also check scenario title for conflicting product cues (e.g. "FX Give-Up" vs IF neighbor)
    scenario_codes, _ = _extract_products_from_text(context.scenario)
    all_codes = frag_codes | scenario_codes
    if len(all_codes) == 1:
        return next(iter(all_codes)), "trade_give_up"
    return None, "trade_give_up"


def _resolve_target_product_scope(
    req_rec: VerifiedEventRecord,
    bound_recs: list[VerifiedEventRecord],
    context: InvestigationContext,
    *,
    foreign_anchors: set[str] | None = None,
) -> TargetProductScope:
    """Resolve the product(s) belonging STRICTLY to one target request/leg.

    Never pools unrelated neighbor trades (e.g. a neighbor T99 SIM-IF row in a
    pipe table, tab table, or multi-line plain log cannot authorize IF rules on
    a target T88 SIM-FX or unknown-product T55/L request).
    """
    codes: set[str] = set()
    raw_series: set[str] = set()

    # Step 1: Structured series directly on this target's bound events (object_ids + trusted fields)
    for rec in bound_recs:
        ser = rec.event.object_ids.get("series")
        if ser and ser.strip():
            upper = ser.strip().upper()
            raw_series.add(upper)
            if code := extract_product_code(upper):
                codes.add(code)
        trusted_series = _event_field_map(rec).get("series")
        if trusted_series and trusted_series[0]:
            upper = trusted_series[0].strip().upper()
            raw_series.add(upper)
            if code := extract_product_code(upper):
                codes.add(code)

    if codes or raw_series:
        return TargetProductScope(frozenset(codes), frozenset(raw_series))

    target_anchors = {
        v
        for rec in bound_recs
        for k in ("trade", "leg", "clearing_trade", "request_id")
        if (v := rec.event.object_ids.get(k))
    }
    foreign_ids = (foreign_anchors or set()) - target_anchors

    def _mentions_foreign_anchor(text: str) -> bool:
        return any(_token_in_text(anchor, text) for anchor in foreign_ids)

    def _mentions_target_anchor(text: str) -> bool:
        return any(_token_in_text(anchor, text) for anchor in target_anchors)

    # Step 2a: Fallback ONLY when no bound event carries series — inspect this target's own spans.
    # For multi-line spans, restrict strictly to lines anchored to this target and never mentioning
    # another trade/leg/request.
    frag_texts = context.texts()
    for rec in bound_recs:
        for sp in rec.event.evidence:
            snippet = frag_texts.get(sp.ref, "")[sp.start : sp.end]
            is_multiline = "\n" in snippet
            for line in snippet.splitlines():
                if not line.strip() or _mentions_foreign_anchor(line):
                    continue
                if is_multiline and target_anchors and not _mentions_target_anchor(line):
                    continue
                c, r = _extract_products_from_text(line)
                codes.update(c)
                raw_series.update(r)
    if codes or raw_series:
        return TargetProductScope(frozenset(codes), frozenset(raw_series))

    # Step 2b: Single-line fragment fallback ONLY (never scan multi-line fragments such as
    # pipe tables, tab tables, or multi-line plain logs that may hold neighbor trades).
    for frag in context.fragments:
        if "\n" in frag.text:
            continue
        if not _mentions_target_anchor(frag.text):
            continue
        if _mentions_foreign_anchor(frag.text):
            continue
        c, r = _extract_products_from_text(frag.text)
        codes.update(c)
        raw_series.update(r)

    return TargetProductScope(frozenset(codes), frozenset(raw_series))


def _select_target_pack(
    pack_rules: Any,
    target_scope: TargetProductScope,
    *,
    business_date: str = "",
    operation: str = "trade_give_up",
) -> tuple[Any, bool]:
    """Select applicable rules for ONE target leg, enforcing strict product and operation gating.

    Never defaults to pass when ``target_scope`` is unknown or contradictory, and
    never lets Give-Up ``default`` rules leak onto ``operation='ccd'``.
    When ``pack_rules`` carries a dynamic ``_select_for_target`` callback from
    ``workflow.resolve_pack_rules``, invokes real ``give_up_pack.select_pack_rules``
    with the target's actual product and operation.
    """
    if not pack_rules:
        return None, False

    if isinstance(pack_rules, dict):
        dynamic_selector = pack_rules.get("_select_for_target")
        if callable(dynamic_selector):
            selected = dynamic_selector(
                target_product=target_scope.single_product or "",
                target_operation=operation,
                target_business_date=business_date,
            )
            return selected, bool(selected.get("_in_scope"))

        # Explicit operation gate on caller-supplied dict packs
        allowed_ops = pack_rules.get("applicable_operations")
        if allowed_ops is not None:
            allowed_ops_lower = {str(op).strip().casefold() for op in allowed_ops}
            if operation.strip().casefold() not in allowed_ops_lower:
                return {}, False
        elif operation == "ccd":
            # Without explicit CCD authorization, only allow dicts that declare CCD rule buckets
            if not (pack_rules.get("ccd_status") or pack_rules.get("ccd_blockers")):
                return {}, False
        elif operation == "trade_give_up":
            has_ccd_only = bool(pack_rules.get("ccd_status") or pack_rules.get("ccd_blockers")) and not any(
                pack_rules.get(k)
                for k in (
                    "give_up_request",
                    "give_up_receipt",
                    "give_up_expiry",
                    "give_up_result",
                    "give_up_expectation",
                    "give_up_holding",
                    "default",
                )
            )
            if has_ccd_only:
                return {}, False

        allowed_products = pack_rules.get("applicable_products")
        if allowed_products is not None:
            if target_scope.is_unknown or target_scope.is_contradictory:
                return {}, False
            allowed_upper = {str(p).upper() for p in allowed_products}
            matches = (
                target_scope.single_product in allowed_upper
                or bool(target_scope.raw_series & allowed_upper)
            )
            if not matches:
                return {}, False
        elif target_scope.is_contradictory:
            return {}, False
        return pack_rules, True

    if isinstance(pack_rules, (list, tuple)):
        filtered = []
        for rule in pack_rules:
            rule_ops = (
                rule.get("operations") or rule.get("applicable_operations") or rule.get("operation")
                if isinstance(rule, dict)
                else getattr(rule, "operations", None)
                or getattr(rule, "applicable_operations", None)
                or getattr(rule, "operation", None)
            )
            if rule_ops:
                ops_iter = [rule_ops] if isinstance(rule_ops, str) else list(rule_ops)
                if operation.strip().casefold() not in {str(o).strip().casefold() for o in ops_iter}:
                    continue
            rule_prods = (
                rule.get("products") or rule.get("applicable_products")
                if isinstance(rule, dict)
                else getattr(rule, "products", None) or getattr(rule, "applicable_products", None)
            )
            if rule_prods:
                if target_scope.is_unknown or target_scope.is_contradictory:
                    continue
                allowed_upper = {str(p).upper() for p in rule_prods}
                if target_scope.single_product not in allowed_upper and not (target_scope.raw_series & allowed_upper):
                    continue
            elif target_scope.is_contradictory:
                continue
            filtered.append(rule)
        return filtered, bool(filtered)

    return None, False


def _select_rule_ids(
    scoped_rules: Any,
    category: str,
    *,
    target_scope: TargetProductScope | None = None,
) -> list[str]:
    """Extract sorted unique rule IDs for one category from an already target-scoped pack."""
    if not scoped_rules:
        return []
    if target_scope is not None:
        operation = "ccd" if category.startswith("ccd_") else "trade_give_up"
        scoped_rules, in_scope = _select_target_pack(scoped_rules, target_scope, operation=operation)
        if not in_scope:
            return []
    if isinstance(scoped_rules, dict):
        if scoped_rules.get("_in_scope") is False:
            return []
        raw = scoped_rules.get(category)
        if raw is None:
            # Never borrow Give-Up "default" rules for CCD unless explicitly authorized for CCD
            if category.startswith("ccd_"):
                allowed_ops = scoped_rules.get("applicable_operations") or []
                if "ccd" not in {str(op).strip().casefold() for op in allowed_ops}:
                    return []
            raw = scoped_rules.get("default") or []
        return sorted({str(r) for r in raw if r})
    ids: list[str] = []
    if isinstance(scoped_rules, (list, tuple)):
        for rule in scoped_rules:
            r_id = rule.get("id") if isinstance(rule, dict) else getattr(rule, "id", None)
            cats = (
                rule.get("categories") or rule.get("events") or rule.get("applies_to")
                if isinstance(rule, dict)
                else getattr(rule, "categories", None) or getattr(rule, "events", None) or getattr(rule, "applies_to", None)
            )
            if r_id and cats and category in cats:
                ids.append(str(r_id))
    return sorted(set(ids))


def _trusted_field_views(
    rec: VerifiedEventRecord,
    *,
    role_filter: set[str] | None = None,
) -> dict[str, TrustedFieldView]:
    """Project verified field observations strictly from ``rec.trusted_field_facts()``.

    NEVER reads raw ``rec.event.fields`` so rejected or conflicted values cannot leak.
    """
    projected: dict[str, TrustedFieldView] = {}
    trusted_by_field = rec.trusted_field_facts(role_filter=role_filter)
    for cname, facts in trusted_by_field.items():
        if not facts:
            continue
        # Prefer accepted fact over local_only when multiple trusted facts share one field
        chosen = next((f for f in facts if f.status == "accepted"), facts[0])
        merged_spans = list(dict.fromkeys(sp for f in facts for sp in f.evidence))[:16]
        projected[cname] = TrustedFieldView(
            fact_id=chosen.fact_id,
            field=cname,
            subject=chosen.subject,
            role=chosen.role,
            value=chosen.value,
            unit=chosen.unit,
            event_time=chosen.event_time,
            observed_at=chosen.observed_at,
            revision=chosen.revision,
            evidence=merged_spans or list(chosen.evidence),
            origin=chosen.origin,
            source_role=chosen.details.get("source_role"),
        )
    return projected


def _event_field_map(
    rec: VerifiedEventRecord,
    *,
    role_filter: set[str] | None = None,
) -> dict[str, tuple[str, str | None, list[SpanRef]]]:
    """Map canonical field name -> (verified_value, unit, spans) strictly from trusted facts."""
    return {
        cname: (view.value, view.unit, list(view.evidence))
        for cname, view in _trusted_field_views(rec, role_filter=role_filter).items()
    }


def _is_empty_readback(rec: VerifiedEventRecord) -> bool:
    """Return True when a readback record carries a verified ``row_count == 0`` observation."""
    return any(f.value == "0" for f in rec.trusted_field_facts().get("row_count", []))


def _leg_display_label(rec: VerifiedEventRecord) -> str:
    ids = rec.event.object_ids
    if ct := ids.get("clearing_trade"):
        if rev := rec.event.revision:
            return f"{ct} rev {rev}"
        return ct
    if ids.get("trade") and ids.get("leg"):
        base = ids["leg"] if ":" in ids["leg"] else f"{ids['trade']}/{ids['leg']}"
    else:
        base = ids.get("leg") or ids.get("trade") or ids.get("request_id") or rec.event_id
    if rev := rec.event.revision:
        return f"{base} rev {rev}"
    return base


def _values_equal(field_name: str, left: str, right: str) -> bool:
    if field_name in NUMERIC_FIELDS:
        dl, dr = parse_decimal(left), parse_decimal(right)
        if dl is not None and dr is not None:
            return dl == dr
    return left.strip().casefold() == right.strip().casefold()


def _field_slot_is_conflicted(
    rec: VerifiedEventRecord,
    field_name: str,
    verified: VerificationOutcome,
) -> bool:
    for c in verified.conflicts:
        if c.details.get("field") == field_name:
            if c.details.get("event_id") == rec.event_id:
                return True
            if c.revision and rec.event.revision and c.revision == rec.event.revision:
                subj = _leg_display_label(rec).split(" rev ")[0]
                if c.subject == subj or c.subject == rec.event.object_ids.get("request_id"):
                    return True
    return False


def _resolve_request_terminal_status(
    dec_recs: list[VerifiedEventRecord],
    exp_recs: list[VerifiedEventRecord],
    req_conflicts: list[VerifiedFact],
) -> str | None:
    """Return the unique verified terminal status (ACCEPTED/REJECTED/EXPIRED) or None."""
    if req_conflicts:
        return None
    statuses: set[str] = set()
    for rec in dec_recs:
        st = _event_field_map(rec).get("status", (None, None, []))[0]
        if st in TERMINAL_STATUSES:
            statuses.add(st)
    if exp_recs:
        statuses.add("EXPIRED")
    if len(statuses) == 1:
        return next(iter(statuses))
    return None


def _collapse_same_row_readbacks(raw_rbs: list[VerifiedEventRecord]) -> list[_MergedReadback]:
    """Collapse deterministic + model duplicate readbacks pointing to the exact same physical row.

    Merges trusted field views across collapsed agreeing records so independently verified
    fields from deterministic extraction are never lost when a model record omits or rejects
    one field on the same physical row. Distinct physical rows remain separate so ambiguity
    detection stays intact.
    """
    collapsed: list[_MergedReadback] = []
    for rec in raw_rbs:
        rec_views = _trusted_field_views(rec)
        rec_row_spans = _primary_row_spans(rec.event.evidence)
        merged_target: _MergedReadback | None = None

        for existing in collapsed:
            if (
                rec.event.revision
                and existing.primary.event.revision
                and rec.event.revision != existing.primary.event.revision
            ):
                continue
            ex_row_spans = _primary_row_spans(existing.primary.event.evidence)
            row_spans_overlap = any(
                _spans_overlap(a, b) for a in rec_row_spans for b in ex_row_spans
            )
            if not row_spans_overlap:
                continue
            shared = set(rec_views) & set(existing.fields)
            if shared and all(
                _values_equal(k, rec_views[k].value, existing.fields[k].value)
                for k in shared
            ):
                merged_target = existing
                break

        if merged_target is None:
            collapsed.append(
                _MergedReadback(
                    primary=rec,
                    records=[rec],
                    fields=dict(rec_views),
                    rejected_fields=dict(rec.rejected_fields),
                    evidence=list(rec.event.evidence),
                )
            )
        else:
            merged_target.records.append(rec)
            for fname, view in rec_views.items():
                if fname not in merged_target.fields:
                    merged_target.fields[fname] = view
                merged_target.rejected_fields.pop(fname, None)
            for fname, rej_reason in rec.rejected_fields.items():
                if fname not in merged_target.fields:
                    merged_target.rejected_fields.setdefault(fname, rej_reason)
            merged_target.evidence = list(
                dict.fromkeys([*merged_target.evidence, *rec.event.evidence])
            )[:16]
    return collapsed


def _recover_independent_readback_field(
    field_name: str,
    merged_rb: _MergedReadback,
    req_id: str,
    bound_rb_ids: set[str],
    verified: VerificationOutcome,
) -> TrustedFieldView | None:
    """Recover an independently verified readback fact for the exact target row, if one exists.

    Never promotes unlinked ``novation`` rows or rejected/conflicted candidates.
    """
    rb = merged_rb.primary
    target_rev = rb.event.revision
    target_leg = rb.event.object_ids.get("leg")
    target_trade = rb.event.object_ids.get("trade")
    target_ct = rb.event.object_ids.get("clearing_trade")
    rb_row_spans = _primary_row_spans(merged_rb.evidence)

    for fact in verified.facts:
        if fact.kind != "readback" or fact.role != "readback" or fact.status != "accepted":
            continue
        if fact.reason in ("VALUE_CONFLICT", "INCOMPATIBLE_UNIT"):
            continue
        if _canonical_field_name(fact.details.get("field", "")) != field_name:
            continue
        if target_rev and fact.revision and fact.revision != target_rev:
            continue
        fact_req = fact.details.get("request_id")
        if fact_req and fact_req != req_id:
            continue
        if target_ct and fact.details.get("clearing_trade") and fact.details["clearing_trade"] != target_ct:
            continue
        if target_trade and fact.details.get("trade") and fact.details["trade"] != target_trade:
            continue
        if target_leg and fact.details.get("leg") and fact.details["leg"] != target_leg:
            continue
        ev_id = fact.details.get("event_id", "")
        fact_row_spans = _primary_row_spans(fact.evidence)
        same_bound_row = ev_id in bound_rb_ids or any(
            _spans_overlap(a, b) for a in rb_row_spans for b in fact_row_spans
        )
        if not same_bound_row:
            continue
        return TrustedFieldView(
            fact_id=fact.fact_id,
            field=field_name,
            subject=fact.subject,
            role=fact.role,
            value=fact.value,
            unit=fact.unit,
            event_time=fact.event_time,
            observed_at=fact.observed_at,
            revision=fact.revision,
            evidence=list(fact.evidence),
            origin=fact.origin,
            source_role=fact.details.get("source_role"),
        )
    return None


def _find_verified_expectation_origin(
    field_name: str,
    expected_value: str | None,
    req_id: str,
    sel_recs: list[VerifiedEventRecord],
    ast_recs: list[VerifiedEventRecord],
    nov_recs: list[VerifiedEventRecord],
    verified: VerificationOutcome,
) -> str | None:
    """Return a verified expectation-origin string ONLY when explicitly grounded in logs.

    Numerical equality with a source novation leg NEVER proves how the test constructed
    its expectation. Returns ``None`` when no verified ``expected_origin`` fact exists.
    """
    origin_candidates: list[tuple[VerifiedEventRecord, TrustedFieldView]] = []
    seen_event_ids: set[str] = set()

    for rec in [*sel_recs, *ast_recs]:
        seen_event_ids.add(rec.event_id)
        views = _trusted_field_views(rec, role_filter={"expected_origin"})
        if field_name in views:
            origin_candidates.append((rec, views[field_name]))

    # Also include accepted events explicitly tagged with this exact req_id that carry
    # a verified expected_origin field (e.g. test config/origin note naming G1).
    for rec in verified.events.values():
        if rec.event_id in seen_event_ids or rec.status != "accepted":
            continue
        if rec.event.object_ids.get("request_id") != req_id:
            continue
        views = _trusted_field_views(rec, role_filter={"expected_origin"})
        if field_name in views:
            seen_event_ids.add(rec.event_id)
            origin_candidates.append((rec, views[field_name]))

    # Follow verified expectation_from_leg links pointing to/from our target events
    anchor_ids = {r.event_id for r in [*sel_recs, *nov_recs, *ast_recs]}
    for lk in verified.links:
        if lk.status == "accepted" and lk.relation == "expectation_from_leg":
            for ev_id in (lk.from_id, lk.to_id):
                if ev_id in seen_event_ids or (lk.from_id not in anchor_ids and lk.to_id not in anchor_ids):
                    continue
                rec = verified.events.get(ev_id)
                if rec is None:
                    continue
                seen_event_ids.add(ev_id)
                views = _trusted_field_views(rec, role_filter={"expected_origin"})
                if field_name in views:
                    origin_candidates.append((rec, views[field_name]))

    for rec, view in origin_candidates:
        if expected_value is not None and not _values_equal(field_name, expected_value, view.value):
            continue
        lbl = _leg_display_label(rec)
        unit_suffix = f" {view.unit}" if view.unit else ""
        if rec.event.kind == "selection":
            return f"选中腿 {lbl} 预期来源 = {view.value}{unit_suffix}"
        return f"日志明示预期来源（{lbl} = {view.value}{unit_suffix}）"
    return None


def _describe_contract_derivation_origin(
    field_name: str,
    nov_recs: list[VerifiedEventRecord],
    *,
    req_id: str,
    receiver: str | None,
) -> str:
    """Label a contract-derived comparison expectation (used ONLY when no test assertion exists)."""
    if field_name == "account" and receiver and receiver != "?":
        return f"适用合同推导（申请 {req_id} 接收方 = {receiver}）"
    if nov_recs:
        lbl = _leg_display_label(nov_recs[0])
        nov_map = _event_field_map(nov_recs[0])
        if field_name in nov_map:
            val, unit, _ = nov_map[field_name]
            unit_suffix = f" {unit}" if unit else ""
            return f"适用合同推导（原腿 {lbl} = {val}{unit_suffix}）"
    return "适用合同推导"


def _annotate_event_facts(
    verified: VerificationOutcome,
    event_ids: set[str],
    rule_ids: list[str],
    result: DomainCheckResult,
) -> None:
    """Attach verified in-scope rule IDs to accepted facts produced by specific target events."""
    if not rule_ids or not event_ids:
        return
    updated: list[VerifiedFact] = []
    for fact in verified.facts:
        if (
            fact.status == "accepted"
            and fact.details.get("event_id") in event_ids
            and not fact.rule_ids
        ):
            fact = fact.model_copy(update={"rule_ids": list(rule_ids)})
            result.rule_ids_applied.extend(rule_ids)
        updated.append(fact)
    verified.facts = updated


def _annotate_terminal_conflicts(
    verified: VerificationOutcome,
    subject: str,
    expiry_rules: list[str],
    result: DomainCheckResult,
) -> None:
    """Attach in-scope expiry rule IDs (e.g. GU2R-03) onto terminal conflicts involving EXPIRED."""
    if not expiry_rules:
        return
    updated: list[VerifiedFact] = []
    for conf in verified.conflicts:
        statuses = conf.details.get("statuses", "") or conf.value
        if (
            conf.subject == subject
            and conf.reason == "TERMINAL_CONFLICT"
            and "EXPIRED" in statuses
            and not conf.rule_ids
        ):
            conf = conf.model_copy(update={"rule_ids": list(expiry_rules)})
            result.rule_ids_applied.extend(expiry_rules)
        updated.append(conf)
    verified.conflicts = updated


def _canonical_leg_key(trade: str | None, leg: str | None) -> str | None:
    """Normalize split (trade='T17', leg='L') and composite (leg='T17/L') leg keys."""
    if not leg:
        return None
    clean_leg = leg.strip()
    clean_trade = (trade or "").strip()
    if clean_trade and "/" not in clean_leg and ":" not in clean_leg:
        return f"{clean_trade}/{clean_leg}"
    return clean_leg


def _with_role_hint(spans: list[SpanRef], role_hint: str) -> list[SpanRef]:
    return [sp.model_copy(update={"role_hint": role_hint}) for sp in spans]


def _check_request_status_assertions(
    *,
    req_id: str,
    ast_recs: list[VerifiedEventRecord],
    ack_recs: list[VerifiedEventRecord],
    dec_recs: list[VerifiedEventRecord],
    exp_recs: list[VerifiedEventRecord],
    req_conflicts: list[VerifiedFact],
    receipt_rules: list[str],
    expiry_rules: list[str],
    expect_rules: list[str],
    next_disc_id: Any,
    next_conflict_id: Any,
    result: DomainCheckResult,
) -> None:
    """Evaluate Give-Up status assertions (D04 earlier PENDING + later EXPIRED, pure EXPIRED/REJECTED)."""
    if req_conflicts:
        return

    for ast in ast_recs:
        exp_view = _trusted_field_views(ast, role_filter={"expected"}).get("status")
        act_view = _trusted_field_views(ast, role_filter={"actual"}).get("status")
        if exp_view is None and act_view is None:
            continue
        e_val = exp_view.value if exp_view else None
        a_val = act_view.value if act_view else None
        if e_val and a_val and e_val == a_val:
            continue

        ast_spans = list(
            dict.fromkeys(
                [*(exp_view.evidence if exp_view else []), *(act_view.evidence if act_view else []), *ast.event.evidence]
            )
        )[:16]
        ast_time = ast.event.event_time or ""

        # Check independent observed status matching this assertion's lifecycle phase
        obs_val: str | None = None
        obs_source: str | None = None
        obs_spans: list[SpanRef] = []
        first_vis: str | None = None
        applied_rules: list[str] = []

        if a_val == "EXPIRED" and exp_recs:
            obs_val = "EXPIRED"
            obs_source = "expiry"
            obs_spans = _with_role_hint(list(exp_recs[0].event.evidence), "expiry_query")
            exp_time = exp_recs[0].event.event_time or ast_time
            first_vis = f"{exp_time} 收市过期查询 EXPIRED".strip()
            applied_rules = expiry_rules
        elif dec_recs:
            dec_status = _event_field_map(dec_recs[0]).get("status", (None, None, []))[0]
            if a_val and dec_status and a_val != dec_status and a_val != "PENDING":
                dec_spans = _with_role_hint(list(dec_recs[0].event.evidence), "decision_receipt")
                merged_spans = list(dict.fromkeys([*dec_spans, *ast_spans]))[:16]
                first_vis = f"{ast_time} 断言实际状态（{a_val}）与接收回执（{dec_status}）冲突".strip()
                result.rule_ids_applied.extend(receipt_rules)
                result.discrepancies.append(
                    Discrepancy(
                        discrepancy_id=next_disc_id(),
                        target_object=req_id,
                        field="status",
                        expected_value=e_val,
                        expected_origin=None,
                        readback_value=dec_status,
                        assertion_actual=a_val,
                        difference=None,
                        first_visible_at=first_vis,
                        status="conflict",
                        evidence=merged_spans,
                        rule_ids=receipt_rules,
                    )
                )
                result.extra_conflicts.append(
                    VerifiedFact(
                        fact_id=next_conflict_id(),
                        kind="conflict",
                        subject=req_id,
                        role="conflict",
                        value=f"receipt {dec_status} vs assertion {a_val}",
                        phase=ast_time or dec_recs[0].event.event_time or None,
                        event_time=ast_time or dec_recs[0].event.event_time or None,
                        business_date=ast.event.business_date,
                        status="conflict",
                        reason="VALUE_CONFLICT",
                        evidence=merged_spans,
                        origin="derived",
                        details={"field": "status", "readback": dec_status, "assertion_actual": a_val},
                    )
                )
                result.next_checks.append(
                    f"核对 {req_id} 状态冲突：独立回执为 {dec_status}，断言记录为 {a_val}。"
                )
                continue
            if dec_status and a_val == dec_status:
                obs_val = dec_status
                obs_source = "decision"
                obs_spans = _with_role_hint(list(dec_recs[0].event.evidence), "decision_receipt")
                dec_time = dec_recs[0].event.event_time or ast_time
                first_vis = f"{dec_time} 接收回执 {dec_status}".strip()
                applied_rules = receipt_rules
        elif a_val == "PENDING" and ack_recs:
            ack_status = _event_field_map(ack_recs[0]).get("status", (None, None, []))[0]
            if ack_status == "PENDING":
                obs_val = "PENDING"
                obs_source = "acknowledgement"
                obs_spans = _with_role_hint(list(ack_recs[0].event.evidence), "acknowledgement")
                first_vis = f"{ast_time} 状态核对（早先受理观察为 PENDING）".strip()
                applied_rules = expiry_rules if exp_recs else receipt_rules

        merged_spans = list(dict.fromkeys([*obs_spans, *ast_spans]))[:16]
        if obs_val is not None:
            result.rule_ids_applied.extend(applied_rules)
            result.discrepancies.append(
                Discrepancy(
                    discrepancy_id=next_disc_id(),
                    target_object=req_id,
                    field="status",
                    expected_value=e_val,
                    expected_origin=None,
                    readback_value=obs_val,
                    assertion_actual=a_val,
                    difference=None,
                    first_visible_at=first_vis,
                    status="mismatch",
                    evidence=merged_spans,
                    rule_ids=applied_rules,
                )
            )
            if first_vis and result.first_visible_discrepancy is None:
                result.first_visible_discrepancy = first_vis
            if obs_source == "expiry":
                result.next_checks.append(
                    f"核对 {req_id} 收市前未获接收方确认的原因及状态预期来源（收市过期查询状态为 {obs_val}，测试预期 {e_val or '未明'}）。"
                )
            elif obs_source == "acknowledgement":
                if exp_recs:
                    time_note = f"在 {ast_time} " if ast_time else ""
                    result.next_checks.append(
                        f"核对 {req_id} {time_note}仍处于受理响应状态 {obs_val} 且收市后为 EXPIRED 的原因，确认接收方未在收市前完成确认及测试预期（{e_val or '未明'}）来源。"
                    )
                else:
                    result.next_checks.append(
                        f"核对 {req_id} 的接收方确认回执或收市过期查询记录（目前仅见受理响应状态 {obs_val}，测试预期 {e_val or '未明'}）。"
                    )
            elif obs_source == "decision":
                result.next_checks.append(
                    f"核对 {req_id} 接收方回执状态（{obs_val}）的决定原因及测试预期（{e_val or '未明'}）来源。"
                )
            else:
                result.next_checks.append(
                    f"核对 {req_id} 状态差异原因及测试预期来源（观察状态 {obs_val}，测试预期 {e_val or '未明'}）。"
                )
        else:
            # No independent observation confirms assertion actual status -> assertion_only!
            first_vis = f"{ast_time} 仅见于测试断言（缺少独立状态回执）".strip()
            result.rule_ids_applied.extend(expect_rules)
            result.discrepancies.append(
                Discrepancy(
                    discrepancy_id=next_disc_id(),
                    target_object=req_id,
                    field="status",
                    expected_value=e_val,
                    expected_origin=None,
                    readback_value=None,
                    assertion_actual=a_val,
                    difference=None,
                    first_visible_at=first_vis,
                    status="assertion_only",
                    evidence=merged_spans,
                    rule_ids=expect_rules,
                )
            )
            if result.first_visible_discrepancy is None:
                result.first_visible_discrepancy = first_vis
            result.next_checks.append(
                f"对照独立回执或收市查询日志核实 {req_id} 的实际状态（断言记录预期 {e_val or '未明'}、实测 {a_val or '未明'}）。"
            )


def _run_give_up_checks(
    context: InvestigationContext,
    verified: VerificationOutcome,
    pack_rules: Any,
    pack_digest: str | None,
    result: DomainCheckResult,
    *,
    scope_authorized: bool = True,
) -> None:
    """Execute per-target Give-Up lifecycle, confirmation, readback binding, and field checks."""
    disc_seq = 0
    gap_seq = 0
    conflict_seq = 0
    derived_fact_seq = 0

    def next_disc_id() -> str:
        nonlocal disc_seq
        disc_seq += 1
        return f"disc:{disc_seq}"

    def next_gap_id() -> str:
        nonlocal gap_seq
        gap_seq += 1
        return f"gap:{gap_seq}"

    def next_conflict_id() -> str:
        nonlocal conflict_seq
        conflict_seq += 1
        return f"domain_conflict:{conflict_seq}"

    def next_derived_fact_id() -> str:
        nonlocal derived_fact_seq
        derived_fact_seq += 1
        return f"derived_rule:{derived_fact_seq}"

    effective_authorized = bool(scope_authorized) and context.coverage not in UNREADABLE_COVERAGES
    active_pack_rules = pack_rules if effective_authorized else None

    requests = [rec for rec in verified.events.values() if rec.event.kind == "request"]
    accepted_links = [lk for lk in verified.links if lk.status == "accepted"]

    # Handle standalone request-scoped terminal conflicts (e.g. snapshots without request registration)
    req_ids_with_registration = {
        r.event.object_ids.get("request_id") for r in requests if r.event.object_ids.get("request_id")
    }
    ctx_product, ctx_op = infer_context_clearing_scope(context)
    ctx_scope = TargetProductScope(
        frozenset({ctx_product}) if ctx_product else frozenset(),
        frozenset(),
    )
    standalone_scoped, standalone_in_scope = (
        _select_target_pack(active_pack_rules, ctx_scope, operation=ctx_op)
        if effective_authorized and ctx_product and ctx_op == "trade_give_up"
        else (None, False)
    )
    standalone_expiry_rules = (
        _select_rule_ids(standalone_scoped, "give_up_expiry") if standalone_in_scope else []
    )
    for conf in list(verified.conflicts):
        if conf.reason == "TERMINAL_CONFLICT" and conf.subject not in req_ids_with_registration:
            _annotate_terminal_conflicts(verified, conf.subject, standalone_expiry_rules, result)
            result.next_checks.append(
                f"核对 {conf.subject} 相互冲突的终态记录（{conf.value}），确认唯一权威状态。"
            )
            result.limitations.append("terminal_status_conflict")

    # Group requests by request_id (each request lifecycle stays strictly isolated!)
    by_req_id: dict[str, list[VerifiedEventRecord]] = {}
    for req in requests:
        rid = req.event.object_ids.get("request_id") or req.event_id
        by_req_id.setdefault(rid, []).append(req)

    # Identify all unbound non-empty readbacks in the context (for unlinked-result reporting)
    bound_readback_ids = {
        lk.from_id
        for lk in accepted_links
        if lk.relation in ("result_for_request", "result_revision_of")
    }
    unbound_readbacks = [
        rec
        for rec in verified.events.values()
        if rec.event.kind == "readback"
        and rec.event_id not in bound_readback_ids
        and not _is_empty_readback(rec)
    ]

    for req_id, req_list in by_req_id.items():
        req_rec = req_list[0]
        req_event_ids = {r.event_id for r in req_list}

        # 1. Traverse accepted links for this specific request ONLY
        sel_recs: list[VerifiedEventRecord] = []
        nov_recs: list[VerifiedEventRecord] = []
        ack_recs: list[VerifiedEventRecord] = []
        dec_recs: list[VerifiedEventRecord] = []
        exp_recs: list[VerifiedEventRecord] = []
        rb_recs: list[VerifiedEventRecord] = []
        ast_recs: list[VerifiedEventRecord] = []

        for lk in accepted_links:
            if lk.relation == "request_for_leg" and lk.from_id in req_event_ids:
                dst = verified.events.get(lk.to_id)
                if dst:
                    if dst.event.kind == "selection":
                        sel_recs.append(dst)
                    elif dst.event.kind == "novation":
                        nov_recs.append(dst)
            elif lk.relation == "receipt_for_request" and lk.to_id in req_event_ids:
                src = verified.events.get(lk.from_id)
                if src:
                    if src.event.kind == "decision" and src not in dec_recs:
                        dec_recs.append(src)
                    elif src.event.kind == "expiry" and src not in exp_recs:
                        exp_recs.append(src)
                    elif src.event.kind == "acknowledgement" and src not in ack_recs:
                        ack_recs.append(src)
            elif lk.relation == "result_for_request" and lk.to_id in req_event_ids:
                src = verified.events.get(lk.from_id)
                if src and src not in rb_recs:
                    rb_recs.append(src)
            elif lk.relation == "assertion_for_request" and lk.to_id in req_event_ids:
                src = verified.events.get(lk.from_id)
                if src and src not in ast_recs:
                    ast_recs.append(src)

        # Recognize accepted decision/expiry/ack events explicitly naming this request_id
        # unless rejected by receipt_for_request verification.
        bad_rcp_from = {
            lk.from_id
            for lk in verified.links
            if lk.relation == "receipt_for_request" and lk.status in ("rejected", "conflict", "local_only")
        }
        req_rcv = req_rec.event.object_ids.get("receiver")
        for ev_rec in verified.events.values():
            if ev_rec.status != "accepted" or ev_rec.event_id in bad_rcp_from:
                continue
            if ev_rec.event.object_ids.get("request_id") != req_id:
                continue
            ev_rcv = ev_rec.event.object_ids.get("receiver")
            if ev_rcv and req_rcv and ev_rcv != req_rcv:
                continue
            if ev_rec.event.kind == "decision" and ev_rec not in dec_recs:
                dec_recs.append(ev_rec)
            elif ev_rec.event.kind == "expiry" and ev_rec not in exp_recs:
                exp_recs.append(ev_rec)
            elif ev_rec.event.kind == "acknowledgement" and ev_rec not in ack_recs:
                ack_recs.append(ev_rec)

        # Follow selection -> novation (`selected_leg`)
        sel_ids = {s.event_id for s in sel_recs}
        for lk in accepted_links:
            if lk.relation == "selected_leg":
                if lk.from_id in sel_ids:
                    dst = verified.events.get(lk.to_id)
                    if dst and dst.event.kind == "novation" and dst not in nov_recs:
                        nov_recs.append(dst)
                elif lk.to_id in sel_ids:
                    src = verified.events.get(lk.from_id)
                    if src and src.event.kind == "novation" and src not in nov_recs:
                        nov_recs.append(src)

        # Follow result -> assertion (`assertion_for_result`)
        rb_ids = {r.event_id for r in rb_recs}
        for lk in accepted_links:
            if lk.relation == "assertion_for_result" and lk.to_id in rb_ids:
                src = verified.events.get(lk.from_id)
                if src and src not in ast_recs:
                    ast_recs.append(src)

        # Also follow `result_revision_of` pointing to this request's source leg ONLY when:
        # 1) the readback did NOT specify a different request_id,
        # 2) `result_for_request` for this readback was NOT rejected (e.g. REVISION_MISMATCH — B6 defense-in-depth), AND
        # 3) the readback revision does NOT contradict a pinned revision on this request's decision receipt.
        source_ids = {r.event_id for r in nov_recs + sel_recs}
        rejected_result_rb_ids = {
            lk.from_id
            for lk in verified.links
            if lk.relation == "result_for_request"
            and lk.to_id in req_event_ids
            and lk.status == "rejected"
        }
        pinned_receipt_revs = {
            r.event.revision for r in dec_recs if r.event.revision
        }
        domain_rev_mismatch_rbs: list[VerifiedEventRecord] = []
        for lk in accepted_links:
            if lk.relation == "result_revision_of" and lk.to_id in source_ids:
                if lk.from_id in rejected_result_rb_ids:
                    continue
                src = verified.events.get(lk.from_id)
                if src and src not in rb_recs:
                    if pinned_receipt_revs and src.event.revision and src.event.revision not in pinned_receipt_revs:
                        if src not in domain_rev_mismatch_rbs:
                            domain_rev_mismatch_rbs.append(src)
                        continue
                    rb_req = src.event.object_ids.get("request_id")
                    if not rb_req or rb_req == req_id:
                        rb_recs.append(src)
                        rb_ids.add(src.event_id)
                        for lk2 in accepted_links:
                            if lk2.relation == "assertion_for_result" and lk2.to_id == src.event_id:
                                a2 = verified.events.get(lk2.from_id)
                                if a2 and a2 not in ast_recs:
                                    ast_recs.append(a2)

        # Bind assertions belonging to this request's trade/leg/request_id even when readback
        # was removed or unbound. Never guess across competing requests.
        req_trade = req_rec.event.object_ids.get("trade")
        req_leg = req_rec.event.object_ids.get("leg")
        req_leg_key = _canonical_leg_key(req_trade, req_leg)
        all_req_ids = set(by_req_id)
        frag_texts_map = context.texts()
        for rec in verified.events.values():
            if rec.event.kind != "assertion" or rec in ast_recs:
                continue
            if rec.event.object_ids.get("target"):
                continue
            a_req = rec.event.object_ids.get("request_id")
            if a_req and a_req != req_id:
                continue
            rec_leg_key = _canonical_leg_key(
                rec.event.object_ids.get("trade"),
                rec.event.object_ids.get("leg"),
            )
            if a_req == req_id:
                ast_recs.append(rec)
            elif not a_req and req_leg_key and rec_leg_key == req_leg_key and (
                not req_trade or not rec.event.object_ids.get("trade") or rec.event.object_ids.get("trade") == req_trade
            ):
                ast_recs.append(rec)
            elif not a_req and not rec.event.object_ids.get("leg") and not rec.event.object_ids.get("trade"):
                # Allow unique literal request_id anchor in the assertion's own cited span
                # (e.g. `Assertion failed for G3: status expected ACCEPTED, actual EXPIRED.`),
                # strictly refusing if zero or multiple request IDs appear in the span.
                ast_text = "\n".join(
                    frag_texts_map.get(sp.ref, "")[sp.start : sp.end] for sp in rec.event.evidence
                )
                matched_reqs = [rid for rid in all_req_ids if _token_in_text(rid, ast_text)]
                if matched_reqs == [req_id]:
                    ast_recs.append(rec)

        # Per-target rule selection (T2-04): strictly scoped to THIS request's own bound events!
        bound_target_recs = [req_rec, *nov_recs, *sel_recs, *ack_recs, *dec_recs, *exp_recs, *rb_recs, *ast_recs]
        bound_ids = {r.event_id for r in bound_target_recs}
        foreign_anchors = {
            val
            for ev_id, ev_rec in verified.events.items()
            if ev_id not in bound_ids
            for k in ("trade", "leg", "clearing_trade", "request_id")
            if (val := ev_rec.event.object_ids.get(k))
        }
        target_scope = _resolve_target_product_scope(
            req_rec,
            bound_target_recs,
            context,
            foreign_anchors=foreign_anchors,
        )
        target_bdate = next((r.event.business_date for r in bound_target_recs if r.event.business_date), "")
        scoped_rules, pack_in_scope = _select_target_pack(
            active_pack_rules,
            target_scope,
            business_date=target_bdate,
            operation="trade_give_up",
        )
        receipt_rules = _select_rule_ids(scoped_rules, "give_up_receipt") if pack_in_scope else []
        expiry_rules = _select_rule_ids(scoped_rules, "give_up_expiry") if pack_in_scope else []
        result_rules = _select_rule_ids(scoped_rules, "give_up_result") if pack_in_scope else []
        expect_rules = _select_rule_ids(scoped_rules, "give_up_expectation") if pack_in_scope else []

        # Per-target fact rule annotation (never leaks IF rules onto FX receipts/expiries!)
        _annotate_event_facts(verified, {r.event_id for r in dec_recs}, receipt_rules, result)
        _annotate_event_facts(verified, {r.event_id for r in exp_recs}, expiry_rules, result)

        # Build concise object chain for this request
        chain_parts: list[str] = []
        if nov_recs:
            chain_parts.append(f"原腿 {_leg_display_label(nov_recs[0])}")
        elif sel_recs:
            chain_parts.append(f"选中腿 {_leg_display_label(sel_recs[0])}")
        sender = req_rec.event.object_ids.get("sender", "?")
        receiver = req_rec.event.object_ids.get("receiver", "?")
        chain_parts.append(f"转出申请 {req_id} ({sender}→{receiver})")
        if dec_recs:
            st = _event_field_map(dec_recs[0]).get("status", ("", None, []))[0]
            chain_parts.append(f"回执 {st}")
        elif exp_recs:
            chain_parts.append("收市过期 EXPIRED")
        if len(rb_recs) == 1:
            chain_parts.append(f"结果行 {_leg_display_label(rb_recs[0])}")
        result.object_chain.append(" → ".join(chain_parts))

        # 2. Lifecycle Confirmation & Conflict Checks (F03, D04)
        req_conflicts = [
            c
            for c in verified.conflicts
            if c.subject == req_id and c.reason in ("TERMINAL_CONFLICT", "CHRONOLOGICAL_INVERSION")
        ]
        rejected_rcp_links = [
            lk
            for lk in verified.links
            if lk.relation == "receipt_for_request"
            and lk.to_id in req_event_ids
            and lk.status in ("rejected", "conflict", "local_only")
        ]
        if req_conflicts:
            _annotate_terminal_conflicts(verified, req_id, expiry_rules, result)
            result.next_checks.append(
                f"核对 {req_id} 的冲突记录（{req_conflicts[0].reason}），确认唯一有效的终态与时序。"
            )
            result.limitations.append(req_conflicts[0].reason.lower())
        elif exp_recs:
            # Explicit EXPIRED at closing -> NO receiving_confirmation gap! (F03 & D04)
            result.rule_ids_applied.extend(expiry_rules)
        elif not dec_recs:
            # Missing independent receiving confirmation (even if assertion claims ACCEPTED/REJECTED! D04)
            gap_reason = "NO_RECEIPT"
            detail = f"{req_id} 仅有受理/申请记录，缺少独立的接收方确认回执或收市过期观察。"
            ev_spans = list(req_rec.event.evidence)
            if rejected_rcp_links:
                gap_reason = rejected_rcp_links[0].reason
                ev_spans = list(dict.fromkeys([*ev_spans, *rejected_rcp_links[0].evidence]))[:16]
                if gap_reason == "RECEIVER_MISMATCH":
                    detail = f"{req_id} 存在接收方不匹配的回执记录（预期接收方 {receiver}），已拒绝归属并保留局部观察。"
                elif gap_reason == "OTHER_REQUEST":
                    detail = f"{req_id} 缺少本申请对应的接收回执（其他申请回执不可替代）。"
                elif gap_reason == "AMBIGUOUS_REQUEST":
                    detail = f"{req_id} 存在多条冲突登记，无法唯一归属回执。"
            result.rule_ids_applied.extend(receipt_rules)
            result.gaps.append(
                GapItem(
                    gap_id=next_gap_id(),
                    kind="receiving_confirmation",
                    target=req_id,
                    detail=detail,
                    reason=gap_reason,
                    next_check=f"核对 {req_id} 对应的接收方（{receiver}）确认回执（Decision receipt / GIVE_RECEIPT）或收市过期查询记录。",
                    evidence=ev_spans[:16],
                    rule_ids=receipt_rules,
                )
            )
            result.next_checks.append(
                f"核对 {req_id} 对应的接收方（{receiver}）确认回执或收市过期查询记录。"
            )

        # Evaluate request-level status assertions (e.g. D04 15:30 PENDING vs 20:31 EXPIRED, pure EXPIRED)
        _check_request_status_assertions(
            req_id=req_id,
            ast_recs=ast_recs,
            ack_recs=ack_recs,
            dec_recs=dec_recs,
            exp_recs=exp_recs,
            req_conflicts=req_conflicts,
            receipt_rules=receipt_rules,
            expiry_rules=expiry_rules,
            expect_rules=expect_rules,
            next_disc_id=next_disc_id,
            next_conflict_id=next_conflict_id,
            result=result,
        )

        # 3. Result Readback & Binding Quality Checks (missing / ambiguous / revision mismatch / unbound)
        failed_result_links = [
            lk
            for lk in verified.links
            if lk.relation in ("result_for_request", "result_revision_of")
            and (lk.to_id in req_event_ids or lk.to_id in source_ids)
            and lk.status in ("rejected", "local_only")
        ]
        empty_rbs = [r for r in rb_recs if _is_empty_readback(r)]
        raw_non_empty_rbs = [r for r in rb_recs if r not in empty_rbs]
        merged_rbs = _collapse_same_row_readbacks(raw_non_empty_rbs)

        # Case 3a: Explicit 0 rows returned
        if empty_rbs and not merged_rbs:
            result.rule_ids_applied.extend(result_rules)
            result.discrepancies.append(
                Discrepancy(
                    discrepancy_id=next_disc_id(),
                    target_object=req_id,
                    field="row_count",
                    expected_value="1",
                    expected_origin=f"申请 {req_id} 预期产生 1 条结果行",
                    readback_value="0",
                    status="missing_result",
                    first_visible_at=f"{empty_rbs[0].event.event_time or ''} 独立结果查询返回 0 行".strip(),
                    evidence=list(empty_rbs[0].event.evidence)[:16],
                    rule_ids=result_rules,
                )
            )
            result.gaps.append(
                GapItem(
                    gap_id=next_gap_id(),
                    kind="missing_result",
                    target=req_id,
                    detail=f"{req_id} 独立结果查询返回 0 行，缺少目标结果记录。",
                    reason="NO_RESULT_ROWS",
                    next_check=f"核对 {req_id} 查询范围、时间窗口及目标清算交易是否已生成。",
                    evidence=list(empty_rbs[0].event.evidence)[:16],
                    rule_ids=result_rules,
                )
            )
            result.next_checks.append(f"核对 {req_id} 查询范围及目标结果行是否生成。")
            continue

        # Case 3b: Ambiguous multiple candidate rows or failed revision/mapping link
        ambig_links = [lk for lk in failed_result_links if lk.reason == "AMBIGUOUS_TARGET"]
        rev_mismatch_links = [lk for lk in failed_result_links if lk.reason == "REVISION_MISMATCH"]

        if ambig_links or len(merged_rbs) > 1:
            spans = list(
                dict.fromkeys(
                    [s for lk in ambig_links for s in lk.evidence]
                    + [s for mr in merged_rbs for s in mr.evidence]
                )
            )[:16] or list(req_rec.event.evidence)
            row_count = (
                len(ambig_links[0].alternatives)
                if ambig_links and ambig_links[0].alternatives
                else len(merged_rbs)
            )
            result.rule_ids_applied.extend(result_rules)
            result.discrepancies.append(
                Discrepancy(
                    discrepancy_id=next_disc_id(),
                    target_object=req_id,
                    field="result_row",
                    expected_value="unique_row",
                    readback_value=f"{row_count} candidate rows",
                    status="ambiguous_target",
                    first_visible_at="结果查询返回多个候选行（缺少唯一绑定键）",
                    evidence=spans,
                    rule_ids=result_rules,
                )
            )
            result.gaps.append(
                GapItem(
                    gap_id=next_gap_id(),
                    kind="ambiguous_result",
                    target=req_id,
                    detail=f"{req_id} 存在 {row_count} 条候选结果行，缺少唯一主键区分，已保留局部读数并停止差值计算。",
                    reason="AMBIGUOUS_TARGET",
                    next_check=f"补充 {req_id} 结果行的唯一主键或修订映射关系，区分多条候选记录。",
                    evidence=spans,
                    rule_ids=result_rules,
                )
            )
            result.next_checks.append(f"补充 {req_id} 结果行的唯一映射键，区分多条候选记录。")
            result.limitations.append("ambiguous_result_target")
            continue

        if (rev_mismatch_links or domain_rev_mismatch_rbs) and not merged_rbs:
            extra_rev_spans = (
                rev_mismatch_links[0].evidence
                if rev_mismatch_links
                else domain_rev_mismatch_rbs[0].evidence
            )
            spans = list(dict.fromkeys([*req_rec.event.evidence, *extra_rev_spans]))[:16]
            result.rule_ids_applied.extend(result_rules)
            result.gaps.append(
                GapItem(
                    gap_id=next_gap_id(),
                    kind="unbound_result",
                    target=req_id,
                    detail=f"{req_id} 回执/映射对应的修订版本与查询读回修订不一致，已保留局部读数，不发布唯一绑定。",
                    reason="REVISION_MISMATCH",
                    next_check=f"核对 {req_id} 回执修订与后续修订链，确认读回记录是否对应本次转出。",
                    evidence=spans,
                    rule_ids=result_rules,
                )
            )
            result.next_checks.append(f"核对 {req_id} 回执修订与读回修订的演变链。")
            result.limitations.append("result_revision_mismatch")
            continue

        # Case 3c: Unbound local readbacks exist (e.g. "删除映射") -> do NOT force bind!
        if not merged_rbs and unbound_readbacks:
            relevant_unbound = [
                r
                for r in unbound_readbacks
                if (not r.event.object_ids.get("request_id") or r.event.object_ids.get("request_id") == req_id)
                and (not req_trade or not r.event.object_ids.get("trade") or r.event.object_ids.get("trade") == req_trade)
                and (not req_leg or not r.event.object_ids.get("leg") or r.event.object_ids.get("leg") == req_leg)
            ]
            if relevant_unbound:
                spans = list(dict.fromkeys([*req_rec.event.evidence, *relevant_unbound[0].event.evidence]))[:16]
                result.rule_ids_applied.extend(result_rules)
                result.gaps.append(
                    GapItem(
                        gap_id=next_gap_id(),
                        kind="unbound_result",
                        target=req_id,
                        detail=f"存在局部结果读回记录，但缺少指向 {req_id} 或原腿的显式映射，已保留局部读数且不作唯一归属。",
                        reason="UNBOUND_RESULT_ROW",
                        next_check=f"补充 {req_id} 到目标结果行的显式映射（申请号或来源修订），再核对字段差异。",
                        evidence=spans,
                        rule_ids=result_rules,
                    )
                )
                result.next_checks.append(f"补充 {req_id} 到结果行的显式映射后再核对字段。")
                result.limitations.append("result_mapping_missing")
                continue

        # Case 3d: No independent readback at all, ONLY assertion(s) exist (P2-4 "删除查询" / D04 GU2R-06!)
        if not merged_rbs:
            non_status_assertions = [
                a for a in ast_recs if any(fname != "status" for fname in _event_field_map(a))
            ]
            if non_status_assertions:
                exp_map: dict[str, tuple[str, str | None, list[SpanRef], str | None]] = {}
                act_map: dict[str, tuple[str, str | None, list[SpanRef], str | None]] = {}
                all_ast_spans: list[SpanRef] = []
                for ast in non_status_assertions:
                    all_ast_spans.extend(ast.event.evidence)
                    for k, (v, u, sp) in _event_field_map(ast, role_filter={"expected"}).items():
                        if k != "status":
                            exp_map[k] = (v, u, sp, ast.event.event_time)
                    for k, (v, u, sp) in _event_field_map(ast, role_filter={"actual"}).items():
                        if k != "status":
                            act_map[k] = (v, u, sp, ast.event.event_time)

                primary_ast = non_status_assertions[0]
                target_label = (
                    _leg_display_label(primary_ast)
                    if primary_ast.event.object_ids.get("leg") or primary_ast.event.object_ids.get("clearing_trade")
                    else req_id
                )
                result.rule_ids_applied.extend(expect_rules)
                for fname in CHECKED_TRADE_FIELDS:
                    if fname == "status":
                        continue
                    if fname not in exp_map and fname not in act_map:
                        continue
                    e_val, e_unit, e_spans, e_time = exp_map.get(fname, (None, None, [], None))
                    a_val, a_unit, a_spans, a_time = act_map.get(fname, (None, None, [], None))
                    spans = list(dict.fromkeys([*e_spans, *a_spans]))[:16] or list(primary_ast.event.evidence)
                    t_str = a_time or e_time or ""
                    time_prefix = f"{t_str} " if t_str else ""
                    first_vis = f"{time_prefix}仅见于测试断言（缺少独立结果查询读回）"
                    verified_origin = _find_verified_expectation_origin(
                        fname, e_val, req_id, sel_recs, ast_recs, nov_recs, verified
                    )
                    result.discrepancies.append(
                        Discrepancy(
                            discrepancy_id=next_disc_id(),
                            target_object=target_label,
                            field=fname,
                            expected_value=e_val,
                            expected_origin=verified_origin,
                            readback_value=None,
                            assertion_actual=a_val,
                            unit=a_unit or e_unit,
                            difference=None,
                            first_visible_at=first_vis,
                            status="assertion_only",
                            evidence=spans,
                            rule_ids=expect_rules,
                        )
                    )
                    if result.first_visible_discrepancy is None:
                        result.first_visible_discrepancy = first_vis
                result.gaps.append(
                    GapItem(
                        gap_id=next_gap_id(),
                        kind="missing_readback",
                        target=target_label,
                        detail=f"{target_label} 仅存在测试断言记录，缺少独立结果查询读回，不能将断言实际值充当独立读回。",
                        reason="ASSERTION_ONLY_NO_READBACK",
                        next_check=f"补充 {req_id} 对应的独立结果查询读回，核实断言实际值是否与清算结果一致。",
                        evidence=list(dict.fromkeys(all_ast_spans))[:16],
                        rule_ids=expect_rules,
                    )
                )
                result.next_checks.append(f"补充 {req_id} 对应的独立结果查询读回。")
                result.limitations.append("assertion_only_no_readback")
            continue

        # --------------------------------------------------------------
        # Case 3e: Unique bound independent readback row (`len(merged_rbs) == 1`)
        # --------------------------------------------------------------
        merged_rb = merged_rbs[0]
        rb = merged_rb.primary
        target_label = _leg_display_label(rb)

        # Build source leg observations strictly from trusted facts
        src_fields: dict[str, tuple[str, str | None, list[SpanRef]]] = {}
        if nov_recs:
            src_fields.update(_event_field_map(nov_recs[0]))
        if sel_recs:
            for k, v in _event_field_map(sel_recs[0], role_filter={"observed"}).items():
                src_fields.setdefault(k, v)
        sel_exp_origin = _event_field_map(sel_recs[0], role_filter={"expected_origin"}) if sel_recs else {}

        # Terminal status & contract-derivation authorization (T2-04 + T2-05 E06 fix!)
        # Whole-leg contract derivation (including account -> receiver) applies ONLY when:
        # 1) Scope is authorized AND context coverage is readable (never denied/changed/invalid/timeout/unavailable),
        # 2) Verified terminal status is ACCEPTED (never REJECTED, EXPIRED, PENDING, or CONFLICT!), AND
        # 3) Target leg is in scope of the active pack (or default built-in IF scope when no pack requested).
        terminal_status = _resolve_request_terminal_status(dec_recs, exp_recs, req_conflicts)
        if not effective_authorized:
            contract_in_scope = False
        elif active_pack_rules is not None:
            contract_in_scope = pack_in_scope
        elif pack_digest is not None:
            # Explicit pack_digest was supplied and failed resolution -> stop contract derivation
            contract_in_scope = False
        else:
            # Offline default without pack_rules/pack_digest: MCS_LAB built-in contract covers IF only
            contract_in_scope = target_scope.single_product == "IF"

        contract_derivation_allowed = terminal_status == "ACCEPTED" and contract_in_scope
        rule_derived: dict[str, tuple[str, str | None]] = {}
        if contract_derivation_allowed:
            for preserved_field in ("series", "side", "lots", "price"):
                if preserved_field in src_fields:
                    rule_derived[preserved_field] = (src_fields[preserved_field][0], src_fields[preserved_field][1])
            if receiver and receiver != "?":
                rule_derived["account"] = (receiver, None)

        # Aggregate test assertions bound to this result/request strictly from trusted facts
        ast_expected: dict[str, tuple[str, str | None, list[SpanRef], str | None]] = {}
        ast_actual: dict[str, tuple[str, str | None, list[SpanRef], str | None]] = {}
        for ast in ast_recs:
            for k, (v, u, sp) in _event_field_map(ast, role_filter={"expected"}).items():
                if k != "status":
                    ast_expected[k] = (v, u, sp, ast.event.event_time)
            for k, (v, u, sp) in _event_field_map(ast, role_filter={"actual"}).items():
                if k != "status":
                    ast_actual[k] = (v, u, sp, ast.event.event_time)

        for fname in CHECKED_TRADE_FIELDS:
            if fname == "status":
                continue

            rb_view = merged_rb.fields.get(fname)
            if rb_view is None and (fname in ast_expected or fname in ast_actual):
                rb_view = _recover_independent_readback_field(
                    fname, merged_rb, req_id, rb_ids, verified
                )

            has_rb = rb_view is not None
            has_ast = fname in ast_expected or fname in ast_actual
            if not has_rb and not has_ast:
                continue

            # Check if this field slot already has a grounded value conflict in verify.py (P2-3)
            if any(_field_slot_is_conflicted(r, fname, verified) for r in merged_rb.records):
                conf_matches = [c for c in verified.conflicts if c.details.get("field") == fname]
                spans = list(dict.fromkeys([s for c in conf_matches for s in c.evidence]))[:16] or list(merged_rb.evidence)
                conf_expected = ast_expected[fname][0] if fname in ast_expected else None
                conf_origin = _find_verified_expectation_origin(
                    fname, conf_expected, req_id, sel_recs, ast_recs, nov_recs, verified
                )
                result.discrepancies.append(
                    Discrepancy(
                        discrepancy_id=next_disc_id(),
                        target_object=target_label,
                        field=fname,
                        expected_value=conf_expected,
                        expected_origin=conf_origin,
                        readback_value=rb_view.value if rb_view is not None else None,
                        assertion_actual=ast_actual[fname][0] if fname in ast_actual else None,
                        unit=rb_view.unit if rb_view is not None else None,
                        difference=None,
                        first_visible_at="同一位置存在冲突的独立读回值，已撤回单一差值结论",
                        status="conflict",
                        evidence=spans,
                        rule_ids=result_rules,
                    )
                )
                result.next_checks.append(f"核对 {target_label} 字段 {fname} 的多条冲突读回记录。")
                continue

            rb_val = rb_view.value if rb_view is not None else None
            rb_unit = rb_view.unit if rb_view is not None else None
            rb_spans = list(rb_view.evidence) if rb_view is not None else []
            a_val, a_unit, a_spans, a_time = ast_actual.get(fname, (None, None, [], None))

            # Determine expectation value & verified expectation origin (T2-03 discipline!)
            if fname in ast_expected:
                e_val, e_unit, e_spans, e_time = ast_expected[fname]
                exp_origin_text = _find_verified_expectation_origin(
                    fname, e_val, req_id, sel_recs, ast_recs, nov_recs, verified
                )
                expectation_from_assertion = True
            elif fname in sel_exp_origin:
                e_val, e_unit, e_spans = sel_exp_origin[fname]
                e_time = sel_recs[0].event.event_time
                exp_origin_text = _find_verified_expectation_origin(
                    fname, e_val, req_id, sel_recs, ast_recs, nov_recs, verified
                )
                expectation_from_assertion = False
            elif fname in rule_derived:
                e_val, e_unit = rule_derived[fname]
                e_spans = src_fields[fname][2] if fname in src_fields else list(req_rec.event.evidence)
                e_time = None
                exp_origin_text = _describe_contract_derivation_origin(
                    fname, nov_recs, req_id=req_id, receiver=receiver
                )
                expectation_from_assertion = False
            else:
                e_val, e_unit, e_spans, e_time = None, None, [], None
                exp_origin_text = None
                expectation_from_assertion = False

            merged_spans = list(dict.fromkeys([*rb_spans, *e_spans, *a_spans]))[:16]
            if not merged_spans:
                merged_spans = list(merged_rb.evidence)[:16]

            # 3e-0: Unresolved target assertion field when readback field was rejected or omitted (T2-01!)
            # NEVER silently drop a target assertion field and return empty COMPLETE!
            if rb_val is None and has_ast:
                field_zh = _FIELD_LABELS_ZH.get(fname, fname)
                t_str = a_time or e_time or ""
                time_prefix = f"{t_str} " if t_str else ""
                if fname in merged_rb.rejected_fields:
                    rej_reason = merged_rb.rejected_fields[fname]
                    first_vis = f"{time_prefix}仅见于测试断言（读回候选值未通过核验：{rej_reason}）"
                    gap_detail = (
                        f"{target_label} 字段 {fname}（{field_zh}）候选值未通过核验（{rej_reason}），"
                        "目标腿字段读回未获核实，不可将未核实候选或断言实测充当独立读回。"
                    )
                    gap_reason = "READBACK_FIELD_REJECTED"
                else:
                    first_vis = f"{time_prefix}仅见于测试断言（目标腿字段读回未获核实）"
                    gap_detail = (
                        f"{target_label} 字段 {fname}（{field_zh}）读回未获核实"
                        "（仅表明未能从已核验读回中提取该字段，不代表原始日志缺失），已保留断言记录。"
                    )
                    gap_reason = "READBACK_FIELD_UNVERIFIED"

                next_chk = f"对照独立结果查询日志核实 {target_label} 的 {fname}（{field_zh}）字段原始读回值。"
                gap_spans = list(dict.fromkeys([*e_spans, *a_spans, *merged_rb.evidence]))[:16]
                result.rule_ids_applied.extend(expect_rules)
                result.discrepancies.append(
                    Discrepancy(
                        discrepancy_id=next_disc_id(),
                        target_object=target_label,
                        field=fname,
                        expected_value=e_val,
                        expected_origin=exp_origin_text,
                        readback_value=None,
                        assertion_actual=a_val,
                        unit=a_unit or e_unit,
                        difference=None,
                        first_visible_at=first_vis,
                        status="assertion_only",
                        evidence=merged_spans,
                        rule_ids=expect_rules,
                    )
                )
                result.gaps.append(
                    GapItem(
                        gap_id=next_gap_id(),
                        kind="unverified_readback_field",
                        target=target_label,
                        detail=gap_detail,
                        reason=gap_reason,
                        next_check=next_chk,
                        evidence=gap_spans,
                        rule_ids=expect_rules,
                    )
                )
                if result.first_visible_discrepancy is None:
                    result.first_visible_discrepancy = first_vis
                result.next_checks.append(next_chk)
                result.limitations.append("unverified_readback_field")
                continue

            # 3e-1: Independent readback vs Assertion actual CONFLICT (`assertion_only_change` probe!)
            if rb_val is not None and a_val is not None:
                if fname in NUMERIC_FIELDS and not units_compatible(rb_unit, a_unit):
                    result.discrepancies.append(
                        Discrepancy(
                            discrepancy_id=next_disc_id(),
                            target_object=target_label,
                            field=fname,
                            expected_value=e_val,
                            expected_origin=exp_origin_text,
                            readback_value=rb_val,
                            assertion_actual=a_val,
                            unit=f"{rb_unit} vs {a_unit}",
                            difference=None,
                            first_visible_at="读回与断言单位不兼容，停止计算",
                            status="incompatible_unit",
                            evidence=merged_spans,
                            rule_ids=result_rules,
                        )
                    )
                    result.next_checks.append(
                        f"核对 {target_label} 字段 {fname} 的计量单位或币种口径（{rb_unit} 与 {a_unit} 不兼容）。"
                    )
                    result.limitations.append("incompatible_unit")
                    continue
                if not _values_equal(fname, rb_val, a_val):
                    rb_t = rb.event.event_time or ""
                    a_t = a_time or ""
                    first_vis = f"{a_t} 断言实际值（{a_val}）与 {rb_t} 独立查询读回（{rb_val}）冲突".strip()
                    conflict_rules = sorted(set(result_rules + expect_rules))
                    result.rule_ids_applied.extend(conflict_rules)
                    result.discrepancies.append(
                        Discrepancy(
                            discrepancy_id=next_disc_id(),
                            target_object=target_label,
                            field=fname,
                            expected_value=e_val,
                            expected_origin=exp_origin_text,
                            readback_value=rb_val,
                            assertion_actual=a_val,
                            unit=rb_unit or a_unit,
                            difference=None,
                            first_visible_at=first_vis,
                            status="conflict",
                            evidence=merged_spans,
                            rule_ids=conflict_rules,
                        )
                    )
                    result.extra_conflicts.append(
                        VerifiedFact(
                            fact_id=next_conflict_id(),
                            kind="conflict",
                            subject=target_label,
                            role="conflict",
                            value=f"readback {rb_val} vs assertion {a_val}",
                            unit=rb_unit or a_unit,
                            phase=a_t or rb_t or None,
                            event_time=a_t or rb_t or None,
                            business_date=rb.event.business_date,
                            revision=rb.event.revision,
                            status="conflict",
                            reason="VALUE_CONFLICT",
                            evidence=merged_spans,
                            origin="derived",
                            details={"field": fname, "readback": rb_val, "assertion_actual": a_val},
                        )
                    )
                    if result.first_visible_discrepancy is None:
                        result.first_visible_discrepancy = first_vis
                    result.next_checks.append(
                        f"核对 {target_label} 字段 {fname}：独立查询读回为 {rb_val}，而断言记录为 {a_val}，需确认断言是否读错了来源或快照。"
                    )
                    continue

            if rb_val is None or e_val is None:
                continue

            # 3e-2: Unit / Currency Compatibility Check (STOP arithmetic if incompatible!)
            if fname in NUMERIC_FIELDS and not units_compatible(rb_unit, e_unit):
                result.discrepancies.append(
                    Discrepancy(
                        discrepancy_id=next_disc_id(),
                        target_object=target_label,
                        field=fname,
                        expected_value=e_val,
                        expected_origin=exp_origin_text,
                        readback_value=rb_val,
                        assertion_actual=a_val,
                        unit=f"{e_unit} vs {rb_unit}",
                        difference=None,
                        first_visible_at="单位/币种口径不兼容，停止差值计算",
                        status="incompatible_unit",
                        evidence=merged_spans,
                        rule_ids=result_rules,
                    )
                )
                result.next_checks.append(
                    f"核对 {target_label} 字段 {fname} 的计量单位或币种口径（{e_unit} 与 {rb_unit} 不兼容）。"
                )
                result.limitations.append("incompatible_unit")
                continue

            # 3e-3: Exact Comparison & Decimal Arithmetic
            diff_str: str | None = None
            if fname in NUMERIC_FIELDS:
                d_rb, d_exp = parse_decimal(rb_val), parse_decimal(e_val)
                if d_rb is not None and d_exp is not None:
                    diff_str = _format_signed_decimal(d_rb - d_exp)

            if _values_equal(fname, rb_val, e_val):
                if has_ast:
                    result.discrepancies.append(
                        Discrepancy(
                            discrepancy_id=next_disc_id(),
                            target_object=target_label,
                            field=fname,
                            expected_value=e_val,
                            expected_origin=exp_origin_text,
                            readback_value=rb_val,
                            assertion_actual=a_val,
                            unit=rb_unit or e_unit,
                            difference=diff_str,
                            status="match",
                            evidence=merged_spans,
                            rule_ids=result_rules,
                        )
                    )
                continue

            # Values differ! Distinguish WRONG TEST EXPECTATION vs GENUINE RESULT MISMATCH!
            rule_val_pair = rule_derived.get(fname)
            if (
                rule_val_pair is not None
                and (fname not in NUMERIC_FIELDS or units_compatible(rb_unit, rule_val_pair[1]))
                and _values_equal(fname, rb_val, rule_val_pair[0])
                and not _values_equal(fname, e_val, rule_val_pair[0])
            ):
                # Independent readback AND applicable in-scope contract AGREE, while test expectation disagrees!
                applied = sorted(set(result_rules + expect_rules))
                result.rule_ids_applied.extend(applied)
                origin_conflict = (
                    f"测试预期 {e_val} 与原腿/适用合同推导（{rule_val_pair[0]}）不一致"
                    + (f"（{exp_origin_text}）" if exp_origin_text else "")
                )
                t_label = f"{a_time or rb.event.event_time or ''} 测试预期与独立读回/适用合同不一致".strip()
                result.discrepancies.append(
                    Discrepancy(
                        discrepancy_id=next_disc_id(),
                        target_object=target_label,
                        field=fname,
                        expected_value=e_val,
                        expected_origin=origin_conflict,
                        readback_value=rb_val,
                        assertion_actual=a_val,
                        unit=rb_unit or e_unit,
                        difference=diff_str,
                        first_visible_at=t_label,
                        status="expectation_mismatch",
                        evidence=merged_spans,
                        rule_ids=applied,
                    )
                )
                if result.first_visible_discrepancy is None:
                    result.first_visible_discrepancy = t_label
                result.next_checks.append(
                    f"核对 {target_label} 字段 {fname} 的测试预期构造来源与合同适用性（独立读回 {rb_val} 与原腿/适用合同一致，测试预期 {e_val} 不符，不能直接归因系统缺陷）。"
                )
                continue

            # Genuine field discrepancy (first visible in independent result readback!)
            result.rule_ids_applied.extend(result_rules)
            rb_time = rb.event.event_time
            first_vis = f"{rb_time} 独立结果查询" if rb_time else "独立结果查询"
            result.discrepancies.append(
                Discrepancy(
                    discrepancy_id=next_disc_id(),
                    target_object=target_label,
                    field=fname,
                    expected_value=e_val,
                    expected_origin=exp_origin_text,
                    readback_value=rb_val,
                    assertion_actual=a_val,
                    unit=rb_unit or e_unit,
                    difference=diff_str,
                    first_visible_at=first_vis,
                    status="mismatch",
                    evidence=merged_spans,
                    rule_ids=result_rules,
                )
            )
            if result.first_visible_discrepancy is None:
                result.first_visible_discrepancy = f"差异首次见于 {first_vis}（无法确认变化发生在哪一步）"

            # T2-03: When an applicable in-scope whole-leg contract derives a DIFFERENT source-leg
            # reference than the test expectation (e.g. source 6, test expected 8, readback 7),
            # separately note the contract-derived comparison (+1 vs source 6) WITHOUT claiming
            # the test expectation came from the source leg!
            contract_note = ""
            if (
                expectation_from_assertion
                and rule_val_pair is not None
                and (fname not in NUMERIC_FIELDS or units_compatible(rb_unit, rule_val_pair[1]))
                and not _values_equal(fname, rb_val, rule_val_pair[0])
                and not _values_equal(fname, e_val, rule_val_pair[0])
            ):
                contract_diff: str | None = None
                if fname in NUMERIC_FIELDS:
                    d_rb_c, d_rule_c = parse_decimal(rb_val), parse_decimal(rule_val_pair[0])
                    if d_rb_c is not None and d_rule_c is not None:
                        contract_diff = _format_signed_decimal(d_rb_c - d_rule_c)
                src_spans = src_fields[fname][2] if fname in src_fields else list(req_rec.event.evidence)
                c_spans = list(dict.fromkeys([*rb_spans, *src_spans]))[:16]
                diff_phrase = f"相差 {contract_diff}" if contract_diff else f"读回 {rb_val}"
                verified.facts.append(
                    VerifiedFact(
                        fact_id=next_derived_fact_id(),
                        kind="readback",
                        subject=target_label.split(" rev ")[0],
                        role="rule_derived",
                        value=f"按适用整腿合同相对原腿（{rule_val_pair[0]}）{diff_phrase}",
                        unit=None,
                        phase=rb_time or (f"rev {rb.event.revision}" if rb.event.revision else None),
                        event_time=rb_time,
                        observed_at=rb.event.observed_at,
                        business_date=rb.event.business_date,
                        expiry_date=rb.event.expiry_date,
                        revision=rb.event.revision,
                        status="accepted",
                        reason="CONTRACT_COMPARISON",
                        evidence=c_spans,
                        rule_ids=result_rules,
                        origin="derived",
                        details={
                            "field": fname,
                            "contract_expected": rule_val_pair[0],
                            **({"contract_difference": contract_diff} if contract_diff else {}),
                            "request_id": req_id,
                        },
                    )
                )
                contract_note = f"；另按适用整腿合同相对原腿 {rule_val_pair[0]} {diff_phrase}"

            result.next_checks.append(
                f"核对 {req_id} 对应的交易修订记录与测试预期来源（{target_label} 字段 {fname} 读回 {rb_val}，预期 {e_val}"
                + (f"，相差 {diff_str}" if diff_str else "")
                + contract_note
                + "）。"
            )


def _run_ccd_checks(
    verified: VerificationOutcome,
    pack_rules: Any,
    result: DomainCheckResult,
    *,
    scope_authorized: bool = True,
) -> None:
    """Execute CCD batch readiness checks (D05: SUSPENDED/CANCELLED, merged rows, same-second rounds).

    Strictly isolates CCD from Give-Up domain rules (``operation='ccd'``).
    """
    batch_stats = [r for r in verified.events.values() if r.event.kind == "batch_status"]
    batch_blks = [r for r in verified.events.values() if r.event.kind == "batch_blockers"]
    ccd_asserts = [
        r for r in verified.events.values() if r.event.kind == "assertion" and r.event.object_ids.get("target")
    ]
    if not (batch_stats or batch_blks or ccd_asserts):
        return

    accepted_links = [lk for lk in verified.links if lk.status == "accepted"]

    # Resolve CCD rules strictly with operation="ccd" (Give-Up pack yields [])
    ccd_targets = {
        rec.event.object_ids.get("target", "").upper()
        for rec in [*batch_stats, *batch_blks, *ccd_asserts]
        if rec.event.object_ids.get("target")
    }
    ccd_codes = frozenset(c for t in ccd_targets if (c := extract_product_code(t)))
    ccd_scope = TargetProductScope(ccd_codes, frozenset(ccd_targets))
    ccd_scoped, ccd_in_scope = (
        _select_target_pack(pack_rules, ccd_scope, operation="ccd")
        if scope_authorized
        else (None, False)
    )
    ccd_status_rules = _select_rule_ids(ccd_scoped, "ccd_status") if ccd_in_scope else []
    ccd_blk_rules = _select_rule_ids(ccd_scoped, "ccd_blockers") if ccd_in_scope else []

    _annotate_event_facts(verified, {r.event_id for r in batch_stats}, ccd_status_rules, result)
    _annotate_event_facts(verified, {r.event_id for r in batch_blks}, ccd_blk_rules, result)

    # Map (cycle, target, check_number) -> observed status events & linked blockers
    obs_by_key: dict[tuple[str, str, int | None], list[VerifiedEventRecord]] = {}
    for rec in batch_stats:
        key = (rec.event.object_ids.get("cycle", ""), rec.event.object_ids.get("target", ""), rec.event.check_number)
        obs_by_key.setdefault(key, []).append(rec)

    gap_idx = len(result.gaps)
    disc_idx = len(result.discrepancies)
    conf_idx = len(result.extra_conflicts)

    # 1. Check WAITING checks for bound blockers & EMPTY_WHILE_WAITING conflict
    for (cycle, target, chk), recs in obs_by_key.items():
        if not target or chk is None:
            continue
        statuses = {
            _event_field_map(r).get("status", ("", None, []))[0]
            for r in recs
        }
        statuses.discard("")
        if len(statuses) > 1:
            result.next_checks.append(f"核对 {target} 第 {chk} 轮检查冲突的状态记录（{' vs '.join(sorted(statuses))}）。")
            continue
        status = next(iter(statuses), "")
        rec_ids = {r.event_id for r in recs}
        bound_blks = [
            verified.events[lk.from_id]
            for lk in accepted_links
            if lk.relation == "blocker_for_check" and lk.to_id in rec_ids and lk.from_id in verified.events
        ]
        blk_values = [
            fact.value
            for b in bound_blks
            for fact in b.trusted_field_facts().get("blocker", [])
        ]
        if status == "WAITING":
            if not bound_blks:
                gap_idx += 1
                result.rule_ids_applied.extend(ccd_blk_rules)
                result.gaps.append(
                    GapItem(
                        gap_id=f"gap:{gap_idx}",
                        kind="blockers",
                        target=f"{target} check #{chk}",
                        detail=f"{target} 第 {chk} 轮检查处于 WAITING，但缺少同轮次的 blockers 明细。",
                        reason="BLOCKERS_UNKNOWN",
                        next_check=f"核对 {cycle or 'CCD'} {target} 第 {chk} 轮检查对应的 blockers 列表。",
                        evidence=list(recs[0].event.evidence)[:16],
                        rule_ids=ccd_blk_rules,
                    )
                )
                result.next_checks.append(f"核对 {target} check #{chk} blockers 明细。")
            elif blk_values == ["none"]:
                conf_idx += 1
                spans = list(dict.fromkeys([*recs[0].event.evidence, *bound_blks[0].event.evidence]))[:16]
                result.extra_conflicts.append(
                    VerifiedFact(
                        fact_id=f"domain_conflict:{conf_idx}",
                        kind="conflict",
                        subject=target,
                        role="conflict",
                        value="EMPTY_WHILE_WAITING",
                        phase=f"check #{chk}",
                        check_number=chk,
                        business_date=recs[0].event.business_date,
                        status="conflict",
                        reason="EMPTY_WHILE_WAITING",
                        evidence=spans,
                        origin="derived",
                        details={"field": "blockers", "cycle": cycle},
                    )
                )
                result.next_checks.append(f"核对 {target} 第 {chk} 轮检查：状态为 WAITING 但 blockers 返回 none，存在冲突。")

    # 2. Check CCD assertions (including SUSPENDED, CANCELLED, FAILED, CHECKING_FAILED, WAITING, etc.)
    for ast in ccd_asserts:
        cycle = ast.event.object_ids.get("cycle", "")
        target = ast.event.object_ids.get("target", "")
        chk = ast.event.check_number
        exp_map = _event_field_map(ast, role_filter={"expected"})
        act_map = _event_field_map(ast, role_filter={"actual"})
        e_val = exp_map.get("status", (None, None, []))[0]
        a_val = act_map.get("status", (None, None, []))[0]
        if not e_val and not a_val:
            continue

        matching_obs = obs_by_key.get((cycle, target, chk), [])
        obs_val = None
        obs_spans: list[SpanRef] = []
        obs_time = None
        if matching_obs:
            obs_val = _event_field_map(matching_obs[0]).get("status", (None, None, []))[0]
            obs_spans = list(matching_obs[0].event.evidence)
            obs_time = matching_obs[0].event.event_time

        label = f"{target} check #{chk}" if chk is not None else target
        spans = list(dict.fromkeys([*obs_spans, *ast.event.evidence]))[:16]
        if obs_val and a_val and obs_val != a_val:
            status = "conflict"
            first_vis = f"{ast.event.event_time or ''} 断言实际状态（{a_val}）与独立观察（{obs_val}）冲突".strip()
        elif obs_val and e_val and obs_val != e_val:
            status = "mismatch"
            first_vis = f"{obs_time or ast.event.event_time or ''} 观察状态 {obs_val} 与预期 {e_val} 不符".strip()
        elif not obs_val and e_val and a_val and e_val != a_val:
            status = "assertion_only"
            first_vis = f"{ast.event.event_time or ''} 仅见于断言（预期 {e_val}，实测 {a_val}）".strip()
        else:
            status = "match"
            first_vis = None

        disc_idx += 1
        result.rule_ids_applied.extend(ccd_status_rules)
        result.discrepancies.append(
            Discrepancy(
                discrepancy_id=f"disc:{disc_idx}",
                target_object=label,
                field="status",
                expected_value=e_val,
                readback_value=obs_val,
                assertion_actual=a_val,
                first_visible_at=first_vis,
                status=status,
                evidence=spans,
                rule_ids=ccd_status_rules,
            )
        )
        if first_vis and status != "match" and result.first_visible_discrepancy is None:
            result.first_visible_discrepancy = first_vis
        if status != "match":
            result.next_checks.append(f"核对 {label} 状态（预期 {e_val}，实测 {a_val or obs_val}）及上游依赖检查记录。")

    # Record CCD object chain
    if not result.object_chain:
        parts = []
        for (cycle, target, chk), recs in obs_by_key.items():
            st = _event_field_map(recs[0]).get("status", ("", None, []))[0]
            parts.append(f"{cycle + ' ' if cycle else ''}{target}" + (f" #{chk}" if chk else "") + f"={st}")
        if parts:
            result.object_chain.append(" | ".join(parts[:6]))


def run_domain_checks(
    context: InvestigationContext,
    verified: VerificationOutcome,
    *,
    pack_rules: Any = None,
    pack_digest: str | None = None,
    pack_version: str | None = None,
    scope_authorized: bool = True,
) -> DomainCheckResult:
    """Run all applicable Give-Up and CCD executable domain checks on verified observations."""
    del pack_version
    target_summary = f"调查目标：{context.scenario[:240]}"
    result = DomainCheckResult(target_summary=target_summary)

    effective_authorized = bool(scope_authorized) and context.coverage not in UNREADABLE_COVERAGES
    _run_give_up_checks(
        context,
        verified,
        pack_rules,
        pack_digest,
        result,
        scope_authorized=effective_authorized,
    )
    _run_ccd_checks(
        verified,
        pack_rules,
        result,
        scope_authorized=effective_authorized,
    )

    # Deduplicate next_checks, limitations, and rule_ids_applied
    result.next_checks = list(dict.fromkeys(result.next_checks))
    result.limitations = list(dict.fromkeys(result.limitations))
    result.rule_ids_applied = sorted(set(result.rule_ids_applied))

    # Determine overall outcome cleanly
    all_conflicts = list(verified.conflicts) + list(result.extra_conflicts)
    if context.coverage == "denied":
        result.outcome = "DENIED"
    elif context.coverage in ("changed", "invalid"):
        result.outcome = "INVALID"
        code = "source_changed" if context.coverage == "changed" else "invalid_coverage"
        if code not in result.limitations:
            result.limitations.append(code)
    elif context.coverage in ("partial", "empty", "timeout", "unavailable"):
        result.outcome = "PARTIAL" if context.coverage == "partial" else "EVIDENCE_GAP"
    elif all_conflicts or any(d.status == "conflict" for d in result.discrepancies):
        result.outcome = "CONFLICT"
    elif result.gaps or any(
        d.status in ("assertion_only", "ambiguous_target", "missing_result")
        for d in result.discrepancies
    ):
        result.outcome = "EVIDENCE_GAP"
    else:
        result.outcome = "COMPLETE"

    return result
