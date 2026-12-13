"""Read public metadata and optionally one pinned demo on the designated Mac."""

import argparse
import hashlib
import http.client
import json
import platform
import re
from datetime import datetime, timezone
from pathlib import Path

PROJECT = "risk"
ROOT = "/api/v1/" + PROJECT
HOST = "rp-2607.localhost:18080"


def read_key(path):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        raise SystemExit("Local configuration unavailable") from None
    keys = re.findall(r"""(?m)^[ \t]*RP_API_KEY[ \t]*=[ \t]*["']?([a-zA-Z0-9._~-]{16,})["']?[ \t]*$""", text)
    if len(keys) != 1 or not re.search(r"http://rp-2607\.localhost:18080(?=[/\s]|$)", text):
        raise SystemExit("RP_API_KEY or local origin unavailable")
    return keys[0]


def get(path, token=None, *, label=None, allow_missing=False):
    headers = {"Host": HOST}
    if token:
        headers.update(Authorization="Bearer " + token, Accept="application/json")
    conn = http.client.HTTPConnection("127.0.0.1", 18080, timeout=5)
    try:
        conn.request("GET", path, headers=headers)
        response = conn.getresponse()
        kind = response.headers.get_content_type()
        print(label if token else path, response.status, datetime.now(timezone.utc).isoformat())
        if allow_missing and response.status == 404:
            return None
        if response.status != 200:
            raise SystemExit("Read failed")
        if path == "/ui/":
            if kind != "text/html":
                raise SystemExit("Unexpected UI media type")
            return {}
        if kind != "application/json" and not kind.endswith("+json"):
            raise SystemExit("Unexpected media type")
        data = json.loads(response.read(2097152))
        if not isinstance(data, dict):
            raise SystemExit("Unexpected payload")
        return data
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise SystemExit(type(error).__name__) from None
    finally:
        conn.close()


def require(ok, reason):
    if not ok:
        raise SystemExit(reason)


def fingerprint(item):
    return hashlib.sha256(item["uuid"].encode()).hexdigest()[:16]


def single_page(page, cap):
    rows, meta = page["content"], page["page"]
    require(meta["number"] == 1 and meta["totalPages"] in ((0, 1) if not rows else (1,))
            and len(rows) == meta["totalElements"] <= cap
            and len({row["id"] for row in rows}) == len(rows), "Partial or duplicate page")
    return rows


def check_sample(config):
    token = read_key(config)
    viewer = get("/api/users", token, label="current member")
    role = (viewer.get("assignedProjects") or {}).get(PROJECT, {}).get("projectRole")
    require(viewer.get("userId") and role in ("PROJECT_MANAGER", "MEMBER", "OPERATOR", "CUSTOMER"),
            "An explicit project role is required")
    print("project role", role, "ordinary user", viewer.get("userRole") == "USER")

    # Only one pinned, owner-approved executive demo. Stop on rotation or changed identity.
    page = get(ROOT + "/launch?filter.eq.name=var-engine-sit-regression"
               "&filter.has.compositeAttribute=pf.seed_step%3Arefresh_latest"
               "&page.page=1&page.size=10&page.sort=startTime,DESC", token, label="seed marker")
    selected = [row for row in page["content"] if fingerprint(row) == "4fcb413960acdef1"]
    require(len(selected) == 1, "Pinned launch unavailable in the bounded window")
    launch_id = selected[0]["id"]
    require(type(launch_id) is int and launch_id > 0, "Invalid launch ID")
    launch = get(f"{ROOT}/launch/{launch_id}", token, label="launch")
    attrs = {a.get("key"): a.get("value") for a in launch["attributes"]}
    require(launch["id"] == launch_id and launch["uuid"] == selected[0]["uuid"]
            and attrs.get("pf.seed_run") and attrs.get("pf.seed_step") == "refresh_latest"
            and attrs.get("pf.stream") == "var-engine" and attrs.get("pf.env") == "sit"
            and launch.get("hasRetries") and launch["status"] == "FAILED", "Seed scope mismatch")

    query = f"{ROOT}/item?filter.eq.launchId={launch_id}&page.page=1"
    items = single_page(get(query + "&page.size=100", token, label="items"), 100)
    leaves = [i for i in items if i.get("hasStats") is True and i.get("hasChildren") is False
              and i.get("statistics", {}).get("executions", {}).get("total") == 1]
    counts = launch["statistics"]["executions"]
    require(all(i["launchId"] == launch_id for i in items) and len(leaves) == counts["total"]
            and all(sum(i["status"] == s.upper() for i in leaves) == counts[s]
                    for s in ("passed", "failed")), "Unreconciled launch")
    retried = single_page(get(query + "&filter.eq.hasRetries=true&page.size=30",
                              token, label="retry overlay"), 30)
    matches = [i for i in retried if fingerprint(i) == "320d7d492577976e"]
    require(len(matches) == 1, "Pinned retry missing or ambiguous")
    leaf = matches[0]
    require(leaf["launchId"] == launch_id and leaf["testCaseId"] == "var-engine-regression-sit-tc-22"
            and any(i["id"] == leaf["id"] and i["uuid"] == leaf["uuid"] for i in leaves)
            and len(leaf["retries"]) == 1, "Wrong leaf")
    prior = leaf["retries"][0]
    require(fingerprint(prior) == "43db6d799d35eccd" and prior["id"] != leaf["id"],
            "Wrong retry member")
    print("items, leaves, passed, failed, retried", len(items), len(leaves),
          counts["passed"], counts["failed"], len(retried))

    suite_ids = {i["id"] for i in items if i["type"] == "SUITE"}
    cutoff = datetime.fromisoformat(launch["endTime"])
    previous_end = None
    for kind, member in (("prior", prior), ("final", leaf)):
        item_id = member["id"]
        require(type(item_id) is int and item_id > 0, "Invalid member ID")
        item = get(f"{ROOT}/item/{item_id}", token, label=kind)
        require(item["id"] == item_id and item["uuid"] == member["uuid"]
                and item["testCaseId"] == leaf["testCaseId"]
                and item["status"] == member["status"] == "FAILED"
                and item["parent"] == leaf["parent"] and item["parent"] in suite_ids
                and item["type"] == "STEP" and not item["hasChildren"] and not item["hasNestedSteps"],
                "Unresolved attempt or descendants")
        if kind == "final" or "launchId" in item:
            require(item["launchId"] == launch_id, "Wrong launch")
        start, end = (datetime.fromisoformat(item[k]) for k in ("startTime", "endTime"))
        require(start <= end <= cutoff and (previous_end is None or previous_end < start),
                "Incompatible attempt times")
        previous_end = end
        logs = single_page(get(f"{ROOT}/log?filter.eq.item={item_id}&page.page=1&page.size=20"
                               "&page.sort=logTime,DESC", token, label=kind + " logs"), 20)
        require(all(row["itemId"] == item_id and start <= datetime.fromisoformat(row["time"]) <= end
                    for row in logs), "Wrong log owner or timestamp")
        print(kind, "direct launch ID", "launchId" in item, "logs", len(logs))
        if kind == "prior":
            require(not logs, "Prior log coverage changed")
    require(len(logs) == 1 and logs[0]["message"].startswith("TestFailure [refresh_latest]")
            and logs[0]["message"].endswith("unexpected reconciliation mismatch pending QA triage"),
            "Recheck assertion content")
    print("observed", logs[0]["time"], "cutoff", launch["endTime"], "generic failure only")

    def evidence(member, kind):
        return get(f"/portfolio/api/projects/{PROJECT}/items/{member['id']}/evidence"
                   f"?launchId={launch_id}&baselineId=none", token,
                   label="BFF " + kind, allow_missing=kind == "prior")

    dto = evidence(leaf, "final")
    record = dto["item"]
    require(dto["project"] == PROJECT and dto["launchId"] == launch_id
            and dto["baselineLaunchId"] is None and record["itemId"] == leaf["id"]
            and record["uuid"] == leaf["uuid"] and record["testCaseId"] == leaf["testCaseId"]
            and record["status"] == "FAILED" and record["retryExhausted"]
            and record["attemptCount"] == 2 and [r["id"] for r in record["retries"]] == [prior["id"]]
            and len(dto["logs"]) == 1
            and all(dto["logs"][0][k] == logs[0][k] for k in ("id", "time", "message")),
            "Inspector record differs")
    print("BFF match", dto["collectedAt"], "history depth", dto["historyMeta"]["depthRequested"])
    earlier = evidence(prior, "prior")
    if earlier is not None:
        require(earlier["project"] == PROJECT and earlier["launchId"] == launch_id
                and earlier["item"]["uuid"] == prior["uuid"], "Unexpected prior record")
    print("prior directly addressable", earlier is not None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample-config", help="Owner-designated file for the single approved synthetic sample")
    args = parser.parse_args()
    if platform.system() != "Darwin":
        raise SystemExit("Run only on the authorized Mac.")
    get("/ui/")
    for endpoint in ("/api/info", "/portfolio/healthz", "/portfolio/rp-plugin-manifest.json"):
        data = get(endpoint)
        if endpoint == "/portfolio/healthz":
            print("healthy", data.get("status") == "ok")
        else:
            version = (data.get("build", {}) if endpoint == "/api/info" else data).get("version")
            print("version", version if re.fullmatch(r"\d+\.\d+\.\d+[-.\w]*", str(version)) else None)
    if args.sample_config:
        try:
            check_sample(args.sample_config)
        except (KeyError, TypeError, AttributeError, ValueError) as error:
            raise SystemExit("Unrecognized sample format: " + type(error).__name__) from None
