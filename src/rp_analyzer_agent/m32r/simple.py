"""R-S simple deterministic extractor for explicit structured clearing logs.

Extracts only explicit structured formats (embedded JSON payloads, pipe/tab
tables with clear column headers, and explicit stable-ID clearing lines).
Arbitrary natural-language paraphrases are intentionally left unparsed so
model-led arms (R-B/R-C/R-D) can be measured fairly against R-S using the
same verification, domain-tool, and rendering pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
from typing import Any

from .contracts import (
    ContextFragment,
    EventKind,
    FieldObservation,
    InvestigationContext,
    LinkRelation,
    ProposalBundle,
    ProposedEvent,
    ProposedLink,
    SpanRef,
    normalize_newlines,
)

# ---------------------------------------------------------------------------
# Controlled token patterns for explicit structured formats
# ---------------------------------------------------------------------------

_PRICE_UNITS_PAT = r"points?|pts?|点|USD|HKD|CNY|CNH|RMB|EUR|GBP|JPY"
_LOTS_UNITS_PAT = r"lots?|手|张|contracts?|份"
_ALL_UNITS_PAT = rf"{_LOTS_UNITS_PAT}|{_PRICE_UNITS_PAT}"
_LEG_TOKEN_PAT = r"[A-Z][A-Z0-9_-]*\d+(?::[A-Z0-9]+(?::\d+)?|/[A-Za-z0-9]+)"
_REQ_TOKEN_PAT = r"(?:GU|REQ|[GK])\d+[A-Za-z0-9]*"

_TIME_RE = re.compile(r"\b(\d{2}:\d{2}(?::\d{2})?)\b")
_BUSINESS_DATE_RE = re.compile(
    r"(?:业务日|business\s+date|trade\s+date|as\s+of)\s*[:：=]?\s*(\d{4}-\d{2}-\d{2})",
    re.I,
)
_LEADING_DATE_RE = re.compile(r"^\s*(\d{4}-\d{2}-\d{2})\b")
_EXPIRY_DATE_RE = re.compile(
    r"(?:(?:合约)?到期日|expiry(?:\s+date)?|maturity(?:\s+date)?)\s*[:：=]?\s*(\d{4}-\d{2}-\d{2})",
    re.I,
)
_REQUEST_ID_RE = re.compile(rf"\b({_REQ_TOKEN_PAT})\b(?!:)")
_LABELED_REQUEST_ID_RE = re.compile(
    r'(?:\brequest(?:_id)?|申请(?:编号|号)?)\s*(?:[:：=]\s*|\s+)"?([A-Za-z][A-Za-z0-9_-]*\d[A-Za-z0-9_-]*)"?(?!:)',
    re.I,
)
_QUERY_SCOPE_REQ_RE = re.compile(
    r"(?:\bQuery\s+([A-Za-z][A-Za-z0-9]*\d[A-Za-z0-9]*)\s+result\b|"
    r"查询\s*([A-Za-z][A-Za-z0-9]*\d[A-Za-z0-9]*)\s*结果|"
    r"\bRESULT_QUERY::\s*scope=([A-Za-z][A-Za-z0-9]*\d[A-Za-z0-9]*)\b)",
    re.I,
)
_TRADE_SLASH_LEG_RE = re.compile(
    r"\b([A-Z][A-Z0-9_-]*\d+)/([A-Za-z0-9]+)(?:\s*(?:rev(?:ision)?\s*[:：=]?\s*|第\s*)(\d+)\s*版?)?",
    re.I,
)
_CLEARING_TRADE_RE = re.compile(r"\bclearing\s+trade\s+([A-Z][A-Z0-9_-]*\d+)\b", re.I)
_LINKED_TO_RE = re.compile(r"\blinked\s+to\s+([A-Z][A-Z0-9_-]*\d+)\b", re.I)
_COLON_LEG_RE = re.compile(r"\b([A-Z][A-Z0-9_-]*\d+:[A-Z0-9]+(?::\d+)?)\b")
_LEG_KW_RE = re.compile(r"\bleg\s+([A-Z][A-Z0-9:/_-]+)", re.I)
_REV_RE = re.compile(
    r"(?:\brev(?:ision)?\s*[:：=]?\s*(\d+)\b|第\s*(\d+)\s*版)",
    re.I,
)
_ACCOUNT_RE = re.compile(
    r"(?:\baccount|\bacct|账户)\s*[:：=]?\s*(?!expected\b|actual\b|observed\b|status\b|field\b|from\b|to\b)([A-Za-z0-9_-]+)",
    re.I,
)
_SERIES_RE = re.compile(
    r"(?:\bseries|\bcontract|(?:[A-Z]{2,6}\s*)?合约)\s*[:：=]?\s*([A-Z][A-Z0-9_-]+)",
    re.I,
)
_SIDE_RE = re.compile(r"\b(BUY|SELL)\b|(买入|卖出)")
_QTY_UNIT_RE = re.compile(
    rf"([+-]?\d+(?:\.\d+)?)\s*({_LOTS_UNITS_PAT})(?![A-Za-z0-9_])",
    re.I,
)
_PRICE_UNIT_RE = re.compile(
    rf"(?:(?:price|成交价|价格|at)\s*[:：=]?\s*([+-]?\d+(?:\.\d+)?)\s*({_PRICE_UNITS_PAT})?|"
    rf"([+-]?\d+(?:\.\d+)?)\s*({_PRICE_UNITS_PAT})(?![A-Za-z0-9_]))",
    re.I,
)
_FROM_TO_RE = re.compile(
    r"(?:\bfrom\s*=\s*([A-Za-z0-9_-]+)\s*(?:->|→)\s*to\s*=\s*([A-Za-z0-9_-]+)\b|"
    r"\b([A-Za-z0-9_-]+)\s+to\s+([A-Za-z0-9_-]+)\b|"
    r"\(\s*([A-Za-z0-9_-]+)\s*(?:->|→)\s*([A-Za-z0-9_-]+)\b|"
    r"由\s*([A-Za-z0-9_-]+)\s*(?:整腿)?转(?:给|至|到)\s*([A-Za-z0-9_-]+))",
    re.I,
)
_RECEIVER_RE = re.compile(
    r"(?:\breceiver|接收方)\s*(?:[:：=]\s*|\s+)([A-Za-z0-9_-]+)",
    re.I,
)
_DECISION_STATUS_RE = re.compile(r"\b(ACCEPTED|REJECTED|PENDING|EXPIRED)\b")
_BATCH_STATUS_WORDS = (
    "CHECKING_FAILED",
    "SCHEDULED",
    "WAITING",
    "PROCESSING",
    "SUSPENDED",
    "FAILED",
    "CANCELLED",
    "COMPLETED",
)
_BATCH_STATUS_RE = re.compile(r"\b(" + "|".join(_BATCH_STATUS_WORDS) + r")\b")
_CCD_HEADER_RE = re.compile(
    r"\bCCD\s+([A-Z]\d+)\s+(?:rev(?:ision)?\s*[:：=]?\s*(\d+))",
    re.I,
)
_CCD_TARGET_RE = re.compile(r"(?:目标|target|监测范围|scope)\s*[:：=]?\s*([A-Z]{2,6}(?:-[A-Z0-9]{2,8})?)\b", re.I)
_CHECK_NUM_RE = re.compile(r"(?:\bcheck\s*#?\s*(\d+)|第\s*(\d+)\s*轮|#(\d+))", re.I)
_BLOCKERS_RE = re.compile(
    r"(?:([A-Z]\d+)\s*/\s*)?([A-Z]{2,6}(?:-[A-Z0-9]{2,8})?)\s+check\s*#?(\d+)\s*[—–-]\s*blockers?\s*[:：]\s*(.+)$",
    re.I,
)
_INLINE_BLOCKERS_RE = re.compile(r"\(\s*blockers?\s*[:：]\s*([^)]+)\)", re.I)
_SOURCE_RESULT_MAPPING_RE = re.compile(
    rf"来源\s*({_LEG_TOKEN_PAT})(?:\s*(?:rev(?:ision)?\s*[:：=]?\s*|第\s*)(\d+)\s*版?)?"
    rf".*?结果\s*({_LEG_TOKEN_PAT})(?:\s*(?:rev(?:ision)?\s*[:：=]?\s*|第\s*)(\d+)\s*版?)?",
    re.I,
)
_EN_SOURCE_RESULT_RE = re.compile(
    rf"\bsource\s+({_LEG_TOKEN_PAT})(?:\s+rev(?:ision)?\s*[:：=]?\s*(\d+))?"
    rf"\s*(?:->|→)\s*result\s+({_LEG_TOKEN_PAT})(?:\s+rev(?:ision)?\s*[:：=]?\s*(\d+))?",
    re.I,
)
_ROW_COUNT_RE = re.compile(r"(?:(?:返回|returned)\s*(\d+)\s*(?:行|rows?|\(s\))|\brows\s*=\s*(\d+))", re.I)
_EN_ASSERT_FIELD_PAT = r"lots?|quantity|qty|price|account|series|side|status"
_ZH_ASSERT_FIELD_PAT = r"数量|手数|价格|账户|合约|方向|状态"
_ASSERT_FIELD_ALIAS_MAP: dict[str, str] = {
    "数量": "lots",
    "手数": "lots",
    "价格": "price",
    "账户": "account",
    "合约": "series",
    "方向": "side",
    "状态": "status",
    "lot": "lots",
    "lots": "lots",
    "quantity": "lots",
    "qty": "lots",
    "price": "price",
    "account": "account",
    "series": "series",
    "side": "side",
    "status": "status",
}
_EXP_ACT_EN_RE = re.compile(
    rf"(?:\b(?P<field_before>{_EN_ASSERT_FIELD_PAT})\s+)?"
    rf"\bexpected(?:\s+(?P<field_after>{_EN_ASSERT_FIELD_PAT}))?\s*(?:[:：=]\s*|\s+)(?P<exp_val>[A-Za-z0-9_+-]+(?:\.[0-9]+)?)(?:\s*(?P<exp_unit>{_ALL_UNITS_PAT}))?"
    r"(?:\s*(?:\([^)]*(?:\([^)]*\)[^)]*)*\)|（[^）]*）))?"
    rf"\s*[,;，；、|]?\s*(?:actual|observed)\s*(?:[:：=]\s*|\s+)(?P<act_val>[A-Za-z0-9_+-]+(?:\.[0-9]+)?)(?:\s*(?P<act_unit>{_ALL_UNITS_PAT}))?",
    re.I,
)
_EXP_ACT_ZH_RE = re.compile(
    rf"(?:(?P<field_before>{_ZH_ASSERT_FIELD_PAT})\s*(?:应为|预期(?:为)?)|"
    rf"(?:应为|预期(?:\s*(?P<field_after>{_ZH_ASSERT_FIELD_PAT}))?(?:为)?))"
    rf"\s*[:：=]?\s*(?P<exp_val>[A-Za-z0-9_+-]+(?:\.[0-9]+)?)\s*(?P<exp_unit>{_ALL_UNITS_PAT})?"
    r"(?:\s*(?:\([^)]*(?:\([^)]*\)[^)]*)*\)|（[^）]*）))?"
    rf"\s*[,;，；、|]?\s*(?:实测|实际(?:为)?)\s*[:：=]?\s*(?P<act_val>[A-Za-z0-9_+-]+(?:\.[0-9]+)?)\s*(?P<act_unit>{_ALL_UNITS_PAT})?",
    re.I,
)
_EXP_ONLY_EN_RE = re.compile(
    rf"(?:\b(?P<field_before>{_EN_ASSERT_FIELD_PAT})\s+)?"
    rf"\bexpected(?:\s+(?P<field_after>{_EN_ASSERT_FIELD_PAT}))?\s*(?:[:：=]\s*|\s+)(?P<exp_val>[A-Za-z0-9_+-]+(?:\.[0-9]+)?)(?:\s*(?P<exp_unit>{_ALL_UNITS_PAT}))?",
    re.I,
)
_EXP_ONLY_ZH_RE = re.compile(
    rf"(?:(?P<field_before>{_ZH_ASSERT_FIELD_PAT})\s*(?:应为|预期(?:为)?)|"
    rf"(?:应为|预期(?:\s*(?P<field_after>{_ZH_ASSERT_FIELD_PAT}))?(?:为)?))"
    rf"\s*[:：=]?\s*(?P<exp_val>[A-Za-z0-9_+-]+(?:\.[0-9]+)?)\s*(?P<exp_unit>{_ALL_UNITS_PAT})?",
    re.I,
)
_PLAN_PREFIX_RE = re.compile(r"^\s*(?:plan\s*:|计划\s*[:：]|todo\s*:|下一步计划\s*[:：])", re.I)
_OPENING_ROLLOVER_RE = re.compile(
    r"(?:"
    r"\b(?:clearing\s+)?rollover\b"
    r"|\bstart[- ]of[- ]day\b"
    r"|\bopening\s+(?:book(?:keeping)?|balance|position|rollover|snapshot|state|record|business\s+date)\b"
    r"|\bbookkeeping\b"
    r"|\bbook\s+revision\s+\d+\b"
    r"|换日|开盘簿记|开盘结转|日初簿记|日初开盘|日初结转|开盘账簿|账簿结转"
    r")",
    re.I,
)
_EXP_ORIGIN_RE = re.compile(
    r"(?:"
    r"预期(?P<zh_field>数量|手数|价格|值)?\s*(?:(?:来源|取自|取|源自|来自)(?:该行|原腿|选中腿|该原腿)?|按(?:该)?(?:原腿|选中腿))"
    r"|expected\s+(?:(?P<en_field>quantity|qty|lots?|price)\s+)?(?:from|derived\s+from|based\s+on|taken\s+from)"
    r")"
    rf"[^\n。.;；]*?(?<![A-Za-z0-9_:])(?P<val>[+-]?\d+(?:\.\d+)?)\s*(?P<unit>{_ALL_UNITS_PAT})(?![A-Za-z0-9_])",
    re.I,
)
_EXP_ORIGIN_PARAM_RE = re.compile(
    r"(?:"
    r"来源\s*[:：]\s*(?:原腿|选中腿|测试|配置|用例|参数(?:表|项|配置)?|source|test|config|param(?:eter)?)"
    r"|(?:(?:核对|测试|用例)?(?:参数|配置)表.{0,16}设定预期)"
    r"|(?:\b(?:test\s+config(?:uration)?|param(?:eter)?)(?:\s+table)?\s+sets?\s+expected\b)"
    r")",
    re.I,
)
_MISSING_CELL_TOKENS = frozenset({"", "-", "—", "n/a", "null", "none"})

# Canonical column header aliases for pipe/tab tables
_HEADER_ALIASES: dict[str, str] = {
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
    "blockers": "blockers",
    "source": "source",
    "result": "result",
    "expiry": "expiry_date",
    "expiry_date": "expiry_date",
    "到期日": "expiry_date",
    "business_date": "business_date",
    "业务日": "business_date",
}


@dataclass
class _LineSlice:
    ref: str
    text: str
    start: int
    end: int
    kind: str
    ingested_at: str | None = None

    def span(self, role_hint: str = "") -> SpanRef:
        return SpanRef(ref=self.ref, start=self.start, end=self.end, role_hint=role_hint)


@dataclass
class _TableContext:
    columns: list[str]
    delimiter: str
    header_span: SpanRef
    intro_span: SpanRef | None = None
    event_kind: EventKind = "novation"
    event_time: str | None = None
    request_id: str | None = None
    source_ids: dict[str, str] = field(default_factory=dict)
    result_ids: dict[str, str] = field(default_factory=dict)
    result_rev: str | None = None


@dataclass
class _QueryIntro:
    span: SpanRef
    event_time: str | None
    request_id: str | None
    row_count: int | None
    source_ids: dict[str, str]
    result_ids: dict[str, str]
    result_rev: str | None
    rows_seen: int = 0
    closed: bool = False


@dataclass
class _ExtractionState:
    business_date: str | None = None
    expiry_date: str | None = None
    default_series: str | None = None
    ccd_cycle: str | None = None
    ccd_revision: str | None = None
    ccd_target: str | None = None
    ccd_header_span: SpanRef | None = None
    pending_request_without_id: ProposedEvent | None = None
    pending_request_index: int | None = None
    pending_table_intro: tuple[SpanRef, str | None, EventKind] | None = None
    active_table: _TableContext | None = None
    active_query: _QueryIntro | None = None
    events: list[ProposedEvent] = field(default_factory=list)
    seq: int = 0

    def next_id(self, prefix: str) -> str:
        self.seq += 1
        return f"det_{prefix}_{self.seq}"


def _split_fragment_lines(fragment: ContextFragment) -> list[_LineSlice]:
    """Split a fragment into non-empty lines with exact Unicode half-open offsets."""
    normalized = normalize_newlines(fragment.text)
    slices: list[_LineSlice] = []
    pos = 0
    for raw_line in normalized.split("\n"):
        end = pos + len(raw_line)
        stripped = raw_line.strip()
        if stripped:
            ltrim = len(raw_line) - len(raw_line.lstrip())
            rtrim = len(raw_line) - len(raw_line.rstrip())
            slices.append(
                _LineSlice(
                    ref=fragment.ref,
                    text=stripped,
                    start=pos + ltrim,
                    end=end - rtrim,
                    kind=fragment.kind,
                    ingested_at=fragment.ingested_at,
                )
            )
        pos = end + 1
    return slices


def _extract_json_objects(text: str) -> list[tuple[dict[str, Any], int, int]]:
    """Find balanced top-level JSON objects embedded in a line."""
    found: list[tuple[dict[str, Any], int, int]] = []
    i = 0
    n = len(text)
    while i < n:
        if text[i] == "{":
            depth = 0
            in_str = False
            esc = False
            for j in range(i, n):
                ch = text[j]
                if in_str:
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == '"':
                        in_str = False
                else:
                    if ch == '"':
                        in_str = True
                    elif ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        if depth == 0:
                            candidate = text[i : j + 1]
                            try:
                                parsed = json.loads(candidate)
                                if isinstance(parsed, dict):
                                    found.append((parsed, i, j + 1))
                            except ValueError:
                                pass
                            i = j
                            break
        i += 1
    return found


def _canonical_side(raw: str) -> str:
    upper = raw.strip().upper()
    if upper in ("BUY", "买入", "买", "LONG"):
        return "BUY"
    if upper in ("SELL", "卖出", "卖", "SHORT"):
        return "SELL"
    return upper


def _parse_header_columns(line: str) -> tuple[list[str], str] | None:
    """Detect pipe- or tab-delimited table header lines with >= 3 recognized columns."""
    for delim in ("|", "\t"):
        if delim not in line:
            continue
        cells = [cell.strip() for cell in line.split(delim)]
        if cells and cells[0] == "":
            cells = cells[1:]
        if cells and cells[-1] == "":
            cells = cells[:-1]
        if len(cells) < 3:
            continue
        mapped: list[str] = []
        known = 0
        for cell in cells:
            key = _HEADER_ALIASES.get(cell.strip().casefold())
            if key:
                known += 1
                mapped.append(key)
            else:
                mapped.append(cell.strip().casefold())
        if known >= 3 and known / len(cells) >= 0.6:
            return mapped, delim
    return None


def _is_separator_row(line: str, delim: str) -> bool:
    if delim != "|":
        return False
    cells = [c.strip() for c in line.strip("|").split("|")]
    return bool(cells) and all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c)


def _split_table_row(line: str, delim: str) -> list[str]:
    cells = [c.strip() for c in line.split(delim)]
    if delim == "|" and cells and cells[0] == "":
        cells = cells[1:]
    if delim == "|" and cells and cells[-1] == "":
        cells = cells[:-1]
    return cells


def _update_scope_dates_and_header(line: _LineSlice, state: _ExtractionState) -> None:
    text = line.text
    if m := _BUSINESS_DATE_RE.search(text):
        state.business_date = m.group(1)
    elif (m := _LEADING_DATE_RE.search(text)) and not _EXPIRY_DATE_RE.match(text):
        state.business_date = m.group(1)
    if m := _EXPIRY_DATE_RE.search(text):
        state.expiry_date = m.group(1)
    if m := _SERIES_RE.search(text):
        cand = m.group(1)
        if cand.upper() not in ("EXPIRY", "DATE", "TO", "FROM"):
            state.default_series = cand
    if m := _CCD_HEADER_RE.search(text):
        state.ccd_cycle = m.group(1)
        state.ccd_revision = m.group(2)
        state.ccd_header_span = line.span("header")
        if tm := _CCD_TARGET_RE.search(text):
            state.ccd_target = tm.group(1).upper()


def _is_opening_rollover_line(text: str) -> bool:
    """Detect start-of-day / day-rollover bookkeeping lines that must never become readbacks."""
    return bool(_OPENING_ROLLOVER_RE.search(text))


def _is_expectation_origin_line(text: str) -> bool:
    """Detect lines explicitly stating expectation derivation or parameter-table origin (not assertions)."""
    return bool(_EXP_ORIGIN_RE.search(text) or _EXP_ORIGIN_PARAM_RE.search(text))


def _extract_request_id(text: str) -> str | None:
    """Extract an explicit Give-Up request ID (single- or multi-letter prefixes)."""
    if m := _LABELED_REQUEST_ID_RE.search(text):
        return m.group(1)
    if m := _QUERY_SCOPE_REQ_RE.search(text):
        return m.group(1) or m.group(2) or m.group(3)
    if m := _REQUEST_ID_RE.search(text):
        return m.group(1)
    return None


def _extract_from_to(text: str) -> tuple[str | None, str | None]:
    if ftm := _FROM_TO_RE.search(text):
        groups = ftm.groups()
        for idx in range(0, len(groups), 2):
            if groups[idx] and groups[idx + 1]:
                return groups[idx], groups[idx + 1]
    return None, None


def _split_leg_token(raw_leg: str) -> tuple[str, str]:
    """Split ``T17:B`` -> (``T17``, ``T17:B``), ``T17/L`` -> (``T17``, ``L``)."""
    if ":" in raw_leg:
        return raw_leg.split(":", 1)[0], raw_leg
    if "/" in raw_leg:
        tr, lg = raw_leg.split("/", 1)
        return tr, lg
    return raw_leg, raw_leg


def _extract_source_result_mapping(text: str) -> tuple[dict[str, str], dict[str, str], str | None]:
    """Parse explicit source->result leg mapping in either English arrow or Chinese form."""
    src_ids: dict[str, str] = {}
    res_ids: dict[str, str] = {}
    res_rev: str | None = None
    if sm_en := _EN_SOURCE_RESULT_RE.search(text):
        src_leg_tok, src_rv, res_leg_tok, res_rv = sm_en.group(1), sm_en.group(2), sm_en.group(3), sm_en.group(4)
        src_tr, src_lg = _split_leg_token(src_leg_tok)
        res_tr, res_lg = _split_leg_token(res_leg_tok)
        src_ids["source_trade"] = src_tr
        src_ids["source_leg"] = src_lg
        if src_rv:
            src_ids["source_rev"] = src_rv
        res_ids["trade"] = res_tr
        res_ids["leg"] = res_lg
        res_rev = res_rv
    elif sm_zh := _SOURCE_RESULT_MAPPING_RE.search(text):
        src_leg_tok, src_rv, res_leg_tok, res_rv = sm_zh.group(1), sm_zh.group(2), sm_zh.group(3), sm_zh.group(4)
        src_tr, src_lg = _split_leg_token(src_leg_tok)
        res_tr, res_lg = _split_leg_token(res_leg_tok)
        src_ids["source_trade"] = src_tr
        src_ids["source_leg"] = src_lg
        if src_rv:
            src_ids["source_rev"] = src_rv
        res_ids["trade"] = res_tr
        res_ids["leg"] = res_lg
        res_rev = res_rv
    return src_ids, res_ids, res_rev


def _parse_value_and_unit(raw: str) -> tuple[str, str | None]:
    raw = raw.strip()
    if m := re.fullmatch(
        rf"([+-]?\d+(?:\.\d+)?)\s*({_ALL_UNITS_PAT})",
        raw,
        re.I,
    ):
        return m.group(1), m.group(2)
    return raw, None


def _is_missing_cell(raw: str | None) -> bool:
    if raw is None:
        return True
    return raw.strip().casefold() in _MISSING_CELL_TOKENS


def _build_table_row_event(
    line: _LineSlice,
    cells: list[str],
    table: _TableContext,
    state: _ExtractionState,
) -> ProposedEvent | None:
    row_map = dict(zip(table.columns, cells, strict=False))
    spans: list[SpanRef] = []
    if table.intro_span is not None:
        spans.append(table.intro_span)
    spans.append(table.header_span)
    spans.append(line.span("row"))

    # CCD tabular row (target | check | time | status)
    if "target" in row_map and ("status" in row_map or "expected" in row_map or "actual" in row_map):
        target = row_map.get("target", "").strip().upper()
        if re.fullmatch(r"[A-Z]{2,6}", target):
            ccd_spans = list(spans)
            if state.ccd_header_span is not None and state.ccd_header_span not in ccd_spans:
                ccd_spans.insert(0, state.ccd_header_span)
            obj_ids: dict[str, str] = {"target": target}
            if state.ccd_cycle:
                obj_ids["cycle"] = state.ccd_cycle
            check_num = None
            if raw_chk := row_map.get("check_number"):
                if cm := re.search(r"(\d+)", raw_chk):
                    check_num = int(cm.group(1))
            ev_time = row_map.get("event_time") or table.event_time
            obs_at = row_map.get("observed_at") or line.ingested_at
            fields: list[FieldObservation] = []
            kind: EventKind = "batch_status"
            if raw_exp := row_map.get("expected"):
                kind = "assertion"
                fields.append(FieldObservation(name="status", value=raw_exp.strip().upper(), role="expected", evidence=spans))
            if raw_act := row_map.get("actual"):
                kind = "assertion"
                fields.append(FieldObservation(name="status", value=raw_act.strip().upper(), role="actual", evidence=spans))
            if raw_st := row_map.get("status"):
                fields.append(FieldObservation(name="status", value=raw_st.strip().upper(), role="observed", evidence=spans))
            if fields:
                return ProposedEvent(
                    event_id=state.next_id("tbl_ccd"),
                    kind=kind,
                    object_ids=obj_ids,
                    fields=fields,
                    event_time=ev_time,
                    observed_at=obs_at,
                    business_date=row_map.get("business_date") or state.business_date,
                    expiry_date=row_map.get("expiry_date") or state.expiry_date,
                    revision=row_map.get("revision") or state.ccd_revision,
                    check_number=check_num,
                    evidence=ccd_spans,
                )
            return None

    # Clearing trade / readback table row
    # Only inherit table-level query mapping if the row's own identity does not contradict it!
    row_req = row_map.get("request_id")
    row_tr = row_map.get("trade")
    row_lg = row_map.get("leg")
    same_target_as_table = True
    if not _is_missing_cell(row_req) and table.request_id and row_req != table.request_id:
        same_target_as_table = False
    if not _is_missing_cell(row_tr) and table.result_ids.get("trade") and row_tr != table.result_ids["trade"]:
        same_target_as_table = False
    if not _is_missing_cell(row_lg) and table.result_ids.get("leg") and row_lg != table.result_ids["leg"]:
        same_target_as_table = False

    obj_ids = {}
    if same_target_as_table:
        obj_ids.update(table.source_ids)
        obj_ids.update(table.result_ids)
        if table.request_id:
            obj_ids["request_id"] = table.request_id
    for key in ("trade", "clearing_trade", "leg", "account", "series", "request_id", "sender", "receiver"):
        val = row_map.get(key)
        if not _is_missing_cell(val):
            obj_ids[key] = val.strip()
    raw_rev = row_map.get("revision")
    rev = raw_rev.strip() if not _is_missing_cell(raw_rev) else (table.result_rev if same_target_as_table else None)
    role = "readback" if table.event_kind == "readback" else "observed"
    fields = []
    if not _is_missing_cell(val := row_map.get("account")):
        fields.append(FieldObservation(name="account", value=val.strip(), role=role, evidence=spans))
    if not _is_missing_cell(val := row_map.get("series")):
        fields.append(FieldObservation(name="series", value=val.strip(), role=role, evidence=spans))
    if not _is_missing_cell(val := row_map.get("side")):
        fields.append(FieldObservation(name="side", value=_canonical_side(val), role=role, evidence=spans))
    if not _is_missing_cell(val := row_map.get("lots")):
        num, unit = _parse_value_and_unit(val)
        fields.append(FieldObservation(name="lots", value=num, unit=unit or "lots", role=role, evidence=spans))
    if not _is_missing_cell(val := row_map.get("price")):
        num, unit = _parse_value_and_unit(val)
        # Do NOT fabricate "points" when table header/cell specifies NO unit!
        fields.append(FieldObservation(name="price", value=num, unit=unit, role=role, evidence=spans))
    if not _is_missing_cell(val := row_map.get("status")):
        fields.append(FieldObservation(name="status", value=val.strip().upper(), role=role, evidence=spans))
    if not fields and not obj_ids:
        return None
    return ProposedEvent(
        event_id=state.next_id("tbl"),
        kind=table.event_kind,
        object_ids=obj_ids,
        fields=fields,
        event_time=row_map.get("event_time") or table.event_time,
        observed_at=row_map.get("observed_at") or line.ingested_at,
        business_date=row_map.get("business_date") or state.business_date,
        expiry_date=row_map.get("expiry_date") or state.expiry_date,
        revision=rev,
        evidence=spans,
    )


def _extract_inline_row_fields(text: str, spans: list[SpanRef], role: str) -> tuple[dict[str, str], list[FieldObservation]]:
    """Parse structured inline key-value pipe rows like `account B | series SIM-IF | BUY | 7 lots | 125 points`."""
    obj_ids: dict[str, str] = {}
    fields: list[FieldObservation] = []
    if m := _ACCOUNT_RE.search(text):
        obj_ids["account"] = m.group(1)
        fields.append(FieldObservation(name="account", value=m.group(1), role=role, evidence=spans))
    if m := _SERIES_RE.search(text):
        cand = m.group(1)
        if cand.upper() not in ("EXPIRY", "DATE"):
            obj_ids["series"] = cand
            fields.append(FieldObservation(name="series", value=cand, role=role, evidence=spans))
    if m := _SIDE_RE.search(text):
        side = _canonical_side(m.group(1) or m.group(2))
        fields.append(FieldObservation(name="side", value=side, role=role, evidence=spans))
    if m := _QTY_UNIT_RE.search(text):
        fields.append(FieldObservation(name="lots", value=m.group(1), unit=m.group(2), role=role, evidence=spans))
    if m := _PRICE_UNIT_RE.search(text):
        val = m.group(1) or m.group(3)
        # Preserve literal unit when stated; keep unit=None when unstated (never guess points!).
        unit = m.group(2) or m.group(4)
        if val is not None:
            fields.append(FieldObservation(name="price", value=val, unit=unit, role=role, evidence=spans))
    return obj_ids, fields


def _extract_trade_leg_rev(text: str) -> tuple[dict[str, str], str | None]:
    obj_ids: dict[str, str] = {}
    rev: str | None = None
    if m := _CLEARING_TRADE_RE.search(text):
        obj_ids["clearing_trade"] = m.group(1)
    if m := _TRADE_SLASH_LEG_RE.search(text):
        obj_ids["trade"] = m.group(1)
        obj_ids["leg"] = m.group(2)
        if m.group(3):
            rev = m.group(3)
    if m := _COLON_LEG_RE.search(text):
        obj_ids["leg"] = m.group(1)
        obj_ids.setdefault("trade", m.group(1).split(":", 1)[0])
    elif "leg" not in obj_ids:
        if m := _LEG_KW_RE.search(text):
            obj_ids["leg"] = m.group(1)
    if rev is None:
        if m := _REV_RE.search(text):
            rev = m.group(1) or m.group(2)
    return obj_ids, rev


def _try_parse_ccd_segment(
    segment: str,
    ref: str,
    seg_start: int,
    seg_end: int,
    ingested_at: str | None,
    state: _ExtractionState,
    inherited_time: str | None = None,
    inherited_time_span: SpanRef | None = None,
) -> ProposedEvent | None:
    """Parse one explicit CCD status, blocker, or assertion segment."""
    span = SpanRef(ref=ref, start=seg_start, end=seg_end)
    ev_spans: list[SpanRef] = []
    if state.ccd_header_span is not None:
        ev_spans.append(state.ccd_header_span)
    own_time = m.group(1) if (m := _TIME_RE.search(segment)) else None
    ev_time = own_time or inherited_time
    if own_time is None and inherited_time_span is not None:
        ev_spans.append(inherited_time_span)
    ev_spans.append(span)

    # Blockers line: `C9 / IF check #7 — blockers: TIME, FO:CHECKING_FAILED` or `blockers: none`
    if bm := _BLOCKERS_RE.search(segment):
        cycle = bm.group(1) or state.ccd_cycle
        target = bm.group(2).upper()
        check_num = int(bm.group(3))
        raw_items = bm.group(4).strip().rstrip(".。")
        items = [x.strip() for x in raw_items.split(",") if x.strip()]
        obj_ids = {"target": target}
        if cycle:
            obj_ids["cycle"] = cycle
        fields = [
            FieldObservation(name="blocker", value=item, role="observed", evidence=[span])
            for item in items
        ]
        return ProposedEvent(
            event_id=state.next_id("ccd_blk"),
            kind="batch_blockers",
            object_ids=obj_ids,
            fields=fields,
            event_time=ev_time,
            observed_at=ingested_at,
            business_date=state.business_date,
            expiry_date=state.expiry_date,
            revision=state.ccd_revision,
            check_number=check_num,
            evidence=ev_spans,
        )

    # Match CCD subject (hyphenated or simple product code preceding `check #N` or declared target)
    if re.search(r"give[- ]?up|novation|成交转出|clearing\s+trade|合约", segment, re.I):
        return None
    subj_match = re.search(r"\b([A-Z]{2,6}(?:-[A-Z0-9]{2,8})?)\s+check\s*#?\d+", segment)
    if not subj_match:
        allowed_targets = {"IF", "FO"}
        if state.ccd_target:
            allowed_targets.add(state.ccd_target)
        subj_match = re.search(
            r"(?<![A-Za-z0-9-])(" + "|".join(sorted(allowed_targets, key=len, reverse=True)) + r")(?![A-Za-z0-9-])",
            segment,
        )
    if not subj_match:
        return None
    target = subj_match.group(1).upper()

    check_num = None
    if cm := _CHECK_NUM_RE.search(segment):
        check_num = int(cm.group(1) or cm.group(2) or cm.group(3))

    obj_ids = {"target": target}
    if state.ccd_cycle:
        obj_ids["cycle"] = state.ccd_cycle

    # Also capture inline parenthetical blockers `(blockers: TIME, FO-SEP:SCHEDULED)` as a companion event
    if ibm := _INLINE_BLOCKERS_RE.search(segment):
        raw_items = ibm.group(1).strip().rstrip(".。")
        items = [x.strip() for x in raw_items.split(",") if x.strip()]
        if items and check_num is not None:
            state.events.append(
                ProposedEvent(
                    event_id=state.next_id("ccd_blk"),
                    kind="batch_blockers",
                    object_ids=dict(obj_ids),
                    fields=[FieldObservation(name="blocker", value=it, role="observed", evidence=[span]) for it in items],
                    event_time=ev_time,
                    observed_at=ingested_at,
                    business_date=state.business_date,
                    expiry_date=state.expiry_date,
                    revision=state.ccd_revision,
                    check_number=check_num,
                    evidence=list(ev_spans),
                )
            )

    # CCD assertion: `expected X actual Y`
    if am := _EXP_ACT_EN_RE.search(segment):
        exp_val, act_val = am.group("exp_val").upper(), am.group("act_val").upper()
        if exp_val in _BATCH_STATUS_WORDS or act_val in _BATCH_STATUS_WORDS:
            fields = [
                FieldObservation(name="status", value=exp_val, role="expected", evidence=[span]),
                FieldObservation(name="status", value=act_val, role="actual", evidence=[span]),
            ]
            return ProposedEvent(
                event_id=state.next_id("ccd_assert"),
                kind="assertion",
                object_ids=obj_ids,
                fields=fields,
                event_time=ev_time,
                observed_at=ingested_at,
                business_date=state.business_date,
                expiry_date=state.expiry_date,
                revision=state.ccd_revision,
                check_number=check_num,
                evidence=ev_spans,
            )

    # CCD observed status: `17:14 IF check #7 returned WAITING.` or `FO CHECKING_FAILED`
    if sm := _BATCH_STATUS_RE.search(segment):
        status = sm.group(1).upper()
        return ProposedEvent(
            event_id=state.next_id("ccd_stat"),
            kind="batch_status",
            object_ids=obj_ids,
            fields=[FieldObservation(name="status", value=status, role="observed", evidence=[span])],
            event_time=ev_time,
            observed_at=ingested_at,
            business_date=state.business_date,
            expiry_date=state.expiry_date,
            revision=state.ccd_revision,
            check_number=check_num,
            evidence=ev_spans,
        )
    return None


def _build_standalone_json_event(
    payload: dict[str, Any],
    span: SpanRef,
    ev_time: str | None,
    ingested_at: str | None,
    state: _ExtractionState,
) -> ProposedEvent | None:
    """Parse an explicit standalone JSON object carrying clearing fields."""
    obj_ids: dict[str, str] = {}
    for src_key, dst_key in (
        ("request", "request_id"),
        ("request_id", "request_id"),
        ("trade", "trade"),
        ("clearing_trade", "clearing_trade"),
        ("leg", "leg"),
        ("from", "sender"),
        ("sender", "sender"),
        ("to", "receiver"),
        ("receiver", "receiver"),
        ("account", "account"),
        ("series", "series"),
        ("source_trade", "source_trade"),
        ("source_leg", "source_leg"),
        ("source_rev", "source_rev"),
        ("target", "target"),
        ("cycle", "cycle"),
    ):
        if payload.get(src_key) is not None:
            obj_ids[dst_key] = str(payload[src_key])
    rev = None
    for k in ("rev", "revision", "version"):
        if payload.get(k) is not None:
            rev = str(payload[k])
            break
    fields: list[FieldObservation] = []
    kind: EventKind | None = None
    raw_status = payload.get("status") or payload.get("decision")
    if raw_status is not None:
        st = str(raw_status).upper()
        if st in ("ACCEPTED", "REJECTED"):
            kind = "decision"
        elif st == "EXPIRED":
            kind = "expiry"
        elif st == "PENDING":
            kind = "acknowledgement"
        elif st in _BATCH_STATUS_WORDS:
            kind = "batch_status"
        fields.append(FieldObservation(name="status", value=st, role="observed", evidence=[span]))
    if kind is None:
        if "from" in payload or "to" in payload or "sender" in payload:
            kind = "request"
        elif any(k in payload for k in ("lots", "quantity", "price", "account")):
            kind = "readback" if ("request" in payload or "request_id" in payload or "source_trade" in payload) else "novation"
    if kind is None:
        return None
    role = "readback" if kind == "readback" else "observed"
    if payload.get("account") is not None:
        fields.append(FieldObservation(name="account", value=str(payload["account"]), role=role, evidence=[span]))
    if payload.get("series") is not None:
        fields.append(FieldObservation(name="series", value=str(payload["series"]), role=role, evidence=[span]))
    if payload.get("side") is not None:
        fields.append(FieldObservation(name="side", value=_canonical_side(str(payload["side"])), role=role, evidence=[span]))
    if payload.get("lots") is not None or payload.get("quantity") is not None:
        val = str(payload.get("lots") if payload.get("lots") is not None else payload.get("quantity"))
        unit = str(payload["unit"]) if payload.get("unit") is not None else "lots"
        fields.append(FieldObservation(name="lots", value=val, unit=unit, role=role, evidence=[span]))
    if payload.get("price") is not None:
        unit = str(payload["price_unit"]) if payload.get("price_unit") is not None else None
        fields.append(FieldObservation(name="price", value=str(payload["price"]), unit=unit, role=role, evidence=[span]))
    if not fields and not obj_ids:
        return None
    return ProposedEvent(
        event_id=state.next_id("json"),
        kind=kind,
        object_ids=obj_ids,
        fields=fields,
        event_time=str(payload["event_time"]) if payload.get("event_time") else ev_time,
        observed_at=str(payload["observed_at"]) if payload.get("observed_at") else ingested_at,
        business_date=str(payload["business_date"]) if payload.get("business_date") else state.business_date,
        expiry_date=str(payload["expiry_date"]) if payload.get("expiry_date") else state.expiry_date,
        revision=rev,
        evidence=[span],
    )


def _parse_explicit_line(line: _LineSlice, state: _ExtractionState) -> None:
    """Parse one structured non-table line into explicit business events."""
    text = line.text
    span = line.span()
    ev_time = m.group(1) if (m := _TIME_RE.search(text)) else None
    _update_scope_dates_and_header(line, state)

    # 1. Explicit Plan lines -> kind="plan" (never a completed business action)
    if _PLAN_PREFIX_RE.match(text):
        state.active_query = None
        state.active_table = None
        req_id = _extract_request_id(text)
        state.events.append(
            ProposedEvent(
                event_id=state.next_id("plan"),
                kind="plan",
                object_ids={"request_id": req_id} if req_id else {},
                fields=[FieldObservation(name="note", value=text[:120], role="observed", evidence=[span])],
                event_time=ev_time,
                observed_at=line.ingested_at,
                business_date=state.business_date,
                expiry_date=state.expiry_date,
                evidence=[span],
            )
        )
        return

    # 1b. Opening rollover / start-of-day bookkeeping -> NEVER a Give-Up result readback!
    if _is_opening_rollover_line(text):
        state.active_query = None
        state.active_table = None
        return

    # 2. Active query intro followed by inline pipe row(s) (`account B | series SIM-IF | BUY | 7 lots | 125 points`
    #    or `request G1 | source T17:B rev 1 -> result T17:B rev 2 | ...`)
    is_non_query_row = bool(
        re.match(
            r"^\s*(?:\d{2}:\d{2}(?::\d{2})?\s+)?(?:ASSERTION_|GIVE_SUBMIT::|TAKE_DECISION::|GIVE_RECEIPT::|NOVATION_INPUT::|SPLIT_OUTPUT::|APT_COMBINED::|RESULT_QUERY::)",
            text,
            re.I,
        )
        or _EXP_ACT_EN_RE.search(text)
        or _EXP_ACT_ZH_RE.search(text)
    )
    if state.active_query is not None and not state.active_query.closed and "|" in text and not is_non_query_row:
        if not _parse_header_columns(text):
            q = state.active_query
            spans = [q.span, line.span("row")]
            inline_ids, inline_fields = _extract_inline_row_fields(text, spans, role="readback")
            if inline_fields:
                is_adjacent_row = bool(re.match(r"^\s*adjacent\s+leg\b", text, re.I))
                row_req = None if is_adjacent_row else _extract_request_id(text)
                inherits_query_scope = (
                    not is_adjacent_row
                    and (row_req is None or q.request_id is None or row_req == q.request_id)
                )
                obj_ids: dict[str, str] = {}
                row_rev: str | None = None
                if inherits_query_scope:
                    obj_ids.update(q.source_ids)
                    obj_ids.update(q.result_ids)
                    row_rev = q.result_rev

                src_ids, res_ids, mapped_rev = _extract_source_result_mapping(text)
                if src_ids or res_ids:
                    obj_ids.update(src_ids)
                    obj_ids.update(res_ids)
                    if mapped_rev is not None:
                        row_rev = mapped_rev
                else:
                    row_ids, extracted_rev = _extract_trade_leg_rev(text)
                    obj_ids.update({k: v for k, v in row_ids.items() if k not in obj_ids})
                    if extracted_rev is not None:
                        row_rev = extracted_rev
                if row_req:
                    obj_ids["request_id"] = row_req
                elif inherits_query_scope and q.request_id:
                    obj_ids["request_id"] = q.request_id
                obj_ids.update(inline_ids)
                state.events.append(
                    ProposedEvent(
                        event_id=state.next_id("readback"),
                        kind="readback",
                        object_ids=obj_ids,
                        fields=inline_fields,
                        event_time=ev_time or q.event_time,
                        observed_at=line.ingested_at,
                        business_date=state.business_date,
                        expiry_date=state.expiry_date,
                        revision=row_rev,
                        evidence=spans,
                    )
                )
                q.rows_seen += 1
                if q.row_count is not None and q.rows_seen >= q.row_count:
                    q.closed = True
                return
    elif state.active_query is not None and not state.active_query.closed and not _parse_header_columns(text):
        state.active_query.closed = True

    # 3. Table header detection
    if header := _parse_header_columns(text):
        cols, delim = header
        intro_span: SpanRef | None = None
        ev_kind: EventKind = "novation"
        q_time: str | None = None
        req_id: str | None = None
        src_ids: dict[str, str] = {}
        res_ids: dict[str, str] = {}
        res_rev: str | None = None
        if state.active_query is not None and not state.active_query.closed:
            q = state.active_query
            intro_span = q.span
            ev_kind = "readback"
            q_time = q.event_time
            req_id = q.request_id
            src_ids = dict(q.source_ids)
            res_ids = dict(q.result_ids)
            res_rev = q.result_rev
            q.closed = True
        elif state.pending_table_intro is not None:
            intro_span, q_time, ev_kind = state.pending_table_intro
            state.pending_table_intro = None
        elif "target" in cols and "status" in cols:
            ev_kind = "batch_status"
        state.active_table = _TableContext(
            columns=cols,
            delimiter=delim,
            header_span=line.span("header"),
            intro_span=intro_span,
            event_kind=ev_kind,
            event_time=q_time,
            request_id=req_id,
            source_ids=src_ids,
            result_ids=res_ids,
            result_rev=res_rev,
        )
        return

    # 4. Active table continuation
    if state.active_table is not None:
        tbl = state.active_table
        if _is_separator_row(text, tbl.delimiter):
            return
        if tbl.delimiter in text:
            cells = _split_table_row(text, tbl.delimiter)
            if len(cells) == len(tbl.columns):
                ev = _build_table_row_event(line, cells, tbl, state)
                if ev is not None:
                    state.events.append(ev)
                    return
        # Line does not match active table layout -> close active table
        state.active_table = None

    # 5. Embedded JSON objects on this line
    json_objs = _extract_json_objects(text)

    # 6. Explicit closing query / GIVE_EXPIRED -> ALWAYS kind="expiry", role="observed" (Fixes D04!)
    if (
        re.search(r"\bGIVE_EXPIRED\b", text)
        or (
            re.search(r"收市|期末查询|closing\s+query|end-of-day\s+close", text, re.I)
            and re.search(r"\bEXPIRED\b", text)
        )
    ):
        req_id = _extract_request_id(text)
        if req_id:
            state.events.append(
                ProposedEvent(
                    event_id=state.next_id("expiry"),
                    kind="expiry",
                    object_ids={"request_id": req_id},
                    fields=[FieldObservation(name="status", value="EXPIRED", role="observed", evidence=[span])],
                    event_time=ev_time,
                    observed_at=line.ingested_at,
                    business_date=state.business_date,
                    expiry_date=state.expiry_date,
                    evidence=[span],
                )
            )
            return

    # 7. Explicit Decision receipt / GIVE_RECEIPT
    if re.search(r"\b(?:GIVE_RECEIPT|Decision\s+receipt)\b", text, re.I):
        obj_ids: dict[str, str] = {}
        status: str | None = None
        rev: str | None = None
        for payload, _, _ in json_objs:
            if req := payload.get("request") or payload.get("request_id"):
                obj_ids["request_id"] = str(req)
            if rcv := payload.get("receiver") or payload.get("to"):
                obj_ids["receiver"] = str(rcv)
            if st := payload.get("status") or payload.get("decision"):
                status = str(st).upper()
            if r := payload.get("result_rev") or payload.get("rev") or payload.get("revision"):
                rev = str(r)
            if leg := payload.get("leg"):
                obj_ids["leg"] = str(leg)
            if tr := payload.get("trade"):
                obj_ids["trade"] = str(tr)
        if "request_id" not in obj_ids:
            if req_id := _extract_request_id(text):
                obj_ids["request_id"] = req_id
        if "receiver" not in obj_ids:
            if rcvm := _RECEIVER_RE.search(text):
                obj_ids["receiver"] = rcvm.group(1)
        if status is None:
            if sm := _DECISION_STATUS_RE.search(text):
                status = sm.group(1).upper()
        if rev is None:
            if rvm := _REV_RE.search(text):
                rev = rvm.group(1) or rvm.group(2)
        if obj_ids.get("request_id") and status:
            kind: EventKind = "expiry" if status == "EXPIRED" else "decision"
            state.events.append(
                ProposedEvent(
                    event_id=state.next_id("decision"),
                    kind=kind,
                    object_ids=obj_ids,
                    fields=[FieldObservation(name="status", value=status, role="observed", evidence=[span])],
                    event_time=ev_time,
                    observed_at=line.ingested_at,
                    business_date=state.business_date,
                    expiry_date=state.expiry_date,
                    revision=rev,
                    evidence=[span],
                )
            )
            return

    # 8. Explicit Snapshot (`G1 10:00 snapshot ACCEPTED`, `G1 20:00 snapshot EXPIRED`)
    if re.search(r"\bsnapshot\b", text, re.I) and (req_id := _extract_request_id(text)):
        if sm := _DECISION_STATUS_RE.search(text):
            status = sm.group(1).upper()
            kind = "expiry" if status == "EXPIRED" else ("acknowledgement" if status == "PENDING" else "decision")
            state.events.append(
                ProposedEvent(
                    event_id=state.next_id("snap"),
                    kind=kind,
                    object_ids={"request_id": req_id},
                    fields=[FieldObservation(name="status", value=status, role="observed", evidence=[span])],
                    event_time=ev_time,
                    observed_at=line.ingested_at,
                    business_date=state.business_date,
                    expiry_date=state.expiry_date,
                    evidence=[span],
                )
            )
            return

    # 9. Explicit Take-Up request / instruction (instruction/plan, NOT decision confirmation!)
    if re.search(r"\bTake-Up\s+(?:request|instruction)\b|\bTAKE_DECISION::", text, re.I):
        obj_ids = {}
        if req_id := _extract_request_id(text):
            obj_ids["request_id"] = req_id
        if rcvm := _RECEIVER_RE.search(text):
            obj_ids["receiver"] = rcvm.group(1)
        elif bm := re.search(r"[，,]\s*([A-Za-z0-9_-]+)\s*选择", text):
            obj_ids["receiver"] = bm.group(1)
        fields = []
        if dm := re.search(r"\b(ACCEPT|REJECT)\b", text):
            fields.append(
                FieldObservation(
                    name="intended_decision",
                    value=dm.group(1),
                    role="observed",
                    source_role="take_up_request",
                    evidence=[span],
                )
            )
        state.events.append(
            ProposedEvent(
                event_id=state.next_id("takeup_req"),
                kind="plan",
                object_ids=obj_ids,
                fields=fields,
                event_time=ev_time,
                observed_at=line.ingested_at,
                business_date=state.business_date,
                expiry_date=state.expiry_date,
                evidence=[span],
            )
        )
        return

    # 10. Explicit Result Query intro OR standalone explicit mapping line:
    #     - `10:10 查询 G1 结果...` / `10:10 Query GU101 result...` / `RESULT_QUERY:: ...`
    #     - `request G1 | source T17:B rev 1 -> result T17:B rev 2` (inline row OR header before table)
    if (
        re.search(
            r"查询\s*[A-Za-z][A-Za-z0-9]*\d+[A-Za-z0-9]*\s*结果|查询结果.*返回\s*\d+\s*行|"
            r"\bResult\s+query\b|\bRESULT_QUERY::|\bQuery\s+[A-Za-z][A-Za-z0-9]*\d+[A-Za-z0-9]*\s+result\b|"
            r"\bQuery\s+clearing\s+(?:result|positions)\b|\bClearing\s+query\s+returned\b",
            text,
            re.I,
        )
        or _EN_SOURCE_RESULT_RE.search(text)
    ):
        req_id = _extract_request_id(text)
        row_count: int | None = None
        if rcm := _ROW_COUNT_RE.search(text):
            raw_cnt = rcm.group(1) or rcm.group(2)
            if raw_cnt is not None:
                row_count = int(raw_cnt)
        src_ids, res_ids, res_rev = _extract_source_result_mapping(text)
        if not src_ids and not res_ids:
            # Handle result-only without source mapping (e.g. "删除映射" contrast!)
            if rm2 := re.search(
                rf"结果\s*({_LEG_TOKEN_PAT})(?:\s*(?:rev(?:ision)?\s*[:：=]?\s*|第\s*)(\d+)\s*版?)?",
                text,
                re.I,
            ):
                r_tr, r_lg = _split_leg_token(rm2.group(1))
                res_ids["trade"] = r_tr
                res_ids["leg"] = r_lg
                res_rev = rm2.group(2)
        if "|" in text and row_count != 0:
            inline_ids, inline_fields = _extract_inline_row_fields(text, [span], role="readback")
            if inline_fields:
                row_ids, extracted_rev = _extract_trade_leg_rev(text)
                obj_ids = dict(src_ids)
                obj_ids.update(res_ids)
                for k, v in row_ids.items():
                    obj_ids.setdefault(k, v)
                obj_ids.update(inline_ids)
                if req_id and "no rev" not in text.lower() and "unlinked" not in text.lower():
                    obj_ids["request_id"] = req_id
                state.events.append(
                    ProposedEvent(
                        event_id=state.next_id("readback"),
                        kind="readback",
                        object_ids=obj_ids,
                        fields=inline_fields,
                        event_time=ev_time,
                        observed_at=line.ingested_at,
                        business_date=state.business_date,
                        expiry_date=state.expiry_date,
                        revision=res_rev or extracted_rev,
                        evidence=[span],
                    )
                )
                return
        if row_count == 0:
            obj_ids = dict(src_ids)
            obj_ids.update(res_ids)
            if req_id:
                obj_ids["request_id"] = req_id
            state.events.append(
                ProposedEvent(
                    event_id=state.next_id("readback_empty"),
                    kind="readback",
                    object_ids=obj_ids,
                    fields=[FieldObservation(name="row_count", value="0", role="readback", evidence=[span])],
                    event_time=ev_time,
                    observed_at=line.ingested_at,
                    business_date=state.business_date,
                    expiry_date=state.expiry_date,
                    revision=res_rev,
                    evidence=[span],
                )
            )
            state.active_query = None
            return
        state.active_query = _QueryIntro(
            span=line.span("context"),
            event_time=ev_time,
            request_id=req_id,
            row_count=row_count,
            source_ids=src_ids,
            result_ids=res_ids,
            result_rev=res_rev,
        )
        return

    # 11. Explicit Assertion (`expected ... actual ...`, `核对 ... 应为 ... 实测 ...`, or expected-only assertion)
    en_exp_act_matches = list(_EXP_ACT_EN_RE.finditer(text))
    zh_exp_act_matches = list(_EXP_ACT_ZH_RE.finditer(text))
    has_exp_act = bool(en_exp_act_matches or zh_exp_act_matches)
    has_exp_only = (
        not has_exp_act
        and not _is_expectation_origin_line(text)
        and not re.search(r"(?:^|\s)(?:Selected\b|选中|选取)", text, re.I)
        and not re.search(r"参数表|设定预期", text, re.I)
        and (line.kind == "assertion" or bool(re.search(r"核对|\b(?:assertion|verification|check\s+(?:failed|passed))\b", text, re.I)))
        and bool(_EXP_ONLY_EN_RE.search(text) or _EXP_ONLY_ZH_RE.search(text))
    )
    if has_exp_act or has_exp_only:
        # Check CCD assertion first (may be merged with another line, already split by \n)
        if has_exp_act and re.search(r"check\s*#?\d+|" + "|".join(_BATCH_STATUS_WORDS), text):
            if ccd_ev := _try_parse_ccd_segment(text, line.ref, line.start, line.end, line.ingested_at, state):
                state.events.append(ccd_ev)
                return

        obj_ids, rev = _extract_trade_leg_rev(text)
        if req_id := _extract_request_id(text):
            obj_ids["request_id"] = req_id
        if am := _ACCOUNT_RE.search(text):
            obj_ids["account"] = am.group(1)
        if sm := _SERIES_RE.search(text):
            if sm.group(1).upper() not in ("EXPIRY", "DATE"):
                obj_ids["series"] = sm.group(1)

        fields: list[FieldObservation] = []
        if en_exp_act_matches or zh_exp_act_matches:
            ordered_matches = sorted(
                [*en_exp_act_matches, *zh_exp_act_matches],
                key=lambda m: (m.start(), m.end()),
            )
            multi_clause = len(ordered_matches) > 1
            seen_field_roles: set[tuple[str, str, str]] = set()
            for m in ordered_matches:
                raw_hint = m.group("field_before") or m.group("field_after") or ""
                exp_val = m.group("exp_val")
                exp_unit = m.group("exp_unit")
                act_val = m.group("act_val")
                act_unit = m.group("act_unit")
                clause_text = m.group(0) if multi_clause else text
                field_name = _ASSERT_FIELD_ALIAS_MAP.get(
                    raw_hint.casefold(),
                    _infer_assertion_field_name(clause_text, exp_val, act_val, exp_unit or act_unit),
                )
                clause_span = (
                    SpanRef(ref=line.ref, start=line.start + m.start(), end=line.start + m.end())
                    if multi_clause
                    else span
                )
                exp_key = (field_name, "expected", exp_val)
                if exp_key not in seen_field_roles:
                    seen_field_roles.add(exp_key)
                    fields.append(
                        FieldObservation(
                            name=field_name,
                            value=exp_val,
                            unit=exp_unit,
                            role="expected",
                            evidence=[clause_span],
                        )
                    )
                act_key = (field_name, "actual", act_val)
                if act_key not in seen_field_roles:
                    seen_field_roles.add(act_key)
                    fields.append(
                        FieldObservation(
                            name=field_name,
                            value=act_val,
                            unit=act_unit,
                            role="actual",
                            evidence=[clause_span],
                        )
                    )
        else:
            eo_matches = sorted(
                [*_EXP_ONLY_EN_RE.finditer(text), *_EXP_ONLY_ZH_RE.finditer(text)],
                key=lambda m: (m.start(), m.end()),
            )
            multi_eo = len(eo_matches) > 1
            seen_eo: set[tuple[str, str]] = set()
            for m in eo_matches:
                raw_hint = m.group("field_before") or m.group("field_after") or ""
                exp_val = m.group("exp_val")
                exp_unit = m.group("exp_unit")
                clause_text = m.group(0) if multi_eo else text
                field_name = _ASSERT_FIELD_ALIAS_MAP.get(
                    raw_hint.casefold(),
                    _infer_assertion_field_name(clause_text, exp_val, "", exp_unit),
                )
                clause_span = (
                    SpanRef(ref=line.ref, start=line.start + m.start(), end=line.start + m.end())
                    if multi_eo
                    else span
                )
                if (field_name, exp_val) not in seen_eo:
                    seen_eo.add((field_name, exp_val))
                    fields.append(
                        FieldObservation(
                            name=field_name,
                            value=exp_val,
                            unit=exp_unit,
                            role="expected",
                            evidence=[clause_span],
                        )
                    )
        if fields:
            state.events.append(
                ProposedEvent(
                    event_id=state.next_id("assert"),
                    kind="assertion",
                    object_ids=obj_ids,
                    fields=fields,
                    event_time=ev_time,
                    observed_at=line.ingested_at,
                    business_date=state.business_date,
                    expiry_date=state.expiry_date,
                    revision=rev,
                    evidence=[span],
                )
            )
            return

    # 12. Explicit Give-Up request &/or Acknowledgement (product-agnostic!)
    extracted_req_id = _extract_request_id(text)
    if (
        re.search(r"\bGive-Up\s+request\b|\bGIVE_SUBMIT::", text, re.I)
        or (
            re.search(r"\b[A-Z]{2,6}\s+give-up\b", text, re.I)
            and not re.search(r"\bTrade\s+Give-Up\b", text, re.I)
            and bool(extracted_req_id or _FROM_TO_RE.search(text) or json_objs)
        )
        or (
            extracted_req_id
            and re.search(r"accepted\s+for\s+processing|registered|\bPENDING\b|已受理|已登记", text, re.I)
        )
    ):
        has_ack = bool(re.search(r"accepted\s+for\s+processing|registered|\bPENDING\b|已受理|已登记", text, re.I))
        has_req_details = bool(
            re.search(r"\bGive-Up\b(?!\s+response)|\bGIVE_SUBMIT::|\bleg\b", text, re.I)
            or _FROM_TO_RE.search(text)
            or any("from" in obj or "to" in obj or "trade" in obj for obj, _, _ in json_objs)
        )
        obj_ids, rev = _extract_trade_leg_rev(text)
        for payload, _, _ in json_objs:
            if tr := payload.get("trade"):
                obj_ids["trade"] = str(tr)
            if lg := payload.get("leg"):
                obj_ids["leg"] = str(lg)
            if rv := payload.get("rev") or payload.get("revision"):
                rev = str(rv)
            if frm := payload.get("from") or payload.get("sender"):
                obj_ids["sender"] = str(frm)
            if to := payload.get("to") or payload.get("receiver"):
                obj_ids["receiver"] = str(to)
            if req := payload.get("request") or payload.get("request_id"):
                obj_ids["request_id"] = str(req)
        if "request_id" not in obj_ids and extracted_req_id:
            obj_ids["request_id"] = extracted_req_id
        if "sender" not in obj_ids or "receiver" not in obj_ids:
            frm, to = _extract_from_to(text)
            if frm:
                obj_ids.setdefault("sender", frm)
            if to:
                obj_ids.setdefault("receiver", to)

        # Case A: Response assigns G1 to an immediately preceding Give-Up request without request_id
        if has_ack and not has_req_details and obj_ids.get("request_id") and state.pending_request_without_id is not None:
            prev = state.pending_request_without_id
            prev_idx = state.pending_request_index
            merged_ids = dict(prev.object_ids)
            merged_ids["request_id"] = obj_ids["request_id"]
            merged_spans = list(prev.evidence) + [line.span("response")]
            updated_req = prev.model_copy(update={"object_ids": merged_ids, "evidence": merged_spans})
            if prev_idx is not None:
                state.events[prev_idx] = updated_req
            state.pending_request_without_id = None
            state.pending_request_index = None

        if has_req_details:
            req_fields: list[FieldObservation] = []
            if qm := _QTY_UNIT_RE.search(text):
                req_fields.append(FieldObservation(name="lots", value=qm.group(1), unit=qm.group(2), role="observed", evidence=[span]))
            req_ev = ProposedEvent(
                event_id=state.next_id("req"),
                kind="request",
                object_ids=obj_ids,
                fields=req_fields,
                event_time=ev_time,
                observed_at=line.ingested_at,
                business_date=state.business_date,
                expiry_date=state.expiry_date,
                revision=rev,
                evidence=[span],
            )
            state.events.append(req_ev)
            if "request_id" not in obj_ids:
                state.pending_request_without_id = req_ev
                state.pending_request_index = len(state.events) - 1
            else:
                state.pending_request_without_id = None
                state.pending_request_index = None

        if has_ack and obj_ids.get("request_id"):
            ack_fields: list[FieldObservation] = []
            if re.search(r"\bPENDING\b", text):
                ack_fields.append(FieldObservation(name="status", value="PENDING", role="observed", evidence=[span]))
            if re.search(r"accepted\s+for\s+processing|已受理", text, re.I):
                ack_fields.append(FieldObservation(name="ack", value="accepted for processing", role="observed", evidence=[span]))
            elif re.search(r"\bregistered\b|已登记", text, re.I):
                ack_fields.append(FieldObservation(name="ack", value="registered", role="observed", evidence=[span]))
            state.events.append(
                ProposedEvent(
                    event_id=state.next_id("ack"),
                    kind="acknowledgement",
                    object_ids={"request_id": obj_ids["request_id"]},
                    fields=ack_fields,
                    event_time=ev_time,
                    observed_at=line.ingested_at,
                    business_date=state.business_date,
                    expiry_date=state.expiry_date,
                    evidence=[span],
                )
            )
            return
        if has_req_details:
            return

    # 13. Explicit Selection (`选中 T17/L 第 1 版...` / `选取原腿 T17/L 第 1 版...` / `Selected CT1 leg M6:B:1 ...`)
    if re.search(r"(?:^|\s)(?:Selected\b|选中|选取)", text, re.I):
        obj_ids, rev = _extract_trade_leg_rev(text)
        frm, to = _extract_from_to(text)
        if frm and to:
            obj_ids["sender"] = frm
            obj_ids["receiver"] = to
        inline_ids, inline_fields = _extract_inline_row_fields(text, [span], role="observed")
        obj_ids.update({k: v for k, v in inline_ids.items() if k not in obj_ids})
        fields = list(inline_fields)
        if eom := _EXP_ORIGIN_RE.search(text):
            eo_hint = (eom.group("zh_field") or eom.group("en_field") or "").lower()
            eo_val = eom.group("val")
            eo_unit = eom.group("unit") or "lots"
            eo_field = (
                "price"
                if eo_hint in ("price", "价格") or re.fullmatch(_PRICE_UNITS_PAT, eo_unit, re.I)
                else "lots"
            )
            fields.append(
                FieldObservation(
                    name=eo_field,
                    value=eo_val,
                    unit=eo_unit,
                    role="expected_origin",
                    source_role="selected_leg",
                    evidence=[span],
                )
            )
        state.events.append(
            ProposedEvent(
                event_id=state.next_id("sel"),
                kind="selection",
                object_ids=obj_ids,
                fields=fields,
                event_time=ev_time,
                observed_at=line.ingested_at,
                business_date=state.business_date,
                expiry_date=state.expiry_date,
                revision=rev,
                evidence=[span],
            )
        )
        return

    # 14. Explicit Result readback single line:
    #     - `10:10 Result clearing trade CT2 linked to CT1 via G1 account B BUY 7 lots at 125`
    #     - `09:14 G1 leg M6:B:1 revision 2 account B BUY 7 lots at 125`
    if (
        re.search(r"\bResult\b", text, re.I)
        or (
            extracted_req_id
            and (_COLON_LEG_RE.search(text) or _TRADE_SLASH_LEG_RE.search(text) or _CLEARING_TRADE_RE.search(text))
            and _ACCOUNT_RE.search(text)
        )
    ):
        obj_ids, rev = _extract_trade_leg_rev(text)
        if extracted_req_id:
            obj_ids["request_id"] = extracted_req_id
        if lm := _LINKED_TO_RE.search(text):
            obj_ids["source_clearing_trade"] = lm.group(1)
        inline_ids, inline_fields = _extract_inline_row_fields(text, [span], role="readback")
        obj_ids.update({k: v for k, v in inline_ids.items() if k not in obj_ids})
        if inline_fields:
            state.events.append(
                ProposedEvent(
                    event_id=state.next_id("readback"),
                    kind="readback",
                    object_ids=obj_ids,
                    fields=inline_fields,
                    event_time=ev_time,
                    observed_at=line.ingested_at,
                    business_date=state.business_date,
                    expiry_date=state.expiry_date,
                    revision=rev,
                    evidence=[span],
                )
            )
            return

    # 15. Explicit Novation / Clearing trade line (non-table)
    if re.search(r"\bNovation\b|\bclearing\s+trade\b", text, re.I):
        if re.search(r"返回\s+clearing\s+trades|clearing\s+trades\s*[:：]?$", text, re.I):
            state.pending_table_intro = (line.span("context"), ev_time, "novation")
            return
        obj_ids, rev = _extract_trade_leg_rev(text)
        if nm := re.search(r"\bNovation\s+(?:trade\s+|请求|request|response)?\s*([A-Z][A-Z0-9_-]*\d+)\b", text, re.I):
            obj_ids.setdefault("trade", nm.group(1))
        inline_ids, inline_fields = _extract_inline_row_fields(text, [span], role="observed")
        obj_ids.update({k: v for k, v in inline_ids.items() if k not in obj_ids})
        if inline_fields or obj_ids:
            state.events.append(
                ProposedEvent(
                    event_id=state.next_id("nov"),
                    kind="novation",
                    object_ids=obj_ids,
                    fields=inline_fields,
                    event_time=ev_time,
                    observed_at=line.ingested_at,
                    business_date=state.business_date,
                    expiry_date=state.expiry_date,
                    revision=rev,
                    evidence=[span],
                )
            )
            return

    # 16. Explicit standalone JSON payload with recognized clearing keys
    if json_objs:
        for payload, j_start, j_end in json_objs:
            j_span = SpanRef(ref=line.ref, start=line.start + j_start, end=line.start + j_end)
            j_ev = _build_standalone_json_event(payload, j_span, ev_time, line.ingested_at, state)
            if j_ev is not None:
                state.events.append(j_ev)
        if any(
            set(obj) & {"request", "request_id", "trade", "clearing_trade", "leg", "lots", "quantity", "status"}
            for obj, _, _ in json_objs
        ):
            return

    # 17. Explicit CCD single or pipe-split mixed segments (`17:14 IF check #7 WAITING | FO CHECKING_FAILED`)
    if _BLOCKERS_RE.search(text) or (
        (
            _BATCH_STATUS_RE.search(text)
            or _CHECK_NUM_RE.search(text)
        )
        and not re.search(r"give[- ]?up|novation|成交转出|clearing\s+trade|合约|业务日.*CCD", text, re.I)
    ):
        if ("|" in text or ";" in text) and not _BLOCKERS_RE.search(text):
            sep = ";" if ";" in text and "|" not in text else "|"
            # Split pipe- or semicolon-separated mixed segments preserving exact offsets
            leading_time_span: SpanRef | None = None
            if tm := _TIME_RE.match(text):
                leading_time_span = SpanRef(
                    ref=line.ref,
                    start=line.start + tm.start(1),
                    end=line.start + tm.end(1),
                    role_hint="context",
                )
            cursor = 0
            for part in text.split(sep):
                part_len = len(part)
                stripped = part.strip()
                if stripped:
                    ltrim = len(part) - len(part.lstrip())
                    rtrim = len(part) - len(part.rstrip())
                    s_start = line.start + cursor + ltrim
                    s_end = line.start + cursor + part_len - rtrim
                    if ev := _try_parse_ccd_segment(
                        stripped,
                        line.ref,
                        s_start,
                        s_end,
                        line.ingested_at,
                        state,
                        inherited_time=ev_time if leading_time_span else None,
                        inherited_time_span=leading_time_span,
                    ):
                        state.events.append(ev)
                cursor += part_len + 1
            return
        if ev := _try_parse_ccd_segment(text, line.ref, line.start, line.end, line.ingested_at, state):
            state.events.append(ev)
            return


def _infer_assertion_field_name(text: str, exp_val: str, act_val: str, unit: str | None) -> str:
    if unit and re.fullmatch(_LOTS_UNITS_PAT, unit, re.I):
        return "lots"
    if unit and re.fullmatch(_PRICE_UNITS_PAT, unit, re.I):
        return "price"
    if re.search(r"\b(quantity|lots)\b|数量|手数", text, re.I):
        return "lots"
    if re.search(r"\bprice\b|价格", text, re.I):
        return "price"
    if exp_val.upper() in ("ACCEPTED", "REJECTED", "PENDING", "EXPIRED") or act_val.upper() in (
        "ACCEPTED",
        "REJECTED",
        "PENDING",
        "EXPIRED",
    ):
        return "status"
    if exp_val.upper() in _BATCH_STATUS_WORDS or act_val.upper() in _BATCH_STATUS_WORDS:
        return "status"
    if re.search(r"\baccount\b|账户", text, re.I) and not re.search(r"\b(quantity|lots|price)\b", text, re.I):
        return "account"
    return "value"


def _same_leg_identity(a: ProposedEvent, b: ProposedEvent) -> bool:
    """Check whether two events explicitly share the same leg identity without conflict."""
    a_ct, b_ct = a.object_ids.get("clearing_trade"), b.object_ids.get("clearing_trade")
    a_tr, b_tr = a.object_ids.get("trade"), b.object_ids.get("trade")
    a_lg, b_lg = a.object_ids.get("leg"), b.object_ids.get("leg")
    if a_ct and b_ct and a_ct != b_ct:
        return False
    if a_tr and b_tr and a_tr != b_tr:
        return False
    if a_lg and b_lg and a_lg != b_lg:
        return False
    if a.revision and b.revision and a.revision != b.revision:
        return False
    # Need at least one concrete shared key
    if a_lg and b_lg and a_lg == b_lg:
        if a_tr and b_tr:
            return a_tr == b_tr
        return True
    if a_ct and b_ct and a_ct == b_ct:
        return True
    return False


def _propose_deterministic_links(events: list[ProposedEvent]) -> list[ProposedLink]:
    """Propose candidate links ONLY where explicit stable IDs connect two events."""
    links: list[ProposedLink] = []
    seq = 0

    def add_link(
        from_ev: ProposedEvent,
        to_ev: ProposedEvent,
        relation: LinkRelation,
        *,
        alternatives: list[str] | None = None,
        missing_keys: list[str] | None = None,
    ) -> None:
        nonlocal seq
        seq += 1
        spans = list(dict.fromkeys([*from_ev.evidence[:4], *to_ev.evidence[:4]]))[:8]
        links.append(
            ProposedLink(
                link_id=f"det_link_{seq}",
                from_event=from_ev.event_id,
                to_event=to_ev.event_id,
                relation=relation,
                evidence=spans,
                alternatives=alternatives or [],
                missing_keys=missing_keys or [],
            )
        )

    novations = [e for e in events if e.kind == "novation"]
    selections = [e for e in events if e.kind == "selection"]
    requests = [e for e in events if e.kind == "request"]
    receipts = [e for e in events if e.kind in ("decision", "acknowledgement", "expiry")]
    readbacks = [e for e in events if e.kind == "readback"]
    assertions = [e for e in events if e.kind == "assertion"]
    batch_stats = [e for e in events if e.kind == "batch_status"]
    batch_blks = [e for e in events if e.kind == "batch_blockers"]

    # 1. selection -> novation (`selected_leg`)
    for sel in selections:
        matches = [nov for nov in novations if _same_leg_identity(sel, nov)]
        if len(matches) == 1:
            add_link(sel, matches[0], "selected_leg")
            if any(f.role == "expected_origin" for f in sel.fields):
                add_link(sel, matches[0], "expectation_from_leg")

    # 2. request -> selection or novation (`request_for_leg`)
    for req in requests:
        sel_matches = [sel for sel in selections if _same_leg_identity(req, sel)]
        if len(sel_matches) == 1:
            add_link(req, sel_matches[0], "request_for_leg")
            continue
        nov_matches = [nov for nov in novations if _same_leg_identity(req, nov)]
        if len(nov_matches) == 1:
            add_link(req, nov_matches[0], "request_for_leg")

    # 3. receipt (decision / acknowledgement / expiry) -> request (`receipt_for_request`)
    for rcp in receipts:
        req_id = rcp.object_ids.get("request_id")
        if not req_id:
            continue
        req_matches = [req for req in requests if req.object_ids.get("request_id") == req_id]
        if len(req_matches) == 1:
            add_link(rcp, req_matches[0], "receipt_for_request")
        elif len(req_matches) > 1:
            add_link(
                rcp,
                req_matches[0],
                "receipt_for_request",
                alternatives=[m.event_id for m in req_matches],
                missing_keys=["unique_request_registration"],
            )

    # 4. readback -> request (`result_for_request`) & readback -> source leg (`result_revision_of`)
    for rb in readbacks:
        req_id = rb.object_ids.get("request_id")
        if req_id:
            req_matches = [req for req in requests if req.object_ids.get("request_id") == req_id]
            if len(req_matches) == 1:
                add_link(rb, req_matches[0], "result_for_request")

        # Explicit source mapping: `来源 T17/L rev 1` or `linked to CT1`
        src_tr = rb.object_ids.get("source_trade")
        src_lg = rb.object_ids.get("source_leg")
        src_rev = rb.object_ids.get("source_rev")
        src_ct = rb.object_ids.get("source_clearing_trade")
        if src_tr or src_lg or src_ct:
            src_matches = []
            for nov in novations:
                if src_ct and nov.object_ids.get("clearing_trade") == src_ct:
                    src_matches.append(nov)
                elif (
                    src_tr
                    and src_lg
                    and nov.object_ids.get("trade") == src_tr
                    and nov.object_ids.get("leg") == src_lg
                    and (not src_rev or not nov.revision or nov.revision == src_rev)
                ):
                    src_matches.append(nov)
            if len(src_matches) == 1:
                add_link(rb, src_matches[0], "result_revision_of")
        elif req_id and rb.object_ids.get("leg") and rb.revision:
            # Same-leg explicit revision progression tied to explicit request_id (e.g. M6:B:1 rev 1 -> rev 2 via G1)
            src_matches = [
                nov
                for nov in novations
                if nov.object_ids.get("leg") == rb.object_ids.get("leg")
                and (not rb.object_ids.get("trade") or not nov.object_ids.get("trade") or nov.object_ids.get("trade") == rb.object_ids.get("trade"))
                and nov.revision
                and nov.revision != rb.revision
            ]
            if len(src_matches) == 1:
                add_link(rb, src_matches[0], "result_revision_of")

    # 5. assertion -> readback (`assertion_for_result`) or request (`assertion_for_request`)
    for ast in assertions:
        if ast.object_ids.get("target"):
            continue
        is_status_only = all(f.name == "status" for f in ast.fields)
        if not is_status_only:
            rb_matches = [
                rb
                for rb in readbacks
                if not any(f.name == "row_count" and f.value == "0" for f in rb.fields)
                and _assertion_matches_readback(ast, rb)
            ]
            if len(rb_matches) == 1:
                add_link(ast, rb_matches[0], "assertion_for_result")
            elif len(rb_matches) > 1:
                add_link(
                    ast,
                    rb_matches[0],
                    "assertion_for_result",
                    alternatives=[m.event_id for m in rb_matches],
                    missing_keys=["unique_result_row"],
                )
        if req_id := ast.object_ids.get("request_id"):
            req_matches = [req for req in requests if req.object_ids.get("request_id") == req_id]
            if len(req_matches) == 1:
                add_link(ast, req_matches[0], "assertion_for_request")

    # 6. batch_blockers -> batch_status (`blocker_for_check`)
    for blk in batch_blks:
        matches = [
            st
            for st in batch_stats
            if st.object_ids.get("target") == blk.object_ids.get("target")
            and st.check_number is not None
            and st.check_number == blk.check_number
            and (
                not blk.object_ids.get("cycle")
                or not st.object_ids.get("cycle")
                or blk.object_ids.get("cycle") == st.object_ids.get("cycle")
            )
        ]
        if len(matches) == 1:
            add_link(blk, matches[0], "blocker_for_check")

    return links


def _assertion_matches_readback(ast: ProposedEvent, rb: ProposedEvent) -> bool:
    """Match an assertion to a readback by stable identity keys (never by tested field values!)."""
    ast_ct, rb_ct = ast.object_ids.get("clearing_trade"), rb.object_ids.get("clearing_trade")
    ast_tr, rb_tr = ast.object_ids.get("trade"), rb.object_ids.get("trade")
    ast_lg, rb_lg = ast.object_ids.get("leg"), rb.object_ids.get("leg")
    ast_req, rb_req = ast.object_ids.get("request_id"), rb.object_ids.get("request_id")

    if ast_ct and rb_ct and ast_ct != rb_ct:
        return False
    if ast_tr and rb_tr and ast_tr != rb_tr:
        return False
    if ast_lg and rb_lg and ast_lg != rb_lg:
        return False
    if ast_req and rb_req and ast_req != rb_req:
        return False
    if ast.revision and rb.revision and ast.revision != rb.revision:
        return False

    # Require at least one explicit positive identity match
    if ast_ct and rb_ct and ast_ct == rb_ct:
        return True
    if ast_tr and rb_tr and ast_lg and rb_lg and ast_tr == rb_tr and ast_lg == rb_lg:
        return True
    if ast_lg and rb_lg and ast_lg == rb_lg and (not ast_tr or not rb_tr):
        return True
    if ast_req and rb_req and ast_req == rb_req:
        return True
    return False


def extract_structured(context: InvestigationContext) -> ProposalBundle:
    """Extract explicit structured events and stable-ID links from authorized context."""
    state = _ExtractionState()
    for fragment in context.fragments:
        if fragment.kind == "step":
            # Step titles may carry scope dates/headers, not observations.
            for line in _split_fragment_lines(fragment):
                _update_scope_dates_and_header(line, state)
            continue
        for line in _split_fragment_lines(fragment):
            _parse_explicit_line(line, state)
    links = _propose_deterministic_links(state.events)
    return ProposalBundle(events=state.events, links=links)
