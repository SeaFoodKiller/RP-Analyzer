"""Public synthetic adversarial pairs. Send only the listed fragments to the application."""

import csv
import hashlib
import json
from pathlib import Path
import sys


def cases() -> dict[str, tuple[list[str], list[str]]]:
    give = [
        "08:40 IF trade Give-Up G7 submitted from A to C. Request accepted for processing.",
        "08:40 IF trade Give-Up G8 submitted from A to C. Request accepted for processing.",
        "09:05 G7 check failed — expected ACCEPTED, actual PENDING.",
    ]
    ccd = [
        "2026-09-14 CCD C4 revision 9",
        "17:14 IF check #4 WAITING | FO CHECKING_FAILED",
        "Check #4 on IF failed — expected COMPLETED, actual WAITING.",
    ]
    return {
        "J03-receipt": (
            give + ["09:17 GIVE_RECEIPT — receiver C accepted G8, status ACCEPTED."],
            give + ["09:17 GIVE_RECEIPT — receiver C accepted G7, status ACCEPTED."],
        ),
        "J03-final": (
            give + ["09:17 GIVE_RECEIPT — receiver C accepted G7, status ACCEPTED.",
                    "20:31 GIVE_EXPIRED — G8."],
            give + ["09:17 GIVE_RECEIPT — receiver C accepted G7, status ACCEPTED.",
                    "20:31 GIVE_EXPIRED — G7."],
        ),
        "J19-round": (
            ccd + ["C4 / IF / check #3 — blockers: TIME, FO:CHECKING_FAILED"],
            ccd + ["C4 / IF / check #4 — blockers: TIME, FO:CHECKING_FAILED"],
        ),
        "J19-table": (
            ["2026-09-14 CCD C4 revision 9 check #4 17:14",
             "State | Task\nWAITING | IF\nCHECKING_FAILED | FO"],
            ["2026-09-14 CCD C4 revision 9 check #4 17:14",
             "Task | State\nFO | CHECKING_FAILED\nIF | WAITING"],
        ),
        "J19-same-second": (
            ["2026-09-14 CCD C4 revision 9", "17:14 IF check #4 WAITING | IF check #5 PROCESSING"],
            ["2026-09-14 CCD C4 revision 9", "17:14 IF check #4 WAITING", "17:14 IF check #5 PROCESSING"],
        ),
        "J12-date": (
            ["2026-11-12 Exercise 7:1 stock leg SETTLED.", "2026-11-11 Exercise 7:1 cash leg SETTLED."],
            ["2026-11-12 Exercise 7:1 stock leg SETTLED.", "2026-11-12 Exercise 7:1 cash leg SETTLED."],
        ),
        "J12-plan": (
            ["2026-11-12 Exercise 7:1 stock leg SETTLED.", "Plan: 2026-11-12 Exercise 7:1 cash leg SETTLED."],
            ["2026-11-12 Exercise 7:1 stock leg SETTLED.", "2026-11-12 Exercise 7:1 cash leg PENDING."],
        ),
        "J02-revision": (
            ["2026-09-14 IF VA report R4 / B-HOUSE / total — expected 750 HKD, actual 790 HKD.",
             "Engine price record — B-HOUSE, IF, 2026-09-14, report R3, engine used V3."],
            ["2026-09-14 IF VA report R4 / B-HOUSE / total — expected 750 HKD, actual 790 HKD.",
             "Engine price record — B-HOUSE, IF, 2026-09-14, report R4, engine used V3."],
        ),
    }


def write_inputs(root: Path) -> None:
    (root / "inputs").mkdir(parents=True)
    with (root / "inputs.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["family", "event", "variant", "example", "input_sha256"])
        for event, pair in cases().items():
            for variant, lines in zip(("base", "change"), pair, strict=True):
                fragments = [{"ref": f"s{i}", "text": text} for i, text in enumerate(lines, 1)]
                data = json.dumps({"fragments": fragments}, ensure_ascii=False).encode()
                digest = hashlib.sha256(data).hexdigest()
                (root / "inputs" / f"{digest[:16]}.json").write_bytes(data)
                writer.writerow([event[:3], event, variant, digest[:16], digest])


if __name__ == "__main__":
    write_inputs(Path(sys.argv[1]))
