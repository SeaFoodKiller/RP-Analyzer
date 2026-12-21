"""One disposable development database. Never migrate an existing unknown layout."""

from hashlib import sha256
import json
import os

from langgraph.checkpoint.postgres import PostgresSaver
import psycopg
from psycopg.rows import dict_row

VERSION = "recovery-1"
TABLES = ("checkpoint_migrations", "checkpoints", "checkpoint_blobs", "checkpoint_writes",
          "recovery_settings", "jobs", "actions", "attempts", "reports", "views")
DDL = """
CREATE TABLE recovery_settings (
    singleton boolean PRIMARY KEY CHECK(singleton), version text NOT NULL, layout text NOT NULL,
    accepting boolean NOT NULL DEFAULT true, enabled boolean NOT NULL DEFAULT true
);
CREATE TABLE jobs (
    job text NOT NULL, revision integer NOT NULL, parent integer, actor text NOT NULL, request_key text NOT NULL,
    spec jsonb NOT NULL, snapshot text NOT NULL, version text NOT NULL,
    generation integer NOT NULL DEFAULT 0, execution text, state text NOT NULL DEFAULT 'ready',
    admitted_at timestamptz NOT NULL, deadline timestamptz NOT NULL, used integer NOT NULL DEFAULT 0,
    thread_id text, checkpoint_id text, checkpoint_hash text,
    PRIMARY KEY(job, revision), UNIQUE(actor, request_key, revision),
    FOREIGN KEY(job, parent) REFERENCES jobs(job, revision)
);
CREATE TABLE actions (
    job text, revision integer, step integer, operation text NOT NULL, target bigint NOT NULL,
    generation integer NOT NULL, execution text NOT NULL,
    PRIMARY KEY(job, revision, step), FOREIGN KEY(job, revision) REFERENCES jobs
);
CREATE TABLE attempts (
    job text, revision integer, seq integer, generation integer NOT NULL, execution text NOT NULL,
    path text NOT NULL, operation text NOT NULL, target bigint, page integer,
    outcome text NOT NULL DEFAULT 'unknown', response jsonb, checksum text,
    reserved_at timestamptz NOT NULL DEFAULT clock_timestamp(), saved_at timestamptz,
    PRIMARY KEY(job, revision, seq), FOREIGN KEY(job, revision) REFERENCES jobs
);
CREATE TABLE reports (
    job text, revision integer, report_id text UNIQUE NOT NULL, generation integer NOT NULL,
    execution text NOT NULL, result jsonb NOT NULL, checksum text NOT NULL,
    committed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY(job, revision), FOREIGN KEY(job, revision) REFERENCES jobs
);
CREATE TABLE views (
    job text, revision integer, execution text PRIMARY KEY, outcome text NOT NULL DEFAULT 'unknown',
    requested_at timestamptz NOT NULL DEFAULT clock_timestamp(), FOREIGN KEY(job, revision) REFERENCES reports
)
"""


class Stop(Exception):
    """Public reason only. No credentials, database diagnostics or evidence."""


def ensure(condition, reason="incompatible"):
    if not condition:
        raise Stop(reason)


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256(data.encode()).hexdigest()


def connect():
    ensure(os.getenv("PGHOST") == "127.0.0.1" and os.getenv("PGDATABASE") == "rp_analyzer_recovery"
           and os.getenv("PGUSER") == "analyzer_recovery" and os.environ.get("PGPORT", "").isdigit()
           and not any(os.getenv(k) for k in ("PGSERVICE", "PGHOSTADDR", "PGOPTIONS")))
    conn = psycopg.connect(autocommit=True, row_factory=dict_row, prepare_threshold=0, connect_timeout=5)
    try:
        target(conn)
        return conn
    except BaseException:
        conn.close()
        raise


def target(conn):
    valid = conn.execute("""
        SELECT current_database()='rp_analyzer_recovery' AND session_user=current_user
          AND current_user='analyzer_recovery' AND current_schemas(false)=array['analyzer']::name[]
          AND nspowner=r.oid AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
          AND NOT has_database_privilege(current_database(), 'CREATE')
          AND NOT has_schema_privilege('public','CREATE') AND pg_my_temp_schema()=0 AS ok
        FROM pg_namespace JOIN pg_roles r ON rolname=current_user WHERE nspname='analyzer'
    """).fetchone()
    ensure(valid and valid["ok"] and conn.info.server_version == 180006)


def layout(conn, tables=TABLES):
    columns = conn.execute("""
        SELECT c.relname, c.relkind, c.relowner=current_user::regrole AS owned,
               a.attname, a.attnum, a.atttypid, a.attnotnull, pg_get_expr(d.adbin,d.adrelid) AS expr
        FROM pg_class c JOIN pg_attribute a ON a.attrelid=c.oid
        LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
        WHERE c.relnamespace='analyzer'::regnamespace AND a.attnum>0 AND NOT a.attisdropped
          AND c.relname=ANY(%s) ORDER BY c.relname, a.attnum
    """, (list(tables),)).fetchall()
    ensure({r["relname"] for r in columns} == set(tables)
           and all(r["owned"] and r["relkind"] == "r" for r in columns))
    indexes = conn.execute("""
        SELECT indexdef FROM pg_indexes WHERE schemaname='analyzer' AND tablename=ANY(%s) ORDER BY indexname
    """, (list(tables),)).fetchall()
    versions = conn.execute("SELECT v FROM checkpoint_migrations ORDER BY v").fetchall()
    ensure([r["v"] for r in versions] == list(range(len(PostgresSaver.MIGRATIONS))))
    return digest([columns, indexes])


def validate(conn):
    target(conn)
    actual = layout(conn)
    settings = conn.execute("SELECT * FROM recovery_settings WHERE singleton").fetchone()
    ensure(settings and settings["version"] == VERSION and settings["layout"] == actual)


def setup(conn):
    target(conn)
    # Native migrations include concurrent indexes. Serialize bootstrap across autocommit statements.
    conn.execute("SELECT pg_advisory_lock(22002)")
    try:
        existing = conn.execute("SELECT 1 FROM pg_class WHERE relnamespace='analyzer'::regnamespace").fetchone()
        if not existing:
            PostgresSaver(conn).setup()
            with conn.transaction():
                conn.execute(DDL, prepare=False)
                conn.execute("INSERT INTO recovery_settings(singleton, version, layout) VALUES(true,%s,%s)",
                             (VERSION, layout(conn)))
        validate(conn)
    finally:
        conn.execute("SELECT pg_advisory_unlock(22002)")


def configure(conn, *, accepting: bool, enabled: bool):
    validate(conn)
    ensure(enabled or not accepting)
    conn.execute("UPDATE recovery_settings SET accepting=%s, enabled=%s", (accepting, enabled))
