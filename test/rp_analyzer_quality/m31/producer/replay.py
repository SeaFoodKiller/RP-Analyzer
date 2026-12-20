"""Verify and render existing test-side receipts offline. No service or SDK imports."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

from build import operation_signature, plan, visible_pair
from capture import MCS_SHA, Execution, canonical, digest
from drive import checkpoint
from logs import TestLog, require
from recipes import DEV, Record


class RecordedClient:
    """Consume retained MCS history in order. External access is unavailable."""

    def __init__(self, source: Record):
        self.run = source["run_ref"]
        self.source = source

    def send(self, command: Record) -> Record:
        row = self.history()[int(command["key"]) - 1]
        require(row["command"] == command, "command mismatch")
        return row["response"]

    def state(self, seq: int) -> Record:
        return self.source["snapshots"][str(seq)]

    def history(self) -> list[Record]:
        return self.source["history"]


class RecordedExecution(Execution):
    def __init__(self, source: Record):
        self.client = RecordedClient(source)
        self.family = source["event"].split("-")[1]
        self.end = len(source["commands"])
        self.given, self.when = {
            "J02": (12, 15),
            "J03": (7, 7 + len(source["parameters"].get("request", []))),
            "J19": (17, self.end - 1),
            "J12": (5, 10),
        }[self.family]
        self.receipt = {
            key: source[key]
            for key in ("event", "parameters", "style", "mcs_sha", "run_ref", "source_group", "commands")
        }
        self.receipt.update(responses=[], snapshots={}, sources={}, removed_refs=[])


def render(source: Record, templates: Record) -> Record:
    require(source["mcs_sha"] == MCS_SHA, "MCS revision drift")
    require(source["source_group"] == digest(source["commands"]), "source group drift")
    run = RecordedExecution(source)
    log = TestLog(run, False, templates)
    for step in range(1, 5):
        checkpoint(log, step)
    run.receipt["signature"] = operation_signature(run.receipt)
    require(run.receipt == source, "reconstructed receipt differs")
    for paths in source["sources"].values():
        for path in paths:
            item = source
            for key in path.split("."):
                item = item[int(key)] if isinstance(item, list) else item[key]
    return visible_pair(log)


def verify(root: Path, manifest: str, held: Record | None) -> dict[str, Record]:
    events = plan(held)
    templates = held["templates"] if held else {}
    require(
        (root / "plan.json").read_bytes() == canonical({"events": events, "templates": templates}),
        "plan changed",
    )
    table = root / "inputs.csv"
    require(hashlib.sha256(table.read_bytes()).hexdigest() == manifest, "inventory changed")
    with table.open(newline="") as csv_file:
        rows = list(csv.DictReader(csv_file))
    expected = {f"{event}-{view}" for event in events for view in ("rich", "limited")}
    require(
        len(rows) == len(expected) and {r["case_id"] for r in rows} == expected, "missing or extra case"
    )
    require(
        {f.name for f in (root / "inputs").iterdir()} == {name + ".json" for name in expected},
        "unexpected input files",
    )
    require(
        {f.name for f in (root / "events").iterdir()} == {name + ".json" for name in events},
        "unexpected event files",
    )
    records = {}
    for event, params in events.items():
        receipt = json.loads((root / "events" / f"{event}.json").read_bytes())
        require(receipt["event"] == event and receipt["parameters"] == params, "wrong source event")
        pair = render(receipt, templates)
        for view, visible in pair.items():
            name = f"{event}-{view}"
            (row,) = [r for r in rows if r["case_id"] == name]
            require(
                row["source_group"] == receipt["source_group"] and row["style"] == params["style"],
                "source or style mismatch",
            )
            require(
                (root / "inputs" / f"{name}.json").read_bytes() == canonical(visible)
                and digest(visible) == row["input_sha256"],
                "visible bytes changed",
            )
        records[event] = receipt
    require(len({digest(r["signature"]) for r in records.values()}) == len(events), "reused operation")
    twin = json.loads((root / "twin.json").read_bytes())
    require(twin["parameters"] == dict(DEV["J02"][0], lag="none", counterfactual=True), "invalid twin")
    require(twin["commands"] != records["dev-J02-01"]["commands"], "repeated background")
    for view, visible in render(twin, templates).items():
        require(
            (root / "inputs" / f"dev-J02-01-{view}.json").read_bytes() == canonical(visible),
            "observations diverged",
        )
    records["twin"] = twin
    require(len({r["run_ref"] for r in records.values()}) == len(records), "reused execution")
    return records


def compare(first: dict[str, Record], cold: dict[str, Record]) -> None:
    """Exclude volatile worker metadata only after each history agrees with its own tape."""
    require(first.keys() == cold.keys(), "event coverage changed")
    ids = {r["run_ref"] for r in first.values()}
    require(ids.isdisjoint(r["run_ref"] for r in cold.values()), "execution reused across builds")
    for name, source in first.items():
        retain = set(source) - {"run_ref", "history"}
        require(all(source[k] == cold[name][k] for k in retain), "cold replay drift")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--private-plan", type=Path)
    parser.add_argument("--cold", type=Path)
    args = parser.parse_args()
    held = json.loads(args.private_plan.read_bytes()) if args.private_plan else None
    records = verify(args.source, args.manifest_sha256, held)
    if args.cold:
        compare(records, verify(args.cold, args.manifest_sha256, held))
    events = len(records) - 1
    steps = sum(len(r["commands"]) for k, r in records.items() if k != "twin")
    print(f"events={events} inputs={events * 2} snapshots={steps} twin=equal cold={bool(args.cold)}")
