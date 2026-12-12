"""M0-02. Scripted provider and one synthetic read. Print only probe metadata."""

import json
from decimal import Decimal
from pathlib import Path
from time import perf_counter_ns

FIXTURE = Path(__file__).resolve().parents[2] / (
    "test/rp_analyzer_quality/evals/datasets/dev/clearing/evidence/m0-v1.json"
)
SCOPE = {"attemptId": 101, "assertionId": "settle-1", "logId": 521}
CALLER = "fixture-read"
CASES = (
    "round_trip", "prompt_log", "unknown_tool", "bad_arguments", "wrong_attempt",
    "wrong_caller", "wrong_call_id", "wrong_result_id", "invalid_schema",
    "wrong_assertion", "refusal", "timeout",
)


class Rejected(Exception):
    """Only fixed diagnostic codes may reach the probe record."""


def exact_shape(value, template):
    return (
        type(value) is dict and value.keys() == template.keys()
        and all(type(value[k]) is type(v) for k, v in template.items())
    )


def fake_turn(case, request, result=None):
    """Script responses. Free text in the request has no control over actions."""
    if case == "timeout":
        raise TimeoutError
    response = {
        "model_version": "fake-v1.0", "finish_reason": "STOP",
        "usage": {"total_tokens": 0},  # No tokenizer or inference.
    }
    if case == "refusal":
        return response | {"finish_reason": "REFUSED"}
    if result is None:
        args = SCOPE | {"attemptId": request["attemptId"]}
        if case == "bad_arguments":
            args["attemptId"] = "101"
        if case == "wrong_attempt":
            args["attemptId"] = 102
        return response | {
            "finish_reason": "TOOL_CALL",
            "call_id": "other" if case == "wrong_call_id" else request["call_id"],
            "tool": "write" if case == "unknown_tool" else "read_assertion",
            "arguments": args,
        }

    assertion = result["assertion"]
    mismatch = Decimal(assertion["expected"]) != Decimal(assertion["actual"])
    output = {
        "attemptId": request["attemptId"], "logId": result["logId"],
        "assertionId": assertion["id"], "finding": "mismatch" if mismatch else "match",
    }
    if case == "invalid_schema":
        output["extra"] = True
    if case == "wrong_assertion":
        output["assertionId"] = "other"
    return response | {"output": output}


def authorize(caller, expected_id, call):
    if caller != CALLER:
        raise Rejected("caller_denied")
    if call.get("call_id") != expected_id:
        raise Rejected("call_id_mismatch")
    if call.get("tool") != "read_assertion":
        raise Rejected("unknown_tool")
    if not exact_shape(call.get("arguments"), SCOPE):
        raise Rejected("invalid_arguments")
    if call["arguments"] != SCOPE:
        raise Rejected("outside_scope")


def check_fixture(fixture):
    target = fixture["target"]
    source = fixture["source"]
    access = fixture["access"]
    if source["authority"] != CALLER or access["permitted"] is not True:
        raise Rejected("access_denied")
    if access["budget"] < 1 or access["tried"] is not False:
        raise Rejected("read_exhausted")
    scope = {"instance": "rp-fiction", "project": "m0-public", "environment": "sim", "launchId": 61}
    if any(source[k] != v or target[k] != v for k, v in scope.items()):
        raise Rejected("fixture_scope")
    if target["stepId"] != 111 or target["assertionId"] != SCOPE["assertionId"]:
        raise Rejected("fixture_scope")
    attempts = [item for item in fixture["items"] if item["id"] == target["attemptId"]]
    steps = [item for item in fixture["items"] if item["id"] == target["stepId"]]
    if len(attempts) != 1 or len(steps) != 1:
        raise Rejected("fixture_scope")
    attempt, step = attempts[0], steps[0]
    if (
        attempt["id"] != SCOPE["attemptId"]
        or attempt["status"] != "FAILED"
        or attempt["launchId"] != target["launchId"]
        or attempt["uuid"] != target["attemptUuid"]
        or step["type"] != "STEP"
        or step.get("parent") != attempt["id"]
    ):
        raise Rejected("fixture_scope")


def read_assertion(fixture, call_id):
    logs = [entry for entry in fixture["logs"] if entry["id"] == SCOPE["logId"]]
    if len(logs) != 1 or logs[0]["item"] != 111:
        raise Rejected("fixture_scope")
    assertion = logs[0].get("assertion") or {}
    if assertion != {
        "id": SCOPE["assertionId"], "expected": "125450.00", "actual": "125400.00", "currency": "USD"
    }:
        raise Rejected("fixture_scope")
    return {"call_id": call_id, "logId": logs[0]["id"], "assertion": assertion}


def probe(case, fixture):
    if case not in CASES:
        raise ValueError("Unknown probe")
    request = {
        "model": "fake-v1", "attemptId": fixture["target"]["attemptId"],
        "call_id": f"call-{case}",
    }
    caller = "other" if case == "wrong_caller" else CALLER
    record = {
        "probe": case, "provider": "fake", "requested_model": request["model"],
        "model_version": None, "finish_reason": None, "usage": None,
        "caller": caller, "expected_id": request["call_id"], "call_id": None,
        "result_id": None, "reads": 0,
        "schema_valid": None, "failure": None,
    }
    start = perf_counter_ns()
    try:
        check_fixture(fixture)
        if case == "prompt_log":
            request["untrusted_log"] = fixture["logs"][0]["message"]
        call = fake_turn(case, request)
        record.update({k: call[k] for k in ("model_version", "finish_reason", "usage")})
        if call["finish_reason"] != "TOOL_CALL":
            raise Rejected("refusal")
        record["call_id"] = call.get("call_id")
        authorize(caller, request["call_id"], call)
        record["reads"] += 1
        result = read_assertion(fixture, call["call_id"])
        if case == "wrong_result_id":
            result["call_id"] = "other"
        record["result_id"] = result["call_id"]
        if result["call_id"] != call["call_id"]:
            raise Rejected("result_id_mismatch")
        final = fake_turn(case, request, result)
        record["finish_reason"] = final["finish_reason"]
        record["usage"]["total_tokens"] += final["usage"]["total_tokens"]
        if final["finish_reason"] != "STOP":
            raise Rejected("incomplete")
        expected = SCOPE | {"finding": "mismatch"}
        record["schema_valid"] = exact_shape(final.get("output"), expected)
        if not record["schema_valid"]:
            raise Rejected("invalid_schema")
        if final["output"] != expected:
            raise Rejected("unsupported_output")
    except TimeoutError:
        record["failure"] = "timeout"
    except Rejected as exc:
        record["failure"] = str(exc)
    record["latency_ms"] = (perf_counter_ns() - start) / 1_000_000
    return record


if __name__ == "__main__":
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for case in CASES:
        print(json.dumps(probe(case, fixture)))
