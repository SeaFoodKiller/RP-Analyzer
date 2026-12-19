"""One synchronous request with an independent, exact check at the final HTTP boundary."""

from collections.abc import Callable
from importlib.metadata import version
import json
from time import monotonic

import httpx

from .contract import (
    Blocked, GOOGLE, Judge, LOCAL, MODEL, Material, SCHEMA, canonical, digest, parse, require,
    validate_ratings,
)

SDK = "3.6.1"
OUTPUT = 16_384
THINKING = "MEDIUM"
TIMEOUT = 90
MOCK_KEY = "synthetic-loopback-only"


def google_body(item: Material) -> dict:
    # google-genai 3.6.1 emits snake_case for this nested field.
    return dict(
        systemInstruction=dict(role="user", parts=[dict(text=item.system)]),
        contents=[dict(role="user", parts=[dict(text=item.data)])],
        generationConfig=dict(
            maxOutputTokens=OUTPUT, responseMimeType="application/json",
            responseJsonSchema=SCHEMA, thinkingConfig=dict(thinking_level=THINKING),
        ),
    )


def company_body(judge: Judge, item: Material) -> dict:
    return dict(
        model=judge.model,
        messages=[dict(role="system", content=item.system), dict(role="user", content=item.data)],
        response_format=dict(type="json_schema", json_schema=dict(name="ratings", strict=True, schema=SCHEMA)),
    )


def identity_conflict(judge: Judge, raw: bytes) -> str | None:
    """Retain a stop signal from top-level declarations even if other fields fail strict parsing."""
    try:
        # Objects become tuples of pairs. Arrays stay lists. Never use this view to accept a reply.
        fields = json.loads(raw, object_pairs_hook=tuple, parse_int=str, parse_float=str)
    except (ValueError, RecursionError):
        return None
    if not isinstance(fields, tuple):
        return None
    if any(value != judge.provider for name, value in fields if name == "provider"):
        return "provider_identity"
    model = "modelVersion" if judge == LOCAL else "model"
    declared = [value for name, value in fields if name == model]
    if not declared or any(value != judge.model for value in declared):
        return "model_identity"
    return None


class OneRequest(httpx.BaseTransport):
    """No redirects, tool follow-up, replay or alternate host, even on an SDK retry."""

    def __init__(self, judge: Judge, item: Material, key: str, wire: httpx.BaseTransport,
                 before_send: Callable[[], None]):
        require(judge.mode == "shadow" and type(key) is str and key.strip(), "credentials")
        if judge == LOCAL:
            self.url = f"{GOOGLE}/v1beta/models/{MODEL}:generateContent"
            self.body = google_body(item)
            self.auth = ("x-goog-api-key", key)
        else:
            require(key == MOCK_KEY, "mock_credentials")
            self.url = judge.endpoint + "/chat/completions"
            self.body = company_body(judge, item)
            self.auth = ("authorization", f"Bearer {MOCK_KEY}")
        self.judge = judge
        self.identity_error = None
        self.wire = wire
        self.before_send = before_send
        self.entries = 0
        self.dispatched = False
        self.status_code = None
        self.envelope = None

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.entries += 1
        require(self.entries == 1 and request.method == "POST" and str(request.url) == self.url
                and request.headers["host"] == request.url.netloc.decode()
                and request.headers.get_list(self.auth[0]) == [self.auth[1]]
                and canonical(parse(request.content)) == canonical(self.body), "request_blocked")
        self.before_send()
        self.dispatched = True
        response = self.wire.handle_request(request)
        self.status_code = response.status_code
        if response.is_redirect:
            response.close()
            raise Blocked("redirect")
        if response.status_code == 200:
            # Inspect bytes before SDK parsing can merge duplicate fields or coerce types.
            response.request = request
            raw = response.read()
            self.identity_error = identity_conflict(self.judge, raw)
            if self.identity_error:
                raise Blocked(self.identity_error)
            self.envelope = parse(raw)
        return response

    def close(self) -> None:
        self.wire.close()


def generate_once(http: httpx.Client, key: str, item: Material) -> None:
    from google import genai
    from google.genai import types

    require(genai.__version__ == SDK, "sdk_version")
    options = types.HttpOptions(
        httpx_client=http, async_client_args={"trust_env": False}, base_url=GOOGLE, api_version="v1beta",
        timeout=TIMEOUT * 1000, retry_options=types.HttpRetryOptions(attempts=1),
    )
    config = types.GenerateContentConfig(
        system_instruction=item.system,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        automatic_continuation=False, max_output_tokens=OUTPUT, response_mime_type="application/json",
        response_json_schema=SCHEMA, thinking_config=types.ThinkingConfig(thinking_level=THINKING),
    )
    with genai.Client(api_key=key, vertexai=False, http_options=options) as client:
        client.models.generate_content(model=MODEL, contents=item.data, config=config)


def read_usage(response: dict, receipt: dict, google: bool) -> None:
    if google:
        usage = response.get("usageMetadata", {})
        names = ("promptTokenCount", "candidatesTokenCount", "thoughtsTokenCount", "totalTokenCount")
    else:
        usage = response.get("usage", {})
        names = ("prompt_tokens", "completion_tokens", "reasoning_tokens", "total_tokens")
    require(isinstance(usage, dict), "usage")
    for key, name in zip(("input_tokens", "output_tokens", "thinking_tokens", "total_tokens"), names):
        if name in usage:
            require(type(usage[name]) is int and usage[name] >= 0, "usage")
            receipt[key] = usage[name]


def review_response(judge: Judge, item: Material, response: dict, receipt: dict) -> None:
    google = judge == LOCAL
    require(isinstance(response, dict), "envelope")
    provider_id = response.get("responseId" if google else "id")
    if isinstance(provider_id, str) and provider_id:
        receipt["response_sha256"] = digest(provider_id.encode())
    require(response.get("provider", judge.provider) == judge.provider, "provider_identity")
    require(response.get("modelVersion" if google else "model") == judge.model, "model_identity")
    read_usage(response, receipt, google)
    receipt["identity_verified"] = True
    choices = response.get("candidates" if google else "choices")
    require(isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict), "choices")
    choice = choices[0]
    if google:
        require(choice.get("finishReason") == "STOP", "incomplete")
        content = choice["content"]
        parts = content["parts"]
        require(content["role"] == "model" and isinstance(parts, list) and len(parts) == 1
                and isinstance(parts[0], dict) and parts[0].get("thought", False) is False
                and parts[0].keys() <= {"text", "thought", "thoughtSignature"}, "content")
        text = parts[0]["text"]
    else:
        message = choice["message"]
        require(choice.get("finish_reason") == "stop" and message["role"] == "assistant"
                and not any(message.get(k) for k in ("refusal", "tool_calls", "function_call")), "incomplete")
        text = message["content"]
    require(type(text) is str, "content")
    receipt["ratings"] = validate_ratings(text, item.refs)
    receipt.update(status="valid", reason=None)


def _judge_once(judge: Judge, item: Material, key: str, wire: httpx.BaseTransport,
                before_send: Callable[[], None]) -> dict:
    """Called by the ledger owner or a substitute. Never emit exceptions or raw content."""
    if judge.mode == "off":
        return dict(status="off", sent=False)
    transport = OneRequest(judge, item, key, wire, before_send)
    started = monotonic()
    receipt = dict(status="error", reason="transport", identity_verified=False, ratings=None,
                   input_tokens=None, output_tokens=None, thinking_tokens=None, total_tokens=None, cost_usd=None)
    try:
        with httpx.Client(transport=transport, trust_env=False, follow_redirects=False, timeout=TIMEOUT) as http:
            if judge == LOCAL:
                generate_once(http, key, item)
            else:
                http.post(transport.url, headers={"Authorization": f"Bearer {MOCK_KEY}"}, json=transport.body)
        require(transport.entries == 1 and transport.status_code == 200, "http_error")
        review_response(judge, item, transport.envelope, receipt)
    except (TimeoutError, httpx.TimeoutException):
        receipt.update(status="timeout", reason="timeout")
    except Blocked as exc:
        receipt["reason"] = str(exc)
    except Exception:
        # SDK/API exceptions can quote headers, raw candidate text and untrusted data.
        receipt["reason"] = "sdk_or_response" if transport.status_code == 200 else "provider_or_transport"
    if transport.identity_error:
        receipt.update(status="invalid", reason=transport.identity_error, identity_verified=False, ratings=None)
    if receipt["status"] == "error":
        if transport.status_code == 200:
            receipt["status"] = "invalid"
        elif transport.dispatched and transport.status_code is None:
            receipt["status"] = "unknown"
    return receipt | dict(
        sent=True if transport.status_code else (None if transport.dispatched else False),
        latency_ms=round((monotonic() - started) * 1000), http_status=transport.status_code,
        transport_entries=transport.entries,
    )


def runtime() -> dict:
    libraries = {name: version(name) for name in ("google-genai", "httpx", "httpcore", "pydantic", "tenacity")}
    require(libraries["google-genai"] == SDK, "sdk_version")
    return dict(libraries=libraries, thinking_level=THINKING, max_output_tokens=OUTPUT, timeout_s=TIMEOUT)
