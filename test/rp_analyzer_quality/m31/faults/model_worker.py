"""Run M3.0's single-worker interruption script with a local substitute for Gemini."""

from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import socket
import sys

import httpx

from rp_analyzer_agent.understanding import provider


def loopback_only(event, args):
    if event == "socket.getaddrinfo" and args[0] not in ("127.0.0.1", "::1", None):
        raise PermissionError("No external resolution in service fault tests")
    if event == "socket.connect" and args[0].family in (socket.AF_INET, socket.AF_INET6):
        if args[1][0] not in ("127.0.0.1", "::1"):
            raise PermissionError("No external connections in service fault tests")


def answer(request: httpx.Request) -> httpx.Response:
    """Record only the payload fingerprint. No request text or headers go to disk."""
    with Path(os.environ["MOCK_JOURNAL"]).open("a") as journal:
        print(sha256(request.content).hexdigest(), file=journal, flush=True)
    candidate = dict(role="actual", subject="ACCT-09", value="800", unit="HKD", phase="",
                     evidence=[dict(ref="s1", quote="ACCT-09 expected 900 HKD actual 800 HKD")])
    part = dict(text=json.dumps(dict(facts=[candidate])))
    choice = dict(finishReason="STOP", content=dict(role="model", parts=[part]))
    return httpx.Response(200, json=dict(
        modelVersion=provider.MODEL, candidates=[choice],
        usageMetadata=dict(promptTokenCount=100, candidatesTokenCount=20, totalTokenCount=120),
    ))


if __name__ == "__main__":
    sys.addaudithook(loopback_only)
    # dispatch.extract passes wire=None explicitly. Replace the default
    # transport factory, keeping the actual SDK and send gate untouched.
    httpx.HTTPTransport = lambda **kwargs: httpx.MockTransport(answer)
    sys.argv.pop(0)
    runpy.run_path(sys.argv[0], run_name="__main__")
