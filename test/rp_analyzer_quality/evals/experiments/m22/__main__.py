"""Publish retained M2.2 public measurements or verify the local registration with GETs only."""

import argparse
import json
from pathlib import Path

from .comparison import prepare, upload
from .readback import readback


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["publish", "readback"])
    parser.add_argument("--candidate", required=True, help="Tested full commit SHA")
    for name in ("inventory", "local", "off", "failed", "receipts"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    stage = "saved inputs"
    try:
        trials = prepare(args.inventory, args.local, args.off, args.failed, args.candidate)
        if args.action == "publish":
            stage = "local upload"
            upload(trials, args.candidate, args.receipts)
        stage = "local readback"
        result = readback(trials, args.candidate, args.receipts, publish=args.action == "publish")
    except Exception as error:
        # Private paths, service replies, malformed event text and exception arguments stay local.
        print(json.dumps(dict(status="BLOCKED", stage=stage, error=type(error).__name__)))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
