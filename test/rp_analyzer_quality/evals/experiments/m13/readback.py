"""Reconcile evaluator receipts offline. --phoenix adds one project-scoped GET."""

import argparse
from datetime import datetime
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
import re
from urllib.parse import urlencode

# Both public repetitions in R1 run ed998227d40044918764de34e1844e75.
SEMANTIC = {
    "C02": "2d7e77e9feb527bb18e19fc7ce5c14ba5822983333a194904a2ed10b29d8fec3",
    "C03": "34a7991843bc8a954275e9aada4855032178d52affa7c9fb300a88196a21e6cb",
}
RECEIPTS = Path(__file__).resolve().parents[5] / "artifacts/m13"
EXPORTS = {"off": "off", "local": "ok", "failed": "failed"}


def require(condition: bool) -> None:
    # Never echo an invalid receipt, HTTP payload or exception string.
    if not condition:
        raise ValueError


def digest(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def identifier(value: str, size: int = 32) -> bool:
    return len(value) == size and bool(re.fullmatch("[0-9a-f]+", value)) and int(value, 16) > 0


def expected_events(empty: bool) -> list:
    """Denied access has no observed count and cannot support a third finding."""
    checks = [
        ["perform_check", dict(origin="record", step=1, operation="items", skill="bind_failed_attempt",
                               reason="obtain_attempt", outcome="complete", total=2, returned=2)],
        ["perform_check", dict(origin="record", step=2, operation="logs", skill="read_attempt_logs",
                               reason="obtain_assertion", outcome="empty" if empty else "denied")],
    ]
    claims = [("attempt_failed", "bound_attempt", 2), ("retry_status", "unique_retry", 2)]
    if empty:
        checks[1][1].update(total=0, returned=0)
        claims.append(("logs_empty", "complete_empty", 3))
    for claim, reason, count in claims:
        checks.append(["verify_claims", dict(origin="record", claim=claim, disposition="verified",
                                              reason=reason, checked=count)])
    checks.append(["publish_report", dict(origin="record", step=3, reason="complete" if empty else "denied")])
    return checks


def check_result(case: str, row: dict) -> None:
    empty = case == "C02"
    expected = dict(proposal=True, verification=True, report=True, first_error=None,
                    confirmed=False, unsupported=False, decisive=False, missed=False,
                    solvable=empty, justified_stop=not empty, over_refusal=False, cause_correct=None)
    require(digest(row["score"]) == digest(expected))
    require(row["semantic_hash"] == SEMANTIC[case])
    require(row["physical_hash"] == digest([["items", 101], ["logs", 101]]))
    require(row["reads_match"] is True and row["reads"] == 2)
    require(identifier(row["report_hash"], 64) and identifier(row["references_hash"], 64))
    events = expected_events(empty)
    require(digest(row["events"]) == digest(events))
    require(row["published"] == [fields["claim"] for name, fields in events if name == "verify_claims"])


def check_export(mode: str, row: dict) -> None:
    require(row["export"] == EXPORTS[mode])
    if mode == "off":
        require(row["trace_id"] is None and row["spans"] == row["lost_spans"] == 0)
        return
    require(identifier(row["trace_id"]) and row["spans"] == 3)
    require(type(row["export_ms"]) is int and row["export_ms"] >= 0)
    if mode == "failed":
        require(row["lost_spans"] == 3 and row["error"] in {"timeout", "refused"})
        require(row["export_ms"] < 2000)
    else:
        require(row["lost_spans"] == 0 and "error" not in row)


def reconcile() -> dict:
    trials = {}
    identities = set()
    for mode in EXPORTS:
        receipt = json.loads((RECEIPTS / f"{mode}.json").read_bytes())
        require(receipt["mode"] == mode and receipt["status"] == "OK")
        for case, row in zip(SEMANTIC, receipt["trials"], strict=True):
            check_result(case, row)
            check_export(mode, row)
            for name in ("trial_id", "investigation_id", "trace_id"):
                if name == "trace_id" and mode == "off":
                    continue
                require(identifier(row[name]) and row[name] not in identities)
                identities.add(row[name])
            trials[mode, case] = row
            for field in ("report_hash", "references_hash"):
                require(row[field] == trials["off", case][field])
    return trials


def read_project(trace_ids: list[str]) -> list[dict]:
    """Only the assigned IDs. No proxy, redirects, retries or service discovery."""
    query = urlencode({"trace_id": trace_ids, "limit": 7}, doseq=True)
    client = HTTPConnection("127.0.0.1", 16006, timeout=3)
    try:
        client.request("GET", "/v1/projects/m13-local-403a87e/spans?" + query)
        with client.getresponse() as response:
            require(response.status == 200 and response.headers.get_content_type() == "application/json")
            page = json.loads(response.read(131072))
    finally:
        client.close()
    require(page.get("next_cursor") is None and len(page["data"]) == 6)
    return page["data"]


def check_trace(row: dict, spans: list[dict]) -> None:
    """Join measured read spans and recorded outcomes, verification and stop."""
    trace = [s for s in spans if s["context"]["trace_id"] == row["trace_id"]]
    require(len(trace) == 3)
    span_ids = {s["context"]["span_id"] for s in trace}
    require(len(span_ids) == 3 and all(identifier(v, 16) for v in span_ids))
    for span in trace:
        require(span["status_code"] == "UNSET" and not span["status_message"])
    root, = [s for s in trace if s["parent_id"] is None]
    require(root["name"] == "investigate" and root["span_kind"] == "CHAIN")
    require(root["attributes"] == {"investigation_id": row["investigation_id"]})
    events = []
    for event in root["events"]:
        require(set(event) == {"name", "attributes", "timestamp"})
        require(datetime.fromisoformat(event["timestamp"]) == datetime.fromisoformat(root["end_time"]))
        events.append([event["name"], event["attributes"]])
    require(digest(events) == digest(row["events"]))

    reads = [s for s in trace if s["parent_id"] == root["context"]["span_id"]]
    reads.sort(key=lambda s: s["attributes"]["step"])
    previous = datetime.fromisoformat(root["start_time"])
    for step, (span, operation) in enumerate(zip(reads, ["items", "logs"], strict=True), 1):
        require(span["name"] == "read" and span["span_kind"] == "TOOL" and not span["events"])
        require(digest(span["attributes"]) == digest(dict(step=step, operation=operation)))
        start, end = (datetime.fromisoformat(span[k]) for k in ("start_time", "end_time"))
        require(previous <= start <= end <= datetime.fromisoformat(root["end_time"]))
        previous = end


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--phoenix", action="store_true")
    args = parser.parse_args()
    try:
        trials = reconcile()
        print("Six receipts matched both R1 cases. Six spans lost at the failing endpoint.")
        if args.phoenix:
            spans = read_project([r["trace_id"] for r in trials.values() if r["trace_id"]])
            for case in SEMANTIC:
                check_trace(trials["local", case], spans)
            print("Phoenix returned both local traces, six spans and no failed-export spans.")
    except Exception:
        print("Independent check incomplete or mismatched. Details withheld.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
