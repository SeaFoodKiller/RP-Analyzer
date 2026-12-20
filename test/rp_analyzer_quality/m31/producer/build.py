"""Build new paired synthetic observations. No answers, scoring, RP or model access."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
from pathlib import Path

from capture import Execution, canonical, digest, verified_lab
from drive import checkpoint
from logs import TestLog, require
from recipes import DEV, TITLES, Record

COLUMNS = [
    "case_id",
    "split",
    "family",
    "event",
    "view",
    "source_group",
    "style",
    "input_sha256",
    "gold_sha256",
    "gold_units",
]
PRIVATE = re.compile(
    r"\b(?:J02|J03|J12|J19|dev|pilot|confirm|rich|limited|fault|counterfactual|force_quote)\b",
    re.IGNORECASE,
)


def plan(held: Record | None) -> dict[str, Record]:
    """Freeze event assignment before executing commands or rendering either view."""
    events = {}
    for family, params in DEV.items():
        for i, row in enumerate(params, 1):
            events[f"dev-{family}-{i:02d}"] = row
    if held is not None:
        require(set(held["parameters"]) == set(DEV), "missing family")
        for family in DEV:
            rows = held["parameters"][family]
            require(len(rows) == 9, "expected one pilot and eight confirmation events")
            events[f"pilot-{family}-01"] = rows[0]
            for i, row in enumerate(rows[1:], 1):
                events[f"confirm-{family}-{i:02d}"] = row
    return events


def operation_signature(receipt: Record) -> Record:
    """Independent of names, clock shifts, run IDs and style. Keep business operands."""
    family = receipt["event"].split("-")[1]
    frames = receipt["snapshots"]
    commands = receipt["commands"]
    parameters = {
        key: value
        for key, value in receipt["parameters"].items()
        if key not in ("style", "noise", "applied")
    }
    if family == "J19":
        # Compare actual gate/dependency states instead of wall-clock strings.
        parameters = {}
    decisions = []
    for i, cmd in enumerate(commands, 1):
        frame = frames[str(i)]
        if cmd["op"] == "check":
            task = frame["tasks"][cmd["scope"]]
            decisions.append([task["scope"], task["status"], task["blockers"]])
        elif cmd["op"] == "give" or cmd["op"] == "take":
            decisions.append(frame["gives"][cmd["request"]]["status"])
        elif cmd["op"] == "deliver":
            decisions.append([cmd["leg"], cmd.get("result", "OK")])
    return {
        "family": family,
        "sequence": [c["op"] for c in commands],
        "states": decisions,
        "operands": parameters,
        "checkpoint": receipt["assertion"]["seq"],
    }


def visible_pair(log: TestLog) -> dict[str, Record]:
    family = log.run.family
    erased = set(log.r["removed_refs"])
    refs = [f["ref"] for f in log.fragments]
    require(len(set(refs)) == len(refs) and erased and erased < set(refs), "invalid evidence group")
    require(set(log.r["sources"]) == set(refs), "missing provenance")
    paired = {}
    for view in ("rich", "limited"):
        fragments = [f for f in log.fragments if view == "rich" or f["ref"] not in erased]
        visible = {"scenario": TITLES[family], "coverage": "complete", "fragments": fragments}
        require(fragments[-1]["kind"] == "assertion", "missing assertion")
        require(not PRIVATE.search(canonical(visible).decode()), "private label in visible input")
        paired[view] = visible
    return paired


def execute(
    lab: tuple, event: str, params: Record, templates: Record, receipt: Path
) -> tuple[Record, Record]:
    run = Execution(lab, event, params)
    log = TestLog(run, False, templates)
    try:
        for step in range(1, 5):
            checkpoint(log, step)
        paired = visible_pair(log)
        run.receipt["signature"] = operation_signature(run.receipt)
    finally:
        # Include partial traces even on a rejected command, failed comparison or malformed view.
        receipt.write_bytes(canonical(run.receipt))
    return paired, run.receipt


def build(out: Path, held: Record | None) -> None:
    events = plan(held)
    templates = held["templates"] if held else {}
    out.mkdir(mode=0o700)
    (out / "inputs").mkdir()
    (out / "events").mkdir()
    (out / "plan.json").write_bytes(canonical({"events": events, "templates": templates}))
    lab = verified_lab()
    fingerprints, inputs, run_ids = set(), set(), set()
    with (out / "inputs.csv").open("x", newline="") as table:
        writer = csv.DictWriter(table, fieldnames=COLUMNS)
        writer.writeheader()
        for event, params in events.items():
            pair, record = execute(lab, event, params, templates, out / "events" / f"{event}.json")
            signature = digest(record["signature"])
            require(signature not in fingerprints and record["run_ref"] not in run_ids, "reused event")
            fingerprints.add(signature)
            run_ids.add(record["run_ref"])
            split, family, _ = event.split("-")
            for view, visible in pair.items():
                case_id = f"{event}-{view}"
                data = canonical(visible)
                sha = hashlib.sha256(data).hexdigest()
                require(sha not in inputs, "identical visible evidence")
                inputs.add(sha)
                (out / "inputs" / f"{case_id}.json").write_bytes(data)
                writer.writerow(
                    {
                        "case_id": case_id,
                        "split": split,
                        "family": family,
                        "event": event,
                        "view": view,
                        "source_group": record["source_group"],
                        "style": record["style"],
                        "input_sha256": sha,
                    }
                )
            table.flush()
    # Outside study slots, test the same visible account discrepancy with a distinct quote history.
    params = dict(DEV["J02"][0], lag="none", counterfactual=True)
    pair, alternate = execute(lab, "dev-J02-twin", params, templates, out / "twin.json")
    primary = json.loads((out / "events" / "dev-J02-01.json").read_bytes())
    require(
        alternate["commands"] != primary["commands"] and alternate["run_ref"] != primary["run_ref"],
        "missing background contrast",
    )
    for view, visible in pair.items():
        require(
            canonical(visible) == (out / "inputs" / f"dev-J02-01-{view}.json").read_bytes(),
            "counterfactual exposed private background",
        )
    print(
        f"events={len(events)} inputs={len(inputs)} paired=true twin=equal "
        f"manifest={hashlib.sha256((out / 'inputs.csv').read_bytes()).hexdigest()}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--private-plan", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    build(args.out, json.loads(args.private_plan.read_bytes()) if args.private_plan else None)
