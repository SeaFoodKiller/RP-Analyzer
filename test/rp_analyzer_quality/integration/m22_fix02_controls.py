"""Time a real operation and compare B1 controls without another normal investigation."""

from argparse import ArgumentParser
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import sleep, time_ns

from ..evals.m22.admission import cold_rebuild
from ..evals.m22.fix02_admission import admit
from ..evals.m22.fix02_grades import grade_version
from ..evals.m22.grades import check, same, verify_report
from .m22_fix02 import applications, store, task


def same_investigation(observed: dict, reference: dict, case: dict) -> None:
    def facts(row):
        sql = row["sql"]
        reads = [(r["generation"], r["seq"], r["path"], r["status"]) for r in sorted(row["journal"], key=lambda entry: entry["seq"])]
        attempts = [(a["generation"], a["path"], a["outcome"]) for a in sql["attempts"]]
        reply, = row["replies"]
        return [reads, attempts, sql["job"]["used"], len(sql["history"]), reply["status"], verify_report(reply["result"], case, "complete")]

    same(facts(observed), facts(reference), "observer affected investigation")


def measure_wait() -> None:
    """The wait belongs inside the measured block. A second delay outside must not be included."""
    from contextlib import chdir
    from . import m22_probe

    with TemporaryDirectory() as root, chdir(root):
        m22_probe.time_operations()
        with m22_probe.investigation.span("review_findings"):
            start = time_ns()
            sleep(.04)
            end = time_ns()
        returned = time_ns()
        sleep(.06)
        sample = json.loads(Path(f"{os.getpid()}.timing").read_bytes())
        check(sample["start_ns"] <= start and start + 40_000_000 <= end <= sample["end_ns"] <= returned,
              "measurement not bounded by the operation")
        print("controlled wait ns", end - start, "recorded", sample["end_ns"] - sample["start_ns"])


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    for name in ("folder", "controls", "inventory"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads((args.folder / "plan.json").read_bytes())
    app = applications(Path.cwd(), Path(sys.executable))
    same(app["revision"], plan["revisions"]["candidate"], "wrong observer candidate")
    bundle = admit(args.inventory.read_bytes(), cold_rebuild(args.folder))
    key = "B1_complete"
    pair, = [p for p in bundle["pairs"] if p["key"] == key]
    reference = json.loads((args.folder / "candidate" / key / "observations.json").read_bytes())
    for mode in ("off", "failed"):
        slot = args.controls / mode / key
        result = task(slot, pair, bundle, Path(sys.executable), Path.cwd(), "off" if mode == "off" else "local")
        same_investigation(result, reference, bundle["sources"][pair["source"]])
        for pattern in ("*.events.jsonl", "*.timing"):
            same(len(list(slot.glob(pattern))), 0 if mode == "off" else 2, "incorrect recording mode")
        start = time_ns()
        grade = grade_version(key, bundle["sources"][pair["source"]], result)
        end = time_ns()
        if not (slot / "grade.json").exists():
            store(slot / "grade.json", grade | dict(start_ns=start, end_ns=end, grader=plan["grader"]))
        same(grade["grade"], 1, "observer affected CODE")
        print(mode, grade["status"], "delivery is a separate replay step")
    measure_wait()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
