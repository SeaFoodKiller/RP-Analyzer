"""Opt-in native saver check for an authorized Analyzer test database via loopback."""

import json
import os
from typing import TypedDict
from uuid import uuid4

DATABASE = "rp_analyzer_probe"
ROLE = "analyzer_probe"
SCHEMA = "analyzer"
TABLES = {"checkpoint_migrations", "checkpoints", "checkpoint_blobs", "checkpoint_writes"}


class Sample(TypedDict):
    value: str


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def verify_target(connection) -> None:
    """Unqualified native migrations need exactly one writable, dedicated namespace."""
    # PostgreSQL silently drops non-existent and inaccessible path entries from current_schemas.
    row = connection.execute("""
        SELECT pg_catalog.current_database() AS db, current_user AS role, session_user AS login,
               pg_catalog.current_setting('search_path') AS configured,
               pg_catalog.current_schemas(false) AS path, pg_catalog.current_schemas(true) AS resolved,
               ARRAY(SELECT nspname FROM pg_catalog.pg_namespace
                     WHERE pg_catalog.has_schema_privilege(oid, 'CREATE')) AS writable,
               d.datdba = r.oid OR pg_catalog.has_database_privilege(d.oid, 'CREATE,TEMP') OR
               NOT rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR
               rolbypassrls OR EXISTS (SELECT FROM pg_catalog.pg_auth_members WHERE member = r.oid)
               AS elevated
        FROM pg_catalog.pg_roles r JOIN pg_catalog.pg_database d
          ON d.datname = pg_catalog.current_database()
        WHERE rolname = current_user
    """).fetchone()
    require(row == dict(db=DATABASE, role=ROLE, login=ROLE, configured=SCHEMA, path=[SCHEMA],
                        resolved=["pg_catalog", SCHEMA], writable=[SCHEMA], elevated=False),
            "unapproved target")


def check_tables(connection, saver, *, allow_empty: bool = False) -> list[str]:
    """Allow the first install or reuse of this exact native store. Never repair a partial one."""
    rows = connection.execute("""
        SELECT n.nspname AS schemaname, c.relname AS tablename,
               pg_catalog.pg_get_userbyid(c.relowner) AS tableowner,
               c.relkind = 'r' AND c.relpersistence = 'p' AND NOT c.relispartition AND
               NOT c.relhasrules AND NOT c.relhastriggers AS ordinary
        FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
        WHERE c.relname = ANY(%s) ORDER BY c.relname
    """, (list(TABLES),)).fetchall()
    if allow_empty and not rows:
        return []
    require(rows == [dict(schemaname=SCHEMA, tablename=name, tableowner=ROLE, ordinary=True)
                     for name in sorted(TABLES)], "unexpected checkpoint relations")
    count = len(saver.MIGRATIONS)
    versions = connection.execute("""
        SELECT v FROM analyzer.checkpoint_migrations ORDER BY v LIMIT %s
    """, (count + 1,)).fetchall()
    require(versions == [{"v": i} for i in range(count)], "unexpected migration history")
    return [f"{SCHEMA}.{name}" for name in sorted(TABLES)]


def initialize_store(connection, saver) -> tuple[bool, list[str]]:
    verify_target(connection)
    fresh = not check_tables(connection, saver, allow_empty=True)
    saver.setup()
    return fresh, check_tables(connection, saver)


def build_graph(saver):
    from langgraph.graph import END, START, StateGraph

    def confirm(sample: Sample) -> Sample:
        return {"value": sample["value"] + "-saved"}

    graph = StateGraph(Sample)
    graph.add_node("confirm", confirm)
    graph.add_edge(START, "confirm")
    graph.add_edge("confirm", END)
    return graph.compile(checkpointer=saver)


def probe() -> dict:
    from importlib.metadata import version

    import psycopg
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row

    def connect():
        return psycopg.connect(host="127.0.0.1", hostaddr="127.0.0.1",
                               port=int(os.environ["PGPORT"]), dbname=DATABASE, user=ROLE,
                               password=os.environ["PGPASSWORD"], connect_timeout=4,
                               autocommit=True, prepare_threshold=0, row_factory=dict_row)

    thread = uuid4().hex
    config = {"configurable": {"thread_id": thread}}
    other = {"configurable": {"thread_id": uuid4().hex}}
    expected = {"value": "synthetic-saved"}
    with connect() as first:
        initial_pid = first.info.backend_pid
        saver = PostgresSaver(first)
        fresh, tables = initialize_store(first, saver)
        graph = build_graph(saver)
        require(graph.get_state(config).values == {}, "unexpected initial state")
        require(graph.invoke({"value": "synthetic"}, config) == expected, "save failed")

    require(first.closed, "first session still open")
    with connect() as second:
        verify_target(second)
        require(initial_pid != second.info.backend_pid, "same backend")
        reopened = PostgresSaver(second)
        check_tables(second, reopened)
        restored = build_graph(reopened)
        require(restored.get_state(config).values == expected, "restore failed")
        require(restored.get_state(other).values == {} and reopened.get(other) is None, "thread collision")
        reopened.setup()
        require(check_tables(second, reopened) == tables and restored.get_state(config).values == expected,
                "repeated setup changed checkpoint")
        return dict(status="OK", fresh=fresh, thread=thread, restored=expected,
                    other_thread="absent", repeated_setup="OK", tables=tables,
                    postgres=second.info.server_version, psycopg=psycopg.__version__,
                    saver=version("langgraph-checkpoint-postgres"), langgraph=version("langgraph"))


if __name__ == "__main__":
    try:
        print(json.dumps(probe()))
    except Exception as error:
        # Never copy connection strings or server diagnostics into the handoff.
        print(json.dumps(dict(status="FAILED", error=type(error).__name__)))
        raise SystemExit(1) from None
