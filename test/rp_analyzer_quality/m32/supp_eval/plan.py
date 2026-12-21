"""Reconcile immutable authorization receipts and emit the new plan without labels in the allowlist."""

import csv
from pathlib import Path
import sys

from ..evaluation.admission import canonical, digest, read, require, rows
from ..evaluation.grade import grader_hash
from ..evaluation.study import reconcile

HISTORICAL = ("A", "B")
MODEL = ("C0", "C", "Cblind")
PACK = ("B", "C", "Cblind", "Drop", "Swap")
ARMS = ("A", "B0", "B", *MODEL, "Drop", "Swap")
TRIALS = "98bad709b86c722e8927113152da30e9f16e2e80aa428ff8075ba7a69a1b32de"
SCORES = "cc1a3ec51b707530adf2a4420ce4fac32faca4f12e6b838016d06f2bd5efaae7"
FREEZE = "23cdc653b8ad5aaa7b3221427a3068c67e5a28f8589fbb3346e33734ea5fb6aa"


def sha(path: Path) -> str:
    return digest(path.read_bytes())


def save(path: Path, data: object) -> None:
    with path.open("xb") as file:
        file.write(canonical(data))


def expand(original: list[dict]) -> list[dict]:
    return [row | dict(arm=arm, rep=rep)
            for row in original if row["arm"] == "A" for arm in ARMS
            for rep in range(1, 4 if arm in MODEL else 2)]


def inventory(root: Path, audit: Path) -> None:
    old = root / "proof/evaluation"
    sealed = root / "proof/confirmation"
    private = root / "private"
    freeze = read(old / "freeze.json")
    require(sha(old / "freeze.json") == FREEZE and freeze["grader_sha256"] == grader_hash(),
            "old rubric changed")
    require(sha(sealed / "trials.json") == TRIALS and sha(sealed / "evaluation/scores.json") == SCORES,
            "old reports changed")
    for path in (private / "evaluation/visible.final.json", private / "producer/first/inputs.csv",
                 private / "producer/cold/inputs.csv", private / "producer/sealed.json",
                 audit / "plan_ab.csv", audit / "admission.json"):
        require(sha(path) == freeze[path.name], f"admission changed {path.name}")
    require(sha(audit / "receipts.json") == sha(old / "receipts-confirmation.json"),
            "historical service evidence mismatch")
    plan = rows(audit / "plan_ab.csv")
    verified = reconcile(plan, read(sealed / "trials.json"), read(private / "evaluation/visible.final.json"))
    entries = [dict(example=x, visible_sha256=digest(canonical(t["visible"])))
               for (x, arm, _), t in verified.items() if arm == "A"]
    entries.sort(key=lambda t: t["example"])
    require(len(entries) == len({t["visible_sha256"] for t in entries}) == 24, "not 24 distinct views")
    save(audit / "allowlist.json", entries)
    extended = expand(plan)
    require(len(extended) == 336, "wrong study size")
    with (audit / "plan.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(plan[0]))
        writer.writeheader()
        writer.writerows(extended)
    manifest = dict(original_grade=grader_hash(), trials=TRIALS, scores=SCORES, freeze=FREEZE,
                    visible=freeze["visible.final.json"], plan=sha(audit / "plan.csv"),
                    allowlist=sha(audit / "allowlist.json"), pack=freeze["pack"],
                    service=sha(audit / "receipts.json"), historical=48,
                    experiments=288, interventions=48, total=336)
    save(audit / "manifest.json", manifest)
    print(canonical(manifest).decode())


if __name__ == "__main__":
    inventory(*map(Path, sys.argv[1:]))
