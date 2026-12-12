"""Generate six independent public inputs for offline attempt and log replay."""

import json


def _item(item_id, status, case="job-A"):
    return {
        "id": item_id, "uuid": f"00000000-0000-4000-8000-{item_id:012d}",
        "launchId": 61, "testCaseId": case, "name": "Check job state",
        "type": "TEST", "status": status, "hasStats": True, "hasChildren": False,
    }


def _read(item_id, logs, *, denied=False, limit=40):
    # The first page can be empty. A denied query reveals no total or page.
    visible = [] if denied else logs[:limit]
    page_count = max(1, (len(visible) + 19) // 20)
    outcome = "partial" if len(visible) < len(logs) else "ok"
    return {
        "itemId": item_id,
        "outcome": "denied" if denied else outcome,
        "total": None if denied else len(logs),
        "pageSize": 20,
        "pages": [] if denied else list(range(1, page_count + 1)),
        "logs": visible,
    }


def _case(case_id):
    request = {
        "instance": "rp-fiction", "project": "demo", "environment": "sim",
        "launchId": 61, "attemptId": 101, "cutoff": "2026-12-01T10:01:00Z",
    }
    first = _item(101, "FAILED")
    retry = {key: first[key] for key in ("id", "uuid", "status")}
    final = _item(102, "FAILED" if case_id in ("C02", "C03") else "PASSED")
    final["retries"] = [retry]
    items = [first, final]
    if case_id in ("C02", "C03"):
        del first["launchId"]
        reads = [
            _read(101, [], denied=case_id == "C03"),
            _read(102, [{"id": 601, "itemId": 102, "time": "2026-12-01T10:00:55Z",
                         "message": "Job status check failed"}]),
        ]
    else:
        first["hasChildren"] = True
        step = _item(111, "FAILED")
        step.update(type="STEP", parent=101, hasStats=False, name="Read status")
        items.append(step)
        if case_id == "C01":
            items.append(_item(103, "FAILED", "job-B"))
        if case_id == "C06":
            items.append(_item(103, "FAILED") | {"retries": [retry.copy()]})

        # Newest first. The assertion falls on page two in the paginated pair.
        logs = []
        if case_id in ("C04", "C05"):
            logs = [
                {"id": 501 + n, "itemId": 111, "time": f"2026-12-01T10:00:{49 - n:02d}Z",
                 "message": "Polling job status"}
                for n in range(20)
            ]
        logs.append({
            "id": 521, "itemId": 111, "time": "2026-12-01T10:00:29Z",
            "message": "Job status check failed",
            "assertion": {"id": "state-1", "expected": "READY", "actual": "PENDING"},
        })
        reads = [_read(111, logs, limit=20 if case_id == "C04" else 40)]

    return {
        "case_id": case_id,
        "request": request,
        "evidence": {"capturedAt": "2026-12-01T10:02:00Z", "items": items, "reads": reads},
    }


def build() -> list[dict]:
    return [_case(f"C{n:02d}") for n in range(1, 7)]


if __name__ == "__main__":
    print(json.dumps(build(), indent=2, ensure_ascii=False, sort_keys=True))
