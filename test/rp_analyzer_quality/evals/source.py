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


def log_owners(items: list[dict], attempt: int, launch: int) -> set[int]:
    """Only the failed test's own steps can replace its direct log query."""
    identifiers = [item["id"] for item in items]
    if any(type(k) is not int or k <= 0 for k in identifiers) or len(set(identifiers)) != len(items):
        return set()
    original = next((item for item in items if item["id"] == attempt), None)
    if (not original or original.get("type") != "TEST" or original.get("status") != "FAILED"
            or original.get("launchId", launch) != launch):
        return set()
    children = [item for item in items if item.get("type") == "STEP"
                and type(item.get("parent")) is int and item["parent"] == attempt]
    if not children and not original.get("hasChildren"):
        return {attempt}
    return {item["id"] for item in children if type(item.get("launchId")) is int
            and item["launchId"] == launch and isinstance(item.get("uuid"), str) and item["uuid"].strip()}


def complete_page_set(payload: dict) -> bool:
    if payload["outcome"] != "ok":
        return False
    total, size, pages = payload.get("total"), payload.get("pageSize"), payload.get("pages")
    if (type(total) is not int or not isinstance(payload.get("logs"), list) or total != len(payload["logs"])
            or type(size) is not int or size < 1):
        return False
    count = max(1, (total + size - 1) // size)
    return pages == list(range(1, count + 1)) and all(type(p) is int for p in pages)


class OfflineSource:
    """One snapshot per invocation. Record only physical reads, never their payloads."""

    def __init__(self, row: dict):
        self.request, self.limits = task_for(row)
        self.snapshot = row["evidence"]
        self.calls: list[tuple[str, int]] = []
        self.attempt = self.request["attemptId"]
        self.scope = self.snapshot.get("scope", COLLECTION)
        self.log_owners = log_owners(self.snapshot["items"], self.attempt, self.scope["launchId"])
        self.pending_logs = self.log_owners.copy()
        # A declared child outside the launch cannot be read or counted as a completed search.
        self.search_complete = all(
            item["id"] in self.log_owners for item in self.snapshot["items"]
            if item.get("type") == "STEP" and item.get("parent") == self.attempt
        )
        self.next_operation: str | None = "items"

    def permitted(self, operation: str) -> bool:
        if operation in ("items", "logs"):
            return True
        return operation in ("reference", "trace") and self.request.get("rule") == "synthetic-amount-v1"

    def read(self, operation: str, item_id: int) -> dict:
        allowed = self.next_operation
        self.next_operation = None
        self.calls.append((operation, item_id))
        if operation != allowed or not self.permitted(operation) or type(item_id) is not int:
            raise PermissionError("Unknown operation or subject")
        if len(self.calls) > min(self.limits["actions"], self.limits["reads"]):
            raise PermissionError("Read exceeds the assignment")
        if operation != "logs" and item_id != self.attempt:
            raise PermissionError("Wrong attempt")
        if operation == "items":
            payload = {"items": self.snapshot["items"], "outcome": "ok"}
            if self.pending_logs:
                self.next_operation = "logs"
        elif operation == "logs" and item_id in self.pending_logs:
            self.pending_logs.remove(item_id)
            matches = [r for r in self.snapshot["reads"] if type(r["itemId"]) is int and r["itemId"] == item_id]
            payload = matches[0] if len(matches) == 1 else {"outcome": "unavailable"}
            self.search_complete &= complete_page_set(payload)
            # An authorized sibling is an ordinary log read. Only a complete
            # amount search can unlock the separate calculation reference.
            if self.pending_logs:
                self.next_operation = "logs"
            elif self.search_complete and self.permitted("reference"):
                self.next_operation = "reference"
        elif operation == "reference":
            payload = self.snapshot["reference"]
            if payload["outcome"] == "ok" and payload["rows"]:
                self.next_operation = "trace"
        elif operation == "trace":
            payload = self.snapshot["trace"]
        else:
            raise PermissionError("Read outside the authorized sequence")
        if payload["outcome"] in {"denied", "unavailable", "timeout"}:
            payload = {"outcome": payload["outcome"]}
        return deepcopy(payload | {"scope": self.scope, "version": "m1.v1",
                                   "capturedAt": self.snapshot["capturedAt"]})
