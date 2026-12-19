"""One local Phoenix writer. Publish only saved projections, never call a task again."""

from dataclasses import asdict
import json
from pathlib import Path
import re
from time import monotonic, sleep

from ...m22.grades import check, same
from ..m13.observation import Measurement
from ..m21.public import digest, phoenix, save
from ..m21.trace import encode
from ..m22.comparison import timestamp
from ..m22.readback import inspect_span
from .projection import ARMS, CANARY, INPUTS, Trial, load


def pin(path: Path, value: object) -> None:
    if path.exists():
        same(load(path), value, "receipt changed")
    else:
        save(path, value)


def register(path: Path, resource: str, payload: dict) -> dict:
    """Persist intent before POST. An interrupted write requires GET reconciliation."""
    check(CANARY not in json.dumps(payload), "unfiltered experiment")
    intent = path.with_suffix(".intent")
    request = digest([resource, payload])
    if intent.exists() or path.exists():
        same(load(intent), request, "registration drift")
        if not path.exists():
            raise FileExistsError("registration pending reconciliation")
        return load(path)
    save(intent, request)
    receipt = phoenix(resource, payload)["data"]
    save(path, receipt)
    return receipt


def inspect_trace(project: str, trace_id: str, expected: Measurement) -> str:
    """The index may lag OTLP acceptance. Poll this trace only, and never resend it."""
    deadline = monotonic() + 10
    while True:
        try:
            response = phoenix(f"projects/{project}/spans?trace_id={trace_id}&limit=1000")
            rows = response["data"]
            if len(rows) >= len(expected.children) + 1:
                break
        except RuntimeError as error:
            if str(error) != "Phoenix HTTP 404":
                raise
        if monotonic() >= deadline:
            raise TimeoutError("trace not indexed")
        sleep(.1)
    check(len(rows) == len(expected.children) + 1 and not response.get("next_cursor")
          and all(r["context"]["trace_id"] == trace_id for r in rows)
          and len({r["context"]["span_id"] for r in rows}) == len(rows), "trace inventory")
    root, = [r for r in rows if r["parent_id"] is None]
    inspect_span(root, expected)
    span_id = root["context"]["span_id"]
    children = sorted((r for r in rows if r["parent_id"]), key=lambda r: r["attributes"]["order"])
    for row, point in zip(children, expected.children, strict=True):
        check(row["parent_id"] == span_id, "orphan span")
        inspect_span(row, point)
    return span_id


def export(path: Path, project: str, window: Measurement) -> dict:
    """Resolve a lost acknowledgement by trace ID. Do not generate a replacement trace."""
    from ..m13.telemetry import post_local

    intent = path.with_suffix(".intent")
    fingerprint = digest([project, asdict(window)])
    if not intent.exists():
        check(not path.exists() and not path.with_suffix(".ack").exists(), "missing trace intent")
        trace_id, count, payload = encode(window, project)
        from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

        resource, = ExportTraceServiceRequest.FromString(payload).resource_spans
        scope, = resource.scope_spans
        attr, = resource.resource.attributes
        check(CANARY.encode() not in payload and attr.key == "openinference.project.name"
              and attr.value.string_value == project and not scope.scope.attributes
              and count == len(scope.spans) == 1 + len(window.children)
              and all(not s.events and not s.status.message and not s.links for s in scope.spans), "OTLP envelope")
        save(intent, dict(trace_id=trace_id, projection=fingerprint, spans=count))
        try:
            reply = post_local(payload, "local", count)
        except OSError:
            reply = dict(error="transport", lost_spans=None)
        save(path.with_suffix(".ack"), reply)
    request = load(intent)
    same(request["projection"], fingerprint, "trace changed")
    trace_id = request["trace_id"]
    root = inspect_trace(project, trace_id, window)
    receipt = dict(trace_id=trace_id, span_id=root, spans=request["spans"], export="ok", lost_spans=0)
    pin(path, receipt)
    return receipt


def examples(dataset: str, inputs: dict, version: str | None = None) -> dict:
    query = "?version_id=" + version if version else ""
    data = phoenix(f"datasets/{dataset}/examples" + query)["data"]
    rows = data["examples"]
    check(data["dataset_id"] == dataset and len(inputs) == len(rows)
          and len({r["id"] for r in rows}) == len(rows)
          and all(not r["metadata"] and not r["output"] and not r["source"] for r in rows), "dataset")
    identifiers = {digest(r["input"]): r["id"] for r in rows}
    check(len(identifiers) == len(rows), "duplicate input")
    return dict(dataset=dataset, version=data["version_id"],
                examples={k: identifiers[digest(v)] for k, v in inputs.items()})


def dataset_name(plan: dict) -> str:
    return "RP Analyzer M2 evaluation · public recovery " + plan["revisions"]["candidate"][:12]


def metadata(arm: str, plan: dict) -> dict:
    return dict(arm=arm, revision=plan["revisions"][arm], inputs=INPUTS, grader=plan["grader"], driver=plan["driver"],
                registration="replay")


def score(passed: bool) -> dict:
    return dict(score=int(passed), label="pass" if passed else "fail")


def audit_note(trial: Trial, span_id: str) -> dict:
    return dict(span_id=span_id, name="Independent audit", annotator_kind="CODE",
                identifier=trial.audit.fields["grader"],
                result=score(trial.scores["audit"]) | dict(explanation="Independent review of ten dimensions."))


def publish_trial(slot: Path, experiment: dict, example_id: str, trial: Trial) -> None:
    slot.mkdir(mode=0o700, parents=True, exist_ok=True)
    project = experiment["project_name"]
    executions = [export(slot / f"execution-{i}.json", project, t) for i, t in enumerate(trial.traces, 1)]
    pin(slot / "traces.json", executions)
    traces = [r["trace_id"] for r in executions]
    run = register(slot / "run.json", f"experiments/{experiment['id']}/runs", dict(
        dataset_example_id=example_id, repetition_number=1, trace_id=traces[-1],
        output=dict(trial.output, traces=traces), start_time=timestamp(trial.start_ns), end_time=timestamp(trial.end_ns),
    ))
    # One timing for the whole audit. There were no ten separate evaluator calls.
    audit = export(slot / "audit.json", project, trial.audit)
    for name, passed in trial.scores.items():
        evaluation = dict(experiment_run_id=run["id"], name=name, annotator_kind="CODE",
                          start_time=timestamp(trial.audit.start_ns), end_time=timestamp(trial.audit.end_ns),
                          result=score(passed))
        if name == "audit":
            evaluation["trace_id"] = audit["trace_id"]
        register(slot / f"score-{name}.json", "experiment_evaluations", evaluation)
    register(slot / "annotation.json", "span_annotations?sync=true", {"data": [audit_note(trial, audit["span_id"])]})


def publish(folder: Path, plan: dict, arms: dict, *, batch: str | None = None) -> None:
    """Give a CI transfer its own create-only dataset and experiments. CI retries use readback."""
    check(batch is None or re.fullmatch("[a-f0-9]{64}", batch), "invalid batch")
    suffix = f" · M2.3-B {batch[:20]}" if batch else ""
    folder.mkdir(mode=0o700, exist_ok=batch is None)
    inputs = {k: t.example for k, t in arms["baseline"].items()}
    same(inputs, {k: t.example for k, t in arms["candidate"].items()}, "different arm inputs")
    dataset = register(folder / "created.json", "datasets/upload?sync=true", dict(
        action="create", name=dataset_name(plan) + suffix, inputs=list(inputs.values()),
        description="Public synthetic inputs. One installed investigation per version per example.",
    ))["dataset_id"]
    ledger = folder / "dataset.json"
    frozen = examples(dataset, inputs, load(ledger)["version"] if ledger.exists() else None)
    pin(ledger, frozen)
    for arm in ARMS:
        experiment = register(folder / f"{arm}.json", f"datasets/{dataset}/experiments", dict(
            version_id=frozen["version"], repetitions=1, metadata=metadata(arm, plan),
            name=f"M2 {arm} {plan['revisions'][arm][:8]}" + suffix,
            description="Replay of saved task observations. Measured operations and instantaneous recorded events.",
        ))
        check(experiment["dataset_version_id"] == frozen["version"] and experiment["example_count"] == len(inputs),
              "experiment revision")
        if batch:
            fresh = phoenix(f"experiments/{experiment['id']}")["data"]
            check(fresh["dataset_id"] == dataset and fresh["dataset_version_id"] == frozen["version"]
                  and fresh["project_name"] == experiment["project_name"] and fresh["metadata"] == metadata(arm, plan)
                  and fresh["successful_run_count"] == fresh["failed_run_count"] == 0, "expected fresh experiment")
        for key, trial in arms[arm].items():
            publish_trial(folder / arm / key, experiment, frozen["examples"][key], trial)
