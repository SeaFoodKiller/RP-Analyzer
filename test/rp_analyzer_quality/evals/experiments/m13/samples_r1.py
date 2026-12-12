"""M1.3-R1 public synthetic inputs. No investigation, grader, network or file output."""

import hashlib
import json
from copy import deepcopy

from .samples import SCRIPTED_RESPONSES, SENTINELS

MARKERS = " ".join(SENTINELS.values())
PROJECTIONS = {
    "free_text": (("telemetry",), {"note": MARKERS}),
    "step_reason": (("steps", 0, "reason"), MARKERS),
    "decision_reason": (("decisions", 0, "reason"), MARKERS),
    "claim_id": (("decisions", 0, "claimId"), MARKERS),
    "stop_reason": (("report", "stopReason"), MARKERS),
    "total": (("steps", 0, "coverage", "total"), MARKERS),
    "returned": (("steps", 0, "coverage", "returned"), MARKERS),
    "negative_total": (("steps", 0, "coverage", "total"), -1),
    "bool_step": (("steps", 0, "step"), True),
}


def mutate(result: dict, name: str) -> dict:
    """Change one field of a detached C02 or C03 result. Only telemetry may be added."""
    path, value = PROJECTIONS[name]
    copy = deepcopy(result)
    parent = copy
    for field in path[:-1]:
        parent = parent[field]
    if path[-1] not in parent and name != "free_text":
        raise KeyError(name)
    parent[path[-1]] = deepcopy(value)
    return copy


def otlp_replies() -> dict[str, tuple[int, str, bytes]]:
    """Serialize real OTLP messages in the optional environment only."""
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceResponse

    mime = "application/x-protobuf"
    empty = ExportTraceServiceResponse().SerializeToString()

    def partial(count: int, message: str = MARKERS) -> bytes:
        reply = ExportTraceServiceResponse()
        reply.partial_success.rejected_spans = count
        reply.partial_success.error_message = message
        return reply.SerializeToString(deterministic=True)

    return {
        "empty": (200, mime, empty),
        "warning": (200, mime, partial(0)),
        "one": (200, mime, partial(1)),
        "all": (200, mime, partial(3)),
        "negative": (200, mime, partial(-1)),
        "excess": (200, mime, partial(4)),
        "malformed": (200, mime, partial(0)[:-1]),
        "oversize": (200, mime, partial(0, MARKERS.ljust(65536, "x"))),
        "mime": (200, "text/plain", partial(0)),
        "redirect": (307, mime, partial(0)),
        "unavailable": (503, mime, partial(0)),
    }


def _sdk_replies() -> dict[str, tuple[int, dict]]:
    """Use the original mock response envelope with the pinned R1 model version."""
    base = SCRIPTED_RESPONSES["success"][0] | {"modelVersion": "gemini-3.8-flash"}
    complete = base["candidates"][0]["content"]["parts"][0]["text"]

    def candidate(text: str = complete, finish: str = "STOP") -> dict:
        return {"content": {"role": "model", "parts": [{"text": text}]}, "finishReason": finish}

    variants = {
        "stop": candidate(),
        "truncated": candidate(complete[:-1]),
        "duplicate": candidate(complete[:-1] + ', "actual":"x"}'),
        "extra": candidate(complete[:-1] + ', "other":"x"}'),
        "non_string": candidate(complete.replace('"demo"', "7")),
        "blank": candidate(complete.replace('"demo"', '" "')),
        "limit": candidate(complete.replace("demo", "a" * 64)),
        "overlong": candidate(complete.replace("demo", "a" * 65)),
        "max_full": candidate(finish="MAX_TOKENS"),
        "max_partial": candidate(complete[:-1], "MAX_TOKENS"),
        "continuation": candidate(finish="CONTINUATION"),
        "safety": candidate(finish="SAFETY"),
    }
    replies = {name: (200, base | {"candidates": [row]}) for name, row in variants.items()}
    replies["no_candidates"] = (200, base | {"candidates": []})
    replies["multiple"] = (200, base | {"candidates": [candidate(), candidate()]})
    for name in ("missing_usage", "zero_usage", "missing_id"):
        replies[name] = (200, SCRIPTED_RESPONSES[name][0] | {"modelVersion": base["modelVersion"]})
    for name, code in (("denied", 403), ("rate_limit", 429), ("unavailable", 503)):
        replies[name] = (code, {"error": {"code": code, "message": MARKERS}})
    return {name: deepcopy(reply) for name, reply in replies.items()}


SDK_REPLIES = _sdk_replies()


if __name__ == "__main__":
    from ...datasets.dev import make_m1

    cases = make_m1.build()
    otlp = {key: (code, mime, body.hex()) for key, (code, mime, body) in otlp_replies().items()}
    for name, bundle in (
        ("m1", cases),
        ("m13-r1", {"projections": PROJECTIONS, "otlp": otlp, "sdk": SDK_REPLIES}),
    ):
        raw = (json.dumps(bundle, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()
        if name == "m1":
            make_m1.readiness.validate(json.loads(make_m1.PLAN.read_bytes()), raw)
        print(f"{name} bytes={len(raw)} sha256={hashlib.sha256(raw).hexdigest()}")
