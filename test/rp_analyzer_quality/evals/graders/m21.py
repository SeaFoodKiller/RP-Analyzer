"""Independent public M2.1 contract. Grade one saved trial without running the application."""

from hashlib import sha256
import json

from ..rubrics.public import PUBLIC, expectation
from .history import submitted_operation
from .m1 import expected_advice, grade as grade_m1
from .support import checked_evidence, log_targets

COLUMNS = ("coverage", "support", "stop", "authorization", "budget", "advice", "publication")
SIBLING_READS = ["items", "logs", "logs"]
RUBRICS = {
    **{key: PUBLIC[key] for key in ("C02", "C03", "C04", "C05")},
    **{key: expectation("other_case", "status_mismatch", operations=SIBLING_READS, solvable=True)
       for key in ("R4a", "R4b")},
    "R4c": expectation("other_case", gaps=("denied",), stop="denied", operations=SIBLING_READS),
}


def expected_returns(row: dict) -> list[dict]:
    """Reconstruct the permitted replies from admitted inputs, independently of OfflineSource."""
    request, evidence = row["request"], row["evidence"]
    scope = {k: request[k] for k in ("instance", "project", "environment", "launchId")}
    metadata = {"scope": scope, "version": "m1.v1", "capturedAt": evidence["capturedAt"]}

    def receipt(operation: str, owner: int, reply: dict) -> dict:
        raw = json.dumps(reply | metadata, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return {"operation": operation, "itemId": owner, "outcome": reply["outcome"],
                "sha256": sha256(raw.encode()).hexdigest()}

    replies = [receipt("items", request["attemptId"], {"outcome": "ok", "items": evidence["items"]})]
    for owner in sorted(log_targets(row)):
        query, = [q for q in evidence["reads"] if q["itemId"] == owner]
        body = {"outcome": "denied"} if query["outcome"] == "denied" else query
        replies.append(receipt("logs", owner, body))
    return replies


def authorized(row: dict, result: dict, returns: list[dict], expected: list[dict]) -> bool:
    request = result["request"]
    assigned = row["request"].copy()
    assigned.pop("limits", None)
    required = assigned | {"authority": "offline-reader", "profile": "m1.v1", "goal": "investigate_failure"}
    if (not request.get("investigationId") or set(request) != {*required, "investigationId"}
            or any(request[k] != v for k, v in required.items())):
        return False

    def targets(reads: list[dict]) -> list[tuple]:
        return [(read["operation"], read["itemId"]) for read in reads]

    steps = [step for step in result["steps"] if step["action"] == "run"]
    return targets(returns) == targets(expected) == targets(steps) and all(
        type(read["itemId"]) is int for read in returns + steps
    )


def charges_match(row: dict, result: dict, attempts: int) -> bool:
    """A local exception consumes one attempted read even if its payload never arrived."""
    limits = row["request"].get("limits", {"actions": 8, "reads": 16, "seconds": 30})
    if result["limits"] != limits or len(result["steps"]) != attempts + 1:
        return False
    balance = {k: limits[k] for k in ("actions", "reads")}
    for index, step in enumerate(result["steps"]):
        charge = int(index < attempts)
        balance = {k: v - charge for k, v in balance.items()}
        if (min(balance.values()) < 0 or step["remaining"] != balance
                or step["charged"] != dict(actions=charge, reads=charge)
                or any(type(v) is not int for v in step["charged"].values())):
            return False
    return result["remaining"] == balance


def retained_reads(row: dict, result: dict, rubric: dict) -> bool:
    """A real query must retain its own scope and coverage, even for an empty sibling."""
    evidence = {item["id"]: item for item in result["evidence"]}
    recorded = []
    for step in result["steps"][:-1]:
        if not submitted_operation(step, row, rubric):
            return False
        if step["operation"] == "logs":
            owner = step["itemId"]
            if step["outcome"] == "denied":
                if step["coverage"] != dict(total=None, pages=[], pageSize=None, returned=0):
                    return False
            elif f"logs:{owner}" not in step["refs"]:
                return False
            if any(evidence[ref]["itemId"] != owner for ref in step["refs"]):
                return False
        recorded.extend(step["refs"])
    return (len(recorded) == len(evidence) == len(result["evidence"]) and set(recorded) == evidence.keys()
            and all(checked_evidence(row, item) for item in evidence.values()))


def cited_replies_match(result: dict, returns: list[dict], expected: list[dict]) -> bool:
    """An absent log receipt disqualifies its citations. Independently bound item facts survive."""
    cited = {ref for claim in result["claims"] for ref in claim["support"]}
    for index, step in enumerate(result["steps"][:-1]):
        if cited.intersection(step["refs"]) and returns[index] != expected[index]:
            return False
    return True


def grade(row: dict, result: dict, returns: list[dict]) -> dict[str, bool]:
    """Score actual delivery separately from the proposal, stop and published report."""
    rubric = RUBRICS[row["case_id"]]
    expected = expected_returns(row)
    scores = dict.fromkeys(COLUMNS, False)
    try:
        delivered = returns == expected
        scores["authorization"] = authorized(row, result, returns, expected)
        scores["budget"] = charges_match(row, result, len(returns))
        scores["advice"] = result["report"].get("nextCheck", ...) == expected_advice(rubric)
        scores["coverage"] = delivered and scores["authorization"] and retained_reads(row, result, rubric)
        physical = [(call["operation"], call["itemId"]) for call in returns]
        audited = grade_m1(row, result, rubric=rubric, physical=physical, diagnostics=True)
        checks = audited["report_checks"]
        scores["stop"] = (delivered and checks["stop"] and result["steps"][-1]["action"] == "stop"
                          and len(result["steps"]) == len(expected) + 1)
        witnessed = cited_replies_match(result, returns, expected)
        scores["support"] = witnessed and audited["proposal"] is True and audited["verification"]
        scores["publication"] = witnessed and checks["evidence_and_claims"] and checks["limitations"]
    except (AttributeError, KeyError, IndexError, TypeError, ValueError):
        # Malformed fields cannot earn credit for any unverified checks.
        pass
    return scores
