import json
import os
from pathlib import Path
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

    r5 = SimpleNamespace(
        model_version="gemini-2.5-flash",
        response_id="resp-005",
        candidates=[SimpleNamespace(finish_reason="STOP")],
        usage_metadata=None,
        text="Valid text",
    )
    m5 = inspect_response(r5)
    assert m5["token_meta"] is None

    for m in (m1, m2, m3, m4, m5):
        serialized = json.dumps(m)
        assert isinstance(serialized, str)


def run_instruction_experiment(
    client: genai.Client,
    model_id: str,
    prompt: str,
) -> None:
    full_instruction = Path("prompts/regression_investigation.md").read_text(
        encoding="utf-8"
    )
    # Extract only Role + Objective (everything before "# Domain Principles")
    role_objective_instruction = full_instruction.split("# Domain Principles")[
        0
    ].strip()

    # TODO 1: Define three experiment variants.
    variants = {
        "variant_a_baseline": None,
        "variant_b_role_objective": role_objective_instruction,
        "variant_c_domain_constraints": full_instruction,
    }

    # TODO 2: Construct GenerateContentConfig for each variant.
    # Keep Temperature, Thinking Level, and Output Budget at defaults.
    configs = {
        name: (
            types.GenerateContentConfig(system_instruction=instruction)
            if instruction is not None
            else types.GenerateContentConfig()
        )
        for name, instruction in variants.items()
    }

    output_dir = Path("results")
    output_dir.mkdir(parents=True, exist_ok=True)
    all_records = []

    # TODO 3: Run three independent trials per variant (interleaved: A1, B1, C1, A2, B2, C2...).
    num_trials = 3
    for trial in range(1, num_trials + 1):
        for variant_name, variant_config in configs.items():
            print(f"\n--- Running {variant_name} | Trial {trial}/{num_trials} ---")

            # TODO 4: Inspect response and measure latency.
            start_time = perf_counter()
            response = analyze_regression(
                client=client,
                model_id=model_id,
                prompt=prompt,
                config=variant_config,
            )
            elapsed = perf_counter() - start_time

            metrics = inspect_response(response)
            record = {
                "variant": variant_name,
                "trial": trial,
                "model_id": model_id,
                "has_system_instruction": variants[variant_name] is not None,
                "latency_s": round(elapsed, 4),
                "latency_ms": round(elapsed * 1000, 2),
                "metrics": metrics,
                "response_text": response.text if metrics["has_text"] else None,
            }
            all_records.append(record)

            # TODO 5: Persist each experiment record.
            trial_file = output_dir / f"{variant_name}_trial_{trial}.json"
            trial_file.write_text(
                json.dumps(record, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            print(
                f"Saved {trial_file} | Latency: {record['latency_s']}s | "
                f"Complete: {metrics['generation_complete']}"
            )

    # Also save an aggregated summary JSON for convenient comparison across all 9 runs.
    summary_file = output_dir / "instruction_experiment_summary.json"
    summary_file.write_text(
        json.dumps(all_records, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"\nAll 9 trials completed. Summary saved to {summary_file}")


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
        run_instruction_experiment(
            client=client,
            model_id=model_id,
            prompt=prompt_text,
        )


if __name__ == "__main__":
    main()
