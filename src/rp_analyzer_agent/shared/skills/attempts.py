"""Bind the failing execution before interpreting any search result."""

from dataclasses import dataclass
from datetime import UTC, datetime

from rp_analyzer_agent.contracts import AMOUNT_RULE, VERSION, Evidence, Request, Scope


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


def valid_request(request: Request) -> bool:
    return (
        all(identifier(request.get(key)) for key in ("investigationId", "instance", "project", "environment"))
        and item_id(request.get("launchId"))
        and item_id(request.get("attemptId"))
        and utc_time(request.get("cutoff")) is not None
        and request.get("authority") == "offline-reader"
        and request.get("goal") == "investigate_failure"
        and request.get("profile") == VERSION
        and ("rule" not in request or request["rule"] == AMOUNT_RULE)
    )


def matches_scope(request: Scope, scope: dict) -> bool:
    return (
        isinstance(scope, dict)
        and item_id(scope.get("launchId"))
        and all(scope.get(key) == request[key] for key in ("instance", "project", "environment", "launchId"))
    )


def consistent_ownership(row: dict, scope: Scope, attempt: int) -> bool:
    """Optional flat and nested declarations must agree with the authorized source."""
    return (
        ("scope" not in row or matches_scope(scope, row["scope"]))
        and ("launchId" not in row or item_id(row["launchId"]))
        and ("attemptId" not in row or item_id(row["attemptId"]) and row["attemptId"] == attempt)
        and all(row.get(key, scope[key]) == scope[key]
                for key in ("instance", "project", "environment", "launchId"))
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


def owns_retry(request: Request, failed: Evidence, final: Evidence, link: dict) -> bool:
    return (
        final["itemId"] != failed["itemId"] and final.get("type") == "TEST"
        and final.get("launchId") == request["launchId"]
        and matches_scope(request, final["scope"])
        and identifier(final.get("uuid")) and final["uuid"] != failed["uuid"]
        and identifier(final.get("status"))
        and final.get("testCaseId") == failed["testCaseId"]
        and item_id(link.get("id"))
        and link.get("id") == failed["itemId"] and link.get("uuid") == failed["uuid"]
        and link.get("status") == failed["status"]
    )


def bind_failed_attempt(request: Request, evidence: list[Evidence]) -> Binding:
    items = [row for row in evidence if row["source"] == "items"]
    attempts = [item for item in items if item["itemId"] == request["attemptId"]]
    if len(attempts) != 1:
        return Binding(gaps=("invalid_binding",))

    failed = attempts[0]
    if not (
        failed.get("type") == "TEST" and failed.get("status") == "FAILED"
        and identifier(failed.get("uuid")) and identifier(failed.get("testCaseId"))
        and matches_scope(request, failed["scope"])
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
    if not children and not failed.get("hasChildren"):
        return Binding(support, retry, (failed["itemId"],), gaps)
    targets = []
    for child in children:
        if child.get("launchId") != request["launchId"]:
            gaps += ("crossed_launch",)
        elif not matches_scope(request, child["scope"]) or not identifier(child.get("uuid")):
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
