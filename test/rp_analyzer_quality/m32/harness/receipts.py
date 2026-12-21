"""Reconcile service receipts with the outer trial key and frozen visible lines."""

from hashlib import sha256
import json
from pathlib import Path

from ...m30.demo import check, write
from .source import Attempt


def digest(value: object) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode()).hexdigest()


def verify_original(target: Attempt, observations: list[dict], visible: dict) -> dict:
    """Verify each full log reference against an observed item and a page on that exact owner."""
    fragments = visible["fragments"]
    check(visible["coverage"] == "complete" and [f["text"] for f in fragments] == target.lines,
          "visible input changed")
    owners, logs = {}, {}
    for entry in observations:
        if entry["purpose"] != "observe" or entry["outcome"] != "ok":
            continue
        row = entry["response"]
        if entry["operation"] == "item":
            check(row["launchId"] == target.launch_id and row["id"] == entry["target"], "wrong launch")
            if row["id"] == target.failed_item_id:
                check(row["uuid"] == target.item_uuid and row["hasStats"], "wrong original")
            else:
                check(not row["hasStats"] and row["parent"] == target.failed_item_id, "foreign owner")
            owners[str(row["id"])] = row["parent"]
        if entry["operation"] == "logs":
            owner = entry["target"]
            for log in row["content"]:
                check(log["itemId"] == owner, "foreign log")
                ref = f"item:{owner}:page:{entry['page']}:log:{log['id']}"
                logs[ref] = (str(owner), log["text_digest"])
    check(str(target.failed_item_id) in owners and len({f["ref"] for f in fragments}) == len(fragments),
          "ambiguous evidence")
    for fragment in fragments:
        owner, checksum = logs[fragment["ref"]]
        check(owner in owners and checksum == digest([fragment["text"], False]), "unread log")
    return owners


def seal(db, directory: Path, target: Attempt, mode: str, arm: str, fixture: bool) -> dict:
    result = json.loads((directory / "result.json").read_bytes())
    report = result["readback"]
    job = report["investigation_id"]
    row, = db.execute("""
        SELECT j.generation,j.target,j.used,j.execution,j.revision,j.spec,j.snapshot,
               r.report_id,r.checksum,r.result FROM jobs j JOIN reports r USING (job,revision,generation,execution)
        WHERE j.job=%s AND j.state='committed'
    """, (job,)).fetchall()
    check(report["launch_id"] == target.launch_id and report["failed_item_id"] == target.failed_item_id
          and row["target"]["original_uuid"] == target.item_uuid and row["target"]["launch_uuid"] == target.launch_uuid
          and report["report_id"] == result["report_version"] == row["report_id"]
          and report["revision"] == row["revision"] == 1, "wrong RP or report identity")
    check(digest([job, 1, row["spec"], row["snapshot"], row["report_id"], row["result"]]) == row["checksum"],
          "wrong committed result")
    check(row["spec"]["lab_mode"] == mode and row["spec"]["log_profile"] == "A"
          and row["spec"].get("fixture_mode", False) is fixture
          and bool(row["spec"].get("domain_digest")) == (arm == "B"), "wrong strategy")
    observations = db.execute("""
        SELECT generation,seq,purpose,operation,target,page,outcome,response,checksum FROM attempts
        WHERE job=%s ORDER BY seq
    """, (job,)).fetchall()
    check(len(observations) == row["used"] and observations[-1]["operation"] == "identity"
          and observations[-1]["outcome"] == "ok", "missing final permission check")
    if target.interrupt:
        check(any(e["generation"] == 2 and e["purpose"] == "resume" and e["operation"] == "logs"
                  and e["outcome"] == "ok" for e in observations), "missing resume recheck")
    views = db.execute("SELECT operation,outcome FROM views WHERE job=%s ORDER BY requested_at", (job,)).fetchall()
    audit = db.execute("SELECT operation,outcome FROM audit WHERE job=%s ORDER BY at", (job,)).fetchall()
    check(len([e for e in audit if e == dict(operation="report", outcome="ok")]) == 2
          and all(e["outcome"] == "ok" for e in views)
          and sum(e["operation"] == "logs" for e in views) >= 2, "GETs not reauthorized")
    spool = json.loads((directory / "audit" / (row["execution"] + ".json")).read_bytes())
    seen = verify_original(target, observations, spool["visible"])
    write(directory / "verification.json", dict(generation=row["generation"], used=row["used"],
          observations=observations, views=views, audit=audit, publication=row["checksum"]))
    fields = {k: spool[k] for k in ("visible", "extraction_ms", "pre_projection", "decisions")}
    return dict(example=target.example, mode=mode, arm=arm, rep=1, seen_items=seen,
                model_mode="fixture" if fixture else "off",
                trace_dir=str(directory / "trace"), **fields, **result)
