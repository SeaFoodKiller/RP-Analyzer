"""Compare visible findings with admitted public RP replies, independently of the worker."""

from datetime import datetime
from hashlib import sha256
import json


def check(condition: object, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: object) -> str:
    return sha256(canonical(value).encode()).hexdigest()


def same(actual: object, expected: object, reason: str) -> None:
    # JSON comparison distinguishes an uncharged False from numeric zero.
    check(canonical(actual) == canonical(expected), reason)


def snapshot(case: dict) -> str:
    return digest({path: reply for path, reply in case["responses"].items() if path != "/api/users"})


def business_paths(case: dict) -> list[str]:
    """Build the ordered read plan from the selected attempt, never from the receipt."""
    target, replies = case["target"], case["responses"]
    root = "/api/v1/" + target["project"]
    launch, original = target["launch"], target["original"]
    paths = [f"{root}/launch/{launch}", f"{root}/item/{original}"]
    failed = replies[paths[1]]["body"]
    retries = replies[paths[0]]["body"]["hasRetries"]
    if retries:
        paths.append(f"{root}/item?filter.eq.launchId={launch}&filter.eq.hasRetries=true&page.page=1&page.size=30")
        finals = [row for row in replies[paths[-1]]["body"]["content"]
                  if any(link["id"] == original for link in row["retries"])]
        if len(finals) != 1:
            return paths  # two finals claiming the same original
    paths.append(f"{root}/item/{failed['parent']}")
    owners = [original]
    if retries:
        paths.append(f"{root}/item/{finals[0]['id']}")
    elif failed["hasNestedSteps"]:
        paths.append(f"{root}/item?filter.eq.launchId={launch}&page.page=1&page.size=20&filter.eq.hasStats=false")
        owners = sorted(row["id"] for row in replies[paths[-1]]["body"]["content"] if row["parent"] == original)
        paths.extend(f"{root}/item/{owner}" for owner in owners)
    for owner in owners:
        for page in range(1, 3 if len(owners) == 2 and owner == owners[1] else 2):
            paths.append(f"{root}/log?filter.eq.item={owner}&page.page={page}&page.size=20&page.sort=logTime,DESC")
    return paths


# Each stop has its own obligations, even if the same factual claims survive.
GAPS = {
    "complete": ([], None),
    "timeout": (["timeout", "partial"], "Resolve the recorded evidence gap before retrying."),
    "partial": (["not_found", "partial"], "Obtain the missing pages for the same query."),
    "budget_exhausted": (["budget_exhausted", "partial"], "Reassess the remaining check with a sufficient budget."),
    "invalid_binding": (["invalid_binding", "invalid"], "Resolve the recorded evidence gap before retrying."),
    "conflict": (["invalid", "conflict"], "Obtain evidence that resolves the contradictory observations."),
    "denied": (["denied"], "Recheck read permission before retrying this scope."),
}


def verify_report(state: dict, case: dict, stop: str) -> str:
    """Reconcile each step, proposal, decision and final sentence. Return a parity digest."""
    target = case["target"]
    original = target["original"]
    request = state["request"]
    run = request["investigationId"]
    scope = dict(instance="simulated-rp", project=target["project"], environment=target["environment"],
                 launchId=target["launch"])
    cutoff = datetime.fromisoformat(target["cutoff"]).isoformat()
    same(request, dict(**scope, attemptId=original, cutoff=cutoff, investigationId=run, authority="rp-reader",
                       profile="m1.v1", goal="investigate_failure"), "request scope")
    check(run and state["version"] == "m1.v1", "run version")
    calls = [case["responses"][p]["body"] for p in business_paths(case)]
    ambiguous = stop == "invalid_binding"
    retry = calls[0]["hasRetries"] and not ambiguous
    if ambiguous:
        items, owners = [], []
    elif retry:
        items, owners = [calls[1], calls[4]], [original]
    else:
        items, owners = [calls[1], calls[4], calls[5]], [calls[4]["id"], calls[5]["id"]]
    steps = state["steps"]
    check(len(steps) == len(owners) + 2, "read count")
    evidence = {row["id"]: row for row in state["evidence"]}
    retained = [ref for step in steps for ref in step["refs"]]
    check(len(retained) == len(evidence) == len(state["evidence"]) and set(retained) == evidence.keys(),
          "orphan evidence")
    for row in evidence.values():
        check(row["scope"] == scope and row["attemptId"] == original and row["redacted"] is True
              and row["version"] == "m1.v1" and datetime.fromisoformat(row["capturedAt"]).tzinfo, "evidence scope")
    for item in items:
        row = evidence[f"item:{item['id']}"]
        check(row["source"] == "items" and row["itemId"] == item["id"] and row["complete"] is True
              and row["eventTime"] == datetime.fromisoformat(item["startTime"]).isoformat()
              and row["endTime"] == datetime.fromisoformat(item["endTime"]).isoformat()
              and row["type"] == ("STEP" if item["hasStats"] is False else "TEST"), "bound item")
        for field in ("status", "parent", "uuid", "launchId", "testCaseId", "hasNestedSteps", "hasStats"):
            same(row.get(field), item.get(field), "item provenance")
    if retry:
        same(evidence[f"item:{items[1]['id']}"]["retries"], [
            {k: items[0][k] for k in ("id", "uuid", "status")}], "retry provenance")
    refs = [f"item:{item['id']}" for item in items]
    support = refs if retry else refs[:1]
    findings = {}
    if items:
        findings["attempt_failed"] = (dict(status="FAILED"), support, "bound_attempt")
    if retry:
        findings["retry_status"] = (dict(status=items[1]["status"], itemId=items[1]["id"]), support, "unique_retry")
        findings["logs_empty"] = (dict(itemId=original), support + [f"logs:{original}"], "complete_empty")
    unknown = dict(total=None, returned=0, pages=[], pageSize=None)
    inventory = dict(total=len(items), returned=len(items), pages=[], pageSize=None)
    reads = [(original, "invalid" if ambiguous else "complete", unknown if ambiguous else inventory, refs)]
    for index, owner in enumerate(owners):
        if stop == "conflict" or (stop == "denied" and index == 1):
            reads.append((owner, "invalid" if stop == "conflict" else "denied", unknown, []))
            continue
        partial = index == 1 and stop in ("timeout", "budget_exhausted", "partial")
        pages = [calls[5]] if retry else [calls[6]] if index == 0 else calls[7:8 if partial else 9]
        total = pages[0]["page"]["totalElements"]
        coverage = dict(total=total, returned=sum(len(p["content"]) for p in pages), pageSize=20,
                        pages=[p["page"]["number"] for p in pages])
        outcome = "partial" if partial else "complete" if total else "empty"
        refs = [f"logs:{owner}"]
        query = evidence[refs[0]]
        check(query["itemId"] == owner and query["source"] == "logs" and query["outcome"] == outcome
              and query["complete"] is (not partial), "log provenance")
        same(query["coverage"], coverage, "log coverage")
        for page in pages:
            for event in page["content"]:
                if not event["message"].startswith("{"):
                    continue
                assertion = json.loads(event["message"])["assertion"]
                refs.append(f"log:{event['id']}")
                cited = evidence[refs[-1]]
                check(cited["assertion"] == assertion and cited["page"] == page["page"]["number"]
                      and cited["eventTime"] == datetime.fromisoformat(event["time"]).isoformat()
                      and cited["capturedAt"] == query["capturedAt"] and cited["complete"] is True
                      and cited["itemId"] == event["itemId"] == owner and cited["source"] == "logs",
                      "assertion provenance")
                values = dict(assertionId=assertion["id"], expected=assertion["expected"], actual=assertion["actual"])
                findings["status_mismatch"] = (values, support + [f"item:{owner}", *refs], "bound_assertion")
        reads.append((owner, outcome, coverage, refs))
    check(state["limits"]["actions"] == state["limits"]["reads"] == 3, "logical limits")
    for number, (owner, outcome, coverage, citations) in enumerate(reads, 1):
        action = ("items", "bind_failed_attempt", "obtain_attempt") if number == 1 else (
            "logs", "read_attempt_logs", "obtain_assertion")
        step = steps[number - 1]
        same([step.get(k) for k in ("action", "operation", "skill", "reason", "mode", "policy", "version",
                                "step", "itemId", "requestId", "outcome", "coverage", "refs")],
             ["run", *action, "deterministic", "m1.v1", "m1.v1", number, owner, f"{run}-{number}",
              outcome, coverage, citations], "executed read")
        same(step["charged"], dict(actions=1, reads=1), "logical charge")
        same(step["remaining"], dict(actions=3-number, reads=3-number), "logical balance")
    final = steps[-1]
    same([final["action"], final["step"], final["reason"], final["refs"], final["charged"],
          final["remaining"], state["remaining"]],
         ["stop", len(steps), stop, [], dict(actions=0, reads=0), steps[-2]["remaining"], steps[-2]["remaining"]],
         "terminal step")
    gaps, advice = GAPS[stop]
    same(state["report"], dict(attemptId=original, cutoff=cutoff, facts=list(findings), hypotheses=[],
                               limitations=gaps, nextCheck=advice, stopReason=stop), "visible report")
    check(len(state["claims"]) == len(state["decisions"]) == len(findings), "stale proposals")
    for index, (kind, (values, citations, reason)) in enumerate(findings.items()):
        same(state["claims"][index], dict(id=kind, kind=kind, attemptId=original, values=values,
                                         support=citations, oppose=[], rule="m1.v1",
                                         versions={ref: "m1.v1" for ref in citations}), "claim support")
        same(state["decisions"][index], dict(claimId=kind, disposition="verified", reason=reason,
                                            checked=citations, missing=[], published=True), "decision support")
    return digest([state["report"], state["claims"], state["decisions"], reads])
