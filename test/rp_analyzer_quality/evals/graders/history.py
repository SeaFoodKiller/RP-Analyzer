"""Read and budget audit for the submitted m1.v1 history."""

import json

from ..admission import STALE_MARKER, utc
from .support import checked_evidence, coverage_matches, log_outcome


def submitted_operation(step: dict, row: dict, rubric: dict) -> bool:
    request, evidence = row["request"], row["evidence"]
    attempt = request["attemptId"]
    operation, item = step["operation"], step["itemId"]
    if operation != "logs" and item != attempt:
        return False
    if operation == "items":
        status = "invalid" if "invalid_scope" in rubric["gaps"] else "complete"
    elif operation == "logs":
        owners = {attempt} | {subject["id"] for subject in evidence["items"]
                              if subject.get("parent") == attempt
                              and subject["launchId"] == request["launchId"]}
        if item not in owners:
            return False
        query, = [entry for entry in evidence["reads"] if entry["itemId"] == item]
        status = log_outcome(query)
        if status in ("complete", "empty", "partial") and not coverage_matches(step["coverage"], query):
            return False
    else:
        outcome = evidence[operation]["outcome"]
        status = "complete" if outcome == "ok" else outcome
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
    observation, = [entry["assertion"] for read in source["reads"] for entry in read["logs"]
                    if "assertion" in entry and entry["assertion"]["id"] == request["assertionId"]]
    reference, = source["reference"]["rows"]
    cutoff = utc(request["cutoff"])
    if (not observation["snapshot"] or reference["source"] == observation["source"]
            or not utc(reference["validFrom"]) <= cutoff <= utc(reference["validUntil"])):
        return False
    inputs = [reference]
    if rubric["cause"]:
        execution, = source["trace"]["rows"]
        inputs.append(execution)
    return all(item["attemptId"] == request["attemptId"] and item["rule"] == request["rule"]
               and item["currency"] == observation["currency"] and item["version"]
               and item["assertionId"] == observation["id"]
               and item["snapshot"] == observation["snapshot"] and utc(item["time"]) <= cutoff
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
            or steps[-1]["action"] != "stop" or steps[-1]["reason"] != rubric["stop"]):
        return "check_or_stop"
    remaining = {field: limits[field] for field in ("actions", "reads")}
    requests, recorded = set(), set()
    owners = {entry["id"]: entry["source"] for entry in result["evidence"]}
    for number, step in enumerate(steps, start=1):
        running = number < len(steps)
        if (step["step"] != number or step["policy"] != "m1.v1" or step["version"] != "m1.v1"
                or not step["reason"] or step["mode"] != "deterministic"):
            return "missing_decision_path"
        if running:
            if (step["action"] != "run" or not step["skill"] or not step["requestId"]
                    or result["skills"].get(step["skill"]) != "m1.v1"):
                return "missing_action"
            if step["requestId"] in requests or not submitted_operation(step, row, rubric):
                return "read_semantics"
            if any(owners.get(ref) != step["operation"] or ref in recorded for ref in step["refs"]):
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
    refs = {record["id"] for record in result["evidence"]}
    if len(refs) != len(result["evidence"]) or recorded != refs:
        return "unreconciled_evidence"
    for record in result["evidence"]:
        if not checked_evidence(row, record):
            return "evidence_payload"
    return None
