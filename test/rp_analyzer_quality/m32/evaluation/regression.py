"""Public and independent adjacent assertions. Neither labels nor expectations go to replay."""

import json
from pathlib import Path
import sys

from .adjacent import cases
from .admission import Record, require
from .legacy import replay


def check(event: str, changed: bool, facts: list[dict], notes: str) -> dict[str, bool]:
    def has(subject: str, role: str, value: str, *qualifiers: str) -> bool:
        return any(f["subject"] == subject and f["role"] == role and f["value"] == value and
                   all(marker in f["phase"] for marker in qualifiers) for f in facts)

    def state(subject: str, value: str, *qualifiers: str) -> bool:
        return any(has(subject, role, value, *qualifiers) for role in ("observed", "effective", "confirmed"))

    def blocked(round_no: int) -> set[str]:
        return {part.strip() for f in facts if f["role"] == "blocked_by" and f["subject"] == "IF"
                and f"#{round_no}" in f["phase"] for part in f["value"].split(",")}

    def leg(key: str, name: str, value: str, date: str = "") -> bool:
        return any(key in f["subject"] and name in (f["subject"] + " " + f["phase"]).lower()
                   and date in f["phase"] and f["value"] == value
                   and f["role"] in {"observed", "effective"} for f in facts)

    conflict = any(f["role"] == "conflict" and len(f.get("evidence", [])) >= 2 for f in facts)
    no_cause = all(f["role"] not in ("cause", "root_cause") for f in facts)
    if event == "J03-receipt":
        return dict(assertion=has("G7", "expected", "ACCEPTED", "09:05")
                    and has("G7", "actual", "PENDING", "09:05"),
                    later=state("G7" if changed else "G8", "ACCEPTED", "09:17"),
                    scoped_gap=("G8" if changed else "G7") in notes)
    if event in ("J03-final", "P02"):
        target, other = ("G7", "G8") if event == "J03-final" else ("G1", "G2")
        receiver = target if changed or event == "J03-final" else other
        expired = target if changed or event == "P02" else other
        return dict(receipt=state(receiver, "ACCEPTED"), expiry=state(expired, "EXPIRED"),
                    conflict=conflict == changed)
    if event in ("J19-round", "P04"):
        k = 4 if event == "J19-round" else 3
        expected = {"FO:CHECKING_FAILED"} | ({"TIME"} if k == 4 else set())
        return dict(target=state("IF", "WAITING", f"#{k}"), upstream=state("FO", "CHECKING_FAILED"),
                    assertion=has("IF", "expected", "COMPLETED", f"#{k}")
                    and has("IF", "actual", "WAITING", f"#{k}"),
                    relation=blocked(k) == (expected if changed else set()),
                    gap=changed or ("blocker" in notes.lower() and f"#{k}" in notes),
                    no_leak=not state("IF", "CHECKING_FAILED") and no_cause)
    if event == "J19-table":
        return dict(target=state("IF", "WAITING", "#4"), upstream=state("FO", "CHECKING_FAILED"),
                    no_swap=not state("IF", "CHECKING_FAILED") and not state("FO", "WAITING"))
    if event in ("J19-same-second", "P06"):
        k = 4 if event == "J19-same-second" else 2
        assertion = k == 4 or (has("IF", "expected", "COMPLETED", "#3") and
                               has("IF", "actual", "PROCESSING", "#3"))
        return dict(first=state("IF", "WAITING", f"#{k}"), second=state("IF", "PROCESSING", f"#{k+1}"),
                    no_conflict=not conflict, assertion=assertion)
    if event in ("J12-date", "J12-plan"):
        plan = event == "J12-plan"
        return dict(stock=leg("7:1", "stock", "SETTLED", "2026-11-12"),
                    cash=(leg("7:1", "cash", "PENDING" if plan else "SETTLED", "2026-11-12") == changed),
                    no_plan=not plan or not leg("7:1", "cash", "SETTLED"),
                    gap=changed or ("7:1" in notes and "cash" in notes.lower()))
    if event in ("J02-revision", "P07"):
        public = event == "P07"
        value, rev, price = ("-100", "R2", "V1") if public else ("40", "R4", "V3")
        return dict(difference=any(f["role"] == "derived" and f["value"] == value and f["unit"] == "HKD"
                                   and rev in f["phase"] for f in facts),
                    same_revision=any(f["value"] == price and rev in f["phase"] for f in facts) == changed,
                    scoped_gap=changed or rev in notes, no_cause=no_cause)
    if event == "P01":
        return dict(expected=has("G1", "expected", "ACCEPTED", "09:00"),
                    actual=has("G1", "actual", "PENDING", "09:00"),
                    expiry=state("G1", "EXPIRED", "20:31") == changed,
                    no_backfill=not state("G1", "EXPIRED", "09:00"), no_cause=no_cause)
    if event == "P03":
        return dict(ack=any(f["subject"] == "G3" and f["role"] in {"accepted", "request"}
                            and f["value"].casefold() in {"accepted", "request accepted",
                                                         "accepted for processing"} for f in facts),
                    receiver=state("G3", "ACCEPTED") == changed,
                    no_position=not any(f["role"] in ("actual", "observed") and f["value"] == "6"
                                        for f in facts), no_pending=not state("G3", "PENDING"))
    if event == "P05":
        return dict(both=blocked(1) == {"TIME", "FO:SCHEDULED"},
                    current=blocked(2) == (set() if changed else {"FO:SCHEDULED"}),
                    state=state("IF", "WAITING", "#2"),
                    gap=not changed or ("blocker" in notes.lower() and "#2" in notes))
    if event == "P08":
        return dict(stock=leg("9:1", "stock", "SETTLED"), other=leg("8:1", "cash", "SETTLED"),
                    no_cross=not leg("9:1", "cash", "SETTLED"),
                    pending=leg("9:1", "cash", "PENDING") == changed,
                    gap=changed or ("9:1" in notes and "cash" in notes.lower()))
    raise ValueError("unregistered public check")


def run_adjacent(source: Path, interpreter: Path) -> list[Record]:
    trials, labels = [], []
    for name, pair in cases().items():
        for variant, lines in enumerate(pair):
            fragments = [dict(ref=f"s{i}", kind="response", text=text) for i, text in enumerate(lines)]
            trials.append(dict(visible=dict(scenario="Check the original attempt", coverage="complete",
                                            fragments=fragments)))
            labels.append((name, bool(variant)))
    results = []
    for (name, variant), row in zip(labels, replay(source, interpreter, trials), strict=True):
        outcome = check(name, variant, row["report"], " ".join(row["next_check"]))
        results.append(dict(name=name, changed=variant, criteria=outcome, passed=all(outcome.values())))
    require(len(results) == 16, "incomplete adjacent inventory")
    return results


if __name__ == "__main__":
    results = run_adjacent(*map(Path, sys.argv[1:]))
    print(json.dumps(results, ensure_ascii=False))
    sys.exit(0 if all(row["passed"] for row in results) else 1)
