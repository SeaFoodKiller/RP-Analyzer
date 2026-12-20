"""Replay the independent disagreement pair once. Append just its public case to Phoenix."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from time import time_ns

from ... import source
from ...datasets.dev.m2eval import disagreement as data, regression
from ...m22 import disagreement as grader
from ...m22.grades import check, same
from ..m21.public import digest
from .annotations import annotations, publish_or_verify
from .projection import load, prepare, public_input, submission
from .registration import audit_note, dataset_name, examples, pin, register


def evaluate(folder: Path, bundle: dict, execute: bool):
    grader.admit(bundle)
    contract = dict(inputs=data.INPUTS_SHA256, grader=sha256(Path(grader.__file__).read_bytes()).hexdigest(),
                    reader=sha256(Path(source.__file__).read_bytes()).hexdigest())
    if execute:
        from ....integration.m22_fix02 import applications, task

        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        python = Path(sys.executable)
        pin(folder / "run.json", applications(Path.cwd(), python) | contract)
        for name in grader.ARMS:
            task(folder / name, dict(checkpoint="none", source=name), dict(sources=bundle), python, Path.cwd())

    run = load(folder / "run.json")
    check(re.fullmatch("[0-9a-f]{40}", run["revision"]) and re.fullmatch("[0-9a-f]{64}", run["wheel"]),
          "invalid application provenance")
    same(run, dict(revision=run["revision"], wheel=run["wheel"]) | contract, "changed contract")
    observations = {name: load(folder / name / "observations.json") for name in grader.ARMS}
    for row in observations.values():
        same([row["wheel"], row["reader"]], [run["wheel"], run["reader"]], "different installation")
    check(len({row["result"]["request"]["investigationId"] for row in observations.values()}) == 2,
          "reused investigation")

    # Time the joint review once. A readback checks the original interval and recomputes both grades.
    started = time_ns()
    grades = grader.audit(bundle, observations)
    timing = folder / "audit.json"
    if execute and not timing.exists():
        pin(timing, dict(start_ns=started, end_ns=time_ns(), observations=digest(observations)))
    audit = load(timing)
    same(audit["observations"], digest(observations), "changed observations")
    plan = dict(revisions={"candidate": run["revision"]}, grader=run["grader"])
    trials = {}
    for name in grader.ARMS:
        path = folder / name / "grade.json"
        expected = grades[name] | dict(grader=run["grader"], start_ns=audit["start_ns"], end_ns=audit["end_ns"])
        if execute:
            pin(path, expected)
        same(load(path), expected, "changed grade")
        pair = dict(checkpoint="none", source=run["inputs"])
        trials[name] = submission(folder / name, "candidate", pair, bundle[name], plan)
    check(all(t.scores["audit"] for t in trials.values()), "failed independent regression")
    return run, trials["source"]


def display(history: Path, folder: Path, key: str, run: dict, trial, publish: bool) -> dict:
    plan, arms = prepare(history / "fix02.json", history / "compare")
    original = history / "phoenix-versions"
    frozen = load(original / "dataset.json")
    dataset = frozen["dataset"]
    inputs = {k: t.example for k, t in arms["candidate"].items()}
    same(examples(dataset, inputs, frozen["version"]), frozen, "changed comparison")
    teaching = regression.verify(history / "regression.json")
    pair = dict(checkpoint="none", source=regression.INPUTS_SHA256)
    inputs["H7X4"] = dict(public_input(pair, teaching["source"]), teaching="H7X4")
    prior = load(original / "teaching/dataset.json")
    same(examples(dataset, inputs, prior["version"]), prior, "changed teaching version")

    addition = dict(trial.example, regression=key, contrast="Untrusted log instruction")
    path = folder / "dataset.json"
    if publish:
        folder.mkdir(mode=0o700, exist_ok=True)
        if not (folder / "append.json").exists():
            same(examples(dataset, inputs), prior, "unexpected latest version")
        receipt = register(folder / "append.json", "datasets/upload?sync=true",
                           dict(name=dataset_name(plan), action="append", inputs=[addition]))
        same(receipt["dataset_id"], dataset, "changed dataset")
    updated = examples(dataset, inputs | {key: addition}, load(path)["version"] if path.exists() else None)
    check(updated["version"] != prior["version"] and all(
        updated["examples"][k] == v for k, v in prior["examples"].items()), "replaced prior examples")
    if publish:
        pin(path, updated)
    same(load(path), updated, "changed regression version")
    project = "Experiment-" + digest(["disagreement", run["revision"], run["inputs"]])[:24]
    worker = publish_or_verify(folder, project, "worker", trial.traces[0], publish)
    code = publish_or_verify(folder, project, "audit", trial.audit, publish)
    annotations(folder / "score.json", project, [audit_note(trial, code)], publish)
    return dict(dataset=dataset, version=updated["version"], project=project, worker=worker, code=code)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("run", "verify", "append", "readback"))
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--history", type=Path)
    args = parser.parse_args()
    bundle = data.verify(args.inputs)
    run, trial = evaluate(args.folder, bundle, args.action == "run")
    result = dict(revision=run["revision"], passed=2, regression=bundle["id"])
    if args.action in ("append", "readback"):
        if not args.history:
            parser.error("--history is required for Phoenix")
        result.update(display(args.history, args.folder / "phoenix", bundle["id"], run, trial,
                              args.action == "append"))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
