"""Each process runs at most one investigation concurrently."""

from contextlib import contextmanager
import json
import threading
from time import sleep
from uuid import uuid4

import psycopg

from .config import load_settings
from .storage import connect, healthy, initialize
from rp_analyzer_agent.recovery.database import Stop


def heartbeat(db, worker_id: str) -> None:
    db.execute("DELETE FROM heartbeats WHERE seen < clock_timestamp() - interval '2 minutes'")
    db.execute("""INSERT INTO heartbeats(worker) VALUES(%s)
                  ON CONFLICT(worker) DO UPDATE SET seen=clock_timestamp()""", (worker_id,))


@contextmanager
def presence():
    worker_id = uuid4().hex
    done = threading.Event()

    def pulse():
        while not done.wait(0.5):
            try:
                with connect() as db:
                    heartbeat(db, worker_id)
            except (psycopg.Error, Stop):
                continue

    with connect() as db:
        heartbeat(db, worker_id)
    thread = threading.Thread(target=pulse, daemon=True)
    thread.start()
    try:
        yield
    finally:
        done.set()
        thread.join()
        with connect() as db:
            db.execute("DELETE FROM heartbeats WHERE worker=%s", (worker_id,))


def work(once=False):
    from .worker import run_one

    load_settings()
    with presence():
        while True:
            try:
                processed = run_one(load_settings(), lambda event: None)
            except (psycopg.Error, Stop, ValueError, KeyError, OSError):
                if once:
                    raise
                processed = False
            if once:
                return
            if not processed:
                sleep(.25)


def operate(command: str):
    if command == "init":
        initialize(load_settings())
    with connect() as db:
        if command in ("drain", "resume", "pause"):
            db.execute("UPDATE recovery_settings SET accepting=%s,enabled=%s",
                       (command == "resume", command != "pause"))
        flags = db.execute("SELECT accepting,enabled FROM recovery_settings").fetchone()
        counts = db.execute("SELECT state,count(*) AS n FROM jobs GROUP BY state").fetchall()
        print(json.dumps(dict(**flags, ready=healthy(db, load_settings()),
                              jobs={r["state"]: r["n"] for r in counts})))
