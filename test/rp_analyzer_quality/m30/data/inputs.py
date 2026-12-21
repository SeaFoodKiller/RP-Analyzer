"""Generate deterministic, read-only responses for two independent project readers."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5


VERSION = "m30-rp-v1"
DIGEST = "bbf490159243fc97a0a146641eff880513071d7a9f79f33533e19c179bed1727"
PROJECTS = {
    "demo_clearing": ("svc_clearing", "RP_CLEARING_KEY"),
    "demo_trading": ("svc_trading", "RP_TRADING_KEY"),
}
LAUNCH, SUITE, ORIGINAL, PEER, RETRY, PASSED = 10562, 89730, 89731, 89732, 89733, 89734


def encode(value: object) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()


def stamp(second: int) -> str:
    return f"2026-01-02T14:05:{second:02d}Z"


def page(rows: list[dict], number: int = 1, size: int = 20) -> dict:
    start = (number - 1) * size
    return dict(content=rows[start:start + size], page=dict(
        number=number, size=size, totalElements=len(rows), totalPages=(len(rows) + size - 1) // size,
    ))


def log_path(root: str, owner: int, number: int) -> str:
    return f"{root}/log?filter.eq.item={owner}&page.page={number}&page.size=20&page.sort=logTime,DESC"


def response(operation: str, body: dict, target: int | None = None, page: int | None = None) -> dict:
    return dict(operation=operation, target=target, page=page, status=200, body=body)


def variants(project: str) -> dict:
    """Materialize the exact path and reply for each available GET in every view."""
    root = f"/api/v1/{project}"
    launch_path = f"{root}/launch/{LAUNCH}"
    original_path = f"{root}/item/{ORIGINAL}"
    first = log_path(root, ORIGINAL, 1)
    second = log_path(root, ORIGINAL, 2)

    def uid(number: int) -> str:
        return str(uuid5(NAMESPACE_URL, f"rp-analyzer/public/{VERSION}/{project}/{number}"))

    identity = dict(userId=PROJECTS[project][0], userRole="USER",
                    assignedProjects={project: {"projectRole": "MEMBER"}})
    launch = dict(id=LAUNCH, uuid=uid(LAUNCH), status="FAILED", mode="DEBUG", hasRetries=False,
                  attributes=[dict(key="pf.env", value="lab"), dict(key="pf.seed_run", value="public-local")],
                  startTime=stamp(0), endTime=stamp(59))
    suite = dict(id=SUITE, uuid=uid(SUITE), launchId=LAUNCH, type="SUITE", status="FAILED",
                 hasStats=True, hasChildren=True, hasNestedSteps=False, startTime=stamp(1), endTime=stamp(58))
    original = dict(id=ORIGINAL, uuid=uid(ORIGINAL), launchId=LAUNCH, parent=SUITE, type="STEP",
                    name="Check status", testCaseId="status-07", status="FAILED", hasStats=True,
                    hasChildren=False, hasNestedSteps=False, startTime=stamp(2), endTime=stamp(40))
    peer = original | dict(id=PEER, uuid=uid(PEER), testCaseId="status-08")
    passed = original | dict(id=PASSED, uuid=uid(PASSED), testCaseId="status-09", status="PASSED")

    def assertion(name: str, value: object) -> str:
        return encode({"assertion": dict(id=name, expected="READY", actual=value)}).decode().strip()

    base = 41000 if project == "demo_clearing" else 51000
    value = "PENDING" if project == "demo_clearing" else "WAITING"
    event = dict(id=base, itemId=ORIGINAL, time=stamp(10), level="error", message=assertion("status-07", value))
    other = event | dict(id=base + 100, itemId=PEER, message=assertion("status-08", "BUSY"))

    stable = {
        "/api/users": response("identity", identity),
        launch_path: response("launch", launch, LAUNCH),
        f"{root}/item/{SUITE}": response("suite", suite, SUITE),
        original_path: response("item", original, ORIGINAL),
        f"{root}/item/{PEER}": response("item", peer, PEER),
        f"{root}/item/{PASSED}": response("item", passed, PASSED),
        first: response("logs", page([event]), ORIGINAL, 1),
        log_path(root, PEER, 1): response("logs", page([other]), PEER, 1),
        log_path(root, PASSED, 1): response("logs", page([]), PASSED, 1),
    }
    views = {"stable": stable}

    def copy(name: str, source: str = "stable") -> dict:
        views[name] = deepcopy(views[source])
        return views[name]

    for name, path in (("pending", launch_path), ("reopened", launch_path), ("pending_item", original_path)):
        row = copy(name)[path]["body"]
        row["status"] = "IN_PROGRESS"
        del row["endTime"]

    copy("wrong_owner")[original_path]["body"]["launchId"] = LAUNCH + 1
    copy("changed_uuid")[original_path]["body"]["uuid"] = uid(99999)
    copy("changed_launch_uuid")[launch_path]["body"]["uuid"] = uid(88888)
    copy("changed_cutoff")[launch_path]["body"]["endTime"] = stamp(58)
    copy("wrong_environment")[launch_path]["body"]["attributes"][0]["value"] = "other"
    copy("invalid_assertion")[first]["body"]["content"][0]["message"] = assertion("status-07", False)
    copy("changed_assertion")[first]["body"]["content"][0]["message"] = assertion("status-07", "CANCELLED")

    # Keep a retry list and its item detail consistent, even under a change of final attempt.
    listing = f"{root}/item?filter.eq.launchId={LAUNCH}&filter.eq.hasRetries=true&page.page=1&page.size=30"
    for name, status, index in (("retry", "PASSED", RETRY), ("changed_retry", "FAILED", RETRY + 2)):
        view = copy(name)
        view[launch_path]["body"]["hasRetries"] = True
        prior = view[original_path]["body"]
        del prior["launchId"]
        final = original | dict(id=index, uuid=uid(index), status=status, startTime=stamp(42), endTime=stamp(55),
                                retries=[prior])
        view[listing] = response("retries", page([final], size=30), LAUNCH, 1)
        view[f"{root}/item/{index}"] = response("item", final, index)
        view[log_path(root, index, 1)] = response("logs", page([]), index, 1)

    rows = [dict(id=base + n, itemId=ORIGINAL, time=stamp(10 + n), level="info",
                 message=f"Unstructured local marker {n:02d}") for n in range(20, 0, -1)] + [event]
    late = rows[0] | dict(id=base + 21, time=stamp(31))
    replacement = rows[0] | dict(id=base + 22)
    for name, records in (
        ("zero", []), ("pages", rows), ("late", [late, *rows]), ("replaced", [replacement, *rows[1:]]),
        ("late_single", [late, event]), ("replaced_single", [event | dict(id=base + 22)]),
    ):
        view = copy(name)
        view[first] = response("logs", page(records), ORIGINAL, 1)
        if len(records) > 20:
            view[second] = response("logs", page(records, 2), ORIGINAL, 2)

    copy("duplicate_log", "pages")[second]["body"]["content"][0]["id"] = rows[0]["id"]
    copy("wrong_log_owner", "pages")[second]["body"]["content"][0]["itemId"] = PEER
    copy("reordered", "pages")[first]["body"]["content"][:2] = rows[1::-1]
    for name, status in (("truncated", 404), ("denied", 403), ("timeout", None)):
        copy(name, "pages")[second].update(status=status, body=None)
    copy("denied_first")[first].update(status=403, body=None)
    copy("identity_timeout")["/api/users"].update(status=None, body=None)
    copy("alternate_reader")["/api/users"]["body"]["userId"] = "other_reader"
    copy("wrong_project")["/api/users"]["body"]["assignedProjects"] = {"other": {"projectRole": "MEMBER"}}
    copy("administrator")["/api/users"]["body"].update(
        userRole="ADMINISTRATOR", assignedProjects={project: {"projectRole": "PROJECT_MANAGER"}},
    )
    for reply in copy("revoked").values():
        reply.update(status=403, body=None)
    return views


def bundle() -> dict:
    """Schedules describe injection points only. The source never controls the worker."""
    return {
        "version": VERSION,
        "projects": {project: variants(project) for project in PROJECTS},
        "interruptions": [
            "before_first_checkpoint", "reserved_before_send", "sent_before_acknowledgement",
            "bound_before_log", "first_page_saved_before_checkpoint", "checkpoint_before_commit",
            "committed_before_exit", "lease_expired_before_late_response",
        ],
        "clock_delta_us": [664854, -664854],
        "historical_scope": {
            "source": "docs/phases/M2_1_HANDOFF.md",
            "revision": "55b0ca8c3925883786358ec63cab4c9f42d9f19c",
            "instance_version": "26.0.7",
            "records": ["S1", "failure_then_pass", "failure_then_failure"],
            "s1_target_reference": "m21-target-s1.json",
            "historical_reader": "ADMINISTRATOR",
            "current_ordinary_reader": "unverified",
        },
    }


def verify(directory: Path) -> dict:
    data = (directory / "bundle.json").read_bytes()
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError("bundle drift")
    return json.loads(data)


def prepare(directory: Path) -> dict:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = encode(bundle())
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError("generator drift")
    with (directory / "bundle.json").open("xb") as file:
        file.write(data)
    with (directory / "control.json").open("xb") as file:
        file.write(encode({"scenario": "stable", "rules": []}))
    return verify(directory)
