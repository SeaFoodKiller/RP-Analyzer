"""Explicit, isolated opt-ins. Neither blind labels nor the application experiment receive model opinions."""

from collections import Counter
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
import re

from ...m22.grades import check, same
from ..m13.observation import Measurement
from ..m21.public import digest, phoenix
from ..m2judge.contract import DIMENSIONS, LOCAL, SHA256, parse
from ..m2judge.study import LIMITS, PUBLIC_DIGESTS, SECOND, STUDY, TOTAL, Study, human_release, receipt_time
from .projection import load, submission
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
    from ...m22.fix03_regrade import verified_teaching

    bundle = verify(args.teaching)
    receipt = verified_teaching(getattr(args, "folder", None), args.rerun, plan, bundle["source"])
    review = load(args.review)
    folder = args.receipts / "teaching"
    project = "Experiment-" + digest(["teaching", plan["revisions"]["candidate"]])[:24]
    frozen = load(args.receipts / "dataset.json")
    inputs = {k: t.example for k, t in arms["candidate"].items()}
    pair = dict(checkpoint="none", source=INPUTS_SHA256)
    trial = submission(args.rerun, "candidate", pair, bundle["source"], plan, receipt=receipt)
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
    check(row["status"] == "valid" and row["sent"] is True and row["identity_verified"] is True
          and type(row["transport_entries"]) is int and row["transport_entries"] == 1
          and row["provider"] == LOCAL.provider and row["model"] == LOCAL.model
          and row["study"] in (STUDY, SECOND) and row["profile"] == LOCAL.profile
          and re.fullmatch("[0-9a-f]{64}", row["prompt_sha256"]) and re.fullmatch("[0-9a-f]{40}", revision)
          and set(row["ratings"]) == set(DIMENSIONS), "unverified shadow source")
    labels = {k: row["ratings"][k]["verdict"] for k in DIMENSIONS}
    check(set(labels.values()) <= CATEGORIES, "invalid category")
    fields = dict(source="recorded", evaluator="LLM", status="valid", provider=LOCAL.provider, model=LOCAL.model,
                  study=row["study"], revision_sha=revision, prompt_sha256=row["prompt_sha256"],
                  example=digest(["report", row["sha256"]])[:12], execution=digest(["call", row["call_id"]])[:24])
    for key in ("input_tokens", "output_tokens", "thinking_tokens", "latency_ms"):
        if row.get(key) is not None:
            check(type(row[key]) is int and 0 <= row[key] < 2**31, "usage")
            fields[key] = row[key]
    start, end = [datetime.fromisoformat(row[k]) for k in ("dispatched_at", "completed_at")]
    check(start.tzinfo and end.tzinfo and start <= end, "receipt chronology")
    return Measurement("Shadow dispatch to settlement", int(start.timestamp()*1e9), int(end.timestamp()*1e9), fields), labels


def utc_time(value: str) -> datetime:
    check(isinstance(value, str), "missing receipt time")
    stamp = datetime.fromisoformat(value)
    check(stamp.utcoffset() == timedelta(0), "receipt timezone")
    return stamp


def check_stage(rows: list[dict], stage: str, summary: dict, start: datetime, end: datetime) -> None:
    """Require the first study to settle before admission, including its failed calls."""
    attempts = [r for r in rows if r["status"] != "missing"]
    check(len(rows) == LIMITS[stage], "stage size")
    if stage != "second_confirm":
        check(all(r["status"] not in ("missing", "reserved") for r in rows), "unfinished first study")
    same(summary[stage], dict(planned=len(rows), reserved=len(attempts), remaining=len(rows) - len(attempts),
                              confirmed=sum(r["sent"] is True for r in attempts),
                              unknown=sum(r["sent"] is None for r in attempts),
                              unsent=sum(r["sent"] is False for r in attempts),
                              valid=sum(r["status"] == "valid" for r in attempts)), "ledger coverage")
    for row in attempts:
        reserved = utc_time(row["reserved_at"])
        sent = utc_time(row["dispatched_at"]) if row["dispatched_at"] is not None else reserved
        check(start < reserved <= sent < end, "dispatch outside stage")
        if row["completed_at"] is None:
            check(stage == "second_confirm" and row["status"] in ("unknown", "reserved"), "unsettled")
        else:
            check(sent <= utc_time(row["completed_at"]) < end, "settlement outside stage")


def admitted_rows(args, summary: dict) -> list[dict]:
    """Check the independent final receipt before opening either study's private export."""
    original = parse(args.input_admission.read_bytes())
    same(original, dict(kind="blind-input-admitted-v1", public_synthetic=True, count=40,
                        admitted_at=original["admitted_at"], **PUBLIC_DIGESTS), "input admission")
    plan = []
    for path, key in ((args.manifest, "manifest_sha256"), (args.second_manifest, "second_manifest_sha256")):
        data = path.read_bytes()
        same(sha256(data).hexdigest(), original[key], "wrong study")
        plan.extend(parse(data))
    # Reuse the executor's receipt checks with the public plan alone. No reports or human labels.
    study = Study(plan, {}, dict(admission=original))
    proof = human_release(study, args.admission.resolve(), args.admission_sha256)
    same(parse(args.release_proof.read_bytes()), dict(proof, released_at=summary["released_at"]), "release proof")
    admitted, final = receipt_time(original), receipt_time(proof)
    frozen, released = utc_time(summary["frozen_at"]), utc_time(summary["released_at"])
    now = datetime.now(UTC)
    check(SHA256.fullmatch(summary["after"]) and admitted < frozen < final <= released <= now, "study chronology")
    rows = [parse(line) for line in args.judge_rows.read_bytes().splitlines()]
    check(len({(r["study"], r["case"], r["repeat"]) for r in rows}) == len(rows) == TOTAL, "study coverage")
    calls = [r["call_id"] for r in rows if r["status"] != "missing"]
    check(len(set(calls)) == len(calls), "duplicate call")
    for assigned, received in zip(plan, rows, strict=True):
        same({field: received[field] for field in assigned}, assigned, "wrong assignment")
        check(received["reason"] != "awaiting_human_release", "unreleased export")
    windows = {"dev": (admitted, frozen), "confirm": (frozen, final), "second_confirm": (released, now)}
    for stage, (start, end) in windows.items():
        group = [r for r in rows if ("second_confirm" if r["study"] == SECOND else r["split"]) == stage]
        check_stage(group, stage, summary, start, end)
    totals = {key: sum(summary[s][key] for s in windows) for key in summary["dev"]}
    same(summary["total"], totals, "ledger totals")
    return rows


def shadow(args, *, publish: bool) -> dict:
    """Publish both studies together after human release. Keep non-results in coverage only."""
    summary = parse(args.judge_summary.read_bytes())
    rows = admitted_rows(args, summary)
    counts = Counter(r["status"] for r in rows)
    check(set(counts) <= {"valid", "unknown", "invalid", "missing", "error", "timeout", "reserved"}, "status")
    ready = [shadow_projection(r, args.revision) for r in rows if r["status"] == "valid"]
    check(ready and len({m.fields["execution"] for m, _ in ready}) == len(ready), "missing or duplicate judgments")
    project = "Experiment-" + digest(["shadow", args.revision, PUBLIC_DIGESTS])[:24]
    folder = args.receipts / "shadow"
    snapshot = digest([args.revision, args.admission_sha256, summary, rows])
    if publish:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        pin(folder / "snapshot.json", snapshot)
    same(load(folder / "snapshot.json"), snapshot, "shadow export changed")
    for row, labels in ready:
        name = row.fields["execution"]
        span = publish_or_verify(folder, project, name, row, publish)
        notes = [dict(span_id=span, name=k, annotator_kind="LLM", identifier=row.fields["prompt_sha256"],
                      result=dict(label=v)) for k, v in labels.items()]
        annotations(folder / f"{name}-labels.json", project, notes, publish)
    return dict(project=project, counts=counts, annotations=4 * len(ready))
