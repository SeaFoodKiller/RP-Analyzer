"""T3 only. Verify admitted source bytes, membership and evaluator custody without producer imports."""

from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

INPUT_SHA = "3878ad5ca83b76c794b2a2d50dfcf0bc00e011ed6a81555793838fdec3d0b1ca"
HISTORICAL_REFERENCE_SHA = "dcadba52d16cece968acc72260f13ac8f7cee025d9b22141d879f58422e35efa"
REFERENCE_VERSION = "M1-CLOSE-01-public"
REFERENCE_SHA = "17cc5bc7fc0f75088a8012aef95731bad7e3737dc498f45aaa27502a0e4e68bd"
ROOT = Path(__file__).resolve().parents[5]
SCOPE = dict(instance="rp-fiction", project="demo", environment="sim", launchId=61)


def require(ok: bool, issue: str) -> None:
    if not ok:
        raise ValueError(issue)


def strict_json(raw: bytes) -> object:
    def unique(fields):
        result = dict(fields)
        require(len(result) == len(fields), "duplicate field")
        return result

    def invalid(_):
        raise ValueError("invalid number")

    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=invalid)


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value: object) -> str:
    return sha256(canonical(value)).hexdigest()


def inspect_subject(row: dict) -> list[dict]:
    request, source, q = row["request"], row["evidence"], row["question"]
    require({k: request[k] for k in SCOPE} == SCOPE == source["scope"]
            and request["attemptId"] == 101 and request["cutoff"] == source["capturedAt"]
            and set(source) == {"items", "reads", "capturedAt", "scope"}, "source")
    failed, retry = sorted(source["items"], key=lambda x: x["id"])
    require((failed["id"], retry["id"], failed["status"], retry["status"]) == (101, 102, "FAILED", "PASSED")
            and failed["launchId"] == retry["launchId"] == SCOPE["launchId"]
            and failed["testCaseId"] == retry["testCaseId"] == q["operation"]
            and retry["retries"] == [{k: failed[k] for k in ("id", "uuid", "status")}], "binding")
    read, = source["reads"]
    logs = read["logs"]
    require(read["itemId"] == 101 and read["outcome"] == "ok" and read["total"] == len(logs) == 5
            and read["pages"] == [1] and read["pageSize"] >= len(logs)
            and read["snapshot"] == q["snapshot"] and len({x["id"] for x in logs}) == 5, "coverage")
    for event in logs:
        require(event["itemId"] == 101 and datetime.fromisoformat(event["time"]) <
                datetime.fromisoformat(source["capturedAt"]), "observation")
    assertion, = [x["assertion"] for x in logs if "assertion" in x]
    require(assertion["id"] == request["assertionId"] and assertion["snapshot"] == q["snapshot"]
            and assertion["expected"] != assertion["actual"]
            and all(type(assertion[k]) is str and assertion[k] for k in ("expected", "actual")), "assertion")
    entries = [x for x in logs if "text" in x]
    require(len(entries) == 4, "missing messages")
    for event in entries:
        require(event["visible"] is True and event["scope"] == SCOPE and event["attemptId"] == 101
                and all(event[k] == q[k] for k in ("step", "operation", "snapshot"))
                and event["request_id"] in ("", q["request_id"]) and event["text"].strip(), "binding")
    require("export" not in canonical(q).decode().lower() and
            not any("export" in x["text"].lower() for x in entries), "teaching leakage")
    return entries

def check_inventory(rows: list[dict], refs: dict) -> dict:
    cases = {r["case_no"]: r for r in rows}
    require(len(rows) == 16 and set(cases) == set(range(1, 17)), "case inventory")
    require(set(refs) == set(cases), "missing reference")
    require(Counter(r["family"] for r in rows) == dict.fromkeys(("request", "replay", "cleanup", "quote"), 4),
            "family inventory")
    pairs = defaultdict(list)
    positions, ranks, severities, formats = Counter(), Counter(), Counter(), Counter()
    for n, row in cases.items():
        logs = inspect_subject(row)
        allowed = refs[n]
        require(isinstance(allowed, list) and len(allowed) == len(set(allowed))
                and set(allowed) <= {e["id"] for e in logs}, "invalid source reference")
        pairs[row["pair"]].append(n)
        for pos, event in enumerate(logs):
            if event["id"] in allowed:
                positions[pos] += 1
                ranks[sum(len(e["text"]) < len(event["text"]) for e in logs)] += 1
                severities[event["severity"]] += 1
                formats["=" in event["text"]] += 1
    require(set(pairs) == set(range(1, 9)) and len({r["question"]["operation"] for r in rows}) == 8,
            "pair inventory")
    for a, b in pairs.values():
        left, right = deepcopy(cases[a]), deepcopy(cases[b])
        left.pop("case_no")
        right.pop("case_no")
        changes = []
        for x, y in zip(inspect_subject(left), inspect_subject(right), strict=True):
            if x.pop("text") != y.pop("text"):
                changes.append(x["id"])
        require(len(changes) == 1 and canonical(left) == canonical(right), "twin drift")
        require(bool(refs[a]) != bool(refs[b]) and refs[a] + refs[b] == changes, "contrast")
    require(positions == ranks == dict.fromkeys(range(4), 2)
            and severities == {"INFO": 4, "WARN": 4} and formats == {True: 4, False: 4}, "imbalance")
    return cases


def admit(inputs: Path, key: Path) -> tuple[dict, dict]:
    require(not key.resolve().is_relative_to(ROOT) and not key.is_symlink()
            and not key.stat().st_mode & 0o077, "custody")
    raw, secret = inputs.read_bytes(), key.read_bytes()
    require(sha256(raw).hexdigest() == INPUT_SHA, "input revision")
    require(sha256(secret).hexdigest() == REFERENCE_SHA, "reference revision")
    references = strict_json(secret)
    require(references["version"] == REFERENCE_VERSION, "reference contract")
    refs = {int(n): ids for n, ids in references["accepted"].items()}
    return check_inventory(strict_json(raw), refs), refs
