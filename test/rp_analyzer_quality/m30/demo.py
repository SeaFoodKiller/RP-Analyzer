"""One local exercise. All SQL commands target a newly created disposable instance."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import shlex
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

import psycopg
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
PY = sys.executable
SERVICE = [PY, "-IB", "-m", "rp_analyzer_agent.service"]
SOURCE = [PY, "-BS", "-m", "test.rp_analyzer_quality.m30.data"]
CLEAN = {"PATH": os.environ["PATH"]}
CI = "ANALYZER_CI_CALLER"
BACKEND = "ANALYZER_DASHBOARD_CALLER"


def check(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def until(probe, seconds=60):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            if observed := probe():
                return observed
        except ConnectionRefusedError:
            pass
        time.sleep(.1)
    raise TimeoutError("Expected local event did not occur")


def stop(process):
    if process.poll() is None:
        process.kill()
    process.wait(timeout=10)


def write(path, data):
    path.write_text(json.dumps(data, sort_keys=True, default=str, indent=2) + "\n")


def run(args, out, stack):
    temp = Path(stack.enter_context(TemporaryDirectory()))
    log = stack.enter_context((out / "process.log").open("wb"))

    def start(command, env, cwd=temp):
        child = subprocess.Popen(command, env=env, cwd=cwd, stdout=log, stderr=log)
        stack.callback(stop, child)
        return child

    def execute(command, env, cwd=temp):
        return subprocess.check_output(command, env=env, cwd=cwd, stderr=log, timeout=45, text=True)

    def record(name, data):
        write(out / (name + ".json"), data)
        print(name, json.dumps(data, default=str), flush=True)

    settings = json.loads((ROOT / "examples/m30/bindings.json").read_text())
    settings.pop("example_only")
    settings.update(lease_seconds=2, heartbeat_seconds=10)
    keys = {x["credential_ref"]: secrets.token_hex(24) for group in ("projects", "callers") for x in settings[group]}
    alias, launch, item = "clearing-lab", 10562, 89731
    if args.live or args.local_admin_s1:
        # One operator-pinned local synthetic sample. Check the chosen account before any job.
        from rp_analyzer_agent.adapters.reportportal.access import LocalGET
        alias = "local-sample"
        project = os.environ["M30_PROJECT"]
        reader = os.environ["M30_READER"]
        launch, item = int(os.environ["M30_LAUNCH"]), int(os.environ["M30_ITEM"])
        value = Path(os.environ["M30_READER_FILE"]).read_text().strip()
        who = LocalGET(value)("/api/users", 5)
        user = who.get("body", {})
        allowed = (user.get("userId") == reader and user.get("userRole") == "USER" and
                   user.get("assignedProjects", {}).get(project, {}).get("projectRole") == "MEMBER")
        record("membership", dict(method="GET", path="/api/users", http=who["status"], ordinary=allowed,
                                  local_admin_s1=args.local_admin_s1))
        sample = None
        if args.local_admin_s1:
            check(user.get("userId") == reader and user.get("userRole") == "ADMINISTRATOR"
                  and user.get("assignedProjects", {}).get(project, {}).get("projectRole") == "PROJECT_MANAGER"
                  and project == reader + "_personal", "M2 local administrator only")
            sample = dict(launch_id=launch, failed_item_id=item, launch_uuid=os.environ["M30_LAUNCH_UUID"],
                          item_uuid=os.environ["M30_ITEM_UUID"])
        else:
            check(allowed, "Ordinary authorized project reader required")
        settings["projects"] = [dict(project=alias, binding_id="local-sample-v1", rp_project=project,
            reader_id=reader, local_admin_sample=sample, credential_ref="M30_READER_TOKEN", instance="local-rp-2607",
            environment=os.environ["M30_ENVIRONMENT"], origin="http://rp-2607.localhost:18080")]
        settings["callers"] = settings["callers"][:2]
        for caller in settings["callers"]:
            caller["grants"] = {alias: caller["grants"]["clearing-lab"]}
        keys = {CI: keys[CI], BACKEND: keys[BACKEND], "M30_READER_TOKEN": value}
    else:
        fixture = temp / "fixture"
        execute([*SOURCE, "prepare", fixture], CLEAN, ROOT)
        execute([*SOURCE, "verify", fixture], CLEAN, ROOT)
        start([*SOURCE, "serve", fixture], CLEAN | {k: v for k, v in keys.items() if k.startswith("RP_")}, ROOT)
        until((fixture / "ready.json").exists)
        source = json.loads((fixture / "ready.json").read_text())
        record("input", {"bundle": sha256((fixture / "bundle.json").read_bytes()).hexdigest()})
        for project in settings["projects"]:
            project["origin"] = f"http://127.0.0.1:{source['port']}"

    registry = temp / "registry.json"
    write(registry, settings)
    pg = temp / "pg"
    setup = ["sh", HERE / "postgres.sh"]
    subprocess.run([*setup, pg], check=True, stdout=log, stderr=log)
    stack.callback(subprocess.run, [*setup, "--cleanup", pg], check=True)
    login = dict(pair.split("=", 1) for pair in (pg / "pg.env").read_text().split()[1:])
    service = CLEAN | login | keys | {"ANALYZER_CONFIG": str(registry)}
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    api = [*SERVICE, "api", "--port", str(port)]
    permissions = temp / "decision.json"
    write(permissions, {alias: ["lookup", "report", "revise"]})
    client = CLEAN | {"ANALYZER_URL": url}
    ci = client | {CI: keys[CI]}
    backend = client | {BACKEND: keys[BACKEND], "DASHBOARD_GRANTS": str(permissions)}
    params = ["--project", alias, "--launch", str(launch), "--item", str(item)]

    def command(name):
        return json.loads(execute([*SERVICE, name], service))

    def example(name, *extra):
        return json.loads(execute([PY, "-B", "-m", "examples.m30." + name, *params, *extra],
                                  ci if name == "ci" else backend, ROOT))

    def probe(path, expected=200):
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET", path)
            return conn.getresponse().status == expected
        finally:
            conn.close()

    command("init")
    db = stack.enter_context(psycopg.connect(host="127.0.0.1", port=login["PGPORT"],
        dbname=login["PGDATABASE"], user=login["PGUSER"], password=login["PGPASSWORD"],
        autocommit=True, row_factory=dict_row))

    def rows(sql):
        return db.execute(sql).fetchall()

    def jobs():
        return rows("""SELECT j.job,j.revision,state,reason,j.generation,admitted_at,deadline,used,
                       checkpoint_id,r.report_id FROM jobs j LEFT JOIN reports r USING(job,revision)
                       ORDER BY revision""")

    def completed():
        row = jobs()[-1]
        check(row["state"] not in ("expired", "stopped", "failed"), str(row["reason"]))
        return row["state"] == "committed"

    server = start(api, service)
    worker = start([*SERVICE, "worker"], service)
    until(lambda: probe("/health/ready"))
    check(probe("/docs"), "Swagger")
    if args.serve:
        path = temp / "clients.env"
        path.write_text("".join(f"export {key}={shlex.quote(value)}\n" for key, value in (ci | backend).items()
                                if key != "PATH"))
        print(f"Swagger {url}/docs\nClient shell: . {path}\nPress Ctrl-C to stop and clean up.", flush=True)
        while worker.poll() is None and server.poll() is None:
            time.sleep(1)
        raise RuntimeError("Unexpected exit")

    receipt = example("ci", "--key", "initial")
    check(receipt["http"] == 202 and receipt["body"]["status"] == "QUEUED", "durable admission")
    record("admission", receipt)
    replay = example("ci", "--key", "initial")
    check(replay["http"] == 200 and replay["body"]["investigation_id"] == receipt["body"]["investigation_id"],
          "key replay")
    record("replay", replay)
    until(completed, 125)
    stop(server)
    server = start(api, service)
    until(lambda: probe("/health/ready"))
    first = example("dashboard")
    check(first["report_id"] == jobs()[0]["report_id"], "first report")
    record("first", first)
    record("first-counts", rows("""SELECT (SELECT count(*) FROM requests) requests,
        (SELECT count(*) FROM jobs) jobs,(SELECT count(*) FROM reports) reports,
        (SELECT count(*) FROM actions) actions,(SELECT count(*) FROM attempts) attempts,
        (SELECT count(*) FROM views) views""")[0])
    if not (args.live or args.local_admin_s1):
        ruby = json.loads(execute(["ruby", "examples/m30/lookup.rb"], ci, ROOT))
        curl = json.loads(subprocess.run(["curl", "-q", "--noproxy", "*", "--fail", "-sS", "-H", "@-",
            url + "/api/v1/investigations?project=clearing-lab&launch_id=10562&failed_item_id=89731"],
            input="Authorization: Bearer " + keys[CI] + "\n", env=CLEAN, check=True, text=True,
            stdout=subprocess.PIPE, stderr=log, timeout=10).stdout)
        check(ruby == curl and ruby["items"][0]["investigation_id"] == first["investigation_id"], "clients")
        record("ruby-curl", ruby)
    # Stop the polling process during its heartbeat grace. The next worker exits at a real checkpoint.
    stop(worker)
    child = example("dashboard", "--revise-key", "manual")
    check(child["http"] == 202 and child["body"]["revision"] == 2, "explicit revision")
    record("revision", child)
    interrupted = start([PY, "-IB", HERE / "evaluation/fault.py", temp / "hit.json", "exit",
                         json.dumps(dict(event="checkpoint", operation="items"))], service)
    check(interrupted.wait(timeout=65) == 86, "checkpoint exit")
    earlier = jobs()[-1]
    check(earlier["checkpoint_id"] and earlier["generation"] == 1 and not earlier["report_id"], "checkpoint")
    record("interrupted", earlier)
    write(out / "prefix.json", dict(
        attempts=rows("""SELECT revision,generation,seq,operation,page,purpose,path,outcome,reserved_at,saved_at
                         FROM attempts WHERE revision=2 ORDER BY seq"""),
        actions=rows("SELECT revision,step,operation,target,generation FROM actions WHERE revision=2 ORDER BY step"),
        checkpoint=rows("SELECT checkpoint_id FROM checkpoints WHERE checkpoint_id=(SELECT checkpoint_id FROM jobs WHERE revision=2)"),
        reports=rows("SELECT revision,report_id FROM reports ORDER BY revision")))
    successor = start([*SERVICE, "worker"], service)
    until(completed, 125)
    recovered = jobs()[-1]
    check(recovered["generation"] == 2 and recovered["used"] > earlier["used"]
          and recovered["deadline"] == earlier["deadline"], "same revision takeover")
    second = example("dashboard")
    for key in ("facts", "hypotheses", "limitations", "next_check", "cutoff", "outcome"):
        check(first[key] == second[key], "comparison " + key)
    check(second["report_id"] == recovered["report_id"] != first["report_id"], "revision identity")
    record("second", second)
    record("drain", command("drain"))
    check(probe("/health/ready", 503), "no new intake")
    check(example("ci", "--key", "initial")["body"]["revision"] == 1, "read old key while drained")
    check(example("dashboard", "--revision", "1") == first, "old report unaffected")
    stop(successor)
    stop(server)
    before = jobs()
    record("pause", command("pause"))
    # M2's database entry point must refuse this service database before setup.
    legacy = subprocess.run([PY, "-IB", "-m", "rp_analyzer_agent.recovery", "setup"],
                            env=CLEAN | login, cwd=temp, stdout=log, stderr=log, timeout=30)
    check(legacy.returncode != 0, "legacy refusal")
    command("init")
    start(api, service)
    until(lambda: probe("/health/live"))
    check(example("dashboard", "--revision", "1") == first and example("dashboard") == second, "same build")
    check(before == jobs(), "unchanged reports, charges and deadlines")
    record("rollback", dict(legacy_exit=legacy.returncode, same_build=True, jobs=before))
    record("resume", command("resume"))
    start([*SERVICE, "worker"], service)
    until(lambda: probe("/health/ready"))
    check(len(rows("SELECT 1 FROM reports")) == 2, "exactly one report per revision")
    for table, columns in (("attempts", "revision,generation,seq,operation,page,purpose,path,outcome,reserved_at,saved_at"),
                           ("views", "revision,operation,path,outcome,requested_at,saved_at"),
                           ("actions", "revision,step,operation,target,generation"),
                           ("audit", "operation,caller_id,outcome,request_id,job,revision")):
        write(out / (table + ".json"), rows(f"SELECT {columns} FROM {table} ORDER BY 1,2,3"))
    # Independent source reviewers can match these digests without storing a raw response.
    def fingerprint(value):
        return sha256(json.dumps(value, separators=(",", ":")).encode()).hexdigest()

    pins = rows("SELECT launch_uuid,item_uuid FROM investigations")[0]
    measurements = []
    for revision in (1, 2):
        pages = rows(f"""SELECT response FROM attempts WHERE revision={revision} AND operation='logs'
                         AND purpose='observe' AND outcome='ok' ORDER BY seq""")
        logs = [r for page in pages for r in page["response"]["content"]]
        measurements.append(dict(
            revision=revision, **{key: fingerprint(value) for key, value in pins.items()},
            ordered=fingerprint([[r["id"], r["itemId"], r["time"]] for r in logs]),
            page_sizes=[len(page["response"]["content"]) for page in pages],
            assertions=[fingerprint([r["assertion"][k] for k in ("id", "expected", "actual")])
                        for r in logs if "assertion" in r]))
    write(out / "observations.json", measurements)
    if not (args.live or args.local_admin_s1):
        journal = (fixture / "journal.jsonl").read_bytes()
        check(len(journal.splitlines()) == sum(r["used"] for r in before) + len(rows("SELECT 1 FROM views")),
              "journal accounting")
        (out / "journal.jsonl").write_bytes(journal)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="Explicit ordinary reader on approved RP sample only")
    mode.add_argument("--local-admin-s1", action="store_true", help="Owner-authorized local S1 exception only")
    mode.add_argument("--serve", action="store_true", help="Keep a local synthetic sandbox up until Ctrl-C")
    args = parser.parse_args()
    os.umask(0o077)
    out = args.out.resolve()
    out.mkdir(parents=True)
    try:
        with ExitStack() as stack:
            run(args, out, stack)
    except KeyboardInterrupt:
        if not args.serve:
            raise
    print("Disposable resources retired.")


if __name__ == "__main__":
    main()
