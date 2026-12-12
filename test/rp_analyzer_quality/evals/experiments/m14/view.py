"""Capture the text the graph skips at the existing read boundary, once per run."""

import hmac
import json
import re

from rp_analyzer_agent.investigation.execution import assess_coverage
from rp_analyzer_agent.shared.skills.attempts import item_id, utc_time

from ...source import COLLECTION, OfflineSource

MAX_VIEW_BYTES = 3072
BUSINESS = ("request_id", "operation", "step")
ORDINARY_FIELDS = {
    "id", "itemId", "time", "scope", "attemptId", "snapshot", "visible",
    "text", "severity", *BUSINESS,
}


class Ineligible(ValueError):
    """Static reason only. Never put rejected material in the diagnostic."""


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise Ineligible(reason)


def business_fields(row: dict, *, allow_unlabeled: bool = False) -> dict:
    for key in BUSINESS:
        value = row.get(key)
        if key == "request_id" and allow_unlabeled and value == "":
            continue
        require(isinstance(value, str) and bool(re.fullmatch(r"[a-zA-Z0-9_-]+", value)), "metadata")
    return {key: row[key] for key in BUSINESS}


def synthetic_text(value: str) -> str:
    """Only for the pinned, independently admitted printable synthetic corpus."""
    require(isinstance(value, str) and value.isascii() and value.isprintable()
            and bool(value.strip()), "text")
    if re.search(r"(?i)\b(?:bearer\s+|(?:api[_ -]?key|password|secret|token)\s*[:=])", value):
        raise Ineligible("sensitive")
    return value


class CapturedSource:
    """Delegate every read. Save only a complete authorized projection, never a fixture."""

    def __init__(self, source: OfflineSource):
        self._source = source
        self.request, self.limits, self.calls = source.request, source.limits, source.calls
        self.reason = "missing_read"
        self.messages: list[dict] = []
        self.snapshot = None
        self.assertion_ref = None

    def permitted(self, operation: str) -> bool:
        return operation in ("items", "logs") and self._source.permitted(operation) is True

    def authorized(self) -> bool:
        return self.permitted("items") and self.permitted("logs")

    def read(self, operation: str, target: int) -> dict:
        if not self.permitted(operation):
            raise PermissionError("denied")
        payload = self._source.read(operation, target)
        if operation == "logs":
            # Even when navigation is blocked the graph must see its original response.
            self.messages = []
            try:
                require(self.authorized(), "revoked")
                self._capture_logs(target, payload)
            except Ineligible as error:
                self.reason = str(error)
            except (KeyError, TypeError, ValueError):
                self.reason = "invalid_read"
        return payload

    def _capture_logs(self, target: int, payload: dict) -> None:
        if payload["outcome"] in {"denied", "timeout", "unavailable"}:
            raise Ineligible(payload["outcome"])
        coverage = assess_coverage(payload)
        require(coverage.outcome == "complete", coverage.outcome)
        require(target == self.request["attemptId"] == payload["itemId"], "wrong_target")
        require(payload["scope"] == COLLECTION and payload["version"] == "m1.v1", "scope")
        require(not payload.get("truncated"), "truncated")
        cutoff = utc_time(self.request["cutoff"])
        require(cutoff is not None and utc_time(payload["capturedAt"]) == cutoff, "capture")
        snapshot = payload.get("snapshot")
        require(isinstance(snapshot, str) and bool(snapshot.strip()), "snapshot")
        messages, seen, assertions = [], set(), []
        for row in payload["logs"]:
            number = row["id"]
            require(item_id(number) and number not in seen, "duplicate")
            seen.add(number)
            require(item_id(row["itemId"]) and row["itemId"] == target, "owner")
            event = utc_time(row["time"])
            require(event is not None and event <= cutoff, "late")
            if "assertion" in row:
                require(set(row) == {"id", "itemId", "time", "assertion"}, "assertion")
                assertion = row["assertion"]
                require(assertion.get("snapshot") == snapshot
                        and assertion.get("id") == self.request.get("assertionId"), "assertion")
                assertions.append(f"log:{number}")
                continue
            require(set(row) == ORDINARY_FIELDS, "fields")
            require(row["visible"] is True, "invisible")
            require(row["scope"] == COLLECTION and item_id(row["attemptId"])
                    and row["attemptId"] == target, "binding")
            require(row["snapshot"] == snapshot, "snapshot")
            messages.append(dict(id=number, text=synthetic_text(row["text"]),
                                 **business_fields(row, allow_unlabeled=True)))
        require(len(assertions) == 1 and bool(messages), "missing_evidence")
        self.snapshot, self.assertion_ref = snapshot, assertions[0]
        self.messages = messages

    def verified(self, result: dict) -> bool:
        """This narrow study admits only an original-attempt, non-monetary mismatch."""
        target = self.request["attemptId"]
        steps = result["steps"]
        expected = [("items", target), ("logs", target)]
        report = result["report"]
        return (
            result["request"] == self.request and "rule" not in self.request
            and self.calls == expected and len(steps) == 3
            and [(s["operation"], s["itemId"]) for s in steps[:-1]] == expected
            and all(s["outcome"] == "complete" for s in steps[:-1])
            and steps[-1]["action"] == "stop" and report["stopReason"] == "complete"
            and report["attemptId"] == target and report["cutoff"] == self.request["cutoff"]
            and not report["limitations"] and "status_mismatch" in report["facts"]
            and any(d["claimId"] == "status_mismatch" and d["disposition"] == "verified"
                    and d["published"] and self.assertion_ref in d["checked"]
                    and f"logs:{target}" in d["checked"] for d in result["decisions"])
        )


def build_view(source: CapturedSource, result: dict, question: dict,
               secret: bytes) -> tuple[dict, dict[str, int]]:
    """Require the actual successful calls and final verification before releasing text."""
    require(source.authorized(), "revoked")
    require(bool(source.messages), source.reason)
    require(source.verified(result), "unverified")
    require(source.snapshot == question.get("snapshot"), "snapshot")
    view = dict(question=synthetic_text(question.get("text")), **business_fields(question), logs=[])
    mapping = {}
    for message in source.messages:
        key = str(message["id"]).encode("ascii")
        handle = "r" + hmac.new(secret, key, "sha256").hexdigest()[:16]
        require(handle not in mapping, "collision")
        mapping[handle] = message["id"]
        view["logs"].append(dict(log_ref=handle, text=message["text"],
                                 **business_fields(message, allow_unlabeled=True)))
    require(len(json.dumps(view, separators=(",", ":")).encode()) <= MAX_VIEW_BYTES, "oversize")
    return view, mapping
