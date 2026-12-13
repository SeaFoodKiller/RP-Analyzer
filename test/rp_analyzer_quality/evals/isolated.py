"""Separate the installed candidate from data ownership and all evaluation code."""

import json
from pathlib import Path
from threading import Timer
import subprocess
import sys
import time

from .offline import IsolationUnavailable, LINUX_LAUNCHER, ROOT, SANDBOX
from .source import OfflineSource

BRIDGE = Path(__file__).with_name("worker.py")


def isolated_command(python: Path, program: str) -> list[str]:
    # Deny by default. The interpreter, system libraries and a fresh install are readable.
    runtime = python.parent.parent.resolve()
    interpreter = Path(sys.base_prefix).resolve()
    if ROOT in runtime.parents or runtime == ROOT or not (runtime / "pyvenv.cfg").is_file():
        raise ValueError("An installed wheel outside the checkout is required")
    if sys.platform == "linux":
        return [str(python), "-I", "-B", "-S", "-u", "-c", LINUX_LAUNCHER.read_text(), "worker", program]
    if sys.platform != "darwin" or not Path(SANDBOX).is_file():
        raise IsolationUnavailable("worker_isolation_unavailable")
    profile = f"""
    (version 1)
    (deny default)
    (allow process-exec sysctl-read mach-lookup file-read-metadata)
    (allow file-read* (subpath "/System") (subpath "/usr/lib") (subpath "/usr/share")
        (subpath "/private/var/db/timezone") (subpath "/private/var/db/dyld")
        (literal "/") (subpath "/private/preboot") (subpath "/Library/Apple")
        (subpath "/dev") (subpath {json.dumps(str(interpreter))}) (subpath {json.dumps(str(runtime))}))
    (deny network*)
    """
    return [SANDBOX, "-p", profile, str(python), "-I", "-B", "-u", "-c", program]


# Run separately from the trial so no host locator is included in the candidate task.
PREFLIGHT = """
import errno, importlib.util, json, os, pathlib, socket, sys
for name in json.loads(input()):
    try:
        open(name, "rb")
    except PermissionError as error:
        assert error.errno in (errno.EPERM, errno.EACCES)
    else:
        raise SystemExit(11)
del name
try:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
except PermissionError:
    pass
else:
    raise SystemExit(12)
assert not any(k.startswith(("GEMINI", "LANGCHAIN", "LANGSMITH", "RP_", "OTEL_")) for k in os.environ)
assert importlib.util.find_spec("phoenix") is None
import rp_analyzer_agent
assert pathlib.Path(rp_analyzer_agent.__file__).resolve().is_relative_to(pathlib.Path(sys.prefix).resolve())
from langgraph.graph import StateGraph
print("isolated")
"""


def preflight(python: Path, evaluator_canary: Path) -> None:
    markers = [ROOT / "AGENTS.md", BRIDGE, evaluator_canary]
    if any(not path.is_file() or path.stat().st_size == 0 for path in markers):
        raise IsolationUnavailable("missing_isolation_canary")
    run = subprocess.run(isolated_command(python, PREFLIGHT), cwd=python.parent.parent,
                         env={}, input=json.dumps([str(p.resolve()) for p in markers]),
                         text=True, capture_output=True, timeout=30)
    if run.returncode or run.stdout.strip() != "isolated":
        failures = {11: "worker_file_readable", 12: "worker_socket_allowed",
                    20: "worker_seccomp_unavailable", 21: "worker_landlock_unavailable"}
        raise IsolationUnavailable(failures.get(run.returncode, "worker_preflight_failed"))


def run_candidate(python: Path, source: OfflineSource) -> dict:
    """Only the parent sees the fixture. One dynamic read crosses the pipe at a time."""
    deadline = time.monotonic() + source.limits["seconds"]
    task = {"request": source.request, "limits": source.limits}
    command = isolated_command(python, BRIDGE.read_text())
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, cwd=python.parent.parent,
                          env={}) as process:
        # A partial line can block both stdin and stdout. Enforce the whole-trial deadline.
        watchdog = Timer(max(0, deadline - time.monotonic()), process.kill)
        watchdog.start()
        try:
            response = task
            for _ in range(128):
                process.stdin.write((json.dumps(response) + "\n").encode())
                process.stdin.flush()
                raw = process.stdout.readline(1_000_000)
                if time.monotonic() >= deadline:
                    raise TimeoutError
                if not raw:
                    if process.wait(timeout=1) == 10:
                        raise PermissionError("Prohibited external call")
                    raise ValueError("Worker did not produce a report")
                message = json.loads(raw)
                if set(message) == {"result"}:
                    if process.wait(timeout=max(0, deadline - time.monotonic())) != 0:
                        raise ValueError("Worker did not exit cleanly")
                    return message["result"]
                if set(message) == {"permission"}:
                    response = {"allowed": source.permitted(message["permission"])}
                elif set(message) == {"operation", "itemId"}:
                    response = source.read(message["operation"], message["itemId"])
                else:
                    raise PermissionError("Unsupported candidate message")
            raise PermissionError("Protocol limit exceeded")
        finally:
            watchdog.cancel()
            if process.poll() is None:
                process.kill()
