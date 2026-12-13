"""M2.0-S1 producer only. Plan offline. Apply once to an approved local personal project."""

import argparse
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
from uuid import NAMESPACE_URL, uuid5

from ....m20_rp import instant, positive_id, require, unpack_page

NAME = "rp-analyzer-m20-s1"
ASSERTION = '{"assertion":{"id":"state-1","expected":"READY","actual":"PENDING"}}'


def locator(project: str, marker: str, start: str) -> dict:
    """Freeze these fields outside Git. One marker fixes every RP target across replays."""
    require(re.fullmatch(r"[a-zA-Z0-9_-]+_personal", project)
            and re.fullmatch(r"m20-s1-[0-9a-f]{32}", marker))
    require(instant(start).microsecond == 0)
    scope = dict(project=project, marker=marker, start=start)
    for node in ("launch", "suite", "parent", "a", "b"):
        scope[node + "_uuid"] = str(uuid5(NAMESPACE_URL, f"{NAME}/{project}/{marker}/{node}"))
    return scope


def plan(scope: dict) -> list[tuple[str, str, dict | list]]:
    """Dashboard v1 parent routes and hasStats, plus one attachment-free RP log batch."""
    require(scope == locator(scope["project"], scope["marker"], scope["start"]))
    opened = instant(scope["start"])
    launch, suite, parent, a, b = (scope[key + "_uuid"] for key in ("launch", "suite", "parent", "a", "b"))

    def stamp(second: int) -> str:
        return str(int((opened + timedelta(seconds=second)).timestamp()) * 1000)

    def item(uuid: str, name: str, second: int, stats: bool) -> dict:
        return dict(uuid=uuid, name=name, launchUuid=launch, startTime=stamp(second),
                    type="SUITE" if uuid == suite else "STEP", hasStats=stats, retry=False)

    def finish(uuid: str, second: int, status: str) -> tuple:
        return ("PUT", f"/item/{uuid}", dict(launchUuid=launch, endTime=stamp(second), status=status))

    attrs = [dict(key="pf.seed_run", value=scope["marker"]), dict(key="pf.env", value="sim")]
    logs = [dict(launchUuid=launch, itemUuid=b, time=stamp(6 + n),
                 level="info" if n else "error", message=f"Polling job status {n:02d}" if n else ASSERTION)
            for n in range(21)]
    return [
        ("POST", "/launch", dict(uuid=launch, name=NAME, startTime=stamp(0), mode="DEBUG",
                                 rerun=False, attributes=attrs)),
        ("POST", "/item", item(suite, "Synthetic status checks", 1, True)),
        ("POST", f"/item/{suite}", item(parent, "Check job state", 2, True) |
         {"testCaseId": "m20-status-check"}),
        ("POST", f"/item/{parent}", item(a, "Child A", 3, False)),
        finish(a, 4, "passed"),
        ("POST", f"/item/{parent}", item(b, "Child B", 5, False)),
        ("POST", "/log", logs),
        finish(b, 27, "failed"),
        finish(parent, 28, "failed"),
        finish(suite, 29, "failed"),
        ("PUT", f"/launch/{launch}/finish", dict(endTime=stamp(30), status="failed")),
    ]


def local_request(method: str, path: str, payload=None) -> dict:
    """Fixed loopback, no redirects, retries or server messages in the receipt."""
    token = os.environ["RP_API_KEY"]
    require(re.fullmatch(r"[A-Za-z0-9._~-]{16,}", token))
    headers = {"Host": "rp-2607.localhost:18080", "Authorization": "Bearer " + token,
               "Accept": "application/json", "Content-Type": "application/json"}
    body = json.dumps(payload).encode() if payload is not None else None
    if isinstance(payload, list):
        headers["Content-Type"] = "multipart/form-data; boundary=m20log"
        body = (b'--m20log\r\nContent-Disposition: form-data; name="json_request_part"\r\n'
                b'Content-Type: application/json\r\n\r\n' + body + b'\r\n--m20log--\r\n')
    connection = HTTPConnection("127.0.0.1", 18080, timeout=5)
    try:
        connection.request(method, path, body, headers)
        with connection.getresponse() as response:
            if method == "POST" and path.endswith("/log"):
                # A multipart acknowledgement alone cannot establish per-row delivery.
                return {"status": response.status}
            expected = 201 if method == "POST" else 200
            require(response.status == expected and response.headers.get_content_type() == "application/json")
            return json.loads(response.read(2**20))
    finally:
        connection.close()


def verify_delivery(scope: dict, expected: list[dict], request) -> None:
    """Reconcile persisted rows before finishing. No retries after an uncertain batch."""
    root = "/api/v1/" + scope["project"]
    launch = request("GET", root + "/launch/uuid/" + scope["launch_uuid"])
    require(launch["uuid"] == scope["launch_uuid"] and launch["mode"] == "DEBUG"
            and positive_id(launch["id"]))
    nodes = []
    for name in ("suite", "parent", "a", "b"):
        uuid = scope[name + "_uuid"]
        item = request("GET", root + "/item/uuid/" + uuid)
        require(item["uuid"] == uuid and positive_id(item["id"])
                and positive_id(item["launchId"]) and item["launchId"] == launch["id"]
                and item["hasStats"] is (name in ("suite", "parent")))
        nodes.append(item)
    suite, parent, a, b = nodes
    require(len({item["id"] for item in nodes}) == 4 and parent["parent"] == suite["id"]
            and a["parent"] == b["parent"] == parent["id"])

    def page(owner: int, number: int, count: int) -> list:
        result = request("GET", f"{root}/log?filter.eq.item={owner}&page.page={number}"
                         "&page.size=20&page.sort=logTime,DESC")
        rows, total = unpack_page(result, number, 20)
        require(total == count)
        return rows

    require(page(a["id"], 1, 0) == [])
    rows = page(b["id"], 1, 21) + page(b["id"], 2, 21)
    require(len({row["id"] for row in rows}) == 21)
    for row, sent in zip(rows, reversed(expected), strict=True):
        # RP may omit this field. An explicit value must corroborate the verified child chain.
        if "launchId" in row:
            require(positive_id(row["launchId"]) and row["launchId"] == launch["id"])
        require(positive_id(row["id"]) and positive_id(row["itemId"]) and row["itemId"] == b["id"]
                and instant(row["time"]).timestamp() * 1000 == int(sent["time"])
                and row["level"].lower() == sent["level"] and row["message"] == sent["message"])


def create_once(scope: dict, request=local_request) -> str:
    """Never append to, repair, finish or delete a pre-existing launch."""
    actions = plan(scope)
    require(instant(scope["start"]) + timedelta(seconds=30) <= datetime.now(timezone.utc))
    viewer = request("GET", "/api/users")
    project = scope["project"]
    require(viewer["userId"] + "_personal" == project
            and viewer["assignedProjects"][project]["projectRole"] == "PROJECT_MANAGER")
    root = "/api/v1/" + project
    match = "filter.has.compositeAttribute=pf.seed_run%3A" + scope["marker"]
    page = request("GET", f"{root}/launch/mode?{match}&page.page=1&page.size=2")
    rows, count = unpack_page(page, 1, 2)
    if count:
        require(count == 1 and rows[0]["uuid"] == scope["launch_uuid"] and rows[0]["mode"] == "DEBUG"
                and rows[0]["status"] == "FAILED" and rows[0]["name"] == NAME
                and [x["value"] for x in rows[0]["attributes"] if x.get("key") == "pf.seed_run"]
                == [scope["marker"]])
        verify_delivery(scope, actions[6][2], request)
        return "EXISTING_READ_ONLY"

    for method, path, body in actions:
        reply = request(method, root + path, body)
        if path == "/log":
            require(reply["status"] in (200, 201))
            verify_delivery(scope, body, request)
        elif method == "POST":
            require(reply["id"] == body["uuid"])
    return "CREATED_REQUIRES_READBACK"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", type=Path, required=True)
    parser.add_argument("--apply-synthetic-debug", action="store_true")
    args = parser.parse_args()
    try:
        scope = json.loads(args.scope.read_bytes())
        if args.apply_synthetic_debug:
            print(create_once(scope))
        else:
            print("OFFLINE plan", len(plan(scope)), "writes, 0 sent")
    except (OSError, HTTPException, KeyError, ValueError, TypeError, AttributeError, OverflowError):
        print("STOPPED verify scope and inspect marker before retry")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
