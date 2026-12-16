"""Run one deterministic investigation against one authorized evidence source."""

from collections.abc import Callable
from time import monotonic
from typing import NotRequired

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Checkpointer

from rp_analyzer_agent.contracts import (
    AMOUNT_RULE, VERSION, Budget, EvidenceSource, Investigation, Limits, Request, Route, Step,
)

from rp_analyzer_agent.observation import record_decision, span
from rp_analyzer_agent.shared.skills.attempts import valid_request

from .execution import execute_read, unknown_coverage
from .routing import resolve_checks, select_next_check
from .verification import (
    executed_read, propose_findings, publish_report, verified_binding, verified_log_read, verify_claims,
)


class State(Investigation):
    route: NotRequired[Route]
    reader_state: NotRequired[dict]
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


def revalidate_progress(state: Investigation, *, source: EvidenceSource) -> None:
    """Verify the subject and rebuild provisional decisions in the new worker's fork."""
    if not valid_request(state["request"], source) or state["version"] != VERSION:
        raise ValueError("Incompatible investigation scope")
    has_inventory = bool(state["evidence"]) or bool(state["steps"] and state["steps"][0].get("outcome") == "complete")
    if not has_inventory:
        return
    binding = verified_binding(state, source=source)
    if not binding.support:
        raise ValueError("Invalid original attempt")
    if state["request"]["authority"] != "rp-reader" or "report" in state:
        return

    # A completed page can be ahead of the graph. Only a charged logical read
    # removes an obligation. The adapter replays any such page when that read runs.
    searched = set()
    for step in state["steps"][1:]:
        owner = step["itemId"]
        if owner in searched or not executed_read(state, step, "logs", owner, "read_attempt_logs", "obtain_assertion"):
            raise ValueError("Invalid log action")
        searched.add(owner)
    eligible = set(binding.targets)
    if eligible - searched != eligible & source.pending_owners:
        raise ValueError("Inconsistent pending log owners")
    if (state["remaining"] != state["steps"][-1]["remaining"]
            or any(state["limits"][key] > source.limits[key] for key in ("actions", "reads"))):
        raise ValueError("Inconsistent investigation budget")

    # The next node may already be choose_check. Never let a previous decision
    # suppress a valid child, or let a stale claim make an invalid child eligible.
    state["claims"] = propose_findings(state, source=source).claims
    state["decisions"] = verify_claims(state | {"decisions": []}, source=source)


def reviewed_stop(state: Investigation, stop: str, gaps: list[str]) -> str:
    """A previous page failure can expire at final review, even after routing stopped."""
    if stop in ("partial", "not_found", "unavailable", "timeout") and stop not in gaps:
        return select_next_check([], gaps, state["remaining"], tried=state["steps"])["reason"]
    return stop


def revalidate_report(state: Investigation, *, source: EvidenceSource) -> Investigation:
    """Recheck a pending report after fresh worker authorization, without issuing another read.

    The final route supplies the stop condition. Neither the previous report nor
    a cached decision can restore unsupported text or evidence to the projection.
    """
    try:
        if state["version"] != VERSION or state["steps"][-1]["action"] != "stop":
            raise ValueError("Invalid report checkpoint")
        failure = getattr(source, "access_failure", None)
        if not failure and not valid_request(state["request"], source):
            raise ValueError("Incompatible report scope")
        if not failure and state["request"]["authority"] == "rp-reader" and not source.publication_authorized:
            raise ValueError("Missing publication authorization")
        stop_step = state["steps"][-1]
        stop = failure or stop_step["reason"]
        gaps = list(state.get("gaps", stop_step["missing"]))
        if stop == "budget_exhausted":
            gaps = [gap for gap in gaps if gap not in ("attempt", "assertion", "comparison", "mechanism")]
        visible = state | current_access(state | {"gaps": gaps}, source, withdrawn=failure)
        if failure and state["request"]["authority"] == "rp-reader":
            # No claims remain in scope after a failed membership check.
            visible.update(claims=[], decisions=[])
        gaps = list(visible.get("gaps", gaps))
        if stop not in ("complete", "evidence_gap") and stop not in gaps:
            gaps.append(stop)

        bound = bool(visible["evidence"]) or visible["steps"][0].get("outcome") == "complete"
        if bound and not verified_binding(visible, source=source).support:
            visible.update(current_access(visible, source, withdrawn="invalid_binding"))
            stop, gaps = "invalid_binding", ["invalid_binding"]
        elif visible["evidence"]:
            visible = withdraw_unverified_queries(visible, source, gaps)
            stop = reviewed_stop(visible, stop, gaps)

        reviewed = verify_claims(visible, publishing=True, source=source)
        approved = {d["claimId"] for d in reviewed if d["published"]}
        proposals = propose_findings(visible, source=source)
        for decision in reviewed:
            if not decision["published"]:
                gaps.append(decision["reason"])
        claims = [claim for claim in proposals.claims if claim["id"] in approved]
        if len(claims) != len(proposals.claims):
            gaps.append("unsupported_claim")
        retained = {claim["id"] for claim in claims}
        decisions = [d for d in reviewed if d["claimId"] in retained]
        output = {key: visible[key] for key in Investigation.__required_keys__}
        output.update(claims=claims, decisions=decisions)
        report = publish_report(output, gaps, stop, source=source)
        output["report"] = report
        if (report["stopReason"] != stop_step["reason"] or
                stop_step["missing"] != report["limitations"] and
                (output["request"]["authority"] == "rp-reader" or report["stopReason"] != "budget_exhausted")):
            output["steps"] = [*output["steps"][:-1], stop_step | {
                "reason": report["stopReason"], "missing": report["limitations"],
            }]
        return output
    except (KeyError, TypeError, IndexError, AttributeError) as error:
        raise ValueError("Malformed report checkpoint") from error


def withdraw_unverified_queries(state: Investigation, source: EvidenceSource, gaps: list[str]) -> Investigation:
    """A lost citation invalidates that owner's search. Preserve independent sibling evidence."""
    binding = verified_binding(state, source=source)
    rp = state["request"]["authority"] == "rp-reader"
    invalid = set()
    if rp and binding.support:
        invalid = {row["id"] for row in state["evidence"]
                   if row["source"] == "items" and not source.matches_item(row)}
    owners = {row["itemId"] for row in state["evidence"] if row["source"] == "logs"}
    owners.update(step["itemId"] for step in state["steps"]
                  if step.get("operation") == "logs" and step.get("outcome") in ("complete", "empty"))
    attempts = [step for step in state["steps"] if step.get("operation") == "logs"]
    if rp:
        owners.update(step["itemId"] for step in attempts if step["itemId"] not in binding.targets
                      and step.get("outcome") in ("timeout", "unavailable"))
    denied = getattr(source, "denied_owners", ())
    lost = {owner for owner in owners if owner not in binding.targets or owner in denied
            or not verified_log_read(state, owner, allow_partial=True, source=source)}
    if rp:
        if any(row["source"] == "logs" and "outcome" in row and not source.valid_query_time(row)
               for row in state["evidence"]):
            gaps.append("invalid_query_time")
        if lost:
            # Discard an obsolete paging failure only when no other owner shares it.
            stale = {gap for owner in lost for gap in source.query_limitations(owner)}
            active = set()
            for step in attempts:
                owner = step["itemId"]
                if owner in lost:
                    stale.add(step.get("outcome"))
                else:
                    active.add(step.get("outcome"))
                    active.update(source.query_limitations(owner))
            obsolete = (stale - active) & {"partial", "not_found", "timeout", "unavailable"}
            gaps[:] = [gap for gap in gaps if gap not in obsolete]
        cited = {ref for step in state["steps"] if step.get("operation") == "logs"
                 and step.get("itemId") not in lost for ref in step.get("refs", [])}
        if any(row["source"] == "logs" and "assertion" in row and row["id"] not in cited
               and not source.valid_event_time(row) for row in state["evidence"]):
            gaps.append("invalid_time")
        orphaned = {row["id"] for row in state["evidence"] if row["source"] == "logs" and row["id"] not in cited}
    else:
        orphaned = set()
    if not lost and not invalid and not orphaned:
        return state
    if invalid:
        gaps.append("invalid_child")
    if lost or orphaned:
        gaps.append("unsupported_claim")

    def affected(operation: str, owner: int) -> bool:
        return operation in ("reference", "trace") or operation == "logs" and owner in lost

    hidden = dict(refs=[], coverage=unknown_coverage(), outcome="invalid")
    steps = [step | hidden if affected(step.get("operation"), step.get("itemId")) else step
             for step in state["steps"]]
    if invalid:
        steps[0] = steps[0] | {"refs": [ref for ref in steps[0]["refs"] if ref not in invalid]}
    return state | {
        "evidence": [row for row in state["evidence"]
                     if row["id"] not in invalid and row["id"] not in orphaned
                     and not affected(row["source"], row["itemId"])],
        "steps": steps,
    }


def check_limits(limits: Limits) -> None:
    if not (
        type(limits["actions"]) is int and 0 <= limits["actions"] <= 8
        and type(limits["reads"]) is int and 0 <= limits["reads"] <= 16
        and type(limits["seconds"]) in (int, float) and 0 <= limits["seconds"] <= 30
    ):
        raise ValueError("Invalid investigation limits")


def initial_state(request: Request, limits: Limits) -> State:
    """Create graph input only on first admission. Resume from a saved graph with None."""
    check_limits(limits)
    skills = {"bind_failed_attempt": VERSION, "read_attempt_logs": VERSION}
    if request.get("rule") == AMOUNT_RULE:
        skills.update(compare_reference=VERSION, trace_input=VERSION)
    return {
        "version": VERSION, "request": request, "limits": limits,
        "remaining": Budget(actions=limits["actions"], reads=limits["reads"]),
        "skills": skills, "steps": [], "evidence": [], "claims": [], "decisions": [],
        "gaps": [], "repeat": False,
    }


def build_graph(
    request: Request, *, evidence_source: EvidenceSource, limits: Limits,
    clock: Callable[[], float] = monotonic, checkpointer: Checkpointer = None,
    before_read: Callable[[int, str, int], None] | None = None,
) -> CompiledStateGraph:
    """Use the same graph for fresh and resumed investigations. The worker commits its report."""
    check_limits(limits)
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
        number = len(state["steps"]) + 1
        with span(route["skill"], target=route["itemId"], **remaining) as detail:
            if before_read is not None:
                before_read(number, route["operation"], route["itemId"])
            read = execute_read(state, route, evidence_source, clock, deadline)
            detail.update(outcome=read.outcome, refs=[row["id"] for row in read.evidence])
            if read.coverage["total"] is not None:
                detail.update(total=read.coverage["total"], returned=read.coverage["returned"],
                              pages=len(read.coverage["pages"]))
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
        updates = {"evidence": state["evidence"] + read.evidence, "remaining": remaining,
                   "steps": state["steps"] + [step], "gaps": state["gaps"] + gaps, "repeat": read.retry}
        if rp and checkpointer:
            updates["reader_state"] = rp.snapshot()
        return updates

    def review_findings(state: State, *, final: bool = False) -> dict:
        with span("review_before_report" if final else "verify_claims") as detail:
            access = current_access(state, evidence_source, withdrawn=rp.access_failure if rp else None)
            visible = state | access
            if rp and visible["evidence"]:
                gaps = list(visible["gaps"])
                retained = withdraw_unverified_queries(visible, rp, gaps)
                if retained is not visible:
                    visible = retained | {"gaps": gaps}
                    access.update(steps=visible["steps"], evidence=visible["evidence"])
            review = propose_findings(visible, **authority)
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
        gaps = list(dict.fromkeys(state["gaps"]))
        stop = reviewed_stop(state, route["reason"], gaps) if rp else route["reason"]
        if stop not in ("complete", "evidence_gap") and stop not in gaps:
            gaps.append(stop)
        step = Step(
            **route, step=len(state["steps"]) + 1, refs=[],
            charged=Budget(actions=0, reads=0), remaining=state["remaining"],
        )
        with span("publish_report", **state["remaining"]) as detail:
            published = publish_report(state, gaps, stop, **authority)
            detail.update(reason=published["stopReason"], facts=published["facts"])
        if rp:
            step.update(reason=published["stopReason"], missing=published["limitations"])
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
    return graph.compile(checkpointer=checkpointer)


def investigate(
    request: Request, *, evidence_source: EvidenceSource, limits: Limits,
    clock: Callable[[], float] = monotonic,
) -> Investigation:
    graph = build_graph(request, evidence_source=evidence_source, limits=limits, clock=clock)
    return graph.invoke(initial_state(request, limits), config={"recursion_limit": 3 * limits["actions"] + 5})
