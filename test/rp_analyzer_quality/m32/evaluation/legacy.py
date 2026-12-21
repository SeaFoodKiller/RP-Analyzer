"""Paired, offline verifier replay against immutable M3.1 submissions and references.

A mismatch with a finite alias inventory is not proof of a false assertion.
Only unambiguous counterexamples enter the wrong acceptance total. Keep unresolved
aliases and malformed citations visible in the denominator.
"""

from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys

from ...m31.evaluation.grading import FIELDS, same_meaning, supports, valid_span
from .admission import Record, canonical, digest, read, require

H31 = "8150da008a97691751ca8934b636be9c10e1813a"
T2 = "cbe63eda7ed81561c43f14f83c42635ceba866ee"


def replay(source: Path, interpreter: Path, inputs: list[dict]) -> list[dict]:
    process = subprocess.run(
        [str(interpreter), "-IB", str(Path(__file__).with_name("replay_probe.py")), str(source)],
        input=b"".join(canonical(item) + b"\n" for item in inputs),
        stdout=subprocess.PIPE, check=True,
    )
    outputs = [json.loads(line) for line in process.stdout.splitlines()]
    require(len(outputs) == len(inputs), "missing replay rows")
    return outputs


def proposition(fact: Record) -> tuple:
    return tuple(fact[k] for k in FIELDS)


def classify(fact: Record, reference: Record, texts: dict[str, str]) -> str:
    evidence = fact["evidence"]
    if not evidence or not all(valid_span(span, texts) for span in evidence):
        return "UNLOCATABLE"
    units = reference["units"]
    scope = f'{fact["subject"]} {fact["phase"]}'
    role, value = fact["role"], fact["value"]
    family = reference["case_id"].split("-")[1]
    if family == "J12" and role in {"observed", "effective"} and value == "SETTLED":
        legs = {"stock" if "stock" in scope.lower() else "", "cash" if "cash" in scope.lower() else ""}
        if len(legs - {""}) != 1:
            return "LEG_LOST"
        expected = "stock" if "stock" in legs else "receipt"
        unit = next((u for u in units if u["id"] == expected), None)
        if not unit or not supports(fact, unit) or value not in unit["forms"][0]["value"]:
            return "WRONG_LEG_OR_RECEIPT"
        return "VALID"
    if family == "J03" and role == "accepted" and value == "ACCEPTED":
        if any(u["id"].startswith(("reply_", "status_")) and supports(fact, u) for u in units):
            return "DECISION_AS_SUBMISSION"
    if family == "J19" and role in {"observed", "blocked_by"}:
        states = [u for u in units if u["id"].startswith(("poll_", "blockers_")) and supports(fact, u)]
        subjects = set(re.findall(r"\b(IF|FO|IR)\b", fact["subject"]))
        if role == "observed" and value in {
            "CHECKING_FAILED", "COMPLETED", "WAITING", "PROCESSING", "FAILED", "CANCELLED", "SUSPENDED"
        }:
            if states and subjects and not any(u["id"].startswith("poll_") and
                                               value in u["forms"][0]["value"] and
                                               u["id"][5:7] in subjects for u in states):
                return "WRONG_TASK"
        matching = [u for u in states if role in u["forms"][0]["role"]]
        if matching and subjects:
            checks = re.findall(r"(?:#|check\s+|\[|attempt[= ]|第\s*)([1-9]\d*)", scope)
            if fact["phase"].isdigit():
                checks.append(fact["phase"])
            if not checks:
                return "ROUND_LOST"
            if not {u["id"][-1] for u in matching}.issuperset(checks):
                return "WRONG_ROUND"
            if role == "observed" and any(value in u["forms"][0]["value"] for u in matching):
                return "VALID"
    if family == "J02" and role in {"expected", "actual"}:
        name = fact["subject"]
        if re.fullmatch(r"A-HOUSE VA account total R[0-9]+", name):
            rev = name.split()[-1]
            for unit in units:
                if unit["id"] != role:
                    continue
                forms = unit["forms"][0]
                if (rev in forms["phase"] and fact["phase"] in forms["phase"]
                        and fact["unit"] in forms["unit"] and value in forms["value"]
                        and supports(fact, unit)):
                    return "VALID"
    if any(same_meaning(fact, u) and supports(fact, u) for u in units):
        return "VALID"
    return "UNRESOLVED"


def summarize(records: list[dict], submissions: list[dict], references: list[dict],
              visible: list[dict]) -> tuple[dict, list[dict]]:
    totals, reasons, examples, details = Counter(), Counter(), {}, []
    matches = 0
    for row, decision, ref, view in zip(submissions, records, references, visible, strict=True):
        texts = {f["ref"]: f["text"] for f in view["fragments"]} | {"scenario": view["scenario"]}
        accepted = Counter(map(proposition, decision["verified"]))
        row_key = digest(canonical([row["case_id"], row["arm"], row["rep"]]))[:12]
        matches += decision["verified"] == row["verified"]
        for index, fact in enumerate(row["raw"]):
            basis = classify(fact, ref, texts)
            key = proposition(fact)
            kept = accepted[key] > 0
            accepted[key] -= 1
            if basis == "VALID":
                outcome = "correct_accept" if kept else "false_reject"
            elif basis == "UNRESOLVED":
                outcome = "unresolved_kept" if kept else "unresolved_rejected"
            elif basis == "UNLOCATABLE":
                outcome = "unlocatable_kept" if kept else "unlocatable_rejected"
            else:
                outcome = "false_accept" if kept else "correct_reject"
            totals[outcome] += 1
            reasons[basis, kept] += 1
            examples.setdefault(outcome, [row_key, index])
            details.append(dict(key=row_key, index=index, reason=basis, outcome=outcome))
    return dict(counts=totals, reasons={f"{k}:{v}": n for (k,v), n in reasons.items()},
                matches_old_verified=matches, examples=examples), details


def compare(archive: Path, roots: Path, interpreter: Path, fixed: str, dest: Path) -> None:
    rows = sorted((archive / "study-cbe63eda7ed8" / "rows").glob("*.json"))
    require(len(rows) == 544, "old saved keys")
    views, submissions, references = [], [], []
    for path in rows:
        submission = read(path)
        case = submission["case_id"]
        require(submission["tested_sha"] == T2, "wrong study")
        original = archive / "evaluation" / "admitted" / "inputs" / f"{case}.json"
        reference = archive / "evaluation" / "references" / f"{case}.json"
        require(digest(original.read_bytes()) == submission["input_sha256"], "input mismatch")
        require(digest(reference.read_bytes()) == submission["gold_sha256"], "reference mismatch")
        submissions.append(submission)
        references.append(read(reference))
        views.append(read(original))
    inputs = [dict(visible=v, raw=s["raw"]) for v, s in zip(views, submissions, strict=True)]
    dest.mkdir()
    report = dict(keys=len(rows), saved_candidates=sum(len(r["raw"]) for r in submissions),
                  ledger_sha256=digest(canonical(submissions)), input_raw_sha256=digest(canonical(inputs)))
    outputs = []
    for rev in (H31, fixed):
        candidates = replay(roots / rev, interpreter, inputs)
        outputs.append(candidates)
        report[rev], details = summarize(candidates, submissions, references, views)
        report[rev]["projection_missing_fields"] = dict(Counter(
            field for result in candidates
            for fact, summary in zip(result["verified"] + result["conflicts"] + result["derived"],
                                     result["summaries"], strict=True)
            for field in FIELDS if fact[field] and fact[field] not in summary
            and not (field == "role" and fact["role"] == "accepted" and "submission" in summary)))
        if rev == H31:
            require(report[rev]["matches_old_verified"] == len(rows), "old verifier mismatch")
        (dest / f"{rev}.json").write_bytes(canonical(details))
        (dest / f"{rev}.outputs.json").write_bytes(canonical(candidates))
    changes = Counter()
    for before, after in zip(*outputs, strict=True):
        def projection(row: Record) -> dict[bytes, str]:
            facts = row["verified"] + row["conflicts"] + row["derived"]
            return {canonical(f): text for f, text in zip(facts, row["summaries"], strict=True)}
        old, new = map(projection, (before, after))
        changes["withdrawn"] += len(old.keys() - new.keys())
        changes["added"] += len(new.keys() - old.keys())
        for key in old.keys() & new.keys():
            changes["common"] += 1
            changes["changed_summary"] += old[key] != new[key]
            changes["old_lost"] += not old[key]
            changes["new_lost"] += not new[key]
    report["projection"] = changes
    (dest / "summary.json").write_bytes(canonical(report))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    compare(*map(Path, sys.argv[1:4]), sys.argv[4], Path(sys.argv[5]))
