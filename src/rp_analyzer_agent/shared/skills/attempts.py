"""Bind the failing execution before interpreting any search result."""

from dataclasses import dataclass
from datetime import UTC, datetime

from rp_analyzer_agent.contracts import AMOUNT_RULE, VERSION, Coverage, Evidence, EvidenceSource, Request


def utc_time(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        instant = datetime.fromisoformat(value)
    except ValueError:
        return None
    return instant if instant.tzinfo == UTC else None


def identifier(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def item_id(value: object) -> bool:
    return type(value) is int and value > 0


def valid_request(request: Request, source: EvidenceSource | None = None) -> bool:
    """A profile selects a contract. Only its bound adapter confers live access."""
    if request.get("authority") == "rp-reader":
        from rp_analyzer_agent.adapters.reportportal import RPSource

        if not isinstance(source, RPSource) or "rule" in request or not source.is_authorized(request):
            return False
    elif request.get("authority") != "offline-reader" or hasattr(type(source), "is_authorized"):
        return False
    return (
        all(identifier(request.get(key)) for key in ("investigationId", "instance", "project", "environment"))
        and item_id(request.get("launchId"))
        and item_id(request.get("attemptId"))
        and utc_time(request.get("cutoff")) is not None
        and request.get("goal") == "investigate_failure"
        and request.get("profile") == VERSION
        and ("rule" not in request or request["rule"] == AMOUNT_RULE)
    )


def declared_id_matches(row: dict, key: str, expected: int) -> bool:
    return key not in row or item_id(row[key]) and row[key] == expected


def matches_scope(request: Request, scope: dict, *, owner: int | None = None) -> bool:
    return (
        isinstance(scope, dict)
        and item_id(scope.get("launchId"))
        and declared_id_matches(scope, "attemptId", request["attemptId"])
        and (owner is None or declared_id_matches(scope, "itemId", owner))
        and all(scope.get(key) == request[key] for key in ("instance", "project", "environment", "launchId"))
    )


def consistent_ownership(row: dict, request: Request, owner: int) -> bool:
    """A child log's item can differ from the failed attempt. Both IDs must agree when repeated."""
    return (
        ("scope" not in row or matches_scope(request, row["scope"], owner=owner))
        and declared_id_matches(row, "launchId", request["launchId"])
        and declared_id_matches(row, "attemptId", request["attemptId"])
        and declared_id_matches(row, "itemId", owner)
        and all(row.get(key, request[key]) == request[key] for key in ("instance", "project", "environment"))
    )


def complete_log_coverage(coverage: Coverage) -> bool:
    """Require every reported row and each page exactly once, including page one for zero rows."""
    total, pages, size = coverage.get("total"), coverage.get("pages"), coverage.get("pageSize")
    if not (type(total) is int and total >= 0 and item_id(size) and isinstance(pages, list)):
        return False
    count = max(1, (total + size - 1) // size)
    return (
        type(coverage.get("returned")) is int and coverage["returned"] == total
        and len(pages) == count and all(item_id(page) and page == i for i, page in enumerate(pages, 1))
    )


def event_gap(time: object, captured: object, cutoff: object) -> str | None:
    """Event time controls inclusion. Capture time only bounds what was observable."""
    event, capture, limit = utc_time(time), utc_time(captured), utc_time(cutoff)
    if not event or not capture or not limit or event > capture:
        return "invalid_time"
    return "after_cutoff" if event > limit else None


@dataclass(frozen=True)
class Binding:
    support: tuple[str, ...] = ()
    retry: Evidence | None = None
    targets: tuple[int, ...] = ()
    gaps: tuple[str, ...] = ()


def complete_item(request: Request, item: Evidence) -> bool:
    """Each binding needs its own intact row, including the owner of any child logs."""
    owner = item.get("itemId")
    if request.get("authority") == "rp-reader":
        start, end = utc_time(item.get("eventTime")), utc_time(item.get("endTime"))
        if not start or not end or start > end or event_gap(
            item.get("endTime"), item.get("capturedAt"), request["cutoff"],
        ):
            return False
    return (
        item.get("source") == "items" and item_id(owner) and item.get("id") == f"item:{owner}"
        and item.get("attemptId") == request["attemptId"] and "scope" in item
        and item.get("version") == VERSION and item.get("redacted") is True
        and item.get("complete") is True and consistent_ownership(item, request, owner)
        and utc_time(item.get("capturedAt")) is not None
        and "outcome" not in item
    )


def owns_retry(request: Request, failed: Evidence, final: Evidence, link: dict) -> bool:
    return (
        complete_item(request, final) and final["itemId"] != failed["itemId"] and final.get("type") == "TEST"
        and final.get("launchId") == request["launchId"]
        and identifier(final.get("uuid")) and final["uuid"] != failed["uuid"]
        and identifier(final.get("status"))
        and final.get("testCaseId") == failed["testCaseId"]
        and item_id(link.get("id"))
        and link.get("id") == failed["itemId"] and link.get("uuid") == failed["uuid"]
        and link.get("status") == failed["status"]
    )


def bind_failed_attempt(request: Request, evidence: list[Evidence], *, parent_logs=False) -> Binding:
    items = [row for row in evidence if row["source"] == "items"]
    attempts = [item for item in items if item["itemId"] == request["attemptId"]]
    if len(attempts) != 1:
        return Binding(gaps=("invalid_binding",))

    failed = attempts[0]
    if not (
        failed.get("type") == "TEST" and failed.get("status") == "FAILED"
        and identifier(failed.get("uuid")) and identifier(failed.get("testCaseId"))
        and complete_item(request, failed)
    ):
        return Binding(gaps=("invalid_binding",))

    owners = [
        final for final in items
        for link in final.get("retries", [])
        if owns_retry(request, failed, final, link)
    ]
    retry = owners[0] if len(owners) == 1 else None
    support = (failed["id"],)
    # A missing launch may be recovered only from one corroborating final item.
    if "launchId" not in failed and retry:
        support += (retry["id"],)
    elif failed.get("launchId") != request["launchId"]:
        return Binding(gaps=("invalid_binding",))
    gaps = ("ambiguous_retry",) if len(owners) > 1 else ()
    children = [
        item for item in items
        if item.get("type") == "STEP" and item_id(item.get("parent")) and item["parent"] == failed["itemId"]
    ]
    if not children and not failed.get("hasChildren") and not failed.get("hasNestedSteps"):
        return Binding(support, retry, (failed["itemId"],), gaps)
    targets = [failed["itemId"]] if parent_logs else []
    for child in children:
        if child.get("launchId") != request["launchId"]:
            gaps += ("crossed_launch",)
        elif not complete_item(request, child) or not identifier(child.get("uuid")):
            gaps += ("invalid_binding",)
        else:
            targets.append(child["itemId"])
    return Binding(support, retry, tuple(sorted(targets)), gaps)


def assertion_matches_request(request: Request, assertion: dict) -> bool:
    """The original snapshot has no expected ID. A supplied blank one is invalid."""
    return identifier(assertion.get("id")) and (
        "assertionId" not in request or assertion["id"] == request["assertionId"]
    )


def verify_log_absence(read: Evidence) -> bool:
    """A complete successful original query is the entire scope of this claim."""
    coverage = read["coverage"]
    return (
        read["outcome"] == "empty" and read["complete"]
        and coverage["total"] == 0 and coverage["pages"] == [1]
        and coverage["returned"] == 0
    )
