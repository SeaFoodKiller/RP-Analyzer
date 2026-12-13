"""Rebuild or check the public M2.1 input inventory. No candidate or RP access."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from ..m20.inputs import log_sequences, r4_cases

# Hash of the entire v1 file, including the deliberately absent second page in truncated.
INPUTS_SHA256 = "a231abd05543c6286a1e1243fff85d986f13e5c1dc0e74d31fee43766f67a0af"


def _stamp(second: int) -> str:
    return f"2026-01-02T14:05:{second:02d}Z"


def _uuid(number: int) -> str:
    return str(uuid5(NAMESPACE_URL, f"rp-analyzer/public/nested/{number}"))


def _page(rows: list[dict], number: int = 1) -> dict:
    start = (number - 1) * 20
    return dict(content=deepcopy(rows[start:start + 20]),
                page=dict(number=number, size=20, totalElements=len(rows), totalPages=(len(rows) + 19) // 20))


def _message(actual: object) -> str:
    return json.dumps({"assertion": {"id": "queue-7", "expected": "DONE", "actual": actual}},
                      separators=(",", ":"))


def combined_cases() -> dict[str, dict]:
    """Route synthetic GETs by exact path. Keep the scenario key outside the application."""
    project = "demo_personal"
    viewer = dict(userId="demo", userRole="ADMINISTRATOR",
                  assignedProjects={project: {"projectRole": "PROJECT_MANAGER"}})
    launch = dict(id=43, uuid=_uuid(43), status="FAILED", mode="DEBUG", hasRetries=False,
                  attributes=[dict(key="pf.env", value="sim"), dict(key="pf.seed_run", value="public-nested")],
                  startTime=_stamp(0), endTime=_stamp(46))
    suite = dict(id=51, uuid=_uuid(51), launchId=43, type="SUITE", status="FAILED",
                 hasStats=True, hasChildren=True, hasNestedSteps=False, startTime=_stamp(1), endTime=_stamp(45))
    original = dict(id=62, uuid=_uuid(62), launchId=43, parent=51, type="STEP", status="FAILED",
                    hasStats=True, hasChildren=False, hasNestedSteps=True, testCaseId="check-queue",
                    startTime=_stamp(2), endTime=_stamp(44))
    first = dict(id=75, uuid=_uuid(75), launchId=43, parent=62, type="STEP", status="PASSED",
                 hasStats=False, hasChildren=False, hasNestedSteps=False, startTime=_stamp(3), endTime=_stamp(8))
    second = first | dict(id=79, uuid=_uuid(79), status="FAILED", startTime=_stamp(9), endTime=_stamp(43))
    rows = [dict(id=910 + n, itemId=79, time=_stamp(15 + n), level="info", message=f"Check queue {n:02d}")
            for n in range(20, 0, -1)]
    rows.append(dict(id=910, itemId=79, time=_stamp(15), level="error", message=_message("QUEUED")))

    target = dict(project=project, reader=viewer["userId"], environment="sim", launch=43,
                  launch_uuid=launch["uuid"], original=62, original_uuid=original["uuid"],
                  start=launch["startTime"], cutoff=launch["endTime"])
    root = f"/api/v1/{project}"

    def logs(owner: int, page: int) -> str:
        return f"{root}/log?filter.eq.item={owner}&page.page={page}&page.size=20&page.sort=logTime,DESC"

    last = logs(79, 2)
    bodies = {
        "/api/users": viewer,
        f"{root}/launch/43": launch,
        **{f"{root}/item/{item['id']}": item for item in (suite, original, first, second)},
        f"{root}/item?filter.eq.launchId=43&page.page=1&page.size=20&filter.eq.hasStats=false": _page([first, second]),
        logs(75, 1): _page([]),
        logs(79, 1): _page(rows),
        last: _page(rows, 2),
    }
    complete = dict(target=target, responses={path: dict(status=200, body=body) for path, body in bodies.items()})
    cases = {"complete": complete}
    for name in ("truncated", "page2_timeout", "denied_stale", "duplicate_id", "wrong_owner", "invalid_assertion"):
        cases[name] = deepcopy(complete)

    # A short budget reaches no second page. A timeout consumes an attempted read.
    del cases["truncated"]["responses"][last]
    cases["page2_timeout"]["responses"][last] = dict(status=None, body=None)
    cases["denied_stale"]["responses"][last]["status"] = 403
    for name, change in (("duplicate_id", {"id": rows[0]["id"]}),
                         ("wrong_owner", {"itemId": first["id"]}),
                         ("invalid_assertion", {"message": _message(False)})):
        cases[name]["responses"][last]["body"]["content"][0].update(change)
    return cases


def inventory() -> dict:
    return {"r4": r4_cases(), "logs": log_sequences(), "combined": combined_cases()}


def load_inventory(path: Path) -> dict:
    """Read the pinned bytes without regenerating missing or changed scenarios."""
    data = path.read_bytes()
    if sha256(data).hexdigest() != INPUTS_SHA256:
        raise ValueError("changed M2.1 inputs")
    return json.loads(data)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify is None:
        print(json.dumps(inventory(), sort_keys=True))
        return 0
    try:
        bundle = load_inventory(args.verify)
    except (OSError, ValueError):
        print("DATA_BLOCKED")
        return 2
    print("INVENTORY_OK", *(f"{group}={len(cases)}" for group, cases in bundle.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
