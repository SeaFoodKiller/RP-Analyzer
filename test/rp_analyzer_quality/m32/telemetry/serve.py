"""Start the pinned local Phoenix service with a separate evaluation key."""

import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time


def start(root: Path) -> None:
    os.umask(0o077)
    root.mkdir(mode=0o700, exist_ok=True)
    if root.stat().st_mode & 0o077:
        raise ValueError("Private directory required")
    for port in (16231, 16232):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    path = root / "server.json"
    if not path.exists():
        with path.open("x") as file:
            json.dump({name: "a1" + secrets.token_hex(32) for name in (
                "PHOENIX_SECRET", "PHOENIX_ADMIN_SECRET", "PHOENIX_DEFAULT_ADMIN_INITIAL_PASSWORD",
            )}, file)
    credentials = json.loads(path.read_bytes())
    bin_dir = Path(sys.executable).parent
    env = dict(
        HOME=str(root), PATH=f"{bin_dir}:/usr/bin:/bin", LANG="en_US.UTF-8",
        PHOENIX_WORKING_DIR=str(root / "server"), PHOENIX_HOST="127.0.0.1", PHOENIX_PORT="16231",
        PHOENIX_GRPC_PORT="16232", PHOENIX_ENABLE_AUTH="true", PHOENIX_TELEMETRY_ENABLED="false",
        PHOENIX_DISABLE_MODEL_COST_AUTO_UPDATE="true", PHOENIX_ALLOW_EXTERNAL_RESOURCES="false",
        PHOENIX_DISABLE_AGENT_ASSISTANT="true", PHOENIX_ENABLE_MCP_SERVER="false",
        PHOENIX_ENABLE_OAUTH2_AUTHORIZATION_SERVER="false",
    )
    with (root / "service.log").open("ab") as log:
        process = subprocess.Popen([bin_dir / "phoenix", "serve", "--no-internet"],
                                   cwd=root, env=env | credentials, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=log, start_new_session=True)
    (root / "service.pid").write_text(str(process.pid))
    for _ in range(180):
        if process.poll() is not None:
            raise RuntimeError("Phoenix startup failed")
        try:
            client = http.client.HTTPConnection("127.0.0.1", 16231, timeout=3)
            client.request("GET", "/healthz")
            if client.getresponse().status == 200:
                break
        except OSError:
            pass
        finally:
            client.close()
        time.sleep(1)
    else:
        raise TimeoutError("Phoenix readiness")
    # The writer receives only the newly created service key. No keys enter a projection.
    key = root / "evaluator.key"
    if not key.exists():
        client = http.client.HTTPConnection("127.0.0.1", 16231, timeout=10)
        client.request("POST", "/v1/system/api_keys", json.dumps({"data": {"name": "m32-evaluator"}}),
                       {"Content-Type": "application/json",
                        "Authorization": "Bearer " + credentials["PHOENIX_ADMIN_SECRET"]})
        response = client.getresponse()
        if response.status != 201:
            raise RuntimeError(f"Key provisioning failed with HTTP {response.status}")
        with key.open("x") as file:
            file.write(json.load(response)["data"]["key"])
        client.close()
    print("Phoenix ready on loopback HTTP 16231 and gRPC 16232")


if __name__ == "__main__":
    start(Path(sys.argv[1]).resolve())
