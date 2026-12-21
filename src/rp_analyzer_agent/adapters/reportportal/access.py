"""A fixed local GET origin. One physical attempt consumes one slot, even on failure."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from http.client import HTTPConnection, HTTPException
import json
import re
from time import monotonic

from rp_analyzer_agent.observation import span
from rp_analyzer_agent.shared.skills.attempts import identifier, item_id

HOST = "rp-2607.localhost:18080"
PAGE_SIZE = 20
type Transport = Callable[[str, float], dict]


class Unreadable(ValueError):
    """Only controlled reason codes may leave this adapter."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def require(condition: object, reason: str = "invalid_binding") -> None:
    if not condition:
        raise Unreadable(reason)


def instant(value: str) -> datetime:
    try:
        stamp = datetime.fromisoformat(value)
        require(stamp.tzinfo, "invalid_time")
        return stamp.astimezone(UTC)
    except (TypeError, ValueError, OverflowError):
        raise Unreadable("invalid_time") from None


def unique_fields(pairs: list[tuple[str, object]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Repeated JSON field")
    return result


@dataclass(frozen=True)
class Target:
    """The local operator supplies a launch and failure, never a retry or log position."""

    reader: str
    project: str
    environment: str
    launch: int
    launch_uuid: str
    original: int
    original_uuid: str
    start: str
    cutoff: str

    def __post_init__(self) -> None:
        require(re.fullmatch(r"[a-zA-Z0-9_-]+", self.project), "invalid_scope")
        require(all(map(identifier, (self.reader, self.environment, self.launch_uuid, self.original_uuid))))
        require(item_id(self.launch) and item_id(self.original))
        require(instant(self.start) <= instant(self.cutoff) <= datetime.now(UTC), "invalid_time")


class LocalGET:
    """No proxy, redirect, fallback, automatic retry or credential in the request path."""

    host = HOST
    port = 18080

    def __init__(self, token: str):
        require(re.fullmatch(r"[A-Za-z0-9._~-]{16,}", token), "denied")
        self._token = token

    def __call__(self, path: str, timeout: float) -> dict:
        connection = HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            connection.request("GET", path, headers={
                "Host": self.host, "Authorization": "Bearer " + self._token, "Accept": "application/json",
            })
            with connection.getresponse() as response:
                if response.status != 200:
                    return {"status": response.status}
                require(response.headers.get_content_type() == "application/json", "invalid")
                data = response.read(2_097_153)
                require(len(data) <= 2_097_152, "invalid")
                return {"status": 200, "body": json.loads(data, object_pairs_hook=unique_fields)}
        finally:
            connection.close()


def unpack_page(body: dict, page: int, size: int) -> tuple[list, int]:
    meta, rows = body["page"], body["content"]
    require(isinstance(rows, list) and all(isinstance(row, dict) for row in rows), "invalid")
    require(all(type(meta[key]) is int for key in ("number", "size", "totalElements", "totalPages")), "invalid")
    total = meta["totalElements"]
    count = (total + size - 1) // size
    require(total >= 0 and meta["number"] == page and meta["size"] == size
            and (meta["totalPages"] == count or total == 0 and meta["totalPages"] == 1)
            and len(rows) == min(size, total - size * (page - 1)), "invalid")
    return rows, total


class Reader:
    """Fence every business GET with a fresh membership check. Reserve one final check."""

    def __init__(self, target: Target, transport: Transport, http_limit: int, seconds: float,
                 clock: Callable[[], float] = monotonic):
        require(item_id(http_limit) and type(seconds) in (int, float) and 0 < seconds <= 30, "invalid")
        self.target = target
        self._transport = transport
        self.mode = "http" if type(transport) is LocalGET else "simulation"
        self.instance = f"http://{HOST}" if self.mode == "http" else "simulated-rp"
        self.clock = clock
        self.deadline = clock() + seconds
        self.limit = http_limit
        self.requests: list[dict] = []
        self.access_failure: str | None = None
        self.denied_owners: set[int] = set()
        self.root = f"/api/v1/{target.project}"

    @property
    def revoked(self) -> bool:
        return self.access_failure is not None

    @property
    def remaining(self) -> int:
        return self.limit - len(self.requests)

    def check_budget(self, needed: int, operation: str, page: int | None) -> float:
        left = self.deadline - self.clock()
        if self.remaining < needed or left <= 0:
            with span("budget_stop", operation=operation, page=page, reason="budget_exhausted",
                      http_left=self.remaining):
                raise Unreadable("budget_exhausted")
        return left

    def _attempt(self, operation: str, path: str, *, target: int | None = None, page: int | None = None,
                 size: int = PAGE_SIZE, transport: Transport | None = None) -> dict:
        left = self.check_budget(1, operation, page)
        record = dict(operation=operation, target=target, page=page)
        with span("rp_request", **record, transport=self.mode, http_left=self.remaining - 1) as fields:
            self.requests.append(record)
            try:
                reply = (transport or self._transport)(path, left)
                status = reply["status"]
                require(status is None or type(status) is int and 100 <= status <= 599, "invalid")
                record["status"] = status
                # Never parse stale content, including a body supplied with a 403.
                if status in (401, 403):
                    if status == 403 and operation == "logs":
                        self.denied_owners.add(target)
                    elif operation != "bff":
                        self.access_failure = "denied"
                    raise Unreadable("denied")
                require(self.clock() < self.deadline and status is not None, "timeout")
                require(status != 404, "not_found")
                require(status == 200, "unavailable")
                body = reply["body"]
                require(isinstance(body, dict), "invalid")
                if operation == "identity":
                    self.verify_identity(body)
                record["outcome"] = "complete"
                if page is not None:
                    rows, total = unpack_page(body, page, size)
                    record.update(total=total, returned=len(rows))
                    if not total:
                        record["outcome"] = "empty"
                    elif page * size < total:
                        record["outcome"] = "partial"
                return body
            except Unreadable as error:
                record["outcome"] = error.reason
            except TimeoutError:
                record["outcome"] = "timeout"
            except (HTTPException, OSError):
                record["outcome"] = "unavailable"
            except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
                record["outcome"] = "invalid"
            finally:
                fields.update(record)
                record["capturedAt"] = datetime.now(UTC).isoformat()
        raise Unreadable(record["outcome"])

    def verify_identity(self, body: dict) -> None:
        """Keep the legacy M2 profile separate from service project readers."""
        roles = body.get("assignedProjects")
        require(body.get("userId") == self.target.reader and body.get("userRole") == "ADMINISTRATOR"
                and isinstance(roles, dict)
                and roles.get(self.target.project, {}).get("projectRole") == "PROJECT_MANAGER", "denied")

    def check_membership(self) -> None:
        if self.access_failure:
            raise Unreadable(self.access_failure)
        try:
            self._attempt("identity", "/api/users")
        except Unreadable as error:
            # Fail closed on an unreachable identity service without inventing a denial.
            self.access_failure = error.reason
            raise

    def get(self, operation: str, suffix: str, target: int, *, page: int | None = None,
            size: int = PAGE_SIZE) -> dict:
        require(not self.revoked and target not in self.denied_owners, "denied")
        self.check_budget(3, operation, page)
        self.check_membership()
        return self._attempt(operation, self.root + suffix, target=target, page=page, size=size)

    def navigation(self, bff: Transport) -> None:
        """An optional simulated navigation probe cannot contribute evidence or spend the final slot."""
        if not self.denied_owners and not self.revoked and self.remaining >= 3:
            self.check_membership()
            try:
                self._attempt("bff", "/navigation", transport=bff)
            except Unreadable:
                pass
