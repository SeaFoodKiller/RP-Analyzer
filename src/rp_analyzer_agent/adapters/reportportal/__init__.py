"""One read-only ReportPortal investigation. Keep the credential and raw bodies out of graph state."""

from collections.abc import Callable
from datetime import UTC, datetime
from time import monotonic
from uuid import uuid4

from rp_analyzer_agent.contracts import VERSION, Limits, Operation, Request
from rp_analyzer_agent.shared.skills.attempts import item_id

from .access import HOST, Reader, Target, Transport, Unreadable, instant, require
from .lineage import resolve_items
from .logs import read_pages


class RPSource:
    """A single selected failure. The first read verifies the actor before touching the project."""

    def __init__(self, target: dict, *, transport: Transport, http_limit: int, seconds: float = 20,
                 bff: Transport | None = None, clock: Callable[[], float] = monotonic):
        pin = Target(**target)
        self._reader = Reader(pin, transport, http_limit, seconds, clock)
        live = self._reader.mode == "http"
        require(not live or bff is None, "invalid_scope")
        self._bff = bff
        self._request = Request(
            investigationId=uuid4().hex, instance=f"http://{HOST}" if live else "simulated-rp",
            project=pin.project, environment=pin.environment, launchId=pin.launch,
            attemptId=pin.original, cutoff=instant(pin.cutoff).isoformat(),
            authority="rp-reader", goal="investigate_failure", profile=VERSION,
        )
        # One binding and up to two log owners in this local profile.
        self.limits = Limits(actions=3, reads=3, seconds=seconds)
        self._pending: dict[int, dict] = {}
        self._digests: dict[str, str] = {}
        self._seen_log_ids: set[int] = set()
        self.log_conflict = False
        self._started = False
        self._closed = False

    @property
    def request(self) -> Request:
        return self._request.copy()

    def is_authorized(self, request: Request) -> bool:
        return (not self._reader.revoked and request == self._request
                and all(type(request[k]) is type(v) for k, v in self._request.items()))

    def permitted(self, operation: Operation) -> bool:
        return operation in ("items", "logs") and not self._reader.revoked

    def authorize_publication(self) -> bool:
        self._closed = True
        try:
            if self._bff is not None:
                self._reader.navigation(self._bff)
            self._reader.check_membership()
            return True
        except Unreadable:
            return False

    def read(self, operation: Operation, target: int) -> dict:
        if self._closed or not self.permitted(operation) or not item_id(target):
            raise PermissionError
        request = self._request
        try:
            if operation == "items" and not self._started and target == request["attemptId"]:
                self._started = True
                items = resolve_items(self._reader, request)
                owners = [item for item in items if item["type"] == "STEP"] or items[:1]
                self._pending = {item["id"]: item.copy() for item in owners}
                result = dict(outcome="ok", items=items)
            elif operation == "logs" and target in self._pending:
                result = read_pages(self._reader, request, self._pending.pop(target), self._digests)
                # Log IDs are global. A collision makes both owners' observations unusable.
                ids = {row["id"] for row in result["logs"]}
                if not ids.isdisjoint(self._seen_log_ids):
                    self.log_conflict = True
                    self._pending.clear()
                    self._digests.clear()
                    raise Unreadable("conflict")
                self._seen_log_ids.update(ids)
            else:
                raise PermissionError
        except Unreadable as error:
            outcome = {"not_found": "unavailable", "budget_exhausted": "timeout"}.get(error.reason, error.reason)
            if outcome not in ("timeout", "unavailable", "denied"):
                outcome = "invalid"
            return dict(outcome=outcome, limitations=[error.reason])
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
