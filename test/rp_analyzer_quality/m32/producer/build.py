"""Generate paired LAB logs and passing controls. No RP, model or grader."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path

from capture import Execution, canonical, digest, verified_lab
from drive import checkpoint
from recipes import DEV, Record, adjacent_examples

COLUMNS = ["family", "event", "variant", "example", "input_sha256"]
PRIVATE = re.compile(r"\b(J03|J19|rich|limited|confirm|pilot|control|dev|source_group|run_ref)\b", re.I)


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def paired_inputs(receipt: Record) -> dict[str, Record]:
    full = receipt["fragments"]
    refs = {f["ref"] for f in full}
    erased = receipt["removed_refs"]
    require(len(refs) == len(full) and set(receipt["sources"]) == refs, "source coverage")
    require(len(erased) == 1 and set(erased) < refs, "expected one deletion")
    require(all(set(f) == {"ref", "text"} and f["text"].strip() for f in full), "fragment format")
    require(not PRIVATE.search(canonical(full).decode()), "private metadata in log")
    kept = [f for f in full if f["ref"] not in erased]
    return {"rich": {"fragments": full}, "limited": {"fragments": kept}}


def execute(lab: tuple, event: str, params: Record, receipt: Path, control: bool) -> Record:
    with receipt.open("xb") as file:
        run = Execution(lab, event, params)
        try:
            for step in range(1, 5):
                checkpoint(run, step, control)
        finally:
            file.write(canonical(run.receipt))
    return run.receipt


def check_control(actual: Record, control: Record) -> None:
    require(control["run_ref"] != actual["run_ref"], "reused run")
    for field in ("parameters", "commands", "responses", "snapshots", "removed_refs"):
        require(control[field] == actual[field], "control drift: " + field)
    assertion = actual["assertion"]
    require(assertion["expected"] != assertion["actual"], "test did not fail")
    require(control["assertion"] == dict(assertion, expected=assertion["actual"]), "invalid control")
    changes = [a for a, b in zip(actual["fragments"], control["fragments"], strict=True) if a != b]
    require(len(changes) == 1 and changes[0]["ref"] not in actual["removed_refs"], "assertion coverage")


def build(out: Path, events: dict[str, Record], count: int) -> None:
    require(Counter(x["family"] for x in events.values()) == {"J03": count, "J19": count}, "plan size")
    require(all(re.fullmatch(r"[a-zA-Z0-9]+", name) for name in events), "unsafe event name")
    out.mkdir(mode=0o700)
    for folder in ("inputs", "receipts", "controls"):
        (out / folder).mkdir()
    (out / "plan.json").write_bytes(canonical(events))
    lab = verified_lab()
    seen = set()
    with (out / "inputs.csv").open("x", newline="") as table:
        writer = csv.DictWriter(table, fieldnames=COLUMNS)
        writer.writeheader()
        for event, params in events.items():
            failure = execute(lab, event, params, out / "receipts" / f"{event}.json", False)
            control = execute(lab, event, params, out / "controls" / f"{event}.json", True)
            check_control(failure, control)
            for view, visible in paired_inputs(failure).items():
                example = digest([event, view])[:20]
                sha = digest(visible)
                require(sha not in seen, "repeated evidence")
                seen.add(sha)
                with (out / "inputs" / f"{example}.json").open("xb") as file:
                    file.write(canonical(visible))
                writer.writerow(dict(family=params["family"], event=event, variant=view,
                                     example=example, input_sha256=sha))
            table.flush()
    manifest = hashlib.sha256((out / "inputs.csv").read_bytes()).hexdigest()
    print(f"events={len(events)} examples={len(seen)} controls={len(events)} manifest={manifest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--private-plan", type=Path)
    source.add_argument("--adjacent", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    if args.private_plan:
        build(args.out, json.loads(args.private_plan.read_bytes()), 6)
    else:
        build(args.out, adjacent_examples() if args.adjacent else DEV, 1)
