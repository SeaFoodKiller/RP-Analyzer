"""Verify measured comparisons offline. Save any new scores separately from the original study."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
from time import time_ns

from .fix02_grades import audit_native, grade_version
from .grades import check, digest, same

# The original public study predates per-slot receipts. Pin the complete ordered assignment,
# installation and original grade/observation pairs for each arm. No expected verdict is encoded.
ARCHIVE = {
    "baseline": "fac24cee4072452b627aebed8c327b339c4b4b119736b73d2724dee78d3990a3",
    "candidate": "4f32c437ba8b3a9a04f87ca794800a25febb756ad084401e2d24a3c198c323fa",
    "native": "778086909874e64538d2e2c3f9d836c150c230b2a926118ebcba86ddce0f4b9f",
}


# The FIX-03 publication already bound each grade to an execution. Pin this exact
# second archive separately. Its bindings must still verify under a new grader.
BOUND_ARCHIVE = {
    "baseline": "7aed7001db9542c9f2a7d45601f3a5d4d2d8b1ea24f07c8444fecfeeadeb17fe",
    "candidate": "9c1bf32df71154a457caba195ee1b6bf2e6ed889bd3d41bcff4bd1acce3b8dcb",
    "native": "bc52ad4800985294ee2e1113e0101f2ad5dc39d6412dbb9eca5c26d155626ddf",
}

# The closeout comparison also predates the stricter expiry check. Retain
# its exact receipts for regrading, with the original bindings still required.
CLOSEOUT_ARCHIVE = {
    "baseline": "57d0f875446ed290587c80a0a8de8e585e6eb481e79acb61d57613a09f474b7b",
    "candidate": "74b427c376d67304aa2bad5063daf08a34b520852fea44d8d3461b631546b9b5",
    "native": "5e51c3c89362920e91dbef8836bcfa6b1232ace404d393fb2b9dbdaa60a076dd",
}


def fingerprint(*files: str) -> str:
    root = Path(__file__).resolve().parents[2]
    return sha256(b"".join(sha256((root / name).read_bytes()).digest() for name in files)).hexdigest()


def driver_id() -> str:
    return fingerprint("integration/m22_probe.py", "integration/m22_fix02.py", "evals/m22_process.py",
                       "evals/m22/scenarios.py", "evals/experiments/m21/trial.py", "evals/source.py")


def grader_id() -> str:
    return fingerprint(*(f"evals/m22/{m}.py" for m in (
        "grades", "audit", "fix01_grades", "fix02_grades", "fix02_audit", "fix02_admission",
        "fix03_audit", "fix03_regrade"
    )), "evals/graders/m21.py")


def assignment(arm: str, key: str, app: dict) -> dict:
    return dict(arm=arm, key=key, revision=app["revision"], wheel=app["wheel"],
                driver=app["driver"], inputs=app["inputs"])


def measured_grade(arm: str, key: str, case: dict, observed: dict, app: dict, *, archived=False) -> dict:
    identity = assignment(arm, key, app)
    if not archived:
        same(observed["assignment"], identity, "wrong execution assignment")
    if "evidence" in case:
        reader = sha256((Path(__file__).parents[1] / "source.py").read_bytes()).hexdigest()
        same([observed["wheel"], observed["reader"]], [app["wheel"], reader], "wrong offline installation")
    start = time_ns()
    verdict = (audit_native if arm == "native" else grade_version)(key, case, observed)
    return verdict | dict(start_ns=start, end_ns=time_ns(), grader=grader_id(),
                          binding=identity | dict(observations=digest(observed)))


def verified_teaching(folder: Path, slot: Path, plan: dict, case: dict) -> tuple[dict, dict]:
    """Validate the separately frozen teaching execution before reading a category or writing a receipt."""
    from ..datasets.dev.m2eval.regression import INPUTS_SHA256
    from ..datasets.dev.m22 import fix02
    from ..experiments.m2eval.projection import BASE

    check(folder is not None and slot is not None, "missing teaching assignment")
    expected = folder / "teaching" / "H7X4"
    check(slot.resolve() == expected.resolve() and not expected.is_symlink()
          and not expected.parent.is_symlink(), "wrong teaching slot")
    app = json.loads((folder / "candidate.json").read_bytes())
    check(re.fullmatch("[a-f0-9]{40}", app["revision"]) and app["revision"] != BASE
          and re.fullmatch("[a-f0-9]{64}", app["wheel"]), "missing candidate installation")
    same(app, dict(wheel=app["wheel"], driver=driver_id(), revision=app["revision"], inputs=fix02.INPUTS_SHA256),
         "wrong candidate driver or input")
    same(plan, dict(driver=app["driver"], inputs=app["inputs"], grader=grader_id(), repeat=1,
                    keys=[r["key"] for r in fix02.build()["pairs"]],
                    revisions=dict(baseline=BASE, candidate=app["revision"])), "wrong teaching plan")
    observed = json.loads((slot / "observations.json").read_bytes())
    saved = json.loads((slot / "grade.json").read_bytes())
    score = measured_grade("teaching", "H7X4", case, observed, app | dict(inputs=INPUTS_SHA256))
    same(saved, score | dict(start_ns=saved["start_ns"], end_ns=saved["end_ns"]), "wrong teaching grade")
    check(type(saved["start_ns"]) is type(saved["end_ns"]) is int
          and 0 < saved["start_ns"] <= saved["end_ns"], "teaching grade clock")
    check(score["grade"] == 1, "failed teaching replay")
    return observed, saved


def verified_arm(folder: Path, arm: str, bundle: dict, plan: dict, *, out: Path | None = None) -> dict:
    """Only return the exact objects checked here. Never reopen them during projection."""
    def read(path):
        return json.loads(path.read_bytes())

    label = "candidate" if arm == "native" else arm
    app = read(folder / f"{label}.json")
    check(re.fullmatch("[a-f0-9]{64}", app["wheel"]), "missing wheel")
    same(app, dict(wheel=app["wheel"], driver=plan["driver"], revision=plan["revisions"][label],
                   inputs=plan["inputs"]), "wrong installation")
    rows = (bundle["pairs"] if arm != "native" else
            [p for p in bundle["native"] if p["key"] not in plan["keys"]])
    receipts = {}
    for row in rows:
        slot = folder / arm / row["key"]
        receipts[row["key"]] = (read(slot / "observations.json"), read(slot / "grade.json"))
    archived = False
    if plan["grader"] != grader_id():
        fingerprint = digest([plan, arm, app, receipts])
        archived = fingerprint == ARCHIVE[arm]
        if not archived:
            check(fingerprint in (BOUND_ARCHIVE[arm], CLOSEOUT_ARCHIVE[arm]), "unrecognized historical receipts")
    for row in rows:
        key = row["key"]
        observed, saved = receipts[key]
        score = measured_grade(arm, key, bundle["sources"][row["source"]], observed, app, archived=archived)
        expected = score | dict(start_ns=saved["start_ns"], end_ns=saved["end_ns"], grader=plan["grader"])
        if archived:
            del expected["binding"]
        same(saved, expected, "grade differs from independent replay")
        if out:
            target = out / arm / key
            target.mkdir(mode=0o700, parents=True)
            with (target / "grade.json").open("x") as file:
                json.dump(score | dict(previous=saved), file, sort_keys=True)
    return receipts


def main() -> None:
    from ..experiments.m2eval.projection import approved_inputs

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--history", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads((args.history / "plan.json").read_bytes())
    bundle = approved_inputs(args.inventory, plan)
    args.out.mkdir(mode=0o700)
    for arm in ("baseline", "candidate", "native"):
        records = verified_arm(args.history, arm, bundle, plan, out=args.out)
        print(arm, sum(g["grade"] for _, g in records.values()), "/", len(records), "all verdicts reproduced")


if __name__ == "__main__":
    main()
