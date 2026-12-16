"""Evaluator-only aggregate comparison for a human review and a saved shadow ledger.

Use the admission command only after a human independently confirms authorship, the
anonymous alias, the frozen review rules and completion before any model opinion.
A file hash alone proves none of those things. Keep every argument and output private.
"""

import argparse
from collections import Counter
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from math import ceil, isfinite
from pathlib import Path
import re
from statistics import median

from .grades import check, digest, same

DIMENSIONS = ("evidence_relevance", "explanation_fidelity", "uncertainty_handling", "next_action_usefulness")
LABELS = ("PASS", "FAIL", "UNCERTAIN")
STATUSES = ("missing", "reserved", "unknown", "valid", "invalid", "timeout", "error")
# Precommitted digests. No private reports, labels, identifiers or assignments are stored here.
MATERIALS = "218b49034eefbf94c8cd6208d745642ea698c5d6782e44b18e364313795189b2"
PLAN = "87e3a1382d7984ae61bfe5328801628b8b46759048ef35da4b0dd319dff756c0"
RULES = "f12db15b06c21a3e654614ead4c14ffcca2b808bdced1f3228a5100071e14588"
RELEASED = datetime(2026, 12, 16, 14, 36, 43, 538185, UTC)


def unique_fields(fields: list[tuple]) -> dict:
    check(len(dict(fields)) == len(fields), "duplicate key")
    return dict(fields)


def review_ratings(ratings: dict, refs: set[str]) -> None:
    check(isinstance(ratings, dict) and set(ratings) == set(DIMENSIONS), "missing rating")
    for rating in ratings.values():
        check(isinstance(rating, dict) and set(rating) == {"verdict", "note", "refs", "no_ref"}, "rating fields")
        check(rating["verdict"] in (*LABELS, "NA"), "invalid category")
        note, cited = rating["note"], rating["refs"]
        check(isinstance(note, str) and note.strip() and len(note.encode("utf-16-le")) <= 800, "missing reason")
        check(isinstance(cited, list) and all(isinstance(s, str) and s in refs for s in cited)
              and len(cited) == len(set(cited)) and rating["no_ref"] is (not cited), "wrong reference")


def verify_final(final: dict, material: dict, alias: str, received: datetime) -> dict:
    check(set(final) == {"version", "kind", "batch", "input_sha256", "reviewer", "exported_at", "records"},
          "unexpected review fields")
    same([final["version"], final["kind"], final["batch"], final["input_sha256"]],
         ["blind-review-v1", "final", material["batch"], MATERIALS], "wrong review")
    check(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", alias) and alias == final["reviewer"], "reviewer")
    stamp = datetime.fromisoformat(final["exported_at"])
    check(stamp.utcoffset() == timedelta(0) and RELEASED <= stamp <= received, "review time")
    items, records = material["items"], final["records"]
    check(isinstance(records, list) and len(records) == len(items) == 40, "incomplete review")
    answers = {}
    for row, item in zip(records, items, strict=True):
        key = item["id"]
        check(set(row) == {"id", "ratings"} and row["id"] == key and key not in answers, "review order")
        review_ratings(row["ratings"], {e["ref"] for e in item["evidence"]})
        answers[key] = row["ratings"]
    return answers


def ratio(n: int, d: int) -> float | None:
    return n/d if d else None


def comparison(pairs: list[tuple[str, str | None]]) -> dict:
    """Macro-average over classes with nonzero combined support. Preserve every missing pair."""
    matrix = {human: {judge: pairs.count((human, judge)) for judge in LABELS} for human in LABELS}
    human_n = {label: sum(matrix[label].values()) for label in LABELS}
    model_n = {label: sum(row[label] for row in matrix.values()) for label in LABELS}
    f1 = {label: ratio(2*matrix[label][label], human_n[label] + model_n[label]) for label in LABELS}
    present = [value for value in f1.values() if value is not None]
    return dict(
        planned=len(pairs), valid_applicable=sum(human_n.values()), matrix=matrix,
        human_support=human_n, model_support=model_n, f1=f1,
        absent=[label for label in LABELS if f1[label] is None], macro_f1=ratio(sum(present), len(present)),
        false_acceptance=ratio(matrix["FAIL"]["PASS"], human_n["FAIL"]),
        false_rejection=ratio(matrix["PASS"]["FAIL"], human_n["PASS"]),
        missing_by_human={label: pairs.count((label, None)) for label in (*LABELS, "NA")},
        human_na=sum(h == "NA" for h, _ in pairs), judge_na=sum(m == "NA" for _, m in pairs),
        applicability_disagreements=sum((h == "NA") != (m == "NA") for h, m in pairs if m is not None),
    )


def summarize(split: str, rows: list[dict], human: dict) -> dict:
    statuses = Counter(r["status"] for r in rows)
    valid = {(r["case"], r["repeat"]): r["ratings"] for r in rows if r["status"] == "valid"}
    subjects = [r["case"] for r in rows if r["repeat"] == 1]
    dimensions = {}
    for dimension in DIMENSIONS:
        first = [(human[k][dimension]["verdict"],
                  valid[k, 1][dimension]["verdict"] if (k, 1) in valid else None) for k in subjects]
        comparison_row = comparison(first)
        comparison_row["uncertain_all_keys"] = sum(s[dimension]["verdict"] == "UNCERTAIN" for s in valid.values())
        if split == "confirm":
            repeats = [(valid[k, 1][dimension]["verdict"], valid[k, 2][dimension]["verdict"])
                       for k in subjects if (k, 1) in valid and (k, 2) in valid]
            equal = sum(left == right for left, right in repeats)
            comparison_row["stability"] = dict(equal=equal, paired=len(repeats), unmatched=len(subjects)-len(repeats),
                                                rate=ratio(equal, len(repeats)))
        dimensions[dimension] = comparison_row
    usage = {}
    for key in ("latency_ms", "input_tokens", "output_tokens", "thinking_tokens", "cost_usd"):
        values = sorted(r[key] for r in rows if r[key] is not None)
        check(all(type(n) in (int, float) and n >= 0 and isfinite(n) for n in values), "invalid usage")
        usage[key] = dict(known=len(values), unknown=len(rows)-len(values), total=sum(values) if values else None)
        if key == "latency_ms" and values:
            usage[key].update(min=values[0], median=median(values), p95=values[ceil(.95*len(values))-1], max=values[-1])
    sent = sum(r["sent"] is True for r in rows)
    held = sum(r["sent"] is None for r in rows)
    return dict(planned=len(rows), reports=len(subjects), started=len(rows)-statuses["missing"],
                sent=sent, held=held, remaining=len(rows)-sent-held, valid_coverage=ratio(statuses["valid"], len(rows)),
                statuses={k: statuses[k] for k in STATUSES}, dimensions=dimensions, usage=usage)


def analyze(rows: list[dict], plan: list[dict], material: dict, human: dict) -> dict:
    check(len(rows) == len(plan) == 64, "missing trial records")
    items = {r["id"]: r for r in material["items"]}
    for row, assigned in zip(rows, plan, strict=True):
        same({k: row[k] for k in assigned}, assigned, "wrong trial")
        item = items[row["case"]]
        check(row["sha256"] == digest(item), "report drift")
        check(row["status"] in STATUSES and (row["sent"] is None or type(row["sent"]) is bool), "status")
        if row["status"] == "valid":
            check(row["sent"] is True and row["provider"] == "google_genai"
                  and row["model"] == "gemini-4-hydrogen", "unverified model")
            review_ratings(row["ratings"], {e["ref"] for e in item["evidence"]})
        else:
            check(row["ratings"] is None, "invalid opinion")
    return {split: summarize(split, [r for r in rows if r["split"] == split], human) for split in ("dev", "confirm")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("materials", "manifest", "rules", "final", "receipt"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--reviewer", required=True, help="Independently confirmed anonymous human alias")
    parser.add_argument("--responses", type=Path, help="Reconcile after human admission only")
    args = parser.parse_args()
    raw = {k: getattr(args, k).read_bytes() for k in ("materials", "manifest", "rules", "final")}
    hashes = {k + "_sha256": sha256(v).hexdigest() for k, v in raw.items()}
    same([hashes[k + "_sha256"] for k in ("materials", "manifest", "rules")], [MATERIALS, PLAN, RULES], "drift")
    hashes["input_sha256"] = hashes.pop("materials_sha256")
    content = json.loads(raw["materials"])
    at = datetime.now(UTC)
    answers = verify_final(json.loads(raw["final"], object_pairs_hook=unique_fields), content, args.reviewer, at)
    receipt = dict(kind="blind-final-admitted-v1", public_synthetic=True, count=40, **hashes)
    if args.responses is None:
        with args.receipt.open("x") as stream:
            json.dump(receipt | dict(admitted_at=at.isoformat()), stream, sort_keys=True)
        print("ADMITTED 40")
        return 0
    recorded = json.loads(args.receipt.read_bytes(), object_pairs_hook=unique_fields)
    admitted = datetime.fromisoformat(recorded.pop("admitted_at"))
    same(recorded, receipt, "changed human baseline")
    check(admitted <= at, "admission time")
    verify_final(json.loads(raw["final"]), content, args.reviewer, admitted)
    rows = [json.loads(line, object_pairs_hook=unique_fields) for line in args.responses.read_bytes().splitlines()]
    print(json.dumps(analyze(rows, json.loads(raw["manifest"]), content, answers), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
