"""Independently reconcile the twelve admitted FIX-03 process and SQL receipts.

Only the supervisor sees these assignments. The worker's proposed limitations,
charges and evidence never determine which reads were due or what they mean.
"""

from datetime import datetime, timedelta
import json

from ..datasets.dev.m21.fix01 import FIRST, LAST, PREFIX, ROOT
from .grades import check, digest, same, snapshot


# Paid physical slots and completed logical actions immediately before each kill.
BARRIERS = {"review_items": (12, 1), "review_a": (14, 2), "review_b": (18, 3), "publish": (19, 3)}
MEMBER = ("/api/users", "identity", None, None)
READS = [
    (ROOT + "/launch/43", "launch", 43, None),
    (ROOT + "/item/62", "item", 62, None),
    (ROOT + "/item/51", "suite", 51, None),
    (ROOT + "/item?filter.eq.launchId=43&page.page=1&page.size=20&filter.eq.hasStats=false", "children", 43, 1),
    (ROOT + "/item/75", "item", 75, None),
    (ROOT + "/item/79", "item", 79, None),
    (FIRST, "logs", 75, 1),
    (PREFIX, "logs", 79, 1),
    (LAST, "logs", 79, 2),
]


def instant(value: str | datetime) -> datetime:
    when = datetime.fromisoformat(value) if isinstance(value, str) else value
    check(isinstance(when, datetime) and when.tzinfo, "missing clock zone")
    return when


def expect_fields(record: dict, expected: dict, reason: str) -> None:
    same({k: record[k] for k in expected}, expected, reason)


def owner(job: dict) -> dict:
    return {k: job[k] for k in ("job", "revision", "generation", "execution")}


def verify_restart(plan: dict, case: dict, observed: dict) -> None:
    prior, final = observed["before"], observed["sql"]
    first, last = prior["job"], final["job"]
    barrier, = observed["barriers"]
    reply, = observed["replies"]
    prefix, paid = BARRIERS[plan["checkpoint"]]
    publish = plan["checkpoint"] == "publish"
    spec = dict(target=case["target"], actions=3, reads=3, seconds=120, http_limit=24,
                instance="simulated-rp", policy="rp-reader-1")
    pinned = dict(job=first["job"], revision=1, parent=None, actor=case["target"]["reader"],
                  request_key=first["request_key"], spec=spec, snapshot=snapshot(case), version="recovery-1")
    check(instant(first["deadline"]) - instant(first["admitted_at"]) == timedelta(seconds=120), "budget window")
    for state, marker, generation, step in (
        (prior, barrier, 1, 11 if publish else 3 * paid), (final, reply, 2, 11)
    ):
        job = state["job"]
        expect_fields(job, pinned | dict(generation=generation, thread_id=f"{first['job']}:1:{generation}",
                                        state="running" if generation == 1 else "committed"), "job binding")
        check(job["admitted_at"] == first["admitted_at"] and job["deadline"] == first["deadline"], "clock reset")
        check(job["checkpoint_id"] and job["checkpoint_hash"] and state["views"] == [], "checkpoint or views")
        expect_fields(state["checkpoint"]["metadata"],
                      dict(job=job["job"], revision=1, generation=generation, policy=digest(spec),
                           snapshot=pinned["snapshot"], version=job["version"]), "checkpoint ownership")
        same(state["checkpoint"]["metadata"]["step"], step, "checkpoint step")
        expect_fields(marker, owner(job) | dict(pid=observed["pids"][job["execution"]]), "worker identity")
    same(observed["exits"], [-9, 0], "kill and recovery")
    same(sorted(observed["pids"]), sorted([first["execution"], last["execution"]]), "workers")
    check(len(set(observed["pids"].values())) == 2, "process isolation")
    same([prior["history"], prior["reports"], first["used"]], [[], [], prefix], "before publication")

    versions = prior["checkpoint"]["versions"]
    if publish:
        check(barrier["event"] == "before_commit" and "report" in versions, "pre-commit barrier")
        channel, node, successor, before = "evidence", "report", "publish", False
    else:
        expect_fields(barrier, dict(event="checkpoint", checkpoint_id=first["checkpoint_id"], remaining=24-prefix,
                                    operation=f"review{paid}", target=(62, 75, 79)[paid-1],
                                    node="review_findings", successor="choose_check"), "review barrier")
        check("branch:to:choose_check" in versions and "report" not in versions, "review successor")
        limits = {"denied_stale": ["denied"], "invalid_assertion": ["invalid_assertion"], "complete": []}
        before = limits[plan["source"]]
        channel, node, successor = "gaps", "review_findings", "choose_check"
    mutation = plan["change"]
    after = {"intact": before, "stale_budget": ["budget_exhausted"], "clear_gaps": [], "stats": True}[mutation]
    proof = observed["injection"]
    expect_fields(proof, dict(channel=channel, mutation=mutation, node=node, successor=successor,
                              prior_version=versions[channel], before=before, after=after), "saved change")
    check(proof["hash"] and proof["version"], "missing checkpoint proof")
    same([proof["hash"] == first["checkpoint_hash"], proof["version"] == versions[channel]],
         [mutation == "intact"] * 2, "checkpoint hash and version")


def expected_cache(operation: str, response: dict) -> dict | None:
    """Project the public fixture's permitted fields, including parse failure and stale 403 body."""
    body = response["body"]
    if operation == "identity" or response["status"] in (None, 404):
        return None
    if response["status"] == 403:
        return {"status": 403}
    if operation == "launch":
        return {k: v for k, v in body.items() if k != "mode"} | dict(attributes=[
            dict(key="pf.env", value="sim"), dict(key="pf.seed_run", value="present")])
    if operation in ("retries", "children"):
        return dict(page=body["page"], content=[{k: v for k, v in row.items() if k != "name"}
                                               for row in body["content"]])
    if operation != "logs":
        return {k: v for k, v in body.items() if k != "name"}
    content = []
    for raw in body["content"]:
        row = {k: raw[k] for k in ("id", "itemId", "time")}
        if raw["level"] == "error":
            assertion = json.loads(raw["message"])["assertion"]
            if assertion["actual"] is False:
                row["invalid_assertion"] = True
            else:
                row["assertion"] = assertion
        content.append(row)
    return dict(page=body["page"], content=content)


def verify_reads(plan: dict, case: dict, observed: dict) -> None:
    prior, final = observed["before"], observed["sql"]
    first, last = prior["job"], final["job"]
    prefix, paid = BARRIERS[plan["checkpoint"]]
    schedule = [leg for read in READS for leg in (MEMBER, read)]
    if plan["checkpoint"] == "publish":
        schedule.append(MEMBER)  # first worker was already authorized to commit
    schedule.insert(prefix, MEMBER)  # takeover
    schedule.append(MEMBER)  # authorize publication by the current worker
    same([len(observed["journal"]), last["used"]], [len(schedule)] * 2, "physical accounting")
    same(prior["attempts"], final["attempts"][:prefix], "changed saved GET")
    same(prior["actions"], final["actions"][:paid], "changed saved action")
    actions = [owner(first if i <= paid else last) | dict(step=i, operation=op, target=item)
               for i, (op, item) in enumerate([("items", 62), ("logs", 75), ("logs", 79)], 1)]
    same(final["actions"], actions, "logical charges")

    # Files can arrive in either order. Preserve all entries within each file.
    for job, start, end in ((first, 1, prefix), (last, prefix+1, len(schedule))):
        received = [r for r in observed["journal"] if r["execution"] == job["execution"]]
        expected = [owner(job) | dict(pid=observed["pids"][job["execution"]], seq=i, path=path,
                                      status=case["responses"][path]["status"])
                    for i, (path, *_) in enumerate(schedule[start-1:end], start)]
        same(received, expected, "process GET order or status")
    saved = instant(first["admitted_at"])
    for i, (attempt, leg) in enumerate(zip(final["attempts"], schedule, strict=True), 1):
        path, operation, target, page = leg
        source = case["responses"][path]
        outcome = {200: "ok", 403: "denied"}[source["status"]]
        retained = expected_cache(operation, source)
        checksum = digest([last["job"], 1, i, last["snapshot"], path, outcome, retained])
        expected = dict(seq=i, path=path, operation=operation, target=target, page=page,
                        outcome=outcome, response=retained, checksum=checksum)
        expect_fields(attempt, owner(first if i <= prefix else last) | expected, f"saved response {i}")
        reserved, completed = instant(attempt["reserved_at"]), instant(attempt["saved_at"])
        check(saved <= reserved <= completed <= instant(last["deadline"]), "SQL settlement order")
        saved = completed


def verify_evidence(plan: dict, case: dict, result: dict) -> None:
    scope = dict(instance="simulated-rp", project="demo_personal", environment="sim", launchId=43)
    source = case["responses"]
    removed = plan["change"] == "stats"
    denied = source[LAST]["status"] == 403
    mismatch = plan["source"] == "complete"
    items = [62, 75] if removed else [62, 75, 79]
    inventory = [f"item:{item}" for item in items]
    refs = [inventory, ["logs:75"], [] if removed or denied else ["logs:79"]]
    if mismatch:
        refs[-1].append("log:910")
    evidence = {row["id"]: row for row in result["evidence"]}
    same([row["id"] for row in result["evidence"]], sum(refs, []), "omitted or extra evidence")
    for row in evidence.values():
        expect_fields(row, dict(scope=scope, attemptId=62, version="m1.v1", complete=True, redacted=True),
                      "scope and completeness")
        expect_fields(scope, {k: row[k] for k in scope if k in row}, "conflicting repeated scope")
    for item in items:
        raw = source[f"{ROOT}/item/{item}"]["body"]
        row = evidence[f"item:{item}"]
        properties = {k: raw[k] for k in ("status", "uuid", "parent", "launchId", "hasStats",
                                          "hasChildren", "hasNestedSteps", "testCaseId") if k in raw}
        expect_fields(row, properties | dict(itemId=item, source="items", rawType="STEP",
                                            type="TEST" if item == 62 else "STEP",
                                            mapping="suite_attempt" if item == 62 else "direct_nested_step"),
                      "effective item role")
        check(instant(row["capturedAt"]) >= instant(row["eventTime"]) == instant(raw["startTime"])
              and instant(row["capturedAt"]) >= instant(row["endTime"]) == instant(raw["endTime"]),
              "item provenance")

    first, sibling, nested, _ = result["steps"]
    expect_fields(first, dict(outcome="complete", coverage=dict(total=3, returned=3, pages=[], pageSize=None)),
                  "paid inventory")
    for i, (step, item) in enumerate(zip([first, sibling, nested], [62, 75, 79]), 1):
        expect_fields(step, dict(step=i, action="run", itemId=item, operation="items" if i == 1 else "logs",
                                 mode="deterministic", policy="m1.v1", version="m1.v1",
                                 skill="bind_failed_attempt" if i == 1 else "read_attempt_logs",
                                 reason="obtain_attempt" if i == 1 else "obtain_assertion",
                                 requestId=f"{result['request']['investigationId']}-{i}", refs=refs[i-1],
                                 charged=dict(actions=1, reads=1), remaining=dict(actions=3-i, reads=3-i)),
                      "logical debit and references")
    for step, item, paths in ((sibling, 75, [FIRST]), (nested, 79, [PREFIX, LAST])):
        if item == 79 and (denied or removed):
            expect_fields(step, dict(outcome="denied" if denied else "invalid",
                                     coverage=dict(total=None, returned=0, pages=[], pageSize=None)), "B unavailable")
            continue
        events = [r for path in paths for r in source[path]["body"]["content"]]
        coverage = dict(pages=list(range(1, len(paths)+1)), pageSize=20, returned=len(events), total=len(events))
        outcome = "complete" if events else "empty"
        query = evidence[f"logs:{item}"]
        expect_fields(step, dict(outcome=outcome, coverage=coverage), "read coverage")
        expect_fields(query, dict(source="logs", itemId=item, eventTime=None, outcome=outcome, coverage=coverage),
                      "query coverage")
        latest = max([instant(evidence[f"item:{item}"]["eventTime"]), *(instant(r["time"]) for r in events)])
        check(instant(query["capturedAt"]) >= latest, "observation predates returned event")
    if mismatch:
        event, = source[LAST]["body"]["content"]
        log = evidence["log:910"]
        expect_fields(log, dict(itemId=79, source="logs", page=2, assertion=json.loads(event["message"])["assertion"]),
                      "B2 citation")
        check(instant(log["eventTime"]) == instant(event["time"]) and
              instant(log["capturedAt"]) == instant(evidence["logs:79"]["capturedAt"]), "assertion provenance")


def verify_findings(plan: dict, result: dict, job: dict) -> None:
    """B's stale parser warning disappears only when no active sibling owns it."""
    cutoff = instant(job["spec"]["target"]["cutoff"]).isoformat()
    same(result["request"], dict(attemptId=62, authority="rp-reader", cutoff=cutoff, environment="sim",
                                 goal="investigate_failure", instance="simulated-rp", investigationId=job["job"]+"-1",
                                 launchId=43, profile="m1.v1", project="demo_personal"), "request")
    facts = {"attempt_failed": (["item:62"], dict(status="FAILED"), "bound_attempt")}
    if plan["source"] == "complete":
        facts["status_mismatch"] = (["item:62", "item:79", "logs:79", "log:910"],
                                    dict(assertionId="queue-7", expected="DONE", actual="QUEUED"), "bound_assertion")
        stop, gaps, advice = "complete", [], None
    elif plan["source"] == "denied_stale":
        stop, gaps, advice = "denied", ["denied"], "Recheck read permission before retrying this scope."
    elif plan["change"] == "stats":
        sibling = ["invalid_assertion"] if plan["source"] == "both_invalid" else []
        stop, gaps = "evidence_gap", sibling + ["invalid_child", "unsupported_claim"]
        advice = "Verify the nested step against the selected attempt before using its logs."
    else:
        stop, gaps, advice = "evidence_gap", ["invalid_assertion"], "Resolve the recorded evidence gap before retrying."
    for kind, claim, decision in zip(facts, result["claims"], result["decisions"], strict=True):
        refs, values, reason = facts[kind]
        same(claim, dict(attemptId=62, id=kind, kind=kind, rule="m1.v1", support=refs, oppose=[], values=values,
                         versions=dict.fromkeys(refs, "m1.v1")), "claim strength and citation")
        same(decision, dict(claimId=kind, checked=refs, reason=reason, disposition="verified", missing=[],
                            published=True), "claim decision")
    same(result["report"], dict(attemptId=62, cutoff=cutoff, facts=list(facts), hypotheses=[], limitations=gaps,
                                nextCheck=advice, stopReason=stop), "published facts, limitations and advice")
    zero = dict(actions=0, reads=0)
    expect_fields(result["limits"], dict(actions=3, reads=3), "initial balance")
    same(result["remaining"], zero, "final balance")
    expect_fields(result["steps"][-1], dict(step=4, action="stop", reason=stop, missing=gaps, refs=[],
                                            charged=zero, remaining=zero), "terminal decision")


def audit(plan: dict, case: dict, observed: dict) -> None:
    """Reject a contradictory receipt even if its two copies and checksums agree."""
    verify_restart(plan, case, observed)
    verify_reads(plan, case, observed)
    sql = observed["sql"]
    job = sql["job"]
    row, = sql["reports"]
    reply, = observed["replies"]
    report = row["report_id"]
    same(sql["history"], [dict(operation="INSERT", job=job["job"], revision=1, report_id=report)], "commit count")
    committed = instant(row["committed_at"])
    check(report and instant(sql["attempts"][-1]["saved_at"]) <= committed <= instant(job["deadline"]),
          "publication before final authorization or after expiry")
    expect_fields(row, owner(job), "commit owner")
    same(row["checksum"], digest([job["job"], 1, job["spec"], job["snapshot"], report, row["result"]]),
         "commit checksum")
    expect_fields(reply, dict(status="committed", report_id=report, result=row["result"]), "caller result")
    verify_evidence(plan, case, row["result"])
    verify_findings(plan, row["result"], job)
