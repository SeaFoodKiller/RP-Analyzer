"""Derive claim obligations from admitted, scoped evidence using evaluator arithmetic."""

from dataclasses import dataclass

from ..admission import RULE, utc
from ..rubrics.arithmetic import demonstrate, difference, recompute


@dataclass(frozen=True)
class Finding:
    values: dict
    support: set[str]
    reason: str
    rule: str = "m1.v1"


def log_targets(row: dict) -> set[int]:
    request = row["request"]
    attempt = request["attemptId"]
    items = row["evidence"]["items"]
    children = {item["id"] for item in items if item.get("parent") == attempt
                and item["type"] == "STEP" and item.get("launchId") == request["launchId"]}
    original, = [item for item in items if item["id"] == attempt]
    return children if children or original.get("hasChildren") else {attempt}


def named(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def bound_amount_log(row: dict) -> dict | None:
    """Only an authorized log can supply a missing request ID. A blank ID is explicit."""
    request, source = row["request"], row["evidence"]
    if request.get("rule") != RULE or not declared_scope_matches(source, request):
        return None
    if "assertionId" in request and not named(request["assertionId"]):
        return None
    latest = min(utc(request["cutoff"]), utc(source["capturedAt"]))
    ids = [item["id"] for item in source["items"]]
    if len(ids) != len(set(ids)) or any(type(k) is not int or k <= 0 for k in ids):
        return None
    owners = log_targets(row)
    limits = request.get("limits")
    if limits and len(owners) + 1 > min(limits["actions"], limits["reads"]):
        return None
    if any(item.get("type") == "STEP" and item.get("parent") == request["attemptId"]
           and item.get("launchId") != request["launchId"] for item in source["items"]):
        return None
    reads = [q for q in source["reads"] if q["itemId"] in owners]
    # An unread child or missing page could still carry another matching event.
    if len(reads) != len(owners) or {q["itemId"] for q in reads} != owners:
        return None
    if any(log_outcome(q) not in ("complete", "empty") for q in reads):
        return None
    events = []
    for query in reads:
        for log in query["logs"]:
            if "assertion" not in log or not log.get("time") or utc(log["time"]) > latest:
                continue
            if not log_owner_matches(log, query["itemId"], request):
                return None
            identity = log["assertion"].get("id")
            if named(identity) and request.get("assertionId", identity) == identity:
                events.append(log)
    if len(events) != 1:
        return None
    return events[0]


def calculation_request(row: dict) -> dict:
    request = row["request"]
    if "assertionId" not in request and (event := bound_amount_log(row)):
        return request | {"assertionId": event["assertion"]["id"]}
    return request


def independent_findings(row: dict, rubric: dict) -> dict[str, Finding]:
    """Use the frozen case questions to identify which observations need support."""
    request, evidence = row["request"], row["evidence"]
    expected = set(rubric["required"])
    if not expected:
        return {}
    first = request["attemptId"]
    subject = f"item:{first}"
    items = {item["id"]: item for item in evidence["items"]}
    original = items[first]
    binding = {subject}
    findings = {}
    if "retry_status" in expected:
        owner, = [item for item in items.values() for prior in item.get("retries", [])
                  if (prior["id"], prior["uuid"]) == (first, original["uuid"])
                  and item["launchId"] == request["launchId"]]
        retry = f"item:{owner['id']}"
        if "launchId" not in original:
            binding.add(retry)
        findings["retry_status"] = Finding(
            {"itemId": owner["id"], "status": owner["status"]}, {subject, retry}, "unique_retry",
        )
    findings["attempt_failed"] = Finding({"status": "FAILED"}, binding, "bound_attempt")
    if "other_case" in expected:
        decoys = sorted(
            item["id"] for item in items.values()
            if item["name"] == original["name"] and item.get("launchId") == request["launchId"]
            and item["testCaseId"] != original["testCaseId"]
        )
        values = {"itemId": decoys[0]} if len(decoys) == 1 else {"itemIds": decoys}
        findings["other_case"] = Finding(
            values, binding | {f"item:{item}" for item in decoys}, "distinct_test_case",
        )
    if "logs_empty" in expected:
        findings["logs_empty"] = Finding(
            {"itemId": first}, binding | {f"logs:{first}"}, "complete_empty",
        )
    if not {"status_mismatch", "amount_difference"} & expected:
        return findings

    if "amount_difference" in expected:
        log = bound_amount_log(row)
        if log is None:
            raise ValueError("no unique bound assertion")
    else:
        owners = log_targets(row)
        latest = min(utc(request["cutoff"]), utc(evidence["capturedAt"]))
        log, = [log for read in evidence["reads"] if read["itemId"] in owners and read["outcome"] == "ok"
                for log in read["logs"] if "assertion" in log and log.get("time")
                and utc(log["time"]) <= latest and log_owner_matches(log, read["itemId"], request)]
    assertion = log["assertion"]
    values = {"assertionId": assertion["id"], "expected": assertion["expected"],
              "actual": assertion["actual"]}
    refs = binding | {f"item:{log['itemId']}", f"logs:{log['itemId']}", f"log:{log['id']}"}
    if "status_mismatch" in expected:
        findings["status_mismatch"] = Finding(values, refs, "bound_assertion")
        return findings

    currency = assertion["currency"]
    delta = difference(assertion)
    if "delta" in rubric and rubric["delta"] != delta:
        raise ValueError("unreconciled arithmetic")
    findings["amount_difference"] = Finding(
        values | {"currency": currency, "difference": delta}, refs, "comparable_amounts", RULE,
    )
    if "reference_agreement" not in expected:
        return findings

    reference, = evidence["reference"]["rows"]
    total = recompute(reference)
    if "independent_total" in rubric and rubric["independent_total"] != total:
        raise ValueError("unreconciled reference")
    match, = [side for side in ("actual", "expected") if assertion[side] == total]
    compared = refs | {f"reference:{first}"}
    findings["reference_agreement"] = Finding(
        {"side": match, "currency": currency, "amount": total}, compared, "independent_calculation", RULE,
    )
    if "possible_input_error" in expected:
        suspect = "test" if match == "actual" else "system"
        findings["possible_input_error"] = Finding(
            {"side": suspect, "alternative": "other_input_or_rule"}, compared, "mechanism_unverified", RULE,
        )
    if "input_error" in expected:
        execution, = evidence["trace"]["rows"]
        proof = demonstrate(assertion, reference, execution)
        if proof["side"] != rubric["cause"] or proof != rubric.get("proof", proof):
            raise ValueError("unreconciled mechanism")
        findings["input_error"] = Finding(
            proof, compared | {f"trace:{first}"}, "reproduced_input", RULE,
        )
    return findings


def declared_scope_matches(record: dict, request: dict, owner: int | None = None) -> bool:
    """A matching nested scope cannot mask a conflicting flat field or vice versa."""
    scope = {key: request[key] for key in ("instance", "project", "environment", "launchId")}
    nested = record.get("scope", scope)
    if not isinstance(nested, dict) or not scope.keys() <= nested.keys():
        return False
    allowed = scope | {"attemptId": request["attemptId"]}
    if owner is not None:
        allowed["itemId"] = owner
    return nested.keys() <= allowed.keys() and all(
        type(section.get(key, value)) is type(value) and section.get(key, value) == value
        for section in (record, nested) for key, value in allowed.items()
    )


def log_owner_matches(event: dict, owner: int, request: dict) -> bool:
    # A child log belongs to the queried step, under the original failed attempt.
    return (type(event.get("itemId")) is int and event["itemId"] == owner
            and declared_scope_matches(event, request, owner)
            and declared_scope_matches(event.get("assertion", {}), request, owner))


def calculation_owner_matches(record: dict, request: dict) -> bool:
    identity = request.get("assertionId")
    return (type(record.get("attemptId")) is int and record["attemptId"] == request["attemptId"]
            and named(identity) and record.get("assertionId") == identity
            and declared_scope_matches(record, request, request["attemptId"]))


# Coverage belongs to the step alone. Raw annotations may be discarded during
# projection, but returned batches have a closed set of fields.
BATCH_FIELDS = {
    "id", "source", "version", "scope", "attemptId", "itemId", "eventTime", "capturedAt",
    "complete", "redacted", "outcome", "rows",
}
CALCULATION_FIELDS = {
    "id", "assertionId", "attemptId", "currency", "snapshot", "rule", "quantity", "unit",
    "source", "time", "version", "validFrom", "validUntil", "side",
}


def calculation_payload_matches(original: dict, evidence: dict, request: dict) -> bool:
    """First establish ownership and status, then match every retained field in row order."""
    if set(evidence) != BATCH_FIELDS or original["outcome"] != "ok" or evidence["complete"] is not True:
        return False
    rows = original["rows"]
    latest = min(utc(request["cutoff"]), utc(evidence["capturedAt"]))
    if any(utc(record["time"]) > latest for record in rows):
        return False
    # Hand-authored v1 controls also represent a single event by its row time.
    if evidence["eventTime"] is not None and (
        len(rows) != 1 or evidence["eventTime"] != rows[0]["time"]
    ):
        return False
    if evidence["outcome"] != ("complete" if rows else "empty"):
        return False
    if not all(calculation_owner_matches(record, request) for record in rows):
        return False
    expected = [{key: value for key, value in record.items() if key in CALCULATION_FIELDS}
                for record in rows]
    return evidence["rows"] == expected and all(
        type(record["attemptId"]) is int for record in evidence["rows"]
    )


def assertion_witness(log: dict, record: dict, attempt: int) -> bool:
    """Compare the authorized projection after checking all raw ownership declarations."""
    fields = {"id", "expected", "actual", "currency", "snapshot", "source", "version"}
    assertion = {k: v for k, v in log["assertion"].items() if k in fields}
    return (record["id"] == f"log:{log['id']}" and record["source"] == "logs"
            and record["attemptId"] == attempt and record["itemId"] == log["itemId"]
            and record["eventTime"] == log["time"] and record.get("assertion") == assertion)


def checked_evidence(row: dict, evidence: dict) -> bool:
    """Match the recorded evidence to its original payload, owner, coverage and version."""
    request, source = row["request"], row["evidence"]
    scope = {key: request[key] for key in ("instance", "project", "environment", "launchId")}
    original_scope = source.get("scope", scope)
    if (original_scope != scope or evidence["scope"] != scope
            or type(original_scope["launchId"]) is not int or type(evidence["scope"]["launchId"]) is not int
            or type(evidence["attemptId"]) is not int or evidence["attemptId"] != request["attemptId"]
            or evidence["capturedAt"] != source["capturedAt"] or evidence["version"] != "m1.v1"
            or evidence["redacted"] is not True):
        return False

    key, item_id = evidence["id"], evidence["itemId"]
    if type(item_id) is not int or not declared_scope_matches(evidence, request, item_id):
        return False
    family = key.split(":", 1)[0]
    if family == "item":
        item, = [entry for entry in source["items"] if entry["id"] == item_id]
        fields = {"uuid", "type", "testCaseId", "launchId", "status", "parent"}
        # The raw items response is a full snapshot. The history audit checks its count.
        return (key == f"item:{item_id}" and evidence["source"] == "items"
                and evidence.get("complete") is True
                and all(evidence.get(k) == item.get(k) for k in fields)
                and evidence.get("retries", []) == item.get("retries", [])
                and item.get("launchId", request["launchId"]) == request["launchId"])
    if family in ("logs", "log"):
        query, = [read for read in source["reads"] if read["itemId"] == item_id]
        if (evidence["source"] != "logs" or query["outcome"] not in ("ok", "partial")
                or evidence["complete"] is not (log_outcome(query) in ("complete", "empty"))):
            return False
        if family == "logs":
            return (key == f"logs:{item_id}" and coverage_matches(evidence["coverage"], query)
                    and evidence["outcome"] == log_outcome(query))
        event, = [entry for entry in query["logs"] if key == f"log:{entry['id']}"]
        return (log_owner_matches(event, item_id, request)
                and utc(event["time"]) <= min(utc(request["cutoff"]), utc(source["capturedAt"]))
                and assertion_witness(event, evidence, request["attemptId"]))
    if family in ("reference", "trace"):
        return (type(item_id) is int and item_id == request["attemptId"]
                and key == f"{family}:{item_id}" and evidence["source"] == family
                and calculation_payload_matches(source[family], evidence, calculation_request(row)))
    return False


def log_outcome(read: dict) -> str:
    if read["outcome"] != "ok":
        return read["outcome"]
    total, size, pages = read["total"], read["pageSize"], read["pages"]
    if (type(total) is not int or total != len(read["logs"]) or type(size) is not int or size < 1
            or not all(type(page) is int for page in pages)
            or pages != list(range(1, max(1, (total + size - 1) // size) + 1))):
        return "partial"
    return "empty" if total == 0 else "complete"


def coverage_matches(coverage: dict, query: dict) -> bool:
    return (all(type(coverage[key]) is int for key in ("total", "pageSize", "returned"))
            and all(type(page) is int for page in coverage["pages"])
            and all(coverage[key] == query[key] for key in ("pages", "total", "pageSize"))
            and coverage["returned"] == len(query["logs"]))
