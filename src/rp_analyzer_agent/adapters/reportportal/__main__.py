"""Run one explicitly scoped local RP investigation and save a private report."""

import argparse
import json
import os
from pathlib import Path

from . import RPSource, run
from .access import LocalGET, unique_fields


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--target", type=Path, required=True, help="Local authorized launch and failed attempt JSON")
    parser.add_argument("--http-limit", type=int, required=True, help="Includes all GETs and permission checks")
    parser.add_argument("--seconds", type=float, required=True, help="Total elapsed deadline, at most 30 seconds")
    parser.add_argument("--report", type=Path, required=True, help="New private output file")
    args = parser.parse_args(argv)
    try:
        target = json.loads(args.target.read_bytes(), object_pairs_hook=unique_fields)
        source = RPSource(target, transport=LocalGET(os.environ["RP_API_KEY"]),
                          http_limit=args.http_limit, seconds=args.seconds)
        descriptor = os.open(args.report, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            result = run(source)
            json.dump(result, output, indent=2)
            output.write("\n")
    except (KeyError, ValueError, OSError, TypeError, RecursionError):
        print(json.dumps({"status": "unverified"}))
        return 2
    report = result["investigation"]["report"]
    print(json.dumps({"stop": report["stopReason"], "counts": result["access"]["counts"]}))
    return int(report["stopReason"] != "complete")


if __name__ == "__main__":
    raise SystemExit(main())
