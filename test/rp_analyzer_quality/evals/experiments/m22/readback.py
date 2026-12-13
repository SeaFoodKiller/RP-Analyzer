"""Compare the received spans, experiment rows and CODE annotation with the saved records."""

from datetime import datetime
import json
from pathlib import Path
from time import monotonic, sleep

from ...m22.grades import check, same
from ..m13.observation import Measurement
from ..m21.public import phoenix
from .comparison import ARMS, CONTROL, GRADE, PUBLIC_SHA, examples, score, timestamp
from .trace import Trial


def inspect_span(received: dict, expected: Measurement) -> None:
    attrs = dict(received["attributes"])
    output = json.loads(attrs.pop("output.value"))
    check(received["name"] == expected.name and not received["events"] and not received["status_message"]
          and received["status_code"] == "UNSET" and received["span_kind"] == "CHAIN"
          and attrs.pop("output.mime_type") == "application/json", "unexpected span or exception")
    same(attrs, expected.fields, "span attributes")
    same(output, expected.fields, "span output")
    for field, ns in (("start_time", expected.start_ns), ("end_time", expected.end_ns)):
        # Phoenix stores microsecond timestamps. Its float conversion may round up.
        delta = datetime.fromisoformat(received[field]) - datetime.fromisoformat(timestamp(ns))
        check(abs(delta.total_seconds()) <= 0.000001, "wrong event timestamp")


def inspect_trace(project: str, trace_id: str, expected: Measurement) -> dict[str, str]:
    """OTLP acceptance can precede indexing. Poll only this trace, never retransmit it."""
    deadline = monotonic() + 5
    while True:
        result = phoenix(f"projects/{project}/spans?trace_id={trace_id}&limit=100")
        spans = result["data"]
        if len(spans) >= len(expected.children) + 1 or monotonic() >= deadline:
            break
        sleep(0.1)
    check(not result.get("next_cursor") and all(s["context"]["trace_id"] == trace_id for s in spans), "trace IDs")
    root, = [s for s in spans if s["parent_id"] is None]
    inspect_span(root, expected)
    children = sorted((s for s in spans if s["parent_id"]), key=lambda s: s["attributes"]["order"])
    for child, marker in zip(children, expected.children, strict=True):
        check(child["parent_id"] == root["context"]["span_id"] and child["start_time"] == child["end_time"],
              "unbound or timed marker")
        inspect_span(child, marker)
    return {s["attributes"]["event"]: s["context"]["span_id"] for s in children}


def annotation(project: str, span: str, *, publish: bool) -> str:
    note = dict(span_id=span, name="m22-page-recovery", annotator_kind="CODE", identifier="m22-independent-v1",
                result=dict(score=1, label="supported", explanation=(
                    "Child B had 20 of 21 rows before the interruption. Recovery used the saved page. "
                    "The final row supports an observed mismatch. The independent check found one publication.")))
    if publish:
        phoenix("span_annotations?sync=true", {"data": [note]})
    saved, = phoenix(f"projects/{project}/span_annotations?span_ids={span}")["data"]
    check(all(saved[k] == v for k, v in note.items()) and not saved["metadata"], "CODE annotation")
    return saved["id"]


def check_run(row: dict, trial: Trial, example_id: str, traces: list[str]) -> None:
    same(row["input"], trial.example, "experiment input")
    same(row["output"], trial.output | dict(traces=traces), "experiment output")
    check(row["example_id"] == example_id and row["trace_id"] == traces[-1] and row["repetition_number"] == 1
          and not row["error"] and not row["reference_output"], "experiment run")
    grade, = row["annotations"]
    check(grade["annotator_kind"] == "CODE" and grade["name"] == GRADE and not grade["error"]
          and not grade["explanation"] and not grade["metadata"] and not grade["trace_id"]
          and all(grade[k] == v for k, v in score(trial).items()), "independent grade")


def readback(trials: dict[str, Trial], candidate: str, folder: Path, *, publish: bool = False) -> dict:
    def load(name):
        return json.loads((folder / f"{name}.json").read_bytes())

    pin = load("dataset")
    same(examples(pin["dataset"], trials), pin, "dataset version")
    result = dict(dataset=pin["dataset"], version=pin["version"], traces={}, spans=0, lost_spans=0,
                  missing=0, scores={}, examples={key: trials[key].example["example"] for key in pin["ids"]})
    for arm, keys in ARMS.items():
        result[arm] = load(arm)["id"]
        path = f"experiments/{result[arm]}"
        data = phoenix(path)["data"]
        check(data["dataset_id"] == pin["dataset"] and data["dataset_version_id"] == pin["version"]
              and data["metadata"] == dict(arm=arm, candidate=candidate, inputs=PUBLIC_SHA)
              and data["example_count"] == data["successful_run_count"] == 2 and data["repetitions"] == 1
              and data["missing_run_count"] == data["failed_run_count"] == 0, "experiment inventory")
        result["missing"] += data["missing_run_count"]
        project = data["project_name"]
        rows = phoenix(path + "/json")
        check(len(rows) == 2, "trial count")
        for key in keys:
            trial = trials[key]
            row, = [r for r in rows if r["example_id"] == pin["ids"][key]]
            receipts = load(key)
            traces = [r["trace_id"] for r in receipts]
            check_run(row, trial, pin["ids"][key], traces)
            result["traces"][key] = traces
            result["scores"][key] = row["annotations"][0]["score"]
            for receipt, window in zip(receipts, trial.traces, strict=True):
                check(receipt["export"] == "ok" and receipt["lost_spans"] == 0
                      and receipt["spans"] == 1 + len(window.children), "trace delivery")
                markers = inspect_trace(project, receipt["trace_id"], window)
                result["spans"] += receipt["spans"]
            if key == CONTROL:
                decision = markers["verified"]
                recovery_project = project

    same(load("off"), dict(export="off", trace_id=None, spans=0, lost_spans=0), "collector off")
    for receipt, window in zip(load("failed"), trials["failed"].traces, strict=True):
        check(receipt["export"] == "failed" and receipt["error"] in {"refused", "timeout"}
              and receipt["lost_spans"] == receipt["spans"] == 1 + len(window.children)
              and not phoenix(f"projects/{recovery_project}/spans?trace_id={receipt['trace_id']}")["data"],
              "failed destination")
        result["lost_spans"] += receipt["lost_spans"]
    result["verified"] = decision
    result["annotation"] = annotation(recovery_project, decision, publish=publish)
    return result
