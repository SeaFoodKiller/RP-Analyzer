"""Model-free LAB observation and projection. The application never opens a quality store."""
import json
import os
from pathlib import Path
import re
from time import perf_counter_ns

from rp_analyzer_agent.domains.clearing import lab, rebuild
from rp_analyzer_agent.understanding.contract import digest, is_plan, select
from rp_analyzer_agent.understanding.interpret import interpret
from .trace import annotate, span


def analysis(visible, project, attempt, run):
    """The control is FIX. Explicitly selected event families can additionally be reconstructed."""
    with span("extract", model_mode="off", calls=0):
        baseline = interpret(visible, "A")
        annotate(count=len(baseline["raw"]))
    control = [r for r in baseline["report"] if r["role"] != "intent"]
    decisions = []
    domain = project.domain_digest
    if not domain or baseline["coverage"] != "complete":
        with span("resolve_domain", decision="SKIP",reason="DISABLED" if not domain else "ACCESS_DENIED"):
            return control,baseline["next_check"],baseline["gaps"],decisions
    context = rebuild.context_for(project.project,attempt,run,visible)
    if not context.operation:
        with span("resolve_domain", decision="SKIP",reason="OUT_OF_SCOPE"):
            return control,baseline["next_check"],baseline["gaps"],decisions
    engine = rebuild.Investigation(lab.LabProfile(project.project,domain,enabled=True),context,visible,span,annotate)
    facts = engine.run()
    if getattr(project, "fixture_mode", False):
        from .lab_fixture import propose
        if not propose(visible, engine):
            engine.decisions.append(dict(decision="REJECT",reason="NO_DECISION",role="fixture",rule=None,subject=""))
    if not facts:
        return control,baseline["next_check"],baseline["gaps"]+["domain_unavailable"],engine.decisions
    limits = []
    rejected = {d["reason"] for d in engine.decisions if d["decision"] == "REJECT"}
    if "OTHER_REQUEST" in rejected:
        limits.append("other_request_not_confirmation")
    if ("OTHER_TARGET_OR_ROUND" in rejected and any(r["role"]=="blocked_by" for r in facts)
            and any(r["role"]=="gap" and r["value"]=="blockers" for r in facts)):
        limits.append("other_round_not_current_blockers")
    return facts, list(dict.fromkeys(engine.next)), limits, engine.decisions


def display(facts, refs, omissions):
    claims = []
    for fact in facts:
        values = [fact[k] for k in ("subject","role","value","unit","phase")]
        if not all(isinstance(s,str) and len(s)<=64 and len(s.split())<=7 and not re.search(r"[|\r\n]",s)
                   for s in values):
            omissions.append("observation_outside_display_limits")
            values = ["observation","gap","field_outside_display_limits","",""]
        ids = [f'{refs[e["ref"]]}:cp:{e["start"]}-{e["end"]}' for e in fact["evidence"]]
        if clause := fact.get("rule"):
            ids.append(f"rule:{clause}:{lab.PACK_VERSION}:{lab.PACK_DIGEST}")
        if ids:
            claims.append(dict(claim_id=f"observation:{len(claims)+1}",kind=values[1],
                               summary=" | ".join(values),evidence_refs=list(dict.fromkeys(ids))))
    return claims


def audit(execution, visible, refs, pre, decisions, elapsed):
    """Opt-in, local, synthetic drill only. Never placed in a checkpoint or telemetry."""
    directory = os.getenv("M32_AUDIT_DIR")
    if not directory or not re.fullmatch("[a-f0-9]{32}",execution):
        return
    root = Path(directory)
    if not root.is_absolute() or root.stat().st_mode & 0o077:
        return
    evidence = visible.model_dump()
    for fragment in evidence["fragments"]:
        fragment["ref"] = refs[fragment["ref"]]
    details = [r | dict(evidence=[e | dict(ref=refs[e["ref"]]) for e in r["evidence"]]) for r in pre]
    payload = dict(visible=evidence, pre_projection=details,decisions=decisions,extraction_ms=elapsed)
    with (root / f"{execution}.json").open("w",encoding="utf-8") as file:
        json.dump(payload,file,ensure_ascii=False)


def attach(ledger, project, row, result, source, visible, refs, omissions):
    with span("select_context",coverage=visible.coverage):
        # Cucumber step titles, attachment notes and plans are not business observations.
        fragments = visible.fragments
        if project.lab_mode == "live_service":
            fragments = [f for f in fragments if not is_plan(f) and not f.text.startswith("Run note\n\n")]
        if not fragments:
            return
        visible = visible.model_copy(update={"fragments":fragments})
        selected, _, gaps = select(visible)
        snapshot = digest(visible.model_dump())
        annotate(visible=len(selected.fragments),total=len(fragments),clipped=len(gaps),snapshot=snapshot)
    start = perf_counter_ns()
    rows,actions,missing,decisions = analysis(visible,project,str(row["failed_item_id"]),
                                             digest([row["job"],row["revision"],row["launch_id"]]))
    elapsed = (perf_counter_ns()-start)/1e6
    with span("project",before=len(rows),snapshot=snapshot):
        if source.denied_owners:
            rows,actions,missing,decisions = [],[],["comparison_withheld"],[]
        claims = display(rows,refs,omissions)
        annotate(after=len(claims),decision="WITHDRAW" if source.denied_owners else "KEEP")
    result["business"] = dict(facts=claims, context_digest=snapshot, profile="A",
                              omissions=omissions,coverage=selected.coverage,reason=None,
                              fallback=any(d["role"]=="fixture" for d in decisions),gaps=missing,next_check=actions,decisions=[])
    # Do not export a provisional context. It may still be withdrawn during reauthorization.
    ledger.lab_audit = None if source.denied_owners else (row["execution"],visible,refs,rows,decisions,elapsed)
