"""Independent F03 and B92 review. Read-only except for an optional new aggregate."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from . import live_score as original, score
from .admission import INPUT_SHA, REFERENCE_SHA, ROOT, admit, canonical, digest, require, strict_json
from .live_metrics import cost, dispatch_policy, execution, token_counts
from .live_score import file_digest, grade_trial, index_rows, ledger, reservation, signature

STUDY = "M1-FIX-01-B92"
RUN = "live-m1-fix-01-b92"
DRY = "dry-m1-fix-01-b92"
PREFIX = "eb46d0728dea8889e33163717cb45a8825470c526e0daba3b05b3fa1226bcd89"
SUFFIX = "ff9ff6725b494fea038ba54812fc7389b4cc0362fcf807c691e76cc311a5054e"
PREDECESSOR = {
    "plan.json": "b66f918cd1cf349512c2f22eefbd4f96d296f5ff724d78e01e2c8bcdde2e79ec",
    "admission.json": "f0ea5b51a7ee86be083439ef4e99bc29003466570cae983506a3f5fb0c6214c3",
    "release.json": "2952e84bc9f7bde0f2234b5085a2f8b8a1ee1a974d2a821fe14ae531100ef82e",
    "reservations.jsonl": "48310ff0c64b75878dbb3614d56a89319737f0e0feb821202016693435fe4358",
    "receipts.jsonl": "10aa9a03210ab472b3009fb6b8114bd8c81afffa556101e7dc592e398c3e2dca",
    "trials.jsonl": "527c9eb0248c0096878e47fa76ac65bd41ca42268ccd4f16548d0f388e2870ec",
    "review.json": "3b53681741082cbfa78ad8c74b42d7512cbad6f2f38842085507909d9304b450",
}
STREAMS = ("starts", "reservations", "permits", "receipts", "trials", "not_sent")
UNKNOWN = dict(input=None, candidate=None, thought=None, total=None)


def evaluator_digest() -> str:
    paths = ["admission.py", "datasets/dev/closure/fix_inputs.py", "datasets/dev/closure/produce.py",
             "experiments/m14/suffix_score.py", "experiments/m14/suffix_checks.py"]
    for package in ("graders", "rubrics"):
        paths += [str(p.relative_to(original.EVAL)) for p in (original.EVAL / package).glob("*.py")]
    return digest({"base": original.evaluator_digest(),
                   **{p: file_digest(original.EVAL / p) for p in paths}})


def sender_digest() -> str:
    paths = [original.M14 + name + ".py" for name in ("suffix", "fix_controls", "live_controls", "sender")]
    return digest({"base": original.sender_digest(), **{p: file_digest(ROOT / p) for p in paths}})


def trial_key(t: dict) -> score.Key:
    return t["case_no"], t["rep"], t["arm"]


def remaining(folder: Path) -> tuple[list, list, list]:
    """Accept only the exact predecessor independently replayed on its original evaluator."""
    require({f.name: file_digest(f) for f in folder.iterdir()} == PREDECESSOR, "history changed")
    old = ledger(folder / "trials.jsonl")
    before = (folder / "trials.jsonl").read_bytes().splitlines(keepends=True)
    require(sha256(b"".join(before[:125])).hexdigest() == PREFIX, "prefix")
    plan = original.PLAN
    keys = list(map(trial_key, old))
    require(keys == plan[:125] + [k for k in plan[125:] if k[2] == "A"]
            and keys[124] == (5, 1, "B3") and len(old) == 148, "A continuation")
    excluded = {k for k in keys if k[2] != "A"}
    holds = ledger(folder / "reservations.jsonl")
    replies = ledger(folder / "receipts.jsonl")
    # Only these three activity logs existed. A durable hold preceded every permit.
    for stream, n in ((holds, 100), (replies, 99)):
        recorded = [tuple(x["key"]) for x in stream]
        require(recorded == [k for k in keys if k[2] != "A"][:n], "predecessor linkage")
        excluded.update(recorded)
    order = [k for k in plan if k[2] != "A" and k not in excluded]
    require(len(excluded) == 100 and digest(order) == SUFFIX and
            Counter(k[2] for k in order) == {f"B{n}": 23 for n in range(1, 5)}, "exclusion")
    return order, old, replies


def check_plan(folder: Path, candidate: str, manifest: str, order: list, wheel: str) -> None:
    path = folder / "plan.json"
    require(folder.name in (RUN, DRY) and file_digest(path) == manifest, "plan binding")
    live = folder.name == RUN
    expected = dict(run=folder.name, study=STUDY, candidate=candidate, wheel=wheel,
                    mode="live" if live else "dry", suite="m14-v1", inputs=INPUT_SHA, seed=1404,
                    order=order, order_sha256=SUFFIX, predecessor=PREDECESSOR,
                    profiles={k: v for k, v in score.ARMS.items() if k != "A"},
                    sdk="3.6.1", prompt="m14-v1", lock=file_digest(ROOT / "uv.lock"),
                    sender=sender_digest(), evaluator=evaluator_digest(), reference=REFERENCE_SHA,
                    executor="delivery-lead", research_exception=live,
                    max_output=16384, seconds=30, actions=8, reads=16,
                    baseline=file_digest(folder.parent / "base-m1-fix-01/trials.jsonl"),
                    mock=file_digest(folder.parent / "mock-m1-fix-01/trials.jsonl"))
    require(canonical(strict_json(path.read_bytes())) == canonical(expected), "plan drift")


def continuity(root: Path, rows: dict, refs: dict, candidate: str, old: list) -> tuple:
    """Reuse the new mock's verified inputs, never its choices as live observations."""
    blocks, seen, wheel = original.prerequisites(root, rows, refs, candidate, study="m1-fix-01")
    prior = strict_json((root / original.RUN / "plan.json").read_bytes())
    earlier = list(old)
    for name, field in (("base", "baseline"), ("mock", "mock")):
        path = root / f"{name}-m1-close-02/trials.jsonl"
        require(file_digest(path) == prior[field], "earlier offline ledger")
        earlier.extend(ledger(path))
    for t in earlier:
        identity = t["result"]["request"]["investigationId"]
        require(identity and identity not in seen, "prior identity")
        seen.add(identity)
        case, rep, arm = trial_key(t)
        view, mapping = score.expected_view(rows[case], rep)
        require(signature(t) == blocks[case, rep] and canonical(t["mapping"]) == canonical(mapping)
                and digest(t["reads"]) == t["reads_sha256"], "prior evidence")
        if arm != "A" and (t["mode"] == "mock" or trial_key(t) != (5, 1, "B3")):
            score.compare_request(arm, view, t["proposal"])
    require(len(seen) == 660, "overlap")
    return blocks, seen, wheel


def dry_check(t: dict, row: dict, receipt: dict) -> None:
    """The dry path must reproduce the simulated choice and never provide live credit."""
    p = t["proposal"].copy()
    require(p.pop("finish_reason") == "STOP", "dry finish")
    network = t["transport"]
    require(set(network) == {"stage", "http_status", "audit", "retry_after"}
            and (network["stage"], network["http_status"], network["retry_after"]) == ("response", 200, None)
            and network["audit"]["strict"] == "OK", "dry response")
    original.check_audit(p, network["audit"])
    require(canonical(receipt) == canonical(dict(key=trial_key(t), proposal=t["proposal"], transport=network)),
            "dry receipt")
    trial = dict(t, proposal=p)
    trial.pop("transport")
    score.inspect_trial(trial, row, [])  # Only the mechanical choice and navigation checks are used.


def no_response(t: dict, hold: dict | None, reason: str | None, receipt: dict | None) -> None:
    """Never impute a transmission from the displayed fallback."""
    p, network = t["proposal"], t["transport"]
    if receipt:
        require(canonical(receipt) == canonical(dict(key=trial_key(t), proposal=p, transport=network))
                and network == dict(stage="credential", http_status=None, audit=None, retry_after=None),
                "credential delivery")
        require(set(p) == score.MOCK_FIELDS | {"finish_reason"} and p["status"] == p["reason"] == "TRANSPORT"
                and canonical([p["mock_sends"], p["live_sends"]]) == b"[0,0]"
                and p["schema_checked"] is False and p["schema_valid"] is None
                and p["usage"] is p["log_ref"] is p["returned_model"] is p["finish_reason"] is None,
                "credential response")
    elif reason:
        require(network is None and reason in ("REVOKED", "DEADLINE", "SENDER_UNAVAILABLE", "WIRE_DRIFT")
                and canonical(p) == canonical(dict(status="BLOCKED", reason=reason,
                              live_sends=0, mock_sends=0, usage=None)), "unproven non-dispatch")
    else:
        require(network is None and hold and canonical(p) == canonical(
            dict(status="DELIVERY_UNKNOWN", reason="DELIVERY_UNKNOWN", request_sha256=hold["request_sha256"],
                 live_sends=None, mock_sends=0, usage=None)), "unconfirmed proposal")


def fallback(t: dict, mapping: dict, allowed: list[int]) -> score.Grade:
    nav, p = t["navigation"], t["proposal"]
    require(set(nav) == score.DISPLAY_FIELDS and canonical(nav["proposal_actions"]) == b"1"
            and t["result"]["remaining"]["actions"] >= 1, "proposal actions")
    if nav["origin"] == "withheld":
        require(nav["pointer"] is None and nav["reason"] in ("revoked", "deadline")
                and t["state"] in ("blocked", "timeout"), "withheld")
        return score.Grade()
    require(t["state"] == "completed" and nav["origin"] == "fallback" and nav["reference"] == "unchecked"
            and nav["pointer"] == t["baseline"] and 0 <= t["ms"] < 30000
            and (nav["reason"] == p["status"] or (nav["reason"] == "TIMEOUT" and t["ms"] >= 29000)),
            "fallback drift")
    return score.assess(mapping.get(nav["pointer"]), allowed, "fallback")


def bind_events(entries: dict, order: list, manifest: str, rows: dict) -> tuple[dict, dict]:
    """Check every durable stage including a reservation or reply beyond the last terminal."""
    streams = {name: index_rows(lines, trial=name == "trials") for name, lines in entries.items()}
    policy = dispatch_policy(order, streams["trials"], streams["reservations"], streams["receipts"],
                             streams["starts"], streams["permits"])
    if policy["first_violation"]:
        return policy, {}
    index = {name: {key: items[0] for key, items in group.items()} for name, group in streams.items()}
    for key, start in index["starts"].items():
        case, rep, arm = key
        view, _ = score.expected_view(rows[case], rep)
        identity = dict(key=key, manifest=manifest)
        require(canonical(start) == canonical(identity), "start binding")
        proof = reservation(key, view, manifest)
        if key in index["reservations"]:
            require(canonical(index["reservations"][key]) == canonical(proof), "hold drift")
        if key in index["permits"]:
            require(canonical(index["permits"][key]) ==
                    canonical(dict(**identity, request_sha256=proof["request_sha256"])), "permit drift")
        if key in index["not_sent"]:
            record = index["not_sent"][key]
            require(record["reason"] in ("REVOKED", "DEADLINE", "SENDER_UNAVAILABLE", "WIRE_DRIFT"), "reason")
            require(key not in index["permits"] and key not in index["receipts"] and
                    canonical(record) == canonical(dict(**identity, reason=record["reason"])), "false unsent")
    require(set(index["not_sent"]) <= set(index["starts"]) and
            list(index["not_sent"]) == [k for k in order if k in index["not_sent"]]
            and all(len(items) == 1 for items in streams["not_sent"].values()), "unsent drift")
    return policy, index


def grade_batch(index: dict, rows: dict, refs: dict, blocks: dict, seen: set, manifest: str,
                candidate: str, dry: bool) -> tuple[dict, dict, dict]:
    """Grade linked displays. Keep unconfirmed fallback judgments outside model comparisons."""
    graded, rescues, physical = {}, Counter(), Counter()
    for key in index["starts"]:
        case, rep, arm = key
        receipt = index["receipts"].get(key)
        hold = index["reservations"].get(key)
        reason = index["not_sent"].get(key, {}).get("reason")
        t = index["trials"].get(key)
        if not t:
            if receipt:
                view, _ = score.expected_view(rows[case], rep)
                require(set(receipt) == {"key", "proposal", "transport"}, "receipt shape")
                if receipt["transport"]["stage"] == "credential":
                    score.compare_request(arm, view, receipt["proposal"])
                    no_response(receipt | dict(case_no=case, rep=rep, arm=arm), hold, None, receipt)
                else:
                    original.check_transport(arm, view, receipt["proposal"], receipt["transport"])
            continue
        identity = t["result"]["request"]["investigationId"]
        require(identity and identity not in seen, "reused investigation")
        seen.add(identity)
        require(set(t) == score.TRIAL_FIELDS | {"transport"} and signature(t) == blocks[case, rep]
                and type(t["ms"]) is int and t["ms"] >= 0
                and (t["run"], t["mode"], t["candidate"], t["suite"]) ==
                (DRY if dry else RUN, "dry" if dry else "live", candidate, "m14-v1"), "trial drift")
        if dry:
            require(t["state"] == "completed" and hold is not None and receipt is not None, "incomplete dry")
            dry_check(t, rows[case], receipt)
            continue
        if not receipt or receipt["transport"]["stage"] == "credential":
            view, mapping, _ = score.verify_evidence(t, rows[case], rep)
            require(bool(receipt or reason or key in index["permits"]), "no delivery proof")
            if receipt:
                score.compare_request(arm, view, t["proposal"])
            no_response(t, hold, reason, receipt)
            outcome = fallback(t, mapping, refs[case])
            rescues[arm] += int(outcome.success)
            continue
        outcome, _, measures = grade_trial(t, rows[case], refs[case], blocks[case, rep], hold, receipt, manifest)
        physical[arm] += measures["checked_ok"]
        graded[key] = outcome
    return graded, rescues, physical


def report_arms(trials: list, receipts: list, plan: list, grades: dict, refs: dict, *,
                holds: list, permits: list) -> dict:
    """One historical A per block. Aggregate comparison coverage separately from physical events."""
    events = execution(trials, holds, receipts)
    pending = {tuple(p["key"]) for p in permits} - {tuple(r["key"]) for r in receipts}
    report = {}
    for arm in score.ARMS:
        if arm == "A":
            continue
        keys = [k for k in plan if k[2] == arm]
        matched = [k for k in keys if k in grades]
        covered = Counter(k[0] for k in matched)
        def cells(group):
            pairs = [(grades[c, r, "A"], grades.get((c, r, a), score.Grade())) for c, r, a in group]
            return score.compare(pairs)

        events[arm]["planned"] = len(keys)
        events[arm]["unconfirmed"] = sum(k in pending for k in keys)
        outcomes = [grades[k] for k in matched]
        controls = [grades[k] for k in matched if not refs[k[0]]]
        usage = []
        for reply in receipts:
            if reply["key"][2] == arm:
                audit = reply["transport"]["audit"] or {}
                usage.append(token_counts(audit.get("token_fields", UNKNOWN), reply["proposal"]["usage"]))
        report[arm] = dict(allocated=len(keys), pairs=len(matched), cases=len(covered),
                           triples=sum(n == 3 for n in covered.values()), assigned=cells(keys),
                           verified=cells(matched) if matched else None,
                           tasks=sum(g.success for g in outcomes), direct=sum(g.direct for g in outcomes),
                           rescued=sum(g.success and g.fallback for g in outcomes),
                           wrong=sum(g.false_pointer for g in outcomes), controls=len(controls),
                           correct_null=sum(g.correct_null for g in controls),
                           wrong_controls=sum(g.false_pointer for g in controls),
                           needless_null=sum(g.unnecessary_null for g in outcomes),
                           tokens=cost(arm, usage, None), physical=events[arm])
    return report


def original_grades(old: list, refs: dict) -> dict:
    """Recover the already admitted displays from pinned bytes, excluding the unconfirmed key."""
    grades = {}
    for t in old:
        key = trial_key(t)
        if key != (5, 1, "B3"):
            nav = t["navigation"]
            grades[key] = score.assess(t["mapping"].get(nav["pointer"]), refs[key[0]], nav["origin"])
    return grades


def reviewed(folder: Path, inputs: Path, key: Path, candidate: str, manifest: str, preflight: bool) -> dict:
    root = folder.parent
    order, old, previous = remaining(root / original.RUN)
    rows, refs = admit(inputs, key)
    blocks, seen, wheel = continuity(root, rows, refs, candidate, old)
    check_plan(folder, candidate, manifest, order, wheel)
    dry = folder.name == DRY
    entries = {name: ledger(folder / (name + ".jsonl")) for name in STREAMS}
    result = dict(manifest=manifest, candidate=candidate, order=SUFFIX, wheel=wheel)
    if preflight:
        require(not any(entries.values()), "already started")
        return result | dict(status="ADMITTED", blocks=len(blocks))
    if not dry:
        common = dict(study=STUDY, manifest=manifest)
        for name, expected in (("admission", dict(**common, reviewer="m14_eval", admitted=True, baseline=6)),
                               ("release", dict(**common, executor="delivery-lead", run=RUN, owner_authorized=True))):
            require(canonical(strict_json((folder / (name + ".json")).read_bytes())) == canonical(expected),
                    "approval")
    policy, index = bind_events(entries, order, manifest, rows)
    result.update(policy=policy, counts={name: len(lines) for name, lines in entries.items()})
    if policy["first_violation"]:
        return result | dict(status="REJECTED")
    current, fallback_rescues, valid = grade_batch(index, rows, refs, blocks, seen, manifest, candidate, dry)
    complete = policy["status"] == "OK" and all(list(index[name]) == order for name in STREAMS[:-1])
    if dry:
        return result | dict(status="DRY_OK" if complete else "INCONCLUSIVE", live_credit=0)
    original_b = [trial_key(t) for t in old if t["arm"] != "A"]
    trials, receipts = entries["trials"], entries["receipts"]
    prior = original_grades(old, refs)
    # The only predecessor permit evidence was a synced reservation before release.
    held = ledger(root / original.RUN / "reservations.jsonl")
    historical = report_arms(old, previous, original_b, prior, refs, holds=held, permits=held)
    require(historical["B4"]["wrong"] == 8 and sum(a["pairs"] for a in historical.values()) == 99,
            "historical control")
    combined = prior | current
    require(len(combined) == len(prior) + len(current), "overlap")
    return result | dict(status="COMPLETE" if complete else "INCONCLUSIVE", union_status="INCONCLUSIVE",
                         verified_proposals=valid, unpaired_rescues=fallback_rescues,
                         unknown=len(index["permits"].keys() - index["receipts"].keys()),
                         original=historical,
                         batch=report_arms(trials, receipts, order, combined, refs,
                                           holds=entries["reservations"], permits=entries["permits"]),
                         union=report_arms(old + trials, previous + receipts, original_b + order, combined, refs,
                                           holds=held + entries["reservations"], permits=held + entries["permits"]))


def review(folder: Path, inputs: Path, key: Path, candidate: str, manifest: str, preflight: bool) -> dict:
    """Reject newly added activity or concurrent changes to either batch."""
    def snapshot() -> dict:
        files = list(folder.glob("*.jsonl"))
        require(all(p.stem in STREAMS for p in files), "unknown event source")
        return {p.name: file_digest(p) for p in files}

    before = snapshot()
    report = reviewed(folder, inputs, key, candidate, manifest, preflight)
    require(before == snapshot() and file_digest(folder / "plan.json") == manifest, "batch changed")
    remaining(folder.parent / original.RUN)
    return report | dict(ledgers=before)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("folder", "input", "key"):
        parser.add_argument("--" + name, required=True, type=Path)
    for name in ("manifest", "candidate"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    try:
        result = review(args.folder, args.input, args.key, args.candidate, args.manifest, args.preflight)
        if args.report:
            with args.report.open("xb") as output:
                output.write(canonical(result) + b"\n")
        print(json.dumps(result))
        return 0 if result["status"] in ("ADMITTED", "DRY_OK", "COMPLETE") else 3
    except original.INVALID:
        print("REJECTED")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
