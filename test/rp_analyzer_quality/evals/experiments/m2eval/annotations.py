"""Explicit, isolated opt-ins. Neither blind labels nor the application experiment receive model opinions."""

from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re

from ...m22.grades import check, same
from ..m13.observation import Measurement
from ..m21.public import digest, phoenix
from .projection import load, read_lines, submission
from .registration import audit_note, dataset_name, examples, export, inspect_trace, pin, register


CATEGORIES = {"PASS", "FAIL", "NA", "UNCERTAIN"}


def publish_or_verify(folder: Path, project: str, name: str, row: Measurement, publish: bool) -> str:
    path = folder / (name + ".json")
    if publish:
        export(path, project, row)
    receipt = load(path)
    same(inspect_trace(project, receipt["trace_id"], row), receipt["span_id"], "annotation link")
    return receipt["span_id"]


def annotations(path: Path, project: str, notes: list[dict], publish: bool) -> None:
    if publish:
        register(path, "span_annotations?sync=true", dict(data=notes))
    response = phoenix(f"projects/{project}/span_annotations?span_ids={notes[0]['span_id']}")
    check(not response.get("next_cursor"), "unexpected extra annotations")
    rows = response["data"]
    same(sorted(r["id"] for r in rows), sorted(r["id"] for r in load(path)), "annotation receipts")
    same(len(rows), len(notes), "annotation count")
    for note in notes:
        row, = [r for r in rows if r["name"] == note["name"]]
        check(not row["metadata"] and all(row[k] == v for k, v in note.items() if k != "result"), "source")
        expected, actual = note["result"], row["result"]
        check(set(actual) == {"score", "label", "explanation"}, "annotation fields")
        for field in ("label", "explanation"):
            same(actual[field], expected.get(field), "category")
        # Phoenix returns CODE scores as floats. Never coerce booleans, text or absent human scores.
        if note["annotator_kind"] == "CODE":
            check(type(actual["score"]) in (int, float) and actual["score"] == expected["score"], "CODE score")
        else:
            check(actual["score"] is None, "unexpected numeric opinion")


def public_review(review: dict, recorded_ns: int) -> Measurement:
    check(set(review) == {"authorized", "id", "explanation_fidelity"} and review["authorized"] is True
          and review["id"] == "H7X4" and review["explanation_fidelity"] in CATEGORIES, "public consent")
    return Measurement("Teaching · H7X4 category received", recorded_ns, recorded_ns,
                       dict(source="recorded", example="H7X4", outcome="denied", reports_empty=True))


def teach(args, plan: dict, arms: dict, *, publish: bool) -> dict:
    """The synthetic contradiction and the new worker replay are two different subjects."""
    from ...datasets.dev.m2eval.regression import INPUTS_SHA256, verify

    bundle = verify(args.teaching)
    review = load(args.review)
    folder = args.receipts / "teaching"
    project = "Experiment-" + digest(["teaching", plan["revisions"]["candidate"]])[:24]
    frozen = load(args.receipts / "dataset.json")
    inputs = {k: t.example for k, t in arms["candidate"].items()}
    pair = dict(checkpoint="none", source=INPUTS_SHA256)
    trial = submission(args.rerun, "candidate", pair, bundle["source"], plan)
    check(trial.scores["audit"] and trial.output["stop"] == "denied", "regression not verified")
    addition = dict(trial.example, teaching="H7X4")
    if publish:
        folder.mkdir(mode=0o700, exist_ok=True)
        if not (folder / "received.json").exists():
            pin(folder / "received.json", args.review.stat().st_mtime_ns)
    observation = public_review(review, load(folder / "received.json"))
    revised = folder / "dataset.json"
    if publish and not revised.exists():
        same(examples(frozen["dataset"], inputs), frozen, "dataset advanced")
        receipt = register(folder / "append.json", "datasets/upload?sync=true", dict(
            name=dataset_name(plan), action="append", inputs=[addition]))
        same(receipt["dataset_id"], frozen["dataset"], "dataset changed")
    updated = examples(frozen["dataset"], dict(inputs, H7X4=addition), load(revised)["version"] if revised.exists() else None)
    check(updated["version"] != frozen["version"] and all(
        updated["examples"][k] == v for k, v in frozen["examples"].items()), "original examples changed")
    if publish:
        pin(revised, updated)
    same(load(revised), updated, "teaching version")
    human = publish_or_verify(folder, project, "human", observation, publish)
    annotations(folder / "review.json", project, [dict(
        span_id=human, annotator_kind="HUMAN", identifier=INPUTS_SHA256, name="explanation_fidelity",
        result=dict(label=review["explanation_fidelity"]))], publish)
    worker = publish_or_verify(folder, project, "rerun", trial.traces[0], publish)
    code = publish_or_verify(folder, project, "audit", trial.audit, publish)
    annotations(folder / "score.json", project, [audit_note(trial, code)], publish)
    return dict(dataset=updated["dataset"], version=updated["version"], project=project,
                teaching=human, regression=worker, code=code)


def shadow_projection(row: dict, revision: str) -> tuple[Measurement, dict]:
    """Record the actual dispatch-to-settlement interval, distinct from SDK latency."""
    from ..m2judge.contract import DIMENSIONS, LOCAL

    check(row["status"] == "valid" and row["sent"] is True and row["identity_verified"] is True
          and row["transport_entries"] == 1 and row["provider"] == LOCAL.provider and row["model"] == LOCAL.model
          and row["study"] == "m22-shadow-v1" and row["profile"] == LOCAL.profile
          and re.fullmatch("[0-9a-f]{64}", row["prompt_sha256"]) and re.fullmatch("[0-9a-f]{40}", revision)
          and set(row["ratings"]) == set(DIMENSIONS), "unverified shadow source")
    labels = {k: row["ratings"][k]["verdict"] for k in DIMENSIONS}
    check(set(labels.values()) <= CATEGORIES, "invalid category")
    fields = dict(source="recorded", evaluator="LLM", status="valid", provider=LOCAL.provider, model=LOCAL.model,
                  revision_sha=revision, prompt_sha256=row["prompt_sha256"],
                  example=digest(["report", row["sha256"]])[:12], execution=digest(["call", row["call_id"]])[:24])
    for key in ("input_tokens", "output_tokens", "thinking_tokens", "latency_ms"):
        if row.get(key) is not None:
            check(type(row[key]) is int and 0 <= row[key] < 2**31, "usage")
            fields[key] = row[key]
    start, end = [datetime.fromisoformat(row[k]) for k in ("dispatched_at", "completed_at")]
    check(start.tzinfo and end.tzinfo and start <= end, "receipt chronology")
    return Measurement("Shadow dispatch to settlement", int(start.timestamp()*1e9), int(end.timestamp()*1e9), fields), labels


def shadow(args, *, publish: bool) -> dict:
    """Only after admission. Non-results remain in the ledger and the coverage counts."""
    admission = load(args.admission)
    check(admission["kind"] == "blind-final-admitted-v1" and admission["public_synthetic"] is True
          and admission["count"] == 40, "human admission")
    manifest = args.manifest.read_bytes()
    same(sha256(manifest).hexdigest(), admission["manifest_sha256"], "wrong study")
    rows = read_lines(args.judge_rows)
    for assigned, received in zip(json.loads(manifest), rows, strict=True):
        same({field: received[field] for field in assigned}, assigned, "wrong assignment")
    counts = Counter(r["status"] for r in rows)
    check(set(counts) <= {"valid", "unknown", "invalid", "missing", "error", "timeout", "reserved"}
          and len({(r["case"], r["repeat"]) for r in rows}) == len(rows) == 64, "study coverage")
    ready = [shadow_projection(r, args.revision) for r in rows if r["status"] == "valid"]
    check(ready and len({m.fields["execution"] for m, _ in ready}) == len(ready), "missing or duplicate judgments")
    project = "Experiment-" + digest(["shadow", args.revision, admission["manifest_sha256"]])[:24]
    folder = args.receipts / "shadow"
    if publish:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for row, labels in ready:
        name = row.fields["execution"]
        span = publish_or_verify(folder, project, name, row, publish)
        notes = [dict(span_id=span, name=k, annotator_kind="LLM", identifier=row.fields["prompt_sha256"],
                      result=dict(label=v)) for k, v in labels.items()]
        annotations(folder / f"{name}-labels.json", project, notes, publish)
    return dict(project=project, counts=counts, annotations=4 * len(ready))
