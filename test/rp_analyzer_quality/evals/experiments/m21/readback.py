"""Reconcile Phoenix records with retained public submissions. No new trials or writes."""

import argparse
from pathlib import Path

from ...graders.m21 import COLUMNS, grade
from .comparison import output, read
from .public import example, inventory, phoenix


def require(condition, rule):
    if not condition:
        raise ValueError(rule)


def check(folder: Path) -> None:
    rows = inventory()
    plan = read(folder / "plan.json")
    pin = plan["dataset"]
    revision = phoenix(f"datasets/{pin['dataset']}/examples?version_id={pin['version']}")["data"]
    saved = {r["input"]["example"]: r["id"] for r in revision["examples"]}
    require(len(revision["examples"]) == 7 and saved == pin["examples"], "dataset")
    for arm in ("baseline", "candidate"):
        experiment = read(folder / (arm + ".json"))
        path = "experiments/" + experiment["id"]
        metadata = phoenix(path)["data"]
        require(metadata["dataset_version_id"] == pin["version"] and metadata["repetitions"] == 1
                and metadata["metadata"]["revision"] == plan["revisions"][arm]
                and metadata["metadata"]["grader"] == plan["grader"], "revision")
        records = phoenix(path + "/json")
        require(len(records) == 7 and {r["example_id"] for r in records} == set(saved.values()), "trial keys")
        passed = 0
        for record in records:
            key = record["input"]["example"]
            require(not record["error"] and record["repetition_number"] == 1
                    and record["example_id"] == saved[key] and record["input"] == example(key, rows[key]), "input")
            slot = folder / f"{arm}-{key}"
            trial, telemetry = read(slot / "trial.json"), read(slot / "telemetry.json")
            require(record["output"] == output(trial, telemetry) and record["trace_id"] == telemetry["trace_id"],
                    "submission")
            if arm == "candidate":
                spans = phoenix(f"projects/{experiment['project_name']}/spans?trace_id={record['trace_id']}&limit=100")
                root, = [s for s in spans["data"] if not s["parent_id"]]
                attrs = root["attributes"]
                require(attrs["example"] == key and attrs["execution"] == telemetry["execution"]
                        and len(spans["data"]) == telemetry["spans"] and not spans.get("next_cursor")
                        and not any(s["attributes"].get("transport") for s in spans["data"]), "replay trace")
            else:
                require(not record["trace_id"] and not trial["measured"], "historical trace")
            scores = grade(rows[key], trial["result"], trial["returns"])
            require(scores == read(slot / "grade.json")["scores"], "independent score")
            annotations = record["annotations"]
            require(len(annotations) == len(COLUMNS) and {e["name"] for e in annotations} == set(COLUMNS),
                    "score inventory")
            for entry in annotations:
                positive = scores[entry["name"]]
                require(entry["annotator_kind"] == "CODE" and not entry["error"]
                        and entry["score"] == int(positive)
                        and entry["label"] == ("pass" if positive else "fail"), "stored score")
            passed += int(all(scores.values()))
        print(arm, "7 matched submissions,", passed, "meeting every column")
        require(arm == "baseline" or passed == 7, "candidate result")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", type=Path, required=True)
    check(parser.parse_args().local)
