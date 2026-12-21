"""One sandboxed service client and worker. Input is an opaque RP locator and fresh caller key."""

import json
import os
from pathlib import Path
import sys
import time

from fastapi.testclient import TestClient


def check(ok, reason: str) -> None:
    if not ok:
        raise RuntimeError(reason)


def run() -> None:
    # Sent on stdin with -IB. The sandbox cannot import the outer harness or test data.
    src, locator, key, action = sys.argv[1:]
    sys.path.insert(0, src)
    from rp_analyzer_agent.service import api, projection, trace
    from rp_analyzer_agent.service.config import load_settings
    from rp_analyzer_agent.service.runtime import presence
    from rp_analyzer_agent.service.storage import connect, initialize
    from rp_analyzer_agent.service.worker import run_one

    settings = load_settings()
    project, = settings.projects
    check(Path(api.__file__).resolve().is_relative_to(src), "candidate import drift")
    body = json.loads(locator) | {"project": project.project}
    ci, dashboard = settings.callers
    submit = {"Authorization": "Bearer " + ci.secret(), "Idempotency-Key": key}
    view = {"Authorization": "Bearer " + dashboard.secret(), "X-Analyzer-Project": project.project}
    if action == "init":
        initialize(settings)
        return
    receipt = Path("receipt.json")
    with presence(), TestClient(api.app) as client, connect() as db:
        if action == "recover":
            admitted = json.loads(receipt.read_bytes())
        else:
            start = time.monotonic_ns()
            response = client.post(api.BUSINESS, headers=submit, json=body)
            check(response.status_code == 202, f"submit {response.status_code}")
            admitted = response.json() | {"start_ns": start}
            receipt.write_text(json.dumps(admitted))
        job = admitted["investigation_id"]
        check(admitted["revision"] == 1 and body.items() <= admitted.items(), "wrong locator")

        def retry(expected: str) -> None:
            repeat = client.post(api.BUSINESS, headers=submit, json=body)
            check(repeat.status_code == 200 and repeat.json()["status"] == expected
                  and repeat.json()["investigation_id"] == job and repeat.json()["revision"] == 1,
                  "idempotency failure")

        def job_row() -> dict:
            row, = db.execute("SELECT * FROM jobs WHERE job=%s", (job,)).fetchall()
            return row

        def interrupt_after_interpretation(event: dict) -> None:
            if action != "interrupt" or event["event"] != "interpreted":
                return
            row = job_row()
            check(row["generation"] == 1 and row["checkpoint_id"] and row["used"] > 0, "missing prefix")
            check(not db.execute("SELECT 1 FROM reports WHERE job=%s", (job,)).fetchone(), "premature commit")
            prefix = {k: row[k] for k in ("execution", "job", "revision", "deadline", "checkpoint_id", "used")}
            Path("prefix.json").write_text(json.dumps(prefix, default=str))
            os._exit(86)

        if action == "recover":
            prefix = json.loads(Path("prefix.json").read_bytes())
            retry("RUNNING")
        else:
            retry("QUEUED")
        while not run_one(settings, interrupt_after_interpretation):
            check(action == "recover" and time.monotonic_ns()-admitted["start_ns"] < 240_000_000_000,
                  "lease was not reclaimed")
            time.sleep(.1)
        row = job_row()
        check(row["state"] == "committed", f"worker {row['state']} {row['reason']}")
        check(row["generation"] == 1 + (action == "recover"), "unexpected worker generation")
        if action == "recover":
            check(prefix["job"] == job and prefix["revision"] == row["revision"]
                  and prefix["execution"] != row["execution"] and prefix["deadline"] == str(row["deadline"])
                  and prefix["used"] < row["used"] and prefix["checkpoint_id"] == row["checkpoint_id"],
                  "inconsistent takeover")
        saved, = db.execute("SELECT * FROM reports WHERE job=%s", (job,)).fetchall()
        check(all(saved[k] == row[k] for k in ("execution", "generation", "revision")), "wrong publication")
        endpoint = f"{api.BUSINESS}/{job}/revisions/1/report"
        first = client.get(endpoint, headers=view)
        elapsed = (time.monotonic_ns() - admitted["start_ns"]) / 1e6
        check(first.status_code == 200, f"first authorization {first.status_code}")
        published = projection.render_saved(row, project, saved).model_dump(mode="json")
        retry("COMPLETED")
        second = client.get(endpoint, headers=view)
        check(second.status_code == 200, f"second authorization {second.status_code}")
        check(first.json() == published == second.json(), "published and GET diverged")
        check(job_row() == row and not run_one(settings, lambda _: None), "view scheduled new work")
        secret = (Path(os.environ["RPA_TRACE_DIR"]) / "aliases.key").read_bytes()
        result = dict(published=published, readback=second.json(), elapsed_ms=elapsed,
                      report_version=saved["report_id"], execution=trace.alias(secret, "execution", row["execution"]))
        Path("result.json").write_text(json.dumps(result))


if __name__ == "__main__":
    run()
