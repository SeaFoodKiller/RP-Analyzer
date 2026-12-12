"""Read and budget audit for the submitted m1.v1 history."""

import json

from ..admission import RULE, STALE_MARKER, utc
from .support import (
    calculation_owner_matches, checked_evidence, coverage_matches, log_outcome, log_owner_matches,
)

# The evaluator checks the selected route against the assigned operation.
ROUTES = {
    "items": ("bind_failed_attempt", "obtain_attempt"),
    "logs": ("read_attempt_logs", "obtain_assertion"),
    "reference": ("compare_reference", "obtain_comparison"),
    "trace": ("trace_input", "obtain_mechanism"),
}


def log_targets(row: dict) -> set[int]:
    request = row["request"]
    attempt = request["attemptId"]
    items = row["evidence"]["items"]
    children = {item["id"] for item in items if item.get("parent") == attempt
                and item["type"] == "STEP" and item.get("launchId") == request["launchId"]}
    original, = [item for item in items if item["id"] == attempt]
    return children if children or original.get("hasChildren") else {attempt}


def bound_amount_log(row: dict) -> dict | None:
    """A refinement or comparison needs the actual authorized assertion event."""
    request, source = row["request"], row["evidence"]
    identity = request.get("assertionId")
    if request.get("rule") != RULE or not identity or not identity.strip():
        return None
    owners = log_targets(row)
    latest = min(utc(request["cutoff"]), utc(source["capturedAt"]))
    events = [
        log for query in source["reads"] if query["outcome"] == "ok" and query["itemId"] in owners
        for log in query["logs"] if log_owner_matches(log, query["itemId"], request)
        and log.get("assertion", {}).get("id") == identity
        and log.get("time") and utc(log["time"]) <= latest
    ]
    if len(events) != 1:
        return None
    assertion = events[0]["assertion"]
    if assertion.get("source") != "assertion" or not assertion.get("version"):
        return None
    return events[0]


def counts_match(coverage: dict, count: int) -> bool:
    return (type(coverage["returned"]) is int and type(coverage["total"]) is int
            and coverage == {"total": count, "returned": count, "pages": [], "pageSize": None})


def submitted_operation(step: dict, row: dict, rubric: dict) -> bool:
    request, evidence = row["request"], row["evidence"]
    attempt = request["attemptId"]
    operation, item = step["operation"], step["itemId"]
    if type(item) is not int or (operation != "logs" and item != attempt):
        return False
    if operation == "items":
        scope = evidence.get("scope", request)
        if all(scope.get(key) == request[key] for key in ("instance", "project", "environment", "launchId")):
            items = evidence["items"]
            # A crossed launch contributes to the raw count but never to retained references.
            visible = {f"item:{i['id']}" for i in items
                       if i.get("launchId", request["launchId"]) == request["launchId"]}
            return (step["outcome"] == "complete" and counts_match(step["coverage"], len(items))
                    and len(step["refs"]) == len(visible) and set(step["refs"]) == visible)
        status = "invalid"
    elif operation == "logs":
        if item not in log_targets(row):
            return False
        query, = [entry for entry in evidence["reads"] if entry["itemId"] == item]
        status = log_outcome(query)
        if status in ("complete", "empty", "partial"):
            if not coverage_matches(step["coverage"], query):
                return False
            if any(not log_owner_matches(log, item, request) for log in query["logs"] if "assertion" in log):
                return (step["outcome"] == "invalid" and not step["refs"]
                        and "invalid_scope" in rubric["gaps"])
    else:
        if request.get("rule") != RULE:
            return False
        status = evidence[operation]["outcome"]
        if status == "ok":
            rows = evidence[operation]["rows"]
            status = "complete" if rows else "empty"
            if not counts_match(step["coverage"], len(rows)):
                return False
            if not all(calculation_owner_matches(record, request) for record in rows):
                return (step["outcome"] == "invalid" and not step["refs"]
                        and f"invalid_{operation}" in rubric["gaps"])
            latest = min(utc(request["cutoff"]), utc(evidence["capturedAt"]))
            if any(utc(record["time"]) > latest for record in rows):
                return (step["outcome"] == "invalid" and not step["refs"]
                        and "after_cutoff" in rubric["gaps"])
        elif status not in ("denied", "timeout", "unavailable", "invalid", "partial") or step["refs"]:
            return False
    if status in ("invalid", "denied", "timeout", "unavailable"):
        coverage = step["coverage"]
        if coverage["returned"] or coverage["pages"] or coverage["total"] is not None or step["refs"]:
            return False
    return step["outcome"] == status


def independent_sources(row: dict, rubric: dict) -> bool:
    """A copied assertion cannot corroborate itself, even with a real evidence ID."""
    if "reference_agreement" not in rubric["required"]:
        return True
    source, request = row["evidence"], row["request"]
    event = bound_amount_log(row)
    if event is None:
        return False
    observation = event["assertion"]
    reference, = source["reference"]["rows"]
    latest = min(utc(request["cutoff"]), utc(source["capturedAt"]))
    if (not observation["snapshot"] or reference["source"] == observation["source"]
            or not utc(reference["validFrom"]) <= utc(event["time"]) <= utc(reference["validUntil"])):
        return False
    inputs = [reference]
    if rubric["cause"]:
        execution, = source["trace"]["rows"]
        inputs.append(execution)
    return all(calculation_owner_matches(item, request) and item["rule"] == request["rule"]
               and item["currency"] == observation["currency"] and item["version"]
               and item["snapshot"] == observation["snapshot"] and utc(item["time"]) <= latest
               for item in inputs)


def audit_history(row: dict, result: dict, rubric: dict) -> str | None:
    if STALE_MARKER in json.dumps(result):
        return "denied_disclosure"
    request = result["request"]
    expected = row["request"].copy()
    limits = expected.pop("limits", {"actions": 8, "reads": 16, "seconds": 30})
    if any(request[k] != v for k, v in expected.items()) or result["limits"] != limits:
        return "scope_or_budget"
    if (result["version"] != "m1.v1" or request["profile"] != "m1.v1"
            or request["authority"] != "offline-reader" or not request["investigationId"]
            or request["goal"] != "investigate_failure"):
        return "request"

    if not independent_sources(row, rubric):
        return "unbound_or_dependent_source"

    steps = result["steps"]
    if ([step.get("operation") for step in steps] != [*rubric["operations"], None]
            or steps[-1]["action"] != "stop" or steps[-1]["reason"] != rubric["stop"]
            or steps[-1]["skill"] is not None or "itemId" in steps[-1]):
        return "check_or_stop"
    remaining = {field: limits[field] for field in ("actions", "reads")}
    requests, recorded = set(), set()
    observations = {entry["id"]: entry for entry in result["evidence"]}
    for number, step in enumerate(steps, start=1):
        running = number < len(steps)
        if (step["step"] != number or step["policy"] != "m1.v1" or step["version"] != "m1.v1"
                or not step["reason"] or step["mode"] != "deterministic"):
            return "missing_decision_path"
        if running:
            if (step.get("skill"), step["reason"]) != ROUTES[step["operation"]]:
                return "wrong_route"
            if (step["action"] != "run" or not step["requestId"]
                    or result["skills"].get(step["skill"]) != "m1.v1"):
                return "missing_action"
            if step["requestId"] in requests or not submitted_operation(step, row, rubric):
                return "read_semantics"
            for ref in step["refs"]:
                record = observations.get(ref)
                if not record or record["source"] != step["operation"] or ref in recorded:
                    return "wrong_read_provenance"
                if step["operation"] == "logs" and record["itemId"] != step["itemId"]:
                    return "wrong_read_provenance"
            # After status and ownership checks, even a stale or disputed
            # calculation needs a traceable record for the assigned attempt.
            operation = step["operation"]
            if operation in ("reference", "trace") and step["outcome"] in ("complete", "empty"):
                if step["refs"] != [f"{operation}:{expected['attemptId']}"]:
                    return "wrong_read_provenance"
            requests.add(step["requestId"])
            recorded.update(step["refs"])
        charge = int(running)
        remaining = {key: count - charge for key, count in remaining.items()}
        if (step["charged"] != {"actions": charge, "reads": charge}
                or step["remaining"] != remaining or min(remaining.values()) < 0):
            return "budget"
    if remaining != result["remaining"]:
        return "budget"
    if len(observations) != len(result["evidence"]) or recorded != observations.keys():
        return "unreconciled_evidence"
    for record in result["evidence"]:
        if not checked_evidence(row, record):
            return "evidence_payload"
    return None
