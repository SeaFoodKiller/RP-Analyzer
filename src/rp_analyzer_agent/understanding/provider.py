"""One-shot Gemini extraction. Caller owns scope, metering and publication."""

import json
from time import monotonic

import httpx

from .contract import Candidates, Visible, approve_payload, canonical, digest, locate
from .prompt import RESPONSE, prompt

ORIGIN = "https://generativelanguage.googleapis.com"
MODEL = "gemini-3.8-flash"
SDK = "3.6.1"
TIMEOUT = 60
CONFIG = dict(temperature=0.2, maxOutputTokens=4096, responseMimeType="application/json",
              responseJsonSchema=RESPONSE, thinkingConfig=dict(thinking_level="LOW"))


def request_body(arm, visible: Visible):
    approve_payload(visible)
    return dict(systemInstruction=dict(role="user", parts=[dict(text=prompt(arm))]),
                contents=[dict(role="user", parts=[dict(text=canonical(visible.model_dump()).decode())])],
                generationConfig=CONFIG)


def strict_json(raw):
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("Duplicate key")
        return dict(pairs)
    return json.loads(raw, object_pairs_hook=unique)


def conflicting(raw):
    # Detection precedes normal parsing, including duplicate keys and malformed usage.
    pairs = json.loads(raw, object_pairs_hook=tuple)
    if not isinstance(pairs, tuple):
        return True
    models = [v for k, v in pairs if k == "modelVersion"]
    return models != [MODEL] or any(v != "google" for k, v in pairs if k == "provider")


class Dispatch(httpx.BaseTransport):
    def __init__(self, wire, key, body, before_send):
        self.wire, self.key, self.body, self.before_send = wire, key, body, before_send
        self.sent, self.entered, self.conflict = False, False, False
        self.error = None
        self.status = self.envelope = self.retry_after = None

    def handle_request(self, request):
        endpoint = f"{ORIGIN}/v1beta/models/{MODEL}:generateContent"
        if (self.entered or request.method != "POST" or str(request.url) != endpoint
                or request.headers["host"] != request.url.netloc.decode()
                or request.headers.get_list("x-goog-api-key") != [self.key]
                or canonical(strict_json(request.content)) != canonical(self.body)):
            raise ValueError("Request outside pinned profile")
        self.entered = True
        self.before_send()
        self.sent = True
        reply = self.wire.handle_request(request)
        reply.request = request
        self.status = reply.status_code
        self.retry_after = reply.headers.get("retry-after")
        if reply.status_code != 200:
            raw = reply.read()
            try:
                msg = strict_json(raw)["error"]["message"].lower()
                self.error = next((word for word in (
                    "api key", "quota", "expired", "invalid argument", "thinking", "schema",
                    "complex", "too many states", "region", "location", "not supported", "billing",
                    "temperature", "token", "model") if word in msg), "other")
            except (ValueError, AttributeError, TypeError, KeyError):
                self.error = "unclassified"
        if reply.status_code == 200:
            raw = reply.read()
            self.conflict = conflicting(raw)
            if not self.conflict:
                self.envelope = strict_json(raw)
            if self.conflict:
                raise ValueError("Identity changed")
        return reply

    def close(self):
        self.wire.close()


def call_sdk(client, body, key):
    from google import genai
    from google.genai import types

    if genai.__version__ != SDK:
        raise ValueError("SDK mismatch")
    http = types.HttpOptions(httpx_client=client, async_client_args={"trust_env": False},
                             base_url=ORIGIN, api_version="v1beta", timeout=TIMEOUT*1000,
                             retry_options=types.HttpRetryOptions(attempts=1))
    config = types.GenerateContentConfig(
        system_instruction=body["systemInstruction"]["parts"][0]["text"],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        automatic_continuation=False, temperature=CONFIG["temperature"],
        max_output_tokens=CONFIG["maxOutputTokens"], response_mime_type=CONFIG["responseMimeType"],
        response_json_schema=RESPONSE, thinking_config=types.ThinkingConfig(**CONFIG["thinkingConfig"]))
    with genai.Client(api_key=key, vertexai=False, http_options=http) as sdk:
        sdk.models.generate_content(model=MODEL, contents=body["contents"][0]["parts"][0]["text"], config=config)


def empty_receipt():
    return dict(calls=0, model_ms=0, outcome="OK", reason="", model_revision="OFF",
                input_tokens=None, output_tokens=None, thinking_tokens=None, cached_tokens=None,
                total_tokens=None, cost_usd=None, halt=False, raw=[])


def meter(envelope, receipt):
    usage = envelope.get("usageMetadata", {})
    if not isinstance(usage, dict):
        return False
    for key, name in (("promptTokenCount", "input_tokens"), ("candidatesTokenCount", "output_tokens"),
                      ("thoughtsTokenCount", "thinking_tokens"), ("cachedContentTokenCount", "cached_tokens"),
                      ("totalTokenCount", "total_tokens")):
        if key in usage:
            if type(usage[key]) is not int or usage[key] < 0:
                return False
            receipt[name] = usage[key]
    total, sent = receipt["total_tokens"], receipt["input_tokens"]
    return (sent is not None and total is not None and sent > 0
            and sent + (receipt["output_tokens"] or 0) + (receipt["thinking_tokens"] or 0) <= total
            and (receipt["cached_tokens"] or 0) <= sent)


def observations(envelope, visible):
    candidates = envelope.get("candidates", [])
    if not candidates and envelope.get("promptFeedback", {}).get("blockReason"):
        return "REFUSED", "blocked", []
    choice, = candidates
    if choice["finishReason"] != "STOP":
        if choice["finishReason"] == "MAX_TOKENS":
            return "INVALID", "truncated", []
        return "REFUSED", "refused", []
    content = choice["content"]
    part, = content["parts"]
    if (content.get("role") != "model" or part.keys() - {"text", "thought", "thoughtSignature"}
            or part.get("thought") or not isinstance(part.get("text"), str)):
        return "INVALID", "unsupported_output", []
    facts = Candidates.model_validate(strict_json(part["text"])).facts
    raw = [locate(f, visible.texts()) for f in facts]
    if not raw:
        return "INVALID", "empty", []
    invalid = any(e["start"] < 0 for f in raw for e in f["evidence"])
    return ("PARTIAL", "invalid_reference", raw) if invalid else ("OK", "", raw)


def generate(visible, arm, key, before_send, *, wire=None):
    """The transport owns the final send decision. Never log an SDK exception."""
    body = request_body(arm, visible)
    transport = Dispatch(wire or httpx.HTTPTransport(retries=0, trust_env=False), key, body, before_send)
    result = empty_receipt() | dict(request_sha256=digest(body), model_revision="UNOBSERVED")
    started = monotonic()
    failure = None
    try:
        with httpx.Client(transport=transport, trust_env=False, follow_redirects=False, timeout=TIMEOUT) as client:
            call_sdk(client, body, key)
    except (TimeoutError, httpx.TimeoutException):
        failure = "TIMEOUT"
    except Exception:
        failure = "ERROR"
    result.update(calls=int(transport.sent), http_status=transport.status,
                  model_ms=round((monotonic()-started)*1000))
    if transport.conflict:
        return result | dict(outcome="INVALID", reason="model_identity", halt=True)
    if not transport.sent:
        return result | dict(outcome="UNSENT", reason="dispatch_blocked", halt=True)
    if transport.status is None:
        return result | dict(outcome="TIMEOUT" if failure == "TIMEOUT" else "UNKNOWN",
                             reason="delivery_unknown", halt=True)
    if transport.status != 200:
        wait = transport.retry_after
        return result | dict(outcome="ERROR", reason="http_error", halt=True, provider_class=transport.error,
                             retry_after=wait if wait and len(wait) <= 10 and wait.isascii() and wait.isdigit() else None)
    if transport.envelope is None:
        return result | dict(outcome="INVALID", reason="missing_identity", halt=True)
    result["model_revision"] = MODEL
    if not meter(transport.envelope, result):
        return result | dict(outcome="INVALID", reason="usage", halt=True)
    try:
        if failure:
            return result | dict(outcome="INVALID", reason="sdk")
        outcome, reason, raw = observations(transport.envelope, visible)
        return result | dict(outcome=outcome, reason=reason, raw=raw)
    except (KeyError, TypeError, ValueError, IndexError, AttributeError, RecursionError):
        return result | dict(outcome="INVALID", reason="schema")
