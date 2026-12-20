"""Replay public M3.0 scenarios on a clean checkout, installed wheel and local PostgreSQL."""

import argparse
from collections import Counter
from dataclasses import dataclass
from functools import partial
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
import traceback
from typing import Callable
from zipfile import ZipFile

from . import admission, evidence, operations, recovery
from .contract import ROOT, require
from .harness import Lab, digest, write
from .reconcile import reconcile
from .recovery import PAGE, PIN, takeover

ADMITTED = "bbf490159243fc97a0a146641eff880513071d7a9f79f33533e19c179bed1727"


@dataclass(frozen=True)
class Trial:
    groups: str
    perform: Callable
    settings: dict | None = None


def assignments():
    plan = {
        "contract": Trial("A01", admission.contract),
        "malformed": Trial("A02", admission.malformed),
        "grants": Trial("B01", admission.callers),
        "projects": Trial("B02 B03", admission.sharing),
        "concurrent": Trial("C01", admission.concurrent),
        "deduplicate": Trial("C02", admission.deduplicate),
        "capacity": Trial("C04", admission.capacity, dict(project_capacity=1)),
        "total": Trial("C04", admission.capacity, dict(capacity=1)),
        "history": Trial("F01 F02 F03", admission.history),
        "operations": Trial("G01", operations.unavailable, dict(heartbeat_seconds=2)),
        "rollback": Trial("G02", operations.rollback),
        "competition": Trial("D01", recovery.competition),
        "late-owner": Trial("D01", recovery.stale),
        "before-checkpoint": Trial("D02", partial(takeover, event=dict(event="bound"))),
        "reserved": Trial("D02", partial(takeover, event=dict(event="reserved", operation="identity"))),
        "unknown": Trial("D02", partial(takeover, event=dict(event="sent", operation="logs"))),
        "page-one": Trial("D02 E04", partial(takeover, event=PAGE, before="pages")),
        "before-publication": Trial("D03", partial(takeover, event=dict(event="before_commit"))),
        "after-publication": Trial("D03", partial(takeover, event=dict(event="committed"))),
        "expired": Trial("D04", recovery.expired, dict(seconds=1)),
        "depleted": Trial("D04", partial(takeover, event=PIN, reason="BUDGET_EXHAUSTED"), dict(http_limit=12)),
        "reversed": Trial("D04", partial(takeover, event=PIN, damage="clock", reason="CLOCK_UNCERTAIN")),
        "ordered": Trial("D04 E04", partial(takeover, event=PIN)),
        "bad-pointer": Trial("E04", partial(takeover, event=PIN, damage="checkpoint", reason="INCOMPATIBLE")),
        "pending": Trial("C03", partial(evidence.rejection, scenario="pending", reason="NOT_READY")),
        "wrong-owner": Trial("C03", partial(evidence.rejection, scenario="wrong_owner", reason="INVALID_TARGET")),
        "peer": Trial("C03", partial(evidence.log_read, scenario="stable", target=admission.PEER)),
        "retry": Trial("C03", partial(evidence.log_read, scenario="retry")),
        "lost-on-publication": Trial("E03", evidence.publication_loss),
        "lost-on-view": Trial("E03", evidence.history_loss),
        "lost-on-resume": Trial("E03", partial(takeover, event=PIN, after="revoked", reason="ACCESS_REVOKED")),
    }
    for case in ("pages", "zero", "truncated", "timeout", "denied", "invalid_assertion"):
        plan[case] = Trial("E01 F03", partial(evidence.log_read, scenario=case))
    for change in ("late", "replaced", "reordered", "changed_uuid", "reopened", "changed_retry"):
        boundary = change in ("late", "replaced", "reordered")
        original = "pages" if boundary else "retry" if change == "changed_retry" else "stable"
        plan[change] = Trial("E02", partial(takeover, event=PAGE if boundary else PIN, before=original,
                                          after=change, reason="SOURCE_CHANGED"))
    return plan


def installation(wheel: Path, tested: str) -> dict:
    git = ["git", "-C", ROOT]
    require(subprocess.check_output([*git, "rev-parse", "HEAD"]).decode().strip() == tested, "revision mismatch")
    require(not subprocess.check_output([*git, "status", "--porcelain"]), "run from a clean checkout")
    require(sys.version_info[:2] == (3, 12), "Python version")
    files = subprocess.check_output([*git, "ls-files", "src/rp_analyzer_agent"]).decode().splitlines()
    package = metadata.distribution("rp-analyzer-agent")
    installed = Path(package.locate_file("rp_analyzer_agent")).resolve()
    require(installed.is_relative_to(Path(sys.prefix).resolve()) and not installed.is_relative_to(ROOT / "src"),
            "installed isolated package")
    with ZipFile(wheel) as archive:
        names = {entry for entry in archive.namelist() if not entry.endswith("/") and ".dist-info/" not in entry}
        require(names == {f.removeprefix("src/") for f in files}, "wheel inventory")
        for name in names:
            require((ROOT / "src" / name).read_bytes() == archive.read(name) == package.locate_file(name).read_bytes(),
                    "wheel or installed source drift")
        require({f.relative_to(installed.parent).as_posix() for f in installed.rglob("*.py")} == names,
                "installed extra source")
    return dict(tested_sha=tested, input=ADMITTED, lock=digest(ROOT / "uv.lock"), wheel=digest(wheel),
                files=len(names), python=sys.version.split()[0], platform=platform.platform(),
                packages={name: metadata.version(name) for name in ("fastapi", "uvicorn", "langgraph",
                           "langgraph-checkpoint-postgres", "psycopg")})


def run(out: Path, identity: dict, plan: dict) -> int:
    """Public replay has no access to protected grader files or live identities."""
    require(plan, "no assignments")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    write(out / "plan.json", dict(identity=identity, trials={
        name: dict(groups=t.groups, settings=t.settings or {}) for name, t in plan.items()
    }))
    result = {}
    with Lab(out) as lab:
        lab.start(ADMITTED)
        bundle = json.loads((lab.data / "bundle.json").read_text())
        for name, trial in plan.items():
            start = time.monotonic()
            record = dict(groups=trial.groups, plan=digest(out / "plan.json"), name=name)
            try:
                lab.begin(name, **(trial.settings or {}))
                trial.perform(lab)
                lab.stop_workers()
                reconcile(lab.snapshot(), bundle, unsent=int(name == "reserved"), reversed_time=name == "reversed")
                require(time.monotonic() - start <= 200, "story exceeded 200 seconds")
                record["status"] = "PASS"
            except Exception as error:
                lab.stop_workers()
                lab.snapshot()
                record.update(status="FAIL", failure=type(error).__name__,
                              location=[f"{Path(f.filename).name}:{f.lineno}" for f in
                                        traceback.extract_tb(error.__traceback__)])
                if isinstance(error, (AssertionError, KeyError, TimeoutError)):
                    record["reason"] = str(error)[:240]
            record["elapsed_seconds"] = round(time.monotonic() - start, 3)
            print(name, record["status"], record.get("reason", ""), record["elapsed_seconds"], flush=True)
            record["receipts"] = lab.receipts
            lab.safe(json.dumps(record, default=str))
            path = out / (name + ".json")
            write(path, record)
            result[name] = dict(status=record["status"], sha256=digest(path))
    require(result.keys() == plan.keys(), "missing assignment")
    write(out / "results.json", result)
    counts = Counter(r["status"] for r in result.values())
    print(dict(counts))
    return int(bool(counts["FAIL"]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--tested", required=True)
    parser.add_argument("--only", nargs="+", choices=assignments())
    args = parser.parse_args()
    identity = installation(args.wheel, args.tested)
    plan = assignments()
    if args.only:
        plan = {n: plan[n] for n in args.only}
    return run(args.out.resolve(), identity, plan)


if __name__ == "__main__":
    os.umask(0o077)
    raise SystemExit(main())
