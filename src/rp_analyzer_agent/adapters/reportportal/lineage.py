"""Translate the local RP STEP roles only after verifying the owning hierarchy."""

from typing import Protocol

from rp_analyzer_agent.contracts import Request
from rp_analyzer_agent.shared.skills.attempts import consistent_ownership, identifier, item_id

from .access import PAGE_SIZE, Target, instant, require


class RPReads(Protocol):
    """The same binding and page rules apply to a GET and to a recorded response."""

    target: Target

    @property
    def revoked(self) -> bool: ...

    def get(self, operation: str, suffix: str, target: int, *, page: int | None = None,
            size: int = PAGE_SIZE) -> dict: ...


def require_root(suite: dict) -> None:
    require(suite.get("parent") is None)


def within(row: dict, owner: dict) -> None:
    require(instant(owner["startTime"]) <= instant(row["startTime"])
            <= instant(row["endTime"]) <= instant(owner["endTime"]), "invalid_time")


def same_record(summary: dict, detail: dict) -> None:
    """RP can omit fields in retry summaries. A repeated field cannot change."""
    for key in ("id", "uuid", "type", "parent", "testCaseId", "status", "hasStats",
                "hasChildren", "hasNestedSteps", "startTime", "endTime"):
        if key in summary:
            require(type(summary[key]) is type(detail[key]) and summary[key] == detail[key])


def check_item(row: dict, request: Request, *, prior: bool = False) -> None:
    require(item_id(row["id"]) and identifier(row["uuid"]))
    require(prior or "launchId" in row)
    require(consistent_ownership(row, request, row["id"]), "invalid_scope")


def check_attempt(row: dict) -> None:
    require(row["type"] in ("STEP", "TEST") and row["hasStats"] is True
            and row["hasChildren"] is False and type(row["hasNestedSteps"]) is bool
            and identifier(row["testCaseId"]) and item_id(row["parent"])
            and row["status"] in ("FAILED", "PASSED"))


def domain_item(row: dict, mapping: str, *, nested: bool = False) -> dict:
    """Preserve raw flags. RP's hasNestedSteps is independent of hasChildren."""
    fields = ("id", "uuid", "launchId", "testCaseId", "parent", "status",
              "hasChildren", "hasNestedSteps", "hasStats")
    return {key: row[key] for key in fields if key in row} | dict(
        type="STEP" if nested else "TEST", rawType=row["type"], mapping=mapping,
        eventTime=instant(row["startTime"]).isoformat(), endTime=instant(row["endTime"]).isoformat(),
    )


def compare_prior(reader, summary, failed):
    # RP 5.15.6 flattens the prior nested-step flag on retry links.
    # Require the direct item and its independently verified child list.
    if (getattr(reader, "text_enabled", False) and failed.get("hasNestedSteps") is True
            and summary.get("hasNestedSteps") is False):
        summary = {k: v for k, v in summary.items() if k != "hasNestedSteps"}
    same_record(summary, failed)


def corroborate_retry(reader: RPReads, request: Request, failed: dict) -> dict:
    """A missing launch on a prior attempt needs a single corroborating final and suite."""
    launch = request["launchId"]
    response = reader.get("retries", f"/item?filter.eq.launchId={launch}&filter.eq.hasRetries=true"
                          "&page.page=1&page.size=30", launch, page=1, size=30)
    finals = response["content"]
    require(len(finals) == response["page"]["totalElements"])
    candidates = []
    ids, uuids = set(), set()
    for final in finals:
        check_item(final, request)
        require(isinstance(final["retries"], list) and final["retries"])
        for row in [final, *final["retries"]]:
            check_item(row, request, prior=True)
            require(row["id"] not in ids and row["uuid"] not in uuids)
            ids.add(row["id"])
            uuids.add(row["uuid"])
            if row["id"] == failed["id"] or row["uuid"] == failed["uuid"]:
                require(row is not final and len(final["retries"]) == 1)
                compare_prior(reader, row, failed)
                candidates.append(final)
    require(len(candidates) == 1)
    final, = candidates
    check_attempt(final)
    require(final["testCaseId"] == failed["testCaseId"] and final["parent"] == failed["parent"]
            and final["type"] == failed["type"] and (getattr(reader, "text_enabled", False)
                or not final["hasNestedSteps"] and not failed["hasNestedSteps"]))
    require(instant(failed["endTime"]) < instant(final["startTime"]), "invalid_time")
    return final


def nested_steps(reader: RPReads, request: Request, failed: dict, suite: dict) -> list[dict]:
    launch = request["launchId"]
    response = reader.get("children", f"/item?filter.eq.launchId={launch}&page.page=1&page.size=20"
                          "&filter.eq.hasStats=false", launch, page=1)
    rows = response["content"]
    require(len(rows) == response["page"]["totalElements"], "partial")
    ids, uuids = {failed["id"], suite["id"]}, {failed["uuid"], suite["uuid"]}
    selected = []
    for row in rows:
        check_item(row, request)
        require(row["id"] not in ids and row["uuid"] not in uuids and row["hasStats"] is False)
        ids.add(row["id"])
        uuids.add(row["uuid"])
        require(item_id(row["parent"]))
        if row["parent"] != failed["id"]:
            continue
        require(row["type"] == "STEP" and row["hasChildren"] is False and row["hasNestedSteps"] is False
                and row["status"] in ("FAILED", "PASSED"))
        within(row, failed)
        selected.append(row)
    require(selected)
    children = []
    for row in sorted(selected, key=lambda child: child["id"]):
        detail = reader.get("item", f"/item/{row['id']}", row["id"])
        check_item(detail, request)
        same_record(row, detail)
        children.append(domain_item(detail, "direct_nested_step", nested=True))
    return children


def resolve_items(reader: RPReads, request: Request) -> list[dict]:
    target = reader.target
    launch = reader.get("launch", f"/launch/{target.launch}", target.launch)
    require(item_id(launch["id"]) and launch["id"] == target.launch and launch["uuid"] == target.launch_uuid
            and (launch["status"] == "FAILED" or (getattr(reader, "text_enabled", False)
                 and launch["status"] == "PASSED" and launch["hasRetries"])) and type(launch["hasRetries"]) is bool
            and consistent_ownership(launch, request, target.original), "invalid_scope")
    require(instant(launch["startTime"]) == instant(target.start)
            and instant(launch["endTime"]) == instant(target.cutoff), "invalid_time")
    environment = [a["value"] for a in launch["attributes"] if a.get("key") == "pf.env"]
    markers = [a["value"] for a in launch["attributes"] if a.get("key") == "pf.seed_run"]
    require(environment == [target.environment] and len(markers) == 1 and identifier(markers[0]), "invalid_scope")

    failed = reader.get("item", f"/item/{target.original}", target.original)
    check_item(failed, request, prior=launch["hasRetries"])
    check_attempt(failed)
    require(failed["id"] == target.original and failed["uuid"] == target.original_uuid
            and failed["status"] == "FAILED" and failed["parent"] != failed["id"] and not failed.get("retries"))
    within(failed, launch)
    final = corroborate_retry(reader, request, failed) if launch["hasRetries"] else None

    parent = failed["parent"]
    suite = reader.get("suite", f"/item/{parent}", parent)
    check_item(suite, request)
    require_root(suite)
    require(suite["id"] == parent and suite["uuid"] != failed["uuid"] and suite["type"] == "SUITE"
            and suite["hasStats"] is True and suite["hasChildren"] is True
            and suite["hasNestedSteps"] is False)
    within(suite, launch)
    within(failed, suite)
    if final is not None:
        require(final["id"] != parent and final["uuid"] != suite["uuid"])
        within(final, suite)
        detail = reader.get("item", f"/item/{final['id']}", final["id"])
        check_item(detail, request)
        same_record(final, detail)
        require(detail["retries"] == final["retries"])
        link, = detail["retries"]
        check_item(link, request, prior=True)
        compare_prior(reader, link, failed)
        retry = domain_item(detail, "final_attempt")
        retry["retries"] = [{key: link[key] for key in ("id", "uuid", "status")}]
        if launch["status"] == "PASSED":
            require(final["status"] == "PASSED")
        items = [domain_item(failed, "prior_attempt"), retry]
        if failed["hasNestedSteps"]:
            items.extend(nested_steps(reader, request, failed, suite))
        return items

    items = [domain_item(failed, "suite_attempt")]
    if failed["hasNestedSteps"]:
        items.extend(nested_steps(reader, request, failed, suite))
    return items
