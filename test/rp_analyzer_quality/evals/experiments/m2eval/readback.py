"""Reconcile local Phoenix resources using only GET. Keep the saved independent score authoritative."""

from itertools import zip_longest
from pathlib import Path

from ...m22.grades import check, same
from ..m21.public import phoenix
from .projection import ARMS, Trial, load
from .registration import audit_note, examples, inspect_trace, metadata, score


def check_result(row: dict, trial: Trial, example: str, traces: list[str], audit_id: str) -> None:
    same(row["input"], trial.example, "input")
    same(row["output"], dict(trial.output, traces=traces), "output")
    check(row["trace_id"] == traces[-1] and row["example_id"] == example
          and type(row["repetition_number"]) is int and row["repetition_number"] == 1
          and not row["error"] and not row["reference_output"], "run")
    grades = row["annotations"]
    check({g["name"] for g in grades} == set(trial.scores) and len(grades) == len(trial.scores), "score count")
    for grade in grades:
        name = grade["name"]
        check(type(grade["score"]) in (int, float)
              and grade["annotator_kind"] == "CODE" and not grade["metadata"] and not grade["error"]
              and not grade["explanation"] and (grade["trace_id"] == audit_id if name == "audit" else not grade["trace_id"])
              and all(grade[k] == v for k, v in score(trial.scores[name]).items()), "CODE score")


def check_note(project: str, expected: dict) -> str:
    response = phoenix(f"projects/{project}/span_annotations?span_ids={expected['span_id']}")
    note, = response["data"]
    check(not response.get("next_cursor") and not note["metadata"]
          and type(note["result"]["score"]) in (int, float)
          and all(note[k] == v for k, v in expected.items()), "annotation")
    return note["id"]


def check_trial(slot: Path, project: str, trial: Trial, row: dict, example: str) -> dict:
    executions, audit = load(slot / "traces.json"), load(slot / "audit.json")
    traces = [r["trace_id"] for r in executions]
    check_result(row, trial, example, traces, audit["trace_id"])
    count = 0
    for receipt, observation in zip([*executions, audit], [*trial.traces, trial.audit], strict=True):
        root = inspect_trace(project, receipt["trace_id"], observation)
        check(receipt["export"] == "ok" and receipt["lost_spans"] == 0 and receipt["span_id"] == root
              and receipt["spans"] == 1 + len(observation.children), "export receipt")
        count += receipt["spans"]
    note = check_note(project, audit_note(trial, audit["span_id"]))
    same(load(slot / "annotation.json"), [dict(id=note)], "annotation receipt")
    return dict(traces=traces, spans=count, audit=audit["trace_id"], annotation=note)


def first_difference(first: Trial, second: Trial) -> dict | None:
    """Compare observable business operations, excluding timestamps and execution-specific aliases."""
    fields = ("stage", "action", "operation", "reason", "outcome", "page", "returned", "total",
              "claim", "disposition", "published")

    def decisions(trial):
        for execution, trace in enumerate(trial.traces, 1):
            for point in trace.children:
                if point.fields.get("stage") in {"choose_check", "rp_request", "decision", "publish_report"}:
                    yield dict(execution=execution, **{k: point.fields[k] for k in fields if k in point.fields})
        yield dict(stage="result", stop=trial.output["stop"], facts=trial.output["facts"])

    for left, right in zip_longest(decisions(first), decisions(second)):
        if left != right:
            return dict(baseline=left, candidate=right)
    return None


def compare(arms: dict) -> dict:
    pairs = {}
    for key, first in arms["baseline"].items():
        second = arms["candidate"][key]
        delta = int(second.scores["audit"]) - int(first.scores["audit"])
        pairs[first.example["example"]] = dict(
            result={-1: "regression", 0: "unchanged", 1: "improvement"}[delta],
            first_difference=first_difference(first, second),
            changed=[k for k in first.scores if first.scores[k] != second.scores[k] and k != "audit"],
        )
    return pairs


def readback(folder: Path, plan: dict, arms: dict) -> dict:
    frozen = load(folder / "dataset.json")
    inputs = {k: t.example for k, t in arms["baseline"].items()}
    same(examples(frozen["dataset"], inputs, frozen["version"]), frozen, "dataset revision")
    result = dict(dataset=frozen["dataset"], version=frozen["version"], spans=0, missing=0,
                  pairs=compare(arms), experiments={}, observations={})
    seen = []
    for arm in ARMS:
        identifier = load(folder / f"{arm}.json")["id"]
        resource = f"experiments/{identifier}"
        experiment = phoenix(resource)["data"]
        check(experiment["id"] == identifier and experiment["metadata"] == metadata(arm, plan)
              and experiment["dataset_id"] == frozen["dataset"]
              and experiment["dataset_version_id"] == frozen["version"] and experiment["repetitions"] == 1
              and experiment["example_count"] == experiment["successful_run_count"] == len(inputs)
              and experiment["missing_run_count"] == experiment["failed_run_count"] == 0, "experiment")
        result["experiments"][arm] = identifier
        runs = phoenix(resource + "/runs")
        rows = phoenix(resource + "/json")
        check(len(rows) == len(runs["data"]) == len(inputs) and not runs.get("next_cursor"), "run inventory")
        result["observations"][arm] = {}
        for key, trial in arms[arm].items():
            slot = folder / arm / key
            example = frozen["examples"][key]
            row, = [r for r in rows if r["example_id"] == example]
            run, = [r for r in runs["data"] if r["dataset_example_id"] == example]
            same(run["output"], row["output"], "run output")
            check(run["id"] == load(slot / "run.json")["id"] and run["experiment_id"] == identifier
                  and run["trace_id"] == row["trace_id"]
                  and not run["error"] and run["repetition_number"] == 1, "run receipt")
            pin = check_trial(slot, experiment["project_name"], trial, row, example)
            seen.extend([*pin["traces"], pin["audit"]])
            result["observations"][arm][trial.example["example"]] = pin
            result["spans"] += pin["spans"]
    check(len(seen) == len(set(seen)), "reused trace")
    return result
