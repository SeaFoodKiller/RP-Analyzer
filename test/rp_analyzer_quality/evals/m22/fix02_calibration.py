"""Evaluator-only aggregate comparison for a human review and a saved shadow ledger.

Use the admission command only after a human independently confirms authorship, the
anonymous alias, the frozen review rules and isolation from all model or proxy opinions.
The first 64 keys use the prior input-only release. The additional 48 remain unavailable
until a separate human final is admitted. Never print a rating or model response.
"""

import argparse
from collections import Counter
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from math import ceil, isfinite
import os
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
SECOND_PLAN = "10286ae9bb26ba9ee7c0da7987e5873eee4930d9f505d3eae945dbb6d9d25c00"
FIRST_RELEASE = "8ed5d3562a3bd829129e0aa655a3cd7440b2d6ffd0f5cdad0c0784f1039f4669"
FIRST = "m22-shadow-v1"
SECOND = "m22-shadow-v2"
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
    equal = sum(matrix[k][k] for k in LABELS)
    applicable = sum(human_n.values())
    return dict(
        planned=len(pairs), valid_applicable=applicable, matrix=matrix,
        equal=equal, agreement=ratio(equal, applicable), both_na=pairs.count(("NA", "NA")),
        missing=sum(m is None for _, m in pairs),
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
                sent=sent, held=held, proven_unsent=len(rows)-statuses["missing"]-sent-held,
                remaining=statuses["missing"], unspent=len(rows)-sent-held,
                valid_coverage=ratio(statuses["valid"], len(rows)),
                statuses={k: statuses[k] for k in STATUSES},
                missing_reasons=dict(Counter(r["reason"] for r in rows if r["status"] == "missing")),
                dimensions=dimensions, usage=usage)


def verify_plan(first: list[dict], second: list[dict], material: dict) -> None:
    """Second-stage confirmations use the same 24 reports, same order and new trial keys."""
    check(len(first) == 64 and len(second) == 48, "missing assignment")
    items = {r["id"]: r for r in material["items"]}
    check(len(items) == len(material["items"]) == 40, "duplicate report")
    splits = {}
    assignments = set()
    for row in first:
        case, split, repeat = row["case"], row["split"], row["repeat"]
        check(set(row) == {"study", "split", "profile", "case", "repeat", "sha256"}
              and row["study"] == FIRST and row["profile"] == "local_development"
              and type(repeat) is int and split in ("dev", "confirm")
              and 1 <= repeat <= (1 if split == "dev" else 2) and case in items
              and row["sha256"] == digest(items[case]), "assignment")
        check(splits.setdefault(case, split) == split and (case, repeat) not in assignments, "trial collision")
        assignments.add((case, repeat))
    same(Counter(splits.values()), {"dev": 16, "confirm": 24}, "wrong independent denominator")
    same(second, [r | dict(study=SECOND) for r in first if r["split"] == "confirm"], "second-stage drift")


def verify_inputs(materials: Path, manifest: Path, second_manifest: Path, rules: Path,
                  first_admission: Path, at: datetime) -> tuple[dict, list, list, dict, datetime]:
    raw = [p.read_bytes() for p in (materials, manifest, second_manifest, rules, first_admission)]
    same([sha256(b).hexdigest() for b in raw], [MATERIALS, PLAN, SECOND_PLAN, RULES, FIRST_RELEASE], "input drift")
    material, first, second, receipt = [json.loads(raw[i], object_pairs_hook=unique_fields) for i in (0, 1, 2, 4)]
    verify_plan(first, second, material)
    released = datetime.fromisoformat(receipt.pop("admitted_at"))
    check(released.utcoffset() == timedelta(0) and RELEASED <= released <= at, "initial release")
    fields = dict(public_synthetic=True, count=40, input_sha256=MATERIALS, manifest_sha256=PLAN,
                  second_manifest_sha256=SECOND_PLAN, rules_sha256=RULES)
    same(receipt, fields | dict(kind="blind-input-admitted-v1"), "changed input release")
    return material, first, second, fields, released


def cross_stage(first: list[dict], second: list[dict], human: dict) -> dict:
    """Compare like repeats only. No pooled denominator or best-of selection."""
    check(len(first) == len(second) == 48, "confirmation coverage")
    for left, right in zip(first, second, strict=True):
        same([left[k] for k in ("case", "repeat", "sha256")],
             [right[k] for k in ("case", "repeat", "sha256")], "unpaired confirmation")
    output = {}
    for repeat in (1, 2):
        selected = [(a, b) for a, b in zip(first, second, strict=True) if a["repeat"] == repeat]
        check(len(selected) == 24, "independent confirmation denominator")
        pairs = [(a, b) for a, b in selected if a["status"] == b["status"] == "valid"]
        dimensions = {}
        for dimension in DIMENSIONS:
            labels = [(a["ratings"][dimension]["verdict"], b["ratings"][dimension]["verdict"],
                       human[a["case"]][dimension]["verdict"]) for a, b in pairs]
            equal = sum(a == b for a, b, _ in labels)
            categories = (*LABELS, "NA")
            movements = {a: {b: sum((x, y) == (a, b) for x, y, _ in labels) for b in categories}
                         for a in categories}
            dimensions[dimension] = dict(
                planned=24, paired=len(pairs), unmatched=24-len(pairs), equal=equal,
                agreement=ratio(equal, len(pairs)), transitions=movements,
            )
            if repeat == 1:
                applicable = [(a, b, h) for a, b, h in labels if "NA" not in (a, b, h)]
                dimensions[dimension].update(
                    common_applicable=len(applicable),
                    first=comparison([(h, a) for a, _, h in applicable]),
                    second=comparison([(h, b) for _, b, h in applicable]),
                    newly_matching=sum(a != h == b for a, b, h in applicable),
                    newly_different=sum(a == h != b for a, b, h in applicable),
                )
        output["primary" if repeat == 1 else "stability_only"] = dimensions
    return output


def utc_stamp(raw: str) -> datetime:
    value = datetime.fromisoformat(raw)
    check(value.utcoffset() == timedelta(0), "non-UTC timestamp")
    return value


def verify_release(receipt: dict, original: bytes, proof: bytes, exported: datetime,
                   now: datetime) -> tuple[datetime, datetime]:
    """The human receipt and actual ledger release are separate events."""
    recorded = json.loads(original, object_pairs_hook=unique_fields)
    admitted_at = recorded.pop("admitted_at")
    same(recorded, receipt, "changed human baseline")
    admission = utc_stamp(admitted_at)
    evidence = json.loads(proof, object_pairs_hook=unique_fields)
    release = utc_stamp(evidence.pop("released_at"))
    same(evidence, dict(receipt_sha256=sha256(original).hexdigest(),
                        final_sha256=receipt["final_sha256"], admitted_at=admitted_at), "wrong release evidence")
    check(exported <= admission <= release <= now, "invalid release chronology")
    return admission, release


def verify_attempt(row: dict, lower: datetime, upper: datetime) -> None:
    status, sent = row["status"], row["sent"]
    dispatched = row["dispatched_at"] is not None
    completed = row["completed_at"] is not None
    times = [utc_stamp(row[k]) for k in ("reserved_at", "dispatched_at", "completed_at") if row[k] is not None]
    check(row["reserved_at"] is not None and lower <= times[0] <= times[-1] <= upper
          and times == sorted(times), "wrong window")
    code = row.get("http_status")
    check((code is None and sent is not True) or
          (type(code) is int and 100 <= code <= 599 and sent is True), "response without send")
    if status == "reserved":
        check(not dispatched and not completed and sent is None, "reservation already dispatched")
    elif status == "unknown":
        # A process can vanish before settlement, or record the lost connection and its end time.
        check(dispatched and sent is None, "unresolved dispatch")
    else:
        check(completed and dispatched == (sent is not False), "inconsistent settlement")
    if not completed:
        check(all(row.get(k) is None for k in (
            "response_sha256", "transport_entries", "latency_ms", "input_tokens", "output_tokens",
            "thinking_tokens", "total_tokens", "cost_usd", "identity_verified")), "unsettled usage")
    if status in ("valid", "invalid"):
        check(sent is True and code == 200, "invalid HTTP response status")
    if status == "error":
        check(code != 200 and sent is not None, "misclassified transport error")
    if status == "valid":
        check(row["identity_verified"] is True and type(row["transport_entries"]) is int
              and row["transport_entries"] == 1, "unverified response")


def verify_order(rows: list[dict]) -> None:
    # The file is in manifest order. Derive actual order from the executor's reservation sequence.
    used = sorted((r for r in rows if r["status"] != "missing"), key=lambda r: r["sequence"])
    check(len(used) >= 64, "release before first stage")
    seen = {}
    prior = None
    for n, row in enumerate(used, 1):
        same(row["sequence"], n, "noncontiguous sequence")
        expected = (FIRST, "dev") if n <= 16 else (FIRST if n <= 64 else SECOND, "confirm")
        same((row["study"], row["split"]), expected, "out-of-order stage")
        reserved = utc_stamp(row["reserved_at"])
        check(prior is None or prior <= reserved, "reservation time reversal")
        prior = reserved
        key = (row["study"], row["case"])
        if row["repeat"] == 2:
            check(key in seen, "repeat before primary")
            first = seen[key]
            if row["dispatched_at"] and first["dispatched_at"]:
                check(utc_stamp(first["dispatched_at"]) <= utc_stamp(row["dispatched_at"]), "dispatch reversal")
        else:
            seen[key] = row


def verify_ledger(rows: list[dict], plan: list[dict], material: dict, released: datetime, exported: datetime,
                  admitted: datetime, second_release: datetime, now: datetime) -> None:
    check(len(rows) == len(plan) == 112, "incomplete ledger")
    check(released <= exported <= admitted <= second_release <= now, "release order")
    items = {r["id"]: r for r in material["items"]}
    calls, replies, prompts = set(), set(), set()
    for row, assigned in zip(rows, plan, strict=True):
        same({k: row[k] for k in assigned}, assigned, "wrong trial")
        item = items[row["case"]]
        check(row["sha256"] == digest(item), "report drift")
        status, sent = row["status"], row["sent"]
        check(status in STATUSES and (sent is None or type(sent) is bool), "invalid status")
        check(row["provider"] == "google_genai" and row["model"] == "gemini-4-hydrogen"
              and re.fullmatch("[0-9a-f]{64}", row["prompt_sha256"]), "identity")
        prompts.add(row["prompt_sha256"])
        if status != "valid":
            check(row["ratings"] is None, "invalid opinion")
        if status == "missing":
            check(row["study"] == SECOND and row["reason"] == "not_started", "impossible release")
            check(sent is False and all(row.get(k) is None for k in (
                "reserved_at", "dispatched_at", "completed_at", "call_id", "sequence", "http_status",
                "response_sha256", "transport_entries", "identity_verified", "total_tokens",
                "latency_ms", "input_tokens", "output_tokens", "thinking_tokens", "cost_usd")), "missing key used")
            continue
        call, sequence = row["call_id"], row["sequence"]
        check(isinstance(call, str) and call and call not in calls and type(sequence) is int and sequence > 0,
              "duplicate dispatch")
        calls.add(call)
        lower, upper = (released, exported) if row["study"] == FIRST else (second_release, now)
        verify_attempt(row, lower, upper)
        response = row.get("response_sha256")
        if response is not None:
            check(sent is True and re.fullmatch("[0-9a-f]{64}", response) and response not in replies,
                  "duplicate or invalid provider receipt")
            replies.add(response)
        if status == "valid":
            review_ratings(row["ratings"], {e["ref"] for e in item["evidence"]})
    verify_order(rows)
    check(len(prompts) == 1, "prompt drift")


def analyze(rows: list[dict], first: list[dict], second: list[dict], material: dict, human: dict,
            released: datetime, exported: datetime, admitted: datetime, second_release: datetime, now: datetime) -> dict:
    verify_plan(first, second, material)
    verify_ledger(rows, first + second, material, released, exported, admitted, second_release, now)
    development = [r for r in rows if r["split"] == "dev"]
    prior = [r for r in rows if r["study"] == FIRST and r["split"] == "confirm"]
    later = [r for r in rows if r["study"] == SECOND]
    tables = dict(development=summarize("dev", development, human), first=summarize("confirm", prior, human),
                  second=summarize("confirm", later, human), paired=cross_stage(prior, later, human))
    incomplete = any(r["status"] in ("missing", "unknown", "reserved") for r in rows)
    unavailable = any(not tables[stage]["dimensions"][d]["valid_applicable"]
                      for stage in ("development", "first", "second") for d in DIMENSIONS)
    return tables | dict(status="OPEN" if incomplete or unavailable else "RECONCILED")


def write_private(path: Path, obj: dict) -> None:
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as stream:
        json.dump(obj, stream, sort_keys=True, allow_nan=False)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ("materials", "manifest", "second-manifest", "rules", "first-admission"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--verify-inputs", action="store_true")
    parser.add_argument("--human-isolated", action="store_true", help="Confirmed independent human review")
    parser.add_argument("--reviewer", help="Independently confirmed anonymous human alias")
    for name in ("final", "receipt", "responses", "release-proof", "results"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    now = datetime.now(UTC)
    content, first, second, fields, released = verify_inputs(
        args.materials, args.manifest, args.second_manifest, args.rules, args.first_admission, now)
    if args.verify_inputs:
        check(not any((args.final, args.receipt, args.reviewer, args.responses, args.release_proof, args.results)), "mixed mode")
        print("VERIFIED 40 REPORTS 64 FIRST KEYS 48 GATED KEYS")
        return 0
    check(args.human_isolated and args.final and args.receipt and args.reviewer, "human confirmation required")
    raw = args.final.read_bytes()
    final = json.loads(raw, object_pairs_hook=unique_fields)
    human = verify_final(final, content, args.reviewer, now)
    exported = datetime.fromisoformat(final["exported_at"])
    check(released <= exported, "review before initial freeze")
    receipt = fields | dict(kind="blind-final-admitted-v1", final_sha256=sha256(raw).hexdigest())
    if args.responses is None:
        check(args.results is None and args.release_proof is None, "results require a ledger")
        write_private(args.receipt, receipt | dict(admitted_at=now.isoformat()))
        print("ADMITTED 40 REPORTS")
        return 0
    check(args.results and args.release_proof, "release evidence and private destination required")
    proof = args.release_proof.read_bytes()
    admitted, second_release = verify_release(receipt, args.receipt.read_bytes(), proof, exported, now)
    payload = args.responses.read_bytes()
    rows = [json.loads(line, object_pairs_hook=unique_fields) for line in payload.splitlines()]
    scores = analyze(rows, first, second, content, human, released, exported, admitted, second_release, now)
    write_private(args.results, scores | dict(ledger_sha256=sha256(payload).hexdigest(),
                                               release_proof_sha256=sha256(proof).hexdigest(), **receipt))
    print(scores["status"], "112 ASSIGNMENTS")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        print("BLOCKED")
        raise SystemExit(2) from None
