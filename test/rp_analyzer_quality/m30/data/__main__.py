"""Prepare, verify or serve a frozen M3.0 test source on loopback."""

import argparse
from pathlib import Path

from .inputs import DIGEST, VERSION, prepare, verify
from .source import serve


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("prepare", "verify", "serve"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    try:
        bundle = prepare(args.directory) if args.operation == "prepare" else verify(args.directory)
        if args.operation == "serve":
            serve(args.directory, bundle, args.port)
        print(VERSION, "projects=2", "views=" + str(len(bundle["projects"]["demo_clearing"])), DIGEST)
        return 0
    except (ValueError, OSError, OverflowError) as error:
        print("DATA_BLOCKED", type(error).__name__)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
