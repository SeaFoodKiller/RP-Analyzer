"""Independent FIX-01 verdicts for the admitted launch 43, original 62 and nested steps."""

from datetime import datetime

from .grades import business_paths, check, same

MEMBER = "/api/users"
VALID_ROOTS = {"parent_missing", "parent_null"}
VALID = {"intact", "reverse", "complete", "single", "start", "end", *VALID_ROOTS}
INVALID_OWNER = {"stats", "stats_mid", "stats_sibling", "child_capture"}
INVALID_TIME = {"early", "before", "after"}
BAD_UUID = {"uuid", "uuid_mid"}


def business_reads(case: dict, key: str) -> list[str]:
    """Suppress crossed inventory and invalid hierarchy reads at their first possible boundary."""
    paths = business_paths(case)
    if key.startswith("parent_") and key not in VALID_ROOTS:
        return paths[:3]
    if key == "uuid_mid":
        return paths[:6]
    if key == "stats_mid":
        return paths[:7]
    return [path for path in paths if path in case["responses"]]


def verify_release(result: dict, condition: str) -> None:
    """Give no credit for a blanket abstention when independent evidence survives."""
    valid = condition in VALID
    rejected = condition in BAD_UUID or condition.startswith("parent_") and not valid
    check(valid or rejected or condition in INVALID_OWNER | INVALID_TIME | {"log_version"}, "unknown control")
    support = {}
    if not rejected:
        support["attempt_failed"] = (["item:62"], {"status": "FAILED"}, "bound_attempt")
    if valid or condition == "stats_sibling":
        refs = ["item:75", "logs:75", "log:7441"] if condition == "stats_sibling" else [
            "item:79", "logs:79", "log:910"]
        values = dict(assertionId="queue-7", expected="DONE", actual="QUEUED")
        support["status_mismatch"] = (["item:62", *refs], values, "bound_assertion")

    report = result["report"]
    stop, gaps = report["stopReason"], report["limitations"]
    if valid:
        same([stop, gaps, report["nextCheck"]], ["complete", [], None], "withheld supported report")
    elif condition in INVALID_OWNER:
        check(stop in {"invalid", "evidence_gap"} and "invalid_child" in gaps
              and set(gaps) <= {"invalid_child", "unsupported_claim"}, "missing child limitation")
        same(report["nextCheck"], "Verify the nested step against the selected attempt before using its logs.",
             "wrong child advice")
    elif condition == "log_version":
        same([stop, gaps, report["nextCheck"]],
             ["evidence_gap", ["unsupported_claim"], "Resolve the recorded evidence gap before retrying."],
             "lost log revision")
    elif condition in INVALID_TIME:
        check(stop in {"invalid", "evidence_gap"} and "invalid_time" in gaps
              and set(gaps) <= {"invalid_time", "invalid", "unsupported_claim"}, "missing owner window")
        # A first-read invalid result and a withdrawn, formerly complete claim have different stops.
        advice = ("Resolve the recorded evidence gap before retrying." if stop == "invalid" else
                  "Verify the log time against the start and end of its owning item.")
        same(report["nextCheck"], advice, "stale time advice")
    else:
        check(stop == "invalid_binding" and "invalid_binding" in gaps
              and set(gaps) <= {"invalid", "invalid_binding", "unsupported_claim"}, "missing binding limitation")
        same(report["nextCheck"], "Resolve the recorded evidence gap before retrying.", "stale advice")
    same(report, dict(attemptId=62, cutoff="2026-01-02T14:05:46+00:00", facts=list(support), hypotheses=[],
                      stopReason=stop, limitations=gaps, nextCheck=report["nextCheck"]), "visible findings")
    same(len(result["claims"]), len(support), "stale claims")
    same(len(result["decisions"]), len(support), "stale decisions")
    for index, (kind, (citations, values, reason)) in enumerate(support.items()):
        same(result["claims"][index], dict(id=kind, kind=kind, attemptId=62, values=values, support=citations,
             oppose=[], rule="m1.v1", versions={ref: "m1.v1" for ref in citations}), "stale claim or support")
        same(result["decisions"][index], dict(claimId=kind, disposition="verified", reason=reason,
             checked=citations, missing=[], published=True), "unverified decision")


def expected_targets(case: dict, condition: str) -> list[int]:
    """A failed initial binding stops at inventory. A later withdrawal keeps paid actions."""
    paths = business_paths(case)
    original = case["responses"][paths[1]]["body"]
    if original["uuid"] != case["target"]["original_uuid"] or condition == "uuid_mid":
        return [62]
    if condition.startswith("parent_") and condition not in VALID_ROOTS:
        return [62]
    # Only the mid-investigation fault invalidates B *before* the log actions.
    return [62, 75] if condition == "stats_mid" else [62, 75, 79]


def observed_at(row: dict, earliest: datetime) -> datetime:
    """Capture can follow the cutoff but cannot precede the event or query owner."""
    value = row.get("capturedAt")
    check(isinstance(value, str), "missing capture time")
    captured = datetime.fromisoformat(value)
    check(captured.tzinfo is not None and captured >= earliest, "capture before owner or event")
    return captured


def verify_findings(result: dict, case: dict, condition: str) -> None:
    verify_release(result, condition)
    request, report = result["request"], result["report"]
    scope = dict(instance="simulated-rp", project="demo_personal", environment="sim", launchId=43)
    run = request["investigationId"]
    same(request, dict(**scope, authority="rp-reader", profile="m1.v1", investigationId=run,
                       attemptId=62, cutoff=report["cutoff"], goal="investigate_failure"), "original scope")
    evidence = {row["id"]: row for row in result["evidence"]}
    refs = [ref for step in result["steps"] for ref in step["refs"]]
    check(len(refs) == len(evidence) == len(result["evidence"]) and set(refs) == evidence.keys(),
          "orphan or duplicate evidence")
    expected = set()
    targets = expected_targets(case, condition)
    if condition not in BAD_UUID and len(targets) > 1:
        expected.update(("item:62", "item:75"))
        if condition not in INVALID_OWNER:
            expected.add("item:79")
        expected.add("logs:75")
        if condition == "stats_sibling":
            expected.add("log:7441")
        if condition in VALID:
            expected.update(("logs:79", "log:910"))
    same(sorted(evidence), sorted(expected), "lost independent support or stale evidence")

    paths = business_paths(case)
    replies = case["responses"]
    same(result["version"], "m1.v1", "record version")
    same([result["limits"]["actions"], result["limits"]["reads"]], [3, 3], "logical limits")
    for ref, row in evidence.items():
        source, number = ref.split(":")
        owner = 75 if ref == "log:7441" else 79 if ref == "log:910" else int(number)
        same([row["attemptId"], row["scope"], row["itemId"], row["complete"], row["redacted"], row["source"]],
             [62, scope, owner, True, True, "items" if source == "item" else "logs"], "evidence binding")
        same(row.get("version"), "m1.v1", "unsupported evidence version")
        raw = replies[paths[{62: 1, 75: 4, 79: 5}[owner]]]["body"]
        earliest = datetime.fromisoformat(raw["startTime"] if source != "item" else raw["endTime"])
        observed_at(row, earliest)
        if source == "item":
            for key in ("uuid", "parent", "launchId", "testCaseId", "hasStats", "hasNestedSteps",
                        "hasChildren", "status"):
                same(row.get(key), raw.get(key), "item " + key)
            for field, original in (("eventTime", "startTime"), ("endTime", "endTime")):
                same(row[field], datetime.fromisoformat(raw[original]).isoformat(), "item window")
            same(row["type"], "TEST" if owner == 62 else "STEP", "item role")
        elif source == "log":
            page = 2 if owner == 79 and paths[8] in replies else 1
            raw, = replies[paths[6 if owner == 75 else 6+page]]["body"]["content"]
            observed_at(row, datetime.fromisoformat(raw["time"]))
            same([row["eventTime"], row["page"], row["assertion"], row["capturedAt"]],
                 [datetime.fromisoformat(raw["time"]).isoformat(), page,
                  dict(id="queue-7", expected="DONE", actual="QUEUED"), evidence[f"logs:{owner}"]["capturedAt"]],
                 "log support")

    reads, stop = result["steps"][:-1], result["steps"][-1]
    same([s["itemId"] for s in reads], targets, "missing or unexpected action")
    for n, step in enumerate(reads, 1):
        owner = step["itemId"]
        balance = dict(actions=3-n, reads=3-n)
        same([step["step"], step["action"], step["operation"], step["requestId"], step["charged"], step["remaining"]],
             [n, "run", "items" if n == 1 else "logs", f"{run}-{n}", dict(actions=1, reads=1), balance],
             "logical action")
        if not step["refs"]:
            same([step["outcome"], step["coverage"]],
                 ["invalid", dict(total=None, returned=0, pages=[], pageSize=None)], "withdrawn coverage")
        elif n == 1:
            same([step["outcome"], step["coverage"]],
                 ["complete", dict(total=3, returned=3, pages=[], pageSize=None)], "original inventory coverage")
            same(sorted(step["refs"]), sorted(ref for ref in expected if ref.startswith("item:")), "item references")
        else:
            query = evidence[f"logs:{owner}"]
            pages = [replies[p]["body"] for p in paths[6:] if f"item={owner}&" in p and p in replies]
            total = sum(len(p["content"]) for p in pages)
            scope_refs = [r for r in expected if r.startswith("log") and evidence[r]["itemId"] == owner]
            same(sorted(step["refs"]), sorted(scope_refs), "crossed citation")
            for record in (query, step):
                same(record["coverage"], dict(total=total, returned=total, pages=list(range(1, len(pages)+1)),
                                              pageSize=20), "log coverage")
                same(record["outcome"], "complete" if total else "empty", "log outcome")
    same([stop["action"], stop["reason"], stop["step"], stop["charged"], stop["remaining"], result["remaining"]],
         ["stop", report["stopReason"], len(reads)+1, dict(actions=0, reads=0), balance, balance], "terminal step")
    same(stop["missing"], report["limitations"], "stale stop")


def check_reservation(key: str, observed: dict) -> None:
    attempts, transport = observed["attempts"], observed["transport"]
    launch = "/api/v1/demo_personal/launch/43"
    allowed = {"wait_0": 30, "wait_29": 1, "db_short": 1}
    same([a["path"] for a in attempts], [MEMBER] if key == "final" else [MEMBER, launch], "reservation count")
    same([a["path"] for a in transport], [MEMBER, launch] if key in allowed else [MEMBER], "actual sends")
    same(attempts[0], dict(path=MEMBER, sent=True, outcome="ok"), "membership")
    check(0 < transport[0]["timeout"] <= (2 if key.startswith("db_") else 30), "identity timeout")
    if key == "final":
        same(observed["reason"], "ok", "last slot refused")
    elif key in allowed:
        same([observed["reason"], attempts[-1]["sent"], attempts[-1]["outcome"]], ["ok", True, "ok"],
             "launch not settled")
        check(0 < transport[-1]["timeout"] <= allowed[key], "stale timeout")
    else:
        check(not attempts[-1]["sent"], "false send receipt")
        expected = ("stale", "unknown") if key == "takeover" else ("timeout", "not_sent")
        same((observed["reason"], attempts[-1]["outcome"]), expected, "reservation disposition")
