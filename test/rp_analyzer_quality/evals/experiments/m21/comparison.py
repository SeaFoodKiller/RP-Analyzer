"""Freeze a public comparison, run each installed worker once, then attach saved results."""

import argparse
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from rp_analyzer_agent.observation import Measurement

from ...graders import m21
from .public import BASE, dataset, inventory, phoenix, save
from .trace import CLAIMS, ENUMS, deliver


def now() -> str:
    return datetime.now(UTC).isoformat()


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def revision(root: Path) -> str:
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

    if git("status", "--porcelain", "--", "test", "src", "uv.lock", "pyproject.toml"):
        raise ValueError("Freeze code and tests before running")
    return git("rev-parse", "HEAD")


def plan(folder: Path, roots: dict[str, Path]) -> dict:
    revisions = {arm: revision(root) for arm, root in roots.items()}
    if revisions["baseline"] != BASE or revisions["candidate"] == BASE:
        raise ValueError("Two distinct checkouts required")
    pin = dataset(folder)
    return dict(revisions=revisions, dataset=pin, columns=list(m21.COLUMNS),
                grader=sha256(Path(m21.__file__).read_bytes()).hexdigest(),
                keys=[[arm, key, 1] for arm in roots for key in inventory()])


def execute(folder: Path, roots: dict, interpreters: dict) -> None:
    """No collector is needed to complete a frozen set. Never redispatch an existing key."""
    frozen = read(folder / "plan.json")
    if (frozen["revisions"] != {a: revision(r) for a, r in roots.items()}
            or frozen["grader"] != sha256(Path(m21.__file__).read_bytes()).hexdigest()
            or frozen["dataset"] != read(folder / "dataset.json")
            or frozen["keys"] != [[arm, key, 1] for arm in roots for key in inventory()]
            or len({p.parent.resolve() for p in interpreters.values()}) != 2):
        raise ValueError("Comparison inputs changed")
    rows = inventory()
    worker = Path(__file__).with_name("trial.py").resolve()
    failures = 0
    for arm, key, repeat in frozen["keys"]:
        slot = folder / f"{arm}-{key}"
        slot.mkdir(mode=0o700)
        row = rows[key]
        started = now()
        save(slot / "started.json", dict(arm=arm, key=key, repeat=repeat, started=started))
        try:
            # Only the assigned public request and evidence enter the version-specific reader.
            command = [str(interpreters[arm]), "-IB", str(worker), arm]
            completed = subprocess.run(
                command, cwd=roots[arm], env={"PATH": "/usr/bin:/bin"}, timeout=40,
                input=json.dumps({k: row[k] for k in ("request", "evidence")}), capture_output=True,
                text=True, check=True,
            )
            trial = json.loads(completed.stdout)
            if trial["elapsed"] > trial["result"]["limits"]["seconds"]:
                raise TimeoutError
            save(slot / "trial.json", trial)
            before = now()
            scores = m21.grade(row, trial["result"], trial["returns"])
            save(slot / "grade.json", dict(start_time=before, end_time=now(), scores=scores))
            failures += int(arm == "candidate" and not all(scores.values()))
            print(arm, key, [column for column, passed in scores.items() if not passed], flush=True)
        except Exception as error:
            failures += 1
            save(slot / "failure.json", dict(start_time=started, end_time=now(), error=type(error).__name__))
            print(arm, key, "failed", type(error).__name__, flush=True)
    if failures:
        raise SystemExit(1)


def output(trial: dict, telemetry: dict) -> dict:
    """Public closed-vocabulary summary. Do not copy free text, identifiers, answers or grades."""
    result = trial["result"]
    report = result["report"]
    logs = [s for s in result["steps"] if s.get("operation") == "logs"]
    reads = []
    for note in trial["returns"]:
        outcome = note.get("outcome")
        if "error" in note:
            reads.append("reader error")
        else:
            reads.append(outcome if outcome in {"ok", "denied", "partial"} else "unknown")
    summary = dict(coverage="unknown", delivery=reads, execution=telemetry["execution"],
                   trace=telemetry["export"], reports_empty="logs_empty" in report["facts"],
                   published=[kind for kind in report["facts"] if kind in CLAIMS],
                   stop=report["stopReason"] if report["stopReason"] in ENUMS["reason"] else "unknown")
    if logs:
        last = logs[-1]
        if last["outcome"] in ENUMS["outcome"]:
            summary["coverage"] = last["outcome"]
        coverage = last["coverage"]
        if last["outcome"] in ("empty", "complete", "partial"):
            for field in ("returned", "total"):
                if type(coverage.get(field)) is int and 0 <= coverage[field] < 2**31:
                    summary[field] = coverage[field]
    return summary


def measurement(raw: dict) -> Measurement:
    return Measurement(raw["operation"], raw["fields"], raw["started"], raw["ended"],
                       [measurement(child) for child in raw["children"]], raw["events"])


def register(folder: Path, experiment: dict, arm: str, key: str, example: str) -> None:
    """A missing or invalid submission occupies its assigned position with a technical error."""
    slot = folder / f"{arm}-{key}"
    if not (slot / "started.json").exists():
        raise ValueError("Unstarted key. Inspect the frozen denominator.")
    failed = (slot / "failure.json").exists()
    trial = read(slot / ("failure.json" if failed else "trial.json"))
    payload = dict(dataset_example_id=example, repetition_number=1,
                   start_time=trial["start_time"], end_time=trial["end_time"])
    if failed:
        payload.update(output={}, error="Invalid or failed execution")
    else:
        status = slot / "telemetry.json"
        if not status.exists():
            timed = trial["measured"]
            receipt = deliver(measurement(timed) if timed else None, trial["result"],
                              mode="local" if timed else "off", example=key, arm=arm,
                              project=experiment["project_name"])
            save(status, receipt)
        telemetry = read(status)
        payload.update(output=output(trial, telemetry))
        if telemetry["export"] == "ok":
            payload.update(trace_id=telemetry["trace_id"])
    run_file = slot / "registered.json"
    if not run_file.exists():
        run = phoenix(f"experiments/{experiment['id']}/runs", payload)["data"]
        save(run_file, run)
    if failed:
        return
    run_id = read(run_file)["id"]
    grade = read(slot / "grade.json")
    for name in m21.COLUMNS:
        score_file = slot / f"{name}.json"
        if not score_file.exists():
            passed = grade["scores"][name]
            annotation = dict(experiment_run_id=run_id, name=name, annotator_kind="CODE",
                              start_time=grade["start_time"], end_time=grade["end_time"],
                              result=dict(score=int(passed), label="pass" if passed else "fail"))
            save(score_file, phoenix("experiment_evaluations", annotation)["data"])


def publish(folder: Path) -> None:
    """Register saved submissions. This path never imports the business entry or executes a trial."""
    frozen = read(folder / "plan.json")
    pin = dataset(folder)
    if pin != frozen["dataset"]:
        raise ValueError("Dataset changed")
    for arm, revision_id in frozen["revisions"].items():
        arm_file = folder / (arm + ".json")
        if not arm_file.exists():
            experiment = phoenix(f"datasets/{pin['dataset']}/experiments", dict(
                version_id=pin["version"], name=f"M2.1 {arm} {revision_id[:7]}", repetitions=1,
                description="One installed replay per example. Compare delivery before interpreting a denied stop.",
                metadata=dict(arm=arm, revision=revision_id, data=pin["inputs"], grader=frozen["grader"]),
            ))["data"]
            save(arm_file, experiment)
        experiment = read(arm_file)
        if experiment["dataset_version_id"] != pin["version"] or experiment["example_count"] != 7:
            raise ValueError("Wrong experiment inventory")
        for version, key, _ in frozen["keys"]:
            if arm == version:
                register(folder, experiment, arm, key, pin["examples"][key])
        print(arm, experiment["id"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "execute", "publish"))
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--baseline-python", type=Path)
    parser.add_argument("--candidate-python", type=Path)
    args = parser.parse_args()
    roots = {"baseline": args.baseline, "candidate": Path.cwd()}
    if args.phase == "publish":
        publish(args.folder)
    elif args.phase == "freeze" and args.baseline:
        args.folder.mkdir(mode=0o700, exist_ok=True)
        save(args.folder / "plan.json", plan(args.folder, roots))
    elif args.phase == "execute" and args.baseline and args.baseline_python and args.candidate_python:
        execute(args.folder, roots, {"baseline": args.baseline_python, "candidate": args.candidate_python})
    else:
        parser.error("Supply the baseline checkout and both installed interpreters for execution.")
