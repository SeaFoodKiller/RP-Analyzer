"""Read one owner's log stream in descending time order without borrowing retry rows."""

from datetime import datetime
from hashlib import sha256
import json
import re

from rp_analyzer_agent.contracts import Request
from rp_analyzer_agent.observation import span
from rp_analyzer_agent.shared.skills.attempts import consistent_ownership, item_id

from .access import PAGE_SIZE, Unreadable, instant, require, unique_fields
from .lineage import RPReads


def status_assertion(row: dict) -> dict | None:
    """Only a standalone JSON status assertion is data. Do not search prose or attachments."""
    message = row.get("message")
    require("assertion" not in row and isinstance(message, str), "invalid_assertion")
    if not message.lstrip().startswith("{"):
        return None
    require(not row.get("binaryContent") and len(message) <= 2048, "invalid_assertion")
    try:
        body = json.loads(message, object_pairs_hook=unique_fields)
    except (ValueError, RecursionError):
        raise Unreadable("invalid_assertion") from None
    require(type(body) is dict and body.keys() == {"assertion"}, "invalid_assertion")
    fields = body["assertion"]
    require(type(fields) is dict and fields.keys() == {"id", "expected", "actual"}
            and all(type(value) is str for value in fields.values())
            and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,127}", fields["id"])
            and all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", fields[key])
                    for key in ("expected", "actual")), "invalid_assertion")
    return fields


def within_owner(item: dict, when: datetime) -> bool:
    """An event at either endpoint still belongs to its direct owner."""
    return instant(item["eventTime"]) <= when <= instant(item["endTime"])


def log_page_path(owner: int, page: int) -> str:
    return f"/log?filter.eq.item={owner}&page.page={page}&page.size={PAGE_SIZE}&page.sort=logTime,DESC"


def read_pages(reader: RPReads, request: Request, item: dict, digests: dict[str, str],
               owners: dict[int, int]) -> dict:
    owner = item["id"]
    logs, pages, ordered = [], [], []
    previous = total = None
    gaps = []
    while total is None or len(logs) < total:
        page = len(pages) + 1
        path = log_page_path(owner, page)
        try:
            body = reader.get("logs", path, owner, page=page)
        except Unreadable as error:
            # A transport failure preserves earlier pages. Denial withdraws the whole query.
            if reader.revoked or not pages or error.reason not in (
                "timeout", "not_found", "unavailable", "budget_exhausted",
            ):
                raise
            gaps.extend((error.reason, "partial"))
            break

        with span("read_page", operation="logs", target=owner, page=page) as fields:
            reported = body["page"]["totalElements"]
            require(total is None or total == reported, "invalid")
            total = reported
            for row in body["content"]:
                require(item_id(row.get("id")) and "time" in row and "itemId" in row
                        and consistent_ownership(row, request, owner))
                when = instant(row["time"])
                require(within_owner(item, when), "invalid_time")
                # An observed owner survives later paging errors. A repeat within this
                # query invalidates only this query, unlike a second owner for the ID.
                if row["id"] in owners:
                    if owners[row["id"]] != owner:
                        raise Unreadable("conflict")
                    raise Unreadable("invalid_binding")
                owners[row["id"]] = owner
                if previous == when and getattr(reader, "text_enabled", False):
                    gaps.append("ambiguous_order")
                else:
                    require(previous is None or when < previous, "invalid_time")
                previous = when
                ordered.append([row["id"], owner, row["time"]])
                log = dict(id=row["id"], itemId=owner, time=when.isoformat(), page=page)
                try:
                    assertion = status_assertion(row)
                except Unreadable:
                    gaps.append("invalid_assertion")
                else:
                    if assertion:
                        log["assertion"] = assertion
                logs.append(log)
            pages.append(page)
            coverage = "partial" if len(logs) < total else "complete" if total else "empty"
            fields.update(total=total, returned=len(body["content"]), outcome=coverage,
                          reason="partial" if coverage == "partial" else "complete")
    digests[str(owner)] = sha256(json.dumps(ordered, separators=(",", ":")).encode()).hexdigest()
    return dict(outcome="ok" if len(logs) == total else "partial", limitations=list(dict.fromkeys(gaps)),
                logs=logs, total=total, pages=pages, pageSize=PAGE_SIZE, itemId=owner)
