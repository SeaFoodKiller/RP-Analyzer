"""Run one arm and repetition against a clean dedicated PG store. Never dispatch a model."""

import argparse
from contextlib import ExitStack
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tarfile
import tempfile

import psycopg
from psycopg.rows import dict_row

from ...m30.demo import ROOT, check, write
from ..harness.__main__ import PACK, login_for, sandbox
from ..harness.receipts import seal
from ..harness.source import Attempt, live_attempts, replay_attempts, replay_server, replies

MODEL = {"C0", "C", "Cblind"}
PACKED = {"C", "Cblind", "Drop", "Swap"}
ARMS = MODEL | PACKED | {"B0"}
INSTALL = b"""
import json, sys
from pathlib import Path
if sys.argv[4] != 'init':
    sys.path.insert(0, sys.argv[1])
    from rp_analyzer_agent.service.supplement import install
    install(json.loads(Path('proposal.json').read_bytes()))
"""


def load(path: Path):
    return json.loads(path.read_bytes())


def check_bindings(attempts: list[Attempt], prior: Path, dev: bool) -> dict:
    """The test side alone checks both archives before the child reads an RP route."""
    rows = load(prior)
    expected = 2 if dev else 24
    check(len(attempts) == len({a.failed_item_id for a in attempts}) == expected, "missing original")
    if not dev:
        check(len(rows) == 48, "incomplete frozen study")
    by_key = {}
    for a in attempts:
        refs = [r for r in rows if r["example"] == a.example]
        check(sorted(r["arm"] for r in refs) == (["B"] if dev else ["A", "B"]), "missing old trial")
        for old in refs:
            report = old["readback"]
            check(report == old["published"] and report["report_id"] == old["report_version"]
                  and old["visible"] == refs[0]["visible"]
                  and [f["text"] for f in old["visible"]["fragments"]] == a.lines
                  and (report["launch_id"], report["failed_item_id"]) == (a.launch_id, a.failed_item_id),
                  "original binding changed")
        by_key[a.example] = refs
    return by_key


def proposal(root: Path, arm: str, rep: int, example: str) -> tuple[dict, str | None]:
    if arm not in MODEL:
        return dict(arm=arm, rep=1), None
    source = "C0" if arm == "Cblind" else arm
    payload = (root / source / str(rep) / (example + ".json")).read_bytes()
    record = json.loads(payload)
    check(record.get("arm", source) == source and record.get("rep", rep) == rep
          and record.get("example", example) == example, "provider response mismatch")
    packet = {key: record[key] for key in ("visible_digest", "rules_digest", "raw")}
    meter = {key: record["meter"][key] for key in ("outcome", "template_digest")}
    return dict(**packet, meter=meter, arm=arm, rep=rep), sha256(payload).hexdigest()


def finish(directory: Path, db, attempt: Attempt, arm: str, rep: int, old: dict, response: str | None) -> dict:
    """Check stock DB identities and GET receipts before adding the supplemental stage ledger."""
    base = "B" if arm in PACKED else "A"
    trial = seal(db, directory, attempt, old[attempt.example][0]["mode"], base, False)
    proof = load(directory / "stages.json")
    check(all(isinstance(proof[field], list) for field in ("raw", "verified", "added")), "missing stages")
    for reference in old[attempt.example]:
        check(reference["visible"] == trial["visible"] and reference["seen_items"] == trial["seen_items"]
              and reference["execution"] != trial["execution"]
              and reference["report_version"] != trial["report_version"], "foreign or reused trial")
    trial.update(arm=arm, rep=rep, stages=proof, model_mode="recorded" if arm in MODEL else "off")
    if response:
        trial["proposal_sha256"] = response
    write(directory / "trial.json", trial)
    return trial


def candidate_src(temp: Path, revision: str) -> Path:
    """Use only the requested commit, even if a separate worktree changes during a long run."""
    check(re.fullmatch(r"[a-f0-9]{40}", revision), "expected pinned revision")
    archive = subprocess.check_output(["git", "archive", "--format=tar", revision, "src"], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(archive)) as files:
        files.extractall(temp, filter="data")
    src = temp / "src"
    check((src / "rp_analyzer_agent/service/supplement.py").is_file(), "supplement not installed")
    return src


def study(args, stack: ExitStack) -> None:
    lab, root = args.lab.resolve(), args.root.resolve()
    arm, rep = args.arm, args.rep
    check(rep == 1 or arm in MODEL, "invalid repeat")
    check(not args.dev or (arm == "C" and rep == 1), "development scope")
    batch = {"live": "live-t", "replay": "dev-b-1", None: "confirmation"}[args.dev]
    prior = lab.parent / "proof" / batch / "trials.json"
    inputs = lab.parent / ("public/combined/inputs" if args.dev else "private/producer/first/inputs")
    provider = root / "provider" / "dev" if args.dev else root / "provider"
    mode = "live_service" if args.dev == "live" else "replay_service"
    login = login_for(lab, args.store)
    settings = load(ROOT / "examples/m30/bindings.json")
    temp = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
    src = candidate_src(temp, args.candidate)
    wire = {}
    if args.dev == "live":
        project = load(lab / "rp/binding.json")
        origin = project["origin"]
        check(origin == "http://127.0.0.1:18081" and project["environment"] == "m32"
              and project["credential_ref"] == "M32_RP_READER" and not project.get("local_admin_sample"),
              "wrong project")
        token = (lab / "rp/reader.key").read_text().strip()
        attempts = live_attempts(lab, project, None)
    else:
        token = secrets.token_hex(32)
        origin, wire = stack.enter_context(replay_server(token))
        project = settings["projects"][0] | dict(environment="m32", origin=origin)
        attempts = replay_attempts(inputs)
        if args.dev:
            live = load(lab.parent / "proof/live-t/trials.json")
            ids = {r["example"] for r in load(prior)} - {r["example"] for r in live}
            check(len(ids) == 2, "unexpected pilot controls")
            attempts = [a for a in attempts if a.example in ids]
    old = check_bindings(attempts, prior, bool(args.dev))
    project.update(lab_mode=mode, log_profile="A")
    if arm in PACKED:
        project["domain_digest"] = PACK
    callers = settings["callers"][:2]
    for caller in callers:
        caller["grants"] = {project["project"]: caller["grants"]["clearing-lab"]}
    registry = temp / "registry.json"
    write(registry, dict(projects=[project], callers=callers, http_limit=240,
                         seconds=240, lease_seconds=30, heartbeat_seconds=30))
    keys = {caller["credential_ref"]: secrets.token_hex(32) for caller in callers}
    env = login | keys | {project["credential_ref"]: token, "ANALYZER_CONFIG": str(registry)}
    ports = [int(login["PGPORT"]), int(origin.rsplit(":", 1)[1])]
    out = root / "harness" / ("dev" if args.dev else arm) / (args.dev or str(rep))
    trials = []
    meta = out
    if args.resume:
        from .recovery import first_pass, prefix

        check(not args.dev and arm in MODEL, "resume requires a formal recorded group")
        trials, failed = prefix(root, out, args.candidate, attempts)
        meta = out / "continuation"
    meta.mkdir(mode=0o700, parents=True)
    cmd = sandbox(lab, meta, inputs, ports)
    worker = INSTALL + (Path(__file__).parents[1] / "harness/worker.py").read_bytes()
    log = stack.enter_context((meta / "process.log").open("xb"))
    db = stack.enter_context(psycopg.connect(host=login["PGHOST"], port=login["PGPORT"], user=login["PGUSER"],
        dbname=login["PGDATABASE"], password=login["PGPASSWORD"], autocommit=True, row_factory=dict_row))
    check(not db.execute("SELECT 1 FROM pg_class WHERE relnamespace='analyzer'::regnamespace").fetchone(),
          "use a fresh pg32 store")
    write(meta / "binding.json", dict(arm=arm, rep=rep, candidate=args.candidate, model_requests=0,
          prior_sha256=sha256(prior.read_bytes()).hexdigest(), worker_sha256=sha256(worker).hexdigest()))
    if args.resume:
        check(load(meta / "binding.json") == load(out / "binding.json"), "continuation drift")
        write(meta / "pending.json", dict(preserved=len(trials), diagnostic=failed["execution"],
              remaining=[a.example for a in attempts[len(trials):]]))
    subprocess.run([*cmd, "-", src, "{}", "-", "init"], cwd=temp, env=env, input=worker,
                   check=True, stdout=log, stderr=log, timeout=100)
    for index, attempt in enumerate(attempts[len(trials):], len(trials) + 1):
        if mode == "replay_service":
            wire.clear()
            wire.update(replies(attempt))
        directory = temp / secrets.token_hex(16)
        directory.mkdir()
        (directory / "trace").mkdir(mode=0o700)
        (directory / "audit").mkdir(mode=0o700)
        payload, response = proposal(provider, arm, rep, attempt.example)
        write(directory / "proposal.json", payload)
        trial_env = env | dict(RPA_TRACE_DIR=str(directory / "trace"), M32_AUDIT_DIR=str(directory / "audit"))
        locator = json.dumps(dict(launch_id=attempt.launch_id, failed_item_id=attempt.failed_item_id))
        dest = out / directory.name
        try:
            process = subprocess.run([*cmd, "-", src, locator, secrets.token_hex(24), "run"], cwd=directory,
                env=trial_env, input=worker, stdout=log, stderr=log, timeout=265)
            check(process.returncode == 0, "worker failed, see process.log")
        finally:
            (directory / "proposal.json").unlink(missing_ok=True)
            shutil.move(directory, dest)
        trials.append(finish(dest, db, attempt, arm, rep, old, response))
        print(f"{arm}/{rep} {index}/{len(attempts)} sealed", flush=True)
    for field in ("execution", "report_version", "example"):
        check(len({t[field] for t in trials}) == len(trials), "duplicate " + field)
    if args.resume:
        first_pass(out, trials, failed)
    write(out / "trials.json", trials)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab", required=True, type=Path)
    parser.add_argument("--store", required=True)
    parser.add_argument("--arm", choices=sorted(ARMS), required=True)
    parser.add_argument("--rep", type=int, choices=range(1, 4), required=True)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--dev", choices=("live", "replay"))
    parser.add_argument("--resume", action="store_true", help="keep a failed prefix and run only missing reports")
    parser.add_argument("--candidate", required=True)
    os.umask(0o077)
    with ExitStack() as stack:
        study(parser.parse_args(), stack)


if __name__ == "__main__":
    main()
