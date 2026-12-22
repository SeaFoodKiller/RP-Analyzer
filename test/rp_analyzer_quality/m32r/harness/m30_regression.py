"""Run the 43-case M3.0 default service PG regression suite backed by isolated pg32r (PG 18.6)."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import platform
import secrets
import subprocess
import sys
import time
import traceback
from tempfile import TemporaryDirectory

import psycopg
from psycopg.rows import dict_row

from ...m30.evaluation import __main__ as m30_main
from ...m30.evaluation.contract import ROOT, SAMPLE, require
from ...m30.evaluation.harness import (
    CI,
    CLEAN,
    DASH,
    SOURCE,
    Lab,
    digest,
    free_port,
    wait_for,
    write,
)
from ...m30.evaluation.reconcile import reconcile

from .service_runner import DEFAULT_LAB_DIR, ephemeral_pg_store


class Pg32rLab(Lab):
    """M3.0 Lab using the M3.2-R isolated Docker Unix-socket pg32r helper instead of docker CLI."""

    def __init__(self, out: Path, *, lab_dir: Path = DEFAULT_LAB_DIR, pg32r_bin: Path | None = None):
        super().__init__(out)
        self.lab_dir = lab_dir
        self.pg32r_bin = pg32r_bin or (lab_dir / "bin" / "pg32r")

    def start(self, input_digest: str) -> None:
        self.local = Path(self.enter_context(TemporaryDirectory()))
        self.path = self.local / "registry.json"
        self.data = self.local / "source"
        self.grants = self.local / "user.json"
        self.log = self.enter_context((self.local / "process.log").open("wb"))
        self.registry = json.loads((SAMPLE / "bindings.json").read_text())
        self.registry.pop("example_only", None)
        self.tokens = {
            row["credential_ref"]: secrets.token_hex(24)
            for group in ("callers", "projects")
            for row in self.registry[group]
        }
        subprocess.run([*SOURCE, "prepare", self.data], cwd=ROOT, env=CLEAN, check=True)
        require(digest(self.data / "bundle.json") == input_digest, "input admission digest")
        source_port = free_port()
        while source_port == self.port:
            source_port = free_port()
        rp_keys = {k: v for k, v in self.tokens.items() if k.startswith("RP_")}
        source = self.spawn([*SOURCE, "serve", self.data, "--port", str(source_port)], CLEAN | rp_keys, ROOT)
        wait_for((self.data / "ready.json").exists, source)
        for project in self.registry["projects"]:
            project["origin"] = f"http://127.0.0.1:{source_port}"
        self.config()
        self.service_env = CLEAN | self.tokens | {"ANALYZER_CONFIG": str(self.path)}
        self.client_env = CLEAN | {
            CI: self.tokens[CI],
            DASH: self.tokens[DASH],
            "DASHBOARD_GRANTS": str(self.grants),
            "ANALYZER_URL": f"http://127.0.0.1:{self.port}",
        }
        store_name = f"m30reg-{secrets.token_hex(4)}"
        _, pg_env, _ = self.enter_context(
            ephemeral_pg_store(store_name, lab_dir=self.lab_dir, pg32r_bin=self.pg32r_bin)
        )
        self.service_env.update(pg_env)
        self.cli("init")
        self.db = self.enter_context(
            psycopg.connect(
                host="127.0.0.1",
                dbname="rp_analyzer_service",
                port=pg_env["PGPORT"],
                user="analyzer_service",
                password=pg_env["PGPASSWORD"],
                autocommit=True,
                row_factory=dict_row,
                options="-c lock_timeout=3000 -c statement_timeout=5000",
            )
        )
        self.callback(self.save_logs)
        self.restart()
        self.schema = self.raw("/openapi.json")[1]
        write(self.out / "served.json", self.schema)


def run_m30_suite(
    out: Path,
    identity: dict,
    plan: dict,
    *,
    lab_dir: Path = DEFAULT_LAB_DIR,
    pg32r_bin: Path | None = None,
) -> tuple[int, dict]:
    """Execute selected or all 43 M3.0 scenarios using Pg32rLab and reconcile every observation."""
    require(bool(plan), "no M3.0 assignments selected")
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    write(
        out / "plan.json",
        dict(
            identity=identity,
            trials={name: dict(groups=t.groups, settings=t.settings or {}) for name, t in plan.items()},
        ),
    )
    result = {}
    with Pg32rLab(out, lab_dir=lab_dir, pg32r_bin=pg32r_bin) as lab:
        lab.start(m30_main.ADMITTED)
        bundle = json.loads((lab.data / "bundle.json").read_text())
        for name, trial in plan.items():
            start = time.monotonic()
            record = dict(groups=trial.groups, plan=digest(out / "plan.json"), name=name)
            try:
                lab.begin(name, **(trial.settings or {}))
                trial.perform(lab)
                lab.stop_workers()
                reconcile(
                    lab.snapshot(),
                    bundle,
                    unsent=int(name == "reserved"),
                    reversed_time=(name == "reversed"),
                )
                require(time.monotonic() - start <= 200, "story exceeded 200 seconds")
                record["status"] = "PASS"
            except Exception as error:
                lab.stop_workers()
                lab.snapshot()
                record.update(
                    status="FAIL",
                    failure=type(error).__name__,
                    location=[
                        f"{Path(f.filename).name}:{f.lineno}"
                        for f in traceback.extract_tb(error.__traceback__)
                    ],
                )
                if isinstance(error, (AssertionError, KeyError, TimeoutError, RuntimeError)):
                    record["reason"] = str(error)[:240]
            record["elapsed_seconds"] = round(time.monotonic() - start, 3)
            print(name, record["status"], record.get("reason", ""), record["elapsed_seconds"], flush=True)
            record["receipts"] = lab.receipts
            lab.safe(json.dumps(record, default=str))
            path = out / (name + ".json")
            write(path, record)
            result[name] = dict(status=record["status"], sha256=digest(path))

    require(result.keys() == plan.keys(), "missing M3.0 assignment result")
    write(out / "results.json", result)
    counts = Counter(r["status"] for r in result.values())
    print(dict(counts), flush=True)
    return int(bool(counts["FAIL"])), dict(counts)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--lab-dir", type=Path, default=DEFAULT_LAB_DIR)
    parser.add_argument("--pg32r", type=Path)
    parser.add_argument("--only", nargs="+", choices=m30_main.assignments())
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dev-smoke", action="store_true", help="Non-acceptance dry smoke without wheel check")
    mode.add_argument("--wheel", type=Path, help="Non-editable wheel for P5 clean-T M3.0 acceptance")
    parser.add_argument("--tested", help="Expected git HEAD SHA (required with --wheel)")
    args = parser.parse_args()

    if args.dev_smoke:
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        identity = dict(
            mode="dev_smoke",
            pg_backend="pg32r",
            head_sha=head,
            input=m30_main.ADMITTED,
            python=sys.version.split()[0],
            platform=platform.platform(),
        )
    else:
        require(bool(args.tested), "--tested SHA is required with --wheel")
        identity = m30_main.installation(args.wheel, args.tested) | {"pg_backend": "pg32r"}

    plan = m30_main.assignments()
    if args.only:
        plan = {name: plan[name] for name in args.only}
    exit_code, _ = run_m30_suite(
        args.out.resolve(),
        identity,
        plan,
        lab_dir=args.lab_dir.resolve(),
        pg32r_bin=args.pg32r.resolve() if args.pg32r else None,
    )
    return exit_code


if __name__ == "__main__":
    os.umask(0o077)
    raise SystemExit(main())
