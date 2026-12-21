"""Offline production audit. Never import MCS, the application or its grader."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from build import COLUMNS, check_control, paired_inputs, require
from capture import MCS_SHA, canonical, digest
from logs import observations
from recipes import DEV, Record, adjacent_examples


def read(path: Path) -> Record:
    return json.loads(path.read_bytes())


def check_history(record: Record) -> None:
    require(record["mcs_sha"] == MCS_SHA, "MCS version")
    require(record["source_group"] == digest(record["commands"]), "wrong source digest")
    steps = zip(record["commands"], record["responses"], record["history"], strict=True)
    require(len(record["commands"]) == len(record["snapshots"]), "snapshot coverage")
    for seq, (command, response, history) in enumerate(steps, 1):
        require(command == history["command"] and response == history["response"], "history drift")
        require(str(seq) == command["key"] and history["seq"] == response["seq"] == seq, "sequence")
        state = record["snapshots"][str(seq)]
        if record["family"] == "J19" and seq == 7 and command["op"] == "exercise":
            require(response == dict(seq=7, code="MANUAL_NOT_APPLICABLE", ok=False), "wrong refusal")
            require(state == record["snapshots"]["6"], "rejected exercise changed the book")
        else:
            require(response["ok"] and response["code"] == "OK", "unexpected rejection")
            require(state["seq"] == seq and state["key"] == command["key"], "checkpoint mismatch")


def replay_log(record: Record, control: bool) -> None:
    """Rebuild the visible bytes and the reference-to-source map from each raw run."""
    check_history(record)
    result = dict(record, sources={}, removed_refs=[], assertion={})
    result["fragments"] = [
        fragment for step in (1, 2, 3, 4) for fragment in observations(result, step, control)
    ]
    require(result == record, "observed fragments or source map drifted")
    for paths in record["sources"].values():
        for path in paths:
            node = record
            for key in path.split("."):
                node = node[int(key)] if isinstance(node, list) else node[key]


def stable_record(record: Record) -> Record:
    # Each new database and run has its own identity, worker processes and system times.
    dynamic = {"instance", "run_ref", "history"}
    return {k: v for k, v in record.items() if k not in dynamic}


def verify_split(folder: Path, expected: dict[str, Record]) -> dict[str, Record]:
    require(read(folder / "plan.json") == expected, "wrong generation plan")
    names = {event + ".json" for event in expected}
    for path in ("receipts", "controls"):
        require({f.name for f in (folder / path).iterdir()} == names, "missing or extra run")
    records, examples, rows = {}, set(), []
    for event, params in expected.items():
        runs = {}
        for role in ("receipts", "controls"):
            record = read(folder / role / f"{event}.json")
            require(record["parameters"] == params and record["event"] == event, "event drift")
            require(record["family"] == params["family"], "family mismatch")
            replay_log(record, role == "controls")
            records[role + "/" + event] = record
            runs[role] = record
        check_control(runs["receipts"], runs["controls"])
        for variant, view in paired_inputs(runs["receipts"]).items():
            example = digest([event, variant])[:20]
            require(example not in examples, "repeated example")
            examples.add(example)
            require((folder / "inputs" / f"{example}.json").read_bytes() == canonical(view), "log drift")
            rows.append(dict(family=params["family"], event=event, variant=variant,
                             example=example, input_sha256=digest(view)))
    require({f.name for f in (folder / "inputs").iterdir()} == {e + ".json" for e in examples},
            "input inventory")
    with (folder / "inputs.csv").open(newline="") as file:
        csv_rows = csv.DictReader(file)
        require(csv_rows.fieldnames == COLUMNS and list(csv_rows) == rows, "manifest drift")
    return records


def compare_cold(first: Path, cold: Path, expected: dict[str, Record]) -> tuple[dict, dict]:
    a = verify_split(first, expected)
    b = verify_split(cold, expected)
    require((first / "inputs.csv").read_bytes() == (cold / "inputs.csv").read_bytes(), "manifest bytes")
    for key in a:
        require(stable_record(a[key]) == stable_record(b[key]), "cold replay diverged")
        require(a[key]["instance"] != b[key]["instance"], "database reused")
        require(a[key]["run_ref"] != b[key]["run_ref"], "run reused")
    return a, b


def business_keys(record: Record) -> tuple[str, str]:
    """Normalize request numbers, remove clocks, retain actual decisions and dependencies."""
    structure, operands = [], []
    requests = {}
    for seq, cmd in enumerate(record["commands"], 1):
        state = record["snapshots"][str(seq)]
        op = cmd["op"]
        if op == "split":
            operands.append(cmd["parts"])
        elif op in ("give", "take"):
            request = cmd["request"]
            row = state["gives"][request]
            if op == "give":
                requests[request] = len(requests)
            structure.append([op, row["status"]])
            operands.append([requests[request], row["leg"], row["sender"], row["to"]])
        elif op == "close" and requests:
            statuses = [state["gives"][r]["status"] for r in requests]
            structure.append([op, sorted(statuses)])
            operands.append(statuses)
        elif op in ("pause", "resume"):
            structure.append([op, cmd["scope"]])
        elif op == "check":
            task = state["tasks"][cmd["scope"]]
            structure.append([op, task["scope"], task["status"], sorted(task["blockers"])])
            operands.append([cmd.get("action", "run"), task["dependencies"]])
    require(bool(structure), "empty signature")
    return digest([structure, operands]), digest(structure)


def historical_inputs(folder: Path) -> list[Record]:
    """Only original producer records, no historical grades, references or model responses."""
    with (folder / "inputs.csv").open(newline="") as file:
        rows = [r for r in csv.DictReader(file) if r["family"] in {"J03", "J19"} and r["view"] == "rich"]
    require(Counter(r["family"] for r in rows) == {"J03": 12, "J19": 12}, "historical coverage")
    result = []
    for row in rows:
        record = read(folder / "events" / (row["event"] + ".json"))
        require(digest(record["commands"]) == row["source_group"], "historical command drift")
        data = (folder / "inputs" / (row["case_id"] + ".json")).read_bytes()
        require(hashlib.sha256(data).hexdigest() == row["input_sha256"], "historical input drift")
        record["fragments"] = json.loads(data)["fragments"]
        result.append(record)
    return result


def compare_events(current: list[Record], prior: list[Record]) -> Record:
    full, shape = zip(*(business_keys(r) for r in current))
    old_full, old_shape = zip(*(business_keys(r) for r in prior))
    require(len(set(full)) == len(current) and not set(full).intersection(old_full), "business overlap")
    old_text = {digest([f["text"] for f in r["fragments"]]) for r in prior}
    evidence = [
        digest([f["text"] for f in view["fragments"]])
        for r in current for view in paired_inputs(r).values()
    ]
    require(len(set(evidence)) == 2 * len(current) and not set(evidence).intersection(old_text), "log overlap")
    return dict(business_keys=len(set(full)), structures=len(set(shape)),
                prior_events=len(prior), shared_structures=len(set(shape).intersection(old_shape)))


def audit(first: Path, cold: Path, plan: Path, history: Path, manifest_sha256: str) -> Record:
    manifest = hashlib.sha256((first / "inputs.csv").read_bytes()).hexdigest()
    require(manifest == manifest_sha256, "unfrozen manifest")
    sealed = read(plan)
    require(Counter(r["family"] for r in sealed.values()) == {"J03": 6, "J19": 6}, "event inventory")
    by_instance = [[], []]
    controls = []
    confirm = []
    for suffix, params in [("", sealed), ("-dev", DEV), ("-adjacent", adjacent_examples())]:
        runs = compare_cold(first.with_name(first.name + suffix), cold.with_name(cold.name + suffix), params)
        for records, destination in zip(runs, by_instance, strict=True):
            destination.extend(records.values())
        group = controls if suffix else confirm
        group.extend(row for key, row in runs[0].items() if key.startswith("receipts/"))
    all_runs = by_instance[0] + by_instance[1]
    require(len({r["run_ref"] for r in all_runs}) == len(all_runs), "repeated run")
    require(all(len({r["instance"] for r in records}) == 1 for records in by_instance), "mixed database")
    require(paired_inputs(controls[0])["limited"] == paired_inputs(controls[2])["limited"], "twin drift")
    return dict(
        manifest=manifest, plan=digest(sealed), databases=2, runs_each=len(by_instance[0]),
        commands_each=sum(len(r["commands"]) for r in by_instance[0]),
        expected_rejections_each=sum(not a["ok"] for r in by_instance[0] for a in r["responses"]),
        confirm_commands_with_controls=sum(len(r["commands"]) for r in confirm) * 2,
        **compare_events(confirm, historical_inputs(history) + controls),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("cold", type=Path)
    parser.add_argument("--private-plan", required=True, type=Path)
    parser.add_argument("--history", required=True, type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.first, args.cold, args.private_plan, args.history, args.manifest_sha256)))
