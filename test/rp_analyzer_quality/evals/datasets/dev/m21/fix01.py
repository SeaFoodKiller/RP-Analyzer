"""Offline FIX-01 inputs. Only the selected target and responses enter a replay."""

from copy import deepcopy
from datetime import datetime, timedelta
import json

from .inputs import _page, _stamp, combined_cases

ROOT = "/api/v1/demo_personal"
LOGS = ROOT + "/log?filter.eq.item={}&page.page={}&page.size=20&page.sort=logTime,DESC"
FIRST, PREFIX, LAST = LOGS.format(75, 1), LOGS.format(79, 1), LOGS.format(79, 2)
COPY_KEYS = ("owner_removed", "denied", "unexecuted", "passed", "reason", "late")


def ownership_cases() -> dict[str, dict]:
    """Move the assertion to A. Vary one B1 ID and independently perturb B2."""
    base = combined_cases()["complete"]
    replies = base["responses"]
    first = replies[f"{ROOT}/item/75"]["body"]
    first["status"] = "FAILED"
    children, = [r["body"]["content"] for path, r in replies.items() if "/item?" in path]
    children[0] = first.copy()
    tail = replies[LAST]["body"]["content"][0]
    assertion = tail | dict(id=7441, itemId=first["id"], time=_stamp(6))
    replies[FIRST]["body"] = _page([assertion])
    tail.update(level="info", message="Polling")
    prefix = replies[PREFIX]["body"]["content"]
    for number, row in enumerate([*prefix, tail], 8001):
        row["id"] = number

    shared = deepcopy(base)
    shared["responses"][PREFIX]["body"]["content"][8]["id"] = assertion["id"]
    cases = {"distinct": base, "shared": shared}
    for name, case in list(cases.items()):
        duplicate = deepcopy(case)
        duplicate["responses"][LAST]["body"]["content"][0]["id"] = prefix[0]["id"]
        cases[name + "_duplicate"] = duplicate

    for name in ("shared_bad_time", "shared_total", "shared_timeout", "shared_denied"):
        cases[name] = deepcopy(shared)
    cases["shared_bad_time"]["responses"][LAST]["body"]["content"][0]["time"] = _stamp(8)
    drift = cases["shared_total"]["responses"][LAST]["body"]
    drift["page"]["totalElements"] = 22
    drift["content"].append(tail | dict(id=8022, time=_stamp(14)))
    cases["shared_timeout"]["responses"][LAST] = dict(status=None, body=None)
    cases["shared_denied"]["responses"][PREFIX]["status"] = 403
    return cases


def identity_replies() -> dict[str, dict]:
    """Inject a single membership response at a check chosen by the caller."""
    viewer = combined_cases()["complete"]["responses"]["/api/users"]["body"]
    replies = {str(code): dict(status=code, body=deepcopy(viewer)) for code in (401, 403, 503)}
    replies["removed"] = dict(status=200, body=viewer | {"assignedProjects": {}})
    replies["timeout"] = dict(status=None, body=None)
    return replies


def record_copies(record: dict) -> dict[str, dict]:
    """Change one field at a time in copies of the complete nested submission."""
    copies = {key: deepcopy(record) for key in COPY_KEYS}
    states = {key: copy["investigation"] for key, copy in copies.items()}
    original = record["investigation"]
    owner = original["steps"][2]["itemId"]
    states["owner_removed"]["claims"][1]["support"].remove(f"item:{owner}")
    states["denied"]["steps"][2]["outcome"] = "denied"
    states["unexecuted"]["steps"][2]["action"] = "stop"
    states["passed"]["evidence"][0]["status"] = "PASSED"
    states["reason"]["decisions"][1]["reason"] = "complete_empty"
    cutoff = datetime.fromisoformat(original["request"]["cutoff"])
    states["late"]["evidence"][-1]["eventTime"] = (cutoff + timedelta(seconds=1)).isoformat()
    return copies


if __name__ == "__main__":
    print(json.dumps(dict(ownership=ownership_cases(), identity=identity_replies(), copies=COPY_KEYS),
                     sort_keys=True))
