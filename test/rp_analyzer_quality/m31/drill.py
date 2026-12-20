"""Read four frozen failures as an ordinary member with MCS unavailable."""

import argparse
from contextlib import ExitStack
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
import time

import psycopg
from psycopg.rows import dict_row

from test.rp_analyzer_quality.m30.demo import (
    BACKEND, CI, CLEAN, HERE, PY, ROOT, SERVICE, check, stop, until, write,
)


def read_json(path):
    return json.loads(path.read_bytes())


def isolated(lab, out, stack):
    with socket.socket() as sock:
        check(sock.connect_ex(("127.0.0.1", 18931)) != 0, "Stop MCS before investigating")
    temp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
    denied = [lab.parent / "mcs", lab.parent.parent / "private", lab.parent.parent / "public",
              lab, ROOT / "test" / "rp_analyzer_quality" / "m31",
              lab.parent.parent.parent / "m31-mcs"]
    profile = "(version 1)(allow default)(deny file-read* " + " ".join(
        f"(subpath {json.dumps(str(path.resolve()))})" for path in denied) + ")"
    sandbox = ["/usr/bin/sandbox-exec", "-p", profile]
    check(subprocess.call([*sandbox, PY, "-IB", "-c",
          "import sys;sys.exit(int(any(__import__('os').access(f,4) for f in sys.argv[1:])))",
          *denied], cwd=temp, env=CLEAN) == 0, "sandbox")
    write(out/"isolation.json", dict(mcs_port_closed=True, restricted_paths=len(denied), model=False))
    log = stack.enter_context((out/"process.log").open("wb"))
    pg = temp/"pg"
    setup = ["sh", HERE/"postgres.sh"]
    subprocess.run([*setup, pg], check=True, stdout=log, stderr=log)
    stack.callback(subprocess.run, [*setup, "--cleanup", pg], check=True)
    login = dict(x.split("=", 1) for x in (pg/"pg.env").read_text().split()[1:])
    project = read_json(lab/"binding.json") | dict(log_profile="A")
    check(project["origin"] == "http://127.0.0.1:18081" and not project.get("local_admin_sample"), "scope")
    alias = project["project"]
    clients = read_json(ROOT/"examples/m30/bindings.json")["callers"][:2]
    keys = {x["credential_ref"]: secrets.token_hex(20) for x in clients}
    for client in clients:
        client["grants"] = {alias: client["grants"]["clearing-lab"]}
    registry = temp/"service.json"
    write(registry, dict(projects=[project], callers=clients, http_limit=220,
                         seconds=240, lease_seconds=4, heartbeat_seconds=30))
    service = CLEAN | login | keys | {project["credential_ref"]: (lab/"reader.key").read_text().strip(),
                                    "ANALYZER_CONFIG": str(registry)}
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    grants = temp/"grant.json"
    write(grants, {alias: ["lookup", "report", "revise"]})
    caller = CLEAN | {"ANALYZER_URL": f"http://127.0.0.1:{port}"}

    def child(cmd):
        proc = subprocess.Popen([*sandbox, *cmd], cwd=temp, env=service, stdout=log, stderr=log)
        stack.callback(stop, proc)
        return proc

    def client(name, *args):
        key = CI if name == "ci" else BACKEND
        env = caller | {key: keys[key]}
        if key == BACKEND:
            env["DASHBOARD_GRANTS"] = str(grants)
        return json.loads(subprocess.check_output(
            [PY, "-B", "-m", "examples.m30."+name, *target, *args],
            env=env, cwd=ROOT, stderr=log, timeout=50))

    def ready():
        conn = HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            conn.request("GET", "/health/ready")
            return conn.getresponse().status == 200
        finally:
            conn.close()

    check(child([*SERVICE, "init"]).wait(60) == 0, "initialize")
    db = stack.enter_context(psycopg.connect(host=login["PGHOST"], port=login["PGPORT"],
        dbname=login["PGDATABASE"], user=login["PGUSER"], password=login["PGPASSWORD"],
        autocommit=True, row_factory=dict_row))

    def rows(statement, args=()):
        return db.execute(statement, args).fetchall()

    def evidence():
        for table, columns in {
            "jobs": "job,revision,state,reason,generation,admitted_at,last_clock,deadline,used,checkpoint_id",
            "attempts": "job,revision,generation,seq,purpose,operation,page,target,outcome,reserved_at,saved_at,checksum",
            "actions": "job,revision,step,target,operation",
            "reports": "job,revision,generation,report_id,checksum",
            "views": "job,revision,outcome",
        }.items():
            write(out/(table+".json"), rows(f"SELECT {columns} FROM {table} ORDER BY 1,2"))
    stack.callback(evidence)
    child([*SERVICE, "api", "--port", str(port)])
    worker = child([*SERVICE, "worker"])
    until(ready, 60)
    locators = read_json(lab/"locators.json")
    for family in ("J02", "J03", "J19", "J12"):
        loc = locators[family]
        target = ["--project", alias, "--launch", str(loc["launch_id"]), "--item", str(loc["failed_item_id"])]
        receipt = client("ci", "--key", "initial-"+family)
        check(receipt["http"] == 202, "admission")
        job = receipt["body"]["investigation_id"]

        def complete():
            state = rows("SELECT state,reason FROM jobs WHERE job=%s ORDER BY revision DESC", (job,))[0]
            check(state["state"] not in ("expired", "failed", "stopped"), str(state))
            return state["state"] == "committed"

        until(complete, 245)
        report = client("dashboard")
        write(out/(family+".json"), report)
        check(report["failed_item_id"] == loc["failed_item_id"] and report["revision"] == 1, "original")
        actual = rows("SELECT target,used,generation FROM jobs WHERE job=%s", (job,))[0]
        check(actual["target"]["original_uuid"] == loc["item_uuid"]
              and actual["target"]["launch_uuid"] == loc["launch_uuid"], "pin")
        kinds = {f["kind"] for f in report["facts"]}
        print(family, actual["used"], sorted(kinds), report["limitations"], flush=True)
        check({"expected", "actual"} <= kinds, "comparison missing")
        if family != "J02":
            continue
        check(any(f["kind"] == "derived" and "-100 HKD" in f["summary"] for f in report["facts"]), "delta")
        check("engine_price_version" in report["limitations"], "no cause")
        stop(worker)
        check(client("dashboard", "--revise-key", "recovery")["http"] == 202, "revision")
        fault = HERE/"evaluation/fault.py"
        marker = out/"exit.json"
        trial = child([PY, "-IB", fault, marker, "exit", json.dumps({"event": "interpreted"})])
        check(trial.wait(245) == 86 and marker.is_file(), "interruption")
        prefix = rows("SELECT generation,used,deadline,checkpoint_id FROM jobs WHERE job=%s AND revision=2", (job,))[0]
        write(out/"prefix.json", prefix)
        worker = child([*SERVICE, "worker"])
        until(complete, 245)
        resumed = client("dashboard")
        write(out/"restored.json", resumed)
        latest = rows("SELECT generation,used,deadline FROM jobs WHERE job=%s AND revision=2", (job,))[0]
        check(latest["generation"] == 2 and latest["deadline"] == prefix["deadline"]
              and latest["used"] > prefix["used"] and prefix["checkpoint_id"], "continuity")
        check(resumed["facts"] == report["facts"] and resumed["limitations"] == report["limitations"]
              and resumed["report_id"] != report["report_id"], "business readback")
        check(client("ci", "--key", "initial-"+family)["body"]["revision"] == 1, "old key")
        check(client("dashboard", "--revision", "1") == report, "old report")
    check(rows("SELECT count(*) AS n FROM reports")[0]["n"] == 5, "five distinct publications")
    write(out/"contexts.json", rows("SELECT job,revision,result->'business' AS observations FROM reports"))
    print("Four original attempts plus one recovery passed", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lab", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    args.out.mkdir()
    with ExitStack() as stack:
        isolated(args.lab.resolve(), args.out.resolve(), stack)


if __name__ == "__main__":
    main()
