"""Run one arm in one fresh isolated pg32 store. No grader, model or collector."""

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile

import psycopg
from psycopg.rows import dict_row

from ...m30.demo import ROOT, check, write
from .receipts import seal
from .source import live_attempts, replay_attempts, replay_server, replies

PACK = "bc20ab469f90252ce3b9a481e13dd8cf9161f60d4a16f279573d6d340a46ec2b"


def sandbox(lab: Path, out: Path, inputs: Path | None, ports: list[int]) -> list[str]:
    with socket.socket() as sock:
        check(sock.connect_ex(("127.0.0.1", 18932)) != 0, "stop local MCS before running")
    denied = [lab, lab.parent / "public", lab.parent / "private", lab.parent / "proof",
              lab.parent.parent / "m32-mcs", lab.parent.parent / "m31-mcs", ROOT / "test", out]
    if inputs:
        denied.append(inputs.resolve())
    # Hide other worktrees, task attachments, host secrets and machine-local references.
    roots = [*denied, Path.home(), Path("/private/tmp")]
    runtime = [ROOT / "src", Path(sys.prefix), Path(sys.base_prefix).parent]
    paths = " ".join(f"(subpath {json.dumps(str(p.resolve()))})" for p in roots)
    allowed = " ".join(f"(subpath {json.dumps(str(p.resolve()))})" for p in runtime)
    network = " ".join(f'(remote tcp "localhost:{p}")' for p in ports)
    profile = (f"(version 1)(allow default)(deny file-read* file-write* {paths})"
               f"(allow file-read* {allowed})(deny network-outbound)(allow network-outbound {network})")
    cmd = ["/usr/bin/sandbox-exec", "-p", profile, sys.executable, "-IB"]
    probe = ("import os,socket,sys,errno;"
             "sys.exit(any(os.access(p,4) for p in sys.argv[1:]) or "
             "socket.socket().connect_ex(('127.0.0.1',18932)) != errno.EPERM)")
    subprocess.run([*cmd, "-c", probe, *denied], cwd="/", env={}, check=True)
    write(out / "isolation.json", dict(mcs_port_closed=True, denied_paths=len(denied),
                                      local_tcp_ports=ports, model=False))
    return cmd


def login_for(lab: Path, store: str) -> dict:
    check(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,62}", store), "bad store")
    login = dict(pair.split("=", 1) for pair in (lab / store / "pg.env").read_text().split()[1:])
    check(set(login) == {"PGHOST", "PGPORT", "PGUSER", "PGDATABASE", "PGPASSWORD"}
          and login["PGHOST"] == "127.0.0.1" and login["PGUSER"] == "analyzer_service"
          and login["PGDATABASE"] == "rp_analyzer_service", "wrong lab database")
    return login


def study(args, stack: ExitStack) -> None:
    lab, out = args.lab.resolve(), args.out.resolve()
    out.mkdir(mode=0o700)
    login = login_for(lab, args.store)
    settings = json.loads((ROOT / "examples/m30/bindings.json").read_bytes())
    wire = {}
    check(not args.fixture or (args.arm == "B" and not args.live), "fixture needs replay B")
    if args.live:
        project = json.loads((lab / "rp/binding.json").read_bytes())
        check(project["origin"] == "http://127.0.0.1:18081" and project["environment"] == "m32"
              and project["credential_ref"] == "M32_RP_READER" and not project.get("local_admin_sample"),
              "wrong project")
        token = (lab / "rp/reader.key").read_text().strip()
        attempts = live_attempts(lab, project, args.interrupt)
        mode = "live_service"
    else:
        check(not args.interrupt, "interruption is a live development control")
        attempts = replay_attempts(args.inputs)
        token = secrets.token_hex(32)
        origin, wire = stack.enter_context(replay_server(token))
        project = settings["projects"][0] | dict(environment="m32", origin=origin)
        mode = "replay_service"
    check(attempts and len({a.failed_item_id for a in attempts}) == len(attempts), "missing or reused attempt")
    project.update(lab_mode=mode, log_profile="A")
    if args.arm == "B":
        project["domain_digest"] = PACK
    if args.fixture:
        project["fixture_mode"] = True
    callers = settings["callers"][:2]
    for caller in callers:
        caller["grants"] = {project["project"]: caller["grants"]["clearing-lab"]}
    temp = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
    registry = temp / "registry.json"
    write(registry, dict(projects=[project], callers=callers, http_limit=240,
                         seconds=240, lease_seconds=4 if args.interrupt else 30, heartbeat_seconds=30))
    keys = {caller["credential_ref"]: secrets.token_hex(32) for caller in callers}
    env = login | keys | {project["credential_ref"]: token, "ANALYZER_CONFIG": str(registry)}
    ports = [int(login["PGPORT"]), int(project["origin"].rsplit(":", 1)[1])]
    cmd = sandbox(lab, out, args.inputs, ports)
    worker = Path(__file__).with_name("worker.py").read_bytes()
    log = stack.enter_context((out / "process.log").open("xb"))
    db = stack.enter_context(psycopg.connect(host=login["PGHOST"], port=login["PGPORT"], user=login["PGUSER"],
        dbname=login["PGDATABASE"], password=login["PGPASSWORD"], autocommit=True, row_factory=dict_row))
    check(not db.execute("SELECT 1 FROM pg_class WHERE relnamespace='analyzer'::regnamespace").fetchone(),
          "use a fresh pg32 store")
    trials = []
    subprocess.run([*cmd, "-", ROOT / "src", "{}", "-", "init"], cwd=temp, env=env, input=worker,
                   check=True, stdout=log, stderr=log, timeout=60)
    for index, attempt in enumerate(attempts, 1):
        if not args.live:
            wire.clear()
            wire.update(replies(attempt))
        directory = temp / secrets.token_hex(16)
        directory.mkdir()
        (directory / "trace").mkdir(mode=0o700)
        (directory / "audit").mkdir(mode=0o700)
        trial_env = env | dict(RPA_TRACE_DIR=str(directory / "trace"), M32_AUDIT_DIR=str(directory / "audit"))
        locator = json.dumps(dict(launch_id=attempt.launch_id, failed_item_id=attempt.failed_item_id))
        key = secrets.token_hex(24)
        dest = out / directory.name
        try:
            for action in (["interrupt", "recover"] if attempt.interrupt else ["run"]):
                process = subprocess.run([*cmd, "-", ROOT / "src", locator, key, action], cwd=directory,
                    env=trial_env, input=worker, stdout=log, stderr=log, timeout=265)
                check(process.returncode == (86 if action == "interrupt" else 0), "worker failed, see process.log")
        finally:
            shutil.move(directory, dest)
        trial = seal(db, dest, attempt, mode, args.arm, args.fixture)
        write(dest / "trial.json", trial)
        trials.append(trial)
        print(f"{mode} {args.arm} {index}/{len(attempts)} sealed", flush=True)
    for field in ("execution", "report_version", "example"):
        check(len({t[field] for t in trials}) == len(trials), "duplicate " + field)
    write(out / "trials.json", trials)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab", required=True, type=Path)
    parser.add_argument("--store", required=True)
    parser.add_argument("--arm", choices=("A", "B"), required=True)
    parser.add_argument("--fixture", action="store_true", help="fixed local proposal on B replay only")
    parser.add_argument("--out", required=True, type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--live", action="store_true")
    source.add_argument("--inputs", type=Path)
    parser.add_argument("--interrupt", choices=("J03", "J19"))
    os.umask(0o077)
    with ExitStack() as stack:
        study(parser.parse_args(), stack)


if __name__ == "__main__":
    main()
