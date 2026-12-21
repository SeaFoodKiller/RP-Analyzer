"""Live test-only MCS adapter. Private receipts contain no session material."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from recipes import Record, instructions

MCS_SHA = "3e7fe9fe614fe2e626ae763e67066646aaaccd67"
URL = "http://127.0.0.1:18932"


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def verified_lab() -> tuple:
    """Reject a different checkout or running instance before any test write."""
    root = Path(os.environ["MCS_ROOT"]).resolve()
    home = Path(os.environ["MCS_HOME"]).resolve()
    if home.stat().st_mode & 0o077 or os.environ.get("MCS_URL", URL) != URL:
        raise ValueError("expected private home and dedicated loopback listener")
    os.environ["MCS_URL"] = URL
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True)
    if head.strip() != MCS_SHA or subprocess.check_output(["git", "status", "--porcelain"], cwd=root):
        raise ValueError("expected clean pinned MCS checkout")

    import requests

    with requests.Session() as http:
        http.trust_env = False
        response = http.get(URL + "/health/ready", timeout=3, allow_redirects=False)
        if response.status_code != 200 or response.json()["instance"] != (home / "instance").read_text():
            raise RuntimeError("lab identity mismatch")
    sys.path.insert(0, str(root))
    from client import Client
    from producer import journey

    return Client, journey


class Execution:
    """One new book. Validate every acknowledgement and its immediate snapshot."""

    def __init__(self, lab: tuple, event: str, params: Record):
        client_type, journey = lab
        self.family = params["family"]
        commands, self.stops = instructions(journey, params)
        self.client = client_type()
        self.receipt = {
            "event": event,
            "parameters": params,
            "family": self.family,
            "stops": self.stops,
            "instance": digest((Path(os.environ["MCS_HOME"]) / "instance").read_text()),
            "mcs_sha": MCS_SHA,
            "run_ref": self.client.run,
            "source_group": digest(commands),
            "commands": commands,
            "responses": [],
            "snapshots": {},
            "sources": {},
            "removed_refs": [],
        }

    def advance(self, until: int) -> Record:
        record = self.receipt
        for cmd in record["commands"][len(record["responses"]) : until]:
            ack = self.client.send(cmd)
            record["responses"].append(ack)
            seq = len(record["responses"])
            if self.family == "J19" and seq == 7 and cmd["op"] == "exercise":
                # The pinned J19 journey deliberately attempts a forbidden FO exercise.
                if ack != {"ok": False, "code": "MANUAL_NOT_APPLICABLE", "seq": 7}:
                    raise RuntimeError("unexpected FO exercise outcome")
                state = self.client.state(seq)
                if state != record["snapshots"]["6"]:
                    raise RuntimeError("rejected exercise changed the book")
                record["snapshots"]["7"] = state
                continue
            if not ack["ok"] or ack["seq"] != seq or ack["code"] != "OK":
                raise RuntimeError(f"command {seq} rejected: {ack['code']}")
            snap = self.client.state(seq)
            record["snapshots"][str(seq)] = snap
            if snap["seq"] != seq or snap["key"] != cmd["key"]:
                raise RuntimeError(f"snapshot drift at {seq}")
        return record["snapshots"][str(until)]

    def reread(self) -> Record:
        seq = self.stops[2]
        state = self.client.state(seq)
        if state != self.receipt["snapshots"][str(seq)]:
            raise RuntimeError("assertion snapshot changed")
        history = self.client.history()
        if [row["command"] for row in history] != self.receipt["commands"] or [
            row["response"] for row in history
        ] != self.receipt["responses"]:
            raise RuntimeError("command history drift")
        self.receipt["history"] = history
        return state
