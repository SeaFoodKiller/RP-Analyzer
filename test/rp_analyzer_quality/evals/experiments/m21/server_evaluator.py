"""Opt-in Phoenix 23 code evaluator for one public rule. Never launch an experiment."""

import argparse
from http.client import HTTPConnection
import json
from pathlib import Path

from .public import dataset, phoenix

NAME = "rp-analyzer-m21-absence"
DESCRIPTION = "Only a verified empty query supports reporting zero logs. Preview with public task output."
PATHS = {"coverage": "$.output.coverage", "reports_empty": "$.output.reports_empty"}
MAPPING = {"path_mapping": PATHS, "literal_mapping": {}}
SOURCE = '''def evaluate(coverage: str, reports_empty: bool) -> str:
    """Check the reported absence against the selected log query."""
    if coverage not in ("empty", "complete", "denied", "partial"):
        return "fail"
    return "pass" if reports_empty is (coverage == "empty") else "fail"
'''
CONTROLS = [
    ("empty", True, 1), ("complete", False, 1),
    ("denied", False, 1), ("denied", True, 0),
    ("partial", False, 1), ("partial", True, 0),
]


def definition() -> dict:
    """Reuse only this exact code and mapping. Leave an incompatible definition unchanged."""
    sandbox, = [s for s in phoenix("sandbox_configs")["data"] if s["name"] == "default-monty-python"
                and s["backend_type"] == "MONTY" and s["language"] == "PYTHON" and s["is_usable"]]
    expected = dict(
        type="code", name=NAME, description=DESCRIPTION, language="PYTHON", source_code=SOURCE,
        sandbox_config_id=sandbox["id"], input_mapping=MAPPING,
        output_configs=[dict(name="absence", type="CATEGORICAL", optimization_direction="MAXIMIZE",
                             values=[dict(label="pass", score=1), dict(label="fail", score=0)])],
    )
    found = phoenix("evaluators?name=" + NAME)["data"]
    if not found:
        found = [phoenix("evaluators", expected)["data"]]
    saved, = found
    readback = phoenix("evaluators/" + saved["id"])["data"]
    output, = readback["output_configs"]
    if (not readback["current_version_id"] or any(readback[k] != v for k, v in expected.items()
                                                  if k != "output_configs")
            or any(output[k] != v for k, v in expected["output_configs"][0].items())):
        raise ValueError("Phoenix evaluator definition differs")
    return readback


def preview(evaluator_id: str) -> list[int]:
    """Run the stored version in the server sandbox, with no experiment or model call."""
    query = """mutation CheckAbsence($input: EvaluatorPreviewInput!) {
      previewEvaluator(input: $input) {
        results { key error results { error annotation { score label } } }
      }
    }"""
    subjects = [
        dict(key=str(i), context={"output": dict(coverage=coverage, reports_empty=empty)})
        for i, (coverage, empty, _) in enumerate(CONTROLS)
    ]
    args = dict(evaluator={"codeEvaluatorId": evaluator_id}, subjects=subjects,
                inputMapping={"literalMapping": {}, "pathMapping": PATHS})
    client = HTTPConnection("127.0.0.1", 16006, timeout=20)
    try:
        body = json.dumps({"query": query, "variables": {"input": args}}).encode()
        client.request("POST", "/graphql", body, {"Content-Type": "application/json"})
        with client.getresponse() as response:
            data = json.loads(response.read())
            if response.status != 200 or data.get("errors"):
                raise RuntimeError("Phoenix evaluator preview unavailable")
    finally:
        client.close()
    results = data["data"]["previewEvaluator"]["results"]
    checked = []
    for index, (record, (_, _, expected)) in enumerate(zip(results, CONTROLS, strict=True)):
        result, = record["results"]
        if (record["key"] != str(index) or record["error"] or result["error"]
                or result["annotation"] != dict(score=expected, label="pass" if expected else "fail")):
            raise ValueError(f"Failed preview control {index}")
        checked.append(expected)
    return checked


def check_local(folder: Path) -> dict:
    """Require the existing experiment receipt before attaching the demonstration rule."""
    if not (folder / "dataset.json").is_file():
        raise ValueError("Missing M2.1 public dataset receipt")
    pin = dataset(folder)
    evaluator = definition()
    scores = preview(evaluator["id"])
    route = f"datasets/{pin['dataset']}/evaluators"
    binding = dict(name=NAME, evaluator_id=evaluator["id"], input_mapping=MAPPING)
    if not any(b["name"] == NAME for b in phoenix(route)["data"]):
        phoenix(route, binding)
    saved, = [b for b in phoenix(route)["data"] if b["name"] == NAME]
    if (saved["dataset_id"] != pin["dataset"] or saved["evaluator_type"] != "code"
            or any(saved[k] != v for k, v in binding.items()) or saved["output_configs"] is not None):
        raise ValueError("Phoenix evaluator binding differs")
    return dict(evaluator=evaluator["id"], version=evaluator["current_version_id"], controls=scores,
                dataset=pin["dataset"], binding=saved["id"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", type=Path, required=True, help="Existing public comparison directory")
    print(json.dumps(check_local(parser.parse_args().local)))
