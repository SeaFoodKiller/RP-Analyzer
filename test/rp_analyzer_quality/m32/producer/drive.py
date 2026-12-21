"""Drive one live public exercise from Ruby over four newline-delimited steps."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from capture import Execution, canonical, verified_lab
from logs import observations
from recipes import DEV, Record


def checkpoint(run: Execution, step: int, control: bool) -> Record:
    state = run.advance(run.stops[step - 1])
    if step == 4:
        state = run.reread()
    fragments = observations(run.receipt, step, control)
    run.receipt.setdefault("fragments", []).extend(fragments)
    result = {"fragments": fragments}
    if step == 4:
        result.update({k: run.receipt["assertion"][k] for k in ("expected", "actual", "unit")})
        result.update(run_ref=run.client.run, revision=str(state["revision"]))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", choices=DEV)
    parser.add_argument("--receipt", required=True, type=Path)
    parser.add_argument("--control", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    with args.receipt.open("xb") as receipt:
        run = Execution(verified_lab(), args.family, DEV[args.family])
        try:
            for step in range(1, 5):
                if input() != "next":
                    raise ValueError("expected next")
                print(json.dumps(checkpoint(run, step, args.control), ensure_ascii=False), flush=True)
        finally:
            receipt.write(canonical(run.receipt))


if __name__ == "__main__":
    main()
