"""Reconcile the simulated server's process journal with independently queried SQL records."""

from contextlib import contextmanager
from datetime import timedelta
import json
from pathlib import Path
from uuid import uuid4

from .grades import business_paths, check, digest, same, snapshot, verify_report


@contextmanager
def watch_publications(connection):
    """One disposable-database probe. A final row could conceal two successful writes."""
    target = connection.execute("""
        SELECT current_database() AS db, current_user AS role, current_schemas(false) AS schemas,
               pg_get_userbyid(relowner) AS owner FROM pg_class WHERE oid='analyzer.reports'::regclass
    """).fetchone()
    check(connection.info.host == "127.0.0.1" and target == dict(
        db="rp_analyzer_recovery", role="analyzer_recovery", schemas=["analyzer"], owner="analyzer_recovery"),
        "disposable database required")
    # The only interpolated identifier is constructed here. Never touch an existing probe.
    name = "eval_" + uuid4().hex
    with connection.transaction():
        connection.execute(f"""
            CREATE TABLE analyzer.{name} (job text, revision int, operation text, report_id text);
            CREATE FUNCTION analyzer.{name}() RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                INSERT INTO analyzer.{name} VALUES
                    (coalesce(NEW.job, OLD.job), coalesce(NEW.revision, OLD.revision), TG_OP,
                     coalesce(NEW.report_id, OLD.report_id));
                RETURN NULL;
            END $$;
            CREATE TRIGGER {name} AFTER INSERT OR UPDATE OR DELETE ON analyzer.reports
            FOR EACH ROW EXECUTE FUNCTION analyzer.{name}();
        """, prepare=False)
    try:
        yield name
    finally:
        connection.execute(f"""
            DROP TRIGGER {name} ON analyzer.reports;
            DROP FUNCTION analyzer.{name}();
            DROP TABLE analyzer.{name};
        """, prepare=False)


def observe(connection, job: str, revision: int, probe: str) -> dict:
    material = {}
    with connection.transaction():
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        for table, order in (("jobs", "job"), ("actions", "step"), ("attempts", "seq"),
                             ("views", "execution"), ("reports", "report_id"), (probe, "report_id")):
            rows = connection.execute(
                f"SELECT * FROM analyzer.{table} WHERE job=%s AND revision=%s ORDER BY {order}",
                (job, revision)).fetchall()
            material[table if table != probe else "history"] = rows
        material["job"], = material.pop("jobs")
        link = material["job"]
        record = connection.execute("""
            SELECT checkpoint->'channel_versions' AS versions, metadata
            FROM analyzer.checkpoints WHERE thread_id=%s AND checkpoint_id=%s
        """, (link["thread_id"], link["checkpoint_id"])).fetchone()
        material["checkpoint"] = record
    return material


def server_journal(folder: Path) -> list[dict]:
    return [json.loads(line) for file in sorted(folder.glob("*.jsonl")) if not file.name.endswith(".events.jsonl")
            for line in file.read_text().splitlines()]


def check_publication(sql: dict, replies: list[dict], expected: bool) -> None:
    job = sql["job"]
    records = sql["reports"]
    check(len(records) == int(expected), "visible commit count")
    check((job["state"] == "committed") == expected, "completion status")
    history = [dict(job=job["job"], revision=job["revision"], operation="INSERT",
                    report_id=r["report_id"]) for r in records]
    same(sql["history"], history, "publication history")
    if expected:
        report, = records
        for field in ("job", "revision", "generation", "execution"):
            same(report[field], job[field], "publication owner")
    for reply in replies:
        if reply["status"] in ("committed", "returned"):
            check(expected, "unauthorized publication")
            for field in ("job", "revision", "report_id", "result"):
                same(reply[field], records[0][field], "wrong report identity or contents")
        else:
            check(reply.keys() <= {"status", "job", "revision", "execution", "generation", "pid"},
                  "disclosure after rejection")


def check_views(views: list[dict], journal: list[dict], replies: list[dict]) -> None:
    codes = {"returned": 200, "denied": 403, "unavailable": 503, "timeout": None}
    expected = {r["execution"]: codes[r["status"]] for r in replies}
    check(len(expected) == len(replies) == len(views) == len(journal), "missing view authorization")
    same(sorted(v["execution"] for v in views), sorted(expected), "view accounting")
    same({v["execution"]: v["outcome"] for v in views},
         {r["execution"]: "ok" if r["status"] == "returned" else r["status"] for r in replies}, "view outcome")
    same(sorted((r["execution"], r["path"], r["status"]) for r in journal),
         sorted((e, "/api/users", status) for e, status in expected.items()), "view authorization")


def verify_pin(job: dict, original: dict) -> None:
    for field in ("job", "revision", "parent", "actor", "request_key", "spec", "deadline", "snapshot", "version"):
        check(job[field] == original[field], "admission or deadline changed")


def check_charges(attempts: list[dict], journal: list[dict], *, limit: int, sent: bool, reserved: bool) -> dict:
    """Each unknown occupies one slot, including a crash between reservation and send."""
    check(len(attempts) <= limit, "physical budget")
    same([a["seq"] for a in attempts], list(range(1, len(attempts) + 1)), "attempt sequence")
    missing = [a["seq"] for a in attempts if a["outcome"] == "unknown"]
    same(missing, [2] if reserved or sent else [], "unknown occupancy")
    observed = sorted(journal, key=lambda r: r["seq"])
    billed = [a for a in attempts if not (reserved and a["seq"] == 2)]
    check(len(billed) == len(observed), "billed sends")
    failures = 0
    for attempt, event in zip(billed, observed):
        for field in ("job", "revision", "generation", "execution", "seq", "path"):
            same(attempt[field], event[field], "source to SQL mapping")
        if event["path"] != "/api/users":
            previous = attempts[attempt["seq"] - 2]
            check(attempt["seq"] > 1 and previous["path"] == "/api/users" and previous["outcome"] == "ok"
                  and previous["execution"] == event["execution"], "missing read authorization")
        if attempt["outcome"] != "unknown":
            wanted = {200: "ok", None: "timeout", 403: "denied", 503: "unavailable", 404: "not_found"}
            same(attempt["outcome"], wanted[event["status"]], "transport outcome")
            failures += event["status"] != 200
    check(all(a["response"] is None for a in attempts if a["outcome"] == "unknown"), "invented response")
    return dict(attempts=len(attempts), remaining=limit-len(attempts), unknown=len(missing), failed=failures,
                known=len(attempts)-len(missing)-failures)


STOPS = {
    "S3-shared": "conflict", "S6-denied_stale": "denied", "S7-short": "budget_exhausted",
    "S7-page2_timeout": "timeout", "S7-resume_timeout": "timeout", "S7-page2_missing": "partial",
    "S7-ambiguous": "invalid_binding",
}
BLOCKS = {
    "S3-unversioned", "S3-lost_ref", "S5-late_log", "S5-same_total", "S5-reopened", "S5-new_retry",
    "S6-resume", "S6-read", "S6-publish", "S6-missing_version", "S6-wrong_job", "S6-wrong_revision",
    "S7-isolated",
}
PREFIXES = {
    "S3-unversioned": 8, "S3-shared": 8, "S5-late_log": 8, "S5-same_total": 8, "S5-reopened": 8,
    "S5-new_retry": 3, "S6-resume": 8, "S6-read": 8, "S6-missing_version": 6, "S6-wrong_job": 6,
    "S6-wrong_revision": 6, "S7-short": 8, "S7-isolated": 0,
}


# Extra physical costs are fixed per boundary. The two unknowns each retain their original pair
# plus the restart check. A cache hit is never another physical send.
EXTRA_COST = {
    "S1-takeover": 2, "S3-reserved": 3, "S3-unknown": 3, "S3-ledger": 1, "S3-checkpoint": 1,
    "S3-page1": 1, "S3-distinct": 1, "S3-shared": 1, "S4-before": 2, "S6-denied_stale": 1,
    "S7-resume_timeout": 1, "S7-page2_missing": 1, "S7-ambiguous": 1, "S7-retry_failed": 1,
    "S7-retry_passed": 1,
}
FINAL_ACCESS = {"S3-lost_ref", "S6-resume", "S6-read", "S6-publish",
                "S6-missing_version", "S6-wrong_job", "S6-wrong_revision"}


def verify_progress(key: str, case: dict, limit: int, sql: dict) -> None:
    job = sql["job"]
    same(job["spec"], dict(target=case["target"], actions=3, reads=3, seconds=120, http_limit=limit,
                           instance="simulated-rp", policy="rp-reader-1"), "pinned budget or scope")
    check(job["version"] == "recovery-1" and job["used"] == len(sql["attempts"]), "physical counter")
    if key != "S7-isolated":
        check(job["deadline"] - job["admitted_at"] == timedelta(seconds=120), "deadline")
    actions = sql["actions"]
    count = {"S5-new_retry": 1, "S6-missing_version": 1, "S6-wrong_job": 1, "S6-wrong_revision": 1,
             "S7-ambiguous": 1, "S7-isolated": 0, "S7-retry_passed": 2, "S7-retry_failed": 2}.get(key, 3)
    same([a["step"] for a in actions], list(range(1, count+1)), "logical counter")
    for action in actions:
        check((action["generation"], action["execution"]) in
              {(a["generation"], a["execution"]) for a in sql["attempts"]}, "logical owner")
    if key not in BLOCKS:
        metadata = sql["checkpoint"]["metadata"]
        for field in ("job", "revision", "version", "snapshot"):
            same(metadata[field], job[field], "native checkpoint binding")
        writer = job["generation"]
        check(metadata["generation"] == writer and job["thread_id"] == f"{job['job']}:{job['revision']}:{writer}",
              "native checkpoint generation")
        check(metadata["policy"] == digest(job["spec"]), "native checkpoint policy")
    owners = {}
    for attempt in sql["attempts"]:
        generation = attempt["generation"]
        check(1 <= generation <= job["generation"]
              and owners.setdefault(generation, attempt["execution"]) == attempt["execution"], "generation owner")
        check(job["admitted_at"] <= attempt["reserved_at"] < job["deadline"], "reservation time")
        if attempt["outcome"] == "unknown":
            check(attempt["saved_at"] is None, "unresolved result")
            continue
        check(attempt["reserved_at"] <= attempt["saved_at"] <= job["deadline"], "completion time")
        saved = attempt["response"]
        if attempt["path"] == "/api/users":
            check(attempt["operation"] == "identity", "identity operation")
            check(saved is None, "stored identity payload")
        elif attempt["outcome"] == "ok":
            body = case["responses"][attempt["path"]]["body"]
            if "page" in body:
                same(saved["page"], body["page"], "persistent page coverage")
                same([r["id"] for r in saved["content"]], [r["id"] for r in body["content"]], "page identity")
                if "/log?" in attempt["path"]:
                    check(attempt["operation"] == "logs" and attempt["page"] == saved["page"]["number"],
                          "log page identity")
                    for raw, retained in zip(body["content"], saved["content"]):
                        check(raw["itemId"] == attempt["target"] == retained["itemId"]
                              and raw["time"] == retained["time"] and "message" not in retained, "log projection")
                        assertion = json.loads(raw["message"])["assertion"] if raw["message"].startswith("{") else None
                        same(retained.get("assertion"), assertion, "durable assertion")
            else:
                check(saved["id"] == body["id"] == attempt["target"], "persistent target")
        else:
            check(saved in (None, {"status": 403}), "stale failure body")


def reconcile(key: str, case: dict, limit: int, sql: dict, journal: list[dict],
              replies: list[dict], viewers: list[dict]) -> dict:
    """Report per revision. Reanalysis and parallel peers each require their own full reconciliation."""
    job = sql["job"]
    published = key not in BLOCKS
    check(job["snapshot"] == snapshot(case) and job["actor"] == case["target"]["reader"], "pinned source")
    verify_progress(key, case, limit, sql)
    check_publication(sql, replies, published)
    check(all(r["job"] == job["job"] and r["revision"] == job["revision"] for r in journal), "crossed source")
    check_views(sql["views"], [r for r in journal if not r["seq"]], viewers)
    sent = sorted([r for r in journal if r["seq"]], key=lambda r: r["seq"])
    business = [r for r in sent if r["path"] != "/api/users"]
    expected = business_paths(case)[:PREFIXES.get(key)]
    if key == "S3-unknown":
        expected = expected[:1] + expected
    same([r["path"] for r in business], expected, "business reads")
    for event in business:
        same(event["status"], case["responses"][event["path"]]["status"], "delivered response")
    attempts = sql["attempts"]
    balance = check_charges(attempts, sent, limit=limit, sent=key == "S3-unknown", reserved=key == "S3-reserved")
    count = len(business) - int(key == "S3-unknown")
    expected = 2 * count + int(published or key in FINAL_ACCESS) + EXTRA_COST.get(key, 0)
    check(len(attempts) == expected, "identity overhead")
    if key in ("S6-resume", "S6-read", "S6-publish"):
        check(attempts[-1]["path"] == "/api/users" and attempts[-1]["outcome"] == "denied", "revocation point")
    summary = dict(job=job["job"], revision=job["revision"], facts=[], stop=replies[-1]["status"],
                   business=len(business), identity=len(sent)-len(business), views=len(viewers),
                   commits=len(sql["history"]), digest="", reads=len(sql["actions"]), **balance)
    if published:
        result = sql["reports"][0]["result"]
        check(result["request"]["investigationId"] == "{}-{}".format(job["job"], job["revision"]),
              "wrong investigation")
        report = result["report"]
        check(attempts[-1]["path"] == "/api/users" and attempts[-1]["outcome"] == "ok"
              and attempts[-1]["execution"] == job["execution"], "publication without fresh access")
        same([[s["step"], s["operation"], s["target"]] for s in sql["actions"]],
             [[s["step"], s["operation"], s["itemId"]] for s in result["steps"][:-1]], "logical ledger")
        parity = verify_report(result, case, STOPS.get(key, "complete"))
        summary.update(digest=parity, facts=report["facts"], stop=report["stopReason"])
    return summary
