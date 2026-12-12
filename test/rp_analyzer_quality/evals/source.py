"""Translate one admitted raw record into a task and a sequence of authorized reads."""

from copy import deepcopy
from uuid import uuid4

# Independently pinned by the fixture collection, never inferred from the requested launch.
COLLECTION = {"instance": "rp-fiction", "project": "demo", "environment": "sim", "launchId": 61}
LIMITS = {"actions": 8, "reads": 16, "seconds": 30}


def task_for(row: dict) -> tuple[dict, dict]:
    fields = ("instance", "project", "environment", "launchId", "attemptId", "cutoff",
              "rule", "assertionId")
    request = {key: row["request"][key] for key in fields if key in row["request"]}
    request.update(investigationId=uuid4().hex, authority="offline-reader",
                   profile="m1.v1", goal="investigate_failure")
    limits = row["request"].get("limits", LIMITS).copy()
    if set(limits) != set(LIMITS) or any(
        type(value) is not int or not 0 < value <= LIMITS[key] for key, value in limits.items()
    ):
        raise ValueError("Invalid trial limits")
    return request, limits


class OfflineSource:
    """One snapshot per invocation. Record only physical reads, never their payloads."""

    def __init__(self, row: dict):
        self.request, self.limits = task_for(row)
        self.snapshot = row["evidence"]
        self.calls: list[tuple[str, int]] = []
        self.attempt = self.request["attemptId"]
        self.scope = self.snapshot.get("scope", COLLECTION)
        self.log_owners = {self.attempt}
        for item in self.snapshot["items"]:
            if item.get("parent") == self.attempt and item.get("launchId") == self.scope["launchId"]:
                self.log_owners.add(item["id"])

    def permitted(self, operation: str) -> bool:
        if operation in ("items", "logs"):
            return True
        return operation in ("reference", "trace") and self.request.get("rule") == "synthetic-amount-v1"

    def read(self, operation: str, item_id: int) -> dict:
        previous = [op for op, _ in self.calls]
        self.calls.append((operation, item_id))
        if not self.permitted(operation) or type(item_id) is not int:
            raise PermissionError("Unknown operation or subject")
        if len(self.calls) > min(self.limits["actions"], self.limits["reads"]):
            raise PermissionError("Read exceeds the assignment")
        if operation != "logs" and item_id != self.attempt:
            raise PermissionError("Wrong attempt")
        if operation == "items" and not previous:
            payload = {"items": self.snapshot["items"], "outcome": "ok"}
        elif operation == "logs" and previous == ["items"] and item_id in self.log_owners:
            matches = [r for r in self.snapshot["reads"] if r["itemId"] == item_id]
            payload = matches[0] if len(matches) == 1 else {"outcome": "unavailable"}
        elif operation == "reference" and previous == ["items", "logs"]:
            payload = self.snapshot["reference"]
        elif operation == "trace" and previous == ["items", "logs", "reference"]:
            payload = self.snapshot["trace"]
        else:
            raise PermissionError("Read outside the authorized sequence")
        if payload["outcome"] in {"denied", "unavailable", "timeout"}:
            payload = {"outcome": payload["outcome"]}
        return deepcopy(payload | {"scope": self.scope, "version": "m1.v1",
                                   "capturedAt": self.snapshot["capturedAt"]})
