"""Run the public offline pair or one isolated, explicitly authorized model probe."""

import argparse
import json
import logging
import os


class ProbeParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        # argparse normally quotes unrecognized inputs on stderr.
        self.exit(2, "Invalid probe arguments. See --help.\n")


def main() -> int:
    parser = ProbeParser(prog="m13", description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--trace-local", action="store_true")
    mode.add_argument("--trace-failure", action="store_true")
    mode.add_argument("--gemini-live-r1", action="store_true")
    args = parser.parse_args()

    # This standalone process imports third-party packages only after removing
    # inherited cloud exporters, proxies, replay settings and tracing variables.
    if args.gemini_live_r1:
        model = os.environ.get("GEMINI_MODEL", "")
        key = os.environ.get("GEMINI_API_KEY", "")
    os.environ.clear()
    try:
        if args.gemini_live_r1:
            # Provider and HTTP diagnostics can include untrusted response content.
            logging.disable(logging.CRITICAL)
            try:
                from .gemini import live_once
            except ImportError:
                print(json.dumps(dict(status="BLOCKED", reason="dependency", requests=0,
                                      finish_reason=None, schema_checked=False, schema_valid=None)))
                return 2
            receipt = live_once(model, key)
        else:
            from .probe import run_pair

            selected = "local" if args.trace_local else "failed" if args.trace_failure else "off"
            receipt = run_pair(selected)
        output = json.dumps(receipt)
    except Exception:
        # An unexpected failure can quote a record or a provider response.
        # A live failure here cannot establish whether the request was sent.
        receipt = dict(status="FAILED", reason="execution")
        if args.gemini_live_r1:
            receipt.update(requests=None, finish_reason=None, schema_checked=False, schema_valid=None)
        output = json.dumps(receipt)
    print(output)
    return 0 if receipt["status"] == "OK" else 1


if __name__ == "__main__":
    raise SystemExit(main())
