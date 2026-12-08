import json
import os
from time import perf_counter
from types import SimpleNamespace

from google import genai
from google.genai import types


def build_prompt(
    baseline: dict,
    candidate: dict,
) -> str:
    prompt = f"""
    Compare the baseline and candidate CCD regression executions.
    Identify newly failed, persistently failed, recovered and consistently passed test cases.
    Provide evidence-based investigation recommendations.
    The input baseline data is {json.dumps(baseline)}, and the candidate data is {json.dumps(candidate)}.
    """
    return prompt.strip()


def analyze_regression(
    client: genai.Client, model_id: str, prompt: str, config=None
) -> types.GenerateContentResponse:
    return client.models.generate_content(
        model=model_id, contents=prompt, config=config
    )


def display_result(response: types.GenerateContentResponse) -> None:
    print(response.text)


def inspect_response(
    response: types.GenerateContentResponse,
) -> dict:
    """
    Extract runtime metadata from a Gemini response.
    This function should not invoke the Gemini API.
    """
    # 1: Extract model_version and response_id.
    model_version = getattr(response, "model_version", None)
    response_id = getattr(response, "response_id", None)

    # 2: Count the available candidates.
    candidates_list = getattr(response, "candidates", None) or []
    candidates = len(candidates_list)

    # 3: Extract the first candidate's finish_reason as a JSON-serializable string.
    raw_reason = candidates_list[0].finish_reason if candidates > 0 else None
    if raw_reason is None:
        reason = None
    elif hasattr(raw_reason, "value"):
        reason = raw_reason.value
    else:
        reason = str(raw_reason)

    # 4: Determine whether generation completed normally.
    generation_complete = reason == "STOP"

    # 5: Extract token usage metadata as a JSON-serializable dict.
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        token_meta = None
    elif hasattr(usage, "model_dump"):
        token_meta = usage.model_dump()
    elif isinstance(usage, dict):
        token_meta = usage
    else:
        token_meta = {
            "prompt_token_count": getattr(usage, "prompt_token_count", None),
            "candidates_token_count": getattr(usage, "candidates_token_count", None),
            "total_token_count": getattr(usage, "total_token_count", None),
        }

    # 6: Determine whether non-empty text is available.
    try:
        text_val = getattr(response, "text", None)
        has_text = isinstance(text_val, str) and len(text_val.strip()) > 0
    except Exception:
        has_text = False

    # 7: Return a JSON-serializable dictionary.
    return {
        "model_version": model_version,
        "response_id": response_id,
        "candidates": candidates,
        "reason": reason,
        "generation_complete": generation_complete,
        "token_meta": token_meta,
        "has_text": has_text,
    }


def run_inspector_tests() -> None:
    """6 deterministic unit tests for inspect_response (no API calls)."""
    # Test 1: Normal complete response (STOP) with valid text and usage
    r1 = SimpleNamespace(
        model_version="gemini-2.5-flash",
        response_id="resp-001",
        candidates=[SimpleNamespace(finish_reason=types.FinishReason.STOP)],
        usage_metadata=SimpleNamespace(
            prompt_token_count=100, candidates_token_count=50, total_token_count=150
        ),
        text="Regression analysis complete.",
    )
    m1 = inspect_response(r1)
    assert m1["generation_complete"] is True
    assert m1["has_text"] is True
    assert m1["reason"] == "STOP"

    # Test 2: Truncated response (MAX_TOKENS) -> generation_complete must be False
    r2 = SimpleNamespace(
        model_version="gemini-2.5-flash",
        response_id="resp-002",
        candidates=[SimpleNamespace(finish_reason=types.FinishReason.MAX_TOKENS)],
        usage_metadata=SimpleNamespace(
            prompt_token_count=100, candidates_token_count=64, total_token_count=164
        ),
        text="Partial output...",
    )
    m2 = inspect_response(r2)
    assert m2["generation_complete"] is False
    assert m2["reason"] == "MAX_TOKENS"
    assert m2["has_text"] is True

    # Test 3: Empty candidates list -> candidates=0, reason=None, generation_complete=False
    r3 = SimpleNamespace(
        model_version="gemini-2.5-flash",
        response_id="resp-003",
        candidates=[],
        usage_metadata=None,
        text=None,
    )
    m3 = inspect_response(r3)
    assert m3["candidates"] == 0
    assert m3["reason"] is None
    assert m3["generation_complete"] is False

    # Test 4: Whitespace-only or empty text -> has_text must be False
    r4 = SimpleNamespace(
        model_version="gemini-2.5-flash",
        response_id="resp-004",
        candidates=[SimpleNamespace(finish_reason="STOP")],
        usage_metadata=None,
        text="   \n\t  ",
    )
    m4 = inspect_response(r4)
    assert m4["has_text"] is False
    assert m4["generation_complete"] is True

    # Test 5: Missing usage_metadata -> token_meta is None without raising AttributeError
    r5 = SimpleNamespace(
        model_version="gemini-2.5-flash",
        response_id="resp-005",
        candidates=[SimpleNamespace(finish_reason="STOP")],
        usage_metadata=None,
        text="Valid text",
    )
    m5 = inspect_response(r5)
    assert m5["token_meta"] is None

    # Test 6: Direct JSON serialization compatibility
    for m in (m1, m2, m3, m4, m5):
        serialized = json.dumps(m)
        assert isinstance(serialized, str)


def main() -> None:
    run_inspector_tests()

    baseline = {
        "launch_id": 1001,
        "scope": "CCD Regression",
        "status": "COMPLETED",
        "results": {
            "CCD-001": "PASSED",
            "CCD-002": "PASSED",
            "CCD-003": "FAILED",
            "CCD-004": "FAILED",
            "CCD-005": "PASSED",
            "CCD-006": "PASSED",
            "CCD-007": "FAILED",
            "CCD-008": "PASSED",
        },
    }

    candidate = {
        "launch_id": 1002,
        "scope": "CCD Regression",
        "status": "COMPLETED",
        "results": {
            "CCD-001": "PASSED",
            "CCD-002": "FAILED",
            "CCD-003": "FAILED",
            "CCD-004": "PASSED",
            "CCD-005": "PASSED",
            "CCD-006": "FAILED",
            "CCD-007": "PASSED",
            "CCD-008": "PASSED",
        },
    }

    model_id = os.environ["GEMINI_MODEL"]
    prompt_text = build_prompt(baseline=baseline, candidate=candidate)

    with genai.Client(api_key=os.environ["GEMINI_API_KEY"]) as client:
        # Experiment 1: Default config
        start_1 = perf_counter()
        resp1 = analyze_regression(client=client, model_id=model_id, prompt=prompt_text)
        elapsed_1 = perf_counter() - start_1

        display_result(resp1)
        metrics1 = inspect_response(resp1)
        metrics1["latency_s"] = round(elapsed_1, 4)
        metrics1["latency_ms"] = round(elapsed_1 * 1000, 2)
        print(json.dumps(metrics1, indent=2))

        with open("experiment_default.json", "w", encoding="utf-8") as f:
            json.dump(metrics1, f, indent=2)

        # Experiment 2: Constrained max_output_tokens=64
        start_2 = perf_counter()
        resp2 = analyze_regression(
            client=client,
            model_id=model_id,
            prompt=prompt_text,
            config=types.GenerateContentConfig(max_output_tokens=64),
        )
        elapsed_2 = perf_counter() - start_2

        display_result(resp2)
        metrics2 = inspect_response(resp2)
        metrics2["latency_s"] = round(elapsed_2, 4)
        metrics2["latency_ms"] = round(elapsed_2 * 1000, 2)
        print(json.dumps(metrics2, indent=2))

        with open("experiment_max_tokens_64.json", "w", encoding="utf-8") as f:
            json.dump(metrics2, f, indent=2)


if __name__ == "__main__":
    main()
