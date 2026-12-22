"""Deterministic multi-page RP loopback replay server with fault injection."""

from contextlib import contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets
from threading import Lock, Thread
from urllib.parse import parse_qs, urlsplit
from uuid import NAMESPACE_URL, uuid5

from ...m30.data import inputs as rp

DEFAULT_PROJECT = "demo_clearing"
DEFAULT_READER = "svc_clearing"
PAGE_SIZE = 20


@dataclass(frozen=True)
class ReplayAttempt:
    """One deterministic RP failed-attempt locator and its ordered log fragments."""

    example: str
    lines: list[str]
    launch_id: int
    failed_item_id: int
    launch_uuid: str
    item_uuid: str
    scenario_name: str = "Compare IF give-up outcome at recorded checkpoint"
    environment: str = "m32"


@dataclass
class FaultPolicy:
    """Thread-safe fault controls for missing pages, denied pages, and revocation."""

    missing_pages: set[int] = field(default_factory=set)
    denied_pages: set[int] = field(default_factory=set)
    revoked: bool = False
    revoked_paths: set[str] = field(default_factory=set)
    status_overrides: dict[str, int] = field(default_factory=dict)
    trigger_revoke_after_path: tuple[str, int] | None = None


class ReplayController:
    """Mutate active routes and fault controls safely while the replay server runs."""

    def __init__(self, token: str, fault: FaultPolicy | None = None):
        self.token = token
        self._lock = Lock()
        self.wire: dict[str, dict] = {}
        self.fault = fault or FaultPolicy()
        self.requests: list[dict] = []
        self._path_hits: dict[str, int] = {}

    def load_wire(self, wire: dict[str, dict]) -> None:
        with self._lock:
            self.wire.clear()
            self.wire.update(wire)

    def set_revoked(self, revoked: bool) -> None:
        with self._lock:
            self.fault.revoked = revoked

    def set_missing_pages(self, pages: set[int]) -> None:
        with self._lock:
            self.fault.missing_pages = set(pages)

    def set_denied_pages(self, pages: set[int]) -> None:
        with self._lock:
            self.fault.denied_pages = set(pages)

    def set_status_override(self, path: str, status: int | None) -> None:
        with self._lock:
            if status is None:
                self.fault.status_overrides.pop(path, None)
            else:
                self.fault.status_overrides[path] = status

    def clear_requests(self) -> None:
        with self._lock:
            self.requests.clear()
            self._path_hits.clear()

    def snapshot_requests(self) -> list[dict]:
        with self._lock:
            return list(self.requests)

    def handle_get(self, path: str, auth_header: str) -> tuple[int, bytes | None]:
        authorized = secrets.compare_digest(auth_header, "Bearer " + self.token)
        with self._lock:
            status, payload = self._resolve_locked(path, authorized)
            self.requests.append(dict(method="GET", path=path, authorized=authorized, status=status))
            return status, payload

    def _resolve_locked(self, path: str, authorized: bool) -> tuple[int, bytes | None]:
        if not authorized:
            return 403, None
        if self.fault.trigger_revoke_after_path is not None:
            substr, threshold = self.fault.trigger_revoke_after_path
            if substr in path:
                hits = self._path_hits.get(substr, 0) + 1
                self._path_hits[substr] = hits
                if hits >= threshold:
                    self.fault.revoked = True
        if self.fault.revoked:
            return 403, None
        if path in self.fault.revoked_paths:
            return 403, None
        if path in self.fault.status_overrides:
            code = self.fault.status_overrides[path]
            if code != 200:
                return code, None
        if "/log?" in path:
            page_num = _extract_page_number(path)
            if page_num is not None:
                if page_num in self.fault.denied_pages:
                    return 403, None
                if page_num in self.fault.missing_pages:
                    return 404, None
        if path not in self.wire:
            return 404, None
        return 200, rp.encode(self.wire[path])


def _extract_page_number(path: str) -> int | None:
    query = parse_qs(urlsplit(path).query)
    raw = query.get("page.page")
    if raw and raw[0].isdigit():
        return int(raw[0])
    return None


def make_attempt(
    example: str,
    lines: list[str],
    *,
    scenario_name: str = "Compare IF give-up outcome at recorded checkpoint",
    environment: str = "m32",
) -> ReplayAttempt:
    """Assign deterministic disjoint RP IDs and UUIDs from the example identifier."""
    base = int.from_bytes(sha256(example.encode("utf-8")).digest()[:5], "big") * 1024 + 1
    launch_uuid = str(uuid5(NAMESPACE_URL, f"m32r/replay/launch/{base}"))
    item_uuid = str(uuid5(NAMESPACE_URL, f"m32r/replay/failure/{base + 2}"))
    return ReplayAttempt(
        example=example,
        lines=list(lines),
        launch_id=base,
        failed_item_id=base + 2,
        launch_uuid=launch_uuid,
        item_uuid=item_uuid,
        scenario_name=scenario_name,
        environment=environment,
    )


def load_public_fragments(path: Path, expected_digest: str | None = None) -> list[str]:
    """Read only visible public fragments from a frozen JSON input file."""
    data = path.read_bytes()
    if expected_digest is not None and sha256(data).hexdigest() != expected_digest:
        raise ValueError("public input digest mismatch")
    payload = json.loads(data)
    if set(payload) != {"fragments"} or not isinstance(payload["fragments"], list):
        raise ValueError("input file must contain only visible fragments")
    lines = [entry["text"] if isinstance(entry, dict) else entry for entry in payload["fragments"]]
    if not lines or not all(isinstance(line, str) and line.strip() for line in lines):
        raise ValueError("input file contains empty or invalid fragments")
    return lines


def build_multipage_wire(
    attempt: ReplayAttempt,
    *,
    rp_project: str = DEFAULT_PROJECT,
    reader_id: str = DEFAULT_READER,
    page_size: int = PAGE_SIZE,
) -> dict[str, dict]:
    """Build complete RP wire responses supporting 0, 19, 20, 21, 40, 41+ fragments."""
    if not (0 <= len(attempt.lines) < 1000):
        raise ValueError("unsupported log fragment count")
    root = f"/api/v1/{rp_project}"
    stable = rp.variants(DEFAULT_PROJECT)["stable"]
    launch_id = attempt.launch_id
    item_id = attempt.failed_item_id
    suite_id = item_id - 1

    identity = dict(
        userId=reader_id,
        userRole="USER",
        assignedProjects={rp_project: {"projectRole": "MEMBER"}},
    )
    launch = dict(stable[f"/api/v1/{DEFAULT_PROJECT}/launch/{rp.LAUNCH}"]["body"])
    launch.update(
        id=launch_id,
        uuid=attempt.launch_uuid,
        attributes=[
            {"key": "pf.env", "value": attempt.environment},
            {"key": "pf.seed_run", "value": f"m32r-{attempt.example}"},
        ],
    )
    suite = dict(stable[f"/api/v1/{DEFAULT_PROJECT}/item/{rp.SUITE}"]["body"])
    suite.update(
        id=suite_id,
        launchId=launch_id,
        uuid=str(uuid5(NAMESPACE_URL, f"m32r/replay/suite/{suite_id}")),
    )
    original = dict(stable[f"/api/v1/{DEFAULT_PROJECT}/item/{rp.ORIGINAL}"]["body"])
    original.update(
        id=item_id,
        uuid=attempt.item_uuid,
        launchId=launch_id,
        parent=suite_id,
        name=attempt.scenario_name,
    )

    wire: dict[str, dict] = {
        "/api/users": identity,
        f"{root}/launch/{launch_id}": launch,
        f"{root}/item/{suite_id}": suite,
        f"{root}/item/{item_id}": original,
    }

    # Ascending ingest times reversed into RP's descending logTime,DESC pagination.
    rows = [
        dict(
            id=item_id + 1 + idx,
            itemId=item_id,
            time=f"2026-01-02T14:05:10.{idx:03d}Z",
            level="info",
            message=line,
        )
        for idx, line in enumerate(attempt.lines)
    ]
    rows.reverse()

    if not rows:
        wire[rp.log_path(root, item_id, 1)] = rp.page([], 1, size=page_size)
    else:
        total_pages = (len(rows) + page_size - 1) // page_size
        for page_num in range(1, total_pages + 1):
            wire[rp.log_path(root, item_id, page_num)] = rp.page(rows, page_num, size=page_size)
    return wire


def build_synthetic_giveup_lines(count: int, *, include_conflict_marker: bool = False) -> list[str]:
    """Generate deterministic multi-page synthetic Give-Up log lines of exact length count."""
    if count < 4:
        raise ValueError("at least 4 lines required for 4-step Give-Up sequence")
    core = [
        "09:00 Give-Up request G1 submitted for T17/L account A to B quantity 6 lots",
        "09:05 Receipt for G1: receiver B accepted request",
    ]
    middle_count = count - 4
    middle = [
        f"09:{10 + (idx // 50):02d}:{idx % 50:02d} Clearing audit entry #{idx + 1:03d} for T17/L book check"
        for idx in range(middle_count)
    ]
    tail = [
        "10:10 Query returned T17/L version 2 quantity 7 lots"
        + (" (conflict check)" if include_conflict_marker else ""),
        "10:11 Assertion on G1 T17/L: expected 6 lots, actual 7 lots",
    ]
    lines = core + middle + tail
    assert len(lines) == count
    return lines


@contextmanager
def replay_server(token: str, fault: FaultPolicy | None = None):
    """Serve one isolated loopback RP replay endpoint with dynamic fault injection."""
    controller = ReplayController(token, fault)

    class ReplayHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            status, payload = controller.handle_get(self.path, self.headers.get("Authorization", ""))
            if status != 200 or payload is None:
                self.send_error(status)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    with HTTPServer(("127.0.0.1", 0), ReplayHandler) as server:
        thread = Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", controller
        finally:
            server.shutdown()
            thread.join()
