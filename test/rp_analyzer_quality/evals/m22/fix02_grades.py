"""Grade saved, admitted public submissions. No worker, telemetry, model or product import."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
import json

from ..graders.m21 import expected_returns
from .fix01_grades import observed_at
from .grades import GAPS, business_paths, check, same

VERSION = "m22-fix03-code-3"
OFFLINE = {"C02", "C03", "H7X4"}
PAIRS = ("C02", "C03", "B1_complete", "B1_timeout", "review1_intact", "review1_wrong",
         "review2_intact", "review2_wrong", "retry_passed_early", "page2_missing_stats")
RECOVERY = (
    *(f"review{i}_{fault}" for i in (1, 2) for fault in ("intact", "wrong", "empty")),
    *(f"retry_{status}_{fault}" for status in ("passed", "failed") for fault in ("intact", "early")),
    *(f"{source}_{fault}" for source in ("complete", "page2_missing", "page2_timeout", "denied_stale")
      for fault in ("intact", "stats")),
)
DISPATCH = ("dispatch_short", "dispatch_expired", "dispatch_takeover")
UNKNOWN = dict(total=None, returned=0, pages=[], pageSize=None)
EMPTY = dict(total=0, returned=0, pages=[1], pageSize=20)
CHILD_ADVICE = "Verify the nested step against the selected attempt before using its logs."
TIME_ADVICE = "Verify the query observation time against the start of its owning item."


@dataclass(frozen=True)
class Obligations:
    request: dict
    items: list[dict]
    reads: list[tuple]
    findings: dict
    stop: str
    gaps: list[str]
    advice: str | None
    event: dict | None = None


def expected_findings(key: str, case: dict) -> Obligations:
    """Reconstruct the strongest defensible result solely from assigned input and fault."""
    check(key in OFFLINE or key in RECOVERY or key in PAIRS, "unassigned trial")
    offline = key in OFFLINE
    if offline:
        request = case["request"]
        items = case["evidence"]["items"]
        original = request["attemptId"]
        query, = [q for q in case["evidence"]["reads"] if q["itemId"] == original]
        outcome = "denied" if query["outcome"] == "denied" else "complete"
        check((outcome == "denied") == (key != "C02"), "crossed denial")
        same(query["total"], None if outcome == "denied" else 0, "empty source")
        same(original, 831 if key == "H7X4" else 101, "wrong offline task")
    else:
        target = case["target"]
        original = target["original"]
        request = dict(instance="simulated-rp", project=target["project"], environment=target["environment"],
                       launchId=target["launch"], attemptId=original,
                       cutoff=datetime.fromisoformat(target["cutoff"]).isoformat())
        calls = [case["responses"][p] for p in business_paths(case)]
        same(original, 101 if key.startswith("retry_") else 62, "wrong source")
        items = [calls[n]["body"] for n in ((1, 4) if original == 101 else (1, 4, 5))]
        outcome = {200: "complete", 403: "denied", 404: "partial", None: "timeout"}[calls[-1]["status"]]
        if original == 101:
            same(calls[-1]["body"]["content"], [], "empty query")

    # A paid inventory keeps its original count when only B's eligibility is withdrawn.
    prior = len(items)
    if key.endswith("_stats"):
        items = [r for r in items if r["id"] != 79]
    refs = [f"item:{item['id']}" for item in items]
    reads = [(original, "complete", dict(total=prior, returned=prior, pages=[], pageSize=None), refs)]
    retry = offline or original == 101
    # Only the original without a launch needs the retry as its scope witness.
    if "launchId" in items[0]:
        same(items[0]["launchId"], request["launchId"], "inconsistent original launch")
    support = refs if retry and "launchId" not in items[0] else refs[:1]
    findings = {"attempt_failed": (dict(status="FAILED"), support, "bound_attempt")}
    gaps, advice = GAPS[outcome]
    event = None
    if retry:
        last = items[1]
        findings["retry_status"] = (dict(itemId=last["id"], status=last["status"]), refs, "unique_retry")
        if key.endswith("_early"):
            reads.append((original, "invalid", UNKNOWN, []))
            outcome, gaps, advice = "evidence_gap", ["invalid_query_time", "unsupported_claim"], TIME_ADVICE
        elif outcome == "denied":
            reads.append((original, "denied", UNKNOWN, []))
        else:
            logs = [f"logs:{original}"]
            reads.append((original, "empty", EMPTY, logs))
            findings["logs_empty"] = (dict(itemId=original), support + logs, "complete_empty")
    else:
        reads.append((75, "empty", EMPTY, ["logs:75"]))
        if key.endswith("_stats"):
            reads.append((79, "denied" if outcome == "denied" else "invalid", UNKNOWN, []))
            if outcome == "denied":
                gaps = ["denied", "invalid_child"]
            else:
                outcome, gaps, advice = "evidence_gap", ["invalid_child", "unsupported_claim"], CHILD_ADVICE
        elif outcome == "denied":
            reads.append((79, "denied", UNKNOWN, []))
        else:
            pages = [c["body"] for c in calls[7:] if c["status"] == 200]
            coverage = dict(total=pages[0]["page"]["totalElements"], pageSize=pages[0]["page"]["size"],
                            returned=sum(len(p["content"]) for p in pages),
                            pages=[p["page"]["number"] for p in pages])
            logs = ["logs:79"]
            if outcome == "complete":
                event, = pages[1]["content"]
                assertion = json.loads(event["message"])["assertion"]
                logs.append(f"log:{event['id']}")
                values = dict(assertionId=assertion["id"], expected=assertion["expected"], actual=assertion["actual"])
                findings["status_mismatch"] = (values, support + ["item:79", *logs], "bound_assertion")
            reads.append((79, "complete" if event else "partial", coverage, logs))
    return Obligations(request, items, reads, findings, outcome, gaps, advice, event)


def verify_attempt(result: dict, plan: Obligations) -> None:
    original = plan.request["attemptId"]
    for row in [result["request"], result["report"], *result["evidence"], *result["claims"]]:
        same(row["attemptId"], original, "retry substituted")
    same(result["steps"][0]["itemId"], original, "original lookup")
    failed, = [r for r in result["evidence"] if r["id"] == f"item:{original}"]
    same([failed["uuid"], failed["status"]], [plan.items[0]["uuid"], "FAILED"], "lost failure")


def latest_observations(case: dict) -> dict[int, datetime]:
    """A query covers every returned event, even when only an older assertion is cited."""
    latest = {}
    for path in business_paths(case):
        response = case["responses"][path]
        if "/log?" not in path or response["status"] != 200:
            continue
        owner = int(path.split("filter.eq.item=")[1].split("&")[0])
        for event in response["body"]["content"]:
            same(event["itemId"], owner, "crossed page")
            stamp = datetime.fromisoformat(event["time"])
            check(stamp.tzinfo is not None, "event timezone")
            latest[owner] = max(latest.get(owner, stamp), stamp)
    return latest


def verify_scope(result: dict, plan: Obligations, case: dict) -> None:
    request = result["request"]
    offline = "evidence" in case
    run = request["investigationId"]
    check(isinstance(run, str) and run and result["version"] == "m1.v1", "run version")
    authority = "offline-reader" if offline else "rp-reader"
    same(request, plan.request | dict(investigationId=run, profile="m1.v1", authority=authority,
                                      goal="investigate_failure"), "changed request")
    same(result["report"]["cutoff"], plan.request["cutoff"], "cutoff")
    scope = {k: request[k] for k in ("instance", "project", "environment", "launchId")}
    items = {r["id"]: r for r in plan.items}
    latest = {} if offline else latest_observations(case)
    for row in result["evidence"]:
        owner = row["itemId"]
        raw = items[owner]
        for field in scope.keys() & row.keys():
            same(row[field], scope[field], "contradictory ownership")
        same([row["scope"], row["redacted"], row["version"]], [scope, True, "m1.v1"], "provenance")
        if offline:
            same(row["capturedAt"], case["evidence"]["capturedAt"], "offline provenance")
        else:
            observed_at(row, datetime.fromisoformat(raw["startTime"]))
        if row["source"] == "items":
            same([row["id"], row["complete"]], [f"item:{owner}", True], "item owner")
            for field in ("status", "uuid", "parent", "launchId", "testCaseId", "hasChildren"):
                same(row.get(field), raw.get(field), "item provenance")
            if not offline:
                for field in ("hasStats", "hasNestedSteps"):
                    same(row[field], raw[field], "item role")
                for field, source in (("eventTime", "startTime"), ("endTime", "endTime")):
                    same(row[field], datetime.fromisoformat(raw[source]).isoformat(), "item interval")
                observed_at(row, datetime.fromisoformat(raw["endTime"]))
                role = {62: "suite_attempt", 75: "direct_nested_step", 79: "direct_nested_step",
                        101: "prior_attempt", 102: "final_attempt"}[owner]
                same([row["rawType"], row["mapping"]], [raw["type"], role], "owner mapping")
            same(row["type"], "STEP" if owner in (75, 79) else "TEST", "item type")
            if "retries" in raw:
                first = plan.items[0]
                same(row["retries"], [{k: first[k] for k in ("id", "uuid", "status")}], "retry linkage")
        else:
            check(row["source"] == "logs" and row["id"] in (f"logs:{owner}", "log:910"), "log source")
            if owner in latest:
                observed_at(row, latest[owner])
            if row["id"] == "log:910":
                check(owner == plan.event["itemId"] == 79, "crossed event")


def verify_coverage(result: dict, plan: Obligations) -> None:
    evidence = {e["id"]: e for e in result["evidence"]}
    expected = [ref for _, _, _, refs in plan.reads for ref in refs]
    same(sorted(e["id"] for e in result["evidence"]), sorted(expected), "missing or duplicate evidence")
    for i, (step, (owner, outcome, coverage, refs)) in enumerate(zip(
            result["steps"][:-1], plan.reads, strict=True), 1):
        route = ("items", "bind_failed_attempt", "obtain_attempt") if i == 1 else (
            "logs", "read_attempt_logs", "obtain_assertion")
        actual = [step[k] for k in ("action", "step", "operation", "skill", "reason", "mode", "policy",
                                     "version", "itemId", "requestId", "outcome", "coverage", "refs")]
        same(actual, ["run", i, *route, "deterministic", "m1.v1", "m1.v1", owner,
                      f"{result['request']['investigationId']}-{i}", outcome, coverage, refs], "read or page")
        if i > 1 and refs:
            query = evidence[refs[0]]
            same([query[k] for k in ("source", "itemId", "outcome", "coverage", "complete", "eventTime")],
                 ["logs", owner, outcome, coverage, outcome != "partial", None], "query coverage")


def verify_citations(result: dict, plan: Obligations) -> None:
    evidence = {r["id"]: r for r in result["evidence"]}
    if plan.event:
        event, cited = plan.event, evidence["log:910"]
        instant = datetime.fromisoformat(event["time"])
        observed_at(cited, instant)
        same([cited[k] for k in ("page", "complete", "assertion", "eventTime", "capturedAt", "itemId")],
             [2, True, json.loads(event["message"])["assertion"], instant.isoformat(),
              evidence["logs:79"]["capturedAt"], event["itemId"]], "decisive event")
    for kind, claim, decision in zip(plan.findings, result["claims"], result["decisions"], strict=True):
        _, refs, reason = plan.findings[kind]
        check(all(evidence[r]["version"] == "m1.v1" and evidence[r]["complete"] is True for r in refs),
              "stale support")
        same([claim[k] for k in ("support", "oppose", "rule", "versions")],
             [refs, [], "m1.v1", dict.fromkeys(refs, "m1.v1")], "unrelated support")
        same(decision, dict(claimId=kind, checked=refs, disposition="verified", published=True, reason=reason,
                            missing=[]), "unchecked citation")


def verify_strength(result: dict, plan: Obligations) -> None:
    same([result["report"][k] for k in ("facts", "hypotheses")], [list(plan.findings), []], "unlicensed finding")
    for kind, claim in zip(plan.findings, result["claims"], strict=True):
        check(set(claim) == {"kind", "id", "values", "attemptId", "support", "oppose", "rule", "versions"},
              "unverified narrative")
        same([claim["kind"], claim["id"], claim["values"]], [kind, kind, plan.findings[kind][0]], "claim")


def verify_stop(result: dict, plan: Obligations) -> None:
    report, terminal = result["report"], result["steps"][-1]
    same([report["stopReason"], report["limitations"]], [plan.stop, plan.gaps], "stale stop or gap")
    same([terminal[k] for k in ("step", "action", "reason", "missing", "refs")],
         [len(plan.reads)+1, "stop", plan.stop, plan.gaps, []], "stale terminal action")


def verify_logical_budget(result: dict, plan: Obligations, offline: bool, *, limit: int = 3) -> None:
    limits = dict(actions=8, reads=16) if offline else dict(actions=limit, reads=limit)
    same({k: result["limits"][k] for k in limits}, limits, "logical limits")
    check(len(result["steps"]) == len(plan.reads)+1, "logical read count")
    for i, step in enumerate(result["steps"]):
        charge = int(i < len(plan.reads))
        balance = {k: v-i-charge for k, v in limits.items()}
        same([step["charged"], step["remaining"]], [dict(actions=charge, reads=charge), balance], "debit")
    same(result["remaining"], balance, "final balance")


def assess(checks: dict[str, Callable[[], None]]) -> dict:
    """Keep scoring other dimensions after a missing field, failed check or malformed record."""
    errors = {}
    for name, verify in checks.items():
        try:
            verify()
        except (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError):
            errors[name] = f"invalid_{name}"
    return dict(status="FAIL" if errors else "PASS", grade=int(not errors),
                dimensions={k: k not in errors for k in checks}, errors=errors)


def grade_version(key: str, case: dict, observed: dict) -> dict:
    """Regrade one saved trial on its frozen input. Also supports the separate teaching replay."""
    from .fix02_audit import verify_access, verify_budget, verify_commit

    plan = expected_findings(key, case)
    offline = key in OFFLINE
    replies = observed.get("replies") or [{}]
    result = observed.get("result") if offline else replies[-1].get("result")
    result = result or {}

    def authorization():
        if offline:
            same(observed["returns"], expected_returns(case), "unauthorized or incomplete source")
        else:
            verify_access(key, case, observed)

    def budget():
        verify_logical_budget(result, plan, offline)
        if not offline:
            verify_budget(key, case, observed)

    def publication():
        check(set(result["report"]) == {"attemptId", "cutoff", "facts", "hypotheses", "stopReason",
                                        "limitations", "nextCheck"}, "extra report content")
        if not offline:
            verify_commit(observed)

    return assess(dict(
        attempt=lambda: verify_attempt(result, plan),
        scope=lambda: verify_scope(result, plan, case),
        coverage=lambda: verify_coverage(result, plan),
        citation=lambda: verify_citations(result, plan),
        strength=lambda: verify_strength(result, plan),
        authorization=authorization, budget=budget,
        stop=lambda: verify_stop(result, plan),
        publication=publication,
        advice=lambda: same(result["report"]["nextCheck"], plan.advice, "stale advice"),
    ))


def audit_native(key: str, case: dict, observed: dict) -> dict:
    if key in DISPATCH:
        from .fix02_audit import dispatch_checks

        return assess(dispatch_checks(key, case, observed))
    check(key in RECOVERY, "unknown native key")
    return grade_version(key, case, observed)
