"""Opt-in M3.1 controlled service checks. One ephemeral database, one case at a time."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import traceback

from ...m30.evaluation.contract import ROOT, require
from ...m30.evaluation.harness import wait_for, write
from .checks import change_after_read, check_failure, read_scope, stale_interpretation
from .lab import LogLab
from .source import TITLE


def expired(lab):
    lab.submit()
    wait_for(lambda: lab.sql("SELECT 1 FROM jobs WHERE deadline<=clock_timestamp()"))
    lab.worker()
    saved = lab.settle()
    check_failure(lab, saved, "DEADLINE_EXCEEDED")
    require(not saved["source"] and not saved["attempts"], "no GET after expiry")


def cases():
    yield "model-resume", stale_interpretation, (), {}
    for view in ("stable", "tie", "retry", "inline", "damaged", "missing", "empty", "denied", "timeout",
                 "same_name", "conflict", "at_limit", "beyond_limit"):
        yield view, read_scope, (view,), {}
    for stage in ("resume", "publish"):
        for change in ("stable", "body", "heading", "title", "denied", "revoked"):
            yield f"{stage}-{change}", change_after_read, (stage, change), {}
        yield f"{stage}-contrary", change_after_read, (stage, "withdraw_opposition"), {}
    yield "resume-budget", change_after_read, ("resume", "low_budget"), {"http_limit": 96}
    yield "deadline", expired, (), {"seconds": 1}


def run(lab, name, check, args, settings):
    lab.begin(name, **(dict(http_limit=220, lease_seconds=3) | settings))
    status = dict(name=name, status="FAIL")
    try:
        check(lab, *args)
        snapshot = lab.check()
        job, = snapshot["jobs"]
        status.update(generation=job["generation"], worker_gets=job["used"],
                      actions=len(snapshot["actions"]), view_gets=len(snapshot["views"]),
                      publications=len(snapshot["reports"]), state=job["state"], reason=job["reason"])
        require(TITLE not in json.dumps(snapshot, default=str), "no free-text step title in SQL")
        status["status"] = "PASS"
    except Exception:
        status["failure"] = traceback.format_exc()
        lab.stop_workers()
        lab.snapshot()
    finally:
        lab.safe(json.dumps([status, lab.receipts], default=str))
        write(lab.out / (name + ".json"), dict(summary=status, receipts=lab.receipts))
    print(status, flush=True)
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--case", action="append", choices=[row[0] for row in cases()])
    args = parser.parse_args()
    os.umask(0o077)
    out = args.out.resolve()
    out.mkdir()
    plan = [row for row in cases() if not args.case or row[0] in args.case]
    root = Path(__file__).parent
    metadata = dict(tested_sha=subprocess.check_output(
        ["git", "rev-parse", "HEAD"], text=True, cwd=ROOT).strip(),
        tests={p.name: sha256(p.read_bytes()).hexdigest() for p in root.glob("*.py")},
        cases=[row[0] for row in plan], source="synthetic", model="httpx.MockTransport", results=[])
    write(out / "summary.json", metadata)
    with LogLab(out) as lab:
        lab.launch()
        for case in plan:
            metadata["results"].append(run(lab, *case))
            write(out / "summary.json", metadata)
    passed = sum(r["status"] == "PASS" for r in metadata["results"])
    print(f"{passed}/{len(plan)} PASS")
    return int(passed != len(plan))


if __name__ == "__main__":
    raise SystemExit(main())
