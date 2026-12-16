"""Replay saved measurements. Use prepare for a network-free comparison."""

from argparse import ArgumentParser
import json
from pathlib import Path

from .annotations import shadow, teach
from .controls import faults
from .projection import prepare
from .readback import compare, readback
from .registration import publish


def main() -> int:
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("prepare", "publish", "readback", "faults", "verify-faults",
                                           "teach", "verify-teaching", "shadow", "verify-shadow"))
    for name in ("folder", "receipts", "inventory", "controls", "teaching", "review", "rerun",
                 "judge-rows", "admission", "manifest"):
        parser.add_argument("--" + name, type=Path, required=name == "receipts")
    parser.add_argument("--revision")
    args = parser.parse_args()
    stage = args.action
    try:
        if args.action in ("shadow", "verify-shadow"):
            result = shadow(args, publish=args.action == "shadow")
        else:
            plan, arms = prepare(args.inventory, args.folder)
            if args.action in ("faults", "verify-faults"):
                result = faults(args, plan, arms, publish=args.action == "faults")
            elif args.action in ("teach", "verify-teaching"):
                result = teach(args, plan, arms, publish=args.action == "teach")
            elif args.action == "prepare":
                result = dict(pairs=compare(arms), export="off")
            else:
                if args.action == "publish":
                    publish(args.receipts, plan, arms)
                stage = "readback"
                result = readback(args.receipts, plan, arms)
    except Exception as error:
        print(json.dumps(dict(status="BLOCKED", stage=stage, error=type(error).__name__)))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
