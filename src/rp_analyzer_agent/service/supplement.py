"""Explicit, single-use research worker. No registry setting, network or model credential."""
import json
from pathlib import Path

from rp_analyzer_agent.domains.clearing import lab, rebuild
from rp_analyzer_agent.understanding.contract import Visible, approve_payload, digest, select
from rp_analyzer_agent.understanding.interpret import interpret
from rp_analyzer_agent.understanding.verify import quoted, supports
from . import lab_analysis, trace


PACKED = {"B", "C", "Cblind", "Drop", "Swap"}
MODEL = {"C", "C0", "Cblind"}
REMOVED = {"GU-02": ("POSITION", "GU-04"), "CCD-02": ("CCD_STATUS", "CCD-04")}


def numbered(visible: Visible) -> Visible:
    """Provider aliases are local to the attempt. Never expose RP locators or trial keys."""
    selected, _, gaps = select(visible)
    if gaps or selected.coverage != "complete" or selected != visible:
        raise ValueError("unapproved context")
    approve_payload(selected)
    return selected.model_copy(update={"fragments": [
        f.model_copy(update={"ref": f"s{i}"}) for i, f in enumerate(selected.fragments, 1)
    ]})


def rebind(facts: list[dict], names: dict) -> list[dict]:
    return [f | {"evidence": [e | {"ref": names.get(e["ref"], "unresolved")}
                               for e in f["evidence"]]} for f in facts]


class Experiment(rebuild.Investigation):
    """Reuse the original reconstruction, including its limitations, for every intervention."""

    def __init__(self, arm, scope, visible, span=trace.span, annotate=trace.annotate):
        profile = lab.LabProfile(scope.project, lab.PACK_DIGEST if arm in PACKED else "", arm in PACKED)
        def recorded_span(operation, **fields):
            if arm not in PACKED:
                fields.pop("rule", None)
            return span(operation, **fields)

        super().__init__(profile, scope, visible, recorded_span, annotate)
        self.arm, self.visible, self.raw = arm, visible, []

    def choose(self, event):
        if self.arm not in PACKED:
            raise ValueError("no catalog in this arm")
        if self.arm not in {"Drop", "Swap"}:
            return super().choose(event)
        if event not in self.selections:
            original = lab.select_rules(self.profile, self.context, event)
            rules = {}
            with self.span("resolve_domain", topic=event, version=self.profile.version,
                           pack_digest=self.profile.digest):
                for rule in original.rules:
                    if rule.id not in REMOVED:
                        rules[rule.id] = rule
                    elif self.arm == "Swap":
                        topic, replacement = REMOVED[rule.id]
                        alternate = lab.select_rules(self.profile, self.context, topic)
                        other, = [r for r in alternate.rules if r.id == replacement]
                        rules[other.id] = other
                self.selections[event] = lab.Selection(event, original.reason, tuple(rules.values()))
                self.annotate(count=len(rules), rules=list(rules),
                              decision="ACCEPT" if rules else "REJECT", reason=original.reason)
        return self.selections[event]

    def admit(self, event, fact, reason="EXPLICIT_OBSERVATION"):
        if self.arm in PACKED:
            self.raw.append(fact)
            return super().admit(event, fact, reason)
        # No document lookup, rule citation or catalog-dependent eligibility. Keep Python
        # joins, gap checks and state handling. Never forward a free-form derived value.
        row = {k: v for k, v in fact.items() if k != "rule"}
        self.raw.append(row)
        with self.span("verify_claim", role=row["role"], subject=row["subject"], round=row["phase"],
                       state=row["value"], evidence=row["evidence"]):
            if not (quoted(row, self.visible.texts()) and trace.allowed("role", row["role"])
                    and (trace.allowed("state", row["value"]) or row["role"] == "conflict")):
                self.annotate(decision="REJECT", reason="AMBIGUOUS_SCOPE")
                return False
            self.annotate(decision="ACCEPT", reason=reason)
            self.decisions.append(dict(decision="ACCEPT", reason=reason, rule=None,
                                       subject=row["subject"], role=row["role"]))
            if row not in self.facts:
                self.facts.append(row)
            return True

    def decide(self, subject, role, reason, rule, evidence, decision="REJECT", phase=""):
        super().decide(subject, role, reason, rule if self.arm in PACKED else None,
                       evidence, decision, phase)


def applicable(visible: Visible) -> dict:
    """Send only the meanings and evidence requirements actually selected by frozen B."""
    scope = rebuild.context_for("clearing-lab", "original", "single", visible)
    engine = Experiment("B", scope, visible)
    engine.run()
    clauses = {r.id: [r.meaning, r.evidence] for s in engine.selections.values() for r in s.rules}
    if not clauses:
        raise ValueError("no reviewed rules")
    return clauses


def consider(engine: Experiment, packet: dict) -> dict:
    """Mirror lab_fixture.propose's narrow additive policy, keeping misses visible."""
    visible = engine.visible
    source = numbered(visible)
    if packet["visible_digest"] != digest(source.model_dump()):
        raise ValueError("recording belongs to a different attempt")
    if packet["arm"] == "C":
        clauses = {r.id: [r.meaning, r.evidence] for s in engine.selections.values() for r in s.rules}
        if not clauses or packet["rules_digest"] != digest(clauses):
            raise ValueError("rule selection changed")
    elif packet["rules_digest"] != digest({}):
        raise ValueError("unexpected provider knowledge")
    names = {s.ref: f.ref for s, f in zip(source.fragments, visible.fragments, strict=True)}
    raw = rebind(packet["raw"], names | {"scenario": "scenario"})
    meter = packet["meter"]
    accepted, reasons = [], []
    start = len(engine.facts)
    with trace.span("propose", model_mode="recorded", calls=0, template_digest=meter["template_digest"]):
        for claim in raw:
            if meter["outcome"] != "OK":
                reasons.append("response_ineligible")
                continue
            keys = ("subject", "role", "phase")
            known = any(all(r[k] == claim[k] for k in keys) for r in engine.facts)
            issue = supports(claim, visible)
            paired = (claim["subject"] in ("IF", "FO") and engine.context.operation == "ccd"
                      and any(r["subject"] == claim["subject"] and
                              r["phase"].split()[:2] == claim["phase"].split()[:2] and
                              r["value"] == claim["value"] and r["role"] == "actual" for r in engine.facts))
            if known or claim["role"] != "observed" or issue or not paired:
                reasons.append("existing_scope" if known else "role" if claim["role"] != "observed"
                               else issue or "no_matching_actual")
                engine.decide(claim["subject"], claim["role"], "AMBIGUOUS_SCOPE", None, claim["evidence"])
            elif engine.admit("CCD_STATUS", claim | {"rule": "CCD-01"}):
                accepted.append(engine.facts[-1])
                reasons.append("accepted")
            else:
                reasons.append("admission")
        trace.annotate(count=len(raw), decision="KEEP" if accepted else "REJECT")
    if not accepted:
        engine.decisions.append(dict(decision="REJECT", reason="NO_DECISION", role="fixture",
                                     rule=None, subject=""))
    return dict(raw=raw, verified=accepted, added=engine.facts[start:], reasons=reasons)


def run(visible: Visible, project, attempt: str, run_id: str, packet: dict, stages: dict):
    arm = packet["arm"]
    if (arm not in PACKED | {"B0", "C0"} or project.environment != "m32"
            or project.lab_mode not in ("live_service", "replay_service") or project.fixture_mode
            or project.domain_digest != (lab.PACK_DIGEST if arm in PACKED else None)):
        raise ValueError("supplement requires a matching isolated LAB binding")
    numbered(visible)
    with trace.span("extract", model_mode="off", calls=0):
        baseline = interpret(visible, "A")
        trace.annotate(count=len(baseline["raw"]))
    scope = rebuild.context_for(project.project, attempt, run_id, visible)
    if lab._scope_gap(scope):
        raise ValueError("ineligible scope")
    engine = Experiment(arm, scope, visible)
    if arm not in PACKED:
        with trace.span("resolve_domain", decision="SKIP", reason="DISABLED"):
            pass
    facts = engine.run()
    if arm in MODEL:
        stages.update(consider(engine, packet))
    else:
        stages.update(raw=engine.raw, verified=facts, added=[])
    if not facts:
        control = [row for row in baseline["report"] if row["role"] != "intent"]
        return control, baseline["next_check"], baseline["gaps"] + ["domain_unavailable"], engine.decisions
    limits = []
    rejected = {d["reason"] for d in engine.decisions if d["decision"] == "REJECT"}
    if "OTHER_REQUEST" in rejected:
        limits.append("other_request_not_confirmation")
    if ("OTHER_TARGET_OR_ROUND" in rejected and any(r["role"] == "blocked_by" for r in facts)
            and any(r["role"] == "gap" and r["value"] == "blockers" for r in facts)):
        limits.append("other_round_not_current_blockers")
    return facts, list(dict.fromkeys(engine.next)), limits, engine.decisions


def install(packet: dict) -> None:
    """Research harness only. A dedicated worker exits after one publication and two reads."""
    stages = {}
    audit = lab_analysis.audit

    def store(execution, visible, refs, pre, decisions, elapsed):
        audit(execution, visible, refs, pre, decisions, elapsed)
        data = {k: rebind(v, refs) if k in {"raw", "verified", "added"} else v
                for k, v in stages.items()}
        with Path("stages.json").open("x") as f:
            json.dump(data, f, ensure_ascii=False)

    lab_analysis.analysis = lambda v, p, a, r: run(v, p, a, r, packet, stages)
    lab_analysis.audit = store
