"""Full seven-family matrix. Requires the recovery wheel and a fresh disposable database."""

from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
from time import time_ns
import traceback

from .admission import EXPERIMENT, KEYS, PUBLIC_SHA, cold_rebuild
from .scenarios import evaluate


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--observe-local", action="store_true", help="save the four approved experiment projections")
    args = parser.parse_args()
    folder = args.directory
    folder.mkdir(parents=True, mode=0o700)
    print(f"planned={len(KEYS)} manifest={PUBLIC_SHA}", flush=True)
    records = {key: dict(key=key, status="BLOCKED") for key in KEYS}
    path = folder / "results.json"
    path.write_text(json.dumps(records))
    try:
        inputs = cold_rebuild(folder)
    except Exception:
        print("DATA_BLOCKED started=0 completed=0 passed=0 failed=0 blocked=45")
        return 2
    for key in KEYS:
        observer = "local" if args.observe_local and key in EXPERIMENT else "off"
        try:
            records[key] = evaluate(key, folder, inputs, observer)
        except Exception as error:
            status = "FAIL" if (folder / key / "started").is_file() else "BLOCKED"
            records[key] = dict(key=key, status=status, grade=0, grade_ns=time_ns(), error=type(error).__name__)
            (folder / (key + ".error")).write_text(traceback.format_exc())
        print(key, records[key]["status"], flush=True)
        path.write_text(json.dumps(records, indent=2))
    for first, resumed in (("S7-complete", "S3-page1"), ("S7-page2_timeout", "S7-resume_timeout")):
        a, b = records[first], records[resumed]
        if a["status"] == b["status"] == "PASS" and not (
            a["digest"] == b["digest"] and a["business"] == b["business"]
            and a["attempts"] + 1 == b["attempts"] and a["identity"] + 1 == b["identity"]
        ):
            b.update(status="FAIL", grade=0, error="restart parity")
    path.write_text(json.dumps(records, indent=2))
    counts = Counter(row["status"] for row in records.values())
    completed = sum((folder / key / "observations.json").is_file() for key in KEYS)
    print(dict(planned=len(KEYS), started=len(KEYS)-counts["BLOCKED"], completed=completed,
               passed=counts["PASS"], failed=counts["FAIL"], blocked=counts["BLOCKED"]))
    return int(counts["PASS"] != len(KEYS))


if __name__ == "__main__":
    raise SystemExit(main())
