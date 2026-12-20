"""Read-only cross-checks for FIX-02. Join supervisor, independent source, SQL and reply."""

from datetime import datetime, timedelta
from math import isfinite
from urllib.parse import parse_qs, urlsplit

from .audit import check_charges, check_publication, verify_pin, verify_progress
from .fix01_grades import MEMBER
from .fix03_audit import expect_fields, expected_cache, owner
from .grades import business_paths, check, digest, same, snapshot


def instant(value: datetime | str) -> datetime:
    return datetime.fromisoformat(value) if isinstance(value, str) else value


def timed_sql(sql: dict) -> dict:
    """Normalize only the times used by the original SQL audit when replaying JSON."""
    job = sql["job"]
    return sql | dict(
        job=job | {k: instant(job[k]) for k in ("admitted_at", "deadline")},
        attempts=[r | {k: instant(r[k]) for k in ("reserved_at", "saved_at") if r[k]} for r in sql["attempts"]],
    )


def arrivals(journal: list[dict]) -> list[dict]:
    """Each worker has its own ordered origin file. File concatenation order is immaterial."""
    last = {}
    for event in journal:
        seq, worker = event["seq"], event["execution"]
        check(type(seq) is int and seq > last.get(worker, 0), "out-of-order GET")
        last[worker] = seq
    return sorted(journal, key=lambda event: event["seq"])


def verify_access(key: str, case: dict, observed: dict) -> None:
    sql, prior = observed["sql"], observed["before"]
    job, original = sql["job"], prior["job"]
    verify_pin(job, original)
    check(job["snapshot"] == snapshot(case) and job["actor"] == case["target"]["reader"], "wrong snapshot")
    same([original["generation"], job["generation"], observed["exits"]], [1, 2, [-9, 0]], "restart")
    check(not sql["views"] and not prior["history"] and not prior["reports"], "unexpected view or commit")
    barrier, = observed["barriers"]
    reply, = observed["replies"]
    pids = {r["execution"]: r["pid"] for r in (barrier, reply)}
    for record, owner in ((barrier, original), (reply, job)):
        for field in ("job", "revision", "generation"):
            same(record[field], owner[field], "worker assignment")
        check(type(record["pid"]) is int and record["pid"] > 0, "worker pid")
    same([barrier["execution"], reply["execution"]], [original["execution"], job["execution"]], "worker")
    check(len(set(pids.values())) == len(pids) == 2, "worker isolation")
    saved = observed["pids"]
    if isinstance(saved, dict):
        same(pids, saved, "executions")
    else:
        same(list(pids.values()), saved, "processes")

    paths = [leg for path in business_paths(case) for leg in (MEMBER, path)]
    if key.startswith("B1_"):
        prefix = 16
        check(barrier["event"] == "saved" and barrier["path"] == paths[prefix-1], "wrong page")
    elif key.startswith("review"):
        first = key.startswith("review1_")
        prefix = 12 if first else 14
        same([barrier[k] for k in ("event", "operation", "target")],
             ["checkpoint", "review1", 62] if first else ["checkpoint", "review2", 75], "post-review barrier")
        check("branch:to:choose_check" in prior["checkpoint"]["versions"], "wrong successor")
    else:
        paths.append(MEMBER)  # Pre-commit authorization was already paid under generation one.
        prefix = len(paths)
        check(barrier["event"] == "before_commit", "wrong pending commit")
    if not key.startswith("B1_"):
        injection = observed["injection"]
        changed = key.rsplit("_", 1)[1]
        channel = "decisions" if key.startswith("review") else "evidence"
        node, successor = ("review_findings", "choose_check") if channel == "decisions" else ("report", "publish")
        same([injection[k] for k in ("channel", "mutation", "node", "successor", "prior_version")],
             [channel, changed, node, successor, prior["checkpoint"]["versions"][channel]], "wrong fault")
        same([injection["hash"] == original["checkpoint_hash"], injection["version"] == injection["prior_version"]],
             [changed == "intact"] * 2, "mutation did not change both version and digest")
        if channel == "decisions":
            same(prior["checkpoint"]["metadata"]["step"], 3 if prefix == 12 else 6, "wrong review")
    paths.insert(prefix, MEMBER)
    paths.append(MEMBER)
    same([original["used"], len(prior["attempts"])], [prefix, prefix], "wrong restart boundary")
    events = arrivals(observed["journal"])
    same([e["path"] for e in events], paths, "omitted, repeated or unauthorized GET")
    for i, event in enumerate(events):
        owner = original if i < prefix else job
        same([event[k] for k in ("job", "revision", "generation", "execution")],
             [owner["job"], 1, owner["generation"], owner["execution"]], "wrong generation")
        same([event["pid"], event["status"]], [pids[owner["execution"]], case["responses"][paths[i]]["status"]],
             "wrong received response")
    check_charges(sql["attempts"], events, limit=24, sent=False, reserved=False)


def verify_saved_reads(case: dict, sql: dict) -> None:
    """Rebuild the target and permissible cache from each admitted route, including failed pages."""
    job = sql["job"]
    for record in sql["attempts"]:
        path = record["path"]
        route = urlsplit(path)
        query = parse_qs(route.query)
        source = case["responses"][path]
        if path == MEMBER:
            operation, target, page = "identity", None, None
        elif route.path.endswith("/log"):
            operation = "logs"
            target, page = int(query["filter.eq.item"][0]), int(query["page.page"][0])
        elif route.path.endswith("/item"):
            operation = "retries" if "filter.eq.hasRetries" in query else "children"
            target, page = int(query["filter.eq.launchId"][0]), int(query["page.page"][0])
        else:
            target, page = int(route.path.rsplit("/", 1)[1]), None
            operation = "launch" if "/launch/" in path else "suite" if source["body"]["type"] == "SUITE" else "item"
        response = expected_cache(operation, source)
        checksum = digest([job["job"], job["revision"], record["seq"], job["snapshot"],
                           path, record["outcome"], response])
        same([record[k] for k in ("operation", "target", "page", "response", "checksum")],
             [operation, target, page, response, checksum], "cached read provenance")


def verify_budget(key: str, case: dict, observed: dict) -> None:
    sql, prior = observed["sql"], observed["before"]
    retry = key.startswith("retry_")
    # Both restart points preserve all prior debits. The fault changes evidence only.
    for field in ("attempts", "actions"):
        same(sql[field][:len(prior[field])], prior[field], "rewritten debit")
    verify_saved_reads(case, sql)
    targets = [101, 101] if retry else [62, 75, 79]
    same([(a["step"], a["operation"], a["target"]) for a in sql["actions"]],
         [(i, "items" if i == 1 else "logs", owner) for i, owner in enumerate(targets, 1)], "actions")
    prior_count = 1 if key.startswith("review1_") else 2 if key.startswith("review2_") else len(targets)
    same(len(prior["actions"]), prior_count, "wrong historical action count")
    for index, action in enumerate(sql["actions"]):
        owner = prior["job"] if index < prior_count else sql["job"]
        for field in ("job", "revision", "execution", "generation"):
            same(action[field], owner[field], "action ownership")
    expected = 2 * len(business_paths(case)) + (2 if key.startswith(("review", "B1_")) else 3)
    same(sql["job"]["used"], expected, "physical cost")
    check(prior["job"]["admitted_at"] == sql["job"]["admitted_at"], "admission reset")
    verify_progress("S7-retry_passed" if retry else "S7-complete", case, 24, timed_sql(sql))


def verify_commit(observed: dict) -> None:
    sql = observed["sql"]
    job = sql["job"]
    reply, = observed["replies"]
    same([reply["status"], reply["execution"], reply["result"]["request"]["investigationId"]],
         ["committed", job["execution"], job["job"] + "-1"], "wrong returned result")
    check_publication(sql, [reply], True)
    auth = sql["attempts"][-1]
    report, = sql["reports"]
    same(reply["generation"], job["generation"], "stale publisher")
    for field in ("job", "revision", "execution", "generation"):
        same(auth[field], job[field], "publication authority")
    same([auth["seq"], auth["operation"], auth["path"], auth["outcome"]],
         [job["used"], "identity", MEMBER, "ok"], "final membership")
    # These instants are all SQL records on the same database clock.
    previous = instant(job["admitted_at"])
    for attempt in sql["attempts"]:
        saved = instant(attempt["saved_at"])
        check(previous <= instant(attempt["reserved_at"]) <= saved, "settlement order")
        previous = saved
    check(previous <= instant(report["committed_at"]) <= instant(job["deadline"]), "commit order")
    same(report["checksum"], digest([job["job"], job["revision"], job["spec"], job["snapshot"],
                                     report["report_id"], report["result"]]), "report checksum")


def dispatch_checks(key: str, case: dict, observed: dict) -> dict:
    """Check the sampled window separately from the debit, actual send and fenced writes."""
    short, takeover = key == "dispatch_short", key == "dispatch_takeover"
    launch = business_paths(case)[0]

    def window():
        t = observed["timing"]
        sample, elapsed = t["sample_left"], t["after_sample_s"]
        check(all(type(x) in (int, float) and isfinite(x) and x > 0 for x in
                  (sample, elapsed, t["request_cap"], t["reader_left"])), "missing timing")
        wire = t["wire"]
        same([r["seq"] for r in wire], [1, 2] if short else [1], "actual transport")
        check(all(type(n) is int and n > 0 for n in [t["sampled_ns"], *(r["time_ns"] for r in wire)]),
              "wire clock")
        check(wire[0]["time_ns"] <= t["sampled_ns"] and type(wire[0]["timeout"]) in (int, float)
              and 0 < wire[0]["timeout"] <= 30, "identity time")
        if short:
            same(t["timeout"], wire[1]["timeout"], "transport timeout")
            # Probe sample and transport entry are captured on the same worker host.
            delay = (wire[1]["time_ns"] - t["sampled_ns"]) / 1e9
            check(elapsed <= delay < sample, "outside dispatch window")
            check(sample < min(t["request_cap"], t["reader_left"]), "masked database deadline")
            check(type(t["timeout"]) in (int, float) and
                  0 < t["timeout"] <= min(t["request_cap"], t["reader_left"], sample-delay), "stale timeout")
        else:
            check(t["timeout"] is None and (takeover or elapsed >= sample), "sent after expiry")

    def delivery():
        events = arrivals(observed["journal"])
        paths = [MEMBER, launch] if short else [MEMBER]
        same([r["path"] for r in events], paths, "dispatch journal")
        for event, attempt in zip(events, observed["sql"]["attempts"][:len(paths)], strict=True):
            same([event[k] for k in ("execution", "seq", "path", "job", "revision", "generation")],
                 [attempt[k] for k in ("execution", "seq", "path", "job", "revision", "generation")],
                 "launch source")
            same([event["status"], event["pid"]], [200, observed["pids"][event["execution"]]], "delivery")

    def accounting():
        sql, prior = observed["sql"], observed["before"]
        job, old = sql["job"], prior["job"]
        auth, reserved = sql["attempts"]
        same([old["used"], job["used"], old["generation"], job["generation"]], [2, 2, 1, 1+int(takeover)],
             "dispatch occupation")
        spec = dict(target=case["target"], actions=3, reads=3, seconds=120, http_limit=24,
                    instance="simulated-rp", policy="rp-reader-1")
        expect_fields(old, dict(revision=1, state="running", spec=spec, actor=case["target"]["reader"],
                                snapshot=snapshot(case), version="recovery-1", parent=None), "dispatch scope")
        expect_fields(job, {k: v for k, v in old.items() if k not in ("generation", "execution", "deadline")},
                      "dispatch identity")
        check((old["execution"] != job["execution"]) == takeover, "unclaimed execution")
        actor = owner(old)
        same(sql["actions"], [actor | dict(step=1, operation="items", target=case["target"]["original"])], "launch action")
        same(prior["actions"], sql["actions"], "rewritten launch action")
        expect_fields(auth, actor | dict(seq=1, operation="identity", target=None, page=None, path=MEMBER,
                                        outcome="ok", response=None), "authority")
        expect_fields(reserved, actor | dict(seq=2, operation="launch", target=case["target"]["launch"], page=None, path=launch,
                                            response=None), "reservation")
        same(prior["attempts"], [auth, reserved | dict(outcome="unknown", saved_at=None, checksum=None)],
             "unsettled reservation")
        unresolved = short or takeover
        same([reserved["outcome"], reserved["saved_at"] is None],
             ["unknown" if unresolved else "not_sent", unresolved], "dispatch settlement")
        for row in (auth, reserved):
            checksum = digest([old["job"], 1, row["seq"], old["snapshot"], row["path"], row["outcome"], None])
            same(row["checksum"], None if row["outcome"] == "unknown" else checksum, "settlement checksum")

        # Compare only SQL instants. Only the expiry probe settles its reserved launch.
        admitted, deadline = instant(old["admitted_at"]), instant(job["deadline"])
        start = instant(reserved["reserved_at"])
        check(admitted.tzinfo and admitted + timedelta(seconds=120) == instant(old["deadline"])
              and deadline <= instant(old["deadline"]), "deadline reset")
        check(admitted <= instant(auth["reserved_at"]) <= instant(auth["saved_at"]) <= start < deadline,
              "reservation outside authorized window")
        check(observed["timing"]["sample_left"] <= (deadline - start).total_seconds(),
              "sample exceeds reserved SQL window")
        if not unresolved:
            check(deadline <= instant(reserved["saved_at"]), "expiry settled before SQL deadline")

    def terminal():
        sql, prior = observed["sql"], observed["before"]
        old, job, pids = prior["job"], sql["job"], observed["pids"]
        executions = {old["execution"], job["execution"]}
        check(set(pids) == executions and all(type(pid) is int and pid > 0 for pid in pids.values())
              and len(set(pids.values())) == len(executions), "dispatch workers")
        first = owner(old) | dict(pid=pids[old["execution"]])
        same(observed["exits"], [-9] if short else [0, -9] if takeover else [0], "dispatch exits")
        same(observed["replies"], [] if short else [first | dict(status="stale" if takeover else "expired")],
             "worker disposition")
        barriers, timing = observed["barriers"], observed["timing"]
        check(all(type(b["time_ns"]) is int for b in barriers), "barrier clock")
        if takeover:
            sample, claimed = barriers
            reading = {k: timing[k] for k in ("sampled_ns", "request_cap", "reader_left", "sample_left")}
            expect_fields(sample, first | reading | dict(event="sampled", seq=2), "sample owner")
            expect_fields(claimed, owner(job) | dict(pid=pids[job["execution"]], event="claimed", remaining=22),
                          "claim owner")
            check(timing["sampled_ns"] <= sample["time_ns"] < claimed["time_ns"], "takeover order")
        elif short:
            sent, = barriers
            expect_fields(sent, first | dict(event="sent", seq=2, path=launch, operation="launch",
                                             page=None, target=case["target"]["launch"], remaining=22), "send owner")
            check(timing["wire"][-1]["time_ns"] <= sent["time_ns"], "send before transport")
        else:
            same(barriers, [], "unexpected dispatch barrier")
        check_publication(prior, [], False)
        check_publication(observed["sql"], observed["replies"], False)

    return dict(window=window, delivery=delivery, budget=accounting, publication=terminal)
