"""C.2 restricted sender. Loaded with the frozen provider and policy helpers."""

from pathlib import Path
import os
import stat
import time

if __name__ != "__main__":
    import json
    import re
    import httpx
    from time import monotonic
    from test.rp_analyzer_quality.evals.experiments.m14.provider import propose, synthetic_reply, unique_fields
    from test.rp_analyzer_quality.evals.experiments.m14.canary_policy import (
        ENDPOINT, CONFIG_DIGEST, checksum, require_release,
    )


def read_key(source: Path) -> str:
    """Read only the approved literal assignment. Never source a shell or export a value."""
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require_release(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid())
        entries = [line.split(b"=", 1)[1].strip() for line in stream
                   if re.match(rb"^\s*(?:export\s+)?GEMINI_API_KEY\s*=", line)]
    require_release(len(entries) == 1)
    value = re.fullmatch(rb"""(['"]?)([A-Za-z0-9._-]{25,192})\1(?:\s+#.*)?""", entries[0])
    require_release(value is not None)
    return value[2].decode("ascii")


def run_sender() -> None:
    request = json.loads(input())
    view, stop = request["view"], request["cutoff"]
    live = request["mode"] == "live"
    sends = 0
    finish = None
    stage = "sdk"
    http_status = None

    def dispatch(wire: httpx.Request) -> httpx.Response:
        nonlocal sends, finish, stage, http_status
        body = json.loads(wire.content, object_pairs_hook=unique_fields)
        proof = dict(request_sha256=checksum(body), config_sha256=checksum(body["generationConfig"]),
                     wire_bytes=len(wire.content), view_sha256=checksum(view))
        require_release(wire.method == "POST" and str(wire.url) == ENDPOINT and sends == 0
                        and proof["config_sha256"] == CONFIG_DIGEST and monotonic() < stop)
        print(json.dumps(proof), flush=True)
        permission = json.loads(input())
        require_release(permission["request"] == proof["request_sha256"]
                        and permission["mode"] == request["mode"] and monotonic() < stop)
        if live:
            stage = "credential"
            source = Path(request["source"])
            key = read_key(source)
            stage = "tls"
            with httpx.Client(transport=httpx.HTTPTransport(retries=0, trust_env=False),
                              trust_env=False, follow_redirects=False) as client:
                remaining = min(stop - monotonic(), permission["expires"] - time.time())
                require_release(remaining > 0)
                stage = "transport"
                sends += 1
                try:
                    response = client.post(ENDPOINT, content=wire.content, timeout=remaining,
                                           headers={"Content-Type": "application/json", "x-goog-api-key": key})
                except httpx.ConnectError:
                    stage = "connection"
                    raise
                except httpx.TimeoutException:
                    stage = "timeout"
                    raise
        else:
            sends += 1
            response = synthetic_reply("gemini-3.8-flash", view)
        http_status = response.status_code
        stage = "http"
        if http_status == 200:
            stage = "response"
            try:
                candidate, = json.loads(response.read(), object_pairs_hook=unique_fields)["candidates"]
                reason = candidate.get("finishReason")
                finish = reason if reason in {"STOP", "MAX_TOKENS", "SAFETY", "RECITATION",
                                              "BLOCKLIST", "PROHIBITED_CONTENT", "OTHER"} else "UNKNOWN"
            except (ValueError, KeyError, TypeError, AttributeError):
                finish = "UNKNOWN"
        return response

    proposal = propose("B1", view, stop, wire=httpx.MockTransport(dispatch))
    proposal.update(finish_reason=finish, mock_sends=0 if live else sends, live_sends=sends if live else 0)
    print(json.dumps(dict(proposal=proposal, stage=stage, http_status=http_status)), flush=True)
