"""Public M1.3 inputs. Only SAMPLE is intended for an authorized model request."""

import hashlib
import json

SAMPLE = "Batch status was QUEUED. Expected FINISHED."

# The offline response carries a marker unrelated to the public status text.
SENTINELS = {
    field: f"m13-fake-{field}-8c47"
    for field in ("log", "prompt", "response", "credentials", "header", "url",
                  "attachment", "restricted", "error", "label", "answer")
}
FAKE_KEY = SENTINELS["credentials"]


def _reply(*, usage: int | None = 6, provider_id: bool = True) -> dict:
    text = json.dumps({"actual": SENTINELS["response"], "expected": "demo"})
    content = {"role": "model", "parts": [{"text": text}]}
    reply = {
        "candidates": [{"content": content, "finishReason": "STOP"}],
        "modelVersion": "gemini-2.5-flash",
    }
    if provider_id:
        reply["responseId"] = "m13-fake-provider-269d"
    if usage is not None:
        reply["usageMetadata"] = {
            "promptTokenCount": 4 if usage else 0,
            "candidatesTokenCount": 2 if usage else 0,
            "totalTokenCount": usage,
        }
    return reply


# One element per simulated transport attempt, regardless of span depth.
SCRIPTED_RESPONSES = {
    "success": (_reply(),),
    "timeout": ("timeout",),
    "denied": ("denied",),
    "missing_usage": (_reply(usage=None),),
    "zero_usage": (_reply(usage=0),),
    "missing_id": (_reply(provider_id=False),),
    "retry": ("timeout", _reply()),
    "layered": (_reply(),),
}


if __name__ == "__main__":
    from ...datasets.dev import make_m1

    cases = [row for row in make_m1.build() if row["case_id"] in ("C02", "C03")]
    inputs = {"cases": cases, "sample": SAMPLE, "sentinels": SENTINELS, "scripts": SCRIPTED_RESPONSES}
    raw = (json.dumps(inputs, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()
    print(f"m1.3 cases={len(cases)} sentinels={len(SENTINELS)} scripts={len(SCRIPTED_RESPONSES)} "
          f"bytes={len(raw)} sha256={hashlib.sha256(raw).hexdigest()}")
