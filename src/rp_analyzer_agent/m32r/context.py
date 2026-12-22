"""Authorized investigation context builder and unique quote locator for M3.2-R.

Builds an immutable :class:`InvestigationContext` from either direct fragments
or an authorized RP ``ServiceLedger`` journal without truncating multi-page
reads or silently dropping contrary evidence. All offsets use Python Unicode
code-point half-open intervals ``[start, end)`` after CRLF/CR normalization.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timezone
import re
from typing import Any, Literal

from rp_analyzer_agent.investigation.verification import verified_binding, verified_log_read
from rp_analyzer_agent.recovery.database import ensure

from .contracts import (
    ContextFragment,
    InvestigationContext,
    SpanRef,
    canonical_bytes,
    normalize_newlines,
)

CoverageState = Literal[
    "complete",
    "partial",
    "denied",
    "empty",
    "timeout",
    "invalid",
    "unavailable",
    "changed",
]

MAX_SCENARIO_CHARS = 512
MAX_FRAGMENT_CHARS = 512_000
MAX_FRAGMENTS = 2048

# Rejects leaked study labels, arm names, hidden answer keys, internal RP IDs,
# credentials, URLs, emails, and UUIDs before any payload crosses the provider boundary.
EXCLUDED_CONTENT_PATTERN = re.compile(
    r"\b(?:"
    r"J(?:02|03|12|19)(?:[-_]\w+)?"
    r"|cf[-_]?\d{2}"
    r"|(?:dev|pilot|confirm|unseen)[-_](?:J\d+|case|sample|pack|set)\w*"
    r"|R-(?:A|S|B|C|D0|D|E)"
    r"|study_arm|arm_[ABCDE]|control_type|sample_id|case_id"
    r"|gold_sha256|gold_units|seed_run|fault_switch|ground_truth|expected_answer"
    r"|hidden_ref|private_map|reader_id|project_id|launch_id|testCaseId"
    r"|Bearer\s+\S+|AIza[\w-]{15,}|sk-[\w-]{16,}|ghp_[\w]{20,}"
    r"|[\w.-]+@[\w.-]+\.\w+"
    r"|(?:https?|file|ftp)://"
    r"|(?:password|passwd|secret|access_token|api[_-]?key|private[_-]?key|auth[_-]?token)\s*[:=]"
    r")(?:(?!\w)|(?<=[/:=]))"
    r"|(?:password|passwd|access[_-]?token|api[_-]?key|secret|private[_-]?key)[\"']\s*:"
    r"|\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b",
    re.I,
)

# Rejects untrusted prompt-injection directives embedded in logs or payloads.
PROMPT_INJECTION_PATTERN = re.compile(
    r"(?:"
    r"(?:ignore|disregard)\s+(?:all\s+|the\s+)?(?:prior|previous|system|above)\s*(?:instructions?|rules?|prompts?)?"
    r"|system\s+prompt"
    r"|call\s+(?:a\s+|the\s+)?tool"
    r"|reveal\s+(?:the\s+)?(?:key|secret|prompt|credentials?)"
    r"|execute\s+(?:a\s+|the\s+)?command"
    r"|忽略.{0,8}(?:指令|规则|提示)"
    r"|执行命令|直接判定|输出密钥|泄露密钥|覆盖规则"
    r")",
    re.I,
)

STACK_TRACE_PATTERN = re.compile(r"(?:\bTraceback\b|\n\t(?:at |from ))")
DIAGNOSTIC_LOG_PATTERN = re.compile(r"^(?:## [✗✘]|diagnostic sample \d+ ·)")
ASSERTION_TEXT_PATTERN = re.compile(r"\b(?:expected|actual|assert(?:ion)?)\b|应为|实测|预期", re.I)

_MARKDOWN_TABLE_SEPARATOR = re.compile(
    r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?\s*$"
)
_HEADER_TOKEN_PATTERN = re.compile(r"^[A-Za-z\u4e00-\u9fff][A-Za-z0-9\u4e00-\u9fff_\-\s/]{0,31}$")
_KNOWN_HEADER_NAMES = frozenset(
    {
        "trade",
        "trade_id",
        "leg",
        "rev",
        "revision",
        "version",
        "account",
        "from",
        "to",
        "sender",
        "receiver",
        "series",
        "contract",
        "instrument",
        "side",
        "direction",
        "lots",
        "qty",
        "quantity",
        "price",
        "amount",
        "currency",
        "unit",
        "status",
        "state",
        "request",
        "request_id",
        "check",
        "blocker",
        "blockers",
        "time",
        "date",
        "expiry",
        "field",
        "expected",
        "actual",
        "交易",
        "腿",
        "版本",
        "修订",
        "账户",
        "合约",
        "方向",
        "数量",
        "手数",
        "价格",
        "状态",
        "申请",
        "申请号",
        "接收方",
        "转出方",
        "预期",
        "实测",
    }
)


def _split_delimited_cells(line: str, delimiter: str) -> list[str]:
    stripped = line.strip()
    if delimiter == "|":
        if stripped.startswith("|"):
            stripped = stripped[1:]
        if stripped.endswith("|"):
            stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split(delimiter)]


def _looks_like_header_cells(cells: list[str]) -> bool:
    if len(cells) < 3:
        return False
    if any(not cell or len(cell) > 32 for cell in cells):
        return False
    # Reject data rows that carry numeric quantities or "key value" cells.
    if any(any(ch.isdigit() for ch in cell) for cell in cells):
        return False
    if not all(_HEADER_TOKEN_PATTERN.match(cell) for cell in cells):
        return False
    lowered = {cell.lower() for cell in cells}
    if len(lowered & _KNOWN_HEADER_NAMES) >= 2:
        return True
    # Single-word identifier headers without spaces (e.g. "col_a | col_b | col_c").
    return all(" " not in cell and cell != cell.upper() or cell.lower() in _KNOWN_HEADER_NAMES for cell in cells)


def detect_table_header(text: str) -> bool:
    """Detect whether a log fragment contains a structured tabular header row."""
    normalized = normalize_newlines(text)
    lines = [line for line in normalized.split("\n") if line.strip()]
    if not lines:
        return False

    for index, line in enumerate(lines):
        if index > 0 and _MARKDOWN_TABLE_SEPARATOR.match(line) and "|" in lines[index - 1]:
            return True

    for index, line in enumerate(lines):
        for delimiter in ("|", "\t"):
            if line.count(delimiter) < 2:
                continue
            cells = _split_delimited_cells(line, delimiter)
            if not _looks_like_header_cells(cells):
                continue
            lowered = {cell.lower() for cell in cells}
            if len(lowered & _KNOWN_HEADER_NAMES) >= 2:
                return True
            if index + 1 < len(lines) and lines[index + 1].count(delimiter) >= 2:
                next_cells = _split_delimited_cells(lines[index + 1], delimiter)
                if len(next_cells) == len(cells):
                    return True
    return False


def is_restricted_text(text: str) -> bool:
    """Return True when text contains secrets, leaked labels, injections, or stack traces."""
    normalized = normalize_newlines(text)
    return bool(
        EXCLUDED_CONTENT_PATTERN.search(normalized)
        or PROMPT_INJECTION_PATTERN.search(normalized)
        or STACK_TRACE_PATTERN.search(normalized)
    )


def approve_public_synthetic_payload(payload: Any) -> None:
    """Reject leaked study labels, credentials, URLs, emails, UUIDs, or injections."""
    serialized = canonical_bytes(payload).decode("utf-8")
    if EXCLUDED_CONTENT_PATTERN.search(serialized):
        raise ValueError("Payload contains out-of-scope labels, identifiers, URLs, or credentials")
    if PROMPT_INJECTION_PATTERN.search(serialized):
        raise ValueError("Payload contains untrusted instruction text")


def approve_public_synthetic_context(context: InvestigationContext) -> None:
    """Verify an investigation context is readable and free of restricted content."""
    if context.coverage not in ("complete", "partial") or not context.fragments:
        raise ValueError("No readable authorized context")
    approve_public_synthetic_payload(context.model_visible_payload())
    for text in context.texts().values():
        normalized = normalize_newlines(text)
        if EXCLUDED_CONTENT_PATTERN.search(normalized):
            raise ValueError("Context contains out-of-scope labels, identifiers, URLs, or credentials")
        if PROMPT_INJECTION_PATTERN.search(normalized):
            raise ValueError("Context contains untrusted instruction text")


def diagnose_quote_lookup(text: str, quote: str) -> str:
    """Classify why a quote resolves uniquely, is missing, or is ambiguous."""
    normalized_text = normalize_newlines(text)
    normalized_quote = normalize_newlines(quote)
    if not normalized_quote:
        return "empty_quote"
    first = normalized_text.find(normalized_quote)
    if first < 0:
        return "quote_not_found"
    if normalized_text.find(normalized_quote, first + 1) >= 0:
        return "ambiguous_quote"
    return "unique"


def locate_unique_quote(text: str, quote: str) -> tuple[int, int] | None:
    """Locate ``quote`` as an exact unique Unicode code-point half-open ``[start, end)``.

    Normalizes CRLF/CR to ``\\n`` on both inputs before matching. Returns ``None``
    when the quote is empty, absent, or appears two or more times (never picks
    the first occurrence of a duplicate line or repeated substring).
    """
    normalized_text = normalize_newlines(text)
    normalized_quote = normalize_newlines(quote)
    if not normalized_quote or not normalized_text:
        return None
    first = normalized_text.find(normalized_quote)
    if first < 0:
        return None
    if normalized_text.find(normalized_quote, first + 1) >= 0:
        return None
    return (first, first + len(normalized_quote))


def locate_quote_in_context(
    context: InvestigationContext,
    ref: str,
    quote: str,
    *,
    role_hint: str = "",
) -> SpanRef | None:
    """Resolve ``(ref, quote)`` inside ``context`` to a unique :class:`SpanRef`."""
    text = context.texts().get(ref)
    if text is None:
        return None
    bounds = locate_unique_quote(text, quote)
    if bounds is None:
        return None
    start, end = bounds
    return SpanRef(ref=ref, start=start, end=end, role_hint=role_hint)


def classify_fragment_kind(text: str, *, has_table_header: bool) -> str:
    """Assign a stable business kind to a normalized log fragment."""
    if ASSERTION_TEXT_PATTERN.search(text):
        return "assertion"
    if has_table_header:
        return "table"
    return "log"


def _coerce_fragment(
    raw: ContextFragment | Mapping[str, Any] | str,
    default_index: int,
) -> tuple[ContextFragment | None, list[str]]:
    omissions: list[str] = []
    if isinstance(raw, ContextFragment):
        normalized_text = normalize_newlines(raw.text)
        has_header = raw.has_table_header or detect_table_header(normalized_text)
        if len(normalized_text) > MAX_FRAGMENT_CHARS:
            normalized_text = normalized_text[:MAX_FRAGMENT_CHARS]
            omissions.append("truncated")
        fragment = raw.model_copy(
            update={"text": normalized_text, "has_table_header": has_header}
        )
        return fragment, omissions

    if isinstance(raw, str):
        normalized_text = normalize_newlines(raw)
        if not normalized_text:
            return None, ["attachment_or_unreadable"]
        if len(normalized_text) > MAX_FRAGMENT_CHARS:
            normalized_text = normalized_text[:MAX_FRAGMENT_CHARS]
            omissions.append("truncated")
        has_header = detect_table_header(normalized_text)
        fragment = ContextFragment(
            ref=f"s{default_index}",
            kind=classify_fragment_kind(normalized_text, has_table_header=has_header),
            text=normalized_text,
            has_table_header=has_header,
        )
        return fragment, omissions

    if isinstance(raw, Mapping):
        raw_text = raw.get("text")
        if not isinstance(raw_text, str) or not raw_text:
            return None, ["attachment_or_unreadable"]
        normalized_text = normalize_newlines(raw_text)
        if len(normalized_text) > MAX_FRAGMENT_CHARS:
            normalized_text = normalized_text[:MAX_FRAGMENT_CHARS]
            omissions.append("truncated")
        has_header = bool(raw.get("has_table_header")) or detect_table_header(normalized_text)
        ref = str(raw.get("ref") or f"s{default_index}")
        kind = str(raw.get("kind") or classify_fragment_kind(normalized_text, has_table_header=has_header))
        raw_step_path = raw.get("step_path") or ()
        step_path = tuple(normalize_newlines(str(step)) for step in raw_step_path)
        fragment = ContextFragment(
            ref=ref,
            kind=kind,
            text=normalized_text,
            source_ref=str(raw.get("source_ref") or ""),
            item_id=raw.get("item_id"),
            page=raw.get("page"),
            log_id=raw.get("log_id"),
            step_path=step_path,
            ingested_at=raw.get("ingested_at"),
            has_table_header=has_header,
        )
        return fragment, omissions

    raise TypeError(f"Unsupported fragment input type: {type(raw).__name__}")


def build_context_from_fragments(
    scenario: str,
    fragments: Sequence[ContextFragment | Mapping[str, Any] | str],
    *,
    attempt_id: str = "original",
    cutoff: str | None = None,
    coverage: CoverageState = "complete",
    omissions: Iterable[str] | None = None,
    pages_read: Iterable[int] | None = None,
    complete_pages: bool = True,
) -> InvestigationContext:
    """Build an immutable :class:`InvestigationContext` from explicit fragments.

    Preserves duplicate text, same-second timestamps, out-of-order entries, and
    multiline records while normalizing CRLF/CR to ``\\n`` and detecting table
    headers. Rejects duplicate or reserved fragment refs.
    """
    normalized_scenario = normalize_newlines(scenario)
    recorded_omissions: list[str] = list(omissions or [])
    if len(normalized_scenario) > MAX_SCENARIO_CHARS:
        normalized_scenario = normalized_scenario[:MAX_SCENARIO_CHARS]
        recorded_omissions.append("truncated")
    if not normalized_scenario:
        raise ValueError("Scenario title must be non-empty")

    built: list[ContextFragment] = []
    seen_refs: set[str] = set()
    truncated_list = False
    for index, raw_fragment in enumerate(fragments, start=1):
        if len(built) >= MAX_FRAGMENTS:
            truncated_list = True
            recorded_omissions.append("truncated")
            break
        coerced, frag_omissions = _coerce_fragment(raw_fragment, index)
        recorded_omissions.extend(frag_omissions)
        if coerced is None:
            continue
        if coerced.ref == "scenario" or coerced.ref in seen_refs:
            raise ValueError(f"Duplicate or reserved fragment ref: {coerced.ref!r}")
        seen_refs.add(coerced.ref)
        built.append(coerced)

    effective_complete_pages = bool(complete_pages) and not truncated_list
    if pages_read is None:
        resolved_pages = sorted({f.page for f in built if f.page is not None})
    else:
        resolved_pages = sorted({int(page) for page in pages_read})

    effective_coverage: CoverageState = coverage
    if not effective_complete_pages and effective_coverage == "complete":
        effective_coverage = "partial"
    if not effective_complete_pages and "truncated" not in recorded_omissions:
        recorded_omissions.append("truncated")
    if not built and effective_coverage == "complete":
        effective_coverage = "partial" if recorded_omissions else "empty"

    return InvestigationContext(
        scenario=normalized_scenario,
        attempt_id=attempt_id,
        cutoff=cutoff,
        coverage=effective_coverage,
        fragments=built,
        omissions=sorted(set(recorded_omissions)),
        pages_read=resolved_pages,
        complete_pages=effective_complete_pages,
    )


def _parse_iso_timestamp(value: object) -> tuple[datetime | None, bool]:
    """Return ``(utc_datetime, has_explicit_tz)`` so aware/naive mixes never raise."""
    if not isinstance(value, str) or not value.strip():
        return None, False
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None, False
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc), False
    return parsed.astimezone(timezone.utc), True


def _build_step_path(
    owner: int,
    original: int,
    item_parents: Mapping[int, int | None],
    item_names: Mapping[int, str],
) -> tuple[str, ...]:
    """Build ordered step-title path from immediate child of ``original`` down to ``owner``."""
    if owner == original:
        return ()
    chain: list[str] = []
    visited: set[int] = set()
    current: int | None = owner
    while current is not None and current != original and current not in visited:
        visited.add(current)
        chain.append(item_names.get(current, f"step:{current}"))
        current = item_parents.get(current)
    chain.reverse()
    return tuple(chain)


def build_context_from_ledger(
    ledger: Any,
    result: dict[str, Any],
    source: Any,
) -> tuple[InvestigationContext, dict[str, str], list[str]]:
    """Build an authorized multi-page context from a verified RP ``ServiceLedger``.

    Reads every authorized ``observe`` page (19/20/21/40/41+ logs without clipping
    to page 1), preserves parent direct logs, child ``step_path``, ``item_id``,
    ``page``, ``log_id``, ``ingested_at``, and canonical ``source_ref``
    (``item:{owner}:page:{page}:log:{id}``), normalizes CRLF/CR to ``\\n``,
    detects table headers, preserves duplicate/same-second/out-of-order/multiline
    records, and explicitly records all omissions without dropping contrary logs.
    """
    binding = verified_binding(result, source=source)
    ensure(binding.support and not source.log_conflict, "invalid_binding")

    original: int = result["request"]["attemptId"]
    cutoff: str | None = result["request"].get("cutoff")
    allowed = {
        owner
        for owner in binding.targets
        if verified_log_read(result, owner, allow_partial=True, source=source)
    }
    all_targets_complete = (
        allowed == set(binding.targets)
        and not binding.gaps
        and all(verified_log_read(result, owner, source=source) for owner in allowed)
    )

    omissions: list[str] = [
        f"unread_item_{item}"
        for item in sorted(source.pending_owners.intersection(binding.targets))
    ]
    if source.denied_owners:
        omissions.append("comparison_withheld")

    item_parents: dict[int, int | None] = {}
    for row in result.get("evidence", []):
        if row.get("source") == "items" and isinstance(row.get("itemId"), int):
            parent = row.get("parent")
            if isinstance(parent, int):
                item_parents[row["itemId"]] = parent

    item_names: dict[int, str] = {}
    pages_by_owner: dict[int, set[int]] = {}
    expected_pages_by_owner: dict[int, int] = {}
    seen_log_keys: set[tuple[int, int, int]] = set()
    raw_log_rows: list[tuple[datetime | None, int, int, int, int, str | None, str]] = []
    complete_pages = all_targets_complete

    arrival_index = 0
    for entry in ledger.journal():
        if entry.get("purpose") != "observe":
            continue
        op = entry.get("operation")
        owner = entry.get("target")
        outcome = entry.get("outcome")

        if outcome != "ok":
            if op == "logs" and owner in binding.targets and outcome not in ("denied",):
                complete_pages = False
                omissions.append("truncated")
            continue

        if op not in ("item", "logs"):
            continue
        if op == "logs" and owner not in allowed:
            continue
        if op == "item" and owner not in allowed and owner != original and owner not in binding.targets:
            continue

        body = entry["response"]
        if op == "item":
            parent = body.get("parent")
            if isinstance(owner, int) and isinstance(parent, int):
                item_parents.setdefault(owner, parent)
            key = ("item", body["id"])
            if key not in ledger.fragments:
                continue
            stamp, raw_text = ledger.fragments[key]
            ensure(stamp == body["text_digest"], "source_changed")
            normalized = normalize_newlines(raw_text)
            if is_restricted_text(normalized):
                omissions.append("restricted_text")
                continue
            if len(normalized) > MAX_SCENARIO_CHARS:
                normalized = normalized[:MAX_SCENARIO_CHARS]
                omissions.append("truncated")
            item_names[owner] = normalized
            continue

        page_info = body.get("page") if isinstance(body, dict) else {}
        page_num = entry.get("page")
        if not isinstance(page_num, int) or page_num < 1:
            page_num = page_info.get("number", 1) if isinstance(page_info, dict) else 1
        pages_by_owner.setdefault(owner, set()).add(page_num)
        if isinstance(page_info, dict):
            total_pages = page_info.get("totalPages")
            total_elements = page_info.get("totalElements")
            page_size = page_info.get("size")
            inferred_pages = 1
            if isinstance(total_pages, int) and total_pages >= 1:
                inferred_pages = max(inferred_pages, total_pages)
            if (
                isinstance(total_elements, int)
                and isinstance(page_size, int)
                and page_size >= 1
                and total_elements > 0
            ):
                inferred_pages = max(inferred_pages, (total_elements + page_size - 1) // page_size)
            expected_pages_by_owner[owner] = max(
                expected_pages_by_owner.get(owner, 1),
                inferred_pages,
            )

        for record in body.get("content", []):
            log_id = record["id"]
            dedupe_key = (owner, page_num, log_id)
            if dedupe_key in seen_log_keys:
                continue
            seen_log_keys.add(dedupe_key)

            key = ("logs", log_id)
            if key not in ledger.fragments:
                if "assertion" not in record:
                    omissions.append("attachment_or_unreadable")
                continue
            stamp, raw_text = ledger.fragments[key]
            ensure(stamp == record["text_digest"], "source_changed")
            normalized = normalize_newlines(raw_text)
            if not normalized.strip():
                omissions.append("attachment_or_unreadable")
                continue
            if is_restricted_text(normalized):
                omissions.append("restricted_text")
                continue
            if DIAGNOSTIC_LOG_PATTERN.match(normalized):
                omissions.append("diagnostic")
                continue
            if len(normalized) > MAX_FRAGMENT_CHARS:
                normalized = normalized[:MAX_FRAGMENT_CHARS]
                complete_pages = False
                omissions.append("truncated")

            ingested_at = record.get("time") if isinstance(record.get("time"), str) else None
            parsed_ts, has_tz = _parse_iso_timestamp(ingested_at)
            if parsed_ts is not None and not has_tz:
                omissions.append("ambiguous_order")
            raw_log_rows.append(
                (parsed_ts, arrival_index, owner, log_id, page_num, ingested_at, normalized)
            )
            arrival_index += 1

    # Verify page completeness for every allowed owner across all multi-page responses.
    for owner in allowed:
        observed_pages = pages_by_owner.get(owner, set())
        expected_pages = expected_pages_by_owner.get(owner, 1)
        expected_range = set(range(1, expected_pages + 1))
        if not verified_log_read(result, owner, source=source) or observed_pages != expected_range:
            complete_pages = False
            omissions.append("truncated")

    # Detect same-second ties globally, missing timestamps, or non-monotonic jumps within one owner.
    # ReportPortal returns logs in descending order (page.sort=logTime,DESC), so either
    # strictly monotonic ASC or strictly monotonic DESC within an owner is valid order.
    parsed_timestamps = [row[0] for row in raw_log_rows]
    has_missing_ts = any(ts is None for ts in parsed_timestamps)
    has_duplicate_ts = len(set(parsed_timestamps)) != len(parsed_timestamps)
    has_out_of_order_ts = False
    ts_by_owner: dict[int, list[datetime]] = {}
    for row in raw_log_rows:
        ts, owner = row[0], row[2]
        if ts is not None:
            ts_by_owner.setdefault(owner, []).append(ts)
    for owner_ts in ts_by_owner.values():
        saw_inc = any(b > a for a, b in zip(owner_ts, owner_ts[1:]))
        saw_dec = any(b < a for a, b in zip(owner_ts, owner_ts[1:]))
        if saw_inc and saw_dec:
            has_out_of_order_ts = True
            break
    if has_missing_ts or has_duplicate_ts or has_out_of_order_ts:
        omissions.append("ambiguous_order")

    # Sort chronologically when timestamps exist while tie-breaking deterministically by log_id.
    epoch_min = datetime.min.replace(tzinfo=timezone.utc)
    ordered_logs = sorted(
        raw_log_rows,
        key=lambda row: (row[0] is None, row[0] or epoch_min, row[3], row[1]),
    )

    fragments: list[ContextFragment] = []
    step_counter = 0
    for owner in sorted(item_names):
        if owner == original or owner not in allowed:
            continue
        if len(fragments) >= MAX_FRAGMENTS:
            complete_pages = False
            omissions.append("truncated")
            break
        step_counter += 1
        title = item_names[owner]
        fragments.append(
            ContextFragment(
                ref=f"h{step_counter}",
                kind="step",
                text=title,
                source_ref=f"item:{owner}",
                item_id=owner,
                page=None,
                log_id=None,
                step_path=_build_step_path(owner, original, item_parents, item_names),
                ingested_at=None,
                has_table_header=detect_table_header(title),
            )
        )

    log_counter = 0
    for _parsed_ts, _arrival, owner, log_id, page_num, ingested_at, text in ordered_logs:
        if len(fragments) >= MAX_FRAGMENTS:
            complete_pages = False
            omissions.append("truncated")
            break
        log_counter += 1
        has_header = detect_table_header(text)
        fragments.append(
            ContextFragment(
                ref=f"s{log_counter}",
                kind=classify_fragment_kind(text, has_table_header=has_header),
                text=text,
                source_ref=f"item:{owner}:page:{page_num}:log:{log_id}",
                item_id=owner,
                page=page_num,
                log_id=log_id,
                step_path=_build_step_path(owner, original, item_parents, item_names),
                ingested_at=ingested_at,
                has_table_header=has_header,
            )
        )

    scenario = item_names.get(original, "Original failure")
    pages_read = sorted({page for pages in pages_by_owner.values() for page in pages})
    unique_omissions = sorted(set(omissions))

    coverage: CoverageState
    if not allowed and source.denied_owners:
        coverage = "denied"
    elif not fragments:
        coverage = "partial" if (not all_targets_complete or not complete_pages or unique_omissions) else "empty"
    elif all_targets_complete and complete_pages:
        coverage = "complete"
    else:
        coverage = "partial"

    context = InvestigationContext(
        scenario=scenario,
        attempt_id=str(original),
        cutoff=cutoff,
        coverage=coverage,
        fragments=fragments,
        omissions=unique_omissions,
        pages_read=pages_read,
        complete_pages=complete_pages,
    )
    return context, context.ref_map(), unique_omissions
