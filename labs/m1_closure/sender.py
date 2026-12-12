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
    from test.rp_analyzer_quality.evals.experiments.m14.provider import inspect_reply, propose, synthetic_reply, unique_fields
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


def inspect_envelope(response: httpx.Response, *, model: str = "gemini-3.8-flash") -> tuple[httpx.Response, dict]:
    """Keep the original verdict. Ignore only documented passive metadata on this probe."""
    import base64
    body = json.loads(response.read(), object_pairs_hook=unique_fields)
    require_release(isinstance(body, dict))
    receipt = {"model": model}
    strict = inspect_reply(response, receipt)
    usage = body.get("usageMetadata")
    counts = {}
    for label, field in (("input", "promptTokenCount"), ("candidate", "candidatesTokenCount"),
                         ("thought", "thoughtsTokenCount"), ("total", "totalTokenCount")):
        value = usage.get(field) if isinstance(usage, dict) else None
        counts[label] = value if type(value) is int and 0 <= value <= 2**31 else None
    audit = dict(strict=strict, projected=None, signature=False, model_status=False,
                 token_fields=counts, applied=False)
    if strict != "INVALID" or not receipt.get("schema_checked"):
        return response, audit
    candidate, = body["candidates"]
    content = candidate.get("content", {})
    parts = content.get("parts") if isinstance(content, dict) else None
    if not isinstance(parts, list) or len(parts) != 1 or not isinstance(parts[0], dict):
        return response, audit
    part = parts[0]
    if "thoughtSignature" in part:
        blob = part["thoughtSignature"]
        if type(blob) is not str or not 0 < len(blob) <= 131072:
            return response, audit
        try:
            if base64.b64encode(base64.b64decode(blob, validate=True)).decode() != blob:
                return response, audit
        except ValueError:
            return response, audit
        del part["thoughtSignature"]
        audit["signature"] = True
    if "modelStatus" in body:
        lifecycle = body["modelStatus"]
        if lifecycle != {"modelStage": "STABLE"}:
            return response, audit
        del body["modelStatus"]
        audit["model_status"] = True
    if not (audit["signature"] or audit["model_status"]):
        return response, audit
    projected = httpx.Response(200, json=body)
    audit["projected"] = inspect_reply(projected, {"model": model})
    if audit["projected"] == "OK":
        audit["applied"] = True
        return projected, audit
    return response, audit


def run_sender() -> None:
    request = json.loads(input())
    view, stop = request["view"], request["cutoff"]
    live = request["mode"] == "live"
    sends = 0
    finish = None
    stage = "sdk"
    http_status = None
    audit = None

    def dispatch(wire: httpx.Request) -> httpx.Response:
        nonlocal sends, finish, stage, http_status, audit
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
                response, audit = inspect_envelope(response)
                candidate, = json.loads(response.read(), object_pairs_hook=unique_fields)["candidates"]
                reason = candidate.get("finishReason")
                finish = reason if reason in {"STOP", "MAX_TOKENS", "SAFETY", "RECITATION",
                                              "BLOCKLIST", "PROHIBITED_CONTENT", "OTHER"} else "UNKNOWN"
            except (ValueError, KeyError, TypeError, AttributeError):
                finish = "UNKNOWN"
        return response

    proposal = propose("B1", view, stop, wire=httpx.MockTransport(dispatch))
    proposal.update(finish_reason=finish, mock_sends=0 if live else sends, live_sends=sends if live else 0)
    print(json.dumps(dict(proposal=proposal, stage=stage, http_status=http_status, audit=audit)), flush=True)
