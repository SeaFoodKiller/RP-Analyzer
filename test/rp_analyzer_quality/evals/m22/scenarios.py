"""Execute the admitted M2.2 scripts in real processes. The observer never executes a graph."""

from dataclasses import dataclass, field
import json
from pathlib import Path
import signal
from time import time_ns
from uuid import uuid4

from ..m22_process import await_pause, connect, finish, halt, launch, resume
from .audit import observe, reconcile, server_journal, verify_pin, watch_publications
from .grades import check, same

# Each barrier names a precise commit boundary and its expected physical prefix.
BARRIERS = {
    "admitted": ("admitted", "", 0),
    "reserved": ("reserved", "/launch/", 2),
    "launch_sent": ("sent", "/launch/", 2),
    "items_ledger": ("saved", "/item/79", 12),
    "items_checkpoint": ("checkpoint", "items", 12),
    "a_checkpoint": ("checkpoint", "logs:75", 14),
    "b_checkpoint": ("checkpoint", "logs:79", 18),
    "page1": ("saved", "item=79&page.page=1", 16),
    "before_commit": ("before_commit", "", 19),
    "before_ack": ("committed", "", 19),
}
IDENTITY = {"S6-read": (9, "403"), "S6-publish": (10, "403")}
CORRUPT = {"S6-wrong_job", "S6-wrong_revision", "S6-missing_version", "S3-lost_ref"}


def corrupt_checkpoint(db, key: str, sql: dict) -> None:
    """Only touch this trial's checkpoint in the dedicated disposable database."""
    job = sql["job"]
    args = (job["thread_id"], job["checkpoint_id"])
    if key == "S3-lost_ref":
        import ormsgpack

        version = sql["checkpoint"]["versions"]["steps"]
        ref = (job["thread_id"], version)
        blob = db.execute("""
            SELECT blob FROM analyzer.checkpoint_blobs
            WHERE thread_id=%s AND channel='steps' AND version=%s
        """, ref).fetchone()
        steps = ormsgpack.unpackb(blob["blob"])
        check(steps[-1]["refs"].pop() == "log:910", "required lost citation")
        updated = db.execute("""
            UPDATE analyzer.checkpoint_blobs SET blob=%s
            WHERE thread_id=%s AND channel='steps' AND version=%s
        """, (ormsgpack.packb(steps), *ref))
    else:
        metadata = sql["checkpoint"]["metadata"].copy()
        if key == "S6-wrong_job":
            metadata["job"] = uuid4().hex
        elif key == "S6-wrong_revision":
            metadata["revision"] += 1
        else:
            del metadata["version"]
        updated = db.execute("""
            UPDATE analyzer.checkpoints SET metadata=%s::jsonb WHERE thread_id=%s AND checkpoint_id=%s
        """, (json.dumps(metadata), *args))
    check(updated.rowcount == 1, "fault injection")


@dataclass
class Trial:
    db: object
    probe: str
    folder: Path
    source: dict
    limit: int
    observer: str
    request_key: str = field(default_factory=lambda: uuid4().hex)
    children: list = field(default_factory=list)
    replies: list = field(default_factory=list)
    views: list = field(default_factory=list)
    breaks: list = field(default_factory=list)

    def start(self, **options):
        child = launch(self.folder, self.request_key, options.pop("case", self.source),
                       limit=self.limit, observer=self.observer, **options)
        self.children.append(child)
        (self.folder / "started").touch()
        return child

    def paused(self, child) -> dict:
        event = await_pause(child)
        check(event["pid"] == child.pid and child.poll() is None, "live barrier")
        self.breaks.append(event)
        return event

    def kill(self, child) -> None:
        halt(child)
        check(child.returncode == -signal.SIGKILL, "worker did not die at barrier")

    def collect(self, child, status: str, *, view=False) -> dict:
        reply = finish(child)
        self.replies.append(reply)
        if view:
            self.views.append(reply)
        check(reply["status"] == status, f"expected {status}, got {reply['status']}")
        return reply

    def execute(self, status="committed", *, view=False, **options) -> dict:
        return self.collect(self.start(**options), status, view=view)

    def observe(self, revision=1) -> dict:
        rows = self.db.execute("SELECT job FROM analyzer.jobs WHERE request_key=%s AND revision=%s",
                               (self.request_key, revision)).fetchall()
        check(len(rows) == 1, "admission identity")
        return observe(self.db, rows[0]["job"], revision, self.probe)

    def crash(self, key: str, location: str) -> dict:
        pause, match, count = BARRIERS[location]
        child = self.start(pause=pause, match=match)
        event = self.paused(child)
        self.kill(child)
        prior = self.observe()
        job = prior["job"]
        check(event["job"] == job["job"] and event["generation"] == job["generation"], "barrier owner")
        count = {"S5-new_retry": 6, "S7-retry_failed": 10, "S7-retry_passed": 10, "S7-ambiguous": 6}.get(key, count)
        check(job["used"] == len(prior["attempts"]) == count, "incorrect crash boundary")
        check(len(prior["history"]) == len(prior["reports"]) == (location == "before_ack"), "torn publication")
        if location == "admitted":
            check(not job["thread_id"] and not prior["checkpoint"] and not prior["actions"], "early checkpoint")
        else:
            check(prior["checkpoint"], "no native checkpoint")
            if location in ("reserved", "launch_sent"):
                check(prior["attempts"][-1]["outcome"] == "unknown", "unresolved at kill")
            if location == "page1":
                response = prior["attempts"][-1]["response"]
                check(response["page"]["totalElements"] == 21 and len(response["content"]) == 20,
                      "page not persisted before kill")
            if location == "items_ledger" or location.endswith("_checkpoint"):
                after = "branch:to:review_findings" in prior["checkpoint"]["versions"]
                check(after == (location != "items_ledger"), "wrong side of checkpoint")
        return prior

    def race(self) -> None:
        # Both processes have committed admission and neither has claimed the revision.
        workers = [self.start(pause="admitted") for _ in range(2)]
        first, second = [self.paused(child) for child in workers]
        check(first["job"] == second["job"] and first["execution"] != second["execution"], "two admissions")
        for child in workers:
            resume(child)
        self.replies.extend(finish(child) for child in workers)
        same(sorted(r["status"] for r in self.replies), ["busy", "committed"], "competing owners")

    def takeover(self) -> dict:
        old = self.start(pause="saved", match="item=75&page.page=1")
        first = self.paused(old)
        prior = self.observe()
        check(prior["job"]["used"] == 14, "first child not saved")
        current = self.start(pause="saved", match="item=79&page.page=1", takeover=first["generation"])
        second = self.paused(current)
        held = self.observe()
        check(held["job"]["used"] == 17 and second["generation"] == first["generation"] + 1, "takeover")

        def prior_saves():
            return self.db.execute("SELECT count(*) AS n FROM analyzer.checkpoints WHERE thread_id=%s",
                                   (prior["job"]["thread_id"],)).fetchone()["n"]

        before = prior_saves()
        resume(old)
        self.collect(old, "stale")
        check(prior_saves() > before, "no late native checkpoint")
        check(self.observe() == held, "stale owner changed current progress")
        self.kill(current)
        self.execute(takeover=second["generation"])
        return held

    def parallel(self, peer, *, expire: bool) -> None:
        child = self.start(pause="admitted")
        other = peer.start(pause="claimed")
        first = self.paused(child)
        second = peer.paused(other)
        check(first["job"] != second["job"], "crossed parallel jobs")
        if expire:
            changed = self.db.execute("""
                UPDATE analyzer.jobs SET deadline=clock_timestamp()-interval '1 second'
                WHERE job=%s AND request_key=%s AND state='ready'
            """, (first["job"], self.request_key))
            check(changed.rowcount == 1, "deadline injection")
        resume(child)
        resume(other)
        self.collect(child, "expired" if expire else "committed")
        peer.collect(other, "committed")

    def grade(self, key: str, prior: dict | None = None, *, revision=1) -> dict:
        sql = self.observe(revision)
        if prior:
            verify_pin(sql["job"], prior["job"])
            for field in ("attempts", "actions", "reports", "history"):
                check(sql[field][:len(prior[field])] == prior[field], "rewritten " + field)
        journal = server_journal(self.folder)
        executions = list(dict.fromkeys(row["execution"] for row in self.breaks + self.replies))
        check(len(executions) == len(self.children) == len({p.pid for p in self.children}), "worker identity")
        check(all(a["execution"] in executions for a in sql["attempts"] + sql["actions"]), "foreign execution")
        receipt = dict(sql=sql, replies=self.replies, barriers=self.breaks, pids=[p.pid for p in self.children],
                       exits=[p.returncode for p in self.children], before=prior)
        (self.folder / "observations.json").write_text(json.dumps(receipt, default=str))
        job_candidates = {p.execution: p.pid for p in self.children}
        check(all(job_candidates.get(row["execution"]) == row["pid"] for row in journal), "source process")
        result = reconcile(key, self.source, self.limit, sql, journal, self.replies, self.views)
        return dict(**result, executions=executions)


def run_script(key: str, plan: dict, sources: dict, trial: Trial, other: Trial) -> dict:
    events = plan["events"]
    prior = None
    additional = {}
    if key == "S1-race":
        trial.race()
    elif key == "S1-takeover":
        prior = trial.takeover()
    elif key in ("S1-independent", "S7-isolated"):
        other.source = sources["peer"]
        trial.parallel(other, expire=key == "S7-isolated")
        additional["peer"] = other.grade("S7-complete")
    elif events[1].startswith("kill:"):
        prior = trial.crash(key, events[1].split(":")[1])
        generation = prior["job"]["generation"]
        options = dict(takeover=generation) if generation else {}
        if key in CORRUPT:
            corrupt_checkpoint(trial.db, key, prior)
            trial.execute("incompatible", **options)
        elif key == "S3-unversioned":
            trial.execute("incompatible", snapshot="", **options)
        elif key.startswith("S5-"):
            trial.execute("incompatible", case=sources[events[2].split(":")[1]], **options)
        elif key == "S6-resume":
            trial.execute("denied", fault=(1, "403"), **options)
        elif key == "S4-revoked":
            trial.execute("denied", view=True, fault=(1, "403"))
        elif key == "S4-after":
            trial.execute("returned", view=True)
        else:
            trial.execute(**options)
        check(trial.breaks[0]["execution"] != trial.replies[-1]["execution"], "reused worker")
    elif key in IDENTITY:
        trial.execute("denied", fault=IDENTITY[key])
    else:
        trial.execute()
        if len(events) > 2:
            prior = trial.observe()
        if key in ("S1-serial", "S7-exact"):
            trial.execute("returned", view=True)
        if key in ("S4-confirmed", "S7-exact", "S5-reanalyze"):
            if key == "S5-reanalyze":
                other.source = sources["same_total"]
                other.request_key = trial.request_key
                other.execute(operation="revise", revision=2)
                linked = other.observe(2)["job"]
                check(linked["parent"] == 1 and linked["job"] == prior["job"]["job"], "revision link")
                additional["reanalysis"] = other.grade("S7-complete", revision=2)
            trial.execute("returned", view=True, operation="view")
        if key == "S1-conflict":
            conflict = trial.execute("conflict", case=sources["peer"])
            check(not conflict.get("job"), "revealed conflicting job")
        if key == "S6-other_actor":
            denial = trial.execute("denied", operation="view", actor="peer")
            check(not denial.get("job"), "revealed another actor's job")
        if key in ("S6-fetch", "S6-unavailable", "S6-timeout"):
            status = {"S6-fetch": "denied", "S6-timeout": "timeout", "S6-unavailable": "unavailable"}[key]
            trial.execute(status, view=True, operation="view", fault=(1, events[2].split(":")[1]))
    return trial.grade(key, prior) | additional


def evaluate(key: str, directory: Path, bundle: dict, observer: str) -> dict:
    plan = bundle["scenarios"][key]
    folder = directory.resolve() / key
    folder.mkdir(mode=0o700, parents=True)
    with connect() as db, watch_publications(db) as probe:
        primary = Trial(db, probe, folder, bundle["sources"][plan["source"]], plan["http_limit"], observer)
        other = Trial(db, probe, folder / "other", {}, 24, observer)
        try:
            result = run_script(key, plan, bundle["sources"], primary, other)
            return dict(key=key, grade=1, grade_ns=time_ns(), status="PASS", **result)
        finally:
            for worker in primary.children + other.children:
                if worker.poll() is None:
                    halt(worker)
