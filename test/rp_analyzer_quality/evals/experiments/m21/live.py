"""Wrap the installed CLI exactly once with optional local observation, from outside the checkout."""

import argparse
import json
from pathlib import Path
from uuid import uuid4

from rp_analyzer_agent.adapters.reportportal.__main__ import main as investigate_cli
from rp_analyzer_agent.observation import measure_investigation

from .public import save
from .trace import deliver


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace-local", action="store_true")
    parser.add_argument("--receipt", required=True, type=Path)
    parser.add_argument("--report", required=True, type=Path)
    options, rest = parser.parse_known_args()
    if options.receipt.exists():
        return 2
    with measure_investigation() as measured:
        rc = investigate_cli(["--report", str(options.report), *rest])
    if rc != 2:
        record = json.loads(options.report.read_bytes())
        receipt = deliver(measured, record["investigation"], example=uuid4().hex[:12],
                          arm="live", mode="local" if options.trace_local else "off")
        save(options.receipt, receipt)
        print(json.dumps(receipt))
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
