"""Seal a single study, run anonymous trials, and audit completion without revealing holdout scores."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, ExitStack
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import sqlite3
import subprocess
import sys
import threading
from time import time

from rp_analyzer_agent.understanding.contract import Visible, approve_payload, canonical, digest, select
from rp_analyzer_agent.understanding.dispatch import connect, stopped
from rp_analyzer_agent.understanding.provider import MODEL, SDK, TIMEOUT, CONFIG, prompt, request_body

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FAMILIES = ("J02", "J03", "J19", "J12")
SPLITS = {"dev": 3, "pilot": 1, "confirm": 8}
PARALLEL = 6


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def order():
    """Interleave families and alternate arm precedence across paired views."""
    rng = random.Random(31001)
    result = []
    for split, n in SPLITS.items():
        events = {}
        for family in FAMILIES:
            events[family] = rng.sample(range(1, n+1), n)
        for index in range(n):
            pairs = list(FAMILIES)
            rng.shuffle(pairs)
            for rep in range(1, 4 if split == "confirm" else 2):
                for shift in range(2):
                    keys = []
                    for i, family in enumerate(pairs):
                        view = ("rich", "limited")[(i+shift+index) % 2]
                        case = f"{split}-{family}-{events[family][index]:02}-{view}"
                        arms = "BC" if (i+rep+index+shift) % 2 else "CB"
                        if rep == 1:
                            keys.append([case, "A", 1])
                        keys.append([case, arms[0], rep])
                        keys.append([case, arms[1], rep])
                    result.extend(keys)
    require(len(result) == len(set(map(tuple, result))) == 544, "slot schedule")
    return result


def verified_input(admitted, row):
    path = admitted/"inputs"/(row["case_id"]+".json")
    v = Visible.model_validate_json(path.read_bytes())
    require(digest(v.model_dump()) == row["input_sha256"] == fingerprint(path), "input identity")
    selected, _, gaps = select(v)
    require(set(gaps) <= {"truncated"}, "unreviewed context")
    approve_payload(v)
    approve_payload(selected)
    return v, selected


def inventory(admitted):
    with (admitted/"inputs.csv").open(encoding="utf-8-sig", newline="") as fp:
        rows = list(csv.DictReader(fp))
    pins = {row["case_id"]: row for row in rows}
    require(len(rows) == len(pins) == 96 and set(pins) == {case for case, _, _ in order()}, "case inventory")
    return pins


def freeze(admitted, output, expected, pin):
    from importlib.metadata import version
    from zipfile import ZipFile
    import rp_analyzer_agent

    def git(*arguments):
        return subprocess.check_output(["git", *arguments], cwd=ROOT, text=True).strip()
    require(git("rev-parse", "HEAD") == expected and not git("status", "--porcelain"), "dirty build")
    require(fingerprint(admitted/"inputs.csv") == pin, "changed inventory")
    require(version("google-genai") == SDK and sys.version_info[:2] == (3, 12), "runtime identity")
    wheel, = (ROOT/"dist").glob("*.whl")
    package = Path(rp_analyzer_agent.__file__).resolve().parent
    require(package.parent.name == "site-packages", "expected installed package")
    with ZipFile(wheel) as archive:
        paths = {p.relative_to(ROOT/"src").as_posix(): p
                 for p in (ROOT/"src/rp_analyzer_agent").rglob("*.py")}
        require({n for n in archive.namelist() if not n.endswith("/") and ".dist-info/" not in n}
                == paths.keys(), "wheel contents")
        for name, path in paths.items():
            require(path.read_bytes() == archive.read(name) == (package.parent/name).read_bytes(), "wheel bytes")
    cases = inventory(admitted)
    selected, payloads = {}, {}
    for name, row in cases.items():
        _, v = verified_input(admitted, row)
        selected[name] = digest(v.model_dump())
        b, c = (request_body(arm, v) for arm in "BC")
        require(b["contents"] == c["contents"] and b["generationConfig"] == c["generationConfig"]
                and prompt("C").startswith(prompt("B")), "unexpected arm difference")
        payloads[name] = dict(B=digest(b), C=digest(c))
    ev = HERE/"evaluation"
    profile = ev/"PROTOCOL.md"
    sources = {p.relative_to(ev).as_posix(): fingerprint(p) for p in [*ev.rglob("*.py"), profile]}
    plan = dict(tested_sha=expected, wheel_sha256=fingerprint(wheel), lock_sha256=fingerprint(ROOT/"uv.lock"),
                inventory_sha256=pin, scorer_sha256=digest(sources), profile_sha256=fingerprint(profile),
                model_revision=MODEL, sdk=SDK, timeout=TIMEOUT, concurrency=PARALLEL, settings=CONFIG,
                system={arm: digest(prompt(arm)) for arm in "BC"}, selection=selected, payloads=payloads,
                schedule=order(), python=sys.version.split()[0], scope="public-synthetic",
                stop="identity, accounting, dispatch, transport, HTTP, authorization or installation fault")
    config = digest(plan)
    permission = dict(study=config, entries={
        digest([config, name, arm, rep]): [cases[name]["input_sha256"], arm, payloads[name][arm]]
        for name, arm, rep in plan["schedule"] if arm != "A"})
    if output.exists():
        require(fingerprint(output/"study.json") == config
                and fingerprint(output/"permitted.json") == digest(permission), "frozen study mismatch")
    else:
        output.mkdir(mode=0o700)
        (output/"rows").mkdir()
        (output/"study.json").write_bytes(canonical(plan))
        (output/"permitted.json").write_bytes(canonical(permission))
        with closing(connect(output/"trials.db")):
            pass
    print(json.dumps({k: plan[k] for k in ("tested_sha", "inventory_sha256", "scorer_sha256",
          "profile_sha256", "model_revision", "wheel_sha256")} | dict(selection=digest(selected), study=config)),
          flush=True)
    return cases, plan, config, digest(permission)


def filename(output, case, arm, rep):
    return output/"rows"/f"{case}.{arm}.{rep}.json"


def status(output):
    with closing(sqlite3.connect((output/"trials.db").resolve().as_uri()+"?mode=ro", uri=True)) as db:
        states = db.execute("SELECT state,count(*) FROM sends GROUP BY state").fetchall()
        stops = db.execute("SELECT reason,stamp FROM stops").fetchall()
        usage = db.execute("""SELECT sum(json_extract(receipt,'$.total_tokens')),
                           sum(json_extract(receipt,'$.total_tokens') IS NULL) FROM sends""").fetchone()
    print(json.dumps(dict(completed=len(list((output/"rows").glob("*.json"))),
                          states=dict(states), stops=stops, tokens=usage[0], unknown=usage[1])), flush=True)


def resume_available(output, config):
    # Only a manually reviewed transient pause can be lifted. No existing debit is deleted.
    with closing(connect(output/"trials.db")) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM stops WHERE config=?", (config,)).fetchone()
        require(row and row["reason"] in ("http_error", "delivery_unknown"), "non-resumable pause")
        delay = 60
        for record, in db.execute("SELECT receipt FROM sends WHERE config=? AND receipt IS NOT NULL", (config,)):
            receipt = json.loads(record)
            if receipt["reason"] == "http_error":
                require(receipt["http_status"] in (429, 500, 502, 503, 504), "authorization or profile change")
                delay = max(delay, int(receipt.get("retry_after") or "0"))
        require(time() > row["stamp"] + delay, "cooldown")
        with (output/"resumes.jsonl").open("a") as f:
            f.write(json.dumps(dict(row) | dict(at=time()))+"\n")
        db.execute("DELETE FROM stops WHERE config=?", (config,))
        db.commit()


def run(admitted, output, cases, plan, config, permission, profile, deterministic=False):
    import fcntl
    lease = (output/"scheduler.lock").open("a")
    fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if not deterministic:
        require(profile and os.getenv("M31_EXPERIMENT") == "public-synthetic", "explicit local study required")
        values = {k: v.strip().strip("'\"") for k, v in (line.split("=", 1) for line in profile.read_text().splitlines()
                  if line.startswith(("GEMINI_MODEL=", "GEMINI_API_KEY=")))}
        require(values.get("GEMINI_MODEL") == MODEL and values.get("GEMINI_API_KEY"), "model profile")
    workers = threading.local()
    halt = threading.Event()
    children = []
    blocked = [admitted.parent, admitted.parent.parent/"producer", HERE, output/"rows", output/"study.json"]
    if profile:
        blocked.append(profile)
    fence = "(version 1)(allow default)(deny file-read* " + " ".join(
        f"(subpath {json.dumps(str(path.resolve()))})" for path in blocked) + ")"

    def worker(arm):
        group = "local" if arm == "A" else "provider"
        if not hasattr(workers, group):
            env = {"PATH": os.environ["PATH"]}
            if arm != "A":
                env.update(M31_STUDY_HOME=str(output), M31_EXPERIMENT="public-synthetic",
                           M31_GEMINI_KEY=values["GEMINI_API_KEY"], M31_GRANT_PIN=permission)
            proc = subprocess.Popen(["/usr/bin/sandbox-exec", "-p", fence, sys.executable, "-IB", "-m",
                                    "rp_analyzer_agent.understanding", "--anonymous"],
                                    cwd=output, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL)
            setattr(workers, group, proc)
            children.append(proc)
        return getattr(workers, group)

    def one(slot):
        case, arm, rep = slot
        path = filename(output, *slot)
        proof = digest([config, *slot])
        if path.exists():
            saved = json.loads(path.read_bytes())
            require(saved["proof"] == proof and saved["study_sha256"] == config, "existing result mismatch")
            return
        if arm != "A" and (deterministic or halt.is_set() or stopped(output/"trials.db", config)):
            return
        row = cases[case]
        visible, selected = verified_input(admitted, row)
        require(digest(selected.model_dump()) == plan["selection"][case], "selection changed")
        request = dict(config=config, proof=proof, visible=visible.model_dump(), arm=arm)
        proc = worker(arm)
        proc.stdin.write(canonical(request)+b"\n")
        proc.stdin.flush()
        result = json.loads(proc.stdout.readline())
        if result["halt"]:
            halt.set()
        if arm != "A" and not result["calls"]:
            if result["halt"]:
                print("Paused before dispatch", result["reason"], flush=True)
            return
        result.update(case_id=case, arm=arm, rep=rep, proof=proof, tested_sha=plan["tested_sha"], study_sha256=config,
                      input_sha256=row["input_sha256"], gold_sha256=row["gold_sha256"])
        if arm != "A":
            require(result["request_sha256"] == plan["payloads"][case][arm], "payload mismatch")
        temp = path.with_suffix(".partial")
        temp.write_bytes(canonical(result))
        temp.replace(path)
        if result["halt"]:
            print("Paused", result["reason"], result.get("http_status"), flush=True)

    try:
        with ThreadPoolExecutor(PARALLEL) as pool:
            for split in SPLITS:
                slots = [k for k in plan["schedule"] if k[0].startswith(split+"-")]
                list(pool.map(one, slots))
                status(output)
    finally:
        for child in children:
            child.stdin.close()
            child.wait(timeout=30)
        lease.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["freeze", "status", "run", "resume", "local"])
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--admitted", type=Path)
    parser.add_argument("--tested")
    parser.add_argument("--inventory")
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--study")
    args = parser.parse_args()
    os.umask(0o077)
    root = args.out.resolve()
    if args.mode == "status":
        return status(root)
    if args.mode != "freeze":
        require(root.exists() and (root/"trials.db").exists(), "existing ledger required")
    context = freeze(args.admitted, root, args.tested, args.inventory)
    if args.mode != "freeze":
        require(args.study == context[2], "pin acknowledged study")
        if args.mode == "resume":
            resume_available(root, args.study)
        run(args.admitted, root, *context, args.profile, deterministic=args.mode == "local")


if __name__ == "__main__":
    main()
