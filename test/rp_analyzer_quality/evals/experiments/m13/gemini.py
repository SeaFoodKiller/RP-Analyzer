"""One non-streaming generation. Mock and real attempts share the SDK boundary."""

import json
import os
from pathlib import Path
import re
import signal
from time import monotonic
from uuid import uuid4

import httpx
from google import genai
from google.genai import errors, types

from .samples import SAMPLE

ENDPOINT = "https://generativelanguage.googleapis.com"
R1_MODEL = "gemini-3.8-flash"
MAX_OUTPUT_TOKENS = 16_384
RESERVATION = Path(__file__).resolve().parents[5] / "artifacts/m13/gemini-r1.attempt"
PROMPT_VERSION = "status-v1"
PROMPT = "Extract the expected and actual states as short strings. Return only JSON.\n" + SAMPLE
SCHEMA = {
    "type": "object",
    "properties": {"expected": {"type": "string"}, "actual": {"type": "string"}},
    "required": ["expected", "actual"],
    "additionalProperties": False,
}


def unique_fields(pairs: list[tuple]) -> dict:
    """Reject duplicate JSON keys before a later value could hide the first."""
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate field")
    return fields


class OneGeneration(httpx.BaseTransport):
    """Charge before handing off, including ambiguous failures. Never follow a redirect."""

    def __init__(self, model: str, wire: httpx.BaseTransport):
        self.model = model
        self.wire = wire
        self.requests = 0
        self.entries = 0

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.entries += 1
        target = f"{ENDPOINT}/v1beta/models/{self.model}:generateContent"
        historical_mock = self.model == "gemini-2.5-flash" and isinstance(self.wire, httpx.MockTransport)
        if (self.entries != 1 or (self.model != R1_MODEL and not historical_mock) or request.method != "POST"
                or str(request.url) != target):
            raise ValueError("Unexpected generation request")
        expected = {
            "contents": [{"parts": [{"text": PROMPT}], "role": "user"}],
            "generationConfig": {
                "maxOutputTokens": MAX_OUTPUT_TOKENS, "responseMimeType": "application/json",
                "responseJsonSchema": SCHEMA,
            },
        }
        payload = json.loads(request.content, object_pairs_hook=unique_fields)
        # Compare JSON types too. Python equates false with zero.
        if json.dumps(payload, sort_keys=True) != json.dumps(expected, sort_keys=True):
            raise ValueError("Unexpected generation payload")
        self.requests += 1
        response = self.wire.handle_request(request)
        if response.is_redirect:
            response.close()
            raise ValueError("Redirect refused")
        return response

    def close(self) -> None:
        self.wire.close()


def valid_status_pair(text: str) -> bool:
    """Reject extra or duplicate keys, blank values, coercion and long strings."""
    try:
        pair = json.loads(text, object_pairs_hook=unique_fields)
        return (isinstance(pair, dict) and set(pair) == {"expected", "actual"}
                and all(type(value) is str and value.strip() and len(value) <= 64
                        for value in pair.values()))
    except (ValueError, TypeError, RecursionError):
        return False


def generate(transport: OneGeneration, key: str) -> dict:
    """Discard content and exceptions. Only return bounded metadata."""
    start = monotonic()
    receipt = dict(status="FAILED", schema_checked=False, schema_valid=None, finish_reason=None,
                   usage=None, model_version=None, provider_id_present=False)
    try:
        with httpx.Client(transport=transport, trust_env=False, follow_redirects=False) as http:
            options = types.HttpOptions(
                httpx_client=http, base_url=ENDPOINT, api_version="v1beta",
                timeout=30_000, retry_options=types.HttpRetryOptions(attempts=1),
            )
            config = types.GenerateContentConfig(
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                automatic_continuation=False, max_output_tokens=MAX_OUTPUT_TOKENS,
                response_mime_type="application/json", response_json_schema=SCHEMA,
            )
            with genai.Client(api_key=key, vertexai=False, http_options=options) as client:
                result = client.models.generate_content(model=transport.model, contents=PROMPT, config=config)
        receipt["provider_id_present"] = bool(result.response_id)
        if re.fullmatch(r"gemini-[0-9]{1,2}\.[0-9]{1,2}-flash(?:-[0-9]{3})?", result.model_version or ""):
            receipt["model_version"] = result.model_version
        if usage := result.usage_metadata:
            receipt["usage"] = dict(prompt_tokens=usage.prompt_token_count,
                                    candidate_tokens=usage.candidates_token_count,
                                    thought_tokens=usage.thoughts_token_count,
                                    total_tokens=usage.total_token_count)
        candidates = result.candidates or []
        if len(candidates) == 1 and candidates[0].finish_reason:
            code = candidates[0].finish_reason.value
            if code in {"STOP", "MAX_TOKENS", "SAFETY", "RECITATION", "CONTINUATION", "OTHER"}:
                receipt["finish_reason"] = code
        if receipt["finish_reason"] == "STOP":
            valid = valid_status_pair(result.text or "")
            receipt.update(schema_checked=True, schema_valid=valid, status="OK" if valid else "INVALID")
        else:
            receipt["status"] = "INCOMPLETE"
    except (httpx.TimeoutException, TimeoutError):
        receipt["status"] = "TIMEOUT"
    except errors.APIError as error:
        if type(error.code) is int and 400 <= error.code <= 599:
            receipt["http_status"] = error.code
        receipt["status"] = "DENIED" if error.code in (401, 403) else "FAILED"
    except Exception:
        # SDK and transport errors may quote credentials, request bodies and URLs.
        receipt["status"] = "FAILED" if transport.requests else "BLOCKED"
    if transport.entries != 1 or transport.requests != 1:
        receipt["status"] = "FAILED" if transport.requests else "BLOCKED"
    return receipt | dict(requests=transport.requests, elapsed_ms=round((monotonic() - start) * 1000))


def reserve(path: Path, call_id: str) -> None:
    """A timeout, crash or indeterminate send never releases this exclusive reservation."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("x", encoding="ascii") as marker:
        marker.write(call_id + "\n")
        marker.flush()
        os.fsync(marker.fileno())


def live_once(model: str, key: str) -> dict:
    """Only called by the designated executor from the clean CLI process."""
    blocked = dict(status="BLOCKED", requests=0, finish_reason=None, schema_checked=False, schema_valid=None)
    if model != R1_MODEL or not key.strip() or genai.__version__ != "3.6.1":
        return blocked | dict(reason="configuration")
    call_id = uuid4().hex
    try:
        wire = httpx.HTTPTransport(retries=0, trust_env=False)
        reserve(RESERVATION, call_id)
    except FileExistsError:
        return blocked | dict(reason="reserved")
    except OSError:
        return blocked | dict(reason="prerequisites")
    # Bound total wall time as well as each of HTTPX's connection and I/O phases.
    def deadline(signum, frame):
        raise TimeoutError

    transport = OneGeneration(model, wire)
    previous = signal.signal(signal.SIGALRM, deadline)
    signal.alarm(30)
    try:
        result = generate(transport, key)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    return result | dict(
        experiment="M1.3-R1", max_output_tokens=MAX_OUTPUT_TOKENS,
        call_id=call_id, attempt=1, model=model, prompt_version=PROMPT_VERSION, sdk=genai.__version__,
    )
