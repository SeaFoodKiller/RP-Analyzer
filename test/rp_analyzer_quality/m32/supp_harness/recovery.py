"""Preserve stopped investigations and pair only missing results with fresh isolated runs."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import re

from rp_analyzer_agent.service import trace

from ...m30.demo import check, write
from ..harness.source import replay_attempts
from .__main__ import load, proposal
from .verify import BASELINE, REPEATS, WORKER, journal, recording


def retain(path: Path, data) -> None:
    if path.exists():
        check(load(path) == data, "prior receipt changed")
    else:
        write(path, data)


def first_failure(root: Path, batch: Path, candidate: str) -> dict:
    binding = load(batch / "binding.json")
    arm, rep = batch.parent.name, int(batch.name)
    check(binding == dict(arm=arm, rep=rep, candidate=candidate, model_requests=0,
                          prior_sha256=BASELINE, worker_sha256=WORKER), "wrong initial run")
    log = batch / "process.log"
    match = re.search(r"RuntimeError: worker (failed|stopped) ([A-Z_]+)$", log.read_text().strip())
    check(match, "unexpected interruption type")
    status, reason = match.groups()
    missing, = [f for f in batch.glob("*/trace") if not (f.parent / "trial.json").exists()]
    case = missing.parent
    check(not any((case / name).exists() for name in ("stages.json", "result.json", "proposal.json"))
          and not any((case / "audit").iterdir()), "unexpected publication or analysis")
    admission = load(case / "receipt.json")
    attempts = replay_attempts(root.parent / "private/producer/first/inputs")
    index, = [i for i, a in enumerate(attempts, 1)
              if (a.launch_id, a.failed_item_id) == (admission["launch_id"], admission["failed_item_id"])]
    example = attempts[index - 1].example
    _, source = proposal(root / "provider", arm, rep, example)
    spans = trace.events(missing)
    event, = [e for e in spans if e["name"] == "investigation.execute"]
    attrs = event["attrs"]
    check(attrs["reason"] == reason and attrs["decision"] == "STOP" and event["end_ns"]
          and attrs["investigation"] == trace.alias((missing / "aliases.key").read_bytes(),
                                                   "investigation", admission["investigation_id"])
          and all(e["name"] not in ("propose", "publish", "authorized_readback") for e in spans),
          "unexpected trace or terminal reason")
    row = dict(arm=arm, rep=rep, example=example, ordinal=index,
               mode=attrs["mode"], model_mode="recorded", worker_model_mode=attrs["model_mode"],
               terminal_status=status.upper(), reason=reason, trace_dir=str(missing),
               execution=attrs["execution"], readback=None, published=None, report_version=None,
               proposal_sha256=source, proposal_applied=False, stages=None,
               elapsed_ms=None, worker_elapsed_ns=attrs["elapsed_ns"], trace_start_ns=event["start_ns"],
               trace_end_ns=event["end_ns"], admission=admission,
               receipt_sha256=sha256((case / "receipt.json").read_bytes()).hexdigest(),
               process_log_sha256=sha256(log.read_bytes()).hexdigest())
    retain(case / "failure.json", row)
    return row


def prefix(root: Path, batch: Path, candidate: str, attempts: list) -> tuple[list[dict], dict]:
    check(not (batch / "trials.json").exists(), "batch already sealed")
    failed = first_failure(root, batch, candidate)
    done = {}
    for entry in batch.glob("*/trial.json"):
        row = load(entry)
        check((row["arm"], row["rep"]) == (failed["arm"], failed["rep"]), "wrong trial")
        journal(row, batch, True)
        recording(root / "provider", row)
        check(row["example"] not in done, "duplicate sealed trial")
        done[row["example"]] = row
    check(len(done) + 1 == failed["ordinal"], "inconsistent prefix")
    return [done[a.example] for a in attempts[:len(done)]], failed


def first_pass(batch: Path, trials: list[dict], failed: dict) -> dict:
    paired, = [t for t in trials if t["example"] == failed["example"]]
    check(paired["execution"] != failed["execution"]
          and all(paired[k] == failed[k] for k in ("arm", "rep", "proposal_sha256", "mode")),
          "diagnostic rerun not matched")
    before = [failed if t["example"] == failed["example"] else t for t in trials]
    retain(batch / "first-pass.json", before)
    return dict(arm=failed["arm"], rep=failed["rep"], ordinal=failed["ordinal"], example=failed["example"],
                reason=failed["reason"], first_execution=failed["execution"],
                diagnostic_execution=paired["execution"], proposal_sha256=failed["proposal_sha256"])


def collect(root: Path, candidate: str, final: bool) -> None:
    failures, pairs = [], []
    for arm, rep in REPEATS:
        directory = root / "harness" / arm / str(rep)
        if not (directory / "process.log").stat().st_size:
            continue
        row = first_failure(root, directory, candidate)
        print(arm, rep, row["ordinal"], row["terminal_status"], row["reason"], flush=True)
        failures.append(row)
        if final:
            pairs.append(first_pass(directory, load(directory / "trials.json"), row))
    if final:
        check(len({row["execution"] for row in failures}) == len(failures), "repeated original")
        retain(root / "harness/failures.json", failures)
        retain(root / "harness/first-pass-map.json", pairs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--final", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    collect(args.root.resolve(), args.candidate, args.final)
