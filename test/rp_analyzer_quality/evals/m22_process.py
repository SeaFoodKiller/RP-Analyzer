"""Own the simulated origin outside isolated wheel workers. Explicit pipe barriers, no sleeps."""

from argparse import ArgumentParser
from copy import deepcopy
import json
import os
from pathlib import Path
from queue import Queue
from signal import SIGKILL
import subprocess
import sys
from threading import Event, Thread
from time import time_ns
from uuid import uuid4

from .datasets.dev.m22.inputs import USERS, inventory, snapshot as fingerprint


def connect():
    import psycopg
    from psycopg.rows import dict_row
    db = psycopg.connect(autocommit=True, row_factory=dict_row, connect_timeout=5)
    row = db.execute("SELECT current_database() AS db, current_user AS actor, current_schema AS scope").fetchone()
    if db.info.host != "127.0.0.1" or row != dict(db="rp_analyzer_recovery", actor="analyzer_recovery",
                                                 scope="analyzer"):
        db.close()
        raise ValueError("Wrong recovery test database")
    return db


def append(path, record):
    with path.open("a") as stream:
        stream.write(json.dumps(record) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def launch(folder: Path, key: str, case: dict, *, pause=None, match="", fault=None, actor=None,
           snapshot=None, observer="off", probe=None, on_event=None, **options):
    case = deepcopy(case)
    folder.mkdir(parents=True, exist_ok=True)
    execution = uuid4().hex
    source = folder / (execution + ".jsonl")
    events = folder / (execution + ".events.jsonl")
    denied = inventory()["identity"][fault[1]] if fault else None
    request = dict(key=key, target=case["target"], execution=execution,
                   actor=case["target"]["reader"] if actor is None else actor,
                   snapshot=fingerprint(case) if snapshot is None else snapshot, **options)
    env = {k: os.environ[k] for k in ("PGHOST", "PGUSER", "PGDATABASE", "PGPORT", "PGPASSWORD")}
    command = [sys.executable, "-IB", "-m", "rp_analyzer_agent.recovery", "run"]
    if probe is not None:
        script = Path(__file__).resolve().parents[1] / "integration/m22_probe.py"
        command = [sys.executable, "-IB", str(script), probe, observer]
    child = subprocess.Popen(command,
                             cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True)
    child.execution = execution
    child.gate = Event()
    child.barrier = Queue()
    child.result = None
    child.error = None
    child.record = dict(execution=execution, pid=child.pid)

    def record(event):
        child.record.update({k: event[k] for k in ("job", "revision", "generation") if k in event})
        if observer != "off":
            append(events, child.record | event)

    def send(obj):
        print(json.dumps(obj), file=child.stdin, flush=True)

    def serve():
        identity = 0
        reserved = None
        try:
            send(request)
            for line in child.stdout:
                msg = json.loads(line)
                if "reply" in msg:
                    child.result = msg["reply"]
                    break
                if "get" in msg:
                    path = msg["get"]
                    if not reserved or reserved["path"] != path:
                        raise AssertionError("GET without matching reservation")
                    identity += int(path == USERS)
                    answer = (denied if path == USERS and fault and identity == fault[0]
                              else case["responses"][path])
                    append(source, child.record | dict(seq=reserved["seq"], path=path, status=answer["status"]))
                    if probe == "dispatch":
                        append(folder / "transport.ndjson", dict(seq=reserved["seq"], timeout=msg["timeout"],
                                                                  time_ns=msg["time_ns"]))
                    reserved = None
                    send(answer)
                    continue
                event = msg["event"] | dict(time_ns=msg["time_ns"], pid=child.pid)
                record(event)
                if on_event is not None:
                    on_event(event)
                if event["event"] == "reserved":
                    reserved = event
                description = f"{event.get('operation')}:{event.get('target')} {event.get('path', '')}"
                if event["event"] == pause and (not match or match in description) and not child.gate.is_set():
                    child.barrier.put(event)
                    if not child.gate.wait(timeout=90):
                        raise TimeoutError("Barrier not released")
                    if child.poll() is not None:
                        break
                send(None)
        except Exception as exc:
            child.error = exc
        finally:
            child.stdin.close()
            child.stdout.close()
            code = child.wait(timeout=20)
            diagnostics = child.stderr.read()
            child.stderr.close()
            if code not in (0, -SIGKILL):
                child.error = RuntimeError(f"Worker exit {code}: {diagnostics[-250:]}")
            record(dict(event="killed" if code == -SIGKILL else "finished", time_ns=time_ns()))
            child.barrier.put(None)

    child.server = Thread(target=serve, daemon=True)
    child.server.start()
    return child


def resume(child):
    child.gate.set()


def await_pause(child):
    event = child.barrier.get(timeout=60)
    if not event:
        raise child.error or AssertionError(f"Missed barrier, status={(child.result or {}).get('status')}")
    return event


def halt(child):
    child.kill()
    if child.wait(timeout=10) != -SIGKILL:
        raise AssertionError("Process survived termination")
    resume(child)
    child.server.join(timeout=10)
    if child.server.is_alive() or child.error:
        raise child.error or TimeoutError("Source still running")
    return child.returncode


def finish(child):
    child.server.join(timeout=90)
    if child.server.is_alive():
        halt(child)
        raise TimeoutError("Worker did not exit")
    if child.error or child.returncode or not child.result:
        raise child.error or AssertionError("Missing response")
    return child.result | dict(pid=child.pid)


def run(*args, **kwargs):
    return finish(launch(*args, **kwargs))


def demo(folder):
    case = inventory()["sources"]["complete"]
    key = uuid4().hex
    first = launch(folder, key, case, pause="saved", match="item=79&page.page=1")
    barrier = await_pause(first)
    exit_code = halt(first)
    job = barrier["job"]
    with connect() as db:
        query = "SELECT used,deadline,checkpoint_id FROM jobs WHERE job=%s AND revision=1"
        before = db.execute(query, (job,)).fetchone()
        print(dict(job=job, killed=first.pid, exit=exit_code, used=before["used"],
                   page=barrier["page"], returned=barrier["returned"], total=barrier["total"]))
        restored = run(folder, key, case, takeover=barrier["generation"])
        print(dict(resumed=restored["pid"], status=restored["status"]))
        again = run(folder, key, case)
        viewed = run(folder, key, case, operation="view")
        after = db.execute(query, (job,)).fetchone()
        saved = db.execute("SELECT report_id,result FROM reports WHERE job=%s AND revision=1", (job,)).fetchall()
        if not (before["checkpoint_id"] and before["deadline"] == after["deadline"]
                and before["used"] == 16 and after["used"] == 20 and len(saved) == 1
                and restored["status"] == "committed" and again["status"] == viewed["status"] == "returned"
                and all(r["result"] == saved[0]["result"] and r["report_id"] == saved[0]["report_id"]
                        for r in (restored, again, viewed))):
            raise AssertionError("Recovery or authorized replay failed")
        print(dict(reports=len(saved), used=after["used"], same_deadline=True, copies=2,
                   report_id=restored["report_id"], stop=restored["result"]["report"]["stopReason"]))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    demo(parser.parse_args().directory)
