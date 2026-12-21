"""Extract explicit comparisons, names and process observations without a provider."""

from decimal import Decimal, InvalidOperation
import json
import re

from . import scope
from .contract import INSTRUCTION, Visible, is_plan

NUMBER = r"[-+−]?\d+(?:,\d{3})*(?:\.\d+)?"
UNIT = r"HKD|USD|CNY|RMB|港元|港币|张|股|shares?|lots?|contracts?|points?"
STATUS = r"\b(?:PENDING|EXPIRED|ACCEPTED|REJECTED|CONFIRMED|EFFECTIVE|WAITING|READY|FAILED|COMPLETED|RELEASED|PAID|SETTLED|PASSED|BLOCKED|OPEN|CLOSED|DONE|SUCCESS|RUNNING|WAIT|PASS|FAIL|CHECKING_FAILED|PROCESSING|DELAY|UNKNOWN|YES|NO)\b"
FIELDS = {"expected": r"expected?|expectation|should(?: be)?|want(?:ed)?|exp|target|预期|期望|应为|应得",
          "actual": r"actual(?:ly)?|observed|received|got|saw|seen|found|was|act|实测|实际|实得|实见|读到|结果"}
FIELDS["expected"] += r"|expect"
ACCOUNT = r"\b(?:[A-Z]\w*-(?:HOUSE|CLIENT|OMNI|ACCT)\w*|ACCT[-_][A-Z\d_-]+)\b"
SUBJECT = re.compile(ACCOUNT + r"|\b(?i:account|acct|source|owner|账户|账号)\s*[=:：]?\s+([A-Z][\w-]{0,29})\b")
PHASE = re.compile(r"\b(?:check #\d+|R\d+\s+revision\s+\d+|rev(?:ision)?[=: #]*\d+|R\d+|T[+-]\d+|\d\d:\d\d(?::\d\d)?)\b", re.I)
PREDICATES = {
    "accepted": r"\baccepted\b|已受理|受理成功",
    "confirmed": r"\bconfirmed\b|已确认",
    "effective": r"\b(?:effective|transferred|paid|settled)\b|已生效|已移仓|已支付",
    "request": r"\b(?:requested|submitted|submit|give up|exercise|sent)\b|申请|提交|请求",
}
NEGATED = re.compile(r"\b(?:not|no|never|without|unconfirmed|cannot|would|could|planned|(?-i:if)|awaiting|unpaid)\b|未|尚无|没有|计划|不能", re.I)


def number(value):
    try:
        if re.fullmatch(NUMBER, value):
            return Decimal(value.replace("−", "-").replace(",", ""))
    except InvalidOperation:
        pass
    return None


def unit_name(value):
    return {"港币": "HKD", "港元": "HKD", "张": "lots", "lot": "lots", "contracts": "lots",
            "contract": "lots", "股": "shares", "share": "shares"}.get(value.lower(), value.upper()
            if value.upper() in ("HKD", "CNY", "USD", "RMB") else value.lower())


def subject(text):
    if found := SUBJECT.search(text):
        return found.group(1) or found.group()
    if leg := re.search(r"\b(?:stock|(?:fractional )?cash) leg(?: for)? \d+:\d+\b", text, re.I):
        return leg[0]
    if transfer := re.search(r"\bG\d+\b", text):
        return transfer[0]
    if match := re.search(r"\b\d+:\d+\b(?!:)", text):
        if not re.fullmatch(r"\d\d:\d\d", match[0]) and not re.search(r"\d\d:\d\d:\d\d", text):
            return match[0]
    return next((word for word in ("IF", "FO", "CCD", "VA", "Give-Up", "Exercise", "cash", "shares")
                 if re.search(r"(?<!\w)" + word + r"(?!\w)", text, re.I)), "")


def phase(text):
    if scope.check(text):
        return scope.check(text)
    for pattern in (r"\bcheck #\d+\b", PHASE):
        if found := re.search(pattern, text):
            return found.group()
    return ""


def role_name(text):
    return next((r for r, term in FIELDS.items() if re.fullmatch(term, text.strip(), re.I)), None)


def measurement(value, default=""):
    found = re.fullmatch(rf"\s*({UNIT})?\s*({NUMBER}|{STATUS})\s*({UNIT})?\s*", str(value), re.I)
    if found and not (found[1] and found[3] and found[1].lower() != found[3].lower()):
        return found[2], found[1] or found[3] or default
    return None


def table_rows(text, *, required_columns=None):
    header = None
    for line in text.splitlines():
        if "|" not in line and "\t" not in line:
            continue
        cells = [x.strip() for x in re.split(r"[|\t]", line.strip().strip("|"))]
        if (required_columns <= set(cells) if required_columns else any(role_name(c) for c in cells)):
            header = cells
        elif header and len(cells) == len(header) and len(set(header)) == len(header):
            yield dict(zip(header, cells))


def comparisons(text):
    """Only recognize named fields. Preserve the row identity of tabular observations."""
    rows = list(table_rows(text))
    if re.search(r"\b(?:expected|actual)=", text, re.I):
        fields = re.split(r"\s+/\s+(?=\w+=)|::\s*", text)
        row = dict(group.split("=", 1) for group in fields if "=" in group)
        if row:
            rows.append(row)
    if "{" in text:
        try:
            obj, _ = json.JSONDecoder().raw_decode(text[text.index("{"):])
            if isinstance(obj, dict) and "assertion" not in obj:
                rows.append(obj)
        except (ValueError, RecursionError):
            pass
    for row in rows:
        fields = {k.lower(): str(v) for k, v in row.items()}
        owner = next((fields[k] for k in ("account", "acct", "subject", "batch", "账户") if k in fields), "")
        for key, value in fields.items():
            if role := role_name(key):
                result = measurement(value, fields.get("unit", fields.get("currency", "")))
                if result:
                    value, unit = result
                    yield role, value, "" if unit.lower() == "status" else unit, owner
    if rows or re.search(r'"assertion"\s*:', text):
        return
    for role, term in FIELDS.items():
        pattern = rf"(?<![A-Za-z])(?:{term})(?![a-z])[\s.'\"=:：>~]*(?:is |of |为)?\s*({UNIT})?\s*({NUMBER}|{STATUS})(?![\d.]\d)\s*({UNIT})?"
        for m in re.finditer(pattern, text, re.I):
            if NEGATED.search(text[max(0,m.start()-9):m.start()]):
                continue
            unit = m[1] or m[3]
            if not unit and number(m[2]) is not None:
                # One printed measurement can apply to both terms of the comparison.
                units = set(re.findall(rf"(?<![A-Za-z])(?:{UNIT})(?![A-Za-z])", text, re.I))
                if len(units) == 1:
                    unit, = units
            yield role, m[2], unit or "", ""


def span(ref, text):
    return dict(ref=ref, start=0, end=len(text))


def explicit(visible: Visible) -> list[dict]:
    """A literal baseline. No grading code, lookup by fixture ID or model answer."""
    rows = []
    if not visible.fragments:
        return rows
    names = {s for f in visible.fragments if not is_plan(f) and (s := subject(f.text)) and re.fullmatch(ACCOUNT, s)}
    sole = next(iter(names)) if len(names) == 1 else ""
    support = next((span(f.ref, f.text) for f in visible.fragments if not is_plan(f) and sole and sole in f.text), None)

    def add(role, who, value, unit="", when="", extra=None):
        if value and who:
            rows.append(dict(role=role, subject=who, value=value, unit=unit, phase=when,
                             evidence=[cite] + ([extra] if extra and extra != cite else [])))

    cite = span("scenario", visible.scenario)
    add("intent", subject(visible.scenario) or "test", visible.scenario)
    for f in visible.fragments:
        text = f.text
        if is_plan(f) or INSTRUCTION.search(text):
            continue
        cite = span(f.ref, text)
        who = subject(text) or sole
        extra = support if who == sole and who not in text else None
        date = re.search(r"(?:business (?:day|date)|biz(?: date)?|业务日|交易日)\s*[=:：]?\s*(\d{4}-\d\d-\d\d)", text, re.I)
        if date:
            add("entity", "business date", date[1])
        for name in re.findall(ACCOUNT, text):
            add("entity", "account", name)
        for name in re.findall(r"\bSIM-[A-Z0-9-]+\b", text):
            add("entity", "series", name)
        if m := re.search(r"(?:\btest(?:er)?|测试端).{0,38}?\b(V\d+)\b", text, re.I):
            add("observed", "test quote", m[1])
        for role, value, unit, owner in comparisons(text):
            if scope.check(text) and (task := scope.TASK.search(text)):
                who = task[0]
            add(role, owner or who or "assertion", value, unit, phase(text), extra)
        if f.kind == "assertion" or any(True for _ in comparisons(text)):
            continue
        opening = re.search(r"\b([A-Z]) (?:held|holds) (\d+) (?:long |short |adjusted )?(?:[A-Z]{2,5} )?(lots?|contracts?)\b", text)
        if opening:
            add("before", opening[1], opening[2], opening[3])
        direction = re.search(r"\b([A-Z]) to ([A-Z])\b", text)
        cash = re.search(rf"(fractional cash for \d+:\d+) is ({NUMBER}) ({UNIT}) from ([A-Z] to [A-Z])\b", text, re.I)
        if cash and direction:
            add("observed", cash[1], cash[2], cash[3], "from "+cash[4])
        size = re.search(rf"\b({NUMBER}) (shares? per contract)\b", text, re.I)
        if size:
            add("observed", size[2], size[1], size[2].split()[0])
        if scope.scoped(f):
            rows.extend(scope.bound_events(visible, f))
            continue
        for match in re.finditer(STATUS, text):
            if match[0] in ("PAID", "SETTLED") and not who:
                continue
            add("observed", who or "status", match[0], "", phase(text), extra)
        for role, term in PREDICATES.items():
            if (m := re.search(term, text, re.I)) and not NEGATED.search(text):
                if role == "request" and re.fullmatch(r"exercise", m[0], re.I) and f.kind != "request":
                    continue
                amount = re.search(rf"({NUMBER})\s*(?:of those )?({UNIT})\b", text, re.I)
                if role == "request" and amount:
                    route = re.search(r"\bfrom [A-Z] to [A-Z]\b", text)
                    add(role, who or "request", amount[1], amount[2], route[0] if route else phase(text), extra)
                else:
                    add(role, who or "request", m[0], "", phase(text), extra)
        for match in re.finditer(rf"(?:before|initial|opened|原有|初始)[^\n]{{0,40}}?({NUMBER})\s*(lots?|张|shares?|股)\b", text, re.I):
            add("before", who, match[1], match[2], phase(text), extra)
        if m := re.search(r"(?:[Bb]locked by|[Bb]lockers?(?: for .{1,30}? were)?|阻塞项)[ :=：\[]+([A-Z][A-Z0-9_:, -]+)", text):
            add("blocked_by", who, m[1], "", phase(text), extra)
    return rows
