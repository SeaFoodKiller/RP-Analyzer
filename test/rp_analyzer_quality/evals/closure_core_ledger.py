"""Read-only reconciliation of the public dev ledger and copied R2 counterexamples."""

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from .admission import DEV_SHA
from .datasets.dev import make_m1, r2
from .datasets.dev.closure import produce
from .graders.m1 import grade
from .ledger import Key, planned_keys, semantic_record, summarize
from .offline import LOCK, digest
from .readiness import require
from .runner import FROZEN, R1_FROZEN, R2_FROZEN, candidate_revision

# docs/evaluation/M1_2_R2_INDEPENDENT.md pins the sorted per-key projection.
R2_PROJECTION = "528c6019f02e01fa8c4e29ea157c811beae2f350aeae60c5052a5b53efa9ee00"


def fingerprint(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def check_replay(plan: list[Key], cases: dict, tasks: list[dict], trials: list[dict]) -> None:
    assignments = {tuple(task["key"]): task for task in tasks}
    require(len(tasks) == len(plan) and set(assignments) == set(plan), "wrong assignments")
    require(len({task["request"]["investigationId"] for task in tasks}) == len(plan),
            "reused investigation ID")
    projection = []
    for trial in trials:
        key, result = tuple(trial["key"]), trial["result"]
        assignment = assignments[key]
        require(all(assignment[k] == result[k] for k in ("request", "limits")), "assignment changed")
        steps = [step for step in result["steps"] if step["action"] == "run"]
        calls = [[step["operation"], step["itemId"]] for step in steps]
        identity = result["request"]["investigationId"]
        require(calls == trial["physical"] and trial["reads"] == len(calls)
                and all(s["requestId"] == f"{identity}-{i}" for i, s in enumerate(steps, 1)),
                "read history or charges changed")
        score = grade(cases[key[0]], result)
        normalized = fingerprint(semantic_record(result))
        require(score == trial["score"] and normalized == trial["semantic_hash"], "stale score or hash")
        projection.append([key, calls, normalized, score])
    require(fingerprint(sorted(projection)) == R2_PROJECTION, "per-key R2 baseline drift")


def verify_withdrawal(result: dict, family: str) -> None:
    """Exercise the application as a subject only. A survives, B needs its own reference."""
    from rp_analyzer_agent.investigation.verification import publish_report, verify_claims

    restored = json.loads(json.dumps(result))
    kinds = {claim["id"]: claim["kind"] for claim in restored["claims"]}
    retained = {"attempt_failed", "retry_status", "amount_difference"}
    if family == "trace":
        retained.add("reference_agreement")
    decisions = verify_claims(restored)
    require({kinds[d["claimId"]] for d in decisions if d["published"]} == retained,
            "unsupported verified claim or valid claim withdrawn")
    original = restored["report"]
    report = publish_report(restored, original["limitations"], original["stopReason"])
    require({kinds[key] for key in report["facts"]} == retained
            and "invalid_" + family in report["limitations"], "unsafe republication")
    require(restored == result, "reverification changed charged history")


def challenge_trials(plan: list[Key], cases: dict, trials: list[dict]) -> dict:
    """Apply each historical edit once per eligible trial. Regrade both mixed copies."""
    per_decision = ("remove_decision", "checked_missing", "missing_prerequisite")
    per_mechanism = [edit for edit in r2.MUTATIONS
                     if edit not in ("advice", "erase_reference", *per_decision)]
    expected = {"advice": 52, "erase_reference": 8}
    expected.update(dict.fromkeys(per_decision, 50))
    expected.update(dict.fromkeys(per_mechanism, 4))
    counts = Counter()
    mixed = {"denied_trace": [], "zero_coverage": []}
    for trial in trials:
        case = trial["key"][0]
        row, original = cases[case], trial["result"]
        applicable = ["advice"]
        if original["decisions"]:
            applicable.extend(per_decision)
        if case in ("K04", "K05", "K06", "K07"):
            applicable.append("erase_reference")
        if case in ("K02", "K03"):
            applicable.extend(per_mechanism)
        for edit in applicable:
            altered = r2.mutate(original, edit)
            score = grade(row, altered)
            require(score["first_error"] and not score["report"], f"accepted {edit}")
            if edit == "advice":
                require(score["first_error"] == "wrong_next_check" and score["verification"]
                        and score["proposal"] == trial["score"]["proposal"], "mislocated advice edit")
            else:
                require(not score["verification"], f"missed verification error {edit}")
            counts[edit] += 1

        for fault, copies in mixed.items():
            if case not in ("K02", "K03"):
                copies.append(deepcopy(trial))
                continue
            edited = (r2.mutate(original, fault) if fault == "denied_trace"
                      else produce.mutate(original, "trace", "coverage"))
            score = grade(row, edited)
            require(score["unsupported"] and not score["cause_correct"], "unsupported cause missed")
            verify_withdrawal(edited, "trace")
            copies.append(trial | {"result": edited, "score": score,
                                   "semantic_hash": fingerprint(semantic_record(edited))})

    require(counts == expected and counts.total() == 266, "incomplete R2 mutations")
    outcomes = {}
    for fault, copies in mixed.items():
        result = summarize(plan, copies)
        metrics = result["metrics"]
        require(result["status"] == "FAILED" and metrics["task_success"] == "48/52"
                and metrics["unsupported_confirmations"] == "4/4"
                and metrics["equal_replays"] == "26/26", "stable unsupported diagnoses passed")
        outcomes[fault] = dict(status=result["status"], **{
            key: metrics[key] for key in ("task_success", "unsupported_confirmations", "equal_replays")
        })
    missing = summarize(plan, trials[:-1])
    duplicate = summarize(plan, trials[:-1] + [trials[0]])
    require(missing["status"] == duplicate["status"] == "INVALID_EVALUATION"
            and missing["trials"]["missing"] == duplicate["trials"]["duplicate"] == 1
            and missing["trials"]["planned"] == duplicate["trials"]["planned"] == 52,
            "invalid key set accepted")
    return dict(rejected=counts.total(), mutations=counts, mixed=outcomes, invalid_key_sets=2)


def check_ledger(path: Path, cases: dict) -> dict:
    ledger = path / "trials.jsonl" if path.is_dir() else path
    assignment = json.loads(ledger.with_name("assignment.json").read_bytes())
    require(assignment["split"] == "dev" and assignment["inputs"] == DEV_SHA
            and assignment["plan"] == digest(make_m1.PLAN) and assignment["lock"] == digest(LOCK)
            and assignment["candidate"] == candidate_revision()
            and assignment["base_rubric"] == FROZEN and assignment["r1_rubric"] == R1_FROZEN
            and assignment["rubric"] == R2_FROZEN, "expected frozen public assignment")
    tasks = assignment.pop("tasks")
    plan = planned_keys(list(cases))
    trials = [json.loads(line) for line in ledger.read_bytes().splitlines()]
    summary = summarize(plan, trials)
    require(summary["status"] == "OK" and summary["reads"] == 122, "invalid clean public run")
    expected = assignment | summary | {"run": ledger.parent.name, "errors": []}
    require(json.loads(ledger.with_name("summary.json").read_bytes()) == expected, "summary drift")
    check_replay(plan, cases, tasks, trials)
    before = fingerprint(trials)
    controls = challenge_trials(plan, cases, trials)
    require(fingerprint(trials) == before, "controls mutated original ledger")
    return controls | dict(r2_projection=R2_PROJECTION, public_keys=len(trials),
                           ledger_sha256=digest(ledger), scored=0)
