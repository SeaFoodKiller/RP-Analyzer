"""Offline SDK controls over the export teaching example. No fixture or answer access."""

from hashlib import sha256
import json
from time import monotonic

import httpx

from .navigation import navigate
from .provider import propose

SCOPE = dict(operation="export", step="worker", request_id="EX-42")
HANDLE = "r0123456789abcdef"
VIEW = dict(question="What did the export worker report?", **SCOPE, logs=[
    dict(log_ref=HANDLE, text="Export worker EX-42 is waiting for input.", **SCOPE),
])
FLASH, LITE = "gemini-3.8-flash", "gemini-3.5-flash-lite"
MARKER = "redaction-test-marker"


def require(condition: bool, control: str) -> None:
    if not condition:
        raise AssertionError(f"SDK-{control}")


def reply(text: str = '{"log_ref":null}', *, parts: list | None = None,
          finish: str = "STOP", **metadata) -> dict:
    content = dict(role="model", parts=[dict(text=text)] if parts is None else parts)
    return dict(modelVersion=FLASH, candidates=[dict(finishReason=finish, content=content)]) | metadata


def exercise(control: str, response: dict | httpx.Response | Exception, expected: str,
             arm: str = "B1") -> tuple[dict, httpx.Request]:
    calls = []

    def respond(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if isinstance(response, Exception):
            raise response
        if isinstance(response, dict):
            return httpx.Response(200, json=response)
        return response

    receipt = propose(arm, VIEW, monotonic() + 10, wire=httpx.MockTransport(respond))
    require(len(calls) == receipt["mock_sends"] == 1 and receipt["live_sends"] == 0, control)
    require(receipt["status"] == expected and MARKER not in json.dumps(receipt)
            and "synthetic-offline-only" not in json.dumps(receipt)
            and VIEW["question"] not in json.dumps(receipt), control)
    if expected == "INVALID":
        require(receipt["schema_checked"] and receipt["schema_valid"] is False, control)
    elif expected == "OK":
        require(receipt["schema_checked"] and receipt["schema_valid"] is True, control)
    elif expected in ("REFUSED", "INCOMPLETE", "MULTIPLE"):
        require(not receipt["schema_checked"] and receipt["schema_valid"] is None, control)
    return receipt, calls[0]


def check_profiles() -> list[str]:
    checked = []
    for arm, model, level in (("B1", FLASH, "LOW"), ("B2", FLASH, "MEDIUM"),
                              ("B3", FLASH, "HIGH"), ("B4", LITE, "MINIMAL")):
        receipt, request = exercise(arm, reply(json.dumps({"log_ref": HANDLE}), modelVersion=model), "OK", arm)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        require(request.method == receipt["method"] == "POST" and str(request.url) == receipt["url"] == url
                and receipt["returned_model"] == receipt["model"] == model
                and receipt["level"] == level and receipt["log_ref"] == HANDLE, arm)
        payload = json.loads(request.content)
        generation = payload["generationConfig"]
        require(generation["thinkingConfig"] == {"thinking_level": level}
                and generation["maxOutputTokens"] == 16384, arm)
        prompt = payload["contents"][0]["parts"][0]["text"]
        prefix, body = prompt.rsplit("\n", 1)
        require(sha256((prefix + "\n").encode()).hexdigest()
                == "e89faa750db5dba1faee88cc56d8772c73aa16c491086d26b9441fa9555837a4"
                and json.loads(body) == VIEW, arm)
        checked.append(arm)
    for arm in ("A", "B5", "LOW", ""):
        receipt = propose(arm, VIEW, monotonic() + 10)
        require(receipt["status"] == "BLOCKED" and receipt["mock_sends"] == 0, "B1")
    for view in (VIEW | {"question": "x" * 3072}, VIEW | {"logs": []}, VIEW | {"answer": HANDLE},
                 VIEW | {"question": "Bearer " + MARKER}, VIEW | {"logs": VIEW["logs"] * 2}):
        receipt = propose("B1", view, monotonic() + 10)
        require(receipt["status"] == "BLOCKED" and receipt["mock_sends"] == 0, "B1")
    return checked


def check_usage() -> None:
    counts = dict(promptTokenCount=5, candidatesTokenCount=2, thoughtsTokenCount=3, totalTokenCount=10)
    for metadata, expected in (
        (counts, dict(input=5, candidate=2, thought=3, total=10)),
        (dict.fromkeys(counts, 0), dict(input=0, candidate=0, thought=0, total=0)),
        (counts | {"thoughtsTokenCount": -1, "totalTokenCount": 6}, None),
        (counts | {"totalTokenCount": 13}, None),
        (counts | {"candidatesTokenCount": "2"}, None),
        (counts | {"thoughtsTokenCount": True, "totalTokenCount": 8}, None),
        (dict(promptTokenCount=0, candidatesTokenCount=0, totalTokenCount=0), None),
    ):
        receipt, _ = exercise("usage", reply(usageMetadata=metadata), "OK")
        require(receipt["usage"] == expected, "usage")


def check() -> list[str]:
    checked = check_profiles()
    receipt, _ = exercise("null", reply(), "OK")
    require(receipt["log_ref"] is None and receipt["usage"] is None, "null")
    checked.append("null")

    for version in (LITE, FLASH + "-001", MARKER):
        receipt, _ = exercise("version", reply(modelVersion=version), "IDENTITY")
        require(receipt["returned_model"] == (None if version == MARKER else version), "version")
    checked.append("version")
    exercise("absent", dict(candidates=reply()["candidates"]), "IDENTITY")
    checked.append("absent")
    check_usage()
    checked.append("usage")

    for text in ("[]", "{}", '{"log_ref":1}', '{"log_ref":false}', '{"log_ref":{}}',
                 '{"log_ref":null,"extra":1}', '{"log_ref":null}' + MARKER):
        exercise("shape", reply(text), "INVALID")
    checked.append("shape")
    text = {"text": '{"log_ref":null}'}
    for extra in ({"functionCall": {"name": MARKER}}, {"executableCode": {}},
                  {"functionResponse": {}}, {"thought": True}, {"inlineData": {}}):
        exercise("mixed", reply(parts=[text | extra]), "INVALID")
        exercise("mixed", reply(parts=[text, extra]), "INVALID")
    exercise("mixed", reply(parts=[text, text]), "INVALID")
    checked.append("mixed")
    exercise("duplicate", reply('{"log_ref":"r1","log_ref":null}'), "INVALID")
    duplicate = b'{"modelVersion":"gemini-3.8-flash",' + json.dumps(reply()).encode()[1:]
    exercise("duplicate", httpx.Response(200, content=duplicate), "IDENTITY")
    checked.append("duplicate")
    exercise("cutoff", reply(finish="MAX_TOKENS"), "INCOMPLETE")
    checked.append("cutoff")

    for pointer in ("rfedcba9876543210", MARKER):
        receipt, _ = exercise("handle", reply(json.dumps({"log_ref": pointer})), "OK")
        navigation = navigate(VIEW, HANDLE, {"remaining": {"actions": 1}}, monotonic() + 10,
                              lambda: True, lambda *_: receipt)
        require(navigation["reason"] == "unknown_handle" and navigation["reference"] == "failed"
                and navigation["pointer"] == HANDLE and navigation["origin"] == "fallback", "handle")
    checked.append("handle")

    exercise("timeout", httpx.ReadTimeout(MARKER), "TIMEOUT")
    expired = propose("B1", VIEW, monotonic() - 1)
    require(expired["status"] == "TIMEOUT" and expired["mock_sends"] == 0, "timeout")
    checked.append("timeout")
    exercise("redirect", httpx.Response(307, headers={"location": f"https://{MARKER}.invalid"}), "REDIRECT")
    checked.append("redirect")
    exercise("multiple", reply(candidates=reply()["candidates"] * 2), "MULTIPLE")
    checked.append("multiple")
    exercise("refusal", reply(candidates=[], promptFeedback={"blockReason": "SAFETY"}), "REFUSED")
    exercise("refusal", httpx.Response(403, text=MARKER), "REFUSED")
    exercise("refusal", httpx.Response(503, text=MARKER), "TRANSPORT")
    denied = propose("B1", VIEW, monotonic() + 10, reserve=lambda: False)
    require(denied["status"] == "BLOCKED" and denied["mock_sends"] == 0, "refusal")
    checked.append("refusal")
    return [f"SDK-{control}" for control in checked]
