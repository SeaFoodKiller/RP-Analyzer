"""Synthetic RP records, using the M3.0 loopback origin and independent GET journal."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
import sys
from uuid import NAMESPACE_URL, uuid5

from ...m30.data import source
from ...m30.data.inputs import (
    LAUNCH, ORIGINAL, RETRY, encode, log_path, page, response, variants, verify,
)

PROJECT = "demo_clearing"
ROOT = f"/api/v1/{PROJECT}"
FIRST = log_path(ROOT, ORIGINAL, 1)
LAST = log_path(ROOT, ORIGINAL, 2)
STEPS = (89801, 89802, 89803, 89804)
WITNESS = STEPS[2]
TITLE = "Given the account is open"
TABLE = "account | expected | actual | currency\nACCT-01 | 900 | 800 | HKD"
CONTRARY = "ACCT-01 actual 820 HKD"
MODEL_LINE = "ACCT-09 expected 900 HKD actual 800 HKD"


def time_at(second: int) -> str:
    # The log clock crosses midnight. Neither date is the business day.
    start = datetime(2026, 1, 2, 23, 59, 45, 123000, tzinfo=UTC)
    return (start + timedelta(seconds=second)).isoformat(timespec="milliseconds")


def nested(count: int = 4) -> dict:
    records = variants(PROJECT)["pages"]
    launch = records[f"{ROOT}/launch/{LAUNCH}"]["body"]
    launch["attributes"][0]["value"] = "m31"
    launch.update(startTime=time_at(0), endTime=time_at(59))
    parent = records[f"{ROOT}/item/{ORIGINAL}"]["body"]
    parent.update(name="Scenario: Check VA", hasNestedSteps=True,
                  startTime=time_at(2), endTime=time_at(40))
    suite = records[f"{ROOT}/item/{parent['parent']}"]["body"]
    suite.update(startTime=time_at(1), endTime=time_at(58))
    steps = []
    for index in range(count):
        owner = STEPS[0] + index
        child = parent | dict(id=owner, parent=ORIGINAL, hasStats=False, hasNestedSteps=False,
                              status="PASSED", uuid=str(uuid5(NAMESPACE_URL, f"local-step/{owner}")),
                              name=TITLE if not index else f"When reading receipt {index+1}")
        steps.append(child)
        records[f"{ROOT}/item/{owner}"] = response("item", child, owner)
        line = {
            STEPS[0]: "ACCT-01 requested 1 lot R1",
            STEPS[1]: "ACCT-02 accepted R1",
            WITNESS: "ACCT-01 report read",
            STEPS[3]: "ACCT-01 requested 2 lots R2",
        }.get(owner, f"Receipt {index+1} inspected")
        event = dict(id=42000+index, itemId=owner, time=time_at(4+index), level="info", message=line)
        records[log_path(ROOT, owner, 1)] = response("logs", page([event]), owner, 1)
    children = f"{ROOT}/item?filter.eq.launchId={LAUNCH}&page.page=1&page.size=20&filter.eq.hasStats=false"
    records[children] = response("children", page(steps), LAUNCH, 1)
    for index, row in enumerate(records[FIRST]["body"]["content"]):
        row.update(time=time_at(30-index))
    records[FIRST]["body"]["content"][0]["message"] = "Business date 2025-12-31"
    records[LAST]["body"]["content"][0].update(time=time_at(10), message=TABLE)
    return records


def add_passing_retry(records: dict) -> None:
    """The retry has the same titles, different IDs, and a misleading success."""
    records[f"{ROOT}/launch/{LAUNCH}"]["body"].update(hasRetries=True, status="PASSED")
    original = records[f"{ROOT}/item/{ORIGINAL}"]["body"]
    records[f"{ROOT}/item/{original['parent']}"]["body"]["status"] = "PASSED"
    del original["launchId"]
    # The RP summary flattens the flag. The prior's detail and list still have four steps.
    retry = original | dict(id=RETRY, launchId=LAUNCH, uuid="retry-uuid", status="PASSED",
                            startTime=time_at(42), endTime=time_at(55),
                            retries=[original | dict(hasNestedSteps=False)])
    listing = f"{ROOT}/item?filter.eq.launchId={LAUNCH}&filter.eq.hasRetries=true&page.page=1&page.size=30"
    records[listing] = response("retries", page([retry], size=30), LAUNCH, 1)
    records[f"{ROOT}/item/{RETRY}"] = response("item", retry, RETRY)
    twin = retry | dict(id=89901, uuid="other-step", parent=RETRY, hasStats=False,
                        name=TITLE, hasNestedSteps=False)
    del twin["retries"]
    children = next(row for row in records.values() if row["operation"] == "children")
    children["body"] = page([*children["body"]["content"], twin])
    records[f"{ROOT}/item/89901"] = response("item", twin, 89901)
    event = dict(id=49000, itemId=89901, time=time_at(50), level="info",
                 message="ACCT-01 expected 777 HKD actual 777 HKD")
    records[log_path(ROOT, 89901, 1)] = response("logs", page([event]), 89901, 1)


def cases() -> dict:
    stable = nested()
    cases = dict(stable=stable, at_limit=nested(6), beyond_limit=nested(7))

    def clone(name, base="stable"):
        cases[name] = deepcopy(cases[base])
        return cases[name]

    def decisive(name):
        return clone(name)[LAST]["body"]["content"][0]

    add_passing_retry(clone("retry"))
    duplicate_names = clone("same_name")
    for owner in STEPS[:2]:
        row = duplicate_names[log_path(ROOT, owner, 1)]["body"]["content"][0]
        row["message"] = "Central desk · " + row["message"]
    decisive("body")["message"] = TABLE.replace("800", "820")
    decisive("heading")["message"] = TABLE.replace("actual", "projected")
    decisive("tie")["time"] = time_at(11)
    decisive("inline")["message"] = (
        'Read {"account":"ACCT-01","expected":"900 HKD","actual":"800 HKD"}')
    decisive("damaged")["message"] = (
        '{"assertion":{"id":"broken","expected":"900 HKD","actual":"800 HKD"}}')
    title = clone("title")
    title[f"{ROOT}/item/{STEPS[0]}"]["body"]["name"] = "Given the account is closed"
    for name, status in (("missing", 404), ("timeout", None), ("denied", 403)):
        clone(name)[LAST].update(status=status, body=None)
    empty = clone("empty")
    empty[FIRST]["body"] = page([])
    del empty[LAST]
    path = log_path(ROOT, WITNESS, 1)
    clone("conflict")[path]["body"]["content"][0]["message"] = CONTRARY
    clone("withdraw_opposition", "conflict")[path].update(status=403, body=None)
    clone("revoked")["/api/users"].update(status=403, body=None)
    return cases


def bundle() -> dict:
    other = "demo_trading"
    root = f"/api/v1/{other}"
    stable = variants(other)["stable"]
    stable[f"{root}/launch/{LAUNCH}"]["body"]["attributes"][0]["value"] = "m31"
    stable[log_path(root, ORIGINAL, 1)]["body"]["content"][0]["message"] = MODEL_LINE
    return {"projects": {PROJECT: cases(), other: {"stable": stable}}}


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    verify(directory)
    views = bundle()
    source.DIGEST = sha256(encode(views)).hexdigest()
    source.serve(directory, views, int(sys.argv[-1]))
