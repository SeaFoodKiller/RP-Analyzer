"""Admission, ownership and metering live in short transactions, never around a GET."""

from contextlib import contextmanager
from uuid import uuid4

from psycopg.types.json import Jsonb

from .database import VERSION, digest, ensure


class Ledger:
    def __init__(self, db, execution, emit):
        self.db, self.execution, self.emit = db, execution, emit
        self.context = {"execution": execution}
        self.attempt = {}

    def event(self, event, **values):
        self.emit(dict(self.context, event=event, **values))

    def settings(self):
        flags = self.db.execute("SELECT * FROM recovery_settings FOR SHARE").fetchone()
        ensure(flags and flags["version"] == VERSION)
        return flags

    def admit(self, key: str, spec: dict, snapshot: str, revision: int, operation: str) -> dict:
        actor = spec["target"]["reader"]
        lookup = """SELECT * FROM jobs WHERE actor=%s AND request_key=%s AND revision=%s FOR UPDATE"""
        args = (actor, key, revision)
        with self.db.transaction():
            flags = self.settings()
            row = self.db.execute(lookup, args).fetchone()
            if not row:
                ensure(operation != "view", "denied")
                ensure(flags["accepting"] and flags["enabled"], "paused")
                parent = None
                job = uuid4().hex
                if revision > 1:
                    ensure(operation == "revise", "conflict")
                    parent = revision - 1
                    prior = self.db.execute(lookup, (actor, key, parent)).fetchone()
                    ensure(prior and prior["version"] == VERSION, "conflict")
                    old = prior["spec"]["target"]
                    ensure(old | {"cutoff": spec["target"]["cutoff"]} == spec["target"], "conflict")
                    job = prior["job"]
                else:
                    ensure(operation == "submit", "conflict")
                self.db.execute("""
                    INSERT INTO jobs(job, revision, actor, request_key, parent, spec, snapshot, version,
                                     admitted_at, deadline)
                    VALUES(%s,%s,%s,%s,%s,%s,%s,%s,statement_timestamp(),
                           statement_timestamp()+%s*interval '1 second') ON CONFLICT DO NOTHING
                """, (job, revision, actor, key, parent, Jsonb(spec), snapshot, VERSION, spec["seconds"]))
                row = self.db.execute(lookup, args).fetchone()
            ensure(row and row["version"] == VERSION)
            ensure(row["spec"] == spec, "conflict")
            self.ids = (row["job"], revision)
            self.spec = spec
            self.snapshot = row["snapshot"]
            self.context.update(job=row["job"], revision=revision, generation=row["generation"])
            if row["state"] != "committed":
                ensure(operation != "view", "busy")
                ensure(snapshot == self.snapshot, "incompatible")
                ensure(flags["enabled"], "paused")
        self.event("admitted", remaining=spec["http_limit"] - row["used"])
        return row

    def locked(self):
        row = self.db.execute("""
            SELECT *, extract(epoch FROM deadline-clock_timestamp()) AS seconds_left
            FROM jobs WHERE job=%s AND revision=%s FOR UPDATE
        """, self.ids).fetchone()
        ensure(row and row["version"] == VERSION and row["spec"] == self.spec
               and row["snapshot"] == self.snapshot)
        return row

    def check_suite_projection(self) -> None:
        """An old null can also mean an object was discarded. Even a later
        checkpoint or a stored report cannot resolve that uncertainty.
        """
        ambiguous = self.db.execute("""
            SELECT 1 FROM attempts WHERE job=%s AND revision=%s AND operation='suite' AND outcome='ok'
              AND response @> '{"parent": null}' AND NOT response @> '{"rootVerified": true}'
        """, self.ids).fetchone()
        ensure(not ambiguous)

    def claim(self, takeover: int | None) -> dict:
        with self.db.transaction():
            ensure(self.settings()["enabled"], "paused")
            row = self.locked()
            if row["state"] == "committed":
                return row
            ensure(row["state"] in ("ready", "running"))
            ensure(row["state"] == "ready" or takeover == row["generation"], "busy")
            if row["generation"]:
                self.check_suite_projection()
            ensure(row["seconds_left"] > 0, "expired")
            n = self.db.execute("""
                SELECT count(*) AS n, coalesce(max(seq),0) AS last FROM attempts WHERE job=%s AND revision=%s
            """, self.ids).fetchone()
            ensure(row["used"] == n["n"] == n["last"])
            self.generation = row["generation"] + 1
            self.db.execute("""
                UPDATE jobs SET execution=%s,generation=%s,state='running' WHERE job=%s AND revision=%s
            """, (self.execution, self.generation, *self.ids))
        self.context["generation"] = self.generation
        self.event("claimed", remaining=self.spec["http_limit"] - row["used"])
        return row

    @contextmanager
    def owned(self, *, allow_expired: bool = False):
        with self.db.transaction():
            ensure(self.settings()["enabled"], "paused")
            row = self.locked()
            ensure(row["state"] == "running" and row["execution"] == self.execution
                   and row["generation"] == self.generation, "stale")
            ensure(allow_expired or row["seconds_left"] > 0, "expired")
            yield row

    def left(self) -> tuple[int, float]:
        with self.owned(allow_expired=True) as row:
            # Sample the deadline after acquiring the lock. A SELECT FOR UPDATE
            # can evaluate its projection before it finishes waiting for a writer.
            remaining = self.db.execute(
                "SELECT extract(epoch FROM %s::timestamptz-clock_timestamp()) AS seconds",
                (row["deadline"],),
            ).fetchone()
        # A takeover can complete after the sampling transaction releases
        # its lock and before the client receives the result. Fence this
        # outstanding dispatch again, without holding a lock across the GET.
        if self.attempt:
            with self.owned(allow_expired=True):
                pass
        return self.spec["http_limit"] - row["used"], float(remaining["seconds"])

    def action(self, step, operation, target):
        with self.owned():
            ensure(1 <= step <= min(self.spec["actions"], self.spec["reads"]))
            self.db.execute("""
                INSERT INTO actions VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING
            """, (*self.ids, step, operation, target, self.generation, self.execution))
            charged = self.db.execute("""
                SELECT operation,target FROM actions WHERE job=%s AND revision=%s AND step=%s
            """, (*self.ids, step)).fetchone()
            ensure(charged == dict(operation=operation, target=target))
        self.event("action", step=step, operation=operation, target=target)

    def reserve(self, operation, path, target, page):
        with self.owned() as row:
            seq = row["used"] + 1
            ensure(seq <= self.spec["http_limit"], "budget_exhausted")
            self.db.execute("UPDATE jobs SET used=%s WHERE job=%s AND revision=%s", (seq, *self.ids))
            self.db.execute("""
                INSERT INTO attempts(job,revision,seq,generation,execution,path,operation,target,page)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (*self.ids, seq, self.generation, self.execution, path, operation, target, page))
        self.attempt = dict(seq=seq, operation=operation, path=path, target=target, page=page,
                            remaining=self.spec["http_limit"] - seq)
        self.event("reserved", **self.attempt)

    def sent(self):
        self.event("sent", **self.attempt)

    def save(self, outcome, response=None):
        seq = self.attempt["seq"]
        checksum = digest([*self.ids, seq, self.snapshot, self.attempt["path"], outcome, response])
        # The owner may record that time ran out before dispatch. Never refund
        # the slot or let a superseded execution settle its old reservations.
        with self.owned(allow_expired=outcome == "not_sent"):
            written = self.db.execute("""
                UPDATE attempts SET outcome=%s,response=%s,checksum=%s,saved_at=clock_timestamp()
                WHERE job=%s AND revision=%s AND seq=%s AND execution=%s AND outcome='unknown'
            """, (outcome, Jsonb(response) if response is not None else None, checksum,
                  *self.ids, seq, self.execution))
            ensure(written.rowcount == 1)
        counts = {}
        if response and "page" in response:
            counts = dict(returned=len(response["content"]), total=response["page"]["totalElements"])
        self.event("saved", outcome=outcome, **self.attempt, **counts)
        self.attempt = {}

    def cached(self, path: str) -> tuple[str, dict | None] | None:
        with self.owned():
            saved = self.db.execute("""
                SELECT * FROM attempts WHERE job=%s AND revision=%s AND path=%s AND outcome NOT IN ('unknown','not_sent')
                ORDER BY seq DESC LIMIT 1
            """, (*self.ids, path)).fetchone()
        if saved:
            outcome, response = saved["outcome"], saved["response"]
            ensure(saved["checksum"] == digest([*self.ids, saved["seq"], self.snapshot, path, outcome, response]))
            self.event("cached", operation=saved["operation"], page=saved["page"], seq=saved["seq"])
            return outcome, response
        return None

    def publish(self, result: dict) -> dict:
        self.event("before_commit")
        report_id = uuid4().hex
        with self.owned() as row:
            ensure(row["checkpoint_id"])
            permission = self.db.execute("""
                SELECT 1 FROM attempts WHERE job=%s AND revision=%s AND seq=%s AND execution=%s
                  AND operation='identity' AND outcome='ok'
            """, (*self.ids, row["used"], self.execution)).fetchone()
            ensure(permission, "denied")
            actions = self.db.execute("""
                SELECT step,operation,target FROM actions WHERE job=%s AND revision=%s ORDER BY step
            """, self.ids).fetchall()
            ensure(actions == [dict(step=s["step"], operation=s["operation"], target=s["itemId"])
                               for s in result["steps"][:-1]])
            checksum = digest([*self.ids, self.spec, self.snapshot, report_id, result])
            self.db.execute("""
                INSERT INTO reports(job,revision,report_id,generation,execution,result,checksum)
                VALUES(%s,%s,%s,%s,%s,%s,%s)
            """, (*self.ids, report_id, self.generation, self.execution, Jsonb(result), checksum))
            self.db.execute("UPDATE jobs SET state='committed' WHERE job=%s AND revision=%s", self.ids)
        self.event("committed", remaining=self.spec["http_limit"] - row["used"])
        return dict(status="committed", report_id=report_id, result=result)

    def view(self, authorize):
        # An independent, single-use membership GET. No draw on the old investigation.
        self.db.execute("INSERT INTO views(job,revision,execution) VALUES(%s,%s,%s)", (*self.ids, self.execution))
        self.event("reserved", seq=0, path="/api/users", operation="identity")
        outcome = authorize()
        self.db.execute("UPDATE views SET outcome=%s WHERE execution=%s", (outcome, self.execution))
        ensure(outcome == "ok", outcome)
        with self.db.transaction():
            ensure(self.locked()["state"] == "committed")
            self.check_suite_projection()
            saved = self.db.execute("SELECT * FROM reports WHERE job=%s AND revision=%s", self.ids).fetchone()
            ensure(saved and saved["checksum"] == digest(
                [*self.ids, self.spec, self.snapshot, saved["report_id"], saved["result"]]))
        self.event("viewed")
        return dict(status="returned", report_id=saved["report_id"], result=saved["result"])
