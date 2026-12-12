"""Single SDK transport for the installed, isolated Canary process.

Loaded after the pinned provider and policy source. Only this process can
open the dedicated key file, and only after the final reservation handshake.
"""

from pathlib import Path
from time import monotonic, time as utc_now
import json
import httpx

if __name__ != "__main__":
    from .canary_policy import CONFIG_DIGEST, ENDPOINT, checksum, private_file, require_release
    from .provider import propose, synthetic_reply, unique_fields


def transmit(request: httpx.Request, path: Path, deadline: float, expires: int, mark_sent) -> httpx.Response:
    """Transfer the SDK's exact body. No env, client redirects, redirects by hand or retries."""
    private_file(path)
    credential = path.read_text().strip()
    require_release(bool(credential) and credential.isascii() and not any(c.isspace() for c in credential))
    with httpx.Client(transport=httpx.HTTPTransport(retries=0, trust_env=False),
                      trust_env=False, follow_redirects=False) as client:
        remaining = min(deadline - monotonic(), expires - utc_now())
        require_release(remaining > 0)
        mark_sent()
        return client.post(ENDPOINT, content=request.content, timeout=remaining,
                           headers={"Content-Type": "application/json", "x-goog-api-key": credential})


def run_sender() -> None:
    # The coordinator owns the original read permissions and the durable one-shot book.
    message = json.loads(input())
    view, cutoff = message["view"], message["cutoff"]
    online = message["mode"] == "live"
    attempts = 0
    finish = None

    def mark_sent():
        nonlocal attempts
        attempts += 1

    def wire(request: httpx.Request) -> httpx.Response:
        nonlocal attempts, finish
        body = json.loads(request.content, object_pairs_hook=unique_fields)
        proof = dict(request_sha256=checksum(body), config_sha256=checksum(body["generationConfig"]),
                     wire_bytes=len(request.content), view_sha256=checksum(view))
        require_release(request.method == "POST" and str(request.url) == ENDPOINT and not attempts
                        and proof["config_sha256"] == CONFIG_DIGEST and monotonic() < cutoff)
        print(json.dumps(proof), flush=True)
        approval = json.loads(input())
        require_release(approval["request"] == proof["request_sha256"] and monotonic() < cutoff)
        if online:
            require_release(approval["mode"] == "live" and utc_now() < approval["expires"])
            response = transmit(request, Path(message["dedicated_file"]), cutoff, approval["expires"], mark_sent)
        else:
            require_release(approval["mode"] == "mock")
            attempts += 1
            response = synthetic_reply("gemini-3.8-flash", view)
        if response.status_code == 200:
            try:
                candidate, = json.loads(response.read(), object_pairs_hook=unique_fields)["candidates"]
                reason = candidate.get("finishReason")
                finish = reason if reason in {"STOP", "MAX_TOKENS", "SAFETY", "RECITATION",
                                              "BLOCKLIST", "PROHIBITED_CONTENT", "OTHER"} else "UNKNOWN"
            except (ValueError, KeyError, TypeError, AttributeError):
                finish = "UNKNOWN"
        return response

    receipt = propose("B1", view, cutoff, wire=httpx.MockTransport(wire))
    receipt.update(finish_reason=finish, mock_sends=0 if online else attempts,
                   live_sends=attempts if online else 0)
    print(json.dumps(receipt), flush=True)
