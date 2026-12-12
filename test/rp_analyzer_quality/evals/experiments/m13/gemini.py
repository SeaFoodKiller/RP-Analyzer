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
RESERVATION = Path(__file__).resolve().parents[5] / "artifacts/m13/gemini.attempt"
PROMPT_VERSION = "status-v1"
PROMPT = "Extract the expected and actual states as short strings. Return only JSON.\n" + SAMPLE
SCHEMA = {
    "type": "object",
    "properties": {"expected": {"type": "string"}, "actual": {"type": "string"}},
    "required": ["expected", "actual"],
    "additionalProperties": False,
}


def valid_model(name: str) -> bool:
    return re.fullmatch(r"gemini-[a-z0-9][a-z0-9.-]{0,79}", name) is not None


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
        if (self.entries != 1 or not valid_model(self.model) or request.method != "POST"
                or str(request.url) != target):
            raise ValueError("Unexpected generation request")
        expected = {
            "contents": [{"parts": [{"text": PROMPT}], "role": "user"}],
            "generationConfig": {
                "maxOutputTokens": 256, "responseMimeType": "application/json",
                "responseJsonSchema": SCHEMA,
            },
        }
        if json.loads(request.content) != expected:
            raise ValueError("Unexpected generation payload")
        self.requests += 1
        return self.wire.handle_request(request)

    def close(self) -> None:
        self.wire.close()


def valid_status_pair(text: str) -> bool:
    """Reject extra or duplicate keys, blank values, coercion and long strings."""
    try:
        pairs = json.loads(text, object_pairs_hook=list)
        return (text.lstrip().startswith("{") and len(pairs) == 2
                and {name for name, value in pairs} == {"expected", "actual"}
                and all(type(value) is str and value.strip() and len(value) <= 64
                        for name, value in pairs))
    except (ValueError, TypeError):
        return False


def generate(transport: OneGeneration, key: str) -> dict:
    """Discard content and exceptions. Only return bounded metadata."""
    start = monotonic()
    receipt = dict(status="FAILED", schema_valid=False, usage=None, provider_id_present=False)
    try:
        with httpx.Client(transport=transport, trust_env=False, follow_redirects=False) as http:
            options = types.HttpOptions(
                httpx_client=http, base_url=ENDPOINT, api_version="v1beta",
                timeout=30_000, retry_options=types.HttpRetryOptions(attempts=1),
            )
            config = types.GenerateContentConfig(
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                automatic_continuation=False, max_output_tokens=256,
                response_mime_type="application/json", response_json_schema=SCHEMA,
            )
            with genai.Client(api_key=key, vertexai=False, http_options=options) as client:
                result = client.models.generate_content(model=transport.model, contents=PROMPT, config=config)
        receipt["provider_id_present"] = bool(result.response_id)
        if result.model_version and valid_model(result.model_version):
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
        if receipt.get("finish_reason") == "STOP":
            valid = valid_status_pair(result.text or "")
            receipt.update(schema_valid=valid, status="OK" if valid else "INVALID")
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
    blocked = dict(status="BLOCKED", requests=0)
    model = model.removeprefix("models/")
    if not valid_model(model) or not key.strip() or genai.__version__ != "3.6.1":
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
    signal.signal(signal.SIGALRM, deadline)
    signal.alarm(30)
    try:
        result = generate(transport, key)
    finally:
        signal.alarm(0)
    return result | dict(
        call_id=call_id, attempt=1, model=model, prompt_version=PROMPT_VERSION, sdk=genai.__version__,
    )
