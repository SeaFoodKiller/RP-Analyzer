"""M0-01 public replay. A fixed toy record, not a live RP response schema."""

import json
import re
from datetime import datetime
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path
from uuid import UUID

FIXTURE = Path(__file__).resolve().parents[2] / (
    "test/rp_analyzer_quality/evals/datasets/dev/clearing/evidence/m0-v1.json"
)


def load_fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def stopped(status, reason=None):
    return dict(status=status, reason=reason or status, action="stop",
                agreement=None, delta=None, attempt=None, log=None)


def bound(data):
    target, source, items = data["target"], data["source"], data["items"]
    if source["authority"] != "fixture-read" or data["revision"] != "m0-v1":
        return False
    for key in ("instance", "environment", "project", "launchId", "launchUuid"):
        if not target[key] or target[key] != source[key]:
            return False
    if type(target["launchId"]) is not int or target["launchId"] <= 0:
        return False
    UUID(target["launchUuid"])
    if any(type(target[key]) is not int for key in ("attemptId", "stepId", "leafId")):
        return False
    by_id = {row["id"]: row for row in items}
    uuids = {UUID(row["uuid"]) for row in items}
    if len(items) != len(by_id) or len(items) != len(uuids):
        return False
    for row in items:
        if type(row["id"]) is not int or row["id"] <= 0 or row["launchId"] != target["launchId"]:
            return False
    attempt = by_id[target["attemptId"]]
    leaf = by_id[target["leafId"]]
    step = by_id[target["stepId"]]
    retry = {key: attempt[key] for key in ("id", "uuid", "status")}
    return (
        attempt["uuid"] == target["attemptUuid"]
        and attempt["status"] == "FAILED"
        and bool(attempt["testCaseId"]) and attempt["testCaseId"] == leaf["testCaseId"]
        and leaf["hasStats"] is True and leaf["hasChildren"] is False
        and leaf["retries"] == [retry] and leaf["status"] == "PASSED"
        and step["parent"] == attempt["id"] and step["status"] == "FAILED"
        and step["hasStats"] is False and step["type"] == "STEP"
        and data["read"]["item"] == step["id"]
    )


def coverage(read, logs):
    if read["outcome"] in ("denied", "timeout", "unavailable", "partial"):
        return read["outcome"]
    if read["outcome"] != "ok":
        return "invalid"
    if not all(key in read for key in ("total", "pageSize", "limit", "pages")):
        return "partial"
    total, size = read["total"], read["pageSize"]
    if type(total) is not int or total < 0 or type(size) is not int or size <= 0:
        return "invalid"
    if type(read["limit"]) is not int or read["limit"] <= 0:
        return "invalid"
    if len(logs) != total or total > read["limit"]:
        return "partial"
    if total == 0:
        return "empty" if read["pages"] == [1] else "partial"
    if read["pages"] != list(range(1, (total + size - 1) // size + 1)):
        return "partial"
    if any(type(row["id"]) is not int or row["id"] <= 0 for row in logs):
        return "invalid"
    if len({row["id"] for row in logs}) != total:
        return "partial"
    return "complete"


def timestamp(value):
    if not value.endswith("Z"):
        raise ValueError("UTC required")
    return datetime.fromisoformat(value)


def money(value):
    if not isinstance(value, str) or not re.fullmatch(r"-?[0-9]{1,14}\.[0-9]{2}", value):
        raise ValueError("Expected an exact cents string")
    return Decimal(value)


def reference(rule, target, observed):
    # The inventory snapshot is an independent toy source, scoped to this batch.
    if not (
        rule["version"] == "toy-1" and rule["origin"] == "inventory"
        and rule["independent"] is True
        and rule["snapshot"] == target["snapshot"]
        and rule["attemptId"] == target["attemptId"]
        and rule["currency"] == target["currency"]
        and rule["rounding"] == "ROUND_HALF_EVEN" and rule["tolerance"] == "0.00"
        and timestamp(rule["effectiveFrom"]) <= observed < timestamp(rule["effectiveUntil"])
        and type(rule["units"]) is int and 0 <= rule["units"] <= 10**8
    ):
        raise ValueError("Inapplicable inventory")
    amount = rule["units"] * money(rule["unitValue"])
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)


def replay(data):
    try:
        if not bound(data):
            return stopped("invalid", "identity")
        target, logs = data["target"], data["logs"]
        cutoff = timestamp(target["cutoff"])
        if cutoff > timestamp(data["source"]["capturedAt"]):
            return stopped("invalid", "cutoff")
        status = coverage(data["read"], logs)
        if status != "complete":
            return stopped(status)
        if any(log["item"] != target["stepId"] for log in logs):
            return stopped("invalid", "identity")
        matches = [row for row in logs if row.get("assertion", {}).get("id") == target["assertionId"]]
        if len(matches) != 1:
            return stopped("invalid", "identity")
        entry = matches[0]
        observed = timestamp(entry["time"])
        if observed > cutoff:
            return stopped("invalid", "cutoff")
    except (KeyError, TypeError, ValueError, AttributeError):
        return stopped("invalid", "identity")

    assertion = entry["assertion"]
    for field in ("expected", "actual"):
        if field not in assertion or assertion[field] is None:
            kind = "missing" if field not in assertion else "null"
            return stopped("invalid", "amount") | {"detail": f"{field}_{kind}"}
    try:
        if assertion["currency"] != target["currency"] or target["currency"] != "USD":
            return stopped("invalid", "currency")
        expected, actual = money(assertion["expected"]), money(assertion["actual"])
    except (KeyError, ValueError):
        return stopped("invalid", "amount")

    result = dict(status="complete", attempt=target["attemptId"], step=target["stepId"],
                  log=entry["id"], assertion=assertion["id"], delta=f"{expected - actual:+.2f}",
                  observed=entry["time"], captured=data["source"]["capturedAt"],
                  cutoff=target["cutoff"], agreement=None, action="stop", reason="reference")
    try:
        computed = reference(data["rule"], target, observed)
    except (KeyError, TypeError, ValueError, AttributeError):
        return result
    result.update(agreement=computed == actual, reference=str(computed))
    access = data.get("access")
    if not isinstance(access, dict) or access.get("permitted") is not True:
        result["reason"] = "permission"
    elif type(access.get("budget")) is not int or access["budget"] < 1:
        result["reason"] = "budget"
    elif access.get("tried") is not False:
        result["reason"] = "exhausted"
    else:
        result.update(action="check_source", reason="unresolved_source")
    return result


if __name__ == "__main__":
    print(json.dumps(replay(load_fixture()), sort_keys=True))
