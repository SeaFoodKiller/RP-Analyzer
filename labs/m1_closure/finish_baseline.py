"""Complete only the remaining zero-dispatch A keys of the interrupted CLOSE-02 plan."""

import fcntl
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from test.rp_analyzer_quality.evals.experiments.m14 import live

PLAN = "b66f918cd1cf349512c2f22eefbd4f96d296f5ff724d78e01e2c8bcdde2e79ec"
PREFIX = "eb46d0728dea8889e33163717cb45a8825470c526e0daba3b05b3fa1226bcd89"
FROZEN = {
    "reservations.jsonl": "48310ff0c64b75878dbb3614d56a89319737f0e0feb821202016693435fe4358",
    "receipts.jsonl": "10aa9a03210ab472b3009fb6b8114bd8c81afffa556101e7dc592e398c3e2dca",
}


def remaining_baselines(folder: Path) -> list[tuple]:
    """The original 125 terminals and unmatched hold must remain byte-identical."""
    path = folder / "trials.jsonl"
    live.require(live.digest(folder / "plan.json") == PLAN and live.digest(path) == PREFIX,
                 "different plan or already continued")
    for file, expected in FROZEN.items():
        live.require(live.digest(folder / file) == expected, "dispatch record changed")
    trials = live.records(path)
    live.require([live.key_of(t) for t in trials] == live.ORDER[:125], "unexpected prefix")
    live.require(trials[-1]["navigation"]["reason"] == "TIMEOUT"
                 and trials[-1]["transport"] is None, "different interruption")
    return [key for key in live.ORDER[125:] if key[2] == "A"]


def main() -> None:
    sys.addaudithook(live.deny_network)
    root = live.study_root()
    folder = root / live.RUN
    with (folder / "reservations.jsonl").open("rb") as lock, TemporaryDirectory() as scratch:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        keys = remaining_baselines(folder)
        live.require(len(keys) == 23, "wrong remaining assignment count")
        plan = live.execution_plan(root)
        original = live.strict_json((folder / "plan.json").read_bytes())
        live.require(json.loads(json.dumps(plan)) == original, "candidate drift")
        rows = {r["case_no"]: r for r in live.inputs.load(root / "inputs.json")}
        admitted = {live.key_of(t): t for t in live.records(root / "mock-m1-close-02/trials.jsonl")}
        python, wheel = live.prepare_candidate(Path(scratch).resolve())
        live.require(wheel == plan["wheel"], "wheel drift")
        live.preflight(python, live.HERE / "live_score.py")
        identity = {k: plan[k] for k in ("candidate", "run", "mode", "suite")}
        for key in keys:
            case, rep, arm = key
            current = live.trials.investigate_once(python, rows[case], key)
            record, source, view, _, _ = current
            live.require(arm == "A" and view is not None and source.authorized()
                         and source.limits == live.LIMITS
                         and live.same_investigation(record, admitted[key]), "baseline drift")
            trial = live.trials.recommend(key, current, None)
            trial.update(**identity, case_no=case, rep=rep, arm=arm, transport=None)
            live.require(trial["proposal"] is None and trial["navigation"]["origin"] == "A",
                         "unexpected proposal")
            live.append(folder / "trials.jsonl", trial)
        live.require(plan == live.execution_plan(root), "changed plan")
        print("23 offline baselines completed. Dispatch remains stopped.")


if __name__ == "__main__":
    main()
