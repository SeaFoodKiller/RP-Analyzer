"""Normalize authorized reads before any rows can enter the graph."""

from collections.abc import Callable
from dataclasses import dataclass, field

from rp_analyzer_agent.contracts import (
    VERSION, Coverage, Evidence, EvidenceSource, Investigation, Outcome, Request, Route,
)
from rp_analyzer_agent.shared.skills.attempts import (
    bind_failed_attempt, identifier, item_id, matches_scope, utc_time, valid_request,
)

from .routing import applicable_checks
from .verification import assertion_context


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
    page_count = max(1, (total + size - 1) // size)
    complete = (
        payload["outcome"] == "ok" and len(logs) == total
        and len(pages) == page_count and pages == list(range(1, page_count + 1))
    )
    if not complete:
        return Read("partial", coverage, retry=payload.get("repeat") is True)
    return Read("complete" if logs else "empty", coverage)


def selected_fields(row: dict, fields: tuple[str, ...]) -> dict:
    """Drop free text, attachments and nested data outside the read contract."""
    return {
        key: row[key] for key in fields if key in row
        and (row[key] is None or type(row[key]) in (int, str, bool))
    }


def read_items(payload: dict, provenance: dict) -> Read:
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
        if "retries" in item:
            links = item["retries"]
            if not isinstance(links, list) or not all(isinstance(link, dict) for link in links):
                return Read("invalid", gaps=("invalid_binding",))
            details["retries"] = [selected_fields(link, ("id", "uuid", "status")) for link in links]
        evidence.append(Evidence(
            **provenance, id=f"item:{item['id']}", itemId=item["id"], complete=True, **details,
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


def event_gap(time: object, captured: str, cutoff: str) -> str | None:
    """Event time controls inclusion. Capture time only bounds what was observable."""
    event = utc_time(time)
    if not event or event > utc_time(captured):
        return "invalid_time"
    return "after_cutoff" if event > utc_time(cutoff) else None


def read_logs(payload: dict, provenance: dict, target: int, cutoff: str) -> Read:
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
        gap = event_gap(log.get("time"), provenance["capturedAt"], cutoff)
        if gap:
            read.gaps += (gap,)
            continue
        if "assertion" not in log:
            continue
        if not isinstance(log["assertion"], dict):
            read.gaps += ("invalid_assertion",)
            continue
        fields = ("id", "expected", "actual", "currency", "snapshot", "source", "version")
        assertion = selected_fields(log["assertion"], fields)
        read.evidence.append(Evidence(
            **(provenance | {"eventTime": log["time"]}), id=f"log:{log['id']}",
            itemId=target, complete=complete, assertion=assertion,
        ))
    return read


def calculation_matches_request(row: object, request: Request, assertion_id: str | None) -> bool:
    """A row may repeat the source scope, but cannot override any part of it."""
    return (
        isinstance(row, dict) and item_id(row.get("attemptId"))
        and row["attemptId"] == request["attemptId"]
        and identifier(assertion_id) and row.get("assertionId") == assertion_id
        and ("scope" not in row or matches_scope(request, row["scope"]))
        and ("launchId" not in row or item_id(row["launchId"]))
        and all(row.get(key, request[key]) == request[key]
                for key in ("instance", "project", "environment", "launchId"))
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
    fields = ("id", "attemptId", "assertionId", "time", "currency", "snapshot", "source",
              "version", "rule", "quantity", "unit", "validFrom", "validUntil", "side")
    selected = []
    for row in rows:
        gap = event_gap(row.get("time"), provenance["capturedAt"], request["cutoff"])
        if gap:
            return Read("invalid", gaps=(gap,))
        selected.append(selected_fields(row, fields))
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
    if not valid_request(request) or not item_id(target) or route["action"] != "run":
        return Read("invalid")
    if not any(check.matches(route) for check in applicable_checks(state)):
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
        return Read("denied")
    if not isinstance(payload, dict):
        return Read("invalid")
    outcome = payload.get("outcome")
    # Check failures before inspecting even a single field of a stale result.
    if outcome in ("denied", "timeout", "unavailable"):
        return Read(outcome)
    if outcome not in ("ok", "partial") or payload.get("version") != VERSION:
        return Read("invalid")
    if not matches_scope(request, payload.get("scope")):
        return Read("invalid", gaps=("invalid_scope",))
    if not utc_time(payload.get("capturedAt")):
        return Read("invalid", gaps=("invalid_time",))

    provenance = dict(
        source=operation, version=payload["version"], eventTime=None,
        scope=selected_fields(payload["scope"], ("instance", "project", "environment", "launchId")),
        capturedAt=payload["capturedAt"], attemptId=request["attemptId"], redacted=True,
    )
    if operation == "items":
        return read_items(payload, provenance)
    if operation == "logs":
        return read_logs(payload, provenance, target, request["cutoff"])
    if operation in ("reference", "trace"):
        assertion_id = request.get("assertionId")
        if "assertionId" not in request:
            binding = bind_failed_attempt(request, state["evidence"])
            logs = assertion_context(request, binding, state["evidence"], [])
            if len(logs) == 1:
                assertion_id = logs[0]["assertion"]["id"]
        return read_calculation_inputs(payload, provenance, request, bound_assertion_id=assertion_id)
    return Read("invalid")
