"""Publish an admitted, sealed study, verify it without repair, or keep the exporter off."""

import argparse
import fcntl
import json
import os
from pathlib import Path
from time import monotonic, time_ns

from rp_analyzer_quality.m31.telemetry.publish import MissingObservation, canonical, digest, require
from .collect import LocalPhoenix, reconcile
from .project import read, study


def last_record(path: Path) -> dict:
    return json.loads(path.read_bytes().splitlines()[-1]) if path.exists() and path.stat().st_size else {}


def append(path: Path, event: dict) -> None:
    with path.open("ab") as stream:
        stream.write(canonical(event) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())


def deliver(plan: dict, directory: Path, key: Path, mode: str = "off", client_type=LocalPhoenix) -> dict:
    """Never replay the business job. Require GET-only verification after lost acknowledgements."""
    identity = digest(plan)
    summary = dict(mode=mode, batch=identity, runs=len(plan["rows"]),
                   spans=sum(len(r["spans"]) for r in plan["rows"]))
    if mode == "off":
        return dict(summary, reads=0, writes=0)
    require(mode in {"publish", "verify"}, "unknown mode")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not directory.stat().st_mode & 0o077, "private receipts required")
    with (directory / "lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest = directory / "batch"
        if not manifest.exists():
            require(mode == "publish", "missing study lock")
            with manifest.open("x") as stream:
                stream.write(identity)
        require(manifest.read_text() == identity, "source changed")
        dispatch, history = directory / "dispatch.ndjson", directory / "outcomes.ndjson"
        pending = last_record(dispatch).get("intent")
        if pending and mode == "publish":
            result = last_record(history)
            require(result.get("mode") == "verify" and result.get("pending") == pending and
                    result.get("error") == MissingObservation.__name__, "uncertain receipt, verify first")
        client = client_type(key, directory, mode)
        start, started = time_ns(), monotonic()
        try:
            index = reconcile(client, plan)
            require(digest(plan) == identity, "projection changed")
            if pending and mode == "verify":
                append(dispatch, dict(reconciled=pending))
            saved = directory / "index.json"
            if saved.exists():
                require(read(saved) == index, "Phoenix identity drift")
            else:
                saved.write_bytes(canonical(index))
            summary.update(status="verified", dataset=index["dataset"], version=index["version"],
                           experiments=sorted({r["experiment"] for r in index["runs"]}),
                           run_scores=sum(len(r["results"]) for r in index["runs"]),
                           span_annotations=sum(len(r["annotations"]) for r in index["runs"]))
        except Exception as error:
            summary.update(status="incomplete", error=type(error).__name__, pending=pending)
            raise
        finally:
            summary.update(reads=client.reads, writes=client.writes, continuations=client.continuations,
                           start_ns=start, end_ns=time_ns(), elapsed_ms=round((monotonic() - started) * 1000))
            append(history, summary)
        return summary


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("trials", "scores", "receipts", "key"):
        parser.add_argument("--" + name, type=Path, required=name in ("trials", "scores"))
    for name in ("lane", "candidate", "pack"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--mode", choices=("off", "publish", "verify"), default="off")
    args = parser.parse_args()
    require(args.mode == "off" or args.receipts and args.key, "missing exporter settings")
    projection = study(read(args.trials), read(args.scores), args.lane, args.candidate, args.pack)
    print(json.dumps(deliver(projection, args.receipts, args.key, args.mode), sort_keys=True))
