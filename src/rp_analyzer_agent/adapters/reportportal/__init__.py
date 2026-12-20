"""One read-only ReportPortal investigation. Keep the credential and raw bodies out of graph state."""

from collections.abc import Callable
from copy import deepcopy
from datetime import UTC, datetime
from hashlib import sha256
import json
import re
from time import monotonic
from uuid import uuid4

from rp_analyzer_agent.contracts import VERSION, Evidence, Limits, Operation, Request
from rp_analyzer_agent.shared.skills.attempts import complete_item, event_gap, identifier, item_id, utc_time

from .access import PAGE_SIZE, Reader, Target, Transport, Unreadable, instant, require
from .durable import DurableReader
from .lineage import RPReads, resolve_items
from .logs import read_pages, within_owner


class RecordedReads:
    """Reapply the normal hierarchy and page rules without a transport or a new charge."""

    def __init__(self, reader: DurableReader):
        self.reader = reader
        self.target = reader.target
        self.text_enabled = getattr(reader, "text_enabled", False)

    @property
    def revoked(self) -> bool:
        return self.reader.revoked

    def get(self, operation: str, suffix: str, target: int, *, page: int | None = None,
            size: int = PAGE_SIZE) -> dict:
        saved = self.reader.cached_response(operation, suffix, target, page=page, size=size)
        if saved is None:
            # A budget stop before the next GET leaves no response. A missing
            # record with capacity to spare cannot establish a transport error.
            self.reader.check_budget(3, operation, page)
        require(saved is not None, "incompatible")
        return saved


def failure_outcome(reason: str) -> str:
    if reason == "not_found":
        return "unavailable"
    if reason == "budget_exhausted":
        return "timeout"
    return reason if reason in ("timeout", "unavailable", "denied") else "invalid"


class RPSource:
    """A single selected failure. The first read verifies the actor before touching the project."""

    def __init__(self, target: dict, *, transport: Transport, http_limit: int, seconds: float = 20,
                 bff: Transport | None = None, clock: Callable[[], float] = monotonic,
                 investigation_id: str | None = None,
                 reader_factory: Callable[[Target, Transport, int, float, Callable[[], float]], Reader] = Reader):
        pin = Target(**target)
        require(investigation_id is None or identifier(investigation_id), "invalid_scope")
        self._reader = reader_factory(pin, transport, http_limit, seconds, clock)
        live = self._reader.mode == "http"
        require(not live or bff is None, "invalid_scope")
        self._bff = bff
        self._request = Request(
            investigationId=investigation_id or uuid4().hex, instance=self._reader.instance,
            project=pin.project, environment=pin.environment, launchId=pin.launch,
            attemptId=pin.original, cutoff=instant(pin.cutoff).isoformat(),
            authority="rp-reader", goal="investigate_failure", profile=VERSION,
        )
        self._scope = sha256(json.dumps([self._request, target], sort_keys=True).encode()).hexdigest()
        # One binding and up to two log owners in this local profile.
        self.limits = Limits(actions=3, reads=3, seconds=seconds)
        self._items: dict[int, dict] = {}
        self._inventory_failure: str | None = None
        self._queries: dict[int, dict] = {}
        self._query_failures: dict[int, str] = {}
        self._pending: dict[int, dict] = {}
        self._digests: dict[str, str] = {}
        self._log_owners: dict[int, int] = {}
        self.log_conflict = False
        self._started = False
        self._closed = False

    @property
    def text_enabled(self):
        return getattr(self._reader, "text_enabled", False)

    def log_items(self, items):
        nested = [item for item in items if item["type"] == "STEP"]
        return items[:1] + nested if self.text_enabled else (nested or items[:1])

    def _withdrawn_ownership(self) -> str | None:
        """Retain a consistency check for ID reservations that cannot be replayed after a 403."""
        denied = self._reader.denied_owners
        if not denied:
            return None
        withdrawn = sorted((log, owner) for log, owner in self._log_owners.items() if owner in denied)
        return sha256(json.dumps([self._scope, sorted(denied), withdrawn]).encode()).hexdigest()

    def snapshot(self) -> dict:
        """Record only the state needed between logical reads. Access is never a saved grant."""
        return {
            "scope": self._scope, "started": self._started, "bound": bool(self._items),
            "pending": [{key: row[key] for key in ("id", "eventTime", "endTime")}
                        for row in self._pending.values()],
            "withdrawn_ownership": self._withdrawn_ownership(),
            "log_owners": [[log, owner] for log, owner in self._log_owners.items()],
            "digests": self._digests.copy(), "denied_owners": sorted(self._reader.denied_owners),
            "log_conflict": self.log_conflict, "access_failure": self.access_failure,
        }

    def restore(self, snapshot: dict) -> None:
        """Restore verified progress into a new reader after the worker rechecks current access."""
        require(not self._started and not self._closed and not self._reader.revoked, "denied")
        require(snapshot["scope"] == self._scope, "invalid_scope")
        require(type(snapshot.get("bound")) is bool, "incompatible")
        require(type(snapshot["started"]) is bool and type(snapshot["log_conflict"]) is bool)
        pending = {}
        for row in snapshot["pending"]:
            owner = row["id"]
            require(item_id(owner) and owner not in pending and row.keys() == {"id", "eventTime", "endTime"})
            require(instant(self._reader.target.start) <= instant(row["eventTime"])
                    <= instant(row["endTime"]) <= instant(self._request["cutoff"]), "invalid_time")
            pending[owner] = row.copy()
        owners = {}
        for log, owner in snapshot["log_owners"]:
            require(item_id(log) and item_id(owner) and log not in owners and owner not in pending)
            owners[log] = owner
        digests = snapshot["digests"]
        require(all(item_id(int(key)) and int(key) not in pending and re.fullmatch("[0-9a-f]{64}", value)
                    for key, value in digests.items()))
        require(all(item_id(owner) and owner not in pending for owner in snapshot["denied_owners"]))
        require(snapshot["access_failure"] in (None, "denied", "invalid", "timeout", "unavailable",
                                                "budget_exhausted", "not_found"))
        require(not snapshot["log_conflict"] or not (digests or pending))
        self._started = snapshot["started"]
        self._pending = pending
        self._log_owners = owners
        self._digests = digests.copy()
        self.log_conflict = snapshot["log_conflict"]
        self._reader.access_failure = snapshot["access_failure"]
        if (snapshot["bound"] or self._started) and not self.access_failure:
            self._restore_reads(snapshot["denied_owners"], bound=snapshot["bound"])
            # Never reopen a denied page to repair an incomplete or older reservation list.
            require(snapshot.get("withdrawn_ownership") == self._withdrawn_ownership(), "incompatible")
        else:
            self._reader.denied_owners.update(snapshot["denied_owners"])
            require(self.access_failure or not (self._pending or self._digests), "invalid_binding")

    def _read_inventory(self, reader: RPReads) -> list[dict]:
        """Normalize an incomplete hierarchy identically on first read and replay."""
        try:
            return resolve_items(reader, self._request)
        except Unreadable as error:
            self._inventory_failure = error.reason
            raise
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError):
            self._inventory_failure = "invalid_binding"
            raise Unreadable("invalid_binding") from None

    def _restore_reads(self, denied_owners: list[int], *, bound: bool) -> None:
        """Trust the revision's recorded responses, never a second copy of the graph evidence."""
        require(self._started and isinstance(self._reader, DurableReader), "invalid_binding")
        recorded = RecordedReads(self._reader)
        if not bound:
            require(not (denied_owners or self._pending or self._digests or self._log_owners or self.log_conflict),
                    "incompatible")
        # A log-only 403 leaves the authorized hierarchy intact. Reinstate every
        # scoped denial before consulting even the first recorded log page.
        try:
            items = self._read_inventory(recorded)
        except Unreadable as error:
            if bound or error.reason in ("denied", "incompatible"):
                raise
            return
        finally:
            self._reader.denied_owners.update(denied_owners)
        require(bound, "incompatible")
        self._items = {item["id"]: item for item in items}
        targets = {item["id"] for item in self.log_items(items)}
        require(set(denied_owners) <= targets, "incompatible")
        for owner, row in self._pending.items():
            require(owner in targets and all(self._items[owner][key] == value for key, value in row.items()))
        # Revisit only successful or partial queries. A later page may be ahead of the
        # graph. It stays in the ledger until the corresponding logical read runs.
        digests, owners = {}, {}
        for key, digest in self._digests.items():
            owner = int(key)
            require(owner in targets and owner not in self.denied_owners)
            query = read_pages(recorded, self._request, self._items[owner], digests, owners)
            require(digests[key] == digest)
            self._queries[owner] = query
        # A rejected query has no digest. Reapply the page checks to separate
        # a failed GET from a malformed response, even on a later page.
        if not self.log_conflict:
            failed = targets - self._pending.keys() - self._queries.keys() - self.denied_owners
            for owner in failed:
                try:
                    read_pages(recorded, self._request, self._items[owner], {}, owners)
                except Unreadable as error:
                    require(error.reason not in ("incompatible", "conflict", "denied"), "incompatible")
                    self._query_failures[owner] = error.reason
                else:
                    raise Unreadable("incompatible")
            # A failed query can still establish ownership before it fails.
            # Denied pages stay closed, so compare only replayable owners.
            saved = {log: owner for log, owner in self._log_owners.items() if owner not in denied_owners}
            require(owners == saved, "incompatible")

    @property
    def inventory_limitations(self) -> tuple[str, ...]:
        """Keep a failed attempt lookup distinct from a lost binding or a revoked identity."""
        reason = self._inventory_failure
        if not reason or self.access_failure:
            return ()
        return tuple(dict.fromkeys((reason, failure_outcome(reason))))

    @property
    def inventory_size(self) -> int:
        return len(self._items)

    @property
    def pending_owners(self) -> frozenset[int]:
        return frozenset(self._pending)

    def failed_query(self, owner: int) -> str | None:
        if owner in self.denied_owners:
            return "denied"
        if owner in self._query_failures:
            return failure_outcome(self._query_failures[owner])
        return None

    def query_limitations(self, owner: int) -> tuple[str, ...]:
        """Keep page failures associated with the read that produced them."""
        if owner in self._query_failures:
            return (self._query_failures[owner],)
        return tuple(self._queries.get(owner, {}).get("limitations", ()))

    def matches_item(self, row: Evidence) -> bool:
        """Compare all translated fields, including the raw role flags, with the resolved detail."""
        owner = row.get("itemId")
        target = self._reader.target
        if owner == target.original and row.get("uuid") != target.original_uuid:
            return False
        if not item_id(owner) or owner not in self._items or not complete_item(self._request, row):
            return False
        envelope = {"source", "version", "attemptId", "scope", "complete", "redacted", "capturedAt", "itemId"}
        item = {key: value for key, value in row.items() if key not in envelope}
        item["id"] = owner
        # JSON equality distinguishes false from 0, including nested retry links.
        return json.dumps(item, sort_keys=True) == json.dumps(self._items[owner], sort_keys=True)

    def valid_event_time(self, event: Evidence) -> bool:
        item = self._items.get(event["itemId"])
        when = utc_time(event.get("eventTime"))
        return bool(item and when and within_owner(item, when) and not event_gap(
            event["eventTime"], event.get("capturedAt"), self._request["cutoff"],
        ))

    def valid_query_time(self, query: Evidence) -> bool:
        """Even an empty result needs an observation at or after its owner's start.

        The cutoff bounds events. A reader can observe those events later.
        """
        owner = query["itemId"]
        item = self._items.get(owner)
        try:
            observed = instant(query.get("capturedAt"))
        except Unreadable:
            return False
        logs = self._queries.get(owner, {}).get("logs", [])
        return bool(item and instant(item["eventTime"]) <= observed
                    and (not logs or instant(logs[0]["time"]) <= observed))

    def matches_query(self, query: Evidence, events: list[Evidence]) -> bool:
        """The owner's page coverage and every retained assertion must match the authorized read."""
        owner = query["itemId"]
        read = self._queries.get(owner)
        if not read or owner in self.denied_owners or self.log_conflict or not self.valid_query_time(query):
            return False
        coverage = dict(total=read["total"], returned=len(read["logs"]),
                        pages=read["pages"], pageSize=read["pageSize"])
        assertions = {f"log:{row['id']}": row for row in read["logs"] if "assertion" in row}
        outcome = "partial" if read["outcome"] == "partial" else "complete" if read["logs"] else "empty"
        if query.get("outcome") != outcome or query.get("coverage") != coverage or len(events) != len(assertions):
            return False
        for event in events:
            row = assertions.get(event["id"])
            if not (row and self.valid_event_time(event)
                    and row["time"] == event["eventTime"] and row["page"] == event["page"]
                    and row["assertion"] == event["assertion"]):
                return False
        return True

    @property
    def publication_authorized(self) -> bool:
        return self._closed and not self._reader.revoked

    @property
    def request(self) -> Request:
        return self._request.copy()

    @property
    def access_failure(self) -> str | None:
        return self._reader.access_failure

    @property
    def denied_owners(self) -> frozenset[int]:
        return frozenset(self._reader.denied_owners)

    def is_authorized(self, request: Request) -> bool:
        return (not self._reader.revoked and request == self._request
                and all(type(request[k]) is type(v) for k, v in self._request.items()))

    def permitted(self, operation: Operation) -> bool:
        return operation in ("items", "logs") and not self._reader.revoked

    def recheck_resume_access(self) -> None:
        """Verify the current actor before loading progress or reusing any saved business read."""
        self._reader.check_membership()

    def recheck_publication_access(self) -> None:
        """Close the reader and retain any failure for the final evidence review."""
        self._closed = True
        try:
            if self._bff is not None:
                self._reader.navigation(self._bff)
            self._reader.check_membership()
        except Unreadable as error:
            self._reader.access_failure = self.access_failure or error.reason

    def read(self, operation: Operation, target: int) -> dict:
        if self._closed or not self.permitted(operation) or not item_id(target):
            raise PermissionError
        request = self._request
        try:
            if operation == "items" and not self._started and target == request["attemptId"]:
                self._started = True
                items = self._read_inventory(self._reader)
                self._items = {item["id"]: deepcopy(item) for item in items}
                owners = self.log_items(items)
                self._pending = {item["id"]: item.copy() for item in owners}
                result = dict(outcome="ok", items=items)
            elif operation == "logs" and target in self._pending:
                result = read_pages(self._reader, request, self._pending.pop(target), self._digests, self._log_owners)
                self._queries[target] = deepcopy(result)
            else:
                raise PermissionError
        except Unreadable as error:
            if operation == "logs" and error.reason not in ("denied", "conflict"):
                self._query_failures[target] = error.reason
            if error.reason == "conflict":
                self.log_conflict = True
                self._pending.clear()
                self._digests.clear()
                self._queries.clear()
            return dict(outcome=failure_outcome(error.reason), limitations=[error.reason])
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError):
            return dict(outcome="invalid", limitations=["invalid_binding"])
        scope = {k: request[k] for k in ("instance", "project", "environment", "launchId", "attemptId")}
        return result | dict(version=VERSION, scope=scope, capturedAt=datetime.now(UTC).isoformat())

    def receipt(self) -> dict:
        """Local reconciliation only. Never expose revoked query counts or raw log text."""
        reader = self._reader
        requests = []
        counts = dict(http=0, simulation=0, permissions=0, additional_pages=0, failures=0, retries=0, bff=0)
        for row in reader.requests:
            operation = row["operation"]
            counts[reader.mode] += 1
            counts["permissions"] += int(operation == "identity")
            counts["additional_pages"] += int((row["page"] or 0) > 1)
            counts["failures"] += int(row["outcome"] not in ("complete", "partial", "empty"))
            counts["bff"] += int(operation == "bff")
            withheld = reader.revoked or operation == "logs" and (
                self.log_conflict or row["target"] in reader.denied_owners
            )
            if withheld:
                row = {k: row[k] for k in ("operation", "page", "status") if k in row}
            requests.append(row.copy())
        return dict(counts=counts, requests=requests, http_limit=reader.limit, remaining=reader.remaining,
                    ordered_sha256={} if reader.revoked else self._digests.copy())


def run(source: RPSource) -> dict:
    """Use the ordinary graph once. Physical charges stay separate from graph actions."""
    from rp_analyzer_agent.investigation import investigate

    result = investigate(source.request, evidence_source=source, limits=source.limits, clock=source._reader.clock)
    return {"investigation": result, "access": source.receipt()}
