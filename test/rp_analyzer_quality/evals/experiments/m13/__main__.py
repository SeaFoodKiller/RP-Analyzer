"""Run the public offline pair or one isolated, explicitly authorized model probe."""

import argparse
import json
import logging
import os


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--trace-local", action="store_true")
    mode.add_argument("--trace-failure", action="store_true")
    mode.add_argument("--gemini-live", action="store_true")
    args = parser.parse_args()

    # This standalone process imports third-party packages only after removing
    # inherited cloud exporters, proxies, replay settings and tracing variables.
    if args.gemini_live:
        model = os.environ.get("GEMINI_MODEL", "")
        key = os.environ.get("GEMINI_API_KEY", "")
    os.environ.clear()
    if args.gemini_live:
        # Provider and HTTP diagnostics can include untrusted response content.
        logging.disable(logging.CRITICAL)
        try:
            from .gemini import live_once
        except ImportError:
            print(json.dumps(dict(status="BLOCKED", reason="dependency", requests=0)))
            return 2
        receipt = live_once(model, key)
        success = receipt["status"] == "OK"
    else:
        from .probe import run_pair

        selected = "local" if args.trace_local else "failed" if args.trace_failure else "off"
        receipt = run_pair(selected)
        success = receipt["status"] == "OK"
    print(json.dumps(receipt))
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
