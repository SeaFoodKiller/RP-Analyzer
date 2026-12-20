"""Normalize authorized reads before any rows can enter the graph."""

from collections.abc import Callable
from dataclasses import dataclass, field

from rp_analyzer_agent.contracts import (
    CALCULATION_ROW_FIELDS, VERSION, Coverage, Evidence, EvidenceSource, Investigation, Outcome, Request, Route,
)
from rp_analyzer_agent.shared.skills.attempts import (
    complete_log_coverage, consistent_ownership, event_gap, identifier, item_id, matches_scope,
    utc_time, valid_request,
)

from rp_analyzer_agent.observation import span

from .routing import applicable_checks
from .verification import assertion_context, verified_binding


def unknown_coverage() -> Coverage:
    return {"total": None, "pages": [], "pageSize": None, "returned": 0}


@dataclass
class Read:
    outcome: Outcome
    coverage: Coverage = field(default_factory=unknown_coverage)
    evidence: list[Evidence] = field(default_factory=list)
    gaps: tuple[str, ...] = ()
    retry: bool = False


def assess_coverage(payload: dict) -> Read:
    logs = payload.get("logs")
    total, pages, size = payload.get("total"), payload.get("pages"), payload.get("pageSize")
    if not (
        isinstance(logs, list) and type(total) is int and total >= len(logs)
        and item_id(size) and isinstance(pages, list) and all(map(item_id, pages))
    ):
        return Read("invalid")
    coverage = Coverage(total=total, pages=pages, pageSize=size, returned=len(logs))
    if payload["outcome"] != "ok" or not complete_log_coverage(coverage):
        return Read("partial", coverage, retry=payload.get("repeat") is True)
    return Read("complete" if logs else "empty", coverage)


def selected_fields(row: dict, fields: tuple[str, ...]) -> dict:
    """Drop free text, attachments and nested data outside the read contract."""
    return {
        key: row[key] for key in fields if key in row
        and (row[key] is None or type(row[key]) in (int, str, bool))
    }


def read_items(payload: dict, provenance: dict, *, live: bool = False) -> Read:
    if payload["outcome"] != "ok":
        return Read("partial")
    items = payload.get("items")
    if not isinstance(items, list):
        return Read("invalid")
    evidence = []
    visible = []
    gaps = ()
    seen = set()
    for item in items:
        if not isinstance(item, dict) or not item_id(item.get("id")) or item["id"] in seen:
            return Read("invalid", gaps=("invalid_binding",))
        seen.add(item["id"])
        if "launchId" in item and not item_id(item["launchId"]):
            return Read("invalid", gaps=("invalid_binding",))
        # A crossed launch is a limitation, never evidence in the authorized scope.
        if "launchId" in item and item["launchId"] != provenance["scope"]["launchId"]:
            gaps = ("crossed_launch",)
            continue
        visible.append(item)
        details = selected_fields(
            item, ("uuid", "launchId", "testCaseId", "type", "parent", "status", "hasChildren"),
        )
        if live:
            details.update(selected_fields(item, ("rawType", "hasNestedSteps", "hasStats", "endTime", "mapping")))
        if "retries" in item:
            links = item["retries"]
            if not isinstance(links, list) or not all(isinstance(link, dict) for link in links):
                return Read("invalid", gaps=("invalid_binding",))
            details["retries"] = [selected_fields(link, ("id", "uuid", "status")) for link in links]
        evidence.append(Evidence(
            **(provenance | {"eventTime": item.get("eventTime")} if live else provenance),
            id=f"item:{item['id']}", itemId=item["id"], complete=True, **details,
        ))
    original = next((item for item in visible if item["id"] == provenance["attemptId"]), {})
    # A declared but missing step differs from one rejected above for its launch.
    if original.get("hasChildren") and not any(
        item.get("type") == "STEP" and item.get("parent") == original["id"] for item in items
    ):
        gaps += ("invalid_binding",)
    name = original.get("name")
    for item, raw in zip(evidence, visible):
        if item["itemId"] != provenance["attemptId"] and identifier(name) and name == raw.get("name"):
            item["sameName"] = True
    count = len(items)
    return Read("complete" if count else "empty",
                Coverage(total=count, pages=[], pageSize=None, returned=count), evidence, gaps)


def read_logs(payload: dict, provenance: dict, target: int, request: Request) -> Read:
    if not item_id(payload.get("itemId")) or payload["itemId"] != target:
        return Read("invalid")
    read = assess_coverage(payload)
    if read.outcome == "invalid":
        return read
    complete = read.outcome != "partial"
    read.evidence.append(Evidence(
        **provenance, id=f"logs:{target}", itemId=target, complete=complete,
        outcome=read.outcome, coverage=read.coverage,
    ))
    seen = set()
    for log in payload["logs"]:
        if not (
            isinstance(log, dict) and item_id(log.get("id")) and log["id"] not in seen
            and item_id(log.get("itemId")) and log["itemId"] == target
        ):
            return Read("invalid", gaps=("invalid_binding",))
        seen.add(log["id"])
        gap = event_gap(log.get("time"), provenance["capturedAt"], request["cutoff"])
        if gap:
            read.gaps += (gap,)
            continue
        if "assertion" not in log:
            continue
        if not isinstance(log["assertion"], dict):
            read.gaps += ("invalid_assertion",)
            continue
        # Never apply the envelope's scope over a conflicting assertion.
        if not all(consistent_ownership(row, request, target)
                   for row in (log, log["assertion"])):
            return Read("invalid", read.coverage, gaps=("invalid_scope",))
        fields = ("id", "expected", "actual", "currency", "snapshot", "source", "version")
        assertion = selected_fields(log["assertion"], fields)
        read.evidence.append(Evidence(
            **(provenance | {"eventTime": log["time"]}), id=f"log:{log['id']}",
            itemId=target, complete=complete, assertion=assertion,
            **({"page": log["page"]} if request["authority"] == "rp-reader" and "page" in log else {}),
        ))
    return read


def calculation_matches_request(row: object, request: Request, assertion_id: str | None) -> bool:
    """A row may repeat the source scope, but cannot override any part of it."""
    return (
        isinstance(row, dict) and item_id(row.get("attemptId"))
        and identifier(assertion_id) and row.get("assertionId") == assertion_id
        and consistent_ownership(row, request, request["attemptId"])
    )


def read_calculation_inputs(
    payload: dict, provenance: dict, request: Request, *, bound_assertion_id: str | None = None,
) -> Read:
    if payload["outcome"] != "ok":
        return Read("partial")
    rows = payload.get("rows")
    if not isinstance(rows, list):
        return Read("invalid")
    coverage = Coverage(total=len(rows), pages=[], pageSize=None, returned=len(rows))
    assertion_id = request.get("assertionId", bound_assertion_id)
    # Filtering one row could make the remaining trace appear unique. Reject the batch.
    if not all(calculation_matches_request(row, request, assertion_id) for row in rows):
        return Read("invalid", coverage, gaps=("invalid_" + provenance["source"],))
    selected = []
    for row in rows:
        gap = event_gap(row.get("time"), provenance["capturedAt"], request["cutoff"])
        if gap:
            return Read("invalid", coverage, gaps=(gap,))
        selected.append(selected_fields(row, CALCULATION_ROW_FIELDS))
    target = request["attemptId"]
    outcome = "complete" if rows else "empty"
    record = Evidence(
        **provenance, id=f"{provenance['source']}:{target}", itemId=target, complete=True,
        outcome=outcome, rows=selected,
    )
    return Read(outcome, coverage, [record])


def execute_read(
    state: Investigation, route: Route, source: EvidenceSource, clock: Callable[[], float], deadline: float,
) -> Read:
    """Use only an applicable read with its bound target, even for a stale route."""
    request = state["request"]
    operation, target = route.get("operation"), route.get("itemId")
    if not valid_request(request, source) or not item_id(target) or route["action"] != "run":
        return Read("invalid")
    if not any(check.matches(route) for check in applicable_checks(state, source=source)):
        return Read("invalid")
    if min(state["remaining"].values()) < 1 or clock() >= deadline:
        return Read("timeout", gaps=("budget_exhausted",))
    if source.permitted(operation) is not True:
        return Read("denied")
    try:
        payload = source.read(operation, target)
    except PermissionError:
        return Read("denied")
    except TimeoutError:
        return Read("timeout")
    except OSError:
        return Read("unavailable")
    if clock() >= deadline:
        return Read("timeout")
    if source.permitted(operation) is not True:
        if request["authority"] == "rp-reader":
            failure = getattr(source, "access_failure", None)
            if failure in ("timeout", "unavailable", "invalid"):
                return Read(failure)
        return Read("denied")
    if not isinstance(payload, dict):
        return Read("invalid")
    outcome = payload.get("outcome")
    # Check failures before inspecting even a single field of a stale result.
    gaps = ()
    if request["authority"] == "rp-reader":
        allowed = {"not_found", "ambiguous_order", "invalid_binding", "invalid_assertion", "invalid_time",
                   "invalid_scope", "partial", "timeout", "unavailable", "budget_exhausted"}
        gaps = tuple(g for g in payload.get("limitations", []) if g in allowed)
    if outcome in ("denied", "timeout", "unavailable", "invalid"):
        return Read(outcome, gaps=tuple(dict.fromkeys((*gaps, outcome))) if gaps else ())
    if outcome not in ("ok", "partial") or payload.get("version") != VERSION:
        return Read("invalid")
    if not matches_scope(request, payload.get("scope"), owner=target):
        return Read("invalid", gaps=("invalid_scope",))
    if not utc_time(payload.get("capturedAt")):
        return Read("invalid", gaps=("invalid_time",))

    provenance = dict(
        source=operation, version=payload["version"], eventTime=None,
        scope=selected_fields(payload["scope"], ("instance", "project", "environment", "launchId")),
        capturedAt=payload["capturedAt"], attemptId=request["attemptId"], redacted=True,
    )
    if operation == "items":
        return read_items(payload, provenance, live=request["authority"] == "rp-reader")
    if operation == "logs":
        with span("extract_assertion", target=target) as detail:
            read = read_logs(payload, provenance, target, request)
            read.gaps += gaps
            assertions = [row for row in read.evidence if "assertion" in row]
            detail.update(outcome=read.outcome, assertions=len(assertions),
                          refs=[row["id"] for row in assertions])
            if len(assertions) == 1:
                detail["page"] = assertions[0].get("page")
            return read
    if operation in ("reference", "trace"):
        assertion_id = request.get("assertionId")
        if "assertionId" not in request:
            binding = verified_binding(state)
            logs = assertion_context(state, binding, [])
            if len(logs) == 1:
                assertion_id = logs[0]["assertion"]["id"]
        return read_calculation_inputs(payload, provenance, request, bound_assertion_id=assertion_id)
    return Read("invalid")
