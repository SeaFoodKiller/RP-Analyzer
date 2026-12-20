"""Bootstrap a separate service store. A layout mismatch is never a migration."""

from contextlib import contextmanager
import os

from langgraph.checkpoint.postgres import PostgresSaver
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from rp_analyzer_agent.recovery.database import DDL, TABLES, digest, ensure, layout
from .config import Project, Settings

VERSION = "service-1"
TABLE_SET = TABLES + ("bindings", "investigations", "requests", "audit", "heartbeats")
SERVICE_DDL = """
CREATE TABLE bindings (
    binding_id text PRIMARY KEY, project text UNIQUE NOT NULL, scope jsonb NOT NULL
);
CREATE TABLE investigations (
    job text PRIMARY KEY, binding_id text NOT NULL REFERENCES bindings,
    launch_id bigint NOT NULL, failed_item_id bigint NOT NULL,
    launch_uuid text, item_uuid text, latest_revision integer NOT NULL,
    UNIQUE(binding_id, launch_id, failed_item_id),
    UNIQUE(job, binding_id, launch_id, failed_item_id),
    CHECK ((launch_uuid IS NULL) = (item_uuid IS NULL))
);
ALTER TABLE jobs
    ADD lease_until timestamptz, ADD last_clock timestamptz NOT NULL DEFAULT clock_timestamp(),
    ADD reason text, ADD binding_id text NOT NULL, ADD launch_id bigint NOT NULL,
    ADD failed_item_id bigint NOT NULL, ADD target jsonb,
    ADD FOREIGN KEY (job,binding_id,launch_id,failed_item_id) REFERENCES investigations
        (job,binding_id,launch_id,failed_item_id),
    ADD CHECK (state IN ('ready','running','recovering','stopped','expired','failed','committed'));
CREATE INDEX queue ON jobs(admitted_at) WHERE state IN ('ready','running','recovering');
ALTER TABLE attempts ADD purpose text NOT NULL DEFAULT 'observe';
ALTER TABLE views ADD path text, ADD operation text, ADD saved_at timestamptz;
CREATE TABLE requests (
    caller_id text, binding_id text, operation text, request_key text,
    fingerprint text NOT NULL, job text NOT NULL, revision integer NOT NULL,
    PRIMARY KEY(caller_id,binding_id,operation,request_key),
    FOREIGN KEY(job,revision) REFERENCES jobs
);
CREATE TABLE audit (
    request_id text PRIMARY KEY, at timestamptz NOT NULL DEFAULT clock_timestamp(),
    caller_id text, binding_id text, operation text NOT NULL,
    job text, revision integer, outcome text NOT NULL
);
CREATE TABLE heartbeats (
    worker text PRIMARY KEY, seen timestamptz NOT NULL DEFAULT clock_timestamp()
);
"""


def validate(db) -> None:
    tables = db.execute("""SELECT relname FROM pg_class WHERE relnamespace='analyzer'::regnamespace
                           AND relkind IN ('r','v','m','f','p')""").fetchall()
    ensure({r["relname"] for r in tables} == set(TABLE_SET))
    saved = db.execute("SELECT version,layout FROM recovery_settings WHERE singleton").fetchone()
    ensure(saved and saved["version"] == VERSION and saved["layout"] == layout(db, TABLE_SET))


@contextmanager
def connect(*, bootstrap=False):
    ensure(os.getenv("PGHOST") == "127.0.0.1" and os.getenv("PGDATABASE") == "rp_analyzer_service"
           and os.getenv("PGUSER") == "analyzer_service" and os.getenv("PGPORT", "").isdigit()
           and not any(os.getenv(k) for k in ("PGSERVICE", "PGHOSTADDR", "PGOPTIONS")))
    with psycopg.connect(autocommit=True, row_factory=dict_row, prepare_threshold=0,
                         connect_timeout=3, options="-c lock_timeout=3000 -c statement_timeout=5000") as db:
        target = db.execute("""
            SELECT current_database()='rp_analyzer_service' AND session_user=current_user
              AND current_user='analyzer_service' AND current_schemas(false)=array['analyzer']::name[]
              AND nspowner=r.oid AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
              AND NOT has_database_privilege(current_database(), 'CREATE')
              AND NOT has_schema_privilege('public','CREATE') AND pg_my_temp_schema()=0 AS ok
            FROM pg_namespace JOIN pg_roles r ON rolname=current_user WHERE nspname='analyzer'
        """).fetchone()
        ensure(target and target["ok"] and db.info.server_version == 180006)
        if not bootstrap:
            validate(db)
        yield db


def verify_binding(db, project: Project) -> None:
    row = db.execute("SELECT project,scope FROM bindings WHERE binding_id=%s", (project.binding_id,)).fetchone()
    ensure(row == dict(project=project.project, scope=project.scope()))


def initialize(settings: Settings) -> None:
    with connect(bootstrap=True) as db:
        db.execute("SELECT pg_advisory_lock(30001)")
        if not db.execute("SELECT 1 FROM pg_class WHERE relnamespace='analyzer'::regnamespace").fetchone():
            PostgresSaver(db).setup()
            with db.transaction():
                db.execute(DDL + ";" + SERVICE_DDL, prepare=False)
                db.execute("INSERT INTO recovery_settings(singleton,version,layout) VALUES(true,%s,%s)",
                           (VERSION, layout(db, TABLE_SET)))
        validate(db)
        with db.transaction():
            for project in settings.projects:
                db.execute("INSERT INTO bindings VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
                           (project.binding_id, project.project, Jsonb(project.scope())))
                verify_binding(db, project)


def healthy(db, settings: Settings) -> bool:
    return db.execute("""
        SELECT accepting AND enabled AND EXISTS (
            SELECT 1 FROM heartbeats WHERE seen BETWEEN clock_timestamp() - %s*interval '1 second'
              AND clock_timestamp()
        ) AS ok FROM recovery_settings WHERE singleton
    """, (settings.heartbeat_seconds,)).fetchone()["ok"]
