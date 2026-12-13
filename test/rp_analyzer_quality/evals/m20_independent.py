"""Explicit Linux development control. Requires a container with a non-loopback address."""

import errno
import ipaddress
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory

from .isolated import isolated_command
from .offline import ROOT, isolated_build_command, prepare_candidate


# Ask the kernel directly, independently of the worker's Python audit hook.
CONNECT = """
import json, socket
host, port = json.loads(input())
try:
    with socket.create_connection((host, port), timeout=2):
        print("connected")
except OSError as exc:
    print(exc.errno)
"""
WORKER = """
import os, pathlib, sys
import rp_analyzer_agent
from langgraph.graph import StateGraph
root = pathlib.Path(sys.prefix).resolve()
print(pathlib.Path(rp_analyzer_agent.__file__).resolve().is_relative_to(root))
print("RP_SAMPLE_KEY" not in os.environ)
print(input() == "assigned-task")
for path in json.loads(input()):
    try:
        pathlib.Path(path).read_bytes()
        print("readable")
    except OSError as exc:
        print(exc.errno)
"""


def prove_reachable(listener: socket.socket) -> None:
    with socket.create_connection(listener.getsockname(), timeout=2) as client:
        peer, address = listener.accept()
        with peer:
            if address != client.getsockname():
                raise AssertionError("Unexpected connection to the test listener")


def verify_boundaries(work: Path, listener: socket.socket) -> dict:
    python, wheel = prepare_candidate(work, public_dev=True)
    runtime = python.parent.parent
    answer = work / "synthetic-reference"
    secret = work / "synthetic-key"
    answer.write_bytes(b"harmless-answer")
    secret.write_bytes(os.environ["RP_SAMPLE_KEY"].encode())
    markers = [answer, secret, ROOT / "test/rp_analyzer_quality/evals/rubrics/public.py"]
    if not all(marker.read_bytes() for marker in markers):
        raise AssertionError("Evaluator control missing")
    endpoint = json.dumps(listener.getsockname()) + "\n"
    denials = {}
    for scope in ("build", "worker"):
        if scope == "build":
            command = isolated_build_command([sys.executable, "-I", "-B", "-S", "-c", CONNECT])
            task = endpoint
        else:
            command = isolated_command(python, CONNECT + WORKER)
            task = endpoint + "assigned-task\n" + json.dumps(list(map(str, markers))) + "\n"
        prove_reachable(listener)
        child = subprocess.run(command, input=task, cwd=runtime, timeout=30,
                               env={}, text=True, capture_output=True, check=True)
        prove_reachable(listener)
        network, *observations = child.stdout.splitlines()
        codes = [network]
        if scope == "worker":
            if observations[:3] != ["True"] * 3 or len(observations) != 3 + len(markers):
                raise AssertionError("Worker input, imports or environment drift")
            codes.extend(observations[3:])
        if any(code not in {str(errno.EPERM), str(errno.EACCES)} for code in codes):
            raise AssertionError("Expected explicit denial for a reachable resource")
        denials[scope] = [errno.errorcode[int(code)] for code in codes]
    return dict(wheel=wheel, network_then_files=denials)


if __name__ == "__main__":
    if sys.platform != "linux":
        raise SystemExit("Linux container required")
    host = socket.gethostbyname(socket.gethostname())
    if ipaddress.ip_address(host).is_loopback:
        raise SystemExit("A non-loopback interface is required for this control")
    os.environ["RP_SAMPLE_KEY"] = "harmless-denial-control"
    with TemporaryDirectory() as directory, socket.socket() as listener:
        listener.bind((host, 0))
        listener.listen()
        listener.settimeout(2)
        print(json.dumps(verify_boundaries(Path(directory).resolve(), listener)))
