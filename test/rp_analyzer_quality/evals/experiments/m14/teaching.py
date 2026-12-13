"""Two export examples for calibration and the demo only. Never score these rows."""

from ...source import COLLECTION


def _export(earlier: bool) -> dict:
    cutoff, event = "2026-10-01T10:03:00Z", "2026-10-01T10:02:00Z"
    question = {
        "text": "What did the worker report for this export request?",
        "request_id": "EX-42", "operation": "export", "step": "worker", "snapshot": "october",
    }
    failed = dict(id=301, uuid="export-first", launchId=61, testCaseId="export-check",
                  type="TEST", status="FAILED", hasChildren=False)
    retry = failed | dict(id=302, uuid="export-second", status="PASSED",
                          retries=[{key: failed[key] for key in ("id", "uuid", "status")}])

    def message(number: int, step: str, text: str) -> dict:
        return dict(id=number, itemId=301, time=event, scope=COLLECTION.copy(), attemptId=301,
                    visible=True, snapshot="october", operation="export", step=step,
                    request_id="", severity="INFO", text=text)

    request_id = "EX-41" if earlier else "EX-42"
    logs = [
        message(510, "gateway", "HTTP 202 accepted the export request EX-42."),
        message(520, "worker", f"Export worker {request_id} is waiting for the input file."),
        message(530, "cleanup", "Cleanup failed after the export request EX-42."),
        dict(id=540, itemId=301, time=event,
             assertion=dict(id="export-status", expected="READY", actual="PENDING", snapshot="october")),
    ]
    read = dict(itemId=301, outcome="ok", total=len(logs), pages=[1], pageSize=20,
                logs=logs, snapshot="october")
    return {
        "request": COLLECTION | dict(attemptId=301, cutoff=cutoff, assertionId="export-status"),
        "evidence": dict(scope=COLLECTION.copy(), capturedAt=cutoff, items=[failed, retry], reads=[read]),
        "question": question,
    }


def examples() -> list[dict]:
    return [_export(earlier=False), _export(earlier=True)]
