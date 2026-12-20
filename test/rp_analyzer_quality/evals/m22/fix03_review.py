"""Offline challenges to the evaluator using only copies of the public 90d614e comparison."""

import argparse
from collections import Counter
from collections.abc import Iterator
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

from ..experiments.m2eval.projection import prepare
from ..experiments.m2eval.readback import compare
from .fix02_grades import audit_native, grade_version
from .grades import digest, same


def read(path: Path) -> dict:
    return json.loads(path.read_bytes())


def changed_observations(key: str, original: dict) -> Iterator[tuple[str, dict, bool]]:
    """Change one obligation at a time. Reconcile redundant copies and checksums."""
    if key == "dispatch_short":
        copy = deepcopy(original)
        copy["timing"]["wire"][0]["timeout"] = True
        yield "non-numeric identity timeout", copy, False
        for delay, valid in ((10, False), (.5, False), (-.5, False), (0, True)):
            copy = deepcopy(original)
            timing = copy["timing"]
            if delay:
                timing["wire"][1]["time_ns"] += int(delay * 1e9)
            else:
                # Move the entire local clock together. No cross-machine synchronization is needed.
                timing["sampled_ns"] += 10**10
                copy["barriers"][0]["time_ns"] += 10**10
                for entry in timing["wire"]:
                    entry["time_ns"] += 10**10
            yield f"wire delay {delay}", copy, valid
    elif key in ("B1_complete", "B1_timeout"):
        for change, valid in ((dict(capturedAt="2026-01-02T22:05:35+08:00"), True),
                              (dict(capturedAt="2026-01-02T14:05:34.999999Z"), False),
                              (dict(capturedAt="2026-01-02T14:05:16Z"), False),
                              (dict(launchId=172), False), (dict(project="other"), False)):
            copy = deepcopy(original)
            job = copy["sql"]["job"]
            row, = copy["sql"]["reports"]
            for evidence in row["result"]["evidence"]:
                if evidence["id"] in {"logs:79", "log:910"}:
                    evidence.update(change)
            copy["replies"][0]["result"] = deepcopy(row["result"])
            row["checksum"] = digest([job["job"], 1, job["spec"], job["snapshot"], row["report_id"], row["result"]])
            yield str(change), copy, valid
    elif key == "review1_wrong":
        for seq, field, value in (
            (2, "hasRetries", True), (2, "uuid", "foreign"),
            (12, "hasStats", True), (12, "launchId", 172), (12, "parent", 75), (12, "hasNestedSteps", True),
            (17, "scope", {"project": "other"}), (17, "attemptId", 102),
            (19, "launchId", 172), (19, "invalid_assertion", True),
        ):
            copy = deepcopy(original)
            for stage in ("before", "sql"):
                if seq > len(copy[stage]["attempts"]):
                    continue
                saved = copy[stage]["attempts"][seq-1]
                body = saved["response"]
                row = body["content"][0] if "content" in body else body
                row[field] = value
                saved["checksum"] = digest([saved["job"], 1, seq, copy[stage]["job"]["snapshot"],
                                            saved["path"], saved["outcome"], body])
            yield f"cache {seq} {field}", copy, False
        copy = deepcopy(original)
        copy["barriers"][0]["generation"] = 2
        yield "wrong checkpoint generation", copy, False
        copy = deepcopy(original)
        copy["sql"]["attempts"][-1]["target"] = 62
        yield "membership targets a business item", copy, False
        for seq in (1, 18):
            copy = deepcopy(original)
            events = copy["journal"]
            i, j = [next(n for n, event in enumerate(events) if event["seq"] == s) for s in (seq, seq+1)]
            events[i], events[j] = events[j], events[i]
            yield f"GET before authority {seq}", copy, False
        copy = deepcopy(original)
        copy["journal"].sort(key=lambda r: r["generation"], reverse=True)
        yield "other process file first", copy, True
        for offset in (-1, -2):
            copy = deepcopy(original)
            sql = copy["sql"]
            sql["reports"][0]["committed_at"] = sql["attempts"][offset]["saved_at"]
            yield f"commit relative to final authorization {offset}", copy, offset == -1
        for generation in (1, 2.0):
            copy = deepcopy(original)
            copy["replies"][0]["generation"] = generation
            yield f"caller {generation}", copy, False


def dispatch_controls(history: Path, sources: dict) -> None:
    """Vary SQL instants together in both snapshots. Leave worker clocks independent."""
    for key in ("dispatch_short", "dispatch_expired", "dispatch_takeover"):
        record = read(history / "native" / key / "observations.json")
        expired = key == "dispatch_expired"
        start = datetime.fromisoformat(record["sql"]["attempts"][1]["reserved_at"])
        if expired:
            deadline = datetime.fromisoformat(record["sql"]["job"]["deadline"])
            for offset in (-1, 0, 1):
                row = deepcopy(record)
                settled = deadline.astimezone(timezone(timedelta(hours=8))) + timedelta(microseconds=offset)
                row["sql"]["attempts"][1]["saved_at"] = settled.isoformat()
                actual = audit_native(key, sources[key], row)
                same(actual["grade"], int(offset >= 0), "expiry boundary")
                same(actual["errors"], {"budget": "invalid_budget"} if offset < 0 else {}, "expiry attribution")
                print(key, "settlement", offset, "us", actual["status"])
        for control in ("equal", "early", "deadline", "generation", "worker", "late", "settled"):
            if control in ("late", "settled") and not expired:
                continue
            row = deepcopy(record)
            sql = row["sql"]
            if control == "deadline":
                sql["job"]["deadline"] = (start - timedelta(microseconds=1)).isoformat()
            elif control == "worker":
                event = (row["replies"] or row["barriers"])[0]
                event["generation"] += 1
            elif control in ("late", "settled"):
                deadline = datetime.fromisoformat(sql["job"]["deadline"])
                stamp = deadline + timedelta(seconds=1) if control == "late" else start - timedelta(microseconds=1)
                sql["attempts"][1]["saved_at"] = stamp.isoformat()
            else:
                for snapshot in (row["before"], sql):
                    identity, launch = snapshot["attempts"]
                    if control == "generation":
                        launch["generation"] += 1
                    else:
                        identity["saved_at"] = (start + timedelta(microseconds=int(control == "early"))).isoformat()
            actual = audit_native(key, sources[key], row)
            same(actual["grade"], int(control in ("equal", "late")), f"{key} {control}")
            print(key, control, actual["status"])


def verify_archived_grades(bundle: dict, history: Path) -> None:
    pairs = {row["key"] for row in bundle["pairs"]}
    sources = {row["key"]: bundle["sources"][row["source"]] for row in bundle["pairs"] + bundle["native"]}
    dispatch_controls(history, sources)
    controls = Counter()
    for arm, passing in (("baseline", 6), ("candidate", 10), ("native", 15)):
        grade = audit_native if arm == "native" else grade_version
        keys = set(sources) - pairs if arm == "native" else pairs
        same(sorted(p.name for p in (history / arm).iterdir()), sorted(keys), "assigned public cases")
        successes = 0
        for key in sorted(keys):
            slot = history / arm / key
            observed = read(slot / "observations.json")
            saved = read(slot / "grade.json")
            verdict = grade(key, sources[key], observed)
            same(verdict, {k: saved[k] for k in verdict}, f"changed historical verdict {arm}/{key}")
            successes += verdict["grade"]
            if arm != "baseline":
                for change, copy, valid in changed_observations(key, observed):
                    same(grade(key, sources[key], copy)["grade"], int(valid), f"{key} {change}")
                    controls["accepted" if valid else "rejected"] += 1
        same(successes, passing, arm)
        print(arm, successes, "/", len(keys))
    same(dict(controls), dict(accepted=5, rejected=29), "missing grader challenge")
    print("observations", dict(controls))


def verify_binding(inventory: Path, history: Path) -> None:
    """A copied grade or a same-score swap must be refused before any projection."""
    with TemporaryDirectory() as tmp:
        folder = copytree(history, Path(tmp) / "copy")
        _, arms = prepare(inventory, folder)
        same(dict(Counter(pair["result"] for pair in compare(arms).values())),
             dict(unchanged=6, improvement=4), "public comparison")
        base, candidate = folder / "baseline", folder / "candidate"
        replacements = [
            {base / "review1_wrong/grade.json": (candidate / "review1_wrong/grade.json").read_bytes()},
            {base / "C02/observations.json": (candidate / "C02/observations.json").read_bytes(),
             candidate / "C02/observations.json": (base / "C02/observations.json").read_bytes()},
            {base / f"C03/{file}.json": (candidate / f"C03/{file}.json").read_bytes() for file in ("grade", "observations")},
        ]
        for name, fields in (("candidate.json", dict(wheel="0"*64)),
                             ("candidate/C02/grade.json", dict(grade=True)),
                             ("baseline/review1_wrong/grade.json", dict(errors={})),
                             ("candidate/C03/grade.json", dict(status="FAIL"))):
            path = folder / name
            replacements.append({path: json.dumps(read(path) | fields, sort_keys=True).encode()})
        for replacement in replacements:
            originals = {path: path.read_bytes() for path in replacement}
            for path, data in replacement.items():
                path.write_bytes(data)
            try:
                prepare(inventory, folder)
            except ValueError:
                pass
            else:
                raise ValueError(f"projection accepted {next(iter(replacement)).relative_to(folder)}")
            for path, data in originals.items():
                path.write_bytes(data)
        print("projection refused", len(replacements), "inconsistent copies")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--history", type=Path, required=True)
    args = parser.parse_args()
    verify_archived_grades(read(args.inventory), args.history)
    verify_binding(args.inventory, args.history)
