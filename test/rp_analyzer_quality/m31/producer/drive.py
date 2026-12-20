"""Drive one live development attempt from Ruby over four newline-delimited steps."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from capture import Execution, canonical, verified_lab
from logs import TestLog
from recipes import DEV, TITLES, Record


def checkpoint(log: TestLog, step: int) -> Record:
    run = log.run
    before = len(log.fragments)
    if step == 4:
        state = run.reread()
    else:
        state = run.advance([run.given, run.when, run.end][step - 1])
    if run.family == "J02":
        log.quote(step, state)
    elif run.family == "J03":
        log.transfer(step, state)
    elif run.family == "J19":
        log.batch(step, state)
    elif run.family == "J12":
        log.exercise(step, state)
    result = dict(fragments=log.fragments[before:])
    if step == 4:
        result.update({k: run.receipt["assertion"][k] for k in ("expected", "actual", "unit")})
        result.update(run_ref=run.client.run, revision=str(state["revision"]))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", choices=list(TITLES))
    parser.add_argument("--receipt", required=True, type=Path)
    parser.add_argument("--control", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    with args.receipt.open("xb") as receipt:
        run = Execution(verified_lab(), f"dev-{args.family}-01", DEV[args.family][0])
        log = TestLog(run, args.control, {})
        try:
            for step in range(1, 5):
                if input() != "next":
                    raise ValueError("expected next")
                print(json.dumps(checkpoint(log, step), ensure_ascii=False), flush=True)
        finally:
            receipt.write(canonical(dict(run.receipt, fragments=log.fragments)))


if __name__ == "__main__":
    main()
