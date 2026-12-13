"""Single dispatch adapter for a released public view. Loaded inside the dedicated process."""

if __name__ != "__main__":
    import json
    from pathlib import Path
    from time import monotonic

    import httpx

    from labs.m1_closure.sender import inspect_envelope, read_key
    from .canary_policy import checksum, require_release
    from .provider import BASE, PROFILES, propose, unique_fields


def post_before_deadline(client: httpx.Client, endpoint: str, content: bytes, headers: dict,
                         seconds: float) -> httpx.Response:
    """HTTPX timeouts apply per phase. Give this child a total deadline before the parent watchdog."""
    import signal

    def expire(*_):
        raise httpx.ReadTimeout("sender deadline")

    previous = signal.signal(signal.SIGALRM, expire)
    try:
        signal.setitimer(signal.ITIMER_REAL, seconds)
        return client.post(endpoint, content=content, timeout=seconds, headers=headers)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def send_once(arm: str, view: dict, cutoff: float, permit, *, source: Path | None = None, substitute=None) -> dict:
    """The SDK checks the full body before this transport sees a wire. A substitute has no key."""
    model, level = PROFILES[arm]
    endpoint = f"{BASE}/v1beta/models/{model}:generateContent"
    network = dict(stage="sdk", http_status=None, audit=None, retry_after=None)
    attempts = 0
    finish = None

    def dispatch(wire: httpx.Request) -> httpx.Response:
        nonlocal attempts, finish
        body = json.loads(wire.content, object_pairs_hook=unique_fields)
        config = body["generationConfig"]
        require_release(wire.method == "POST" and str(wire.url) == endpoint and attempts == 0
                        and config["thinkingConfig"] == {"thinking_level": level}
                        and config["maxOutputTokens"] == 16384)
        proof = dict(request_sha256=checksum(body), config_sha256=checksum(config),
                     wire_bytes=len(wire.content), view_sha256=checksum(view))
        require_release(permit(proof) and monotonic() < cutoff)
        headers = {"Content-Type": "application/json"}
        if source is not None:
            require_release(substitute is None)
            network["stage"] = "credential"
            headers["x-goog-api-key"] = read_key(source)
            transport = httpx.HTTPTransport(retries=0, trust_env=False)
        else:
            require_release(type(substitute) is httpx.MockTransport)
            transport = substitute
        with httpx.Client(transport=transport, trust_env=False, follow_redirects=False) as client:
            remaining = cutoff - monotonic() - 0.25
            require_release(remaining > 0)
            attempts += 1
            network["stage"] = "delivery_unknown"
            try:
                response = post_before_deadline(client, endpoint, wire.content, headers, remaining)
            except httpx.TimeoutException:
                network["stage"] = "timeout"
                raise
            except httpx.ConnectError:
                network["stage"] = "connection"
                raise
        network.update(stage="http", http_status=response.status_code)
        if response.status_code == 429:
            retry = response.headers.get("Retry-After", "")
            if retry.isdecimal() and len(retry) <= 8:
                network["retry_after"] = int(retry)
        if response.status_code == 200:
            network["stage"] = "response"
            finish = "UNKNOWN"
            try:
                response, network["audit"] = inspect_envelope(response, model=model)
                candidate, = json.loads(response.read(), object_pairs_hook=unique_fields)["candidates"]
                reason = candidate.get("finishReason")
                if reason in {"STOP", "MAX_TOKENS", "SAFETY", "RECITATION",
                              "BLOCKLIST", "PROHIBITED_CONTENT", "OTHER"}:
                    finish = reason
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
                # The untouched provider bytes must still pass the strict parser.
                pass
        return response

    proposal = propose(arm, view, cutoff, wire=httpx.MockTransport(dispatch))
    proposal.update(finish_reason=finish, mock_sends=attempts if source is None else 0,
                    live_sends=attempts if source is not None else 0)
    return dict(proposal=proposal, transport=network)


def serve(source: Path | None) -> None:
    """No ledger, other arms' replies or scoring material crosses this pipe."""
    def confirm(proof: dict) -> bool:
        print(json.dumps(proof), flush=True)
        return json.loads(input()) == {"permit": proof["request_sha256"]}

    print("ready", flush=True)
    for line in sys.stdin:
        arm, view, deadline = json.loads(line)
        substitute = None
        if source is None:
            substitute = httpx.MockTransport(lambda _: synthetic_reply(PROFILES[arm][0], view))
        reply = send_once(arm, view, deadline, confirm, source=source, substitute=substitute)
        print(json.dumps(reply), flush=True)
