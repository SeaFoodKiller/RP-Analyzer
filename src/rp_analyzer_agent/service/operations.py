"""Authorize against the current registry before resolving any durable request."""

from dataclasses import dataclass
from hmac import compare_digest
from uuid import uuid4

from psycopg.types.json import Jsonb

from rp_analyzer_agent.recovery.database import digest
from .config import Project, Settings, Operation
from .messages import Status, Submit, Revise
from .storage import VERSION, healthy, verify_binding


class Refusal(Exception):
    def __init__(self, status: int, code: str):
        self.status, self.code = status, code


@dataclass
class Access:
    request_id: str
    operation: Operation
    caller_id: str | None = None
    binding_id: str | None = None
    job: str | None = None
    revision: int | None = None

    def authorize(self, settings: Settings, token: str, alias: str) -> Project:
        caller = next((c for c in settings.callers if c.enabled and token.isascii()
                       and compare_digest(c.secret(), token)), None)
        if not caller:
            raise Refusal(401, "UNAUTHENTICATED")
        self.caller_id = caller.caller_id
        project = next((p for p in settings.projects if p.project == alias and p.enabled), None)
        if project:
            self.binding_id = project.binding_id
        if not project or self.operation not in caller.grants.get(alias, []):
            raise Refusal(403, "FORBIDDEN")
        return project

    def audit(self, db, outcome: str):
        db.execute("""INSERT INTO audit(request_id,caller_id,binding_id,operation,job,revision,outcome)
                      VALUES(%s,%s,%s,%s,%s,%s,%s)""",
                   (self.request_id, self.caller_id, self.binding_id, self.operation,
                    self.job, self.revision, outcome))


def visible_job(db, access: Access, job: str, revision: int | None = None) -> dict:
    row = db.execute("""
        SELECT j.*, r.report_id IS NOT NULL AS has_report
        FROM investigations i JOIN jobs j USING(job,binding_id)
        LEFT JOIN reports r USING(job,revision)
        WHERE i.binding_id=%s AND i.job=%s AND j.revision=coalesce(%s,i.latest_revision)
    """, (access.binding_id, job, revision)).fetchone()
    if not row:
        raise Refusal(404, "NOT_FOUND")
    access.job, access.revision = job, row["revision"]
    return row


def status(row: dict, project: Project) -> Status:
    state = {"ready": "QUEUED", "committed": "COMPLETED"}.get(row["state"], row["state"].upper())
    return Status(investigation_id=row["job"], revision=row["revision"], project=project.project,
                  launch_id=row["launch_id"], failed_item_id=row["failed_item_id"], status=state,
                  reason=row["reason"], report_available=row["has_report"], admitted_at=row["admitted_at"],
                  deadline=row["deadline"])


def admit(db, access: Access, project: Project, settings: Settings, key: str,
          body: Submit | Revise, job: str | None = None) -> tuple[int, Status]:
    """Serialize only short admissions. A rejection rolls back all budget and key changes."""
    scope = (access.caller_id, project.binding_id, access.operation, digest(key))
    fingerprint = digest([job, body.model_dump()])
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(30002)")
        db.execute("SELECT singleton FROM recovery_settings FOR SHARE")
        verify_binding(db, project)
        if job:
            visible_job(db, access, job)
        prior = db.execute("""
            SELECT * FROM requests WHERE caller_id=%s AND binding_id=%s AND operation=%s AND request_key=%s
            FOR UPDATE
        """, scope).fetchone()
        if prior:
            if prior["fingerprint"] != fingerprint:
                raise Refusal(409, "IDEMPOTENCY_CONFLICT")
            row = visible_job(db, access, prior["job"], prior["revision"])
            return 200, status(row, project)

        if isinstance(body, Submit):
            series = db.execute("""
                SELECT * FROM investigations WHERE binding_id=%s AND launch_id=%s AND failed_item_id=%s
                FOR UPDATE
            """, (project.binding_id, body.launch_id, body.failed_item_id)).fetchone()
            if series:
                job, revision = series["job"], series["latest_revision"]
            else:
                job, revision = uuid4().hex, 1
                db.execute("""
                    INSERT INTO investigations(job,binding_id,launch_id,failed_item_id,latest_revision)
                    VALUES(%s,%s,%s,%s,1)
                """, (job, project.binding_id, body.launch_id, body.failed_item_id))
                enqueue(db, settings, project, access, job, revision, body.launch_id, body.failed_item_id, scope)
            created = not series
        else:
            series = db.execute("""
                SELECT * FROM investigations WHERE binding_id=%s AND job=%s FOR UPDATE
            """, (project.binding_id, job)).fetchone()
            if body.parent_revision != series["latest_revision"] or body.parent_revision == 2**31-1:
                raise Refusal(409, "PARENT_CONFLICT")
            parent = visible_job(db, access, job, body.parent_revision)
            if parent["state"] not in ("committed", "expired", "failed", "stopped"):
                raise Refusal(409, "PARENT_CONFLICT")
            revision = body.parent_revision + 1
            enqueue(db, settings, project, access, job, revision, series["launch_id"], series["failed_item_id"], scope)
            db.execute("UPDATE investigations SET latest_revision=%s WHERE job=%s", (revision, job))
            created = True

        db.execute("INSERT INTO requests VALUES(%s,%s,%s,%s,%s,%s,%s)",
                   (*scope, fingerprint, job, revision))
        row = visible_job(db, access, job, revision)
        return (202 if created else 200), status(row, project)


def enqueue(db, settings, project, access, job, revision, launch, item, scope):
    if not healthy(db, settings):
        raise Refusal(503, "UNAVAILABLE")
    usage = db.execute("""
        SELECT count(*) AS total,count(*) FILTER (WHERE binding_id=%s) AS local
        FROM jobs WHERE state IN ('ready','running','recovering')
    """, (project.binding_id,)).fetchone()
    if usage["total"] >= settings.capacity or usage["local"] >= settings.project_capacity:
        raise Refusal(429, "CAPACITY")
    actions = 8 if project.log_profile != "off" else 3
    spec = dict(**project.scope(), policy="rp-service-1", actions=actions, reads=actions,
                http_limit=settings.http_limit, seconds=settings.seconds)
    db.execute("""
        INSERT INTO jobs(job,revision,parent,actor,request_key,spec,snapshot,version,admitted_at,deadline,
                         binding_id,launch_id,failed_item_id)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,statement_timestamp(),statement_timestamp()+%s*interval '1 second',%s,%s,%s)
    """, (job, revision, revision-1 or None, access.caller_id, digest(scope), Jsonb(spec), digest(spec), VERSION,
          settings.seconds, project.binding_id, launch, item))
