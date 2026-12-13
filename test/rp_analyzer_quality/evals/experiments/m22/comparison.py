"""Register the admitted continuous and resumed pair. No worker, model or RP imports."""

from datetime import UTC, datetime
import json
from pathlib import Path
import re

from ...m22.admission import EXPERIMENT, PUBLIC_SHA, admit
from ...m22.grades import check, same
from ..m21.public import digest, phoenix, save
from .trace import Trial, compare_controls, deliver, recorded_trial


ARMS = {"continuous": ("S7-complete", "S7-page2_timeout"), "resumed": ("S3-page1", "S7-resume_timeout")}
CONTROL = "S3-page1"
GRADE = "m22-recovery"


def prepare(inventory: Path, local: Path, off: Path, failed: Path, candidate: str) -> dict[str, Trial]:
    """Pin one version and two public business inputs. Only the interruption changes per arm."""
    check(re.fullmatch("[0-9a-f]{40}", candidate), "expected a commit SHA")
    bundle = admit(inventory.read_bytes())
    saved = json.loads((local / "results.json").read_bytes())
    check(EXPERIMENT <= saved.keys(), "missing admitted trial")
    trials = {}
    for arm, keys in ARMS.items():
        for key in keys:
            script = bundle["scenarios"][key]
            source = bundle["sources"][script["source"]]
            example = dict(example=digest([source, bundle["budget"]])[:12],
                           task="Investigate the original failure", http_limit=script["http_limit"],
                           child_b_page_1="20/21", child_b_page_2="1 row" if script["source"] == "complete" else "timeout")
            trials[key] = recorded_trial(local, key, saved[key], example, resumed=arm == "resumed")
    for left, right in zip(*ARMS.values(), strict=True):
        same(trials[left].example, trials[right].example, "business input changed")
    executions = [e for key in EXPERIMENT for e in saved[key]["executions"]]
    for name, directory in (("off", off), ("failed", failed)):
        result = json.loads((directory / "results.json").read_bytes())[CONTROL]
        executions.extend(result["executions"])
        trials[name] = recorded_trial(directory, CONTROL, result, trials[CONTROL].example,
                                      resumed=True, observed=name != "off")
        compare_controls(trials[CONTROL], trials[name])
    check(len(executions) == len(set(executions)), "duplicate recording")
    check_decision(trials[CONTROL])
    return trials


def check_decision(trial: Trial) -> None:
    """Only annotate the observed, independently supported transition from 20/21 to 21/21."""
    before, after = trial.traces
    prefix, = [e.fields for e in before.children if e.fields.get("owner") == "Child B"]
    events = [e.fields for e in after.children]
    restored, = [e for e in events if e["event"] == "restored"]
    cached, = [e for e in events if e["event"] == "cached" and e["seq"] == prefix["seq"]]
    final, = [e for e in events if e["event"] == "saved" and e.get("operation") == "logs"]
    verified, = [e for e in events if e["event"] == "verified"]
    committed, = [e for e in events if e["event"] == "committed"]
    authorized, = [e for e in events if e["event"] == "authorized"]
    check(prefix["returned"] == 20 and prefix["total"] == 21 and restored["checkpoint_hit"]
          and final.get("page") == 2 and final.get("returned") == 1 and final.get("total") == 21
          and authorized["order"] < restored["order"] < cached["order"] < final["order"]
          < verified["order"] < committed["order"]
          and verified["outcome"] == trial.output["stop"] == "complete"
          and "status_mismatch" in trial.output["facts"] and trial.grade == 1, "unconfirmed recovery")


def timestamp(ns: int) -> str:
    seconds, nanos = divmod(ns, 10**9)
    return datetime.fromtimestamp(seconds, UTC).replace(microsecond=nanos // 1000).isoformat()


def examples(dataset: str, trials: dict[str, Trial]) -> dict:
    data = phoenix(f"datasets/{dataset}/examples")["data"]
    rows = data["examples"]
    check(data["dataset_id"] == dataset and len(rows) == 2 and all(
        not row["metadata"] and not row["output"] and not row["source"] for row in rows), "dataset inventory")
    by_input = {digest(row["input"]): row["id"] for row in rows}
    ids = {key: by_input[digest(trial.example)] for key, trial in trials.items() if key in EXPERIMENT}
    check(len(set(ids.values())) == 2, "duplicate example")
    return dict(dataset=dataset, version=data["version_id"], ids=ids)


def upload(trials: dict[str, Trial], candidate: str, folder: Path) -> None:
    """One opt-in registration. Preserve the IDs for GET-only checks, including interrupted uploads."""
    folder.mkdir(mode=0o700)
    dataset = phoenix("datasets/upload?sync=true", dict(
        action="create", name=f"RP Analyzer M2.2 · Public pagination {candidate[:8]}",
        description="Child B, 20 of 21 rows on page one. Compare the final row with a page two timeout.",
        inputs=[trials[key].example for key in ARMS["continuous"]],
    ))["data"]["dataset_id"]
    pin = examples(dataset, trials)
    save(folder / "dataset.json", pin)
    for arm, keys in ARMS.items():
        injection = "SIGKILL after saving page 1, then restart" if arm == "resumed" else "No interruption"
        experiment = phoenix(f"datasets/{dataset}/experiments", dict(
            version_id=pin["version"], repetitions=1, name=f"M2.2 {arm} {candidate[:8]}",
            description=f"{injection}. Recorded event windows. Each marker has zero duration.",
            metadata=dict(arm=arm, candidate=candidate, inputs=PUBLIC_SHA),
        ))["data"]
        save(folder / f"{arm}.json", dict(id=experiment["id"]))
        project = experiment["project_name"]
        for key in keys:
            trial = trials[key]
            receipts = [deliver(window, project, "local") for window in trial.traces]
            save(folder / f"{key}.json", receipts)
            check(all(r["export"] == "ok" for r in receipts), "lost local trace")
            traces = [r["trace_id"] for r in receipts]
            # Phoenix links one trace per run. Keep both IDs on the single resumed submission.
            run = phoenix(f"experiments/{experiment['id']}/runs", dict(
                dataset_example_id=pin["ids"][key], repetition_number=1, trace_id=traces[-1],
                output=trial.output | dict(traces=traces), start_time=timestamp(trial.traces[0].start_ns),
                end_time=timestamp(trial.traces[-1].end_ns),
            ))["data"]
            instant = timestamp(trial.grade_ns)
            phoenix("experiment_evaluations", dict(
                experiment_run_id=run["id"], name=GRADE, annotator_kind="CODE",
                start_time=instant, end_time=instant, result=score(trial),
            ))
        if arm == "resumed":
            save(folder / "off.json", deliver(None, project, "off"))
            save(folder / "failed.json", [deliver(t, project, "failed") for t in trials["failed"].traces])


def score(trial: Trial) -> dict:
    return dict(score=trial.grade, label="pass" if trial.grade else "fail")
