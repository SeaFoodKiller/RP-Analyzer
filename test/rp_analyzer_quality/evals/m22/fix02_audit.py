"""Read-only cross-checks for FIX-02. Join supervisor, independent source, SQL and reply."""

from datetime import datetime, timedelta
from math import isfinite

from .audit import check_charges, check_publication, verify_pin, verify_progress
from .fix01_grades import MEMBER
from .grades import business_paths, check, same, snapshot


def instant(value: datetime | str) -> datetime:
    return datetime.fromisoformat(value) if isinstance(value, str) else value


def timed_sql(sql: dict) -> dict:
    """Normalize only the times used by the original SQL audit when replaying JSON."""
    job = sql["job"]
    return sql | dict(
        job=job | {k: instant(job[k]) for k in ("admitted_at", "deadline")},
        attempts=[r | {k: instant(r[k]) for k in ("reserved_at", "saved_at") if r[k]} for r in sql["attempts"]],
    )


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
    events = sorted(observed["journal"], key=lambda r: r["seq"])
    same([e["path"] for e in events], paths, "omitted, repeated or unauthorized GET")
    for i, event in enumerate(events):
        owner = original if i < prefix else job
        same([event[k] for k in ("job", "revision", "generation", "execution")],
             [owner["job"], 1, owner["generation"], owner["execution"]], "wrong generation")
        same([event["pid"], event["status"]], [pids[owner["execution"]], case["responses"][paths[i]]["status"]],
             "wrong received response")
    check_charges(sql["attempts"], events, limit=24, sent=False, reserved=False)


def verify_budget(key: str, case: dict, observed: dict) -> None:
    sql, prior = observed["sql"], observed["before"]
    retry = key.startswith("retry_")
    # Both restart points preserve all prior debits. The fault changes evidence only.
    for field in ("attempts", "actions"):
        check(sql[field][:len(prior[field])] == prior[field], "rewritten debit")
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
    same([auth["path"], auth["execution"], auth["outcome"]], [MEMBER, job["execution"], "ok"],
         "publication authority")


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
        check(wire[0]["time_ns"] <= t["sampled_ns"] and 0 < wire[0]["timeout"] <= 30, "identity time")
        if short:
            same(t["timeout"], wire[1]["timeout"], "transport timeout")
            check(wire[1]["time_ns"] > t["sampled_ns"], "send before sampling")
            check(sample < min(t["request_cap"], t["reader_left"]), "masked database deadline")
            check(0 < t["timeout"] <= min(t["request_cap"], t["reader_left"], sample-elapsed), "stale timeout")
        else:
            check(t["timeout"] is None and (takeover or elapsed >= sample), "sent after expiry")

    def delivery():
        events = sorted(observed["journal"], key=lambda e: e["seq"])
        paths = [MEMBER, launch] if short else [MEMBER]
        same([r["path"] for r in events], paths, "dispatch journal")
        for event, attempt in zip(events, observed["sql"]["attempts"][:len(paths)], strict=True):
            same([event[k] for k in ("execution", "seq", "path", "job", "revision", "generation")],
                 [attempt[k] for k in ("execution", "seq", "path", "job", "revision", "generation")],
                 "launch source")
            check(event["status"] == 200 and observed["pids"][event["execution"]] == event["pid"], "delivery")

    def accounting():
        sql, prior = observed["sql"], observed["before"]
        job, old = sql["job"], prior["job"]
        auth, reserved = sql["attempts"]
        same([old["used"], job["used"], old["generation"], job["generation"]], [2, 2, 1, 1+int(takeover)],
             "dispatch occupation")
        check(job["snapshot"] == old["snapshot"] == snapshot(case) and job["spec"] == old["spec"],
              "dispatch scope")
        check(instant(old["deadline"]) - instant(old["admitted_at"]) == timedelta(seconds=120)
              and instant(job["deadline"]) <= instant(old["deadline"]), "deadline reset")
        same([auth["seq"], auth["path"], auth["outcome"], reserved["seq"], reserved["path"]],
             [1, MEMBER, "ok", 2, launch], "launch sequence")
        first, second = prior["attempts"]
        same([a["target"] for a in sql["actions"]], [62], "launch action")
        same(prior["actions"], sql["actions"], "rewritten launch action")
        check(first == auth and second["outcome"] == "unknown" and not second["saved_at"], "barrier")
        for k in ("job", "revision", "execution", "generation", "reserved_at", "target", "operation"):
            check(second[k] == reserved[k], "reassigned reservation")
        check(auth["execution"] == reserved["execution"] == old["execution"] and reserved["response"] is None,
              "invented reply")
        unresolved = short or takeover
        same([reserved["outcome"], reserved["saved_at"] is None],
             ["unknown" if unresolved else "not_sent", unresolved], "dispatch settlement")

    def terminal():
        same(observed["exits"], [-9] if short else [0, -9] if takeover else [0], "dispatch exits")
        same([r["status"] for r in observed["replies"]], [] if short else ["stale" if takeover else "expired"],
             "worker disposition")
        if takeover:
            sample, claimed = observed["barriers"]
            same([sample["event"], sample["generation"], claimed["event"], claimed["generation"]],
                 ["sampled", 1, "claimed", 2], "wrong takeover window")
            check(sample["time_ns"] < claimed["time_ns"] and
                  claimed["execution"] == observed["sql"]["job"]["execution"], "takeover order")
        check_publication(observed["sql"], observed["replies"], False)

    return dict(window=window, delivery=delivery, budget=accounting, publication=terminal)
