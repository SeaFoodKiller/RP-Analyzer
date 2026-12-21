"""GET-only loopback fixture. The independent journal records receipt before any delay."""

from collections import Counter
from collections.abc import KeysView
from datetime import UTC, datetime
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
from threading import Lock
from time import sleep

from .inputs import DIGEST, PROJECTS, encode


def select(control: dict, request: dict, scenarios: KeysView[str]) -> tuple[str, int]:
    """Match exact fields and inclusive lower bounds in file order. Last match wins."""
    if not isinstance(control, dict) or set(control) - {"scenario", "rules"}:
        raise ValueError("invalid control")
    scenario = control.get("scenario", "stable")
    delay = 0
    for rule in control.get("rules", []):
        if not isinstance(rule, dict) or set(rule) - {
            "project", "operation", "target", "page", "seq", "ordinal", "from_ordinal", "scenario", "delay_ms",
        }:
            raise ValueError("unknown selection field")
        if request["ordinal"] < rule.get("from_ordinal", 1):
            continue
        if all(rule[key] == request[key] for key in rule.keys() & request.keys()):
            scenario = rule.get("scenario", scenario)
            delay = rule.get("delay_ms", delay)
    if scenario not in scenarios or type(delay) is not int or not 0 <= delay <= 30000:
        raise ValueError("invalid response selection")
    return scenario, delay


class Source:
    """Serialize receipt assignment, journal writes and control snapshots across worker processes."""

    def __init__(self, directory: Path, bundle: dict):
        self.directory = directory
        self.views = bundle["projects"]
        self.routes = {path: reply for views in self.views.values()
                       for view in views.values() for path, reply in view.items()}
        self.bindings = {}
        for project, (reader, ref) in PROJECTS.items():
            value = os.environ.get(ref, "")
            if not re.fullmatch(r"[A-Za-z0-9._~-]{16,}", value) or "Bearer " + value in self.bindings:
                raise ValueError("provide two distinct synthetic test keys")
            self.bindings["Bearer " + value] = project, reader
        self.lock = Lock()
        self.seq = 0
        self.counts = Counter()
        self.journal = directory / "journal.jsonl"
        self.journal.touch(mode=0o600, exist_ok=False)

    def receive(self, path: str, bearer: str) -> tuple[int | None, bytes, int]:
        project, reader = self.bindings.get(bearer, (None, None))
        route = self.routes.get(path, {})
        operation = route.get("operation", "unknown")
        with self.lock:
            self.seq += 1
            self.counts[project, operation] += 1
            entry = dict(seq=self.seq, ordinal=self.counts[project, operation], project=project, reader=reader,
                         operation=operation, page=route.get("page"), target=route.get("target"),
                         path=path if route else None, captured_at=datetime.now(UTC).isoformat())
            scenario, delay, control_digest = None, 0, None
            status, body = 401, None
            if project is not None:
                try:
                    raw = (self.directory / "control.json").read_bytes()
                    control_digest = sha256(raw).hexdigest()
                    scenario, delay = select(json.loads(raw), entry, self.views[project].keys())
                    reply = self.views[project][scenario].get(path)
                    if reply:
                        status, body = reply["status"], reply["body"]
                    else:
                        other_project = route and not path.startswith(f"/api/v1/{project}/")
                        status = 403 if other_project else 404
                except (ValueError, TypeError, OSError):
                    status = 500
            wire = encode(body) if body is not None else b""
            entry.update(status=status, scenario=scenario, delay_ms=delay, control_sha256=control_digest,
                         body_sha256=sha256(wire).hexdigest() if wire else None)
            with self.journal.open("ab") as file:
                file.write(encode(entry))
                file.flush()
                os.fsync(file.fileno())
            return status, wire, delay


def serve(directory: Path, bundle: dict, port: int) -> None:
    source = Source(directory, bundle)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            status, wire, delay = source.receive(self.path, self.headers.get("Authorization", ""))
            if status is None:
                sleep(31)
                return
            if delay:
                sleep(delay / 1000)
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(wire)))
                self.end_headers()
                self.wfile.write(wire)
            except (BrokenPipeError, ConnectionResetError):
                pass

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        ready = directory / "ready.json"
        marker = directory / "ready.tmp"
        marker.write_bytes(encode(dict(port=server.server_port, bundle_sha256=DIGEST)))
        marker.replace(ready)
        server.serve_forever()
