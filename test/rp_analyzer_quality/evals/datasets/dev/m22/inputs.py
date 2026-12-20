"""Rebuild public M2.2 GET responses and barrier scripts for independent admission."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from ..m20.inputs import log_sequences, r4_cases
from ..m21.fix01 import FIRST, LAST, LOGS, PREFIX, ROOT, identity_replies, ownership_cases
from ..m21.inputs import _message, _page, _stamp, _uuid, combined_cases
from ..shared.make_attempts import build

INPUTS_SHA256 = "d68bd0caa88fb0bc7a039f7b01f7e02eb7cfc42c0728f0bd61e4e086ee4fea79"
USERS = "/api/users"
RETRIES = ROOT + "/item?filter.eq.launchId=61&filter.eq.hasRetries=true&page.page=1&page.size=30"
BUDGET = dict(actions=3, reads=3, seconds=120, http_limit=24)


def snapshot(source: dict) -> str:
    """Pin all synthetic business responses. Membership is always queried separately."""
    business = {key: reply for key, reply in source["responses"].items() if key != USERS}
    return sha256(json.dumps(business, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def _peer(source: dict) -> dict:
    """A different launch and attempt with the same visible name and page shape."""
    case = deepcopy(source)
    case["target"].update(launch=44, launch_uuid=_uuid(44), original=63, original_uuid=_uuid(63))
    replies = case["responses"]
    replies[ROOT + "/launch/44"] = replies.pop(ROOT + "/launch/43")
    replies[ROOT + "/launch/44"]["body"].update(id=44, uuid=_uuid(44))
    for owner in (51, 62, 75, 79):
        reply = replies.pop(f"{ROOT}/item/{owner}")
        row = reply["body"]
        row.update(id=owner + 1, uuid=_uuid(owner + 1), launchId=44)
        if "parent" in row:
            row["parent"] += 1
        replies[f"{ROOT}/item/{owner + 1}"] = reply
    replies[ROOT + "/item/63"]["body"]["testCaseId"] = "other-queue"
    listing, = [path for path in replies if "/item?" in path]
    children = replies.pop(listing)
    children["body"] = _page([replies[f"{ROOT}/item/{child}"]["body"] for child in (76, 80)])
    replies[listing.replace("launchId=43", "launchId=44")] = children
    replies[LOGS.format(76, 1)] = replies.pop(FIRST)
    for page in (1, 2):
        reply = replies.pop(LOGS.format(79, page))
        for row in reply["body"]["content"]:
            row.update(itemId=80, id=row["id"] + 1000)
        replies[LOGS.format(80, page)] = reply
    return case


def _retry_sources(source: dict) -> dict[str, dict]:
    """Put M1 C02, C06 and R4's namesake into the RP detail and retry endpoints."""
    attempts = build()
    original, final = deepcopy(attempts[1]["evidence"]["items"])
    decoy = r4_cases()[0]["evidence"]["items"][-1]
    original.update(hasNestedSteps=False, parent=50, startTime=_stamp(2), endTime=_stamp(20))
    final.update(hasNestedSteps=False, parent=50, startTime=_stamp(21), endTime=_stamp(40))
    decoy.update(hasNestedSteps=False, parent=50, startTime=_stamp(21), endTime=_stamp(40))
    unrelated = dict(id=104, uuid=_uuid(104), status="FAILED")
    decoy["retries"] = [unrelated]

    nested = source["responses"]
    launch = nested[ROOT + "/launch/43"]["body"] | dict(id=61, uuid=_uuid(61), hasRetries=True)
    suite = nested[ROOT + "/item/51"]["body"] | dict(id=50, uuid=_uuid(50), launchId=61)
    later = attempts[1]["evidence"]["reads"][1]["logs"][0] | dict(time=_stamp(32), level="info")
    bodies = {
        USERS: nested[USERS]["body"],
        ROOT + "/launch/61": launch,
        ROOT + "/item/50": suite,
        ROOT + "/item/101": original,
        ROOT + "/item/102": final,
        ROOT + "/item/103": decoy,
        RETRIES: dict(content=deepcopy([final, decoy]), page=dict(number=1, size=30, totalElements=2, totalPages=1)),
        LOGS.format(101, 1): _page([]),
        LOGS.format(102, 1): _page([later]),
    }
    failed = dict(target=source["target"] | dict(launch=61, launch_uuid=launch["uuid"],
                                                 original=101, original_uuid=original["uuid"]),
                  responses={path: dict(status=200, body=deepcopy(body)) for path, body in bodies.items()})
    passed = deepcopy(failed)
    passed["responses"][ROOT + "/item/102"]["body"]["status"] = "PASSED"
    passed["responses"][RETRIES]["body"]["content"][0]["status"] = "PASSED"

    ambiguous = deepcopy(failed)
    second_owner = attempts[5]["evidence"]["items"][-1]
    ambiguous["responses"][ROOT + "/item/103"]["body"].update(second_owner)
    ambiguous["responses"][RETRIES]["body"]["content"][1].update(deepcopy(second_owner))

    # A newly reported retry and the corresponding earlier view without it.
    new_retry = deepcopy(failed)
    new_retry["responses"][ROOT + "/item/101"]["body"]["launchId"] = 61
    listing = new_retry["responses"][RETRIES]["body"]
    listing["content"].pop()
    listing["page"]["totalElements"] = 1
    del new_retry["responses"][ROOT + "/item/103"]
    first = deepcopy(new_retry)
    first["responses"][ROOT + "/launch/61"]["body"]["hasRetries"] = False
    for path in (RETRIES, ROOT + "/item/102", LOGS.format(102, 1)):
        del first["responses"][path]
    return dict(first_attempt=first, new_retry=new_retry, retry_passed=passed, retry_failed=failed, ambiguous=ambiguous)


def sources() -> dict[str, dict]:
    """Supply a route even when page two times out, disappears or carries stale rows."""
    nested = combined_cases()
    result = {name: nested[name] for name in ("complete", "page2_timeout", "denied_stale")}
    for source in result.values():
        source["responses"][ROOT + "/item/62"]["body"]["name"] = "Check job state"
    base = result["complete"]
    for name in ("page2_missing", "same_total", "reopened", "late_log"):
        result[name] = deepcopy(base)
    result["page2_missing"]["responses"][LAST] = log_sequences()["not_found"][0]
    result["same_total"]["responses"][LAST]["body"]["content"][0]["message"] = _message("CANCELLED")
    reopened = result["reopened"]["responses"][ROOT + "/launch/43"]["body"]
    reopened.update(status="IN_PROGRESS", endTime=None)

    # The log arrived after capture, with event time inside the original cutoff.
    replies = result["late_log"]["responses"]
    rows = replies[PREFIX]["body"]["content"] + replies[LAST]["body"]["content"]
    rows.insert(0, rows[0] | dict(id=931, time=_stamp(36), message="Additional poll"))
    replies[PREFIX]["body"] = _page(rows)
    replies[LAST]["body"] = _page(rows, 2)

    conflicts = ownership_cases()
    result.update(peer=_peer(base), distinct=conflicts["distinct"], shared=conflicts["shared"])
    return result | _retry_sources(base)


def scenarios() -> dict[str, dict]:
    """One script per trial. Each kill waits at a barrier and precedes a new process."""
    def trial(*events: str, source: str = "complete", limit: int = BUDGET["http_limit"]) -> dict:
        return dict(source=source, events=["admit", *events], http_limit=limit)

    return {
        "S1-serial": trial("run", "redeliver"),
        "S1-race": trial("race"),
        "S1-takeover": trial("pause:a_ledger", "takeover", "pause:page1", "late_checkpoint", "kill:page1", "resume"),
        "S1-conflict": trial("run", "redeliver:peer"),
        "S1-independent": trial("parallel:peer"),

        "S2-admitted": trial("kill:admitted", "resume"),

        "S3-reserved": trial("kill:reserved", "resume"),
        "S3-unknown": trial("kill:launch_sent", "resume"),
        "S3-ledger": trial("kill:items_ledger", "resume"),
        "S3-checkpoint": trial("kill:items_checkpoint", "resume"),
        "S3-lost_ref": trial("kill:b_checkpoint", "drop:log_ref", "resume"),
        "S3-page1": trial("kill:page1", "resume"),
        "S3-unversioned": trial("kill:page1", "drop:snapshot", "resume"),
        "S3-distinct": trial("kill:a_checkpoint", "resume", source="distinct"),
        "S3-shared": trial("kill:a_checkpoint", "resume", source="shared"),

        "S4-before": trial("kill:before_commit", "resume"),
        "S4-after": trial("kill:before_ack", "redeliver"),
        "S4-confirmed": trial("run", "fetch"),
        "S4-revoked": trial("kill:before_ack", "identity:403", "redeliver"),

        "S5-late_log": trial("kill:page1", "switch:late_log", "resume"),
        "S5-same_total": trial("kill:page1", "switch:same_total", "resume"),
        "S5-reopened": trial("kill:page1", "switch:reopened", "resume"),
        "S5-new_retry": trial("kill:items_checkpoint", "switch:new_retry", "resume", source="first_attempt"),
        "S5-reanalyze": trial("run", "switch:same_total", "reanalyze", "fetch:original"),

        "S6-other_actor": trial("run", "identity:other_actor", "fetch"),
        "S6-resume": trial("kill:page1", "identity:403", "resume"),
        "S6-read": trial("identity:403:before_b2", "run"),
        "S6-publish": trial("identity:403:before_publish", "run"),
        "S6-fetch": trial("run", "identity:403", "fetch"),
        "S6-unavailable": trial("run", "identity:503", "fetch"),
        "S6-timeout": trial("run", "identity:timeout", "fetch"),
        "S6-missing_version": trial("kill:items_checkpoint", "drop:version", "resume"),
        "S6-wrong_job": trial("kill:items_checkpoint", "replace:checkpoint_job", "resume"),
        "S6-wrong_revision": trial("kill:items_checkpoint", "replace:checkpoint_revision", "resume"),
        "S6-denied_stale": trial("kill:page1", "resume", source="denied_stale"),

        "S7-complete": trial("run"),
        "S7-page2_timeout": trial("run", source="page2_timeout"),
        "S7-resume_timeout": trial("kill:page1", "resume", source="page2_timeout"),
        "S7-page2_missing": trial("kill:page1", "resume", source="page2_missing"),
        "S7-exact": trial("run", "redeliver", "fetch", limit=19),
        "S7-short": trial("run", limit=18),
        "S7-ambiguous": trial("kill:items_checkpoint", "resume", source="ambiguous"),
        "S7-isolated": trial("expire:deadline", "parallel:peer"),
        "S7-retry_passed": trial("kill:items_checkpoint", "resume", source="retry_passed"),
        "S7-retry_failed": trial("kill:items_checkpoint", "resume", source="retry_failed"),
    }


def inventory() -> dict:
    replies = identity_replies()
    faults = {name: replies[name] for name in ("403", "503", "timeout")}
    cases = sources()
    faults["other_actor"] = deepcopy(cases["complete"]["responses"][USERS])
    faults["other_actor"]["body"]["userId"] = "peer"
    return dict(version="m22-v1", clock="database_utc", budget=BUDGET.copy(),
                sources=cases, identity=faults, scenarios=scenarios())


def load_inventory(path: Path) -> dict:
    """Check the exact emitted bytes, including routes with a deliberate nonresponse."""
    data = path.read_bytes()
    if sha256(data).hexdigest() != INPUTS_SHA256:
        raise ValueError("missing or changed M2.2 inputs")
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
    print("INVENTORY_OK", *(f"{group}={len(bundle[group])}" for group in ("sources", "identity", "scenarios")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
