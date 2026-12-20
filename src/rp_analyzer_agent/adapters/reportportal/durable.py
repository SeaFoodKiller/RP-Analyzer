"""A revision-scoped reader. The worker owns authorization on resume and fences the ledger."""

import json
from typing import Protocol

from rp_analyzer_agent.observation import span
from rp_analyzer_agent.shared.skills.attempts import identifier

from .access import PAGE_SIZE, Reader, Transport, Unreadable, require, unpack_page
from .lineage import require_root
from .logs import status_assertion


class RequestLedger(Protocol):
    """One active execution. Unknown attempts occupy capacity but have no cached reply."""

    def left(self) -> tuple[int, float]: ...
    def cached(self, path: str) -> tuple[str, dict | None] | None: ...
    def reserve(self, operation: str, path: str, target: int | None, page: int | None) -> None: ...
    def sent(self) -> None: ...
    def save(self, outcome: str, response: dict | None = None) -> None: ...


SCOPE = ("instance", "project", "environment", "launchId", "attemptId", "itemId")
ITEM = ("uuid", "startTime", "endTime", "status", "parent", "testCaseId", "type",
        "hasStats", "hasChildren", "hasNestedSteps", "hasRetries")


def fields(row: dict, keys: tuple[str, ...]) -> dict:
    # Keep malformed repeated fields invalid. Dropping a contradictory scope could grant access.
    return {key: row[key] if type(row[key]) in (str, int, bool) else None for key in keys if key in row}


def scoped_row(row: dict, keys: tuple[str, ...]) -> dict:
    result = fields(row, ("id", *SCOPE, *keys))
    if "scope" in row:
        result["scope"] = fields(row["scope"], SCOPE) if isinstance(row["scope"], dict) else None
    return result


def item_record(row: dict) -> dict:
    item = scoped_row(row, ITEM)
    if "retries" in row:
        links = row["retries"]
        require(isinstance(links, list) and all(isinstance(link, dict) for link in links))
        item["retries"] = [scoped_row(link, ITEM) for link in links]
    return item


def log_record(row: dict) -> dict:
    """Persist only a structured observation or a parse gap. Free text ends here."""
    log = scoped_row(row, ("time",))
    try:
        assertion = status_assertion(row)
    except Unreadable:
        log["invalid_assertion"] = True
    else:
        if assertion:
            log["assertion"] = assertion
    return log


def retain_response(operation: str, body: dict) -> dict:
    if operation == "launch":
        launch = scoped_row(body, ("uuid", "status", "startTime", "endTime", "hasRetries"))
        attributes = body.get("attributes")
        require(isinstance(attributes, list) and all(isinstance(a, dict) for a in attributes))
        launch["attributes"] = []
        for attr in attributes:
            key = attr.get("key")
            if key in ("pf.env", "pf.seed_run"):
                value = attr.get("value")
                require(identifier(value), "invalid_scope")
                launch["attributes"].append({"key": key, "value": value if key == "pf.env" else "present"})
        return launch
    if operation == "suite":
        # Check the wire type before any lossy projection. Only our own marker
        # can attest that an explicit null was actually null on the wire.
        require_root(body)
        item = item_record(body)
        if "parent" in body:
            item["rootVerified"] = True
        return item
    if operation == "item":
        return item_record(body)
    require(operation in ("logs", "children", "retries"), "invalid")
    project = log_record if operation == "logs" else item_record
    page = fields(body["page"], ("number", "size", "totalElements", "totalPages"))
    return {"page": page, "content": [project(row) for row in body["content"]]}


def replay_response(operation: str, body: dict) -> dict:
    """Feed the same page validator and owner checks on both sides of a crash."""
    if operation != "logs":
        return body
    rows = []
    for row in body["content"]:
        log = row.copy()
        assertion = log.pop("assertion", None)
        if not log.pop("invalid_assertion", False):
            log["message"] = json.dumps({"assertion": assertion}) if assertion else ""
        rows.append(log)
    return {"page": body["page"], "content": rows}


class DurableReader(Reader):
    """Use completed business reads from the pinned snapshot. Always contact identity afresh."""

    def __init__(self, *args, ledger: RequestLedger):
        super().__init__(*args)
        self.ledger = ledger

    @property
    def remaining(self) -> int:
        return self.ledger.left()[0]

    def check_budget(self, needed: int, operation: str, page: int | None) -> float:
        remaining, seconds = self.ledger.left()
        left = min(30.0, self.deadline - self.clock(), seconds)
        if remaining < needed or left <= 0:
            with span("budget_stop", operation=operation, page=page, reason="budget_exhausted",
                      http_left=remaining):
                raise Unreadable("budget_exhausted")
        return left

    def get(self, operation: str, suffix: str, target: int, *, page: int | None = None,
            size: int = PAGE_SIZE) -> dict:
        cached = self.cached_response(operation, suffix, target, page=page, size=size)
        if cached is not None:
            return cached
        return super().get(operation, suffix, target, page=page, size=size)

    def cached_response(self, operation: str, suffix: str, target: int, *, page: int | None = None,
                        size: int = PAGE_SIZE) -> dict | None:
        """Verify a stored business response without falling back to a physical GET."""
        require(not self.revoked and target not in self.denied_owners, "denied")
        saved = self.ledger.cached(self.root + suffix)
        if saved is None or saved[0] == "not_sent":
            return None
        outcome, response = saved
        if outcome != "ok":
            if outcome == "denied":
                if operation == "logs" and response == {"status": 403}:
                    self.denied_owners.add(target)
                else:
                    self.access_failure = "denied"
            raise Unreadable(outcome)
        require(isinstance(response, dict), "invalid")
        if operation == "suite":
            require_root(response)
            require("parent" not in response or response.get("rootVerified") is True)
        if page is not None:
            unpack_page(response, page, size)
        return replay_response(operation, response)

    def project_response(self, operation, body):
        return retain_response(operation, body)

    def _attempt(self, operation: str, path: str, *, target: int | None = None, page: int | None = None,
                 size: int = PAGE_SIZE, transport: Transport | None = None) -> dict:
        # Budget checks may stop before reserving a slot. Only the sender can save its outcome.
        reserved = dispatched = False

        def send(path: str, timeout: float) -> dict:
            nonlocal reserved, dispatched
            self.ledger.reserve(operation, path, target, page)
            reserved = True
            # The reservation may have waited. Recheck ownership and both clocks.
            # The current slot is already paid for, even when the new balance is zero.
            # The database clock is sampled inside left(). Its answer can age
            # during return, commit and the final ownership check. Start early
            # so that even a slow round trip cannot extend the fixed deadline.
            before_sample = self.clock()
            _, seconds = self.ledger.left()
            now = self.clock()
            timeout = min(timeout, seconds - (now - before_sample), self.deadline - now)
            require(timeout > 0, "timeout")
            dispatched = True
            reply = (transport or self._transport)(path, timeout)
            self.ledger.sent()
            return reply

        try:
            body = super()._attempt(operation, path, target=target, page=page, size=size, transport=send)
            retained = None if operation == "identity" else self.project_response(operation, body)
        except Unreadable as error:
            if reserved and not dispatched:
                self.ledger.save("not_sent")
            elif dispatched:
                scoped = operation == "logs" and target in self.denied_owners
                self.ledger.save(error.reason, {"status": 403} if scoped else None)
            raise
        self.ledger.save("ok", retained)
        return body if retained is None else replay_response(operation, retained)
