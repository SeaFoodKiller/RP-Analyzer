"""Admit the exact trial inventory. Optionally audit saved direct and clock controls."""

import argparse
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path

from ..experiments.m21.public import inventory
from .admission import PUBLIC_SHA, cold_rebuild
from .fix01_grades import MEMBER
from .fix02_grades import (
    DISPATCH, PAIRS, RECOVERY, expected_findings, verify_attempt, verify_citations, verify_coverage,
    verify_logical_budget, verify_scope, verify_stop, verify_strength,
)
from .grades import GAPS, business_paths, check, same

PIN = "d449fb21de661db357110e1b75db7f54af3a72649f888a88a22d2ff459e3a215"
CLOCKS = {
    "before_sample": (1000, 0), "expired_before_sample": (2000, 0), "after_sample": (1000, 500),
    "expired_after_sample": (1000, 1000), "near_expiry": (1995, 10),
}
DIRECT = {
    *RECOVERY, "review1_drop_pending", "review2_drop_pending", "review_b_intact",
    "review2_denied", "review2_stats", "review2_budget",
    *(f"retry_{status}_{fault}" for status in ("passed", "failed")
      for fault in ("missing", "malformed", "equal", "offset", "offset_early", "late")),
}


def admit(raw: bytes, original: dict) -> dict:
    check(sha256(raw).hexdigest() == PIN, "unadmitted FIX-02 inputs")
    data = json.loads(raw)
    same([data["base_sha256"], data["budget"]], [PUBLIC_SHA, original["budget"]], "changed base")
    expected = {r["case_id"]: dict(request=r["request"], evidence=r["evidence"])
                for r in inventory().values() if r["case_id"] in {"C02", "C03"}}
    for name in ("complete", "page2_missing", "page2_timeout", "denied_stale", "retry_passed", "retry_failed"):
        expected[name] = original["sources"][name]
    same(data["sources"], expected, "unpaired source")
    for group, keys in (("native", RECOVERY+DISPATCH), ("direct", DIRECT), ("pairs", PAIRS), ("clocks", CLOCKS)):
        same(sorted(r["key"] for r in data[group]), sorted(keys), "missing assignment")
    for row in data["clocks"]:
        same([row["reserve_ms"], row["return_ms"]], CLOCKS[row["key"]], "shifted sample")
    pairs = {r["key"]: r for r in data["pairs"]}
    native = {r["key"]: r for r in data["native"]}
    check(len(pairs.keys() & native.keys()) == 6, "shared trial count")
    for key in pairs.keys() & native.keys():
        same(pairs[key], native[key], "different fault in the two lanes")
    return data


def check_injection(record: dict, data: dict) -> None:
    expected = deepcopy(record["before"])
    fault, boundary = record["change"], record["checkpoint"]
    pending = {"review_items": [75, 79], "review_a": [79]}.get(boundary, [])
    same([e["id"] for e in expected["reader_state"]["pending"]], pending, "pending work")
    same(record["next_node"], "publish" if boundary == "publish" else "choose_check", "barrier")
    if fault == "wrong":
        same(expected["decisions"][0]["claimId"], "attempt_failed", "initial decision")
        expected["decisions"][0]["claimId"] = "retry_status"
    elif fault == "empty":
        check(expected["decisions"], "missing decision before change")
        expected["decisions"] = []
    elif fault == "drop_pending":
        expected["reader_state"]["pending"].pop()
    elif fault == "stats":
        child, = [r for r in expected["evidence"] if r["id"] == "item:79"]
        check(child["hasStats"] is False, "initial owner")
        child["hasStats"] = True
    elif fault == "missing" or fault in data["captured_at"]:
        query, = [r for r in expected["evidence"] if r["id"] == "logs:101"]
        del query["capturedAt"]
        if fault != "missing":
            query["capturedAt"] = data["captured_at"][fault]
    same(record["injected"], expected, "wrong mutation")


def check_direct(record: dict, data: dict) -> None:
    key, fault = record["key"], record["change"]
    script, = [s for s in data["direct"] if s["key"] == key]
    same({k: record[k] for k in script}, script, "script")
    case = data["sources"][script["source"]]
    check_injection(record, data)
    paths = [leg for path in business_paths(case) for leg in (MEMBER, path)]
    if script["checkpoint"] == "publish":
        paths.append(MEMBER)
        offset = len(paths)
    else:
        offset = {"review_items": 12, "review_a": 14, "review_b": 18}[script["checkpoint"]]
    same(record["resume_offset"], offset, "wrong callback")
    blocked = {"denied": "denied", "drop_pending": "incompatible"}.get(fault)
    if blocked or key in ("review2_budget", "review2_stats"):
        paths = paths[:offset]
    paths.insert(offset, MEMBER)
    if not blocked:
        paths.append(MEMBER)
    same(record["paths"], paths, "restored GET order")
    statuses = {200: "ok", None: "timeout", 403: "denied", 404: "not_found"}
    attempts = [dict(path=p, delivered=True, outcome=statuses[case["responses"][p]["status"]]) for p in paths]
    if fault == "denied":
        attempts[-1]["outcome"] = "denied"
    same(record["attempts"], attempts, "reservation or response")
    same(record["status"], blocked or "reviewed", "disposition")
    result = record["after"]
    same(record["again"], result, "unstable repeated verification")
    if blocked:
        check(result is None, "disclosure after rejection")
        return
    if script["checkpoint"] == "publish":
        same(record["direct"], result, "direct vs resumed")
    if key.startswith("retry_"):
        invalid = fault in {"early", "missing", "malformed", "offset_early"}
        plan = expected_findings(record["source"] + ("_early" if invalid else "_intact"), case)
    elif key in ("review2_budget", "review2_stats"):
        owner = fault == "stats"
        plan = expected_findings("complete_stats" if owner else "complete_intact", case)
        plan = replace(plan, event=None, reads=plan.reads[:2], findings={"attempt_failed": plan.findings["attempt_failed"]},
                       stop="evidence_gap" if owner else "budget_exhausted",
                       gaps=["invalid_child" if owner else "budget_exhausted"],
                       advice=plan.advice if owner else GAPS["budget_exhausted"][1])
    else:
        plan = expected_findings("complete_intact" if key == "review_b_intact" else key, case)
    verify_attempt(result, plan)
    verify_scope(result, plan, case)
    verify_coverage(result, plan)
    verify_citations(result, plan)
    verify_strength(result, plan)
    verify_stop(result, plan)
    same(result["report"]["nextCheck"], plan.advice, "wrong next check")
    verify_logical_budget(result, plan, False, limit=2 if fault == "budget" else 3)


def check_clock(record: dict) -> None:
    reserve, delay = CLOCKS[record["key"]]
    remaining = 2000 - reserve - delay
    paths = [MEMBER, "/api/v1/demo_personal/launch/43"]
    same([r["path"] for r in record["transport"]], paths if remaining > 0 else [MEMBER], "late dispatch")
    same(record["reason"], "ok" if remaining > 0 else "timeout", "wrong clock stop")
    same(record["attempts"], [dict(path=MEMBER, sent=True, outcome="ok"),
                              dict(path=paths[1], sent=remaining > 0, outcome="ok" if remaining > 0 else "not_sent")],
         "reservation or refund")
    identity = record["transport"][0]
    check(identity["elapsed"] == 0 and 0 < identity["timeout"] <= 2, "identity")
    if remaining > 0:
        launch = record["transport"][1]
        check(launch["elapsed"] == (reserve+delay)/1000 and 0 < launch["timeout"] <= remaining/1000,
              "stale database window")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--direct", type=Path)
    parser.add_argument("--clocks", type=Path)
    args = parser.parse_args()
    data = admit(args.inventory.read_bytes(), cold_rebuild(args.inventory.parent))
    print("INVENTORY_OK", PIN)
    failures = 0
    for path, keys in ((args.direct, DIRECT), (args.clocks, CLOCKS)):
        if path is None:
            continue
        rows = [json.loads(r) for r in path.read_text().splitlines()]
        same(sorted(r["key"] for r in rows), sorted(keys), "missing or duplicate receipt")
        for row in rows:
            try:
                if keys is CLOCKS:
                    check_clock(row)
                else:
                    check_direct(row, data)
            except (ValueError, TypeError, IndexError, KeyError, AttributeError):
                failures += 1
                print("FAIL", row["key"])
        print("checked", len(rows))
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
