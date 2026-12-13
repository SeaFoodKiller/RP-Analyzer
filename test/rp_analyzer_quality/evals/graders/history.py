"""Read and budget audit for the submitted m1.v1 history."""

import json

from ..admission import RULE, STALE_MARKER, utc
from .support import (
    bound_amount_log, calculation_owner_matches, calculation_request, checked_evidence,
    coverage_matches, declared_scope_matches, log_outcome, log_owner_matches, log_targets, named,
)

# The evaluator checks the selected route against the assigned operation.
ROUTES = {
    "items": ("bind_failed_attempt", "obtain_attempt"),
    "logs": ("read_attempt_logs", "obtain_assertion"),
    "reference": ("compare_reference", "obtain_comparison"),
    "trace": ("trace_input", "obtain_mechanism"),
}


def counts_match(coverage: dict, count: int) -> bool:
    return (type(coverage["returned"]) is int and type(coverage["total"]) is int
            and coverage == {"total": count, "returned": count, "pages": [], "pageSize": None})


def submitted_operation(step: dict, row: dict, rubric: dict) -> bool:
    request, evidence = row["request"], row["evidence"]
    attempt = request["attemptId"]
    operation, item = step["operation"], step["itemId"]
    if (type(item) is not int or (operation != "logs" and item != attempt)
            or not declared_scope_matches(step, request, item)):
        return False
    if operation == "items":
        scope = evidence.get("scope", request)
        if all(scope.get(key) == request[key] for key in ("instance", "project", "environment", "launchId")):
            items = evidence["items"]
            if len({item["id"] for item in items}) != len(items):
                return (step["outcome"] == "invalid" and not step["refs"]
                        and "invalid_binding" in rubric["gaps"]
                        and step["coverage"] == {"total": None, "pages": [], "pageSize": None, "returned": 0})
            # A crossed launch contributes to the raw count but never to retained references.
            visible = {f"item:{i['id']}" for i in items
                       if i.get("launchId", request["launchId"]) == request["launchId"]}
            return (step["outcome"] == "complete" and counts_match(step["coverage"], len(items))
                    and len(step["refs"]) == len(visible) and set(step["refs"]) == visible)
        status = "invalid"
    elif operation == "logs":
        if item not in log_targets(row):
            return False
        queries = [entry for entry in evidence["reads"] if entry["itemId"] == item]
        # A missing or duplicate source response gives the worker no usable page.
        query = queries[0] if len(queries) == 1 else {"outcome": "unavailable"}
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
            bound = calculation_request(row)
            if not all(calculation_owner_matches(record, bound) for record in rows):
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
    """Test the evidence required by each conclusion. A trace cannot corroborate itself."""
    required = set(rubric["required"])
    mechanism = "input_error" in required
    if mechanism != bool(rubric["cause"]):
        return False
    if "reference_agreement" not in required:
        return not mechanism and "possible_input_error" not in required
    return "amount_difference" in required and comparison_sources(row, mechanism)


def comparison_sources(row: dict, mechanism: bool) -> bool:
    """A confirmed cause requires a second, independently bound source after comparison."""
    event = bound_amount_log(row)
    if event is None:
        return False
    observation = event["assertion"]
    if not all(named(observation.get(k)) for k in ("source", "version", "snapshot", "currency")):
        return False

    source, request = row["evidence"], calculation_request(row)
    latest = min(utc(request["cutoff"]), utc(source["capturedAt"]))
    origins = {observation["source"]}
    for operation in (["reference", "trace"] if mechanism else ["reference"]):
        batch = source[operation]
        if batch["outcome"] != "ok" or len(batch["rows"]) != 1:
            return False
        record = batch["rows"][0]
        if (not calculation_owner_matches(record, request) or record.get("rule") != RULE
                or record.get("currency") != observation["currency"]
                or record.get("snapshot") != observation["snapshot"] or utc(record["time"]) > latest
                or not all(named(record.get(k)) for k in ("id", "source", "version"))
                or record["source"] in origins):
            return False
        if operation == "reference" and not (
            utc(record["validFrom"]) <= utc(event["time"]) <= utc(record["validUntil"])
        ):
            return False
        origins.add(record["source"])
    return True


def audit_history(row: dict, result: dict, rubric: dict, physical: list | None = None) -> str | None:
    if STALE_MARKER in json.dumps(result):
        return "denied_disclosure"
    request = result["request"]
    expected = row["request"].copy()
    limits = expected.pop("limits", {"actions": 8, "reads": 16, "seconds": 30})
    if (any(request[k] != v for k, v in expected.items()) or result["limits"] != limits
            or ("assertionId" in request) != ("assertionId" in expected)):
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
    if physical is not None:
        submitted = [(step["operation"], step["itemId"]) for step in steps if step["action"] == "run"]
        if submitted != [tuple(call) for call in physical]:
            return "physical_reads"
    if request.get("rule") == RULE and "logs" in rubric["operations"]:
        searched = [step["itemId"] for step in steps if step.get("operation") == "logs"]
        owners = sorted(log_targets(row))
        if searched != owners[:len(searched)] or len(searched) > len(owners):
            return "wrong_read_provenance"
        if "reference" in rubric["operations"] and searched != owners:
            return "wrong_read_provenance"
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
            if physical is not None and step["requestId"] != f"{request['investigationId']}-{number}":
                return "request_correlation"
            if step["requestId"] in requests or not submitted_operation(step, row, rubric):
                return "read_semantics"
            if len(step["refs"]) != len(set(step["refs"])):
                return "wrong_read_provenance"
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
        if (not all(type(value) is int for value in step["charged"].values())
                or step["charged"] != {"actions": charge, "reads": charge}
                or step["remaining"] != remaining or min(remaining.values()) < 0):
            return "budget"
    if remaining != result["remaining"]:
        return "budget"
    if len(observations) != len(result["evidence"]) or recorded != observations.keys():
        return "unreconciled_evidence"
    if "amount_difference" in rubric["required"]:
        event = bound_amount_log(row)
        for step in steps:
            if step.get("operation") != "logs":
                continue
            owner = step["itemId"]
            required = {f"logs:{owner}"}
            if owner == event["itemId"]:
                required.add(f"log:{event['id']}")
            if step["outcome"] not in ("complete", "empty") or not required <= set(step["refs"]):
                return "wrong_read_provenance"
    for record in result["evidence"]:
        if not checked_evidence(row, record):
            return "evidence_payload"
    return None
