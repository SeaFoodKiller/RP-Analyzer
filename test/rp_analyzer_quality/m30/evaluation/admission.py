"""Public wire and admission tests. Project grants are changed only in disposable test config."""

from urllib.parse import urlencode

from .contract import check_schema, require
from .harness import A, B, BASE, CI, DASH, REVISE, TARGET, Lab, race, wait_for, write
from .reconcile import check_projection

PEER = TARGET | {"failed_item_id": 89732}


def object_reads(lab: Lab, job: str, project, expected):
    path = f"{BASE}/{job}"
    return [response["code"] for response in (
        lab.call(path, project=project, expected=expected),
        lab.call(path + "/revisions", project=project, expected=expected),
        lab.report(job, project=project, expected=expected),
        lab.revise(job, project=project, expected=expected),
    )]


def contract(lab: Lab) -> None:
    check_schema(lab.schema)
    reply = lab.example("ci", key="leave")
    queued = lab.snapshot()
    require(reply["http"] == 202 and reply["body"]["status"] == "QUEUED", "admission receipt")
    require(len(queued["jobs"]) == len(queued["requests"]) == 1 and not queued["source"], "durable enqueue")
    job = reply["body"]["investigation_id"]
    lab.restart()
    require(lab.call(f"{BASE}/{job}", project=A) == reply["body"], "read after restart")


def malformed(lab: Lab) -> None:
    object_reads(lab, "unknown", None, 422)
    lab.submit(key=None, expected=422)
    lab.revise("absent", key=None, expected=422)
    for invalid in (0, -1, True, False, None, 1.0, "1", 2**63):
        for field in ("launch_id", "failed_item_id"):
            lab.submit(target=TARGET | {field: invalid}, expected=422)
    for field in ("reader", "url", "budget"):
        lab.submit(target=TARGET | {field: "private-canary"}, expected=422)
    lab.submit(target=b'{"project":"clearing-lab","launch_id":1,"launch_id":2,"failed_item_id":3}', expected=422)
    lab.submit(extra=[("Idempotency-Key", "other")], expected=422)
    lab.call(BASE + "?" + urlencode(TARGET) + "&launch_id=9", expected=422)
    lab.call(BASE + "/absent?revision=0", project=A, expected=422)
    lab.call(BASE + "/absent/revisions?limit=101", project=A, expected=422)
    saved = lab.snapshot()
    require(not any(saved[key] for key in ("jobs", "requests", "source", "investigations")), "no mutation")


def callers(lab: Lab) -> None:
    for actor in (None, "unknown"):
        lab.submit(caller=actor, expected=401)
    job = lab.submit()["investigation_id"]
    for route in (lab.report, lab.revise):
        route(job, caller=CI, extra=[("X-Requested-By", "dashboard-demo")], expected=403)
    settings = lab.config()
    settings["callers"][0]["enabled"] = False
    write(lab.path, settings)
    lab.submit(expected=(401, 403))
    lab.submit("another", expected=(401, 403))
    saved = lab.snapshot()
    require(len(saved["jobs"]) == len(saved["requests"]) == 1 and not saved["source"], "caller boundary")


def sharing(lab: Lab) -> None:
    first = lab.submit()["investigation_id"]
    second = lab.submit(target=TARGET | {"project": B}, caller=DASH)["investigation_id"]
    require(first != second, "distinct investigations")
    lab.submit(caller=DASH, expected=200)
    lab.worker()
    finished = lab.settle()
    lab.restart()
    for project, job in ((A, first), (B, second)):
        require(lab.call(BASE + "/" + job, project=project)["status"] == "COMPLETED", "scoped terminal")
        seen = lab.report(job, project=project)
        saved = next(row for row in finished["reports"] if row["job"] == job)
        check_projection(seen, saved, next(row for row in finished["jobs"] if row["job"] == job))
        require(seen["project"] == project, "visible project")
    require(len(finished["requests"]) == 3 and len(finished["reports"]) == 2, "project scope")
    before = lab.snapshot()
    require(object_reads(lab, second, A, 404) == object_reads(lab, "unknown", A, 404), "masked ID")
    after = lab.snapshot()
    require(all(before[k] == after[k] for k in before if k != "audit"), "no ID-route side effects")
    write(lab.grants, {A: ["lookup", "report"]})
    require(lab.example("dashboard") == lab.report(first), "authorized backend")
    count = len(lab.snapshot()["audit"])
    write(lab.grants, {})
    lab.example("dashboard", denied=True)
    require(len(lab.snapshot()["audit"]) == count, "backend stopped before Analyzer")
    settings = lab.config()
    del settings["callers"][1]["grants"][A]
    write(lab.path, settings)
    object_reads(lab, first, A, 403)


def concurrent(lab: Lab) -> None:
    replies = race(*([lambda: lab.submit(expected=(200, 202))] * 8))
    require(sorted(r[0] for r in replies) == [200] * 7 + [202], "one admitted")
    require(len({r[1]["investigation_id"] for r in replies}) == 1, "same target")
    initial = lab.snapshot()
    require(len(initial["jobs"]) == len(initial["requests"]) == 1 and initial["jobs"][0]["used"] == 0,
            "one initial budget")
    lab.submit(key="lost", target=PEER, discard=True)
    wait_for(lambda: len(lab.sql("SELECT 1 FROM requests")) == 2)
    require(lab.submit(key="lost", target=PEER, expected=200)["revision"] == 1, "replay lost response")
    require(len(lab.snapshot()["jobs"]) == 2, "no duplicate")


def deduplicate(lab: Lab) -> None:
    replies = race(*(lambda caller=c: lab.submit(caller=caller, expected=(200, 202)) for c in (CI, DASH)))
    require(sorted(r[0] for r in replies) == [200, 202], "cross-service convergence")
    require(lab.submit(target=PEER, expected=409)["code"] == "IDEMPOTENCY_CONFLICT", "key conflict")
    replay = lab.submit("new-key", expected=200)
    require(all(r[1] == replay for r in replies), "same current status")
    saved = lab.snapshot()
    require(len(saved["requests"]) == 3 and len(saved["jobs"]) == 1, "three successful mappings")


def capacity(lab: Lab) -> None:
    replies = race(*(lambda i=i, t=t: lab.submit(str(i), target=t, expected=(202, 429))
                     for i, t in enumerate((TARGET, PEER))))
    require(sorted(r[0] for r in replies) == [202, 429], "one capacity slot")
    winner = 0 if replies[0][0] == 202 else 1
    accepted, refused = (TARGET, PEER) if not winner else (PEER, TARGET)
    status = lab.submit(str(winner), target=accepted, expected=200)
    require(lab.call(BASE + "?" + urlencode(accepted))["items"] == [status], "lookup while full")
    require(len(lab.snapshot()["requests"]) == 1, "no orphan mapping")
    lab.worker()
    lab.settle()
    lab.submit(str(1 - winner), target=refused)


def history(lab: Lab) -> None:
    job = lab.submit()["investigation_id"]
    require(lab.revise(job, expected=409)["code"] == "PARENT_CONFLICT", "active parent")
    lab.worker()
    lab.settle()
    old = lab.report(job)
    winners = race(*(lambda i=i: lab.revise(job, str(i), expected=(202, 409)) for i in range(2)))
    require(sorted(r[0] for r in winners) == [202, 409], "one explicit child")
    key = "0" if winners[0][0] == 202 else "1"
    child = lab.revise(job, key, expected=200)
    require(child["revision"] == 2 and child["status"] == "QUEUED", "original mapping before parent check")
    require(lab.revise(job, "stale", expected=409)["code"] == "PARENT_CONFLICT", "stale parent")
    for reason in ("REPORT_PENDING", "NO_REPORT"):
        require(lab.report(job) == old, "preserve earlier report")
        require(lab.submit(expected=200)["revision"] == 1, "old key")
        require(lab.call(BASE + "?" + urlencode(TARGET))["items"][0]["revision"] == 2, "latest lookup")
        require(lab.report(job, 2, expected=409)["code"] == reason, reason)
        if reason == "REPORT_PENDING":
            lab.choose("changed_uuid")
            lab.worker()
            saved = lab.settle()
            require(saved["jobs"][1]["reason"] == "SOURCE_CHANGED", "fixed UUID across revisions")
            lab.choose()
    path = f"{BASE}/{job}/revisions?limit=1&after="
    pages = [lab.call(path + str(i), project=A) for i in range(2)]
    require([p["next_after"] for p in pages] == [1, None]
            and [p["items"][0]["revision"] for p in pages] == [1, 2], "exclusive pages")
    require(len(saved["jobs"]) == 2 and len(saved["requests"]) == 2 and len(saved["reports"]) == 1,
            "single new budget")
