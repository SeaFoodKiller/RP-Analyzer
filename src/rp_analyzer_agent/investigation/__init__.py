"""Run one offline investigation against one authorized evidence source."""

from collections.abc import Callable
from time import monotonic

from langgraph.graph import END, START, StateGraph

from rp_analyzer_agent.contracts import (
    AMOUNT_RULE, VERSION, Budget, EvidenceSource, Investigation, Limits, Request, Route, Step,
)

from .execution import execute_read, unknown_coverage
from .routing import resolve_checks, select_next_check
from .verification import propose_findings, publish_report, verify_claims


class State(Investigation):
    route: Route
    gaps: list[str]
    repeat: bool


def current_access(state: State, source: EvidenceSource) -> dict:
    """On revocation withdraw the affected evidence before any further review."""
    used = {row["source"] for row in state["evidence"]}
    revoked = {op for op in sorted(used) if source.permitted(op) is not True}
    if not revoked:
        return {}
    if "items" in revoked:
        revoked.update(("logs", "reference", "trace"))
    if "logs" in revoked:
        revoked.update(("reference", "trace"))
    if "reference" in revoked:
        revoked.add("trace")
    return {
        "gaps": [*state["gaps"], "denied"],
        "evidence": [row for row in state["evidence"] if row["source"] not in revoked],
        "steps": [
            step | {"refs": [], "coverage": unknown_coverage()} if step.get("operation") in revoked else step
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

    def choose_check(state: State) -> dict:
        checks, gaps = resolve_checks(state, evidence_source)
        gaps = list(dict.fromkeys(state["gaps"] + gaps))
        if checks and clock() >= deadline:
            gaps.append("budget_exhausted")
        route = select_next_check(checks, gaps, state["remaining"], tried=state["steps"])
        return {"route": route, "gaps": gaps}

    def perform_check(state: State) -> dict:
        route = state["route"]
        remaining = Budget(actions=state["remaining"]["actions"] - 1, reads=state["remaining"]["reads"] - 1)
        read = execute_read(state, route, evidence_source, clock, deadline)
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

    def review_findings(state: State) -> dict:
        access = current_access(state, evidence_source)
        visible = state | access
        review = propose_findings(visible)
        return access | {
            "claims": review.claims, "decisions": verify_claims(visible | {"claims": review.claims}),
            "gaps": visible["gaps"] + review.gaps,
        }

    def report(state: State) -> dict:
        # Permissions may have changed after the last verification.
        updates = review_findings(state)
        state = state | updates
        route = state["route"]
        if "denied" in state["gaps"]:
            route = route | {"reason": "denied"}
        stop = route["reason"]
        gaps = list(dict.fromkeys(state["gaps"]))
        if stop not in ("complete", "evidence_gap") and stop not in gaps:
            gaps.append(stop)
        step = Step(
            **route, step=len(state["steps"]) + 1, refs=[],
            charged=Budget(actions=0, reads=0), remaining=state["remaining"],
        )
        return updates | {"steps": state["steps"] + [step], "report": publish_report(state, gaps, stop)}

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
