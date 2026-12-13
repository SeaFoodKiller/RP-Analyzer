"""Opt-in native saver check for the disposable, loopback-only Analyzer database."""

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
    row = connection.execute("""
        SELECT current_database() AS db, current_user AS role, session_user AS login,
               current_schemas(false) AS path,
               ARRAY(SELECT nspname FROM pg_namespace
                     WHERE has_schema_privilege(oid, 'CREATE')) AS writable,
               has_database_privilege(current_database(), 'CREATE,TEMP') OR
               rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls OR
               EXISTS (SELECT FROM pg_auth_members WHERE member = r.oid) AS elevated
        FROM pg_roles r WHERE rolname = current_user
    """).fetchone()
    require(row == dict(db=DATABASE, role=ROLE, login=ROLE, path=[SCHEMA],
                        writable=[SCHEMA], elevated=False), "unapproved target")


def check_tables(connection) -> list[str]:
    rows = connection.execute("""
        SELECT schemaname, tablename, tableowner FROM pg_tables
        WHERE tablename = ANY(%s) ORDER BY tablename
    """, (list(TABLES),)).fetchall()
    require(rows == [dict(schemaname=SCHEMA, tablename=name, tableowner=ROLE)
                     for name in sorted(TABLES)], "unexpected table location")
    return [f"{SCHEMA}.{name}" for name in sorted(TABLES)]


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
        verify_target(first)
        initial_pid = first.info.backend_pid
        fresh = first.execute("SELECT to_regclass('checkpoint_migrations') IS NULL AS fresh").fetchone()
        saver = PostgresSaver(first)
        saver.setup()
        tables = check_tables(first)
        graph = build_graph(saver)
        require(graph.get_state(config).values == {}, "unexpected initial state")
        require(graph.invoke({"value": "synthetic"}, config) == expected, "save failed")

    require(first.closed, "first session still open")
    with connect() as second:
        verify_target(second)
        require(initial_pid != second.info.backend_pid, "same backend")
        reopened = PostgresSaver(second)
        restored = build_graph(reopened)
        require(restored.get_state(config).values == expected, "restore failed")
        require(restored.get_state(other).values == {} and reopened.get(other) is None, "thread collision")
        reopened.setup()
        require(check_tables(second) == tables and restored.get_state(config).values == expected,
                "repeated setup changed checkpoint")
        return dict(status="OK", fresh=fresh["fresh"], thread=thread, restored=expected,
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
