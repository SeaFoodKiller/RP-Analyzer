"""Start, inspect, or stop the dedicated M3.2-R local Phoenix 23.0.0 server."""

import argparse
from datetime import UTC, datetime
import http.client
import json
import os
from pathlib import Path
import secrets
import signal
import socket
import subprocess
import sys
import time

DEFAULT_HTTP_PORT = 16331
DEFAULT_GRPC_PORT = 16332


def check_health(port: int = DEFAULT_HTTP_PORT, timeout: float = 3.0) -> int | None:
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        client.request("GET", "/healthz")
        return client.getresponse().status
    except OSError:
        return None
    finally:
        client.close()


def _write_private_json(path: Path, payload: dict) -> None:
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
    os.chmod(path, 0o600)


def _write_private_text(path: Path, text: str) -> None:
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(path, 0o600)


def verify_evaluator_key(key_path: Path, port: int = DEFAULT_HTTP_PORT) -> str:
    if key_path.stat().st_mode & 0o077:
        raise ValueError("Private evaluator key required (0600)")
    token = key_path.read_text(encoding="utf-8").strip()
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        client.request("GET", "/v1/user", headers={"Authorization": "Bearer " + token})
        response = client.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Phoenix /v1/user failed with HTTP {response.status}")
        role = json.load(response)["data"]["role"]
        if role != "SYSTEM":
            raise RuntimeError(f"Expected SYSTEM key role, got {role}")
        return role
    finally:
        client.close()


def start(root: Path, http_port: int = DEFAULT_HTTP_PORT, grpc_port: int = DEFAULT_GRPC_PORT) -> dict:
    """Launch an isolated Phoenix 23.0.0 instance with SQLite under root/server."""
    os.umask(0o077)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.stat().st_mode & 0o077:
        raise ValueError("Private directory required (0700)")
    if check_health(http_port) == 200 and (root / "evaluator.key").is_file():
        role = verify_evaluator_key(root / "evaluator.key", http_port)
        return dict(status="already_running", http_port=http_port, grpc_port=grpc_port,
                    healthz=200, key_role=role)
    for port in (http_port, grpc_port):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    server_json = root / "server.json"
    if not server_json.exists():
        _write_private_json(server_json, {
            name: "a1" + secrets.token_hex(32)
            for name in (
                "PHOENIX_SECRET",
                "PHOENIX_ADMIN_SECRET",
                "PHOENIX_DEFAULT_ADMIN_INITIAL_PASSWORD",
            )
        })
    else:
        os.chmod(server_json, 0o600)
    credentials = json.loads(server_json.read_bytes())
    bin_dir = Path(sys.executable).parent
    server_dir = root / "server"
    server_dir.mkdir(mode=0o700, exist_ok=True)
    env = dict(
        HOME=str(root),
        PATH=f"{bin_dir}:/usr/bin:/bin",
        LANG="en_US.UTF-8",
        PHOENIX_WORKING_DIR=str(server_dir),
        PHOENIX_HOST="127.0.0.1",
        PHOENIX_PORT=str(http_port),
        PHOENIX_GRPC_PORT=str(grpc_port),
        PHOENIX_ENABLE_AUTH="true",
        PHOENIX_TELEMETRY_ENABLED="false",
        PHOENIX_DISABLE_MODEL_COST_AUTO_UPDATE="true",
        PHOENIX_ALLOW_EXTERNAL_RESOURCES="false",
        PHOENIX_DISABLE_AGENT_ASSISTANT="true",
        PHOENIX_ENABLE_MCP_SERVER="false",
        PHOENIX_ENABLE_OAUTH2_AUTHORIZATION_SERVER="false",
    )
    with (root / "service.log").open("ab") as log:
        process = subprocess.Popen(
            [str(bin_dir / "phoenix"), "serve", "--no-internet"],
            cwd=root,
            env=env | credentials,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            start_new_session=True,
        )
    (root / "service.pid").write_text(f"{process.pid}\n", encoding="utf-8")
    for _ in range(180):
        if process.poll() is not None:
            raise RuntimeError(f"Phoenix startup failed (exit {process.returncode})")
        if check_health(http_port) == 200:
            break
        time.sleep(1)
    else:
        raise TimeoutError("Phoenix readiness timed out")

    key_path = root / "evaluator.key"
    if not key_path.exists():
        client = http.client.HTTPConnection("127.0.0.1", http_port, timeout=10)
        try:
            client.request(
                "POST",
                "/v1/system/api_keys",
                json.dumps({"data": {"name": "m32r-evaluator"}}),
                {
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + credentials["PHOENIX_ADMIN_SECRET"],
                },
            )
            response = client.getresponse()
            if response.status != 201:
                raise RuntimeError(f"Key provisioning failed with HTTP {response.status}")
            _write_private_text(key_path, json.load(response)["data"]["key"])
        finally:
            client.close()
    else:
        os.chmod(key_path, 0o600)

    key_role = verify_evaluator_key(key_path, http_port)
    receipt = dict(
        study_id="m32r-20261221",
        status="ready",
        host="127.0.0.1",
        http_port=http_port,
        grpc_port=grpc_port,
        pid=process.pid,
        healthz=200,
        key_role=key_role,
        working_dir=str(server_dir),
        file_modes={
            "server.json": oct(server_json.stat().st_mode & 0o777),
            "evaluator.key": oct(key_path.stat().st_mode & 0o777),
        },
        started_at=datetime.now(UTC).isoformat(),
    )
    (root / "server_receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return receipt


def stop(root: Path) -> dict:
    pid_file = root / "service.pid"
    if not pid_file.is_file():
        return dict(status="not_running")
    pid = int(pid_file.read_text(encoding="utf-8").strip())
    proc = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True)
    if proc.returncode == 0 and "phoenix" in proc.stdout:
        os.kill(pid, signal.SIGTERM)
        for _ in range(30):
            if subprocess.run(["ps", "-p", str(pid)], capture_output=True).returncode != 0:
                break
            time.sleep(0.2)
    pid_file.unlink(missing_ok=True)
    return dict(status="stopped", pid=pid)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--http-port", type=int, default=DEFAULT_HTTP_PORT)
    parser.add_argument("--grpc-port", type=int, default=DEFAULT_GRPC_PORT)
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--stop", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    if args.stop:
        print(json.dumps(stop(root), sort_keys=True))
    elif args.status:
        code = check_health(args.http_port)
        print(json.dumps(dict(http_port=args.http_port, healthz=code), sort_keys=True))
    else:
        print(json.dumps(start(root, args.http_port, args.grpc_port), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
