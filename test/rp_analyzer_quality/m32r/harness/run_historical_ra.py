"""Read-only runner executing frozen historical R-A (08c0b4c) over isolated PG 18.6.

Invoked strictly under ``$HIST/.venv/bin/python`` with ``PYTHONPATH=$HIST/src:$HIST/test``
so the historical 08c0b4c checkout is never modified and runs with its own pinned
B-arm code, pack digest (MCS_LAB 0.1.2), and service stack.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from fastapi.testclient import TestClient
import psycopg
from psycopg.rows import dict_row


def canonical_digest(value: object) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode("utf-8")).hexdigest()


def resolve_pg32r_paths(
    *,
    lab_dir: Path | None = None,
    pg32r_bin: Path | None = None,
) -> tuple[Path, Path]:
    """Resolve isolated ``(lab_dir, pg32r_bin)`` from explicit args or env vars."""
    env_lab = os.environ.get("M32R_LAB_DIR", "").strip()
    env_pg32r = os.environ.get("M32R_PG32R", "").strip()

    if pg32r_bin is not None:
        helper = Path(pg32r_bin).expanduser()
        if lab_dir is not None:
            resolved_lab = Path(lab_dir).expanduser()
        elif env_lab:
            resolved_lab = Path(env_lab).expanduser()
        else:
            resolved_lab = helper.resolve().parents[1]
        return resolved_lab, helper

    if lab_dir is not None:
        resolved_lab = Path(lab_dir).expanduser()
        return resolved_lab, resolved_lab / "bin" / "pg32r"

    if env_pg32r:
        helper = Path(env_pg32r).expanduser()
        resolved_lab = Path(env_lab).expanduser() if env_lab else helper.resolve().parents[1]
        return resolved_lab, helper

    if env_lab:
        resolved_lab = Path(env_lab).expanduser()
        return resolved_lab, resolved_lab / "bin" / "pg32r"

    fallback_lab = Path(tempfile.gettempdir()) / "rp-analyzer-m32r-lab"
    return fallback_lab, fallback_lab / "bin" / "pg32r"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hist-root", type=Path, required=True)
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--inputs-json", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--lab-dir", type=Path, default=None)
    parser.add_argument("--pg32r", type=Path, default=None)
    args = parser.parse_args()

    # Verify read-only pinned historical checkout 08c0b4c
    hist_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=args.hist_root, text=True).strip()
    if hist_head != "08c0b4ca9b114534e76102fa3934ca3195c68112":
        raise RuntimeError(f"Expected pinned 08c0b4c checkout, got {hist_head}")

    # Load historical 08c0b4c service modules FIRST so rp_analyzer_agent resolves ONLY to $HIST/src
    sys.path.insert(0, str(args.hist_root / "src"))
    sys.path.insert(1, str(args.hist_root / "test"))

    from rp_analyzer_agent.domains.clearing import lab as hist_lab
    from rp_analyzer_agent.service import api, projection
    from rp_analyzer_agent.service.config import load_settings
    from rp_analyzer_agent.service.runtime import presence
    from rp_analyzer_agent.service.storage import initialize
    from rp_analyzer_agent.service.worker import run_one

    hist_prefix = str(args.hist_root.resolve())
    assert str(Path(hist_lab.__file__).resolve()).startswith(hist_prefix), f"Wrong hist_lab: {hist_lab.__file__}"
    assert str(Path(api.__file__).resolve()).startswith(hist_prefix), f"Wrong api: {api.__file__}"

    # Import loopback ReplayServer helper from $WORK/test without shadowing $HIST/src rp_analyzer_agent
    import rp_analyzer_quality
    rp_analyzer_quality.__path__.append(str(args.work_root / "test/rp_analyzer_quality"))
    from rp_analyzer_quality.m32r.harness import replay_server as rs_mod

    items = json.loads(args.inputs_json.read_text(encoding="utf-8"))
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    trials_dir = out_dir / "trials"
    trials_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    resolved_lab, pg32r = resolve_pg32r_paths(lab_dir=args.lab_dir, pg32r_bin=args.pg32r)
    if not pg32r.is_file():
        raise RuntimeError(f"missing pg32r helper at {pg32r}")
    store_name = f"m32r-ra-{secrets.token_hex(4)}"
    helper_lab = pg32r.resolve().parents[1]
    store_dir = (resolved_lab / store_name) if (resolved_lab.resolve() == helper_lab) else (helper_lab / store_name)
    subprocess.run([str(pg32r), store_name], check=True, capture_output=True, text=True, timeout=60)
    try:
        tokens = (store_dir / "pg.env").read_text(encoding="utf-8").strip().split()
        pg_env = dict(pair.split("=", 1) for pair in tokens[1:])
        rp_token = secrets.token_hex(24)
        ci_token = secrets.token_hex(24)
        dash_token = secrets.token_hex(24)

        results: dict[str, dict] = {}
        with psycopg.connect(
            host=pg_env["PGHOST"],
            port=pg_env["PGPORT"],
            dbname=pg_env["PGDATABASE"],
            user=pg_env["PGUSER"],
            password=pg_env["PGPASSWORD"],
            autocommit=True,
            row_factory=dict_row,
        ) as db, rs_mod.replay_server(rp_token) as (origin, controller):
            registry = dict(
                projects=[
                    dict(
                        project="clearing-lab",
                        binding_id="binding_m32r_ra_hist",
                        reader_id=rs_mod.DEFAULT_READER,
                        credential_ref="M32R_RP_READER",
                        instance="m32r-replay-rp",
                        environment="m32",
                        rp_project=rs_mod.DEFAULT_PROJECT,
                        origin=origin,
                        enabled=True,
                        log_profile="A",
                        lab_mode="replay_service",
                        domain_digest=hist_lab.PACK_DIGEST,
                    )
                ],
                callers=[
                    dict(
                        caller_id="m32r-ci",
                        credential_ref="M32R_CI_CALLER",
                        enabled=True,
                        grants={"clearing-lab": ["submit", "lookup", "status", "history", "revise"]},
                    ),
                    dict(
                        caller_id="m32r-dashboard",
                        credential_ref="M32R_DASHBOARD_CALLER",
                        enabled=True,
                        grants={"clearing-lab": ["lookup", "status", "history", "report"]},
                    ),
                ],
                lease_seconds=10,
                heartbeat_seconds=30,
                http_limit=240,
                seconds=120,
            )
            reg_path = out_dir / "ra_registry.json"
            reg_path.write_text(json.dumps(registry, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            base_env = pg_env | {
                "ANALYZER_CONFIG": str(reg_path),
                "M32R_RP_READER": rp_token,
                "M32R_CI_CALLER": ci_token,
                "M32R_DASHBOARD_CALLER": dash_token,
            }

            with patch.dict(os.environ, base_env):
                settings = load_settings()
                initialize(settings)
                project = settings.projects[0]
                ci, dashboard = settings.callers

                for item in items:
                    inp_id = item["input"]
                    raw_ctx = json.loads(Path(item["path"]).read_text(encoding="utf-8"))
                    lines = [f["text"] for f in raw_ctx["fragments"]]
                    scenario = raw_ctx["scenario"]
                    attempt = rs_mod.make_attempt(inp_id, lines, scenario_name=scenario, environment="m32")
                    wire = rs_mod.build_multipage_wire(attempt)
                    controller.load_wire(wire)

                    db.execute(
                        "TRUNCATE bindings, investigations, actions, attempts, requests, jobs, views, reports, audit, "
                        "checkpoints, checkpoint_writes, checkpoint_blobs, heartbeats"
                    )
                    db.execute("UPDATE recovery_settings SET accepting=true, enabled=true")
                    initialize(settings)

                    audit_dir = out_dir / "audit" / inp_id
                    audit_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
                    t0 = time.monotonic()
                    status_code = "OK"
                    reason = ""
                    published = None
                    readback = None
                    facts_sha = ""
                    report_sha = ""
                    readbacks = 0
                    report_version = None
                    spool = None
                    observations = []

                    try:
                        with patch.dict(os.environ, {"M32_AUDIT_DIR": str(audit_dir)}), presence(), TestClient(api.app) as client:
                            key = f"ra-{inp_id}-{secrets.token_hex(4)}"
                            sub_h = {"Authorization": "Bearer " + ci.secret(), "Idempotency-Key": key}
                            view_h = {"Authorization": "Bearer " + dashboard.secret(), "X-Analyzer-Project": "clearing-lab"}
                            body = dict(project="clearing-lab", launch_id=attempt.launch_id, failed_item_id=attempt.failed_item_id)
                            sub = client.post(api.BUSINESS, headers=sub_h, json=body)
                            if sub.status_code != 202:
                                status_code, reason = "ERROR", f"submit_{sub.status_code}"
                            else:
                                job = sub.json()["investigation_id"]
                                client.post(api.BUSINESS, headers=sub_h, json=body)
                                run_one(settings, lambda _: None)
                                row, = db.execute("SELECT * FROM jobs WHERE job=%s AND revision=1", (job,)).fetchall()
                                observations = db.execute(
                                    "SELECT generation, seq, purpose, operation, target, page, outcome, response, checksum "
                                    "FROM attempts WHERE job=%s AND revision=1 ORDER BY seq",
                                    (job,),
                                ).fetchall()
                                if row["state"] != "committed":
                                    status_code = "NO_REPORT"
                                    reason = f"hist_{(row['reason'] or row['state']).lower()}"
                                else:
                                    saved, = db.execute("SELECT * FROM reports WHERE job=%s AND revision=1", (job,)).fetchall()
                                    rendered = projection.render_saved(row, project, saved).model_dump(mode="json")
                                    ep = f"{api.BUSINESS}/{job}/revisions/1/report"
                                    g1 = client.get(ep, headers=view_h)
                                    g2 = client.get(ep, headers=view_h)
                                    if g1.status_code == 200 and g2.status_code == 200 and g1.json() == rendered == g2.json():
                                        published = rendered
                                        readback = g2.json()
                                        report_version = saved["report_id"]
                                        facts_sha = canonical_digest(rendered["facts"])
                                        report_sha = canonical_digest(readback)
                                        readbacks = 2
                                        spool_p = audit_dir / f"{row['execution']}.json"
                                        if spool_p.is_file():
                                            spool = json.loads(spool_p.read_bytes())
                                    else:
                                        status_code, reason = "ERROR", f"get_{g1.status_code}_{g2.status_code}"
                    except Exception as exc:
                        status_code, reason = "ERROR", f"hist_exc_{type(exc).__name__}"

                    service_ms = int((time.monotonic() - t0) * 1000)
                    visible_payload = spool["visible"] if (spool and "visible" in spool) else {
                        "coverage": "complete",
                        "fragments": [
                            {"ref": f"item:{attempt.failed_item_id}:page:{(i // 20) + 1}:log:{attempt.failed_item_id + i + 1}", "text": line}
                            for i, line in enumerate(lines)
                        ],
                    }
                    trial_record = {
                        "event": item["event"],
                        "input": inp_id,
                        "variant": item["variant"],
                        "visible_sha256": item["visible_sha256"],
                        "arm": "R-A",
                        "rep": 1,
                        "hist_sha": hist_head,
                        "status": status_code,
                        "reason": reason,
                        "calls": 0,
                        "call_id": "",
                        "raw_sha256": "",
                        "source_facts_sha256": "",
                        "facts_sha256": facts_sha,
                        "report_sha256": report_sha,
                        "readbacks": readbacks,
                        "report_version": report_version,
                        "published": published,
                        "readback": readback,
                        "visible": visible_payload,
                        "seen_items": {str(attempt.failed_item_id): None},
                        "service_ms": service_ms,
                        "model_ms": 0,
                        "e2e_ms": service_ms,
                        "observations_count": len(observations),
                    }
                    (trials_dir / f"{inp_id}__R-A__1.json").write_text(
                        json.dumps(trial_record, ensure_ascii=False, indent=2, default=str) + "\n",
                        encoding="utf-8",
                    )
                    results[inp_id] = {
                        "status": status_code,
                        "reason": reason,
                        "facts_sha256": facts_sha,
                        "report_sha256": report_sha,
                        "readbacks": readbacks,
                        "service_ms": service_ms,
                    }
        (out_dir / "ra_summary.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"ra_inputs": len(results), "ok": sum(1 for v in results.values() if v["status"] == "OK")}))
        return 0
    finally:
        subprocess.run([str(pg32r), "--cleanup", store_name], check=False, capture_output=True, text=True, timeout=60)
        if store_dir.exists() and not store_dir.is_symlink():
            shutil.rmtree(store_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
