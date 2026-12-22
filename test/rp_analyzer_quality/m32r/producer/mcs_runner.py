"""Real pinned MCS 3e7fe9f cold-start lifecycle and command execution adapter.

Drives the real MCS HTTP API and PostgreSQL worker pool inside an isolated
0700 temporary MCS_HOME directory on a dedicated loopback port. Never mutates
the read-only MCS checkout and never leaks admin tokens into saved receipts.
"""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Any

import requests

MCS_SHA = "3e7fe9fe614fe2e626ae763e67066646aaaccd67"
DEFAULT_MCS_PORT = 18935
DEFAULT_MCS_ROOT = Path("/Users/nick/rpa-m32r.Cy2dWPRX/lab/mcs-src")


def canonical_json_bytes(value: Any) -> bytes:
    """Serialize deterministically to UTF-8 JSON bytes."""
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        allow_nan=False,
        separators=(",", ":"),
    ).encode("utf-8")


def canonical_sha256(value: Any) -> str:
    return sha256(canonical_json_bytes(value)).hexdigest()


def verify_mcs_checkout(mcs_root: Path) -> Path:
    """Verify the read-only MCS checkout is clean and pinned to MCS_SHA."""
    resolved = mcs_root.resolve()
    if not (resolved / "mcs").is_file():
        raise ValueError(f"MCS executable missing under {resolved}")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=resolved, text=True).strip()
    if head != MCS_SHA:
        raise ValueError(f"Expected pinned MCS SHA {MCS_SHA}, got {head}")
    dirty = subprocess.check_output(["git", "status", "--porcelain"], cwd=resolved, text=True).strip()
    if dirty:
        raise ValueError(f"MCS checkout at {resolved} is not clean: {dirty}")
    return resolved


@dataclass(frozen=True)
class McsConnection:
    """Authenticated handle to one running local MCS instance."""

    mcs_root: Path
    mcs_home: Path
    base_url: str
    instance_sha256: str
    admin_token: str

    def create_session(self) -> requests.Session:
        session = requests.Session()
        session.trust_env = False
        session.headers["Authorization"] = f"Bearer {self.admin_token}"
        return session


def connect_running_mcs(mcs_root: Path, mcs_home: Path, base_url: str) -> McsConnection:
    """Validate an already-running MCS instance and verify its identity."""
    verified_root = verify_mcs_checkout(mcs_root)
    resolved_home = mcs_home.resolve()
    if resolved_home.stat().st_mode & 0o077:
        raise ValueError(f"MCS_HOME must have 0700 permissions: {resolved_home}")
    if not base_url.startswith("http://127.0.0.1:"):
        raise ValueError(f"Refusing non-loopback MCS URL: {base_url}")

    expected_instance = (resolved_home / "instance").read_text(encoding="utf-8").strip()
    admin_token = (resolved_home / "admin").read_text(encoding="utf-8").strip()

    with requests.Session() as http:
        http.trust_env = False
        response = http.get(f"{base_url}/health/ready", timeout=5, allow_redirects=False)
        if response.status_code != 200:
            raise RuntimeError(f"MCS readiness check failed: HTTP {response.status_code}")
        payload = response.json()
        if payload.get("instance") != expected_instance:
            raise RuntimeError("Running MCS instance identity does not match MCS_HOME")

    return McsConnection(
        mcs_root=verified_root,
        mcs_home=resolved_home,
        base_url=base_url,
        instance_sha256=canonical_sha256(expected_instance),
        admin_token=admin_token,
    )


class ManagedMcsInstance:
    """Context manager booting a fresh empty MCS Postgres DB and tearing it down."""

    def __init__(
        self,
        mcs_root: Path = DEFAULT_MCS_ROOT,
        port: int = DEFAULT_MCS_PORT,
        label: str = "run",
    ) -> None:
        self.mcs_root = verify_mcs_checkout(mcs_root)
        self.port = port
        self.label = label
        self.base_url = f"http://127.0.0.1:{port}"
        self._temp_dir: Path | None = None
        self._env: dict[str, str] | None = None
        self.connection: McsConnection | None = None

    def __enter__(self) -> McsConnection:
        # Keep the MCS_HOME path short under /tmp so macOS Postgres Unix socket
        # paths never exceed the 104-byte sockaddr_un limit.
        temp_path = Path(tempfile.mkdtemp(prefix=f"m32r-{self.label}-", dir="/tmp"))
        os.chmod(temp_path, 0o700)
        self._temp_dir = temp_path

        env = os.environ.copy()
        env.update(
            MCS_HOME=str(temp_path),
            MCS_PORT=str(self.port),
            MCS_URL=self.base_url,
            NO_PROXY="127.0.0.1,localhost",
        )
        self._env = env

        proc = subprocess.run(
            ["./mcs", "up", "--local"],
            cwd=self.mcs_root,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            self._cleanup()
            raise RuntimeError(
                f"Failed to boot MCS ({self.label}): rc={proc.returncode}\n"
                f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
            )
        self.connection = connect_running_mcs(self.mcs_root, temp_path, self.base_url)
        return self.connection

    def _cleanup(self) -> None:
        if self._env is not None:
            subprocess.run(
                ["./mcs", "down", "--preserve"],
                cwd=self.mcs_root,
                env=self._env,
                capture_output=True,
                text=True,
                check=False,
            )
        if self._temp_dir is not None and self._temp_dir.exists():
            shutil.rmtree(self._temp_dir, ignore_errors=True)
        self._temp_dir = None
        self._env = None
        self.connection = None

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self._cleanup()


def execute_command_tape(
    connection: McsConnection,
    tape_id: str,
    commands: list[dict[str, Any]],
    *,
    project: str = "MCS",
    expected_rejections: dict[int, str] | None = None,
) -> dict[str, Any]:
    """Run one complete command tape against a fresh MCS book and verify every snapshot.

    Returns a self-contained private execution receipt containing hashed instance
    identity (no admin credentials), full commands, acknowledgements, per-sequence
    ledger snapshots, and verified history.
    """
    rejections = expected_rejections or {}
    keyed_commands = [dict(cmd, key=str(idx)) for idx, cmd in enumerate(commands, start=1)]

    with connection.create_session() as http:
        create_resp = http.post(
            f"{connection.base_url}/v1/runs",
            params={"project": project},
            timeout=35,
            allow_redirects=False,
        )
        create_resp.raise_for_status()
        run_ref = create_resp.json()["run"]
        run_url = f"{connection.base_url}/v1/runs/{run_ref}"

        responses: list[dict[str, Any]] = []
        snapshots: dict[str, dict[str, Any]] = {}

        for seq, cmd in enumerate(keyed_commands, start=1):
            resp = http.post(f"{run_url}/commands", json=cmd, timeout=35, allow_redirects=False)
            resp.raise_for_status()
            ack = resp.json()
            responses.append(ack)

            expected_code = rejections.get(seq)
            if expected_code is not None:
                if ack != {"ok": False, "code": expected_code, "seq": seq}:
                    raise RuntimeError(
                        f"[{tape_id}] seq={seq} expected rejection {expected_code}, got {ack}"
                    )
                snap_resp = http.get(f"{run_url}/state", params={"seq": seq}, timeout=35)
                snap_resp.raise_for_status()
                snap = snap_resp.json()
                prev_snap = snapshots[str(seq - 1)]
                if snap != prev_snap:
                    raise RuntimeError(f"[{tape_id}] seq={seq} rejected command mutated ledger state")
                snapshots[str(seq)] = snap
                continue

            if not ack.get("ok") or ack.get("seq") != seq or ack.get("code") != "OK":
                raise RuntimeError(
                    f"[{tape_id}] seq={seq} op={cmd.get('op')} rejected unexpectedly: {ack}"
                )

            snap_resp = http.get(f"{run_url}/state", params={"seq": seq}, timeout=35)
            snap_resp.raise_for_status()
            snap = snap_resp.json()
            if snap.get("seq") != seq or snap.get("key") != cmd["key"]:
                raise RuntimeError(
                    f"[{tape_id}] snapshot drift at seq={seq}: got seq={snap.get('seq')} key={snap.get('key')}"
                )
            snapshots[str(seq)] = snap

        history_resp = http.get(f"{run_url}/history", timeout=35)
        history_resp.raise_for_status()
        history = history_resp.json()

        if [row["command"] for row in history] != keyed_commands:
            raise RuntimeError(f"[{tape_id}] MCS history commands diverged from submitted commands")
        if [row["response"] for row in history] != responses:
            raise RuntimeError(f"[{tape_id}] MCS history responses diverged from acknowledgements")

    return {
        "tape_id": tape_id,
        "mcs_sha": MCS_SHA,
        "instance_sha256": connection.instance_sha256,
        "run_ref": run_ref,
        "source_group": canonical_sha256(keyed_commands),
        "commands": keyed_commands,
        "responses": responses,
        "snapshots": snapshots,
        "history_count": len(history),
    }
