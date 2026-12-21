"""Observe HTTP, RP journal and PostgreSQL independently in one disposable installation."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from copy import deepcopy
from hashlib import sha256
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, Lock
import time

import psycopg
from psycopg.rows import dict_row

from .contract import LANE, ROOT, SAMPLE, MESSAGES, require, validate_response

PYTHON = sys.executable
SERVICE = [PYTHON, "-IB", "-m", "rp_analyzer_agent.service"]
SOURCE = [PYTHON, "-BS", "-m", "test.rp_analyzer_quality.m30.data"]
BASE = "/api/v1/investigations"
A = "clearing-lab"
B = "trading-lab"
TARGET = MESSAGES["Submit"]
REVISE = MESSAGES["Revise"]
CI = "ANALYZER_CI_CALLER"
DASH = "ANALYZER_DASHBOARD_CALLER"
CLEAN = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL") if k in os.environ}


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def write(path: Path, value) -> None:
    staging = path.with_suffix(".new")
    staging.write_text(json.dumps(value, sort_keys=True, default=str) + "\n")
    staging.replace(path)


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def stop(process) -> None:
    if process and process.poll() is None:
        process.kill()
        process.wait(timeout=10)


def wait_for(probe, process=None):
    until = time.monotonic() + 45
    while time.monotonic() < until:
        try:
            if value := probe():
                return value
        except ConnectionRefusedError:
            pass
        if process and process.poll() is not None:
            raise AssertionError(f"child exited {process.returncode}")
        time.sleep(0.05)
    raise TimeoutError("transition exceeded 45 seconds")


def race(*calls):
    barrier = Barrier(len(calls))

    def enter(call):
        barrier.wait(timeout=5)
        return call()

    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        return list(pool.map(enter, calls))


class Lab(ExitStack):
    """Only resets the PostgreSQL instance this process just provisioned on a random port."""

    def __init__(self, out: Path):
        super().__init__()
        self.out = out
        self.api = None
        self.active = []
        self.lock = Lock()
        self.port = free_port()
        self.name = "startup"
        self.receipts = []
        self.schema = None

    def start(self, input_digest: str) -> None:
        self.local = Path(self.enter_context(TemporaryDirectory()))
        self.path = self.local / "registry.json"
        self.data = self.local / "source"
        self.grants = self.local / "user.json"
        self.log = self.enter_context((self.local / "process.log").open("wb"))
        self.registry = json.loads((SAMPLE / "bindings.json").read_text())
        self.registry.pop("example_only", None)
        self.tokens = {row["credential_ref"]: secrets.token_hex(24)
                       for group in ("callers", "projects") for row in self.registry[group]}
        subprocess.run([*SOURCE, "prepare", self.data], cwd=ROOT, env=CLEAN, check=True)
        require(digest(self.data / "bundle.json") == input_digest, "input admission digest")
        source_port = free_port()
        while source_port == self.port:
            source_port = free_port()
        rp_keys = {k: v for k, v in self.tokens.items() if k.startswith("RP_")}
        source = self.spawn([*SOURCE, "serve", self.data, "--port", str(source_port)], CLEAN | rp_keys, ROOT)
        wait_for((self.data / "ready.json").exists, source)
        for project in self.registry["projects"]:
            project["origin"] = f"http://127.0.0.1:{source_port}"
        self.config()
        self.service_env = CLEAN | self.tokens | {"ANALYZER_CONFIG": str(self.path)}
        self.client_env = CLEAN | {CI: self.tokens[CI], DASH: self.tokens[DASH],
                                   "DASHBOARD_GRANTS": str(self.grants),
                                   "ANALYZER_URL": f"http://127.0.0.1:{self.port}"}
        pg = self.out / "pg"
        bootstrap = ["sh", LANE / "postgres.sh"]
        subprocess.run([*bootstrap, pg], check=True)
        self.callback(subprocess.run, [*bootstrap, "--cleanup", pg], check=True)
        env = dict(pair.split("=", 1) for pair in (pg / "pg.env").read_text().split()[1:])
        self.service_env.update(env)
        self.cli("init")
        self.db = self.enter_context(psycopg.connect(host="127.0.0.1", dbname="rp_analyzer_service",
            port=env["PGPORT"], user="analyzer_service", password=env["PGPASSWORD"],
            autocommit=True, row_factory=dict_row, options="-c lock_timeout=3000 -c statement_timeout=5000"))
        self.callback(self.save_logs)
        self.restart()
        self.schema = self.raw("/openapi.json")[1]
        write(self.out / "served.json", self.schema)

    def save_logs(self):
        self.log.flush()
        output = (self.local / "process.log").read_text()
        self.safe(output)
        (self.out / "process.log").write_text(output)

    def safe(self, output):
        for value in [*self.tokens.values(), self.service_env["PGPASSWORD"], "private-canary"]:
            require(value not in output, "sensitive field leaked")

    def config(self, **updates):
        settings = deepcopy(self.registry)
        settings.update(heartbeat_seconds=30, lease_seconds=1, seconds=120, http_limit=96)
        settings.update(updates)
        write(self.path, settings)
        return settings

    def choose(self, scenario="stable", rules=None):
        change = dict(scenario=scenario, rules=rules or [])
        self.receipts.append({"source": change})
        write(self.data / "control.json", change)

    def spawn(self, args, env=None, cwd=None):
        process = subprocess.Popen(args, env=env or self.service_env, cwd=cwd or self.local,
                                   stdout=self.log, stderr=self.log)
        self.callback(stop, process)
        return process

    def cli(self, *args, fail=False):
        result = subprocess.run([*SERVICE, *args], env=self.service_env, cwd=self.local,
                                stdout=self.log, stderr=self.log, timeout=45)
        self.receipts.append(dict(command=list(args), exit=result.returncode))
        require((result.returncode != 0) == fail, "CLI " + args[0])

    def example(self, client, *, key=None, denied=False):
        args = [PYTHON, "-B", "-m", "examples.m30." + client, "--project", A,
                "--launch", "10562", "--item", "89731"]
        if key:
            args.extend(["--key", key])
        result = subprocess.run(args, env=self.client_env, cwd=ROOT, text=True, stdout=subprocess.PIPE,
                                stderr=self.log, timeout=45)
        self.safe(result.stdout)
        self.receipts.append(dict(client=client, exit=result.returncode, reply=result.stdout))
        require(result.returncode == (3 if denied else 0), client + " exit")
        return None if denied else json.loads(result.stdout)

    def restart(self, **override):
        stop(self.api)
        self.api = self.spawn([*SERVICE, "api", "--port", str(self.port)], self.service_env | override)
        wait_for(lambda: self.raw("/health/live")[0] == 200, self.api)
        self.receipts.append(dict(api=self.api.pid, db_available=not override))

    def worker(self, pattern=None, hold=False):
        if pattern:
            marker = self.local / f"event-{len(self.receipts)}-{self.name}.json"
            process = self.spawn([PYTHON, "-IB", Path(__file__).with_name("fault.py"), marker,
                                  "hold" if hold else "exit", json.dumps(pattern)])
        else:
            process = self.spawn([*SERVICE, "worker"])
        self.active.append(process)
        self.receipts.append(dict(worker=process.pid, signal=pattern, hold=hold))
        if pattern:
            wait_for(marker.exists, process if hold else None)
            if not hold:
                require(process.wait(timeout=10) == 86, "worker fault not reached")
            self.receipts.append(dict(interrupt=json.loads(marker.read_text())))
        return process

    def settle(self):
        wait_for(lambda: self.sql("SELECT count(*) n FROM jobs WHERE state IN "
                                  "('ready','running','recovering')")[0]["n"] == 0)
        self.stop_workers()
        return self.snapshot()

    def stop_workers(self):
        for process in self.active:
            stop(process)
        self.active.clear()

    def sql(self, query, params=()):
        cursor = self.db.execute(query, params)
        return cursor.fetchall() if cursor.description else []

    def journal(self):
        journal = self.data / "journal.jsonl"
        return [json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []

    def snapshot(self):
        state = {table: self.sql("SELECT * FROM " + table + " ORDER BY " + order) for table, order in (
            ("investigations", "job"), ("jobs", "job,revision"), ("actions", "job,revision,step"),
            ("attempts", "reserved_at,seq"), ("reports", "job,revision"), ("views", "requested_at"),
            ("requests", "request_key,caller_id"), ("audit", "at"),
        )}
        state["checkpoints"] = self.sql("SELECT thread_id,checkpoint_id FROM checkpoints ORDER BY 1,2")
        state["source"] = self.journal()[self.offset:]
        self.receipts.append({"snapshot": state})
        return state

    def begin(self, name, **settings):
        self.stop_workers()
        self.sql("TRUNCATE investigations,actions,attempts,requests,jobs,views,reports,audit,"
                 "checkpoints,checkpoint_writes,checkpoint_blobs,heartbeats")
        self.sql("UPDATE recovery_settings SET accepting=true,enabled=true")
        self.name, self.offset, self.receipts = name, len(self.journal()), []
        self.choose()
        self.receipts.append(dict(config=self.config(**settings)))
        if name != "operations":
            # Hold the queue during admission checks. The OPS test uses actual daemon heartbeats.
            self.sql("INSERT INTO heartbeats(worker) VALUES('held-for-interruption')")

    def raw(self, path, body=None, caller=DASH, key=None, project=None, extra=(), discard=False):
        method = "POST" if body is not None else "GET"
        client = HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            client.putrequest(method, path)
            if caller:
                client.putheader("Authorization", "Bearer " + self.tokens.get(caller, "unknown"))
            if key:
                client.putheader("Idempotency-Key", key)
            if project:
                client.putheader("X-Analyzer-Project", project)
            for name, value in extra:
                client.putheader(name, value)
            data = None
            if body is not None:
                data = body if isinstance(body, bytes) else json.dumps(body).encode()
                client.putheader("Content-Type", "application/json")
                client.putheader("Content-Length", str(len(data)))
            client.endheaders(data)
            if discard:
                return
            response = client.getresponse()
            wire = response.read().decode()
            self.safe(wire)
            return response.status, json.loads(wire)
        finally:
            client.close()

    def call(self, path=BASE, body=None, *, expected=200, **options):
        reply = self.raw(path, body=body, **options)
        method = "get" if body is None else "post"
        with self.lock:
            self.receipts.append(dict(method=method, path=path, body=str(body).replace("private-canary", "-"),
                                      options=options, reply=reply))
        if options.get("discard"):
            return
        code, response = reply
        canonical = path.partition("?")[0]
        canonical = re.sub(f"^{BASE}/[^/]+", BASE + "/{investigation_id}", canonical)
        canonical = re.sub(r"/revisions/[^/]+/report$", "/revisions/{revision}/report", canonical)
        require(code in ((expected,) if isinstance(expected, int) else expected), f"{path} {code} vs {expected}")
        validate_response(self.schema, canonical, method, code, response)
        return response if isinstance(expected, int) else reply

    def submit(self, key="first", target=TARGET, caller=CI, expected=202, **opts):
        return self.call(body=target, key=key, caller=caller, expected=expected, **opts)

    def report(self, job, revision=1, project=A, **opts):
        return self.call(f"{BASE}/{job}/revisions/{revision}/report", project=project, **opts)

    def revise(self, job, key="next", project=A, expected=202, **opts):
        return self.call(f"{BASE}/{job}/revisions", REVISE, key=key, project=project, expected=expected, **opts)
