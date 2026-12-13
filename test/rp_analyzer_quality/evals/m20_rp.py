"""Direct, read-only access probe for one explicitly pinned local synthetic retry pair."""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
import sys
from time import monotonic

PAGE_SIZE = 20


@dataclass(frozen=True)
class LogCoverage:
    outcome: str
    total: int | None = None
    pages: tuple[int, ...] = ()
    returned: int = 0


def require(condition: bool) -> None:
    if not condition:
        raise ValueError("unverified scope or response")


def positive_id(value: object) -> bool:
    return type(value) is int and value > 0


def named(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def instant(value: str) -> datetime:
    stamp = datetime.fromisoformat(value)
    require(stamp.tzinfo is not None)
    return stamp


def unpack_page(body: dict, number: int, size: int) -> tuple[list, int]:
    meta, rows = body["page"], body["content"]
    total = meta["totalElements"]
    require(type(rows) is list and type(total) is int and total >= 0)
    require(all(type(meta[k]) is int for k in ("number", "size", "totalPages")))
    count = (total + size - 1) // size
    require(meta["number"] == number and meta["size"] == size
            and meta["totalPages"] in ((count,) if total else (0, 1))
            and len(rows) == min(size, total - size * (number - 1)))
    return rows, total


def read_logs(fetch_page: Callable[[int], dict], item_id: int, page_limit: int,
              *, window: tuple[datetime, datetime] | None = None) -> LogCoverage:
    """A failed page has no trustworthy body. A new denial also withholds prior counts."""
    require(positive_id(item_id) and positive_id(page_limit))
    seen = set()
    total = previous = None
    pages = ()
    for number in range(1, page_limit + 1):
        try:
            reply = fetch_page(number)
            status = reply["status"]
            if status in (401, 403):
                return LogCoverage("denied")
            if status != 200 or type(status) is not int:
                outcome = {None: "timeout", 404: "not_found"}.get(status, "failed")
                return LogCoverage(outcome, total, pages, len(seen))
            rows, reported = unpack_page(reply["body"], number, PAGE_SIZE)
            require(total is None or reported == total)
            for row in rows:
                moment = instant(row["time"])
                require(positive_id(row["id"]) and row["id"] not in seen
                        and positive_id(row["itemId"]) and row["itemId"] == item_id
                        and (window is None or window[0] <= moment <= window[1])
                        and (previous is None or moment < previous))
                seen.add(row["id"])
                previous = moment
        except TimeoutError:
            return LogCoverage("timeout", total, pages, len(seen))
        except (KeyError, ValueError, TypeError, IndexError, OverflowError, AttributeError):
            return LogCoverage("invalid")
        total = reported
        pages += (number,)
        if len(seen) == total:
            return LogCoverage("complete" if total else "empty", total, pages, len(seen))
    return LogCoverage("partial", total, pages, len(seen))


class LocalReader:
    """One GET per charge. No proxies, redirects, retry, free-text output or other origins."""

    def __init__(self, token: str, request_limit: int, seconds: int):
        require(positive_id(request_limit) and positive_id(seconds)
                and bool(re.fullmatch(r"[A-Za-z0-9._~-]{16,}", token)))
        self.token = token
        self.remaining = request_limit
        self.deadline = monotonic() + seconds
        self.counts = dict(http=0, permissions=0, additional_pages=0, failures=0, retries=0)

    def get(self, path: str, *, extra_page: bool = False) -> dict:
        left = self.deadline - monotonic()
        require(self.remaining > 0 and left > 0)
        self.remaining -= 1
        self.counts["http"] += 1
        self.counts["permissions"] += int(path == "/api/users")
        self.counts["additional_pages"] += int(extra_page)
        connection = HTTPConnection("127.0.0.1", 18080, timeout=left)
        try:
            connection.request("GET", path, headers={"Host": "rp-2607.localhost:18080",
                               "Authorization": "Bearer " + self.token, "Accept": "application/json"})
            with connection.getresponse() as response:
                if response.status != 200:
                    self.counts["failures"] += 1
                    return {"status": response.status, "body": None}
                require(response.headers.get_content_type() == "application/json")
                data = response.read(2097153)
                require(len(data) <= 2097152 and monotonic() <= self.deadline)
                return {"status": 200, "body": json.loads(data)}
        except (TimeoutError, OSError, HTTPException, ValueError) as error:
            self.counts["failures"] += 1
            return {"status": None if isinstance(error, TimeoutError) else 0, "body": None}
        finally:
            connection.close()


def inspect_pair(reader: LocalReader, scope: dict) -> dict:
    """Bind via one complete retry overlay, two details and the common parent before logs."""
    def detail(path: str) -> dict:
        response = reader.get(path)
        require(response["status"] == 200 and type(response["body"]) is dict)
        return response["body"]

    project, launch_id = scope["project"], scope["launch"]
    require(re.fullmatch(r"[A-Za-z0-9_-]+", project) and positive_id(launch_id)
            and positive_id(scope["original"]) and positive_id(scope["final"])
            and scope["original"] != scope["final"] and positive_id(scope["page_limit"]))
    viewer = detail("/api/users")
    require(named(viewer["userId"]) and viewer["userId"] == scope["reader"])
    role = viewer["assignedProjects"][project]["projectRole"]
    # The owner's local compatibility exception is explicit and cannot attest ordinary access.
    if scope.get("local_admin") is True:
        require(viewer["userRole"] == "ADMINISTRATOR" and role == "PROJECT_MANAGER")
    else:
        require(viewer["userRole"] == "USER" and role in {"MEMBER", "CUSTOMER", "OPERATOR"})
    root = f"/api/v1/{project}"
    launch = detail(f"{root}/launch/{launch_id}")
    require(positive_id(launch["id"]) and launch["id"] == launch_id and named(launch["uuid"])
            and launch["uuid"] == scope["launch_uuid"] and launch["status"] == "FAILED"
            and launch["hasRetries"] is True)
    for key, expected in (("pf.env", scope["environment"]), ("pf.seed_run", scope["seed_run"])):
        require(named(expected) and [a["value"] for a in launch["attributes"] if a.get("key") == key] == [expected])
    cutoff = instant(launch["endTime"])
    opened = instant(launch["startTime"])
    require(opened <= cutoff <= datetime.now(timezone.utc))
    if "cutoff" in scope:
        require(instant(scope["cutoff"]) == cutoff)

    overlay = detail(f"{root}/item?filter.eq.launchId={launch_id}&filter.eq.hasRetries=true"
                     "&page.page=1&page.size=30")
    items, total = unpack_page(overlay, 1, 30)
    require(len(items) == total and all(positive_id(row["launchId"]) and row["launchId"] == launch_id
                                        for row in items))
    require(len({i["id"] for i in items}) == len({i["uuid"] for i in items}) == total)
    final, = [row for row in items if row["id"] == scope["final"]]
    original, = final["retries"]
    require(original["id"] == scope["original"] and original["status"] == "FAILED"
            and final["status"] in ("FAILED", "PASSED") and original["uuid"] != final["uuid"]
            and all(i["id"] != original["id"] and i["uuid"] != original["uuid"] for i in items)
            and sum(r["id"] == original["id"] or r["uuid"] == original["uuid"]
                    for item in items for r in item["retries"]) == 1)
    parent_id = final["parent"]
    require(positive_id(parent_id))
    parent = detail(f"{root}/item/{parent_id}")
    require(positive_id(parent["id"]) and parent["id"] == parent_id and parent["type"] == "SUITE"
            and positive_id(parent["launchId"]) and parent["launchId"] == launch_id)

    windows = []
    for member in (original, final):
        require(positive_id(member["id"]) and named(member["uuid"]))
        row = detail(f"{root}/item/{member['id']}")
        require(positive_id(row["id"]) and row["id"] == member["id"] and row["uuid"] == member["uuid"]
                and row["status"] == member["status"] and row["type"] == "STEP"
                and named(row["testCaseId"]) and row["testCaseId"] == final["testCaseId"]
                and positive_id(row["parent"]) and row["parent"] == parent_id and row["hasChildren"] is False
                and row["hasNestedSteps"] is False)
        # A missing original launch is corroborated by the unique retry, final and suite.
        require(member is original or "launchId" in row)
        for record in (row, member):
            if "launchId" in record:
                require(positive_id(record["launchId"]) and record["launchId"] == launch_id)
        for field in ("parent", "type", "hasChildren", "hasNestedSteps", "hasStats",
                      "testCaseId", "startTime", "endTime"):
            if field in member:
                require(type(member[field]) is type(row[field]) and member[field] == row[field])
        uuid_key = "original_uuid" if member is original else "final_uuid"
        require(scope.get(uuid_key, member["uuid"]) == member["uuid"])
        start, end = instant(row["startTime"]), instant(row["endTime"])
        require(opened <= start <= end <= cutoff and (not windows or windows[-1][1] < start))
        windows.append((start, end))

    coverage = []
    for member, window in zip((original, final), windows, strict=True):
        target = member["id"]

        def fetch(number: int) -> dict:
            return reader.get(f"{root}/log?filter.eq.item={target}&page.page={number}"
                              f"&page.size={PAGE_SIZE}&page.sort=logTime,DESC", extra_page=number > 1)

        result = read_logs(fetch, target, scope["page_limit"], window=window)
        coverage.append(asdict(result))
        if result.outcome not in ("complete", "empty"):
            break
    return dict(status="OK" if len(coverage) == 2 and result.outcome in ("complete", "empty") else "INCOMPLETE",
                identity=viewer["userRole"], retry=final["status"], logs=coverage,
                logical_log_reads=len(coverage))


def main() -> int:
    start = monotonic()
    reader = None
    try:
        # The file is supplied explicitly outside Git, never discovered via .env.
        flag, filename = sys.argv[1:]
        require(flag == "--local-scope")
        scope = json.loads(Path(filename).read_bytes())
        reader = LocalReader(os.environ["RP_API_KEY"], scope["request_limit"], scope["seconds"])
        receipt = inspect_pair(reader, scope)
    except (ValueError, KeyError, OSError, TypeError, OverflowError, AttributeError):
        receipt = dict(status="UNVERIFIED")
    print(json.dumps(receipt | dict(counts=reader.counts if reader else {},
                                    observed=datetime.now(timezone.utc).isoformat(),
                                    elapsed_ms=round((monotonic() - start) * 1000))))
    return int(receipt["status"] != "OK")


if __name__ == "__main__":
    raise SystemExit(main())
