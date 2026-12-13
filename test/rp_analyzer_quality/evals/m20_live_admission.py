"""Evaluator-only GET probe for the marked S1 synthetic launch. No investigation or writes."""

from collections.abc import Callable
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import quote
from uuid import NAMESPACE_URL, uuid5

from .m20_rp import LocalReader

# Frozen public C01 status observation, encoded as one synthetic RP log message.
ASSERTION = '{"assertion":{"id":"state-1","expected":"READY","actual":"PENDING"}}'


class Rejected(ValueError):
    """Diagnostics carry only the failed check, never a row or restricted locator."""


def check(ok: bool, reason: str) -> None:
    if not ok:
        raise Rejected(reason)


def number(value: object) -> bool:
    return type(value) is int and value > 0


def instant(value: str) -> datetime:
    stamp = datetime.fromisoformat(value)
    check(stamp.tzinfo is not None, "unknown_timezone")
    return stamp


def page(body: dict, expected: int, index: int = 1) -> list[dict]:
    """A complete page may contain only part of the assigned search."""
    meta, rows = body["page"], body["content"]
    check(all(type(meta[k]) is int for k in ("number", "size", "totalElements", "totalPages"))
          and meta["number"] == index and meta["size"] == 20 and meta["totalElements"] == expected
          and (meta["totalPages"] == (expected + 19) // 20 or expected == 0 and meta["totalPages"] == 1)
          and isinstance(rows, list) and len(rows) == min(20, expected - 20 * (index - 1)), "page")
    return rows


def lineage(get: Callable[[str], dict], pin: dict, root: str) -> tuple[dict, dict]:
    """Resolve the unique marker, then corroborate both children before any log requests."""
    marker = quote("pf.seed_run:" + pin["marker"], safe="")
    launch, = page(get(f"{root}/launch/mode?filter.has.compositeAttribute={marker}&page.page=1&page.size=20"), 1)
    launch_id = launch["id"]
    check(number(launch_id) and launch["uuid"] == pin["launch_uuid"], "launch")
    detail = get(f"{root}/launch/{launch_id}")
    for record in (launch, detail):
        check(number(record["id"]) and record["id"] == launch_id and record["uuid"] == pin["launch_uuid"]
              and record["status"] == "FAILED" and record["mode"] == "DEBUG"
              and record["name"] == "rp-analyzer-m20-s1" and record["hasRetries"] is False, "launch")
        for key, value in (("pf.env", "sim"), ("pf.seed_run", pin["marker"])):
            check([a["value"] for a in record["attributes"] if a.get("key") == key] == [value], "attributes")
        check(instant(record["startTime"]) == instant(pin["start"])
              and instant(record["endTime"]) == instant(launch["endTime"]) <= datetime.now(timezone.utc), "cutoff")

    query = f"{root}/item?filter.eq.launchId={launch_id}&page.page=1&page.size=20"
    inventory = page(get(query + "&filter.eq.hasStats=true"), 2)
    children = page(get(query + "&filter.eq.hasStats=false"), 2)
    check(len({row["id"] for row in inventory + children}) == 4, "duplicate_item")

    def bind(name: str, parent: dict, kind: str, status: str, nested: bool = False) -> dict:
        selected = [r for r in (children if nested else inventory) if r["uuid"] == pin[name + "_uuid"]]
        check(len(selected) == 1 and number(selected[0]["id"]), "item")
        listed, = selected
        item = get(f"{root}/item/{listed['id']}")
        for row in (listed, item):
            check(number(row["id"]) and row["id"] == listed["id"] and row["uuid"] == listed["uuid"]
                  and number(row["launchId"]) and row["launchId"] == launch_id
                  and row["type"] == kind and row["status"] == status
                  and row["hasStats"] is (not nested), "item_scope")
            if kind == "STEP":
                check(number(row["parent"]) and row["parent"] == parent["id"], "parent")
            else:
                check(row.get("parent") is None, "suite")
            # RP 26.0.7 marks the failed step as nested even with hasChildren=false.
            check(row["hasChildren"] is (name == "suite") and row["hasNestedSteps"] is (name == "parent"),
                  "nested")
            if name == "parent":
                check(row["testCaseId"] == "m20-status-check", "test_case")
            check(instant(parent["startTime"]) <= instant(row["startTime"]) == instant(item["startTime"])
                  <= instant(row["endTime"]) == instant(item["endTime"]) <= instant(parent["endTime"]), "window")
        return item

    suite = bind("suite", launch, "SUITE", "FAILED")
    original = bind("parent", suite, "STEP", "FAILED")
    first = bind("a", original, "STEP", "PASSED", True)
    second = bind("b", original, "STEP", "FAILED", True)
    check(instant(first["endTime"]) < instant(second["startTime"]), "child_order")
    return first, second


def check_logs(rows: list[dict], child: dict) -> str:
    """Twenty ordinary rows cannot settle whether this child owns a matching assertion."""
    check(len(rows) in (20, 21), "truncated")
    seen = set()
    previous = None
    for position, row in enumerate(rows, 1):
        check(number(row["itemId"]) and row["itemId"] == child["id"]
              and number(row.get("launchId", child["launchId"]))
              and row.get("launchId", child["launchId"]) == child["launchId"]
              and number(row["id"]) and row["id"] not in seen, "log_owner_or_duplicate")
        seen.add(row["id"])
        when = instant(row["time"])
        check(instant(child["startTime"]) <= when <= instant(child["endTime"])
              and (previous is None or when < previous), "log_order_or_window")
        previous = when
        # This fixture has no separate RP assertion field or attachment. Do not parse arbitrary text.
        check("assertion" not in row and not row.get("binaryContent"), "unexpected_payload")
        if position == 21:
            check(row["level"] == "error" and row["message"] == ASSERTION, "target")
        else:
            check(row["level"] == "info" and row["message"] == f"Polling job status {21 - position:02d}", "ordinary_log")
    return "partial" if len(rows) == 20 else "target_at_21"


def admit(reader: LocalReader, pin: dict) -> dict:
    project = pin["project"]
    marker = pin["marker"]
    check(re.fullmatch(r"[A-Za-z0-9_-]+_personal", project)
          and re.fullmatch(r"m20-s1-[a-f0-9]{32}", marker), "locator")
    for name in ("launch", "suite", "parent", "a", "b"):
        expected = uuid5(NAMESPACE_URL, f"rp-analyzer-m20-s1/{project}/{marker}/{name}")
        check(pin[name + "_uuid"] == str(expected), "locator")

    def get(path: str, *, turn: bool = False) -> dict:
        reply = reader.get(path, extra_page=turn)
        check(type(reply["status"]) is int and reply["status"] == 200, "read_failed")
        return reply["body"]

    viewer = get("/api/users")
    check(viewer["userRole"] == "ADMINISTRATOR" and viewer["userId"] + "_personal" == project
          and viewer["assignedProjects"][project]["projectRole"] == "PROJECT_MANAGER", "local_identity")
    root = f"/api/v1/{project}"
    first, second = lineage(get, pin, root)

    def read(child: dict, total: int, index: int = 1) -> list[dict]:
        path = f"{root}/log?filter.eq.item={child['id']}&page.page={index}&page.size=20&page.sort=logTime,DESC"
        return page(get(path, turn=index > 1), total, index)

    def observe() -> list[dict]:
        read(first, 0)
        prefix = read(second, 21)
        check(check_logs(prefix, second) == "partial", "prefix")
        rows = prefix + read(second, 21, 2)
        check(check_logs(rows, second) == "target_at_21", "incomplete")
        return rows

    rows = observe()
    check(rows == observe(), "unstable_repeat")
    refs = [[r["id"], r["itemId"], r["time"]] for r in rows]
    return dict(status="ADMITTED", child_a=0, child_b=21, first_page="partial", target_position=21,
                ordered_sha256=sha256(json.dumps(refs, separators=(",", ":")).encode()).hexdigest())


def main() -> int:
    reader = None
    try:
        flag, path = sys.argv[1:]
        check(flag == "--local-scope", "arguments")
        pin = json.loads(Path(path).read_bytes())
        reader = LocalReader(os.environ["RP_API_KEY"], request_limit=20, seconds=30)
        result = admit(reader, pin)
    except (ValueError, KeyError, OSError, TypeError, OverflowError, AttributeError) as error:
        status = "FAILED" if reader and reader.counts["http"] else "BLOCKED"
        result = dict(status=status, reason=str(error) if isinstance(error, Rejected) else "input_or_read")
    print(json.dumps(result | dict(counts=reader.counts if reader else {}, observed=datetime.now(timezone.utc).isoformat())))
    return int(result["status"] != "ADMITTED")


if __name__ == "__main__":
    raise SystemExit(main())
