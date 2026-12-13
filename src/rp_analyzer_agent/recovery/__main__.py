"""Run one local worker over JSON lines. The calling process owns the simulated GET origin."""

import argparse
import json
import sys
from time import time_ns

from . import worker
from .database import configure, connect, setup


def exchange(payload):
    print(json.dumps(payload | dict(time_ns=time_ns())), flush=True)
    return json.loads(input())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("setup", "drain", "pause", "enable", "run"))
    command = parser.parse_args().command
    if command == "run":
        request = json.loads(input())
        result = worker(**request, emit=lambda event: exchange({"event": event}),
                        transport=lambda path, timeout: exchange({"get": path, "timeout": timeout}))
        print(json.dumps({"reply": result}), flush=True)
    else:
        with connect() as db:
            if command == "setup":
                setup(db)
            else:
                configure(db, accepting=command == "enable", enabled=command != "pause")
        print(command, "ok")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit("Worker or storage unavailable")
