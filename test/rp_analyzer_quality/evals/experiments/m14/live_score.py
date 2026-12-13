"""Read-only live audit for M1-CLOSE-02. No adapter, credential, network or provider import."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from . import score
from .admission import INPUT_SHA, REFERENCE_SHA, ROOT, admit, canonical, digest, require, strict_json
from .canary_review import disposition
from .live_metrics import dispatch_policy, execution, paired_results, token_counts

RUN = "live-m1-close-02"
PLAN = score.assignments("mock")  # Shared seed and rotation. No simulated choices in the live path.
EVAL = Path(__file__).resolve().parents[2]
M14 = "test/rp_analyzer_quality/evals/experiments/m14/"
FINISH = {None, "STOP", "MAX_TOKENS", "SAFETY", "RECITATION", "BLOCKLIST",
          "PROHIBITED_CONTENT", "OTHER", "UNKNOWN"}
FIELDS = {"strict", "signature", "model_status", "projected", "applied", "token_fields"}
INVALID = (KeyError, IndexError, ValueError, AttributeError, TypeError, AssertionError, OSError)


def file_digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def evaluator_digest() -> str:
    files = [f"experiments/m14/{name}.py" for name in
             ("admission", "score", "canary_review", "live_score", "live_metrics", "live_checks", "selection")]
    files += ["graders/m1.py", "graders/history.py", "graders/support.py"]
    return digest({file: file_digest(EVAL / file) for file in files})


def sender_digest() -> str:
    files = [M14 + name + ".py" for name in
             ("live", "live_sender", "provider", "trials", "budget", "navigation", "view", "canary_policy")]
    files.append("labs/m1_closure/sender.py")
    return digest({file: file_digest(ROOT / file) for file in files})


def ledger(path: Path) -> list[dict]:
    if not path.exists():
        return []
    raw = path.read_bytes()
    require(not raw or raw.endswith(b"\n"), "truncated ledger")
    return [strict_json(line) for line in raw.splitlines()]


def verify_plan(folder: Path, manifest: str, candidate: str, wheel: str) -> dict:
    """This externally pinned manifest must bind the actual reviewed sender, grader and order."""
    path = folder / "plan.json"
    require(folder.name == RUN and file_digest(path) == manifest, "manifest binding")
    plan = strict_json(path.read_bytes())
    expected = dict(run=RUN, mode="live", suite="m14-v1", candidate=candidate, wheel=wheel,
                    inputs=INPUT_SHA, lock=file_digest(ROOT / "uv.lock"), seed=1404,
                    order=PLAN, order_sha256=digest(PLAN), study="M1-CLOSE-02",
                    profiles={k: v for k, v in score.ARMS.items() if k != "A"},
                    sdk="3.6.1", prompt="m14-v1", sender=sender_digest(), evaluator=evaluator_digest(),
                    reference=REFERENCE_SHA, executor="delivery-lead", research_exception=True,
                    max_output=16384, seconds=30, actions=8, reads=16,
                    baseline=file_digest(folder.parent / "base-m1-close-02/trials.jsonl"),
                    mock=file_digest(folder.parent / "mock-m1-close-02/trials.jsonl"))
    require(canonical(plan) == canonical(expected), "plan identity")
    return plan


def signature(t: dict) -> tuple:
    return t["view_sha256"], t["reads_sha256"], t["core_sha256"], t["baseline"]


def prerequisites(root: Path, rows: dict, refs: dict, candidate: str, *,
                  study: str = "m1-close-02") -> tuple[dict, set, str]:
    """Regrade both earlier ledgers, including the mock-only mechanical choice assertion."""
    seen, baselines, blocks, wheels = set(), {}, {}, set()
    for mode, name in (("baseline", f"base-{study}"), ("mock", f"mock-{study}")):
        folder = root / name
        trials = ledger(folder / "trials.jsonl")
        score.verify_allocation(folder, mode, candidate, trials)
        wheels.add(strict_json((folder / "plan.json").read_bytes())["wheel"])
        audit, records = score.reconcile(trials, mode, candidate, rows, refs)
        require(audit["status"] == "OK" and records, "offline prerequisite")
        for t in trials:
            identity = t["result"]["request"]["investigationId"]
            require(identity not in seen and t["run"] == name, "offline reuse")
            seen.add(identity)
            case = t["case_no"]
            choice = t["mapping"].get(t["baseline"])
            fixed = (choice, t["reads_sha256"], t["core_sha256"])
            require(baselines.setdefault(case, fixed) == fixed, "preflight drift")
            blocks[case, t["rep"]] = signature(t)
    require(len(wheels) == 1 and len(blocks) == 48 and len(seen) == 256, "offline drift")
    return blocks, seen, wheels.pop()


def reservation(key: score.Key, view: dict, manifest: str) -> dict:
    """SDK 3.6.1 sends standard JSON. Digests use compact sorted JSON."""
    _, body = score.expected_wire(key[2], view)
    require(len(canonical(view)) <= 3072, "oversize")
    return dict(key=list(key), request_sha256=digest(body), config_sha256=digest(body["generationConfig"]),
                view_sha256=digest(view), wire_bytes=len(json.dumps(body).encode()), manifest=manifest)


def check_audit(p: dict, audit: dict) -> dict:
    """Verify both outcomes. A compatibility projection cannot excuse an identity or action change."""
    require(set(audit) == FIELDS and all(type(audit[k]) is bool
            for k in ("signature", "model_status", "applied")), "envelope")
    strict, projected = audit["strict"], audit["projected"]
    passive = audit["signature"] or audit["model_status"]
    if audit["applied"]:
        require(passive and strict == "INVALID" and projected == p["status"] == "OK", "projection")
    else:
        require(strict == p["status"] and projected in (None, "INVALID")
                and (not passive or strict == "INVALID")
                and (projected is None or passive), "strict verdict")
    return token_counts(audit["token_fields"], p["usage"])


def check_transport(arm: str, view: dict, p: dict, network: dict) -> dict:
    """Require a dispatch and distinguish connection, HTTP, original parsing and verification."""
    require(set(p) == score.MOCK_FIELDS | {"finish_reason"} and p["status"] == p["reason"]
            and p["finish_reason"] in FINISH and canonical([p["mock_sends"], p["live_sends"]]) == b"[0,1]",
            "not a live receipt")
    score.compare_request(arm, view, p)
    require(set(network) == {"stage", "http_status", "audit", "retry_after"}, "transport shape")
    stage, http, retry = network["stage"], network["http_status"], network["retry_after"]
    require(retry is None or (type(retry) is int and retry >= 0 and http == 429), "retry delay")
    status = p["status"]
    if http != 200:
        if http is None:
            require(stage in ("connection", "transport", "timeout", "delivery_unknown")
                    and status == ("TIMEOUT" if stage == "timeout" else "TRANSPORT"), "connection failure")
        else:
            require(type(http) is int and 100 <= http < 600 and stage == "http"
                    and status in ("TRANSPORT", "REFUSED", "REDIRECT"), "HTTP outcome")
        require(network["audit"] is None and p["usage"] is p["returned_model"] is p["finish_reason"] is None
                and p["schema_checked"] is False and p["schema_valid"] is None and p["log_ref"] is None,
                "failed delivery claims a response")
        return {}
    require(type(http) is int and stage == "response", "response stage")
    require(status in ("OK", "INVALID", "IDENTITY", "INCOMPLETE", "MULTIPLE", "REFUSED"), "status")
    require((p["returned_model"] == score.ARMS[arm][0]) == (status != "IDENTITY"), "attribution")
    checked = status in ("OK", "INVALID")
    require(p["schema_checked"] is checked and p["schema_valid"] is
            ((status == "OK") if checked else None), "schema")
    require(not checked or p["finish_reason"] == "STOP", "incomplete")
    require(status != "INCOMPLETE" or p["finish_reason"] != "STOP", "finish")
    if p["log_ref"] is not None:
        require(status == "OK" and re.fullmatch(r"unknown|r[0-9a-f]{1,16}", p["log_ref"]), "unsafe handle")
    return check_audit(p, network["audit"])


def grade_trial(t: dict, row: dict, allowed: list[int], block: tuple,
                hold: dict | None, receipt: dict | None, manifest: str) -> tuple:
    """Reconstruct A and the shown choice from evidence. Existence does not imply relevance."""
    trial = t.copy()
    transport = trial.pop("transport")
    require(set(trial) == score.TRIAL_FIELDS and type(t["ms"]) is int and signature(t) == block,
            "trial or paired evidence drift")
    arm, rep = t["arm"], t["rep"]
    if arm == "A":
        require(transport is hold is receipt is None and t["state"] == "completed", "A exposure")
        _, outcome = score.inspect_trial(trial, row, allowed)
        return outcome, {}, Counter()
    view, mapping, _ = score.verify_evidence(t, row, rep)
    key = (t["case_no"], rep, arm)
    p = t["proposal"]
    require(canonical(hold) == canonical(reservation(key, view, manifest)), "unreserved")
    require(canonical(receipt) == canonical(dict(key=key, proposal=p, transport=transport)), "receipt drift")
    usage = check_transport(arm, view, p, transport)
    technical, _, outcome = disposition(trial, arm, mapping, allowed)
    audit = transport["audit"] or {}
    valid = p["status"] == "OK"
    located = valid and (p["log_ref"] is None or p["log_ref"] in mapping)
    proposed = score.assess(mapping.get(p["log_ref"]), allowed, "model") if located else score.Grade()
    measures = Counter(strict_ok=int(audit.get("strict") == "OK"), projected=int(bool(audit.get("applied"))),
                       schema_ok=int(valid), valid_proposal=int(located), checked_ok=int(technical == "OK"),
                       proposed_correct=int(proposed.success), wrong_proposal=int(valid and not proposed.success),
                       foreign=int(valid and not located), identity_gap=int(p["status"] == "IDENTITY"))
    measures["status_" + p["status"]] += 1
    if technical == "WITHHELD":
        measures["suppressed"] += 1
    return outcome, usage, measures

def index_rows(records: list[dict], *, trial: bool = False) -> dict:
    result = defaultdict(list)
    for row in records:
        key = (row["case_no"], row["rep"], row["arm"]) if trial else tuple(row["key"])
        require(len(key) == 3 and all(type(n) is int for n in key[:2]) and key in PLAN
                and (trial or key[2] != "A"), "unassigned key")
        result[key].append(row)
    return result


def reconcile(trials: list[dict], reservations: list[dict], receipts: list[dict], rows: dict,
              refs: dict, blocks: dict, prior_ids: set, manifest: str, candidate: str) -> dict:
    """Keep inadmissible, missing and duplicate assignments as zeroes, including early stops."""
    submitted = index_rows(trials, trial=True)
    book = index_rows(reservations)
    replies = index_rows(receipts)
    policy = dispatch_policy(PLAN, submitted, book, replies)
    physical = execution(trials, reservations, receipts)
    all_keys = set(submitted) | set(book) | set(replies)
    duplicate = sum(len(values) - 1 for group in (submitted, book, replies) for values in group.values())
    ordered = all(list(group) == [key for key in PLAN if key in group] for group in (submitted, book, replies))
    ids = Counter((t.get("result") or {}).get("request", {}).get("investigationId") for t in trials)
    counts = dict(allocated=240, started=len(all_keys), terminal=len(trials), missing=240-len(submitted),
                  reservations=len(reservations), receipts=len(receipts), duplicate=duplicate, ordered=ordered)
    grades, shown, invalid = {}, {}, Counter()
    usage = defaultdict(list)
    for key in PLAN:
        case, rep, arm = key
        stats = physical[arm]
        stats["started"] += key in all_keys
        stats["unconfirmed"] += key in book and key not in replies
        stats["missing"] += key not in submitted
        if key not in submitted:
            continue
        try:
            trial, = submitted[key]
            require((trial["mode"], trial["run"], trial["suite"], trial["candidate"]) ==
                    ("live", RUN, "m14-v1", candidate), "wrong study")
            identity = trial["result"]["request"]["investigationId"]
            require(identity and ids[identity] == 1 and identity not in prior_ids, "identity reused")
            hold, = book.get(key, [None])
            receipt, = replies.get(key, [None])
            outcome, known, measures = grade_trial(trial, rows[case], refs[case], blocks[case, rep],
                                                    hold, receipt, manifest)
            stats.update(measures)
            stats["core"] += 1
            grades[key] = outcome
            if arm != "A":
                usage[arm].append(known)
            if trial["navigation"]["origin"] != "withheld":
                shown[key] = trial["mapping"].get(trial["navigation"]["pointer"])
                stats["displayed"] += 1
        except INVALID:
            invalid[arm] += 1
    counts.update(verified=len(grades), invalid=dict(invalid))
    complete = (policy["status"] == "OK" and not duplicate and ordered and len(grades) == 240
                and len(book) == len(replies) == 192
                and not any(s["identity_gap"] or s["withheld"] or s["unknown_delivery"]
                            for s in physical.values()))
    arms = paired_results(rows, refs, grades, shown, usage, complete)
    return dict(status="COMPLETE" if complete else "INCONCLUSIVE", inventory=counts, policy=policy,
                execution=physical, arms=arms, candidate=candidate, manifest=manifest)


def review(folder: Path, inputs: Path, key: Path, manifest: str, candidate: str) -> dict:
    rows, refs = admit(inputs, key)
    blocks, ids, wheel = prerequisites(folder.parent, rows, refs, candidate)
    verify_plan(folder, manifest, candidate, wheel)
    paths = [folder / (name + ".jsonl") for name in ("trials", "reservations", "receipts")]
    before = {path.name: file_digest(path) if path.exists() else None for path in paths}
    report = reconcile(*(ledger(path) for path in paths), rows, refs, blocks, ids, manifest, candidate)
    require(before == {p.name: file_digest(p) if p.exists() else None for p in paths}, "concurrent mutation")
    return report | dict(ledgers=before)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "key", "folder"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("candidate", "manifest"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        report = review(args.folder, args.input, args.key, args.manifest, args.candidate)
        if args.report:
            with args.report.open("xb") as out:
                out.write(canonical(report) + b"\n")
        print(json.dumps(report))
        return 0 if report["status"] == "COMPLETE" else 3
    except INVALID:
        print("INCONCLUSIVE")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
