"""Check source histories and independence before any acquisition of confirmation reports."""

from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
from typing import Any

MCS = "3e7fe9fe614fe2e626ae763e67066646aaaccd67"
FAMILIES = {"J03", "J19"}
Record = dict[str, Any]


def require(condition: object, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(record: object) -> bytes:
    return json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode()


def read(path: Path) -> Record:
    return json.loads(path.read_bytes())


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def business_keys(receipt: Record) -> tuple[str, str]:
    """Remove presentation, timestamps, identifiers and idle clock ticks.

    Preserve allocation amounts, split structure, receiver decisions and the order,
    task and outcome of each check. A second fingerprint drops numeric arguments
    and request identity as well. Assertions cannot turn a reused history into a new one.
    """
    shape, actions = [], []
    requests: dict[str, int] = {}
    commands = receipt["commands"]
    gives = receipt["snapshots"][str(len(commands))].get("gives", {})
    for cmd, reply in zip(commands, receipt["responses"], strict=True):
        op = cmd["op"]
        if op in ("init", "clock", "account", "series"):
            continue
        result = reply.get("result") or {}
        outcome = [op, reply["code"]]
        parameters = {k: cmd[k] for k in ("lots", "qty", "price", "parts", "value", "accept",
                                           "dependencies", "buy_flag", "sell_flag") if k in cmd}
        if op in ("give", "take"):
            request = cmd["request"]
            parameters["request"] = requests.setdefault(request, len(requests))
            if "leg" in cmd:
                parameters["leg"] = cmd["leg"].split(":")[1:]
            outcome += [result["status"], gives[request]["status"]]
        if op == "check":
            outcome += [cmd["scope"], result.get("status"), sorted(result.get("blockers", []))]
        shape.append(outcome)
        actions.append([outcome, parameters])
    return digest(canonical(actions)), digest(canonical(shape))


def audit_history(a: Record, b: Record) -> None:
    """Check cold replay while allowing new process and wall-clock metadata."""
    for key in ("commands", "responses", "snapshots", "assertion", "sources", "removed_refs"):
        require(canonical(a[key]) == canonical(b[key]), f"cold mismatch {key}")
    require(a["mcs_sha"] == b["mcs_sha"] == MCS, "unexpected simulator")
    for record in (a, b):
        steps = zip(record["commands"], record["responses"], record["history"], strict=True)
        for seq, (command, response, history) in enumerate(steps, 1):
            require(history["command"] == command and history["response"] == response,
                    "history/response mismatch")
            require(response["seq"] == history["seq"] == seq, "missing command")
            snapshot = record["snapshots"][str(seq)]
            if response["ok"]:
                require(snapshot["seq"] == seq, "missing snapshot")
            else:
                require(command["op"] == "exercise" and response["code"] == "MANUAL_NOT_APPLICABLE"
                        and snapshot == record["snapshots"][str(seq-1)], "unexpected state change")
        require(record["commands"][0]["op"] == "init", "missing initialization")
    require(a["history"][0]["created"] != b["history"][0]["created"], "same run reused")


def inventory(root: Path, count: int) -> dict[str, dict[str, dict]]:
    pairs: dict[str, dict[str, dict]] = defaultdict(dict)
    seen = set()
    for row in rows(root / "inputs.csv"):
        key, event, variant = row["example"], row["event"], row["variant"]
        require(key not in seen and re.fullmatch(r"[a-zA-Z0-9_-]+", key), "example collision")
        require(re.fullmatch(r"[a-zA-Z0-9_-]+", event), "event key")
        require(variant not in pairs[event], "duplicate variant")
        path = root / "inputs" / f"{key}.json"
        data = read(path)
        require(digest(path.read_bytes()) == row["input_sha256"], "snapshot changed")
        require(set(data) == {"fragments"} and data["fragments"], "metadata or empty")
        refs = set()
        for fragment in data["fragments"]:
            require(set(fragment) == {"ref", "text"} and fragment["text"].strip(), "fragment")
            require(fragment["ref"] not in refs and fragment["ref"], "ambiguous ref")
            refs.add(fragment["ref"])
            require(not re.search(r"(?i)\b(J03|J19|rich|limited|confirm|gold|pilot|fixture|arm)\b",
                                  fragment["text"]), "leaked evaluation label")
        seen.add(key)
        pairs[event][variant] = row | data
    require(len(pairs) == 2 * count and len(seen) == 4 * count, "incomplete sample")
    for pair in pairs.values():
        require(set(pair) == {"rich", "limited"}, "unpaired event")
        require(pair["rich"]["family"] == pair["limited"]["family"], "family changed")
    require(Counter(p["rich"]["family"] for p in pairs.values()) == {f: count for f in FAMILIES},
            "incorrect family count")
    return pairs


def check_deletion(pair: dict[str, Record], receipt: Record) -> None:
    rich, limited = (pair[v]["fragments"] for v in ("rich", "limited"))
    removed = set(receipt["removed_refs"])
    universe = {r["ref"] for r in rich}
    require(removed and removed < universe, "no selective deletion")
    require([r for r in rich if r["ref"] not in removed] == limited, "non-target edits")
    require(set(receipt["sources"]) == universe and all(receipt["sources"].values()),
            "missing provenance")


def write_plan(pairs: dict, output: Path) -> None:
    with output.open("x", encoding="utf-8", newline="") as stream:
        names = ["family", "event", "variant", "example", "arm", "rep"]
        writer = csv.DictWriter(stream, fieldnames=names, extrasaction="ignore")
        writer.writeheader()
        for pair in pairs.values():
            for sample in pair.values():
                for arm in "AB":
                    writer.writerow(sample | {"arm": arm, "rep": 1})


def resolve(source: Record, locator: str) -> object:
    value = source
    for part in locator.split("."):
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def check_assertion(receipt: Record, control: Record) -> None:
    assertion = receipt["assertion"]
    seq = assertion["seq"]
    subject = assertion["target"]
    collection = "tasks" if receipt["family"] == "J19" else "gives"
    observed = receipt["snapshots"][str(seq)][collection][subject]["status"]
    require(observed == resolve(receipt, assertion["source"]) == assertion["actual"]
            and assertion["expected"] != observed, "failure construction")
    require((assertion | {"expected": observed}) == control["assertion"], "control assertion")
    require(receipt["run_ref"] != control["run_ref"], "control reused")
    for key in ("commands", "responses", "snapshots"):
        require(receipt[key] == control[key], "control has different execution")
    for run in (receipt, control):
        for locator in sum(run["sources"].values(), []):
            resolve(run, locator)
        assertion_text, = [f["text"] for f in run["fragments"]
                           if "failed" in f["text"] or "passed" in f["text"]]
        expected = run["assertion"]["expected"]
        require(subject in assertion_text and expected in assertion_text and observed in assertion_text,
                "assertion disclosure")
        require(("failed" in assertion_text) == (expected != observed), "assertion disposition")


def check_events(receipt: Record) -> set[str]:
    """Independently follow reservation, decision and expiry or per-task check order."""
    states, attempts = {}, Counter()
    coverage = set()
    for seq, (cmd, reply) in enumerate(zip(receipt["commands"], receipt["responses"], strict=True), 1):
        snapshot = receipt["snapshots"][str(seq)]
        op = cmd["op"]
        if op == "give":
            key = cmd["request"]
            require(snapshot["legs"][cmd["leg"]]["reserved"] == key, "reservation")
            states[key] = "PENDING"
        elif op == "take":
            key = cmd["request"]
            require(states[key] == "PENDING", "unmatched decision")
            states[key] = "ACCEPTED" if cmd["accept"] else "REJECTED"
        elif op == "close":
            states = {k: "EXPIRED" if v == "PENDING" else v for k, v in states.items()}
        elif op == "check":
            task = cmd["scope"]
            row = snapshot["tasks"][task]
            attempts[task] += 1
            require(row == reply["result"] and row["attempt"] == attempts[task]
                    and row["scope"] == task and row["revision"] == snapshot["revision"], "task binding")
            blockers = ["TIME"] if snapshot["at"] < row["gate"] else []
            for upstream in row["dependencies"]:
                state = snapshot["tasks"].get(upstream, {}).get("status", "SCHEDULED")
                if state != "COMPLETED":
                    blockers.append(f"{upstream}:{state}")
            require(sorted(blockers) == sorted(row["blockers"]), "dependency evidence")
            if len(blockers) > 1:
                coverage.add("joint")
            if attempts[task] > 1:
                coverage.add("round_change")
            if task == "FO" and row["status"] == "CHECKING_FAILED":
                coverage.add("upstream_check_failed")
        for request, status in states.items():
            require(snapshot["gives"][request]["status"] == status, "request state")
        coverage.update(states.values())
    return coverage


def admit(root: Path, historical: Path, out: Path) -> None:
    existing = [read(p) for p in historical.glob("*.json") if "J03" in p.name or "J19" in p.name]
    require(len(existing) == 24, "previous J03/J19 history incomplete")
    prior = [business_keys(record) for record in existing]
    audit, keys = {}, []
    steps = 0
    for split in ("-dev", "-adjacent", ""):
        first, cold = (root / f"{name}{split}" for name in ("first", "cold"))
        pairs = inventory(first, 1 if split else 6)
        require(pairs == inventory(cold, 1 if split else 6), "cold input drift")
        for event, pair in pairs.items():
            records = []
            for directory in ("receipts", "controls"):
                a, b = [read(path / directory / f"{event}.json") for path in (first, cold)]
                require(a["instance"] != b["instance"], "cold instance reused")
                audit_history(a, b)
                records.append(a)
                if not split:
                    steps += len(a["responses"])
            a, control = records
            require(a["fragments"] == pair["rich"]["fragments"], "different input")
            check_deletion(pair, a)
            check_assertion(a, control)
            coverage = check_events(a)
            if split:
                prior.append(business_keys(a))
            else:
                audit[event] = dict(coverage=sorted(coverage), history=digest(canonical(a)),
                                    control=digest(canonical(control)))
                keys.append(business_keys(a))
    require({"ACCEPTED", "REJECTED", "EXPIRED", "joint", "round_change", "upstream_check_failed"}
            <= {c for event in audit.values() for c in event["coverage"]}, "missing state")
    duplicates = {k for k, s in keys} & {k for k, s in prior}
    overlap = {s for k, s in keys} & {s for k, s in prior}
    require(len({k for k, s in keys}) == 12 and not duplicates, "reused business event")
    summary = dict(history_sha256=digest(canonical(audit)), per_copy_steps_with_controls=steps,
                   distinct_events=len(keys), structures=len({s for k, s in keys}),
                   previous_and_dev=len(prior), repeats=len(duplicates), structure_overlap=len(overlap),
                   inventory_sha256=digest((first / "inputs.csv").read_bytes()))
    write_plan(pairs, out / "plan_ab.csv")
    (out / "admission.json").write_bytes(canonical(summary))
    print(summary)


if __name__ == "__main__":
    import sys
    admit(*map(Path, sys.argv[1:]))
