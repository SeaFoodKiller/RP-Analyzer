"""Offline scripted SDK calls. Only producer-owned scripts can request a second attempt."""

from time import time_ns
from uuid import uuid4

import httpx

from .gemini import OneGeneration, PROMPT_VERSION, generate
from .observation import Measurement, deliver
from .samples import FAKE_KEY, SCRIPTED_RESPONSES, SENTINELS

MODEL = "gemini-2.5-flash"


def simulated_response(reply: dict | str) -> httpx.Response:
    if reply == "timeout":
        raise httpx.ReadTimeout(SENTINELS["error"])
    if reply == "denied":
        return httpx.Response(403, json={"error": {"message": SENTINELS["error"]}})
    return httpx.Response(200, json=reply)


def scripted(name: str, mode: str) -> dict:
    call_id = uuid4().hex
    common = dict(call_id=call_id, model=MODEL, prompt_version=PROMPT_VERSION)
    call = Measurement("model_call", time_ns(), 0, common)
    attempts = []
    for number, reply in enumerate(SCRIPTED_RESPONSES[name], 1):
        wire = httpx.MockTransport(lambda request: simulated_response(reply))
        transport = OneGeneration(MODEL, wire)
        start = time_ns()
        receipt = generate(transport, FAKE_KEY)
        fields = dict(common, attempt=number, outcome=receipt["status"])
        fields.update({k: v for k, v in (receipt["usage"] or {}).items() if v is not None})
        call.children.append(Measurement("generate_content", start, time_ns(), fields))
        attempts.append(dict(receipt, attempt=number, entries=transport.entries))
    call.end_ns = time_ns()
    return common | deliver(mode, call) | dict(
        attempts=attempts, requests=sum(a["requests"] for a in attempts),
    )
