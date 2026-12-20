"""Offline M3.1 evaluation CLI. Only use private, immutable copies of inputs and rows."""
import argparse
from collections import Counter
import csv
from pathlib import Path

from .grading import Record, grade_trial, require
from .inventory import (
    KEYS, SPLITS, TRIALS, Key, digest, encode, expected_trials, load_inventory, read_json,
    read_trials, scorer_pins, validate_study,
)
from .metrics import Trial, spend, summarize_split
from .receipts import audit_dispatches, check_selection, fingerprint


def reconcile(planned: list[Key], observed: dict[Key, Record]) -> Record:
    require(len(set(planned)) == len(planned) and set(observed) <= set(planned), "key mismatch")
    missing = [key for key in planned if key not in observed]
    return dict(planned=len(planned), executed=len(observed), missing=missing,
                blocked=dict(Counter(key[0].split("-")[0] for key in missing)),
                outcomes=dict(Counter(row["outcome"] for row in observed.values())))


def review_queue(out: Path, trials: list[Trial]) -> None:
    """Separate source material from candidate identity for independent dispute review."""
    packets = {}
    links = {}
    for trial in trials:
        for stage, grade in trial.grades.items():
            for error in grade.errors:
                i = error["index"]
                fact = trial.row[stage][i]
                packet = dict(texts=trial.case.texts, assertion=fact, reason=error["reason"])
                key = fingerprint(packet)
                packets[key] = packet
                links.setdefault(key, []).append([trial.row["proof"], stage, i])
    with (out / "review.jsonl").open("xb") as evidence:
        for key in sorted(packets):
            evidence.write(encode(dict(id=key, **packets[key])) + b"\n")
    (out / "review-links.json").write_bytes(encode(links))


def export_grades(out: Path, trials: list[Trial]) -> None:
    """Emit only executed rows in the kit format. Preserve private diagnostics separately."""
    with (out / "trials.csv").open("x", encoding="utf-8-sig", newline="") as stream, (
        out / "grades.jsonl"
    ).open("xb") as evidence:
        writer = csv.DictWriter(stream, fieldnames=TRIALS, extrasaction="ignore")
        writer.writeheader()
        for trial in trials:
            scores = {k: grade.as_record() for k, grade in trial.grades.items()}
            grade = scores["verified"]
            writer.writerow(dict(trial.row, tp=grade["tp"], fp=grade["fp"], fn=grade["fn"],
                                 critical=scores["report"]["critical"]))
            details = {k: trial.row[k] for k in (*KEYS, "proof", "outcome")}
            evidence.write(encode(dict(details, scores=scores)) + b"\n")


def evaluate(root: Path, study: Path, tested: str, pin: str, out: Path) -> int:
    config_path = study / "study.json"
    require(digest(config_path) == pin, "study configuration changed")
    config = read_json(config_path)
    validate_study(config, tested)
    cases = load_inventory(root, config["inventory_sha256"])
    mappings = check_selection(root, cases, config["selection"])
    rows = read_trials(study, cases, config, pin)
    plan = expected_trials()
    receipt = reconcile(plan, rows)
    receipt["dispatches"] = audit_dispatches(study, rows, pin, config["selection"], mappings)
    trials = []
    for key in plan:
        if key not in rows:
            continue
        row, case = rows[key], cases[key[0]]
        grades = grade_trial(row, case.reference, case.texts)
        trials.append(Trial(case, row, grades))
    out.mkdir(mode=0o700, parents=False, exist_ok=False)
    export_grades(out, trials)
    review_queue(out, trials)
    (out / "reconciliation.json").write_bytes(encode(receipt))
    summary = dict(tested_sha=tested, study_sha256=pin, **scorer_pins(),
                   unexecuted=len(receipt["missing"]), exposure=sum(
                       t.grades["report"].critical for t in trials),
                   unresolved={k: c.reference["unresolved"] for k, c in cases.items()
                               if c.reference["unresolved"]})
    for split in SPLITS:
        subset = [t for t in trials if t.case.info["split"] == split]
        if split in receipt["blocked"]:
            summary[split] = dict(status="BLOCKED", observed_spend=spend(subset))
        else:
            summary[split] = summarize_split(subset, split)
    (out / "summary.json").write_bytes(encode(summary))
    print(f"Executed {len(trials)} / {len(plan)}, missing {summary['unexecuted']}, "
          f"flagged exposures {summary['exposure']}. Review remaining semantic and authorization questions.")
    return 2 if receipt["missing"] else int(summary["exposure"] > 0)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("pins")
    verify = commands.add_parser("inventory")
    verify.add_argument("root", type=Path)
    verify.add_argument("inventory_sha256")
    score = commands.add_parser("score")
    score.add_argument("root", type=Path)
    score.add_argument("study", type=Path)
    score.add_argument("out", type=Path)
    score.add_argument("--tested", required=True)
    score.add_argument("--study-sha256", required=True)
    args = parser.parse_args()
    if args.command == "pins":
        print(encode(scorer_pins()).decode())
    elif args.command == "inventory":
        cases = load_inventory(args.root, args.inventory_sha256)
        print(f"Validated {len(cases)} paired inputs. Confirm source replay separately.")
    else:
        return evaluate(args.root, args.study, args.tested, args.study_sha256, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
