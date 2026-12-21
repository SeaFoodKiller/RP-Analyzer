"""Reconcile the sealed supplementary study in an independent local dataset."""

import argparse
import json
import os
from pathlib import Path

from .faults import faults
from .parallel import deliver
from .project import build, development, read


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True, help="Local supplemental proof root")
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--lane", choices=("development", "confirmation", "faults"), default="confirmation")
    parser.add_argument("--mode", choices=("off", "publish", "verify"), default="off")
    args = parser.parse_args()
    root = args.root.resolve()
    evaluation = root / "eval" / args.lane
    scores = read(evaluation / "scores.json")
    if args.lane == "faults":
        plan = faults(root, args.candidate, scores)
    else:
        prepare = development if args.lane == "development" else build
        plan = prepare(root, args.candidate, scores, read(evaluation / "stages.json"))
    result = deliver(plan, root, args.lane, args.mode)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
