"""Independent grounding, relationship, conflict, and explanation verifier for M3.2-R.

Verifies every proposed event, field observation, relationship edge, and
investigative hypothesis directly against authorized raw text spans. Has ZERO
dependency on ``simple.py`` or legacy ``understanding/baseline.py`` so novel
natural-language proposals and counterevidence from model arms (R-B/R-C/R-D)
are judged solely by text grounding, identity consistency, and business rules.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import re
from typing import Any

from .contracts import (
    ContextFragment,
    EvidenceGrade,
    ExplanationProposal,
    FieldObservation,
    HypothesisItem,
    InvestigationContext,
    InvestigationResult,
    LinkRelation,
    ProposalBundle,
    ProposedEvent,
    ProposedLink,
    SpanRef,
    VerifiedFact,
    VerifiedLink,
    normalize_newlines,
)

# ---------------------------------------------------------------------------
# Controlled synonym & unit compatibility tables
# ---------------------------------------------------------------------------

LOTS_UNITS = frozenset({"lot", "lots", "手", "张", "contract", "contracts", "份"})
POINTS_UNITS = frozenset({"point", "points", "pt", "pts", "点"})
CURRENCY_FAMILIES: dict[str, str] = {
    "usd": "currency:USD",
    "hkd": "currency:HKD",
    "cny": "currency:CNY",
    "rmb": "currency:CNY",
    "eur": "currency:EUR",
    "gbp": "currency:GBP",
    "jpy": "currency:JPY",
}

TERMINAL_STATUSES = frozenset({"ACCEPTED", "REJECTED", "EXPIRED"})
BATCH_STATUSES = frozenset(
    {
        "SCHEDULED",
        "WAITING",
        "CHECKING_FAILED",
        "PROCESSING",
        "SUSPENDED",
        "FAILED",
        "CANCELLED",
        "COMPLETED",
    }
)

_ZH_DIGITS: dict[str, int] = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "首": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
    "十": 10,
}
_EN_DIGITS: dict[str, int] = {
    "zero": 0,
    "one": 1,
    "first": 1,
    "two": 2,
    "second": 2,
    "three": 3,
    "third": 3,
    "four": 4,
    "fourth": 4,
    "five": 5,
    "fifth": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}

_OBJECT_ID_KEY_ALIASES: dict[str, str] = {
    "request": "request_id",
    "req": "request_id",
    "give_up_id": "request_id",
    "giveup_id": "request_id",
    "to": "receiver",
    "receiving_account": "receiver",
    "receiver_account": "receiver",
    "from": "sender",
    "sending_account": "sender",
    "sender_account": "sender",
    "trade_id": "trade",
    "leg_id": "leg",
    "source_revision": "source_rev",
}


def _normalize_event_object_ids(event: ProposedEvent) -> ProposedEvent:
    """Canonicalize common object_ids key aliases (e.g. 'request' -> 'request_id') without altering values."""
    normalized: dict[str, str] = {}
    changed = False
    for raw_k, val in event.object_ids.items():
        canon_k = _OBJECT_ID_KEY_ALIASES.get(raw_k.strip().lower(), raw_k.strip())
        if canon_k != raw_k:
            changed = True
        if canon_k not in normalized or not normalized[canon_k]:
            normalized[canon_k] = val
    if not changed:
        return event
    return event.model_copy(update={"object_ids": normalized})


_STATUS_ANCHORS: dict[str, tuple[str, ...]] = {
    "ACCEPTED": (
        "ACCEPTED",
        "ACCEPT",
        "已接受",
        "同意承接",
        "同意接手",
        "确认接手",
        "同意接收",
        "确认接受",
        "确认接收",
        "接收成功",
        "已同意",
        "批准",
        "approved",
        "confirmed acceptance",
        "confirmed take-up",
        "agreed to take up",
    ),
    "REJECTED": (
        "REJECTED",
        "REJECT",
        "已拒绝",
        "拒绝",
        "驳回",
        "declined",
        "refused",
    ),
    "PENDING": (
        "PENDING",
        "待处理",
        "处理中",
        "待确认",
        "已受理",
        "已登记",
        "accepted for processing",
        "request accepted",
        "registered",
        "submitted",
    ),
    "EXPIRED": (
        "EXPIRED",
        "已过期",
        "过期",
        "失效",
        "超期",
        "timed out",
    ),
}

_SIDE_ANCHORS: dict[str, tuple[str, ...]] = {
    "BUY": ("BUY", "买入", "LONG", "多头", "买方"),
    "SELL": ("SELL", "卖出", "SHORT", "空头", "卖方"),
}

_HEADER_COL_MAP: dict[str, str] = {
    "trade": "trade",
    "trade_id": "trade",
    "clearing_trade": "clearing_trade",
    "ct": "clearing_trade",
    "交易": "trade",
    "leg": "leg",
    "腿": "leg",
    "rev": "revision",
    "revision": "revision",
    "version": "revision",
    "版本": "revision",
    "修订": "revision",
    "account": "account",
    "acct": "account",
    "账户": "account",
    "series": "series",
    "contract": "series",
    "合约": "series",
    "side": "side",
    "direction": "side",
    "方向": "side",
    "lots": "lots",
    "qty": "lots",
    "quantity": "lots",
    "数量": "lots",
    "手数": "lots",
    "price": "price",
    "价格": "price",
    "status": "status",
    "状态": "status",
    "request": "request_id",
    "request_id": "request_id",
    "申请号": "request_id",
    "from": "sender",
    "sender": "sender",
    "转出方": "sender",
    "to": "receiver",
    "receiver": "receiver",
    "接收方": "receiver",
    "target": "target",
    "目标": "target",
    "check": "check_number",
    "round": "check_number",
    "轮次": "check_number",
    "time": "event_time",
    "event_time": "event_time",
    "observed_at": "observed_at",
    "时间": "event_time",
    "expected": "expected",
    "预期": "expected",
    "actual": "actual",
    "实测": "actual",
    "expiry": "expiry_date",
    "expiry_date": "expiry_date",
    "到期日": "expiry_date",
    "business_date": "business_date",
    "业务日": "business_date",
}

_PLAN_MARKER_RE = re.compile(
    r"(?:^\s*(?:plan\s*:|计划\s*[:：]|todo\s*:|下一步计划\s*[:：]|拟(?:转出|执行))|\b(?:will\s+check|should\s+verify|intended\s+to|if\s+accepted|suppose)\b)",
    re.I,
)
_NEGATION_DECISION_RE = re.compile(
    r"(?:尚未收到|未收到|未接受|并未接受|未同意|尚未确认|未确认|not\s+received|no\s+receipt|did\s+not\s+accept|never\s+accepted|without\s+confirmation)",
    re.I,
)
_EXPLICIT_RECEIVER_RE = re.compile(
    r'(?:(?:\breceiver|接收方)\s*(?:[:：=]\s*|\s+)|"receiver"\s*:\s*")([A-Za-z0-9_-]+)',
    re.I,
)
_EXPLICIT_FROM_TO_RE = re.compile(
    r"(?:\b([A-Za-z0-9_-]+)\s+to\s+([A-Za-z0-9_-]+)\b|由\s*([A-Za-z0-9_-]+)\s*(?:整腿)?转(?:给|至|到)\s*([A-Za-z0-9_-]+))",
    re.I,
)
_EXPLICIT_EXPIRY_DATE_RE = re.compile(
    r"(?:(?:合约)?到期日|expir(?:y(?:\s+date)?|ing|es)|maturity(?:\s+date)?)\s*[:：=]?\s*(\d{4}-\d{2}-\d{2})",
    re.I,
)
_EXPLICIT_BUSINESS_DATE_RE = re.compile(
    r"(?:业务日|business\s+date|trade\s+date|as\s+of)\s*[:：=]?\s*(\d{4}-\d{2}-\d{2})",
    re.I,
)
_EXP_ACT_EN_RE = re.compile(
    r"expected\s+([A-Za-z0-9_.+-]+)(?:\s*(lots?|手|张|points?|pts?|点|USD|HKD|CNY|RMB))?"
    r"\s*,?\s*actual\s+([A-Za-z0-9_.+-]+)(?:\s*(lots?|手|张|points?|pts?|点|USD|HKD|CNY|RMB))?",
    re.I,
)
_EXP_ACT_ZH_RE = re.compile(
    r"(?:应为|预期(?:为)?)\s*([A-Za-z0-9_.+-]+)\s*(lots?|手|张|points?|pts?|点|USD|HKD|CNY|RMB)?"
    r"\s*[，,;；]?\s*(?:实测|实际(?:为)?)\s*([A-Za-z0-9_.+-]+)\s*(lots?|手|张|points?|pts?|点|USD|HKD|CNY|RMB)?",
    re.I,
)
_ROOT_CAUSE_ASSERT_RE = re.compile(
    r"(?:"
    r"根因(?:是|为)|根本原因(?:是|为)|确定由.{0,24}(?:导致|引起|造成)|确认(?:由|是|为).{0,28}(?:导致|引起|造成|bug|缺陷|故障|篡改)|"
    r"确定是.{0,24}(?:bug|缺陷|故障|篡改)|一定是.{0,24}(?:bug|缺陷|故障)|肯定(?:是|由)|必然(?:是|由|导致)|"
    r"后台.{0,12}bug|后端.{0,12}bug|系统.{0,8}bug|系统缺陷导致|证实.{0,16}(?:代码错误|系统故障|后台故障)|"
    r"确认为系统故障|明确由.{0,24}(?:导致|造成)|已(?:经)?(?:确定|确认).{0,16}(?:根因|原因|故障|缺陷)|"
    r"\broot\s+cause\s+is\b|\bdefinitely\s+caused\s+by\b|\bconfirmed\s+(?:backend\s+bug|root\s+cause|system\s+bug|defect)\b|"
    r"\bproven\s+bug\b|\bcertainly\s+caused\s+by\b|\bconfirms?\s+(?:a\s+)?system\s+defect\b"
    r")",
    re.I,
)
_HEDGED_PREFIX_RE = re.compile(
    r"(?:无法确认|不能确认|不能确定|尚无法确认|尚未确认|未确认|不构成|并非|不是|"
    r"\bcannot\s+confirm\b|\bnot\s+proven\b|\bunable\s+to\s+confirm\b|\bnot\s+confirmed\b)",
    re.I,
)


def unit_family(unit: str | None) -> str | None:
    """Normalize unit into a compatibility family without coercing incompatible units."""
    if not unit:
        return None
    low = unit.strip().casefold()
    if low in LOTS_UNITS:
        return "lots"
    if low in POINTS_UNITS:
        return "points"
    if low in CURRENCY_FAMILIES:
        return CURRENCY_FAMILIES[low]
    return f"other:{low}"


def units_compatible(left: str | None, right: str | None) -> bool:
    if not left or not right:
        return True
    return unit_family(left) == unit_family(right)


def parse_decimal(raw: str | None) -> Decimal | None:
    if raw is None:
        return None
    try:
        val = Decimal(raw.strip())
        if val.is_nan() or val.is_infinite():
            return None
        return val
    except (InvalidOperation, ValueError):
        return None


def _token_in_text(token: str, text: str) -> bool:
    """ASCII-boundary-aware case-insensitive literal match (works cleanly with CJK neighbors)."""
    tok = token.strip()
    if not tok:
        return False
    escaped = re.escape(tok)
    prefix = r"(?<![A-Za-z0-9_])" if re.match(r"^[A-Za-z0-9_]", tok) else ""
    suffix = r"(?![A-Za-z0-9_])" if re.search(r"[A-Za-z0-9_]$", tok) else ""
    return re.search(prefix + escaped + suffix, text, re.I) is not None


def _numbers_in_text(text: str) -> set[Decimal]:
    found: set[Decimal] = set()
    for m in re.finditer(r"(?<![A-Za-z0-9_])([+-]?\d+(?:\.\d+)?)(?![A-Za-z0-9_])", text):
        if (d := parse_decimal(m.group(1))) is not None:
            found.add(d)
    # Chinese numerals directly paired with a unit/revision marker (e.g. 六手, 第两版/第二版)
    for m in re.finditer(r"([零〇一首二两三四五六七八九十])\s*(?:手|张|份|点|版|轮|行)", text):
        found.add(Decimal(_ZH_DIGITS[m.group(1)]))
    for m in re.finditer(r"第\s*([一二两三四五六七八九十])\s*(?:版|轮)", text):
        found.add(Decimal(_ZH_DIGITS[m.group(1)]))
    # English small number words directly paired with unit/revision
    for m in re.finditer(
        r"\b(zero|one|first|two|second|three|third|four|fourth|five|fifth|six|seven|eight|nine|ten)\b"
        r"\s+(?:lots?|contracts?|points?|pts?|version|revision|rev|round|rows?)",
        text,
        re.I,
    ):
        found.add(Decimal(_EN_DIGITS[m.group(1).casefold()]))
    return found


def _extract_table_row_map(spans: list[SpanRef], frag_texts: dict[str, str]) -> dict[str, str] | None:
    """If spans combine a pipe/tab header row and a data row, map canonical column -> cell value."""
    header_cols: list[str] | None = None
    header_delim: str | None = None
    row_cells: list[str] | None = None

    for sp in spans:
        snippet = frag_texts[sp.ref][sp.start : sp.end].strip()
        for line in snippet.splitlines():
            line = line.strip()
            if not line:
                continue
            if header_cols is None:
                for delim in ("|", "\t"):
                    if delim not in line:
                        continue
                    cells = [c.strip() for c in line.split(delim)]
                    if delim == "|" and cells and cells[0] == "":
                        cells = cells[1:]
                    if delim == "|" and cells and cells[-1] == "":
                        cells = cells[:-1]
                    if len(cells) < 3:
                        continue
                    mapped = [_HEADER_COL_MAP.get(c.casefold(), c.casefold()) for c in cells]
                    known = sum(1 for c in cells if c.casefold() in _HEADER_COL_MAP)
                    if known >= 3 and known / len(cells) >= 0.6:
                        header_cols = mapped
                        header_delim = delim
                        break
                if header_cols is not None:
                    continue
            if header_cols is not None and header_delim is not None and header_delim in line:
                cells = [c.strip() for c in line.split(header_delim)]
                if header_delim == "|" and cells and cells[0] == "":
                    cells = cells[1:]
                if header_delim == "|" and cells and cells[-1] == "":
                    cells = cells[:-1]
                if len(cells) == len(header_cols) and not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                    row_cells = cells
    if header_cols is not None and row_cells is not None:
        return dict(zip(header_cols, row_cells, strict=True))
    return None


def _parse_hhmmss(time_str: str | None) -> int | None:
    if not time_str:
        return None
    m = re.fullmatch(r"(\d{2}):(\d{2})(?::(\d{2}))?", time_str.strip())
    if not m:
        return None
    hh, mm, ss = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    if hh > 23 or mm > 59 or ss > 59:
        return None
    return hh * 3600 + mm * 60 + ss


def _normalize_field_value(name: str, value: str) -> str:
    val = value.strip()
    if name in ("lots", "quantity", "price", "amount", "row_count"):
        if (d := parse_decimal(val)) is not None:
            norm = d.normalize()
            s = format(norm, "f")
            return s if s != "-0" else "0"
    if name in ("status", "side"):
        return val.upper()
    return val


def _canonical_subject(ev: ProposedEvent) -> str:
    ids = ev.object_ids
    if ids.get("target"):
        return ids["target"]
    if ev.kind in ("request", "acknowledgement", "decision", "expiry") and ids.get("request_id"):
        return ids["request_id"]
    if ids.get("clearing_trade"):
        return ids["clearing_trade"]
    if ids.get("trade") and ids.get("leg"):
        if ":" in ids["leg"]:
            return ids["leg"]
        return f"{ids['trade']}/{ids['leg']}"
    if ids.get("leg"):
        return ids["leg"]
    if ids.get("request_id"):
        return ids["request_id"]
    if ids.get("trade"):
        return ids["trade"]
    if ids.get("account"):
        return ids["account"]
    return ev.event_id


def _canonical_field_name(name: str) -> str:
    low = name.strip().casefold()
    if low in ("quantity", "qty", "lots", "手数", "数量"):
        return "lots"
    if low in ("direction", "side", "方向"):
        return "side"
    if low in ("contract", "series", "合约"):
        return "series"
    if low in ("acct", "account", "账户"):
        return "account"
    return low


def _slot_key(
    subject: str,
    field_name: str,
    role: str,
    event_time: str | None,
    revision: str | None,
    check_number: int | None,
    event_kind: str,
) -> tuple[str, ...]:
    """Build canonical deduplication / conflict slot preserving time, revision, and check round."""
    # Map compatible observation roles into comparable buckets without merging expected vs actual vs readback
    if role in ("expected", "expected_origin"):
        role_bucket = role
    elif role == "actual":
        role_bucket = "actual"
    elif role == "readback":
        role_bucket = "readback"
    else:
        role_bucket = "observed"
    time_or_rev = revision or event_time or ""
    chk = str(check_number) if check_number is not None else ""
    kind_bucket = "terminal" if event_kind in ("decision", "expiry") else event_kind
    return (subject, kind_bucket, field_name, role_bucket, time_or_rev, chk)


@dataclass
class VerifiedEventRecord:
    event_id: str
    event: ProposedEvent
    origin: str  # "deterministic" | "model"
    status: EvidenceGrade
    reason: str
    fact_ids: list[str] = field(default_factory=list)


@dataclass
class VerificationOutcome:
    events: dict[str, VerifiedEventRecord] = field(default_factory=dict)
    event_aliases: dict[str, str] = field(default_factory=dict)
    facts: list[VerifiedFact] = field(default_factory=list)
    conflicts: list[VerifiedFact] = field(default_factory=list)
    links: list[VerifiedLink] = field(default_factory=list)
    decisions: list[dict[str, Any]] = field(default_factory=list)
    conflicted_slots: set[tuple[str, ...]] = field(default_factory=set)
    model_stats: dict[str, int] = field(
        default_factory=lambda: {
            "events_accepted": 0,
            "events_duplicate": 0,
            "events_rejected": 0,
            "facts_accepted": 0,
            "facts_duplicate": 0,
            "facts_conflict": 0,
            "facts_rejected": 0,
            "links_accepted": 0,
            "links_duplicate": 0,
            "links_local_only": 0,
            "links_rejected": 0,
            "links_conflict": 0,
        }
    )


def _check_spans_valid(
    spans: list[SpanRef],
    frag_texts: dict[str, str],
    denied_refs: set[str],
) -> tuple[bool, str]:
    if not spans:
        return False, "INVALID_SPAN"
    for sp in spans:
        if sp.ref in denied_refs:
            return False, "ACCESS_DENIED"
        text = frag_texts.get(sp.ref)
        if text is None:
            return False, "INVALID_SPAN"
        if sp.start < 0 or sp.end > len(text) or sp.start >= sp.end:
            return False, "INVALID_SPAN"
        if not text[sp.start : sp.end].strip():
            return False, "INVALID_SPAN"
    return True, "VERIFIED"


def _combined_span_text(spans: list[SpanRef], frag_texts: dict[str, str]) -> str:
    return "\n".join(frag_texts[sp.ref][sp.start : sp.end] for sp in spans)


def _is_plan_or_negated_action(event: ProposedEvent, combined_text: str) -> bool:
    """Reject plans, TODOs, instructions, or negated receipts when proposed as completed actions."""
    if event.kind in ("plan", "counterevidence"):
        return False
    # Explicit plan/TODO prefix on non-header lines
    for line in combined_text.splitlines():
        if _PLAN_MARKER_RE.search(line):
            return True
    # Take-Up request is an instruction, NOT a confirmed decision receipt!
    if event.kind == "decision":
        if re.search(r"\bTake-Up\s+request\b", combined_text, re.I) and not re.search(
            r"\b(?:GIVE_RECEIPT|Decision\s+receipt)\b|回执|确认(?:接受|接收|拒绝)",
            combined_text,
            re.I,
        ):
            return True
        if _NEGATION_DECISION_RE.search(combined_text) and not re.search(
            r'(?:\bGIVE_RECEIPT\b|\bDecision\s+receipt\b|"status"\s*:\s*"(?:ACCEPTED|REJECTED)"|returned\s+(?:ACCEPTED|REJECTED))',
            combined_text,
            re.I,
        ):
            return True
    return False


def _verify_event_metadata(
    event: ProposedEvent,
    combined_text: str,
    full_context_text: str,
    table_map: dict[str, str] | None,
    ingested_times: set[str],
    cited_fragments_text: str = "",
) -> tuple[bool, str]:
    """Verify object_ids, revision, check_number, event_time, observed_at, and dates."""
    # 1. Object IDs must be literally grounded in the cited spans
    for key, val in event.object_ids.items():
        if not val or not val.strip():
            continue
        if key == "request_id":
            if not _token_in_text(val, combined_text):
                # Allow clause-level quote inside a single-request fragment ONLY when the cited
                # fragment mentions no competing request ID (never guess between G1 and G2!).
                frag_req_ids = set(re.findall(r"\b[GK]\d+\b", cited_fragments_text)) if cited_fragments_text else set()
                if not (cited_fragments_text and _token_in_text(val, cited_fragments_text) and frag_req_ids == {val}):
                    return False, "SUBJECT_MISMATCH"
        elif key == "receiver":
            if not _token_in_text(val, combined_text):
                return False, "RECEIVER_MISMATCH"
            # If text explicitly declares receiver=X, reject mismatching receiver
            explicit_receivers = {m.group(1) for m in _EXPLICIT_RECEIVER_RE.finditer(combined_text)}
            if explicit_receivers and val not in explicit_receivers:
                return False, "RECEIVER_MISMATCH"
            # If text explicitly says `A to B` and event is request, receiver must not be sender
            if event.kind == "request":
                if ft := _EXPLICIT_FROM_TO_RE.search(combined_text):
                    frm = ft.group(1) or ft.group(3)
                    to = ft.group(2) or ft.group(4)
                    if to and val != to and val == frm:
                        return False, "RECEIVER_MISMATCH"
        elif key == "sender":
            if not _token_in_text(val, combined_text):
                return False, "SENDER_MISMATCH"
        elif key in ("trade", "leg", "clearing_trade", "source_trade", "source_leg", "source_clearing_trade", "account", "series", "cycle", "target"):
            if not _token_in_text(val, combined_text):
                # Allow composite trade/leg like `T17/L` or `M6:B:1` already handled by _token_in_text
                return False, "SUBJECT_MISMATCH"
        elif key == "source_rev":
            if not _revision_anchored(val, combined_text, table_map=None):
                return False, "REVISION_MISMATCH"
        else:
            if not _token_in_text(val, combined_text):
                return False, "UNGROUNDED_VALUE"

    # 2. Check table column alignment for identity columns when table_map present
    if table_map:
        for col_key in ("trade", "clearing_trade", "leg", "account", "series", "request_id", "sender", "receiver", "target"):
            if col_key in table_map and col_key in event.object_ids:
                cell = table_map[col_key].strip()
                if cell and cell != "-" and cell.casefold() != event.object_ids[col_key].strip().casefold():
                    return False, "COLUMN_MISMATCH"
        if "revision" in table_map and event.revision is not None:
            cell = table_map["revision"].strip()
            if cell and cell != "-" and cell != event.revision.strip():
                return False, "REVISION_MISMATCH"

    # 3. Revision grounding
    if event.revision is not None:
        if not _revision_anchored(event.revision, combined_text, table_map):
            return False, "REVISION_MISMATCH"

    # 4. Check number grounding
    if event.check_number is not None:
        if not _check_number_anchored(event.check_number, combined_text, table_map):
            return False, "SUBJECT_MISMATCH"

    # 5. Event time & observed_at grounding (allow timestamp on the cited fragment's line/header)
    time_scope = cited_fragments_text or combined_text
    if event.event_time is not None:
        if event.event_time not in time_scope:
            # Allow HH:MM matching HH:MM:SS in cited fragment text
            if not re.search(re.escape(event.event_time) + r"(?::\d{2})?\b", time_scope):
                return False, "UNGROUNDED_VALUE"
    if event.observed_at is not None:
        if event.observed_at not in time_scope and event.observed_at not in ingested_times:
            return False, "UNGROUNDED_VALUE"

    # 6. Business date & expiry date separation (NEVER confuse expiry date with business date!)
    if event.business_date is not None:
        exp_dates = {m.group(1) for m in _EXPLICIT_EXPIRY_DATE_RE.finditer(full_context_text)}
        bus_dates = {m.group(1) for m in _EXPLICIT_BUSINESS_DATE_RE.finditer(full_context_text)}
        if event.business_date not in full_context_text:
            return False, "UNGROUNDED_VALUE"
        if event.business_date in exp_dates and event.business_date not in bus_dates:
            return False, "UNGROUNDED_VALUE"
    if event.expiry_date is not None:
        exp_dates = {m.group(1) for m in _EXPLICIT_EXPIRY_DATE_RE.finditer(full_context_text)}
        if table_map and table_map.get("expiry_date") == event.expiry_date:
            exp_dates.add(event.expiry_date)
        if event.expiry_date not in exp_dates:
            return False, "UNGROUNDED_VALUE"

    return True, "VERIFIED"


def _revision_anchored(rev: str, text: str, table_map: dict[str, str] | None) -> bool:
    rev = rev.strip()
    if table_map and table_map.get("revision", "").strip() == rev:
        return True
    # Explicit patterns: rev 2, rev=2, rev:2, "rev":2, "result_rev":2, revision 2, v2, 第 2 版, 第2版, 第二版, 版 2
    if re.search(
        rf'(?:(?:result_)?rev(?:ision)?\s*[:：=]?\s*|version\s*[:：=]?\s*|"(?:result_)?rev"\s*:\s*|"revision"\s*:\s*|\bv|第\s*|版\s*){re.escape(rev)}(?![0-9])',
        text,
        re.I,
    ):
        return True
    if rev.isdigit():
        num = int(rev)
        for zh_char, zh_val in _ZH_DIGITS.items():
            if zh_val == num and re.search(rf"(?:第\s*{zh_char}\s*版|{zh_char}\s*版|首版)", text):
                if zh_char == "首" and "首版" in text:
                    return True
                if re.search(rf"第?\s*{zh_char}\s*版", text):
                    return True
        for en_word, en_val in _EN_DIGITS.items():
            if en_val == num and re.search(rf"\b{en_word}\s+(?:rev(?:ision)?|version)\b", text, re.I):
                return True
    return False


def _check_number_anchored(check_num: int, text: str, table_map: dict[str, str] | None) -> bool:
    if table_map and "check_number" in table_map:
        if re.search(rf"(?<!\d){check_num}(?!\d)", table_map["check_number"]):
            return True
    return bool(
        re.search(
            rf"(?:\bcheck\s*#?\s*{check_num}\b|(?<!\d)#{check_num}(?!\d)|第\s*{check_num}\s*轮|轮次\s*[:：=]?\s*{check_num}|\bround\s*#?\s*{check_num}\b)",
            text,
            re.I,
        )
    )


def _verify_field_observation(
    event: ProposedEvent,
    obs: FieldObservation,
    field_spans: list[SpanRef],
    frag_texts: dict[str, str],
    event_table_map: dict[str, str] | None,
) -> tuple[bool, str]:
    """Verify one atomic FieldObservation's value, unit, column alignment, and semantic role."""
    if obs.value is None or not obs.value.strip():
        return False, "UNGROUNDED_VALUE"

    text = _combined_span_text(field_spans, frag_texts)
    field_table = _extract_table_row_map(field_spans, frag_texts) or event_table_map
    canon_name = _canonical_field_name(obs.name)
    raw_val = obs.value.strip()

    # 1. Table column match check (prevent cross-column value theft like claiming price=125 as lots=125!)
    if field_table and canon_name in field_table:
        cell = field_table[canon_name].strip()
        if cell and cell != "-":
            cell_num = re.match(r"^([+-]?\d+(?:\.\d+)?)", cell)
            obs_dec = parse_decimal(raw_val)
            if obs_dec is not None and cell_num is not None:
                if parse_decimal(cell_num.group(1)) != obs_dec:
                    return False, "COLUMN_MISMATCH"
            elif canon_name == "side":
                side_aliases = _SIDE_ANCHORS.get(raw_val.upper(), (raw_val,))
                if not any(_token_in_text(a, cell) for a in side_aliases):
                    return False, "COLUMN_MISMATCH"
            elif cell.casefold() != raw_val.casefold() and not _token_in_text(raw_val, cell):
                return False, "COLUMN_MISMATCH"

    # 2. Role checks (prevent swapping expected <-> actual, or faking readback from an assertion!)
    if obs.role == "readback":
        if event.kind != "readback":
            return False, "UNGROUNDED_VALUE"
        if (_EXP_ACT_EN_RE.search(text) or _EXP_ACT_ZH_RE.search(text)) and not re.search(
            r"查询|返回|Result|\|", text, re.I
        ):
            return False, "UNGROUNDED_VALUE"

    if obs.role in ("expected", "actual"):
        exp_token: str | None = None
        act_token: str | None = None
        if em := _EXP_ACT_EN_RE.search(text):
            exp_token, act_token = em.group(1), em.group(3)
        elif zm := _EXP_ACT_ZH_RE.search(text):
            exp_token, act_token = zm.group(1), zm.group(3)
        if exp_token is not None and act_token is not None:
            target_tok = exp_token if obs.role == "expected" else act_token
            obs_dec = parse_decimal(raw_val)
            tok_dec = parse_decimal(target_tok)
            if obs_dec is not None and tok_dec is not None:
                if obs_dec != tok_dec:
                    return False, "UNGROUNDED_VALUE"
            elif raw_val.casefold() != target_tok.casefold():
                return False, "UNGROUNDED_VALUE"
        elif obs.role == "expected":
            if not re.search(r"expected|预期|应为|期望|expect", text, re.I) and not (
                field_table and "expected" in field_table
            ):
                return False, "UNGROUNDED_VALUE"
        elif obs.role == "actual":
            if not re.search(r"actual|实测|实际|断言|assert|核对", text, re.I) and not (
                field_table and "actual" in field_table
            ):
                return False, "UNGROUNDED_VALUE"

    # 3. Value grounding by field type
    if canon_name in ("lots", "price", "amount", "row_count"):
        obs_dec = parse_decimal(raw_val)
        if obs_dec is None:
            return False, "UNGROUNDED_VALUE"
        if obs_dec not in _numbers_in_text(text):
            return False, "UNGROUNDED_VALUE"
        # Unit grounding check
        if obs.unit:
            fam = unit_family(obs.unit)
            if fam == "lots":
                has_unit = any(_token_in_text(u, text) for u in LOTS_UNITS) or (
                    field_table is not None and "lots" in field_table
                )
                if not has_unit:
                    return False, "UNGROUNDED_VALUE"
            elif fam == "points":
                has_unit = any(_token_in_text(u, text) for u in POINTS_UNITS) or (
                    field_table is not None and "price" in field_table
                )
                if not has_unit:
                    return False, "UNGROUNDED_VALUE"
            elif fam and fam.startswith("currency:"):
                code = fam.split(":", 1)[1]
                aliases = [k.upper() for k, v in CURRENCY_FAMILIES.items() if v == fam] + [code]
                if not any(_token_in_text(a, text) for a in aliases):
                    return False, "UNGROUNDED_VALUE"
            else:
                if not _token_in_text(obs.unit, text):
                    return False, "UNGROUNDED_VALUE"
        return True, "VERIFIED"

    if canon_name == "status":
        upper = raw_val.upper()
        if event.kind == "decision" and upper == "ACCEPTED":
            # Strip submission acknowledgement phrases so PENDING ack cannot masquerade as decision ACCEPTED!
            cleaned = re.sub(r"accepted\s+for\s+processing|request\s+accepted", "", text, flags=re.I)
            anchors = _STATUS_ANCHORS["ACCEPTED"]
            if not any(_token_in_text(a, cleaned) for a in anchors):
                return False, "UNGROUNDED_VALUE"
            return True, "VERIFIED"
        if upper in _STATUS_ANCHORS:
            if not any(_token_in_text(a, text) for a in _STATUS_ANCHORS[upper]):
                return False, "UNGROUNDED_VALUE"
            return True, "VERIFIED"
        if upper in BATCH_STATUSES:
            if not _token_in_text(upper, text):
                return False, "UNGROUNDED_VALUE"
            return True, "VERIFIED"
        if not _token_in_text(raw_val, text):
            return False, "UNGROUNDED_VALUE"
        return True, "VERIFIED"

    if canon_name == "side":
        upper = raw_val.upper()
        anchors = _SIDE_ANCHORS.get(upper, (raw_val,))
        if not any(_token_in_text(a, text) for a in anchors):
            return False, "UNGROUNDED_VALUE"
        return True, "VERIFIED"

    # Generic token grounding (account, series, blocker, ack, etc.)
    if not _token_in_text(raw_val, text):
        return False, "UNGROUNDED_VALUE"
    return True, "VERIFIED"


def verify_proposals(
    context: InvestigationContext,
    *,
    deterministic_bundle: ProposalBundle,
    model_bundle: ProposalBundle | None = None,
    denied_owners: set[int] | None = None,
    check_business_rules: bool = True,
) -> VerificationOutcome:
    """Independently verify deterministic and model proposals against raw authorized spans.

    Deterministic (R-S) facts NEVER block novel model facts, links, or grounded
    counterevidence: identical observations become ``duplicate``, ungrounded
    differing values become ``rejected``, and independently grounded differing
    values become explicit ``conflict`` entries.
    """
    denied_set = denied_owners or set()
    frag_texts: dict[str, str] = {}
    frag_ingested: dict[str, str | None] = {}
    denied_refs: set[str] = set()
    for frag in context.fragments:
        if frag.item_id is not None and frag.item_id in denied_set:
            denied_refs.add(frag.ref)
            continue
        frag_texts[frag.ref] = normalize_newlines(frag.text)
        frag_ingested[frag.ref] = frag.ingested_at

    full_context_text = "\n".join(frag_texts.values())
    outcome = VerificationOutcome()

    # Track accepted slot -> VerifiedFact for deduplication & conflict detection
    slot_index: dict[tuple[str, ...], VerifiedFact] = {}
    # Track canonical event signature -> event_id for cross-layer alias resolution
    event_sig_index: dict[tuple[Any, ...], str] = {}
    fact_seq = 0

    def next_fact_id(prefix: str = "fact") -> str:
        nonlocal fact_seq
        fact_seq += 1
        return f"{prefix}:{fact_seq}"

    ordered_inputs: list[tuple[str, ProposalBundle]] = [("deterministic", deterministic_bundle)]
    if model_bundle is not None:
        ordered_inputs.append(("model", model_bundle))

    # ------------------------------------------------------------------
    # Phase 1: Verify events & atomic field observations
    # ------------------------------------------------------------------
    for origin, bundle in ordered_inputs:
        for raw_ev in bundle.events:
            ev = _normalize_event_object_ids(raw_ev)
            spans_ok, span_reason = _check_spans_valid(ev.evidence, frag_texts, denied_refs)
            if not spans_ok:
                outcome.decisions.append(
                    dict(
                        stage="event",
                        origin=origin,
                        candidate_id=ev.event_id,
                        kind=ev.kind,
                        grade="rejected",
                        reason=span_reason,
                    )
                )
                if origin == "model":
                    outcome.model_stats["events_rejected"] += 1
                continue

            combined = _combined_span_text(ev.evidence, frag_texts)
            if _is_plan_or_negated_action(ev, combined):
                outcome.decisions.append(
                    dict(
                        stage="event",
                        origin=origin,
                        candidate_id=ev.event_id,
                        kind=ev.kind,
                        grade="rejected",
                        reason="PLAN_OR_NEGATION_NOT_COMPLETED",
                    )
                )
                if origin == "model":
                    outcome.model_stats["events_rejected"] += 1
                continue

            ev_table = _extract_table_row_map(ev.evidence, frag_texts)
            ingested = {frag_ingested[s.ref] for s in ev.evidence if frag_ingested.get(s.ref)}
            cited_frags = "\n".join(dict.fromkeys(frag_texts[s.ref] for s in ev.evidence if s.ref in frag_texts))
            meta_ok, meta_reason = _verify_event_metadata(
                ev, combined, full_context_text, ev_table, ingested, cited_fragments_text=cited_frags
            )
            if not meta_ok:
                outcome.decisions.append(
                    dict(
                        stage="event",
                        origin=origin,
                        candidate_id=ev.event_id,
                        kind=ev.kind,
                        grade="rejected",
                        reason=meta_reason,
                    )
                )
                if origin == "model":
                    outcome.model_stats["events_rejected"] += 1
                continue

            subject = _canonical_subject(ev)
            ev_sig = (
                ev.kind,
                subject,
                ev.object_ids.get("request_id", ""),
                ev.object_ids.get("trade", ""),
                ev.object_ids.get("leg", ""),
                ev.object_ids.get("clearing_trade", ""),
                ev.object_ids.get("receiver", ""),
                ev.revision or "",
                ev.event_time or "",
                ev.check_number,
            )

            # Verify each field observation inside this event
            ev_fact_ids: list[str] = []
            any_field_accepted = False
            any_field_duplicate = False
            any_field_conflict = False
            any_field_rejected = False

            for obs in ev.fields:
                f_spans = obs.evidence if obs.evidence else ev.evidence
                f_spans_ok, f_span_reason = _check_spans_valid(f_spans, frag_texts, denied_refs)
                if not f_spans_ok:
                    any_field_rejected = True
                    outcome.decisions.append(
                        dict(
                            stage="field",
                            origin=origin,
                            candidate_id=ev.event_id,
                            subject=subject,
                            field=obs.name,
                            value=obs.value,
                            grade="rejected",
                            reason=f_span_reason,
                        )
                    )
                    if origin == "model":
                        outcome.model_stats["facts_rejected"] += 1
                    continue

                f_ok, f_reason = _verify_field_observation(ev, obs, f_spans, frag_texts, ev_table)
                if not f_ok:
                    any_field_rejected = True
                    outcome.decisions.append(
                        dict(
                            stage="field",
                            origin=origin,
                            candidate_id=ev.event_id,
                            subject=subject,
                            field=obs.name,
                            value=obs.value,
                            grade="rejected",
                            reason=f_reason,
                        )
                    )
                    if origin == "model":
                        outcome.model_stats["facts_rejected"] += 1
                    continue

                canon_field = _canonical_field_name(obs.name)
                norm_val = _normalize_field_value(canon_field, obs.value or "")
                slot = _slot_key(subject, canon_field, obs.role, ev.event_time, ev.revision, ev.check_number, ev.kind)

                # Skip duplicate/conflict slot collision for multi-value blocker lists (multiple distinct blockers on same check!)
                is_multi_value_field = canon_field in ("blocker", "note", "ack")
                existing = None if is_multi_value_field else slot_index.get(slot)

                if existing is not None:
                    same_val = _normalize_field_value(canon_field, existing.value) == norm_val
                    compat_unit = units_compatible(existing.unit, obs.unit)
                    if same_val and compat_unit:
                        any_field_duplicate = True
                        outcome.decisions.append(
                            dict(
                                stage="field",
                                origin=origin,
                                candidate_id=ev.event_id,
                                subject=subject,
                                field=canon_field,
                                value=norm_val,
                                grade="duplicate",
                                reason="DUPLICATE_OBSERVATION",
                                canonical_fact_id=existing.fact_id,
                            )
                        )
                        if origin == "model":
                            outcome.model_stats["facts_duplicate"] += 1
                        ev_fact_ids.append(existing.fact_id)
                        continue
                    # Grounded DIFFERENT value (or incompatible unit) for SAME slot -> EXPLICIT CONFLICT! (P2-3)
                    any_field_conflict = True
                    outcome.conflicted_slots.add(slot)
                    merged_spans = list(dict.fromkeys([*existing.evidence, *f_spans]))[:16]
                    conflict_fact = VerifiedFact(
                        fact_id=next_fact_id("conflict"),
                        kind="conflict",
                        subject=subject,
                        role="conflict",
                        value=f"{existing.value} vs {norm_val}",
                        unit=obs.unit or existing.unit,
                        phase=ev.event_time or ev.revision,
                        event_time=ev.event_time,
                        observed_at=ev.observed_at,
                        business_date=ev.business_date,
                        expiry_date=ev.expiry_date,
                        revision=ev.revision,
                        check_number=ev.check_number,
                        status="conflict",
                        reason="VALUE_CONFLICT" if compat_unit else "INCOMPATIBLE_UNIT",
                        evidence=merged_spans,
                        origin="model" if origin == "model" else "deterministic",
                        details={
                            "field": canon_field,
                            "first_value": existing.value,
                            "second_value": norm_val,
                            "first_fact_id": existing.fact_id,
                            "event_id": ev.event_id,
                        },
                    )
                    outcome.conflicts.append(conflict_fact)
                    # Also retain the second grounded observation explicitly so neither reading is lost!
                    second_fact = VerifiedFact(
                        fact_id=next_fact_id("fact"),
                        kind=ev.kind,
                        subject=subject,
                        role=obs.role,
                        value=norm_val,
                        unit=obs.unit,
                        phase=ev.event_time or (f"rev {ev.revision}" if ev.revision else None),
                        event_time=ev.event_time,
                        observed_at=ev.observed_at,
                        business_date=ev.business_date,
                        expiry_date=ev.expiry_date,
                        revision=ev.revision,
                        check_number=ev.check_number,
                        status="local_only",
                        reason="VALUE_CONFLICT",
                        evidence=list(dict.fromkeys(f_spans))[:16],
                        origin="model" if origin == "model" else "deterministic",
                        details={
                            "field": canon_field,
                            "event_id": ev.event_id,
                            **{k: v for k, v in ev.object_ids.items()},
                        },
                    )
                    outcome.facts.append(second_fact)
                    ev_fact_ids.append(second_fact.fact_id)
                    outcome.decisions.append(
                        dict(
                            stage="field",
                            origin=origin,
                            candidate_id=ev.event_id,
                            subject=subject,
                            field=canon_field,
                            value=norm_val,
                            grade="conflict",
                            reason="VALUE_CONFLICT",
                            conflict_id=conflict_fact.fact_id,
                        )
                    )
                    if origin == "model":
                        outcome.model_stats["facts_conflict"] += 1
                    continue

                # Novel grounded field -> ACCEPT!
                # Check multi-value dedup (e.g. identical blocker on same check)
                if is_multi_value_field and any(
                    f.subject == subject
                    and f.details.get("field") == canon_field
                    and f.value == norm_val
                    and f.check_number == ev.check_number
                    for f in outcome.facts
                ):
                    any_field_duplicate = True
                    outcome.decisions.append(
                        dict(
                            stage="field",
                            origin=origin,
                            candidate_id=ev.event_id,
                            subject=subject,
                            field=canon_field,
                            value=norm_val,
                            grade="duplicate",
                            reason="DUPLICATE_OBSERVATION",
                        )
                    )
                    if origin == "model":
                        outcome.model_stats["facts_duplicate"] += 1
                    continue

                vf = VerifiedFact(
                    fact_id=next_fact_id("fact"),
                    kind=ev.kind,
                    subject=subject,
                    role=obs.role,
                    value=norm_val,
                    unit=obs.unit,
                    phase=ev.event_time or (f"rev {ev.revision}" if ev.revision else None),
                    event_time=ev.event_time,
                    observed_at=ev.observed_at,
                    business_date=ev.business_date,
                    expiry_date=ev.expiry_date,
                    revision=ev.revision,
                    check_number=ev.check_number,
                    status="accepted",
                    reason="VERIFIED",
                    evidence=list(dict.fromkeys(f_spans))[:16],
                    origin="model" if origin == "model" else "deterministic",
                    details={
                        "field": canon_field,
                        "event_id": ev.event_id,
                        **({"source_role": obs.source_role} if obs.source_role else {}),
                        **{k: v for k, v in ev.object_ids.items()},
                    },
                )
                outcome.facts.append(vf)
                if not is_multi_value_field:
                    slot_index[slot] = vf
                ev_fact_ids.append(vf.fact_id)
                any_field_accepted = True
                outcome.decisions.append(
                    dict(
                        stage="field",
                        origin=origin,
                        candidate_id=ev.event_id,
                        subject=subject,
                        field=canon_field,
                        value=norm_val,
                        grade="accepted",
                        reason="VERIFIED",
                        fact_id=vf.fact_id,
                    )
                )
                if origin == "model":
                    outcome.model_stats["facts_accepted"] += 1

            # Register verified event (even if fields empty, e.g. request event with object_ids!)
            if ev.fields and not (any_field_accepted or any_field_duplicate or any_field_conflict):
                # All fields on this event were rejected
                outcome.decisions.append(
                    dict(
                        stage="event",
                        origin=origin,
                        candidate_id=ev.event_id,
                        kind=ev.kind,
                        grade="rejected",
                        reason="ALL_FIELDS_REJECTED",
                    )
                )
                if origin == "model":
                    outcome.model_stats["events_rejected"] += 1
                continue

            if not ev.fields:
                # Field-less event (e.g. Give-Up request or selection with object_ids) -> create structural fact
                summary_val = _structural_event_value(ev)
                slot = _slot_key(subject, "event", "observed", ev.event_time, ev.revision, ev.check_number, ev.kind)
                if slot in slot_index and slot_index[slot].value == summary_val:
                    any_field_duplicate = True
                else:
                    vf = VerifiedFact(
                        fact_id=next_fact_id("fact"),
                        kind=ev.kind,
                        subject=subject,
                        role="observed",
                        value=summary_val,
                        phase=ev.event_time or (f"rev {ev.revision}" if ev.revision else None),
                        event_time=ev.event_time,
                        observed_at=ev.observed_at,
                        business_date=ev.business_date,
                        expiry_date=ev.expiry_date,
                        revision=ev.revision,
                        check_number=ev.check_number,
                        status="accepted",
                        reason="VERIFIED",
                        evidence=list(dict.fromkeys(ev.evidence))[:16],
                        origin="model" if origin == "model" else "deterministic",
                        details={"field": "event", "event_id": ev.event_id, **ev.object_ids},
                    )
                    outcome.facts.append(vf)
                    slot_index[slot] = vf
                    ev_fact_ids.append(vf.fact_id)
                    any_field_accepted = True

            # Deduplicate identical events across deterministic & model while preserving alias map.
            # Keep distinct physical readback rows (disjoint row spans from same origin) so
            # duplicate-key rows in a query result table are detected as ambiguous/duplicate rows!
            if ev_sig in event_sig_index and not any_field_accepted and not any_field_conflict:
                canonical_id = event_sig_index[ev_sig]
                existing_rec = outcome.events.get(canonical_id)
                is_distinct_physical_readback = False
                if (
                    ev.kind == "readback"
                    and existing_rec is not None
                    and existing_rec.origin == origin
                ):
                    cur_row_spans = {(s.ref, s.start, s.end) for s in ev.evidence if s.role_hint in ("", "row")}
                    old_row_spans = {(s.ref, s.start, s.end) for s in existing_rec.event.evidence if s.role_hint in ("", "row")}
                    if cur_row_spans and old_row_spans and cur_row_spans.isdisjoint(old_row_spans):
                        is_distinct_physical_readback = True

                if not is_distinct_physical_readback:
                    outcome.event_aliases[ev.event_id] = canonical_id
                    outcome.decisions.append(
                        dict(
                            stage="event",
                            origin=origin,
                            candidate_id=ev.event_id,
                            kind=ev.kind,
                            grade="duplicate",
                            reason="DUPLICATE_OBSERVATION",
                            canonical_event_id=canonical_id,
                        )
                    )
                    if origin == "model":
                        outcome.model_stats["events_duplicate"] += 1
                    continue

            if ev_sig not in event_sig_index:
                event_sig_index[ev_sig] = ev.event_id
            ev_grade: EvidenceGrade = "conflict" if any_field_conflict and not any_field_accepted else "accepted"
            outcome.events[ev.event_id] = VerifiedEventRecord(
                event_id=ev.event_id,
                event=ev,
                origin=origin,
                status=ev_grade,
                reason="VALUE_CONFLICT" if ev_grade == "conflict" else "VERIFIED",
                fact_ids=ev_fact_ids,
            )
            outcome.decisions.append(
                dict(
                    stage="event",
                    origin=origin,
                    candidate_id=ev.event_id,
                    kind=ev.kind,
                    grade=ev_grade,
                    reason="VALUE_CONFLICT" if ev_grade == "conflict" else "VERIFIED",
                )
            )
            if origin == "model":
                outcome.model_stats["events_accepted"] += 1

    # ------------------------------------------------------------------
    # Phase 2: Independent Relationship Verification (P2-2, P2-4)
    # ------------------------------------------------------------------
    _verify_links(outcome, ordered_inputs, frag_texts, denied_refs, check_business_rules=check_business_rules)

    # ------------------------------------------------------------------
    # Phase 3: Cross-event Terminal & CCD Status Conflicts (F03, D05)
    # ------------------------------------------------------------------
    _detect_cross_event_conflicts(outcome, next_fact_id)

    # ------------------------------------------------------------------
    # Phase 4: Downgrade unlinked readbacks / rejected receipts to local_only
    #          (NEVER drop valid local observations!)
    # ------------------------------------------------------------------
    _mark_local_only_observations(outcome)

    return outcome


def _structural_event_value(ev: ProposedEvent) -> str:
    ids = ev.object_ids
    if ev.kind == "request":
        parts = [ids.get("request_id", ""), f"{ids.get('sender', '?')}->{ids.get('receiver', '?')}"]
        return " ".join(p for p in parts if p).strip() or "request"
    if ev.kind == "selection":
        leg = f"{ids.get('trade', '')}/{ids.get('leg', '')}".strip("/") or ids.get("leg", "")
        return f"selected {leg}".strip()
    return ev.kind


def _resolve_event_ref(
    ref_id: str,
    outcome: VerificationOutcome,
) -> VerifiedEventRecord | None:
    """Resolve an event ID via direct table, alias map, or unambiguous request_id."""
    if ref_id in outcome.events:
        return outcome.events[ref_id]
    if ref_id in outcome.event_aliases:
        return outcome.events.get(outcome.event_aliases[ref_id])
    # Fallback: allow direct request_id reference ONLY when unique request event matches
    req_matches = [
        rec
        for rec in outcome.events.values()
        if rec.event.kind == "request" and rec.event.object_ids.get("request_id") == ref_id
    ]
    if len(req_matches) == 1:
        return req_matches[0]
    return None


def _verify_links(
    outcome: VerificationOutcome,
    ordered_inputs: list[tuple[str, ProposalBundle]],
    frag_texts: dict[str, str],
    denied_refs: set[str],
    *,
    check_business_rules: bool = True,
) -> None:
    seen_edges: set[tuple[str, str, LinkRelation]] = set()
    link_seq = 0

    for origin, bundle in ordered_inputs:
        for link in bundle.links:
            link_seq += 1
            spans_ok, span_reason = _check_spans_valid(link.evidence, frag_texts, denied_refs)
            if not spans_ok:
                vl = VerifiedLink(
                    link_id=link.link_id,
                    from_id=link.from_event,
                    to_id=link.to_event,
                    relation=link.relation,
                    status="rejected",
                    reason=span_reason,
                    evidence=link.evidence,
                    origin="model" if origin == "model" else "deterministic",
                )
                outcome.links.append(vl)
                outcome.decisions.append(
                    dict(stage="link", origin=origin, candidate_id=link.link_id, relation=link.relation, grade="rejected", reason=span_reason)
                )
                if origin == "model":
                    outcome.model_stats["links_rejected"] += 1
                continue

            src = _resolve_event_ref(link.from_event, outcome)
            dst = _resolve_event_ref(link.to_event, outcome)
            if src is None or dst is None:
                vl = VerifiedLink(
                    link_id=link.link_id,
                    from_id=link.from_event,
                    to_id=link.to_event,
                    relation=link.relation,
                    status="rejected",
                    reason="MISSING_ENDPOINT",
                    evidence=link.evidence,
                    origin="model" if origin == "model" else "deterministic",
                )
                outcome.links.append(vl)
                outcome.decisions.append(
                    dict(stage="link", origin=origin, candidate_id=link.link_id, relation=link.relation, grade="rejected", reason="MISSING_ENDPOINT")
                )
                if origin == "model":
                    outcome.model_stats["links_rejected"] += 1
                continue

            edge_key = (src.event_id, dst.event_id, link.relation)
            if edge_key in seen_edges:
                outcome.decisions.append(
                    dict(
                        stage="link",
                        origin=origin,
                        candidate_id=link.link_id,
                        relation=link.relation,
                        from_id=src.event_id,
                        to_id=dst.event_id,
                        grade="duplicate",
                        reason="DUPLICATE_OBSERVATION",
                    )
                )
                if origin == "model":
                    outcome.model_stats["links_duplicate"] += 1
                continue

            combined = _combined_span_text(link.evidence, frag_texts)
            grade, reason, alts, missing = _evaluate_link_constraints(
                link, src, dst, outcome, combined, check_business_rules=check_business_rules
            )
            vl = VerifiedLink(
                link_id=link.link_id,
                from_id=src.event_id,
                to_id=dst.event_id,
                relation=link.relation,
                status=grade,
                reason=reason,
                evidence=list(dict.fromkeys(link.evidence))[:16],
                origin="model" if origin == "model" else "deterministic",
                alternatives=alts,
                missing_keys=missing,
            )
            outcome.links.append(vl)
            if grade in ("accepted", "local_only", "conflict"):
                seen_edges.add(edge_key)
            outcome.decisions.append(
                dict(
                    stage="link",
                    origin=origin,
                    candidate_id=link.link_id,
                    relation=link.relation,
                    from_id=src.event_id,
                    to_id=dst.event_id,
                    grade=grade,
                    reason=reason,
                )
            )
            if origin == "model":
                stat_key = {
                    "accepted": "links_accepted",
                    "local_only": "links_local_only",
                    "rejected": "links_rejected",
                    "conflict": "links_conflict",
                }.get(grade)
                if stat_key:
                    outcome.model_stats[stat_key] += 1


def _evaluate_link_constraints(
    link: ProposedLink,
    src_rec: VerifiedEventRecord,
    dst_rec: VerifiedEventRecord,
    outcome: VerificationOutcome,
    combined_text: str,
    *,
    check_business_rules: bool = True,
) -> tuple[EvidenceGrade, str, list[str], list[str]]:
    """Independently check compatibility, uniqueness, revision rules, and chronological validity."""
    src, dst = src_rec.event, dst_rec.event
    rel = link.relation

    # If proposal itself flagged multiple alternatives, never force a guess
    if len(link.alternatives) > 1:
        return "local_only", "AMBIGUOUS_TARGET", list(link.alternatives), list(link.missing_keys or ["unique_key"])

    if rel == "selected_leg":
        # Allow (selection -> novation/source-readback) or (novation -> selection)
        kinds = {src.kind, dst.kind}
        if not (kinds <= {"selection", "novation", "readback"} and "selection" in kinds):
            return "rejected", "INCOMPATIBLE_EVENT_KIND", [], []
        return _check_leg_compatibility(src, dst)

    if rel == "request_for_leg":
        if src.kind != "request" or dst.kind not in ("selection", "novation"):
            return "rejected", "INCOMPATIBLE_EVENT_KIND", [], []
        grade, reason, alts, miss = _check_leg_compatibility(src, dst)
        if grade != "accepted":
            return grade, reason, alts, miss
        # Check sender matches leg account if both present
        req_sender = src.object_ids.get("sender")
        leg_acct = dst.object_ids.get("account") or dst.object_ids.get("sender")
        if req_sender and leg_acct and req_sender != leg_acct:
            return "rejected", "SENDER_MISMATCH", [], []
        return "accepted", "VERIFIED", [], []

    if rel == "receipt_for_request":
        if src.kind not in ("decision", "acknowledgement", "expiry") or dst.kind != "request":
            return "rejected", "INCOMPATIBLE_EVENT_KIND", [], []
        # Request ID compatibility
        s_req, d_req = src.object_ids.get("request_id"), dst.object_ids.get("request_id")
        if s_req and d_req and s_req != d_req:
            return "rejected", "OTHER_REQUEST", [], []
        if not s_req and not (d_req and _token_in_text(d_req, combined_text)):
            return "local_only", "MISSING_MAPPING", [], ["request_id"]
        # Receiver compatibility (P2-2: reject receiver=C when request was to B!)
        s_rcv = src.object_ids.get("receiver")
        d_rcv = dst.object_ids.get("receiver")
        if s_rcv and d_rcv and s_rcv != d_rcv:
            return "rejected", "RECEIVER_MISMATCH", [], []
        # Leg / trade / series compatibility
        for key, err in (("leg", "LEG_MISMATCH"), ("trade", "LEG_MISMATCH"), ("series", "SUBJECT_MISMATCH")):
            sv, dv = src.object_ids.get(key), dst.object_ids.get(key)
            if sv and dv and sv != dv:
                return "rejected", err, [], []
        # Chronological inversion check (received_early probe: receipt time < request time on same day)
        if src.kind == "decision" and (not src.business_date or not dst.business_date or src.business_date == dst.business_date):
            t_rcp = _parse_hhmmss(src.event_time)
            t_req = _parse_hhmmss(dst.event_time)
            if t_rcp is not None and t_req is not None and t_rcp < t_req:
                return "conflict", "CHRONOLOGICAL_INVERSION", [], []
        # Uniqueness: only flag AMBIGUOUS_REQUEST when two requests for the same request_id
        # specify explicitly contradicting non-empty trade/leg/sender/receiver attributes.
        if d_req:
            same_id_reqs = [
                rec
                for rec in outcome.events.values()
                if rec.event.kind == "request" and rec.event.object_ids.get("request_id") == d_req
            ]
            has_contradiction = False
            for attr_key in ("trade", "leg", "sender", "receiver"):
                non_empty_vals = {
                    r.event.object_ids[attr_key]
                    for r in same_id_reqs
                    if r.event.object_ids.get(attr_key)
                }
                if len(non_empty_vals) > 1:
                    has_contradiction = True
                    break
            if has_contradiction:
                return "local_only", "AMBIGUOUS_REQUEST", [r.event_id for r in same_id_reqs], ["unique_request"]
        return "accepted", "VERIFIED", [], []

    if rel == "result_for_request":
        if src.kind != "readback" or dst.kind != "request":
            return "rejected", "INCOMPATIBLE_EVENT_KIND", [], []
        s_req, d_req = src.object_ids.get("request_id"), dst.object_ids.get("request_id")
        if s_req and d_req and s_req != d_req:
            return "rejected", "OTHER_REQUEST", [], []

        # Must have explicit binding anchor in readback OR cited link text (never guess by proximity/same-second/lots!)
        has_req_anchor = bool(s_req and d_req and s_req == d_req) or bool(d_req and _token_in_text(d_req, combined_text))
        has_source_anchor = _readback_anchors_request_leg(src, dst)
        if not has_req_anchor and not has_source_anchor:
            return "local_only", "MISSING_MAPPING", [], ["request_id_or_source_mapping"]

        # Check leg/trade consistency (if both carry trade/leg and no new clearing_trade replacement)
        if not src.object_ids.get("clearing_trade"):
            s_tr, d_tr = src.object_ids.get("trade"), dst.object_ids.get("trade")
            s_lg, d_lg = src.object_ids.get("leg"), dst.object_ids.get("leg")
            if s_tr and d_tr and s_tr != d_tr:
                return "rejected", "LEG_MISMATCH", [], []
            if s_lg and d_lg and s_lg != d_lg:
                return "rejected", "LEG_MISMATCH", [], []

        # Revision consistency check (P2-4: receipt mentions rev 2 while readback is unlinked rev 3!)
        if check_business_rules and d_req and src.revision:
            receipt_revs = {
                rec.event.revision
                for rec in outcome.events.values()
                if rec.event.kind == "decision"
                and rec.event.object_ids.get("request_id") == d_req
                and rec.event.revision
            }
            if receipt_revs and src.revision not in receipt_revs:
                return "rejected", "REVISION_MISMATCH", [], ["matching_revision"]

        # Ambiguity check: multiple genuinely distinct non-empty post-request readback rows
        # bound to the same request without unique key (deduplicate det+model agreement on same row!)
        if d_req:
            req_t = _parse_hhmmss(dst.event_time)
            matching_rbs = []
            for rec in outcome.events.values():
                if rec.event.kind != "readback":
                    continue
                if any(f.name == "row_count" and f.value == "0" for f in rec.event.fields):
                    continue
                # Exclude pre-request rev 1 source legs (e.g. Novation table tagged as readback)
                rb_t = _parse_hhmmss(rec.event.event_time)
                if (
                    rec.event.object_ids.get("request_id") != d_req
                    and rec.event.revision == "1"
                    and dst.revision == "1"
                    and req_t is not None
                    and rb_t is not None
                    and rb_t < req_t
                ):
                    continue
                if (
                    rec.event.object_ids.get("request_id") == d_req
                    or _readback_anchors_request_leg(rec.event, dst)
                ):
                    matching_rbs.append(rec)

            # Group matching readbacks by (fragment ref set, distinguishing field values)
            # so deterministic + model extraction of the EXACT SAME log row never creates false ambiguity.
            distinct_rows: list[VerifiedEventRecord] = []
            for rec in matching_rbs:
                rec_refs = frozenset(sp.ref for sp in rec.event.evidence)
                rec_vals = {
                    _canonical_field_name(f.name): _normalize_field_value(_canonical_field_name(f.name), f.value)
                    for f in rec.event.fields
                    if f.value is not None and _canonical_field_name(f.name) in ("account", "series", "side", "lots", "price")
                }
                merged = False
                for existing in distinct_rows:
                    ex_refs = frozenset(sp.ref for sp in existing.event.evidence)
                    ex_vals = {
                        _canonical_field_name(f.name): _normalize_field_value(_canonical_field_name(f.name), f.value)
                        for f in existing.event.fields
                        if f.value is not None and _canonical_field_name(f.name) in ("account", "series", "side", "lots", "price")
                    }
                    shared_keys = set(rec_vals) & set(ex_vals)
                    # Same fragment AND overlapping values agree AND spans overlap (same line/row)
                    spans_overlap = any(
                        a.ref == b.ref and not (a.end <= b.start or b.end <= a.start)
                        for a in rec.event.evidence
                        for b in existing.event.evidence
                    )
                    if (rec_refs & ex_refs) and spans_overlap and shared_keys and all(rec_vals[k] == ex_vals[k] for k in shared_keys):
                        merged = True
                        break
                if not merged:
                    distinct_rows.append(rec)

            if len(distinct_rows) > 1:
                return (
                    "local_only",
                    "AMBIGUOUS_TARGET",
                    [r.event_id for r in distinct_rows],
                    ["unique_result_row"],
                )
        return "accepted", "VERIFIED", [], []

    if rel == "result_revision_of":
        if src.kind != "readback" or dst.kind not in ("novation", "selection", "readback"):
            return "rejected", "INCOMPATIBLE_EVENT_KIND", [], []
        # Check explicit source mapping (`来源 T17/L rev 1`, `linked to CT1`, or explicit prose link in spans)
        src_tr = src.object_ids.get("source_trade")
        src_lg = src.object_ids.get("source_leg")
        src_rev = src.object_ids.get("source_rev")
        src_ct = src.object_ids.get("source_clearing_trade")

        if src_ct:
            if dst.object_ids.get("clearing_trade") and dst.object_ids["clearing_trade"] != src_ct:
                return "rejected", "LEG_MISMATCH", [], []
            return "accepted", "VERIFIED", [], []

        if src_tr or src_lg:
            if src_tr and dst.object_ids.get("trade") and src_tr != dst.object_ids["trade"]:
                return "rejected", "LEG_MISMATCH", [], []
            if src_lg and dst.object_ids.get("leg") and src_lg != dst.object_ids["leg"]:
                return "rejected", "LEG_MISMATCH", [], []
            if src_rev and dst.revision and src_rev != dst.revision:
                return "rejected", "REVISION_MISMATCH", [], []
            return "accepted", "VERIFIED", [], []

        # Otherwise require same (trade, leg) AND explicit request_id or explicit link phrase in cited text
        same_leg = (
            bool(src.object_ids.get("leg") and dst.object_ids.get("leg") and src.object_ids["leg"] == dst.object_ids["leg"])
            and (
                not src.object_ids.get("trade")
                or not dst.object_ids.get("trade")
                or src.object_ids["trade"] == dst.object_ids["trade"]
            )
        )
        has_explicit_link_cue = bool(
            src.object_ids.get("request_id")
            or re.search(r"来源|衍生|继任|对应|linked\s+to|derived\s+from|from\s+original|successor", combined_text, re.I)
        )
        if not same_leg or not has_explicit_link_cue:
            return "local_only", "MISSING_MAPPING", [], ["source_mapping"]

        # Check revision mismatch against any decision receipt for same request
        if check_business_rules and src.object_ids.get("request_id") and src.revision:
            req_id = src.object_ids["request_id"]
            receipt_revs = {
                rec.event.revision
                for rec in outcome.events.values()
                if rec.event.kind == "decision"
                and rec.event.object_ids.get("request_id") == req_id
                and rec.event.revision
            }
            if receipt_revs and src.revision not in receipt_revs:
                return "rejected", "REVISION_MISMATCH", [], ["matching_revision"]

        # Check revision progression when both numeric
        if src.revision and dst.revision and src.revision.isdigit() and dst.revision.isdigit():
            if int(src.revision) <= int(dst.revision):
                return "rejected", "REVISION_MISMATCH", [], []
        return "accepted", "VERIFIED", [], []

    if rel == "assertion_for_result":
        if src.kind != "assertion" or dst.kind != "readback":
            return "rejected", "INCOMPATIBLE_EVENT_KIND", [], []
        for key, err in (
            ("clearing_trade", "LEG_MISMATCH"),
            ("trade", "LEG_MISMATCH"),
            ("leg", "LEG_MISMATCH"),
            ("request_id", "OTHER_REQUEST"),
        ):
            sv, dv = src.object_ids.get(key), dst.object_ids.get(key)
            if sv and dv and sv != dv:
                return "rejected", err, [], []
        if src.revision and dst.revision and src.revision != dst.revision:
            return "rejected", "REVISION_MISMATCH", [], []
        # Check at least one shared identity anchor
        shared = any(
            src.object_ids.get(k) and dst.object_ids.get(k) and src.object_ids[k] == dst.object_ids[k]
            for k in ("clearing_trade", "leg", "request_id")
        )
        if not shared:
            return "local_only", "MISSING_MAPPING", [], ["target_identity"]
        return "accepted", "VERIFIED", [], []

    if rel == "assertion_for_request":
        if src.kind != "assertion" or dst.kind != "request":
            return "rejected", "INCOMPATIBLE_EVENT_KIND", [], []
        s_req, d_req = src.object_ids.get("request_id"), dst.object_ids.get("request_id")
        if s_req and d_req and s_req != d_req:
            return "rejected", "OTHER_REQUEST", [], []
        if not (s_req and d_req and s_req == d_req):
            return "local_only", "MISSING_MAPPING", [], ["request_id"]
        return "accepted", "VERIFIED", [], []

    if rel == "expectation_from_leg":
        if src.kind not in ("selection", "assertion") or dst.kind not in ("novation", "selection", "readback"):
            return "rejected", "INCOMPATIBLE_EVENT_KIND", [], []
        return _check_leg_compatibility(src, dst)

    if rel == "blocker_for_check":
        if src.kind != "batch_blockers" or dst.kind != "batch_status":
            return "rejected", "INCOMPATIBLE_EVENT_KIND", [], []
        if src.object_ids.get("target") != dst.object_ids.get("target"):
            return "rejected", "OTHER_TARGET_OR_ROUND", [], []
        if src.check_number is None or dst.check_number is None or src.check_number != dst.check_number:
            return "rejected", "OTHER_TARGET_OR_ROUND", [], []
        s_cyc, d_cyc = src.object_ids.get("cycle"), dst.object_ids.get("cycle")
        if s_cyc and d_cyc and s_cyc != d_cyc:
            return "rejected", "OTHER_TARGET_OR_ROUND", [], []
        return "accepted", "VERIFIED", [], []

    return "unsupported", "UNSUPPORTED_RELATION", [], []


def _check_leg_compatibility(
    src: ProposedEvent,
    dst: ProposedEvent,
) -> tuple[EvidenceGrade, str, list[str], list[str]]:
    for key, err in (
        ("clearing_trade", "LEG_MISMATCH"),
        ("trade", "LEG_MISMATCH"),
        ("leg", "LEG_MISMATCH"),
        ("series", "SUBJECT_MISMATCH"),
    ):
        sv, dv = src.object_ids.get(key), dst.object_ids.get(key)
        if sv and dv and sv != dv:
            return "rejected", err, [], []
    if src.revision and dst.revision and src.revision != dst.revision:
        return "rejected", "REVISION_MISMATCH", [], []
    shared = any(
        src.object_ids.get(k) and dst.object_ids.get(k) and src.object_ids[k] == dst.object_ids[k]
        for k in ("clearing_trade", "leg")
    )
    if not shared:
        return "local_only", "MISSING_MAPPING", [], ["leg_identity"]
    return "accepted", "VERIFIED", [], []


def _readback_anchors_request_leg(rb: ProposedEvent, req: ProposedEvent) -> bool:
    src_tr = rb.object_ids.get("source_trade")
    src_lg = rb.object_ids.get("source_leg")
    src_rev = rb.object_ids.get("source_rev")
    src_ct = rb.object_ids.get("source_clearing_trade")
    if src_ct and req.object_ids.get("clearing_trade") == src_ct:
        return True
    if src_tr and src_lg:
        if req.object_ids.get("trade") == src_tr and req.object_ids.get("leg") == src_lg:
            if not src_rev or not req.revision or src_rev == req.revision:
                return True
    return False


def _detect_cross_event_conflicts(outcome: VerificationOutcome, next_fact_id: Any) -> None:
    """Detect terminal lifecycle conflicts (F03), chronological inversions, and CCD status conflicts."""
    # 1. Chronological inversion links -> explicit conflict fact
    for lk in outcome.links:
        if lk.status == "conflict" and lk.reason == "CHRONOLOGICAL_INVERSION":
            src = outcome.events.get(lk.from_id)
            dst = outcome.events.get(lk.to_id)
            if src and dst:
                req_id = dst.event.object_ids.get("request_id") or src.event.object_ids.get("request_id") or lk.to_id
                outcome.conflicts.append(
                    VerifiedFact(
                        fact_id=next_fact_id("conflict"),
                        kind="conflict",
                        subject=req_id,
                        role="conflict",
                        value=f"receipt {src.event.event_time} before request {dst.event.event_time}",
                        phase=src.event.event_time,
                        event_time=src.event.event_time,
                        business_date=src.event.business_date or dst.event.business_date,
                        status="conflict",
                        reason="CHRONOLOGICAL_INVERSION",
                        evidence=list(dict.fromkeys([*dst.event.evidence, *src.event.evidence]))[:16],
                        origin="derived",
                        details={
                            "field": "chronology",
                            "request_time": dst.event.event_time or "",
                            "receipt_time": src.event.event_time or "",
                        },
                    )
                )

    # 2. Mutually exclusive terminal statuses for the same Give-Up request (F03)
    rejected_receipt_event_ids = {
        lk.from_id
        for lk in outcome.links
        if lk.relation == "receipt_for_request" and lk.status in ("rejected", "conflict")
    }
    by_request: dict[str, list[VerifiedFact]] = {}
    for fact in outcome.facts:
        if fact.kind in ("decision", "expiry") and fact.details.get("field") == "status":
            if fact.details.get("event_id") in rejected_receipt_event_ids:
                continue
            if fact.value in TERMINAL_STATUSES:
                req_id = fact.details.get("request_id") or fact.subject
                by_request.setdefault(req_id, []).append(fact)

    for req_id, term_facts in by_request.items():
        distinct = sorted({f.value for f in term_facts})
        if len(distinct) > 1:
            spans = list(dict.fromkeys([s for f in term_facts for s in f.evidence]))[:16]
            outcome.conflicts.append(
                VerifiedFact(
                    fact_id=next_fact_id("conflict"),
                    kind="conflict",
                    subject=req_id,
                    role="conflict",
                    value=" vs ".join(distinct),
                    phase=term_facts[-1].event_time,
                    event_time=term_facts[-1].event_time,
                    business_date=term_facts[0].business_date,
                    status="conflict",
                    reason="TERMINAL_CONFLICT",
                    evidence=spans,
                    origin="derived",
                    details={"field": "terminal_status", "statuses": ",".join(distinct)},
                )
            )

    # 3. CCD observed status conflict on the same (cycle, target, check_number)
    ccd_obs: dict[tuple[str, str, int], list[VerifiedFact]] = {}
    for fact in outcome.facts:
        if fact.kind == "batch_status" and fact.details.get("field") == "status" and fact.check_number is not None:
            key = (fact.details.get("cycle", ""), fact.subject, fact.check_number)
            ccd_obs.setdefault(key, []).append(fact)

    for (cycle, target, chk), c_facts in ccd_obs.items():
        distinct = sorted({f.value for f in c_facts})
        if len(distinct) > 1:
            spans = list(dict.fromkeys([s for f in c_facts for s in f.evidence]))[:16]
            outcome.conflicts.append(
                VerifiedFact(
                    fact_id=next_fact_id("conflict"),
                    kind="conflict",
                    subject=target,
                    role="conflict",
                    value=" vs ".join(distinct),
                    check_number=chk,
                    phase=f"check #{chk}",
                    business_date=c_facts[0].business_date,
                    status="conflict",
                    reason="STATUS_CONFLICT",
                    evidence=spans,
                    origin="derived",
                    details={"field": "batch_status", "cycle": cycle, "statuses": ",".join(distinct)},
                )
            )


def _mark_local_only_observations(outcome: VerificationOutcome) -> None:
    """Preserve valid local observations whose attribution link failed or is ambiguous."""
    has_requests = any(rec.event.kind == "request" for rec in outcome.events.values())
    bound_readback_ids = {
        lk.from_id
        for lk in outcome.links
        if lk.relation in ("result_for_request", "result_revision_of") and lk.status == "accepted"
    }
    rejected_receipt_reasons = {
        lk.from_id: lk.reason
        for lk in outcome.links
        if lk.relation == "receipt_for_request" and lk.status in ("rejected", "conflict", "local_only")
    }
    accepted_receipt_ids = {
        lk.from_id
        for lk in outcome.links
        if lk.relation == "receipt_for_request" and lk.status == "accepted"
    }

    updated_facts: list[VerifiedFact] = []
    for fact in outcome.facts:
        ev_id = fact.details.get("event_id", "")
        if fact.kind == "readback" and has_requests and ev_id not in bound_readback_ids:
            if fact.details.get("field") != "row_count":
                # Keep the local reading explicitly graded as local_only!
                reason = "UNBOUND_RESULT_ROW"
                for lk in outcome.links:
                    if lk.from_id == ev_id and lk.relation in ("result_for_request", "result_revision_of"):
                        reason = lk.reason
                        break
                fact = fact.model_copy(update={"status": "local_only", "reason": reason})
        elif fact.kind == "decision" and ev_id in rejected_receipt_reasons and ev_id not in accepted_receipt_ids:
            fact = fact.model_copy(update={"status": "local_only", "reason": rejected_receipt_reasons[ev_id]})
        updated_facts.append(fact)
    outcome.facts = updated_facts


# ---------------------------------------------------------------------------
# Phase 5: R-E Explanation Verifier (P2-6)
# ---------------------------------------------------------------------------

def _asserts_unverified_root_cause(text: str) -> bool:
    """Detect definitive backend root-cause claims while allowing hedged investigative prose."""
    for match in _ROOT_CAUSE_ASSERT_RE.finditer(text):
        window_start = max(0, match.start() - 18)
        prefix = text[window_start : match.start()]
        if _HEDGED_PREFIX_RE.search(prefix):
            continue
        return True
    return False


def _alters_frozen_values(
    summary: str,
    rd_result: InvestigationResult,
    cited_facts: list[VerifiedFact],
) -> bool:
    """Reject explanation summaries that mutate frozen numeric quantities or status tokens."""
    allowed_statuses: set[str] = set()
    allowed_numbers: set[Decimal] = set()

    for f in [*rd_result.facts, *rd_result.conflicts]:
        if f.status not in ("accepted", "local_only", "conflict"):
            continue
        for tok in re.findall(r"\b[A-Z][A-Z_]{2,}\b", f.value):
            allowed_statuses.add(tok)
        if (d := parse_decimal(f.value)) is not None:
            allowed_numbers.add(d)
            allowed_numbers.add(abs(d))
        if f.revision and (d := parse_decimal(f.revision)) is not None:
            allowed_numbers.add(d)
        if f.check_number is not None:
            allowed_numbers.add(Decimal(f.check_number))

    for disc in rd_result.discrepancies:
        for raw in (disc.expected_value, disc.readback_value, disc.assertion_actual, disc.difference):
            if not raw:
                continue
            for tok in re.findall(r"\b[A-Z][A-Z_]{2,}\b", raw):
                allowed_statuses.add(tok)
            if (d := parse_decimal(raw)) is not None:
                allowed_numbers.add(d)
                allowed_numbers.add(abs(d))

    # Check status tokens in summary against frozen status vocabulary
    known_domain_statuses = TERMINAL_STATUSES | {"PENDING"} | BATCH_STATUSES
    for tok in re.findall(r"\b([A-Z][A-Z_]{2,})\b", summary):
        if tok in known_domain_statuses and tok not in allowed_statuses:
            return True

    # Check quantified numbers (e.g. `9 手`, `9 lots`, `+3 手`, `130 点`, `实测 9`) in summary
    for m in re.finditer(
        r"([+-]?\d+(?:\.\d+)?)\s*(?:lots?|手|张|contracts?|份|points?|pts?|点|USD|HKD|CNY|RMB)"
        r"|(?:相差|差值|实测|实际|预期|应为|读回)\s*([+-]?\d+(?:\.\d+)?)",
        summary,
        re.I,
    ):
        num_str = m.group(1) or m.group(2)
        if num_str:
            d = parse_decimal(num_str)
            if d is not None and d not in allowed_numbers and abs(d) not in allowed_numbers:
                return True
    return False


def verify_explanation(
    rd_result: InvestigationResult,
    proposal: ExplanationProposal,
    ref_map: dict[str, str],
    *,
    denied_owners: set[int] | None = None,
    frag_item_ids: dict[str, int | None] | None = None,
) -> tuple[list[HypothesisItem], str | None, list[dict[str, Any]]]:
    """Verify R-E hypotheses strictly against frozen R-D facts without altering R-D facts.

    Invalid hypotheses are dropped individually while preserving valid ones.
    """
    denied_set = denied_owners or set()
    item_ids = frag_item_ids or {}

    valid_facts: dict[str, VerifiedFact] = {}
    for fact in [*rd_result.facts, *rd_result.conflicts]:
        if fact.status not in ("accepted", "local_only", "conflict"):
            continue
        if any(item_ids.get(sp.ref) in denied_set for sp in fact.evidence):
            continue
        valid_facts[fact.fact_id] = fact

    verified_hypotheses: list[HypothesisItem] = []
    decisions: list[dict[str, Any]] = []

    for hyp in proposal.hypotheses:
        if not hyp.supporting_fact_ids:
            decisions.append(dict(stage="explanation", hypothesis_id=hyp.hypothesis_id, grade="rejected", reason="INVALID_FACT_ID"))
            continue

        missing_support = [fid for fid in hyp.supporting_fact_ids if fid not in valid_facts]
        if missing_support:
            decisions.append(
                dict(
                    stage="explanation",
                    hypothesis_id=hyp.hypothesis_id,
                    grade="rejected",
                    reason="INVALID_FACT_ID",
                    missing=missing_support,
                )
            )
            continue

        missing_contrary = [fid for fid in hyp.contrary_fact_ids if fid not in valid_facts]
        if missing_contrary:
            decisions.append(
                dict(
                    stage="explanation",
                    hypothesis_id=hyp.hypothesis_id,
                    grade="rejected",
                    reason="INVALID_CONTRARY_FACT_ID",
                    missing=missing_contrary,
                )
            )
            continue

        assumption = hyp.unresolved_assumption.strip().rstrip(".。!！;；,， ")
        check = hyp.discriminating_check.strip().rstrip(".。!！;；,， ")
        if (
            not assumption
            or assumption.casefold() in ("none", "n/a", "无", "-")
            or not check
            or check.casefold() in ("none", "n/a", "无", "-")
        ):
            decisions.append(
                dict(
                    stage="explanation",
                    hypothesis_id=hyp.hypothesis_id,
                    grade="rejected",
                    reason="MISSING_ASSUMPTION_OR_CHECK",
                )
            )
            continue

        if _asserts_unverified_root_cause(hyp.summary):
            decisions.append(
                dict(
                    stage="explanation",
                    hypothesis_id=hyp.hypothesis_id,
                    grade="rejected",
                    reason="UNVERIFIED_ROOT_CAUSE",
                )
            )
            continue

        cited_objs = [valid_facts[fid] for fid in [*hyp.supporting_fact_ids, *hyp.contrary_fact_ids]]
        if _alters_frozen_values(hyp.summary, rd_result, cited_objs):
            decisions.append(
                dict(
                    stage="explanation",
                    hypothesis_id=hyp.hypothesis_id,
                    grade="rejected",
                    reason="ALTERED_FACT_VALUE",
                )
            )
            continue

        # Collect exact mapped evidence_refs from the cited verified facts
        ev_refs: list[str] = []
        for fact in cited_objs:
            for sp in fact.evidence:
                mapped = f"{ref_map.get(sp.ref, sp.ref)}:cp:{sp.start}-{sp.end}"
                if mapped not in ev_refs:
                    ev_refs.append(mapped)
        if not ev_refs:
            decisions.append(
                dict(stage="explanation", hypothesis_id=hyp.hypothesis_id, grade="rejected", reason="INVALID_SPAN")
            )
            continue

        accepted_hyp = hyp.model_copy(
            update={
                "evidence_refs": ev_refs[:24],
                "status": "accepted",
                "reason": "VERIFIED_HYPOTHESIS",
            }
        )
        verified_hypotheses.append(accepted_hyp)
        decisions.append(
            dict(
                stage="explanation",
                hypothesis_id=hyp.hypothesis_id,
                grade="accepted",
                reason="VERIFIED_HYPOTHESIS",
            )
        )

    # Optionally accept a discriminating next_check only when safe and grounded
    refined_next_check: str | None = None
    if proposal.next_check:
        cand_next = proposal.next_check.strip()
        if (
            cand_next
            and len(cand_next) <= 512
            and not _asserts_unverified_root_cause(cand_next)
            and not _alters_frozen_values(cand_next, rd_result, list(valid_facts.values()))
        ):
            refined_next_check = cand_next

    return verified_hypotheses, refined_next_check, decisions
