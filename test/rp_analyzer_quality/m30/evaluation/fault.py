"""Pause or exit a disposable Worker at a committed event, without mocking its ledger."""

import json
import os
from pathlib import Path
import signal
import sys

from rp_analyzer_agent.service.config import load_settings
from rp_analyzer_agent.service.worker import run_one


def main() -> None:
    path, mode, pattern = sys.argv[1:]
    match = json.loads(pattern)
    handle = Path(path)
    paused = False

    def observe(event: dict) -> None:
        nonlocal paused
        if paused or not all(event.get(key) == value for key, value in match.items()):
            return
        paused = True
        mark = handle.with_suffix(".tmp")
        mark.write_text(json.dumps({k: event.get(k) for k in (
            "event", "operation", "generation", "revision", "job", "seq", "page", "purpose",
        )}))
        mark.replace(handle)
        if mode == "hold":
            os.kill(os.getpid(), signal.SIGSTOP)
        else:
            os._exit(86)

    run_one(load_settings(), observe)
    if not paused:
        raise SystemExit(87)


if __name__ == "__main__":
    main()
