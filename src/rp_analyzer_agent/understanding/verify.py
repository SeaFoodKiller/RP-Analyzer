"""Support requires a location, an observation role and a consistent business scope."""

from decimal import localcontext
import json
import re

from .baseline import (
    ACCOUNT, FIELDS, NEGATED, NUMBER, PREDICATES, STATUS, UNIT, comparisons, number, phase, subject, table_rows, unit_name,
)
from . import scope
from .contract import EXCLUDED, INSTRUCTION, Visible, digest, is_plan

FORBIDDEN = re.compile(r"root cause|wrong price|because|caused by|incorrect price|price error|用错|根因|定价错误|由于|公司行动", re.I)
TOKEN = re.compile(r"[\w .,:#+%/()×+−=-]{1,112}")
def contains(text, token):
    return bool(token and re.search(r"(?<![a-z0-9_])" + re.escape(token) + r"(?![a-z0-9_])", text, re.I))


def quoted(fact, texts):
    pieces = []
    for e in fact["evidence"]:
        text = texts.get(e["ref"], "")
        if not (type(e["start"]) is type(e["end"]) is int and 0 <= e["start"] < e["end"] <= len(text)):
            return []
        if INSTRUCTION.search(text) or EXCLUDED.search(text):
            return []
        pieces.append(text[e["start"]:e["end"]])
    return pieces


def consistent_subject(who, cited, role):
    if role == "entity" and who.lower() in ("account", "series", "business date", "business day", "report revision"):
        return True
    if role == "intent" and who.lower() in ("test", "scenario"):
        return True
    if who == "test quote":
        return bool(re.search(r"test.{0,35}quote|测试.{0,15}(?:价|试算)", cited, re.I))
    if who.lower() in ("request", "assertion", "status"):
        return not re.search(ACCOUNT, cited)
    return contains(cited, who)


def supported_comparison(fact, pieces, texts, fact_scope):
    """A value must be bound to the right role, unit and owner in its own observation."""
    role, value, unit, who = (fact[k] for k in ("role", "value", "unit", "subject"))
    if number(value) is not None and not unit:
        return False
    for citation, piece in zip(fact["evidence"], pieces):
        full = texts[citation["ref"]]
        if (not any(f.ref == citation["ref"] and not is_plan(f) for f in fact_scope)
                or NEGATED.search(full)):
            continue
        if not contains(piece, value) or not re.search(rf"(?<!\w)({FIELDS[role]})(?![A-Za-z])", piece, re.I):
            continue
        if re.search(r"\b(?:previous|prior|stale|old|retry|re-run)\b|重试|旧版", full, re.I):
            continue
        if re.search(r"component|分项|组件", full, re.I) and re.search(r"total|合计|总额", who, re.I):
            continue
        if re.search(r"total|合计|总额", full, re.I) and re.search(r"component|分项|组件", who, re.I):
            continue
        if re.search(r"(?i:source|account|owner)\s+([A-Z])\b", full):
            account = re.search(r"(?i:source|account|owner)\s+([A-Z])\b", full)[1]
            if not contains(who, account):
                continue
        if (not subject(full) and who.lower() != "assertion" and not contains(full, who)
                and (not re.fullmatch(ACCOUNT, who)
                     or set(re.findall(ACCOUNT, " ".join(texts.values()))) != {who})):
            continue
        matches = [(val, u, owner) for r, val, u, owner in comparisons(full) if r == role]
        for val, u, owner in matches:
            if owner and not contains(who, owner):
                continue
            local = re.findall(ACCOUNT, full)
            if not owner and local and (len(set(local)) != 1 or not contains(who, local[0])):
                continue
            if not owner and len(matches) != 1:
                continue
            if fact["phase"] and not contains(full, fact["phase"]) and scope.check(full) != fact["phase"]:
                continue
            if val.casefold() == value.casefold() and unit_name(u) == unit_name(unit):
                if u and not contains(" ".join(pieces), u):
                    continue
                return True
    return False


def supports(fact, visible):
    texts = visible.texts()
    pieces = quoted(fact, texts)
    if not pieces:
        return "unresolved_span"
    cited = " ".join(pieces)
    full = " ".join(texts[e["ref"]] for e in fact["evidence"])
    role, value, who, unit, when = (fact[k] for k in ("role", "value", "subject", "unit", "phase"))
    if (not all(TOKEN.fullmatch(s) for s in (value, who, unit, when) if s)
            or FORBIDDEN.search(" ".join([value, who, when])) or not value or not who):
        return "unsafe_field"
    if role == "accepted" and re.search(r"take[- ]?up|\bclose\b|decision|GIVE_RECEIPT|receiver|接收方|期末|截止后|查询|状态 ACCEPTED|回覆|回复|回执|回復",full,re.I):
        return "not_submission"
    if role == "conflict":
        return None if any(all(fact[k] == other[k] for k in ("subject","value","phase","evidence"))
                           for other in scope.status_conflicts(visible)) else "unverified_conflict"
    if role == "gap":
        for name, action in scope.needs(visible):
            if value == name and who in action and (not when or when in action) and contains(cited, who):
                return None
        return "unsupported_gap"
    if role in ("observed","blocked_by","effective") and any(
            scope.scoped(f) and any(e["ref"] == f.ref for e in fact["evidence"]) for f in visible.fragments):
        if role == "blocked_by" or re.fullmatch(STATUS+"|REJECT|SCHEDULED|V[0-9]+", value):
            return None if scope.same_event(fact, visible) else "unbound_event"
    if not consistent_subject(who, cited, role) or when and not (contains(cited, when) or scope.check(cited) == when):
        return "wrong_scope"
    if role != "intent" and any(is_plan(f) and any(e["ref"] == f.ref for e in fact["evidence"])
                                for f in visible.fragments):
        return "plan_only"
    if (role in ("observed","confirmed","accepted","effective","request") and
            (keys := set(scope.REQUEST.findall(full))) and keys != {who}):
        return "ambiguous_request"
    if (role in ("observed","effective") and value.upper() in ("PAID","SETTLED")
            and not (scope.LEG.search(cited) and re.search(ACCOUNT, cited))):
        return "missing_leg"
    if not contains(cited, value):
        return "unsupported_value"
    if unit and (not re.fullmatch(UNIT, unit, re.I) or not contains(cited, unit)):
        return "wrong_unit"
    if role in ("expected", "actual"):
        if (scope.check(full) and (scope.check(full) != when or
                (scope.TASK.search(full) and scope.TASK.search(full)[0] != who))):
            return "wrong_round"
        if not any(e["ref"] in {f.ref for f in visible.fragments if not is_plan(f)}
                   for e in fact["evidence"]):
            return "plan_only"
        return None if supported_comparison(fact, pieces, texts, visible.fragments) else "unsupported_role"
    if role == "intent":
        return None if (any(e["ref"] == "scenario" for e in fact["evidence"])
                        and contains(visible.scenario, value)) else "no_intent"
    if all(e["ref"] in {"scenario", *(f.ref for f in visible.fragments if is_plan(f))}
           for e in fact["evidence"]):
        return "plan_only"
    if role == "entity":
        if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,42}", value):
            return "uncontrolled_entity"
        if who.lower() in ("business date", "business day") and not re.search(
                r"(business (?:date|day)|biz|业务日|交易日).{0,8}" + re.escape(value), cited, re.I):
            return "wrong_clock"
        if who.lower() == "account" and not re.fullmatch(ACCOUNT, value) and not re.search(
                r"(account|acct|账户)\s*[=: ]\s*" + re.escape(value) + r"\b", cited, re.I):
            return "wrong_account"
        if who.lower() == "series" and not re.fullmatch(r"SIM-[A-Z0-9-]+", value):
            return "wrong_series"
        return None
    if NEGATED.search(full):
        return "negative_or_uncertain"
    if role in PREDICATES or role in ("observed", "before", "after", "blocked_by"):
        # Do not join a subject from one event to an unrelated state from another.
        if not any(contains(piece, value) and consistent_subject(who, piece, role)
                   and (not when or contains(piece, when))
                   and any(f.ref == e["ref"] and not is_plan(f) for f in visible.fragments)
                   for e, piece in zip(fact["evidence"], pieces)):
            return "cross_event"
        if len(set(re.findall(ACCOUNT, full))) > 1:
            return "ambiguous_actor"
        if re.search(r"\b(?:cash|fractional)\b", full, re.I) and re.search(r"\bstock\b", full, re.I):
            return "ambiguous_leg"
    if role in PREDICATES:
        term = PREDICATES[role]
        if (role == "request" and value.lower() == "exercise"
                and not re.search(r"requested|submitted", cited, re.I)):
            return "stage_missing"
        if not re.search(term, cited, re.I):
            return "stage_missing"
        if role == "effective" and re.search(r"request|accepted|pending|确认|申请", full, re.I):
            return "stage_ambiguous"
        if role == "confirmed" and re.search(r"pending|awaiting|申请", full, re.I):
            return "stage_ambiguous"
        if not re.fullmatch(term, value, re.I) and not (number(value) is not None and unit):
            return "unverified_action"
        if number(value) is not None and not re.search(
                rf"(?:{term}).{{0,32}}?(?<![\d.+-]){re.escape(value)}\s*(?:of those )?{re.escape(unit)}\b", cited, re.I):
            return "unbound_quantity"
        return None
    if role == "observed":
        if number(value) is not None and unit:
            if (re.fullmatch(r"shares? per contract", who, re.I)
                    and re.fullmatch(r"shares?", unit, re.I)
                    and contains(cited, value+" "+who)):
                return None
            if (re.fullmatch(r"fractional cash for \d+:\d+", who, re.I)
                    and re.fullmatch(r"from [A-Z] to [A-Z]", when)
                    and contains(cited, " ".join((who, "is", value, unit, when)))):
                return None
            return "wrong_measurement"
        if re.fullmatch(r"V\d+", value, re.I) and re.search(r"test|测试", who, re.I):
            return None if re.search(r"(?:test|测试).{0,38}?" + re.escape(value), cited, re.I) else "wrong_source"
        if (not re.fullmatch(STATUS, value, re.I) or list(comparisons(full))
                or re.search(r"blocker|依赖|阻塞", full, re.I)):
            return "not_observed"
        return None
    if role in ("before", "after"):
        if (role == "before" and re.fullmatch(r"[A-Z]", who) and number(value) is not None and unit
                and re.search(rf"\b{who} (?:held|holds) {re.escape(value)} (?:long |short |adjusted )?(?:[A-Z]{{2,5}} )?{re.escape(unit)}\b", cited)):
            return None
        marker = r"before|initial|opened|原有|初始" if role == "before" else r"after|remaining|left|剩余"
        if number(value) is not None and unit and re.search(
                rf"(?:{marker})[^\d\n]{{0,35}}{re.escape(value)}\s*{re.escape(unit)}", cited, re.I):
            return None
    if role == "blocked_by" and re.search(
            r"(?:blockers?|blocked by|阻塞项).{0,55}?(?:were |is |[=:：\[]\s*|, )" + re.escape(value), cited, re.I):
        return None
    if role == "order" and re.search(r"\bbefore\b|先于", cited, re.I):
        if re.search(re.escape(who) + r"\s+(?:before|先于)\s+" + re.escape(value), cited, re.I):
            return None
    return "unverified_relation"


def reported_totals(fragment):
    """Read the published total, never the component or the test's calculation."""
    text = fragment.text
    if (is_plan(fragment) or EXCLUDED.search(text) or INSTRUCTION.search(text)
            or NEGATED.search(text) or re.search(r"\b(?:old|prior|stale|retry|previous)\b", text, re.I)):
        return
    headers = list(re.finditer(r"\bReport\s+(R\d+\s+revision\s+\d+)\b", text, re.I))
    total = re.compile(rf"({ACCOUNT})\s+VA (?:account )?total\s*[=:]?\s*({NUMBER})\s*({UNIT})\b")
    for i, header in enumerate(headers):
        end = headers[i+1].start() if i+1 < len(headers) else len(text)
        for match in total.finditer(text, header.end(), end):
            yield (match[1], header[1], number(match[2]), unit_name(match[3]),
                   dict(ref=fragment.ref, start=header.start(), end=match.end()))
    if not re.search(r"\bPublished VA\b", text, re.I):
        return
    rows = list(table_rows(text, required_columns={"report", "revision", "account", "total", "currency"}))
    if "{" in text:
        try:
            row = json.loads(text[text.index("{"):])
            if isinstance(row, dict):
                rows.append(row)
        except (ValueError, RecursionError):
            return
    for row in rows:
        account, amount = str(row.get("account", "")), number(str(row.get("total", "")))
        currency = str(row.get("currency", ""))
        report, rev = str(row.get("report", "")), str(row.get("revision", ""))
        if (re.fullmatch(ACCOUNT, account) and amount is not None and re.fullmatch(UNIT, currency)
                and report.isdecimal() and rev.isdecimal()):
            yield (account, f"R{report} revision {rev}", amount, unit_name(currency),
                   dict(ref=fragment.ref, start=0, end=len(text)))


def corroborate_totals(visible, rows, values, refs):
    """Bind the assertion's account and revision before adding independent support or opposition."""
    texts = visible.texts()
    keys = set()
    for fact in rows:
        for citation in fact["evidence"]:
            text = texts[citation["ref"]]
            if not re.search(r"\bVA (?:account )?total\b", text, re.I) or not list(comparisons(text)):
                continue
            for account in re.findall(ACCOUNT, text):
                if contains(fact["subject"], account) and phase(text):
                    keys.add((account, phase(text).casefold(), unit_name(fact["unit"])))
    if len(keys) != 1:
        return
    for fragment in visible.fragments:
        for account, rev, value, currency, citation in reported_totals(fragment):
            if (account, rev.casefold(), currency) not in keys:
                continue
            values["actual"].add((value, currency))
            refs.append(citation)
            for fact in rows:
                if (fact["role"] == "actual" and number(fact["value"]) == value
                        and citation not in fact["evidence"]):
                    fact["evidence"] = [*fact["evidence"], citation]


def review(visible: Visible, raw: list[dict]):
    approved, rejected, groups = [], [], {}
    seen = set()
    for candidate in raw:
        # Verified citations may be expanded. Keep the raw proposal and the dispatch receipt immutable.
        fact = candidate.copy()
        reason = supports(fact, visible)
        # A narrow quotation may omit a printed row heading. Extend only
        # within the same short, single observation and revalidate every field.
        if reason == "wrong_scope" and fact["role"] in ("expected", "actual") and len(fact["evidence"]) == 1:
            ref = fact["evidence"][0]["ref"]
            text = visible.texts().get(ref, "")
            focus = quoted(fact, visible.texts())[0]
            if (text and len(text) <= 640 and len(list(comparisons(text))) == 2
                    and contains(focus, fact["value"]) and re.search(FIELDS[fact["role"]], focus, re.I)):
                expanded = fact | dict(evidence=[dict(ref=ref, start=0, end=len(text))])
                if not supports(expanded, visible):
                    fact, reason = expanded, None
        if reason:
            rejected.append(dict(candidate=digest(fact), reason=reason))
            continue
        key = tuple(fact[k] for k in ("role", "subject", "value", "unit", "phase"))
        if key in seen or fact["role"] == "conflict":
            continue
        seen.add(key)
        approved.append(fact)
        if fact["role"] in ("expected", "actual"):
            groups.setdefault((fact["subject"], fact["phase"]), []).append(fact)
    # Discover contrary readings independently of the candidates. Dropping a
    # disagreeing observation from the model output cannot resolve the conflict.
    clashes, derived = [], []
    for (who, when), rows in groups.items():
        values = {"expected": set(), "actual": set()}
        refs = []
        for f in visible.fragments:
            if who != "assertion" and subject(f.text) and not contains(f.text, who) and not contains(who, subject(f.text)):
                continue
            if when and phase(f.text) and phase(f.text) != when:
                continue
            if is_plan(f) or INSTRUCTION.search(f.text) or EXCLUDED.search(f.text):
                continue
            for role, val, unit, owner in comparisons(f.text):
                if owner and not contains(who, owner):
                    continue
                values[role].add((number(val) if number(val) is not None else val, unit_name(unit)))
                refs.append(dict(ref=f.ref, start=0, end=len(f.text)))
        corroborate_totals(visible, rows, values, refs)
        if any(len(v) > 1 for v in values.values()):
            clashes.append(dict(role="conflict", subject=who, value="contradictory observations",
                                unit="", phase=when, evidence=refs))
            approved = [f for f in approved if f not in rows]
            continue
        expected = [r for r in rows if r["role"] == "expected"]
        actual = [r for r in rows if r["role"] == "actual"]
        if len(expected) == len(actual) == 1 and visible.coverage == "complete":
            a, b = expected[0], actual[0]
            x, y = number(a["value"]), number(b["value"])
            common = {e["ref"] for e in a["evidence"]} & {e["ref"] for e in b["evidence"]}
            if (x is not None and y is not None and unit_name(a["unit"]) == unit_name(b["unit"]) and common
                    and any({r for r, *_ in comparisons(visible.texts()[ref])} == {"expected", "actual"}
                            for ref in common)):
                with localcontext() as ctx:
                    ctx.prec = 240
                    delta = format(y-x, "f")
                derived.append(a | dict(role="derived", value=delta,
                                        evidence=a["evidence"] + [e for e in b["evidence"] if e not in a["evidence"]]))
    clashes.extend(scope.status_conflicts(visible))
    return approved, rejected, clashes, derived


def advice(visible):
    return list(dict.fromkeys(scope.needs(visible)))
