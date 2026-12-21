"""One authorized LAB run. Only explicit observations and the pinned clauses may join."""
from collections import defaultdict
from contextlib import nullcontext
import re

from rp_analyzer_agent.understanding import scope
from rp_analyzer_agent.understanding.baseline import comparisons, span as citation
from . import lab


def clock(text):
    return scope.capture(scope.CLOCK, text)


def row(who, role, value, phase, evidence, rule):
    return dict(subject=who, role=role, value=value, phase=phase, unit="", evidence=evidence, rule=rule)


def locate(pattern, text):
    match = re.search(pattern, text, re.I)
    return match[1] if match else ""


def distinct(values):
    keys = set(filter(None, values))
    return keys.pop() if len(keys) == 1 else ""


class Investigation:
    """Track non-selected associations separately from the valid observations they cite."""

    def __init__(self, profile, context, visible, span=lambda *a, **k: nullcontext(), annotate=lambda **k: None):
        self.profile, self.context = profile, context
        self.fragments = [f for f in visible.fragments if scope.usable(f)]
        self.span, self.annotate = span, annotate
        self.facts, self.decisions, self.next = [], [], []
        self.selections = {}

    def decide(self, subject, role, reason, rule, evidence, decision="REJECT", phase=""):
        item = dict(subject=subject, role=role, reason=reason, rule=rule, decision=decision)
        with self.span("bind_event", **item, round=phase, evidence=evidence):
            self.decisions.append(item)

    def choose(self, event):
        if event not in self.selections:
            with self.span("resolve_domain", topic=event, version=self.profile.version, pack_digest=self.profile.digest):
                result = lab.select_rules(self.profile, self.context, event)
                self.selections[event] = result
                self.annotate(count=len(result.rules), rules=[r.id for r in result.rules], reason=result.reason,
                              decision="ACCEPT" if result.rules else "REJECT")
        return self.selections[event]

    def admit(self, event, fact, reason="EXPLICIT_OBSERVATION"):
        selected = self.choose(event)
        rule = fact["rule"]
        with self.span("verify_claim", rule=rule, role=fact["role"], subject=fact["subject"],
                       round=fact["phase"], evidence=fact["evidence"], state=fact["value"]):
            ok = rule in {r.id for r in selected.rules} and (
                fact["role"] in ("gap","conflict") or lab.supports_fact(selected, fact))
            if not ok:
                self.annotate(decision="REJECT", reason=selected.reason)
                return False
            self.annotate(decision="ACCEPT", reason=reason)
            self.decisions.append(dict(decision="ACCEPT", reason=reason, rule=rule,
                                       subject=fact["subject"], role=fact["role"]))
            if fact not in self.facts:
                self.facts.append(fact)
            return True

    def gap(self, event, who, need, phase, refs, rule, reason, action):
        with self.span("identify_gap", role="gap", subject=who, round=phase, rule=rule,
                       evidence=refs, reason=reason, decision="UNKNOWN"):
            if self.admit(event, row(who,"gap",need,phase,refs,rule), reason):
                self.next.append(action)

    def give_up(self):
        requests, receipts, assertions = defaultdict(list), [], {}
        origins = {}
        for f in self.fragments:
            text = f.text
            keys = sorted(set(scope.REQUEST.findall(text)))
            if not keys or re.search(r"\b(?:not|never|would|could|planned|unconfirmed)\b|尚未|未受理|假设", text, re.I):
                continue
            refs, when = [citation(f.ref,text)], clock(text)
            receiver = locate(r"(?:\breceiver|接收方|转给|\bto)\s*(?:都是|为)?\s*([A-Z])\b",text)
            sender = locate(r"\b([A-Z])\s*(?:to|转给|对其中)",text)
            leg = locate(r"\bleg\s+([A-Z0-9:-]+)",text)
            series = locate(r"\bseries\s+(SIM-[A-Z0-9-]+)",text)
            fields = list(comparisons(text))
            if len(keys) > 1 and not re.search(r"均已登记|both registered", text, re.I):
                self.decide(keys, "request","AMBIGUOUS_SCOPE","GU-01",refs)
                continue
            for key in keys:
                proposal = lab.GiveRequest(self.context, key, leg, series, sender, receiver)
                if fields:
                    for role,val,unit,_ in fields:
                        if not unit and self.admit("REQUEST_STATUS",row(key,role,val.upper(),when,refs,"GU-01")):
                            assertions[key] = (when,refs)
                    continue
                if re.search(r"\bGIVE_RECEIPT\b|(?:receiver|接收方|take.up).*(?:confirmed|decision|returned|决定|确认|回执|回覆)",text,re.I):
                    state = locate(r"\b(ACCEPTED|REJECTED)\b",text)
                    if state and not re.search(r"\b(?:command|take|submit|expected)\b",text,re.I):
                        receipts.append((proposal,state.upper(),when,refs))
                    continue
                if re.search(r"\bGIVE_EXPIRED\b|(?:returned|query|snapshot|查询|状态|返回).*\bEXPIRED\b",text,re.I):
                    self.admit("GIVE_EXPIRED",row(key,"observed","EXPIRED",when,refs,"GU-03"))
                    continue
                if re.search(r"已登记|已受理|受理成功|accepted for processing|request accepted|GIVE_REQUEST|registered",text,re.I):
                    value = "accepted for processing" if re.search("accepted for processing",text,re.I) else (
                        "request accepted" if re.search("request accepted",text,re.I) else "registered")
                    if self.admit("GIVE_REQUEST",row(key,"request",value,when,refs,"GU-01")):
                        requests[key].append(proposal)
                        origins[key] = (when,refs)
                if re.search(r"\bPENDING\b",text):
                    self.admit("GIVE_REQUEST",row(key,"observed","PENDING",when,refs,"GU-01"))
                if re.search(r"snapshot|查询|读回|returned",text,re.I):
                    if state := locate(r"\b(ACCEPTED|REJECTED)\b",text):
                        self.admit("REQUEST_STATUS",row(key,"observed",state.upper(),when,refs,"GU-02"))

        for proposal,state,when,refs in receipts:
            who = proposal.request
            with self.span("bind_event", subject=who, role="confirmed", rule="GU-02", evidence=refs):
                match = lab.match_receipt(proposal, requests.get(who, ()))
                self.annotate(decision="ACCEPT" if match else "REJECT",
                              reason="SAME_REQUEST" if match else "UNBOUND_RECEIPT")
            if match:
                self.admit("GIVE_RECEIPT",row(who,"confirmed",state,when,refs,"GU-02"),"SAME_REQUEST")
            else:
                self.decide(who,"confirmed","UNBOUND_RECEIPT","GU-02",refs)
            for other in assertions if match else ():
                if other != who:
                    self.decide(other,"confirmed","OTHER_REQUEST","GU-02",refs)

        for key in sorted(set(requests) | set(assertions)):
            when,refs = assertions.get(key,origins.get(key,("",[])))
            with self.span("check_conflict", subject=key, rule="GU-03", round=when):
                outcome = lab.terminal_outcome(key,self.facts)
                terminals = [r for r in self.facts if r["subject"] == key and r["role"] in
                             ("actual","observed","confirmed") and r["value"] in ("ACCEPTED","REJECTED","EXPIRED")]
                if outcome.conflict:
                    contrary = [e for r in terminals for e in r["evidence"]]
                    self.annotate(decision="CONFLICT",reason="TERMINAL_CONFLICT",counterevidence=contrary)
                    self.admit("REQUEST_STATUS",row(key,"conflict"," / ".join(sorted({r["value"] for r in terminals})),
                                                    "",contrary,"GU-03"),"TERMINAL_CONFLICT")
                    self.next.append(f"Reconcile conflicting terminal records for {key}.")
                else:
                    self.annotate(decision="KEEP", count=len(terminals))
            if not outcome.status and not outcome.conflict:
                self.gap("GIVE_RECEIPT",key,"receiving_confirmation",when,refs,"GU-02","NO_RECEIPT",
                         f"Check {key} receiving confirmation" + (f" at {when}." if when else "."))
            if key in assertions or len(requests)==1:
                self.gap("POSITION",key,"position_readback",when,refs,"GU-04","NO_POSITION_READBACK",
                         f"Check {key} position readback" + (f" at {when}." if when else "."))

    def batch(self, cycle, revision):
        states, details, citations = [], [], defaultdict(list)
        previous_header = None
        for f in self.fragments:
            text = f.text
            refs = [citation(f.ref,text)]
            version = scope.VERSION.search(text)
            if version and (version[1] != cycle or version[2] and version[2] != revision):
                self.decide("IF","blocked_by","OTHER_TARGET_OR_ROUND","CCD-03",refs)
                continue
            phase = scope.check(text)
            when = clock(text)
            if phase and not scope.TASK.search(text) and "CCD" in text:
                previous_header = (phase,when,refs)
                continue
            rows = list(scope.events(f))
            if phase and (task := scope.TASK.search(text)):
                for role,value,unit,_ in comparisons(text):
                    if not unit:
                        rows.append(row(task[0],role,value.upper(),phase,refs,"CCD-01"))
                if not any(r["role"] in ("observed","actual","expected") for r in rows):
                    if status := re.search(r"\b(SUSPENDED|CANCELLED)\b",text.split("blockers")[0]):
                        rows.append(row(task[0],"observed",status[1],phase,refs,"CCD-04"))
                if re.search(r"(?i)(?:blockers?|阻塞项)\s*[:=：]\s*(?:none|无|\[\])",text):
                    rows.append(row(task[0],"blocked_by","empty",phase,refs,"CCD-02"))
            for entry in rows:
                who,role,value = entry["subject"],entry["role"],entry["value"]
                label = entry["phase"]
                anchors = entry["evidence"]
                instant = when
                if not label and previous_header and "\n" in text:
                    label, instant, context = previous_header
                    anchors = context + anchors
                if who=="FO" and not label and role=="observed":
                    # Retain this local reading. It supplies neither an IF round nor a dependency.
                    if instant and value in ("CHECKING_FAILED","PROCESSING","WAITING","FAILED","COMPLETED"):
                        self.admit("CCD_STATUS",row(who,role,value,instant,anchors,"CCD-01"))
                    continue
                if who not in ("IF","FO") or not label.startswith("check #"):
                    self.decide(who,role,"AMBIGUOUS_SCOPE","CCD-01",anchors)
                    continue
                key = lab.Check(self.context,cycle,revision,who,int(label.split("#")[1]))
                if role == "blocked_by":
                    items = tuple(item.strip() for item in value.split(",")) if value != "empty" else ()
                    details.append(lab.BlockerRead(key,"complete",items,f.ref))
                    citations[(key,"detail")].extend(anchors)
                    if not items:
                        self.admit("CCD_BLOCKERS",row(who,role,"none",label,anchors,"CCD-02"))
                    for item in items:
                        rule = "CCD-02" if item == "TIME" else "CCD-01"
                        self.admit("CCD_BLOCKERS",row(who,role,item,label,anchors,rule),"SAME_TARGET_AND_ROUND")
                elif role in ("expected","actual","observed"):
                    timed = " ".join(filter(None,(label,instant)))
                    rule = "CCD-04" if value in ("CANCELLED","SUSPENDED") else "CCD-01"
                    if self.admit("CCD_STATUS",row(who,role,value,timed,anchors,rule)) and role != "expected":
                        states.append(lab.TaskStatus(key,value,f.ref))
                        if role == "observed" or not citations[key]:
                            citations[key] = anchors
            previous_header = None

        for target in dict.fromkeys(r.check for r in states if r.check.target == "IF"):
            label = f"check #{target.number}"
            with self.span("check_conflict",subject="IF",round=label,rule="CCD-02"):
                outcome = lab.explain_check(target,states,details)
                self.annotate(count=len(outcome.listed),decision="KEEP" if outcome.status else "CONFLICT")
            for other in details:
                if target != other.check and other.items:
                    self.decide("IF","blocked_by","OTHER_TARGET_OR_ROUND","CCD-02",
                                citations[(other.check,"detail")],phase=label)
            if outcome.coverage in ("STATUS_CONFLICT","LIST_CONFLICT","EMPTY_WHILE_WAITING"):
                sources = {r.reference for r in states+details if r.check == target}
                refs = [citation(f.ref,f.text) for f in self.fragments if f.ref in sources]
                self.admit("CCD_BLOCKERS",row("IF","conflict",outcome.coverage,label,refs,"CCD-02"))
                self.next.append(f"Reconcile IF {label} status and blockers.")
            elif outcome.status == "WAITING" and outcome.coverage not in ("COMPLETE","EMPTY"):
                self.gap("CCD_BLOCKERS","IF","blockers",label,citations[target],"CCD-02","BLOCKERS_UNKNOWN",
                         f"Check IF {label} blockers.")

    def run(self):
        if self.context.operation == "trade_give_up":
            self.give_up()
        elif self.context.operation == "ccd":
            cycle = distinct(locate(r"\b(C\d+)\b",f.text) for f in self.fragments)
            revision = distinct(locate(r"\brev(?:ision)?[ #:]*([0-9]+)",f.text) for f in self.fragments)
            if cycle and revision:
                self.batch(cycle, revision)
            else:
                self.decide("IF","observed","AMBIGUOUS_SCOPE","CCD-03",[])
        return self.facts


def context_for(project, attempt, run, visible):
    messages = [f.text for f in visible.fragments if scope.usable(f)]
    text = "\n".join(messages)
    date = distinct(re.findall(r"\b\d{4}-\d\d-\d\d\b",text))
    transfer = bool(re.search(r"give[- _]?up|成交转出",text,re.I))
    batch = bool(re.search(r"\bCCD\b",text))
    op = "trade_give_up" if transfer else "ccd"
    if transfer == batch or not re.search(r"\bIF\b",text) or re.search(r"\b(?:SO|FX)\s+give",text,re.I):
        op = ""
    if len(set(re.findall(r"\d{4}-\d\d-\d\d",text))) > 1:
        op = ""
    if len(set(re.findall(r"\brun[ #=:]+([A-Z0-9_-]+)\b",text,re.I))) > 1:
        run = ""
    return lab.LabScope(project,attempt,run,"IF",op,date,authorized=visible.coverage=="complete")
