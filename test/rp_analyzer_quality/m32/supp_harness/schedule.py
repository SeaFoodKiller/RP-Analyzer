"""Consume complete recorded repetitions. No provider dispatch, retries or rescoring."""

import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import os
import secrets
from pathlib import Path
import subprocess
import sys
import time

from ...m30.demo import ROOT, check
from .__main__ import load, proposal


def ready(root: Path, arm: str, rep: int, examples: list[str]) -> bool:
    source = "C0" if arm == "Cblind" else arm
    provider = root / "provider"
    if not all((provider / source / str(rep) / (key + ".json")).is_file() for key in examples):
        return False
    for key in examples:
        proposal(provider, arm, rep, key)
    return True


def run_group(lab: Path, root: Path, candidate: str, arm: str, rep: int) -> None:
    store = f"pg-supp-{arm.lower()}-{rep}-{secrets.token_hex(4)}"
    pg = lab / "bin/pg32"
    out = root / "harness"
    check(not (out / arm / str(rep)).exists(), "batch already exists")
    env = {"PATH": os.environ["PATH"], "TMPDIR": os.environ["TMPDIR"]}
    with (out / (store + ".log")).open("xb") as setup:
        def database(*args: str):
            subprocess.run([pg, *args, store], stdout=setup, stderr=setup, env=env, check=True)

        database()
        try:
            print(arm, rep, "started", flush=True)
            with (out / f"{arm}-{rep}.log").open("xb") as log:
                subprocess.run([sys.executable, "-B", "-m", __package__, "--lab", lab, "--root", root,
                                "--arm", arm, "--rep", str(rep), "--candidate", candidate, "--store", store],
                               cwd=ROOT, env=env, stdout=log, stderr=log, check=True)
        finally:
            database("--cleanup")
    print(arm, rep, "sealed and cleaned", flush=True)


def schedule(lab: Path, root: Path, candidate: str, workers: int, seconds: int) -> None:
    rows = load(lab.parent / "proof/confirmation/trials.json")
    examples = sorted({t["example"] for t in rows})
    check(len(examples) == 24, "wrong sample count")
    due = time.monotonic() + seconds
    pending = [(arm, rep) for rep in range(1, 4) for arm in ("C0", "C", "Cblind")]
    running = set()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while pending or running:
            for arm, rep in pending.copy():
                if len(running) >= workers:
                    break
                if ready(root, arm, rep, examples):
                    running.add(pool.submit(run_group, lab, root, candidate, arm, rep))
                    pending.remove((arm, rep))
            if running:
                done, running = wait(running, return_when=FIRST_COMPLETED, timeout=3)
                for future in done:
                    future.result()
            elif time.monotonic() >= due:
                raise TimeoutError("incomplete recordings")
            else:
                time.sleep(3)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab", required=True, type=Path)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--workers", type=int, choices=range(1, 10), default=4)
    parser.add_argument("--seconds", type=int, default=3600)
    args = parser.parse_args()
    os.umask(0o077)
    schedule(args.lab.resolve(), args.root.resolve(), args.candidate, args.workers, args.seconds)
