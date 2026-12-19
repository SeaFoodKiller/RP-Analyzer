"""Independent proof for the admitted FIX-04 sibling cases. No application imports."""

from datetime import timedelta

from ..datasets.dev.m21.fix01 import FIRST, LAST, LOGS, ROOT
from .audit import check_publication, verify_pin
from .fix02_audit import arrivals, verify_commit
from .fix02_grades import (
    UNKNOWN, Obligations, verify_attempt, verify_citations, verify_coverage, verify_logical_budget,
    verify_scope, verify_stop, verify_strength,
)
from .fix03_audit import MEMBER, READS, expect_fields, expected_cache, instant, owner
from .grades import GAPS, check, digest, same, snapshot


DENIED_PAGE = LOGS.format(75, 2)


def verify_findings(case: dict, result: dict) -> None:
    """A's rejection always survives. Only a distinct last event can support B."""
    source = case["responses"]
    denied = DENIED_PAGE in source
    shared = any(r["id"] == 910 for r in source[FIRST]["body"]["content"])
    items = [source[f"{ROOT}/item/{item}"]["body"] for item in (62, 75, 79)]
    request = dict(instance="simulated-rp", environment="sim", project="demo_personal", launchId=43,
                   attemptId=62, cutoff=instant(case["target"]["cutoff"]).isoformat())
    reads = [(62, "complete", dict(total=3, returned=3, pages=[], pageSize=None), ["item:62", "item:75", "item:79"]),
             (75, "denied" if denied and not shared else "invalid", UNKNOWN, [])]
    facts = {"attempt_failed": (dict(status="FAILED"), ["item:62"], "bound_attempt")}
    if shared:
        reads.append((79, "invalid", UNKNOWN, []))
        event = None
    else:
        event, = source[LAST]["body"]["content"]
        refs = ["logs:79", "log:910"]
        reads.append((79, "complete", dict(total=21, returned=21, pages=[1, 2], pageSize=20), refs))
        values = dict(assertionId="queue-7", expected="DONE", actual="QUEUED")
        facts["status_mismatch"] = (values, ["item:62", "item:79", *refs], "bound_assertion")
    if denied:
        stop, advice = "denied", GAPS["denied"][1]
        gaps = ["denied", "invalid", "conflict"] if shared else ["denied"]
    elif shared:
        stop = "conflict"
        gaps, advice = GAPS["conflict"]
    else:
        stop, gaps, advice = "invalid", ["invalid_time", "invalid"], "Resolve the recorded evidence gap before retrying."
    plan = Obligations(request, items, reads, facts, stop, gaps, advice, event)
    verify_attempt(result, plan)
    verify_strength(result, plan)
    verify_coverage(result, plan)
    verify_scope(result, plan, case)
    verify_citations(result, plan)
    verify_logical_budget(result, plan, False)
    verify_stop(result, plan)
    same(result["report"], dict(attemptId=62, cutoff=request["cutoff"], facts=list(facts), hypotheses=[],
                                limitations=gaps, stopReason=stop, nextCheck=advice), "published report")


def verify_checkpoint(sql: dict, writer: int, step: int) -> None:
    job = sql["job"]
    expect_fields(sql["checkpoint"]["metadata"],
                  dict(job=job["job"], generation=writer, revision=1, version="recovery-1", step=step,
                       policy=digest(job["spec"]), snapshot=job["snapshot"]), "checkpoint binding")
    check(job["checkpoint_id"] and job["checkpoint_hash"] and job["thread_id"] == f"{job['job']}:1:{writer}",
          "checkpoint identity")


def verify_interruption(plan: dict, case: dict, observed: dict, prefix: int, paid: int) -> None:
    prior, sql = observed["before"], observed["sql"]
    first, last = prior["job"], sql["job"]
    verify_pin(last, first)
    same(first["admitted_at"], last["admitted_at"], "admission reset")
    expect_fields(first, dict(state="running", generation=1, used=prefix), "interrupted owner")
    same([prior["history"], prior["reports"], prior["views"]], [[], [], []], "premature publication")
    same(prior["actions"], sql["actions"][:paid], "rewritten logical charges")
    same(prior["attempts"], sql["attempts"][:prefix], "rewritten physical charges")
    barrier, = observed["barriers"]
    expect_fields(barrier, owner(first) | dict(pid=observed["pids"][first["execution"]]), "interrupted worker")
    versions = prior["checkpoint"]["versions"]
    proof = observed["injection"]
    if plan["checkpoint"] == "publish":
        verify_checkpoint(prior, 1, 11)
        check(barrier["event"] == "before_commit" and "report" in versions and proof is None, "before commit")
        return
    verify_checkpoint(prior, 1, 6)
    expect_fields(barrier, dict(event="checkpoint", checkpoint_id=first["checkpoint_id"], remaining=24-prefix,
                                operation="review2", target=75, node="review_findings", successor="choose_check"),
                  "after A")
    check("branch:to:choose_check" in versions and "report" not in versions, "resume edge")
    owners = [[r["id"], 75] for r in case["responses"][FIRST]["body"]["content"]]
    change = plan["change"]
    remaining = owners if change == "intact" else [[7441, 75]]
    expect_fields(proof, dict(channel="reader_state", mutation=change, before=owners, after=remaining,
                              prior_version=versions["reader_state"]), "owner mutation")
    check(proof["hash"] and proof["version"], "missing checkpoint proof")
    same([proof["hash"] == first["checkpoint_hash"], proof["version"] == proof["prior_version"]],
         [change != "drop_owner", change == "intact"], "digest or version change")


def verify_reads(case: dict, observed: dict, schedule: list[tuple], prefix: int, paid: int, count: int) -> None:
    sql = observed["sql"]
    job = sql["job"]
    first = (observed["before"] or sql)["job"]
    actions = [("items", 62), ("logs", 75), ("logs", 79)]
    expected = [owner(first if i <= paid else job) | dict(step=i, operation=op, target=item)
                for i, (op, item) in enumerate(actions[:count], 1)]
    same(sql["actions"], expected, "logical charges")
    same(job["used"], len(schedule), "physical charges")
    saved = instant(job["admitted_at"])
    events = arrivals(observed["journal"])
    for i, (attempt, event, route) in enumerate(zip(sql["attempts"], events, schedule, strict=True), 1):
        path, operation, target, page = route
        actor = first if i <= prefix else job
        response = case["responses"][path]
        expected = owner(actor) | dict(seq=i, path=path)
        same(event, expected | dict(pid=observed["pids"][actor["execution"]], status=response["status"]),
             "origin GET")
        outcome = {200: "ok", 403: "denied"}[response["status"]]
        if path == DENIED_PAGE:
            retained = {"status": 403}
        elif path == FIRST:  # The A pages have only plain text. None of it may enter storage.
            body = response["body"]
            retained = dict(page=body["page"], content=[{k: row[k] for k in ("id", "itemId", "time")}
                                                       for row in body["content"]])
        else:
            retained = expected_cache(operation, response)
        checksum = digest([job["job"], 1, i, job["snapshot"], path, outcome, retained])
        expect_fields(attempt, expected | dict(operation=operation, target=target, page=page, outcome=outcome,
                                               response=retained, checksum=checksum), "charged response")
        reserved, completed = instant(attempt["reserved_at"]), instant(attempt["saved_at"])
        check(saved <= reserved <= completed <= instant(job["deadline"]), "SQL settlement order")
        saved = completed


def audit(plan: dict, case: dict, observed: dict) -> None:
    """A stale digest must fail. Missing ownership may halt or recover the conflict."""
    sql, prior = observed["sql"], observed["before"]
    job = sql["job"]
    reply, = observed["replies"]
    refused = reply["status"] == "incompatible"
    change, phase = plan["change"], plan["checkpoint"]
    check(change == "drop_owner" or refused == (change == "stale_digest"), "wrong recovery disposition")
    resumed = phase != "none"
    spec = dict(target=case["target"], actions=3, reads=3, seconds=120, http_limit=24,
                instance="simulated-rp", policy="rp-reader-1")
    expect_fields(job, dict(revision=1, parent=None, actor=case["target"]["reader"], spec=spec,
                            snapshot=snapshot(case), version="recovery-1", generation=2 if resumed else 1,
                            state="running" if refused else "committed"), "job scope or generation")
    check(instant(job["deadline"])-instant(job["admitted_at"]) == timedelta(seconds=120), "budget")
    expected = [job["execution"]] + ([prior["job"]["execution"]] if resumed else [])
    pids = observed["pids"]
    same(sorted(pids), sorted(expected), "worker population")
    check(len(set(pids.values())) == len(expected) and all(type(p) is int and p > 0 for p in pids.values()),
          "worker processes")
    expect_fields(reply, owner(job) | dict(pid=pids[job["execution"]]), "worker reply")
    same(observed["exits"], [-9, 0] if resumed else [0], "interruption")

    business = READS.copy()
    if DENIED_PAGE in case["responses"]:
        business.insert(-2, (DENIED_PAGE, "logs", 75, 2))
    schedule = [leg for read in business for leg in (MEMBER, read)] + [MEMBER]
    prefix = paid = 0
    if resumed:
        prefix, paid = (len(schedule), 3) if phase == "publish" else (len(schedule)-5, 2)
        verify_interruption(plan, case, observed, prefix, paid)
        if refused:
            schedule = schedule[:prefix] + [MEMBER]
        else:
            schedule.insert(prefix, MEMBER)
            if phase == "publish":
                schedule.append(MEMBER)
    else:
        same([prior, observed["injection"], observed["barriers"]], [None, None, []], "unexpected interruption")
    verify_reads(case, observed, schedule, prefix, paid, 2 if refused else 3)
    same(sql["views"], [], "unexpected view")
    if refused:
        check_publication(sql, [reply], False)
        verify_checkpoint(sql, 1, 6)
        same(job["checkpoint_hash"], observed["injection"]["hash"], "refused checkpoint")
        return
    verify_commit(observed)
    verify_checkpoint(sql, job["generation"], 11)
    verify_findings(case, reply["result"])
