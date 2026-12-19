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


def fingerprint(*files: str) -> str:
    root = Path(__file__).resolve().parents[2]
    return sha256(b"".join(sha256((root / name).read_bytes()).digest() for name in files)).hexdigest()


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
    archived = plan["grader"] != grader_id()
    if archived:
        same(digest([plan, arm, app, receipts]), ARCHIVE[arm], "unrecognized historical receipts")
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
