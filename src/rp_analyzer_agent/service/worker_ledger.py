"""Durable execution generations for the service. The M2 replay store stays separate."""

from contextlib import contextmanager
from datetime import timedelta
from threading import RLock
from uuid import uuid4

from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.types.json import Jsonb

from rp_analyzer_agent.investigation import revalidate_progress
from rp_analyzer_agent.recovery.database import Stop, digest, ensure
from rp_analyzer_agent.recovery.ledger import Ledger
from rp_analyzer_agent.recovery.progress import Progress
from .storage import VERSION


def stop_job(db, row, reason: str) -> None:
    """Only a locked, active row can be retired."""
    state = "stopped"
    if reason == "DEADLINE_EXCEEDED":
        state = "expired"
    elif reason in ("UPSTREAM_ERROR", "INTERNAL_ERROR", "STORAGE_ERROR"):
        state = "failed"
    db.execute("""
        UPDATE jobs SET state=%s,reason=%s,lease_until=NULL WHERE job=%s AND revision=%s
    """, (state, reason, row["job"], row["revision"]))


def check_clock(db, row):
    """Check SQL time after locking. A regressing event must never buy a longer lease."""
    result = db.execute("""
        SELECT clock_timestamp() AS now, count(*) AS n, coalesce(max(seq),0) AS last,
               coalesce(min(seq),1) AS first, max(coalesce(saved_at,reserved_at)) AS latest,
               bool_or(reserved_at < previous OR reserved_at > saved_at) AS reversed
        FROM (
            SELECT seq,reserved_at,saved_at,
                   lag(coalesce(saved_at,reserved_at)) OVER (ORDER BY seq) AS previous
            FROM attempts WHERE job=%s AND revision=%s
        ) AS events
    """, (row["job"], row["revision"])).fetchone()
    ensure(result["first"] == 1 and row["used"] == result["n"] == result["last"])
    now = result["now"]
    ensure(not result["reversed"] and now >= row["last_clock"] >= row["admitted_at"]
           and (not result["latest"] or now >= result["latest"]), "CLOCK_UNCERTAIN")
    return now


def claim(db, seconds: int) -> dict | None:
    """Sweep expired work too. The SQL clock and ownership are rechecked under lock."""
    with db.transaction():
        flags = db.execute("SELECT * FROM recovery_settings FOR SHARE").fetchone()
        ensure(flags["version"] == VERSION)
        if not flags["enabled"]:
            return None
        row = db.execute("""
            SELECT * FROM jobs
            WHERE state='ready' OR (state IN ('running','recovering')
              AND (deadline<=clock_timestamp() OR lease_until<=clock_timestamp()))
            ORDER BY admitted_at FOR UPDATE SKIP LOCKED LIMIT 1
        """).fetchone()
        if not row:
            return None
        try:
            ensure(row["version"] == VERSION and row["snapshot"] == digest(row["spec"]))
            now = check_clock(db, row)
            ensure(now < row["deadline"], "DEADLINE_EXCEEDED")
            if row["state"] != "ready" and now < row["lease_until"]:
                return None
        except Stop as error:
            stop_job(db, row, str(error).upper())
            return {"retired": True}
        claimed = db.execute("""
            UPDATE jobs SET generation=generation+1,execution=%s,
              state=CASE WHEN generation=0 THEN 'running' ELSE 'recovering' END,
              last_clock=%s,lease_until=least(deadline,%s)
            WHERE job=%s AND revision=%s RETURNING *
        """, (uuid4().hex, now, now + timedelta(seconds=seconds), row["job"], row["revision"])).fetchone()
        return dict(claimed, previous_execution=row["execution"])


def attempt_digest(row, snapshot: str) -> str:
    return digest([snapshot, *[row[key] for key in (
        "job", "revision", "generation", "execution", "seq", "purpose", "operation",
        "path", "target", "page", "outcome", "response",
    )]])


def checked_attempts(db, row) -> list[dict]:
    """Fail closed before dispatching any saved path or reusing any observed projection."""
    attempts = db.execute("""
        SELECT * FROM attempts WHERE job=%s AND revision=%s ORDER BY seq
    """, (row["job"], row["revision"])).fetchall()
    ensure(len(attempts) == row["used"] <= row["spec"]["http_limit"])
    for seq, entry in enumerate(attempts, start=1):
        ensure(entry["seq"] == seq and 1 <= entry["generation"] <= row["generation"])
        if entry["outcome"] == "unknown":
            ensure(entry["saved_at"] is entry["response"] is entry["checksum"] is None)
        else:
            ensure(entry["saved_at"] and entry["checksum"] == attempt_digest(entry, row["snapshot"]))
            if entry["outcome"] == "not_sent":
                ensure(entry["saved_at"] >= row["deadline"])
    return attempts


class ServiceLedger(Ledger):
    """Share M2's action deduplication, dispatch fences and publication transaction."""

    def __init__(self, db, row, emit):
        super().__init__(db, row["execution"], emit)
        self.ids = row["job"], row["revision"]
        self.generation = row["generation"]
        self.context.update(job=row["job"], revision=row["revision"], generation=self.generation)
        self.spec, self.snapshot = row["spec"], row["snapshot"]
        self.deadline = row["deadline"]
        self.target = row["target"]
        self.purpose = "observe"
        self.fragments = {}
        # LangGraph checkpoints and pending writes can arrive on different threads.
        self.lock = RLock()

    def locked(self):
        row = self.db.execute("SELECT * FROM jobs WHERE job=%s AND revision=%s FOR UPDATE", self.ids).fetchone()
        ensure(row and row["state"] in ("running", "recovering") and row["execution"] == self.execution
               and row["generation"] == self.generation, "stale")
        ensure(row["version"] == VERSION and row["spec"] == self.spec and row["snapshot"] == self.snapshot
               and row["deadline"] == self.deadline and (self.target is None or row["target"] == self.target))
        return row

    @contextmanager
    def owned(self, *, allow_expired: bool = False):
        """Fence each mutation through commit, including native graph writes and renewal."""
        with self.lock, self.db.transaction():
            flags = self.db.execute("SELECT * FROM recovery_settings FOR SHARE").fetchone()
            ensure(flags["version"] == VERSION and flags["enabled"], "paused")
            row = self.locked()
            row["now"] = check_clock(self.db, row)
            self.check_lease(row, row["now"], allow_expired)
            yield row
            end = self.db.execute("SELECT clock_timestamp() AS now").fetchone()["now"]
            ensure(end >= row["now"], "CLOCK_UNCERTAIN")
            self.check_lease(row, end, allow_expired)
            self.db.execute("UPDATE jobs SET last_clock=%s WHERE job=%s AND revision=%s", (end, *self.ids))

    @staticmethod
    def check_lease(row, now, allow_expired):
        if now >= row["deadline"]:
            ensure(allow_expired and row["lease_until"] == row["deadline"], "DEADLINE_EXCEEDED")
        else:
            ensure(now < row["lease_until"], "stale")

    def renew(self, seconds: int) -> None:
        with self.owned() as row:
            self.db.execute("UPDATE jobs SET lease_until=least(deadline,%s) WHERE job=%s AND revision=%s",
                            (row["now"] + timedelta(seconds=seconds), *self.ids))

    def retire(self, reason: str) -> None:
        """Do not let an old process stop a successor, even on an exception path."""
        with self.lock, self.db.transaction():
            row = self.locked()
            try:
                now = check_clock(self.db, row)
            except Stop as error:
                reason = str(error).upper()
                now = self.db.execute("SELECT clock_timestamp() AS now").fetchone()["now"]
            self.check_lease(row, now, True)
            if now >= row["deadline"]:
                reason = "DEADLINE_EXCEEDED"
            stop_job(self.db, row, reason)
        self.event("terminated", reason=reason)

    def pin(self, target: dict) -> None:
        """Lock series before revision, the same order as explicit reanalysis."""
        with self.lock, self.db.transaction():
            # A concurrent renewal holds the revision and can recheck its parent FK.
            # LAB only changes UUID columns. Keep concurrent parent key reads compatible.
            query = ("SELECT * FROM investigations WHERE job=%s FOR NO KEY UPDATE" if self.spec.get("lab_mode")
                     else "SELECT * FROM investigations WHERE job=%s FOR UPDATE")
            series = self.db.execute(query, (self.ids[0],)).fetchone()
            with self.owned() as row:
                ensure(series["latest_revision"] == self.ids[1] and series["binding_id"] == self.spec["binding_id"]
                       and row["launch_id"] == target["launch"] and row["failed_item_id"] == target["original"])
                uuids = target["launch_uuid"], target["original_uuid"]
                if series["launch_uuid"] is None:
                    ensure(row["target"] is None)
                    self.db.execute("UPDATE investigations SET launch_uuid=%s,item_uuid=%s WHERE job=%s",
                                    (*uuids, self.ids[0]))
                ensure(series["launch_uuid"] is None or uuids == (series["launch_uuid"], series["item_uuid"]),
                       "SOURCE_CHANGED")
                ensure(row["target"] is None or row["target"] == target, "SOURCE_CHANGED")
                self.db.execute("UPDATE jobs SET target=%s WHERE job=%s AND revision=%s", (Jsonb(target), *self.ids))
            self.target = target
        self.event("bound")

    def resume_graph(self) -> None:
        with self.owned():
            self.db.execute("UPDATE jobs SET state='running' WHERE job=%s AND revision=%s", self.ids)

    def reserve(self, operation, path, target, page):
        with self.owned() as row:
            seq = row["used"] + 1
            ensure(seq <= self.spec["http_limit"], "BUDGET_EXHAUSTED")
            self.db.execute("UPDATE jobs SET used=%s WHERE job=%s AND revision=%s", (seq, *self.ids))
            self.db.execute("""
                INSERT INTO attempts(job,revision,seq,generation,execution,path,operation,target,page,purpose,reserved_at)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (*self.ids, seq, self.generation, self.execution, path, operation, target, page,
                  self.purpose, row["now"]))
        self.attempt = dict(seq=seq, operation=operation, path=path, target=target, page=page,
                            remaining=self.spec["http_limit"] - seq, purpose=self.purpose)
        self.event("reserved", **self.attempt)

    def save(self, outcome, response=None):
        checksum = attempt_digest(self.context | self.attempt | dict(outcome=outcome, response=response), self.snapshot)
        with self.owned(allow_expired=outcome == "not_sent") as row:
            if outcome == "not_sent" and row["now"] < row["deadline"]:
                # A local timeout alone cannot prove expiry in the database clock.
                return
            written = self.db.execute("""
                UPDATE attempts SET outcome=%s,response=%s,checksum=%s,saved_at=%s
                WHERE job=%s AND revision=%s AND seq=%s AND execution=%s AND generation=%s AND outcome='unknown'
            """, (outcome, Jsonb(response) if response is not None else None, checksum, row["now"], *self.ids,
                  self.attempt["seq"], self.execution, self.generation))
            ensure(written.rowcount == 1)
        self.event("saved", outcome=outcome, **self.attempt)
        self.attempt = {}

    def cached(self, path: str) -> tuple[str, dict | None] | None:
        with self.owned():
            saved = self.db.execute("""
                SELECT * FROM attempts WHERE job=%s AND revision=%s AND path=%s
                  AND purpose='observe' AND outcome NOT IN ('unknown','not_sent')
                ORDER BY seq LIMIT 1
            """, (*self.ids, path)).fetchone()
        if not saved:
            return None
        ensure(saved["checksum"] == attempt_digest(saved, self.snapshot))
        return saved["outcome"], saved["response"]

    def journal(self) -> list[dict]:
        with self.owned() as row:
            return checked_attempts(self.db, row)


class ServiceProgress(Progress):
    """Keep native writes and the authoritative pointer under the same job lock."""

    def binding(self, generation):
        return super().binding(generation) | dict(version=VERSION, target=digest(self.ledger.target))

    def put(self, config, checkpoint, metadata, new_versions):
        binding = self.binding(self.ledger.generation)
        ensure(config["configurable"]["thread_id"] == self.thread)
        with self.ledger.owned() as row:
            saved = PostgresSaver.put(self, config, checkpoint, metadata | binding, new_versions)
            checksum = digest([binding, metadata["step"], checkpoint])
            self.ledger.db.execute("""
                UPDATE jobs SET thread_id=%s,checkpoint_id=%s,checkpoint_hash=%s WHERE job=%s AND revision=%s
            """, (self.thread, checkpoint["id"], checksum, *self.ledger.ids))
        values = checkpoint["channel_values"]
        if "branch:to:review_findings" in values:
            step = values["steps"][-1]
            self.ledger.event("checkpoint", operation=step["operation"], target=step["itemId"],
                              remaining=self.ledger.spec["http_limit"] - row["used"])
        return saved

    def put_writes(self, config, writes, task_id, task_path=""):
        ensure(config["configurable"]["thread_id"] == self.thread)
        with self.ledger.owned():
            super().put_writes(config, writes, task_id, task_path)

    def read(self, row):
        if row["thread_id"]:
            return super().read(row)
        # Only target resolution may precede the first native checkpoint. It has
        # already been independently reread on takeover and fully rebound.
        ensure(not row["checkpoint_id"] and not row["checkpoint_hash"])
        ensure(not self.ledger.db.execute("""
            SELECT 1 FROM actions WHERE job=%s AND revision=%s
            UNION ALL SELECT 1 FROM attempts WHERE job=%s AND revision=%s AND operation='logs'
        """, self.ledger.ids * 2).fetchone())
        return None

    def resume_verified(self, row, source, denied: set[int]):
        """Fork only the verified pointer. A later scoped 403 also sanitizes the fork."""
        saved = self.read(row)
        if not saved:
            return None
        prior = saved.checkpoint
        values = prior["channel_values"]
        ensure("reader_state" in values or not (values.get("steps") or values.get("evidence")))
        if "reader_state" in values:
            source.restore(values["reader_state"])
            source.withdraw(values, denied)
            if "report" not in values:
                revalidate_progress(values, source=source)
        self.put(self.config, prior, saved.metadata, prior["channel_versions"])
        self.ledger.event("restored", remaining=self.ledger.left()[0])
        return prior
