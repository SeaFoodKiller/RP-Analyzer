"""Literal record boundaries. An assertion, a title and an event have different authority."""
import json
import re
from collections import defaultdict

from .contract import EXCLUDED, INSTRUCTION, is_plan

CLOCK = re.compile(r"(?<![\d:])\d\d:\d\d(?::\d\d)?(?: HKT)?\b")
DAY = re.compile(r"\d{4}-\d\d-\d\d|\d{1,2}\s*月\s*\d{1,2}\s*日")
DELIVERY = re.compile(r"(?<![\w:])\d+:\d+(?![\w:])")
REQUEST = re.compile(r"\bG\d+\b")
REPORT = re.compile(r"\bR\d+(?:\s+revision\s+\d+)?\b", re.I)
TASK = re.compile(r"\b(IF|FO|SO|SEO|FX|CCP|EOD)\b(?!\s*:\s*[A-Z_])")
ROUND = re.compile(r"(?:\bcheck\s*#?|\[|第)\s*(\d+|[一二三四五六七八九])(?:次|轮|\])?", re.I)
BLOCK = re.compile(r"(?:blockers? for (?:IF|FO) check #\d+ were |blockers?|blocked by|阻塞项|阻塞清单|holds on (?:IF|FO)\[\d+\])\s*(?:[:=：\[]+|(?<=were ))\s*([A-Z][A-Z_0-9: ,]*|\])", re.I)
STATE = r"WAITING|CHECKING_FAILED|PROCESSING|SCHEDULED|COMPLETED|FAILED|READY|RELEASED|BLOCKED|RUNNING"
LEG = re.compile(r"\b(stock|cash)\b|股票|现金|股份|尾差款", re.I)
VERSION = re.compile(r"\b(?:CCD\s+)?(C\d+)(?:\s+revision\s+(\d+))?\b", re.I)
CLAUSE = re.compile(r"[\n;；]|[,，|](?=\s*(?:\d\d:\d\d\s+)?(?:IF|FO|SO|G\d+|CCD|stock(?= leg \d)|cash(?= leg \d))\b(?!:))", re.I)


def capture(pattern, text):
    match = pattern.search(text)
    return match[0] if match else ""


def check(text):
    if match := ROUND.search(text):
        n = match[1]
        return "check #" + (n if n.isdecimal() else str(" 一二三四五六七八九".index(n)))
    return ""


def usable(f):
    return not (is_plan(f) or INSTRUCTION.search(f.text) or EXCLUDED.search(f.text)
                or re.search(r'"assertion"\s*:', f.text) or f.kind in ("binary", "attachment"))


def delivery(text):
    return capture(DELIVERY, CLOCK.sub(" ", text))


def statement(cells):
    task = cells.get("scope", cells.get("task"))
    attempt = str(cells.get("attempt", cells.get("check", cells.get("round","")))).lstrip("#")
    status = cells.get("status", cells.get("state",""))
    blockers = cells.get("blockers")
    if task not in ("IF","FO") or not (attempt == "" or re.fullmatch(r"[1-9][0-9]{0,6}",attempt)):
        return ""
    if status and (not isinstance(status,str) or not re.fullmatch(STATE,status)):
        return ""
    if isinstance(blockers, list):
        if not all(isinstance(item,str) for item in blockers):
            return ""
        blockers = ", ".join(blockers)
    if blockers is not None and (not isinstance(blockers,str) or not re.fullmatch(r"[A-Z0-9_:, ]+",blockers)):
        return ""
    return " ".join(filter(None,[task,"check #"+attempt if attempt else "",status,
                              "blockers: "+blockers if blockers else ""]))


def clauses(text):
    """Retain the source coordinates, including a table heading when column order matters."""
    if re.search(r"\b(?:scope|task)\b",text,re.I) and ("{" in text or "=" in text):
        try:
            if "{" in text:
                pairs = json.loads(text[text.index("{"):],object_pairs_hook=list)
            else:
                pairs = [part.split("=",1) for part in re.split(r"\s+/\s+|::\s*",text) if "=" in part]
            data = {k.strip().lower(): v for k,v in pairs}
            if len(data) == len(pairs) and (line := statement(data)):
                yield line, [(0,len(text))]
            if "attempt" in data:
                return
        except (ValueError,TypeError,AttributeError,RecursionError):
            return
    heading = None
    start = 0
    for line in text.splitlines(keepends=True):
        cells = [x.strip() for x in re.split(r"[|\t]", line.strip().strip("|"))]
        names = [c.lower() for c in cells]
        if set(names) & {"scope", "task"} and set(names) & {"state","status","blockers"}:
            heading = (start, len(line.rstrip()), ["state" if x == "status" else x for x in names])
        elif heading and len(cells) == len(heading[2]) and len(set(heading[2])) == len(cells):
            row = dict(zip(heading[2], cells))
            if rendered := statement(row):
                yield rendered, [(heading[0], heading[0]+heading[1]), (start, start+len(line.rstrip()))]
        else:
            offset = 0
            for part in CLAUSE.split(line.rstrip()):
                if part.strip():
                    yield part, [(start+offset, start+offset+len(part))]
                offset += len(part)+1
        start += len(line)


def events(f):
    """Read only explicitly named observations. No inference from proximity to a title."""
    if not usable(f):
        return
    for text, spans in clauses(f.text):
        if re.search(r"(?i)\b(?:plan|planned|not|never|expected|actual|would|should)\b|计划|预期|实测|未交收", text):
            continue
        evidence = [dict(ref=f.ref, start=a, end=b) for a,b in spans]

        def make(who, role, value, when):
            return dict(subject=who, role=role, value=value, phase=when, unit="", evidence=evidence)

        key = delivery(text)
        if key and (leg := LEG.search(text)) and len(LEG.findall(text)) == 1:
            name = {"股票":"stock", "现金":"cash", "股份":"stock", "尾差款":"cash"}.get(leg[0], leg[0].lower())
            if status := re.search(r"\b(?:SETTLED|PENDING|DELAY|PAID|FAILED|REJECT|REJECTED)\b", text):
                when = " ".join(x for x in (capture(DAY,text), capture(CLOCK,text),
                                 capture(re.compile(r"\b(?:from \w+ )?to [A-Z]\b"),text)) if x)
                yield make(f"{name} leg {key}", "observed", status[0], when)
            continue
        if key and not LEG.search(text):
            continue
        blocker = BLOCK.search(text)
        prefix = text[:blocker.start()] if blocker else text
        if blocker and blocker[0].lower().startswith("holds on"):
            prefix = blocker[0].split("=")[0]
        if blocker and blocker[0].lower().startswith("blockers for"):
            prefix = blocker[0].split(" were ")[0]
        tasks = TASK.findall(prefix)
        if len(tasks) == 1 and not REQUEST.search(prefix):
            who, when = tasks[0], check(prefix)
            if (state := re.search(rf"\b(?:{STATE})\b", prefix)):
                yield make(who,"observed",state[0],when)
            if blocker:
                tokens = [s.strip() for s in blocker[1].split(",")]
                if all(re.fullmatch(r"[A-Z][A-Z0-9_]*(?::[A-Z_]+)?", s) for s in tokens):
                    yield make(who,"blocked_by",", ".join(tokens),when)
                elif tokens == ["]"]:
                    yield make(who,"blocked_by","empty",when)
        if (match := re.search(r"(?i)engine (?:used|quote|price)(?: version)?[ :=]+(V\d+)\b", text)):
            yield make("engine quote","observed",match[1],capture(REPORT,text))


def scoped(f):
    return bool((TASK.search(f.text) and (re.search(rf"\b(?:{STATE})\b",f.text) or BLOCK.search(f.text) or "blockers" in f.text.lower())
                 and not REQUEST.search(f.text)) or delivery(f.text) or
                re.search(r"(?i)engine (used|quote|price).*V\d+", f.text))


def bound_events(visible, fragment):
    """Only an immediately preceding single explicit heading may qualify a table."""
    for event in events(fragment):
        if not event["phase"] and len(event["evidence"]) == 2:
            index = visible.fragments.index(fragment)
            header = visible.fragments[index-1] if index else None
            if (header and usable(header) and "CCD" in header.text and
                    len(ROUND.findall(header.text)) == 1 and not re.search(STATE,header.text)):
                event["phase"] = check(header.text)
                event["evidence"].append(dict(ref=header.ref,start=0,end=len(header.text)))
        yield event


def same_event(fact, visible):
    refs = {e["ref"] for e in fact["evidence"]}
    for fragment in visible.fragments:
        if fragment.ref not in refs or not scoped(fragment):
            continue
        for observation in bound_events(visible, fragment):
            if all(fact[k] == observation[k] for k in ("subject","role","phase","value","unit")):
                if all(any(e["ref"] == s["ref"] and e["start"] <= s["start"] and e["end"] >= s["end"]
                           for e in fact["evidence"]) for s in observation["evidence"]):
                    return True
    return False


def status_conflicts(visible):
    by_key = defaultdict(dict)
    for f in visible.fragments:
        for event in bound_events(visible, f):
            if event["role"] not in ("observed","blocked_by"):
                continue
            key = (event["subject"],event["phase"],event["role"],capture(VERSION,f.text),capture(DAY,f.text),capture(CLOCK,f.text))
            by_key[key][event["value"]] = event
    for (who, when, *_), values in by_key.items():
        if len(values) > 1 and all(len(key) <= 64 for key in values):
            yield dict(role="conflict", subject=who, value=" / ".join(sorted(values)), unit="", phase=when,
                       evidence=[e for row in values.values() for e in row["evidence"]])


def needs(visible):
    from .baseline import ACCOUNT, comparisons
    records = [f for f in visible.fragments if usable(f)]
    lines = [f.text for f in records]
    topic = "\n".join([visible.scenario, *lines])
    observations = [(f,e) for f in records for e in bound_events(visible, f)]
    if re.search(r"\bVA\b|variation adjustment|变动调整", topic,re.I):
        required = [s for s in lines if list(comparisons(s))] or [visible.scenario]
        for s in required:
            report, owner = capture(REPORT,s), capture(re.compile(ACCOUNT),s)
            if not any(e["subject"] == "engine quote" and report == e["phase"] and
                       (not capture(DAY,s) or capture(DAY,s) == capture(DAY,f.text)) and
                       (not capture(TASK,s) or capture(TASK,s) == capture(TASK,f.text)) and
                       (not owner or owner in f.text or not report and not re.findall(ACCOUNT,f.text))
                       for f,e in observations):
                yield "engine price version", f"Check the engine quote version for {owner} {report or 'this report revision'}."
    if re.search(r"give[- ]?up|转出|transfer",topic,re.I):
        targets = {g for s in lines if re.search(r"give[- ]?up|转出|PENDING|submit|申请",s,re.I) for g in REQUEST.findall(s)}
        for key in sorted(targets or set(REQUEST.findall(visible.scenario)) or {""}):
            if not any((set(REQUEST.findall(s)) == ({key} if key else set())) and
                       re.search(r"receiver (?:[A-Z] )?confirmed|(?:GIVE_RECEIPT|take.up|接收方).*(?:ACCEPTED|REJECTED|已确认)",s,re.I)
                       and not re.search(r"\b(?:not|never|would)\b|未",s,re.I) for s in lines):
                yield "receiving confirmation", f"Check the receiving account acknowledgement for {key or 'this request'}."
    for s in lines:
        if (key := delivery(s)) and list(comparisons(s)) and re.search(r"deliver|交付|行权",s,re.I):
            if not any(e["subject"] == f"cash leg {key}" and
                       (not capture(DAY,s) or capture(DAY,s) == capture(DAY,source.text))
                       for source,e in observations):
                yield "cash receipt", f"Check the cash receipt for delivery {key} {capture(DAY,s)}."
    for f,event in observations:
        if event["value"] == "WAITING":
            who, when = event["subject"], event["phase"]
            cycle = VERSION.search(f.text)
            if not any(e["subject"] == who and e["phase"] == when and e["role"] == "blocked_by"
                       and (when or source.ref == f.ref) and (not cycle or VERSION.search(source.text)
                       and VERSION.search(source.text).groups() == cycle.groups())
                       and capture(DAY,f.text) == capture(DAY,source.text) for source,e in observations):
                yield "blockers", f"Check blockers for {who} {when or 'at the observed time'}."
        if event["subject"].startswith("stock leg "):
            key, date = event["subject"].split()[-1], capture(DAY,f.text)
            if not any(e["subject"] == f"cash leg {key}" and date == capture(DAY,source.text)
                       for source,e in observations):
                yield "cash receipt", f"Check the cash receipt for delivery {key} {date}."
