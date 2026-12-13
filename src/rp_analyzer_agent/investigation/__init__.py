"""Run one deterministic investigation against one authorized evidence source."""

from collections.abc import Callable
from time import monotonic

from langgraph.graph import END, START, StateGraph

from rp_analyzer_agent.contracts import (
    AMOUNT_RULE, VERSION, Budget, EvidenceSource, Investigation, Limits, Request, Route, Step,
)

from rp_analyzer_agent.observation import record_decision, span

from .execution import execute_read, unknown_coverage
from .routing import resolve_checks, select_next_check
from .verification import propose_findings, publish_report, verify_claims


class State(Investigation):
    route: Route
    gaps: list[str]
    repeat: bool


def current_access(state: State, source: EvidenceSource, *, withdrawn: str | None = None) -> dict:
    """On revocation withdraw the affected evidence before any further review."""
    used = {row["source"] for row in state["evidence"]}
    revoked = {op for op in sorted(used) if source.permitted(op) is not True}
    if withdrawn:
        revoked.add("items")
    conflict = (state["request"].get("authority") == "rp-reader"
                and getattr(source, "log_conflict", False) is True and "items" not in revoked)
    if conflict:
        # A repeated ID with two owners invalidates both log queries, even a prior assertion.
        revoked.add("logs")
    if not revoked:
        return {}
    if "items" in revoked:
        revoked.update(("logs", "reference", "trace"))
    if "logs" in revoked:
        revoked.update(("reference", "trace"))
    if "reference" in revoked:
        revoked.add("trace")
    hidden = {"refs": [], "coverage": unknown_coverage()}
    if state["request"].get("authority") == "rp-reader":
        hidden["outcome"] = withdrawn if withdrawn in ("denied", "timeout", "unavailable") else "invalid"
    return {
        "gaps": [withdrawn] if withdrawn else [*state["gaps"], "conflict" if conflict else "denied"],
        "evidence": [row for row in state["evidence"] if row["source"] not in revoked],
        "steps": [
            step | hidden if step.get("operation") in revoked else step
            for step in state["steps"]
        ],
    }


def investigate(
    request: Request, *, evidence_source: EvidenceSource, limits: Limits,
    clock: Callable[[], float] = monotonic,
) -> Investigation:
    if not (
        type(limits["actions"]) is int and 0 <= limits["actions"] <= 8
        and type(limits["reads"]) is int and 0 <= limits["reads"] <= 16
        and type(limits["seconds"]) in (int, float) and 0 <= limits["seconds"] <= 30
    ):
        raise ValueError("Invalid investigation limits")
    deadline = clock() + limits["seconds"]
    # Keep the offline verification boundary independent of connected adapters.
    rp = None
    if request.get("authority") == "rp-reader":
        from rp_analyzer_agent.adapters.reportportal import RPSource

        if isinstance(evidence_source, RPSource):
            rp = evidence_source
    authority = {"source": rp} if rp else {}

    def choose_check(state: State) -> dict:
        with span("choose_check", **state["remaining"]) as detail:
            if rp and rp.access_failure:
                checks, gaps = [], [rp.access_failure]
            else:
                checks, gaps = resolve_checks(state, evidence_source)
            gaps = list(dict.fromkeys(state["gaps"] + gaps))
            if checks and clock() >= deadline:
                gaps.append("budget_exhausted")
            route = select_next_check(checks, gaps, state["remaining"], tried=state["steps"])
            detail.update(reason=route["reason"], action=route["action"], target=route.get("itemId"))
        return {"route": route, "gaps": gaps}

    def perform_check(state: State) -> dict:
        route = state["route"]
        remaining = Budget(actions=state["remaining"]["actions"] - 1, reads=state["remaining"]["reads"] - 1)
        with span(route["skill"], target=route["itemId"], **remaining) as detail:
            read = execute_read(state, route, evidence_source, clock, deadline)
            detail.update(outcome=read.outcome, refs=[row["id"] for row in read.evidence])
            if read.coverage["total"] is not None:
                detail.update(total=read.coverage["total"], returned=read.coverage["returned"],
                              pages=len(read.coverage["pages"]))
        number = len(state["steps"]) + 1
        step = Step(
            **route, step=number, requestId=f"{request['investigationId']}-{number}",
            outcome=read.outcome, coverage=read.coverage,
            refs=[row["id"] for row in read.evidence],
            charged=Budget(actions=1, reads=1), remaining=remaining,
        )
        gaps = list(read.gaps)
        if read.outcome not in ("complete", "empty") and not gaps:
            gaps.append(read.outcome)
        if read.outcome == "empty" and route["operation"] == "items":
            gaps.append("invalid_binding")
        return {"evidence": state["evidence"] + read.evidence, "remaining": remaining,
                "steps": state["steps"] + [step], "gaps": state["gaps"] + gaps, "repeat": read.retry}

    def review_findings(state: State, *, final: bool = False) -> dict:
        with span("review_before_report" if final else "verify_claims") as detail:
            access = current_access(state, evidence_source, withdrawn=rp.access_failure if rp else None)
            visible = state | access
            review = propose_findings(visible)
            decisions = verify_claims(visible | {"claims": review.claims}, **authority)
            for decision in decisions:
                record_decision(decision)
            detail["claims"] = len(decisions)
            return access | {
                "claims": review.claims, "decisions": decisions,
                "gaps": visible["gaps"] + review.gaps,
            }

    def report(state: State) -> dict:
        # Permissions may have changed after the last verification.
        if rp and state["steps"] and not rp.access_failure:
            with span("recheck_access") as detail:
                rp.recheck_publication_access()
                detail["outcome"] = rp.access_failure or "ok"
        updates = review_findings(state, final=True)
        state = state | updates
        route = state["route"]
        if rp and rp.access_failure:
            route = route | {"reason": rp.access_failure, "missing": [rp.access_failure]}
        elif "denied" in state["gaps"]:
            route = route | {"reason": "denied"}
        stop = route["reason"]
        gaps = list(dict.fromkeys(state["gaps"]))
        if stop not in ("complete", "evidence_gap") and stop not in gaps:
            gaps.append(stop)
        step = Step(
            **route, step=len(state["steps"]) + 1, refs=[],
            charged=Budget(actions=0, reads=0), remaining=state["remaining"],
        )
        with span("publish_report", **state["remaining"]) as detail:
            published = publish_report(state, gaps, stop, **authority)
            detail.update(reason=published["stopReason"], facts=published["facts"])
        return updates | {"steps": state["steps"] + [step], "report": published}

    graph = StateGraph(State, output_schema=Investigation)
    graph.add_node("choose_check", choose_check)
    graph.add_node("perform_check", perform_check)
    graph.add_node("review_findings", review_findings)
    graph.add_node("publish_report", report)
    graph.add_edge(START, "choose_check")
    graph.add_conditional_edges("choose_check", lambda state: state["route"]["action"],
                                {"run": "perform_check", "stop": "publish_report"})
    graph.add_edge("perform_check", "review_findings")
    graph.add_edge("review_findings", "choose_check")
    graph.add_edge("publish_report", END)
    skills = {"bind_failed_attempt": VERSION, "read_attempt_logs": VERSION}
    if request.get("rule") == AMOUNT_RULE:
        skills.update(compare_reference=VERSION, trace_input=VERSION)
    return graph.compile().invoke({
        "version": VERSION, "request": request, "limits": limits,
        "remaining": Budget(actions=limits["actions"], reads=limits["reads"]),
        "skills": skills, "steps": [], "evidence": [], "claims": [], "decisions": [],
        "gaps": [], "repeat": False,
    }, config={"recursion_limit": 3 * limits["actions"] + 5})
