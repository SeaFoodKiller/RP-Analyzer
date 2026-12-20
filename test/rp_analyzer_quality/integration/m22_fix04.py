"""Run fourteen FIX-04 assignments against disposable PostgreSQL, or verify saved trials."""

from argparse import ArgumentParser
import json
from pathlib import Path
import sys

from ..evals.datasets.dev.m22.fix04 import INPUTS_SHA256, verify
from ..evals.m22.audit import server_journal
from ..evals.m22.fix02_recount import compare_sql
from ..evals.m22.fix04_audit import audit
from ..evals.m22.grades import same
from ..evals.m22_process import connect
from ..evals.m22.fix03_regrade import fingerprint
from .m22_fix02 import applications, pin, task


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--checkout", type=Path, default=Path.cwd())
    parser.add_argument("--verify", action="store_true", help="No launches or SQL access")
    args = parser.parse_args()
    bundle = verify(args.inventory)
    folder = args.folder
    python = Path(sys.executable)
    if not args.verify:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        driver = fingerprint("integration/m22_probe.py", "integration/m22_fix02.py", "integration/m22_fix04.py",
                             "evals/m22_process.py", "evals/m22/scenarios.py", "evals/source.py")
        pin(folder / "application.json", applications(args.checkout, python) | dict(driver=driver, inputs=INPUTS_SHA256))
    failed = 0
    for plan in bundle["native"]:
        key = plan["key"]
        slot = folder / key
        if not args.verify:
            observed = task(slot, plan, bundle, python, args.checkout)
            with connect() as db:
                db.execute("SET default_transaction_read_only = on")
                compare_sql(db, observed["sql"])
        else:
            observed = json.loads((slot / "observations.json").read_bytes())
        same(server_journal(slot), observed["journal"], "origin journal")
        try:
            audit(plan, bundle["sources"][plan["source"]], observed)
        except (KeyError, IndexError, TypeError, ValueError) as error:
            print(key, "FAIL", str(error)[:100], flush=True)
            failed += 1
        else:
            print(key, "PASS", flush=True)
    print("Verified", len(bundle["native"]) - failed, "of", len(bundle["native"]))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
