"""Isolated PG 18.6 service runner, 8-route API verifier, and cross-process recovery harness."""

import argparse
from collections.abc import Callable
from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from fastapi.testclient import TestClient
import psycopg
from psycopg.rows import dict_row

from rp_analyzer_agent.domains.clearing import give_up_pack
from rp_analyzer_agent.service import api, projection, trace
from rp_analyzer_agent.service.config import Settings, load_settings
from rp_analyzer_agent.service.runtime import presence
from rp_analyzer_agent.service.storage import connect, initialize
from rp_analyzer_agent.service.worker import run_one

from .replay_server import (
    DEFAULT_PROJECT,
    DEFAULT_READER,
    PAGE_SIZE,
    ReplayAttempt,
    build_multipage_wire,
    load_public_fragments,
    make_attempt,
    replay_server,
)

def resolve_pg32r_paths(
    *,
    lab_dir: Path | None = None,
    pg32r_bin: Path | None = None,
) -> tuple[Path, Path]:
    """Resolve isolated ``(lab_dir, pg32r_bin)`` from explicit args or env vars.

    Precedence:
    1. Explicit ``pg32r_bin`` / ``lab_dir`` arguments.
    2. ``M32R_PG32R`` / ``M32R_LAB_DIR`` environment variables.
    3. Non-user-specific temporary fallback ``<tempdir>/rp-analyzer-m32r-lab``.
    """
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


DEFAULT_LAB_DIR, _DEFAULT_PG32R_BIN = resolve_pg32r_paths()
DEFAULT_MCS_PORT = 18932
DEFAULT_PACK_DIGEST = give_up_pack.PACK_DIGEST
ALL_EIGHT_OPERATIONS = ("live", "ready", "submit", "lookup", "status", "history", "revise", "report")


def assert_mcs_stopped(port: int = DEFAULT_MCS_PORT, host: str = "127.0.0.1") -> dict:
    """Prove the local MCS service is stopped before any service investigation executes."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(1.0)
        rc = probe.connect_ex((host, port))
    require(rc != 0, f"local MCS is still listening on {host}:{port}; stop MCS first")
    return dict(
        mcs_host=host,
        mcs_port=port,
        mcs_port_closed=True,
        checked_at=datetime.now(UTC).isoformat(),
    )


def canonical_digest(value: object) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode("utf-8")).hexdigest()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def parse_pg_env(pg_env_path: Path) -> dict[str, str]:
    tokens = pg_env_path.read_text(encoding="utf-8").strip().split()
    require(bool(tokens) and tokens[0] == "export", "invalid pg.env header")
    env = dict(pair.split("=", 1) for pair in tokens[1:])
    require(
        set(env) == {"PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD"}
        and env["PGHOST"] == "127.0.0.1"
        and env["PGDATABASE"] == "rp_analyzer_service"
        and env["PGUSER"] == "analyzer_service",
        "unexpected isolated PG environment",
    )
    return env


@contextmanager
def ephemeral_pg_store(
    store_name: str | None = None,
    *,
    lab_dir: Path | None = None,
    pg32r_bin: Path | None = None,
):
    """Provision one isolated PG 18.6 cluster via pg32r and tear it down unconditionally."""
    resolved_lab, helper = resolve_pg32r_paths(lab_dir=lab_dir, pg32r_bin=pg32r_bin)
    require(helper.is_file(), f"missing pg32r helper at {helper}")
    name = store_name or f"m32r-pg-{secrets.token_hex(4)}"
    require(bool(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,62}", name)), "invalid pg32r store name")
    helper_lab = helper.resolve().parents[1]
    store_dir = (resolved_lab / name) if (resolved_lab.resolve() == helper_lab) else (helper_lab / name)
    created = False
    try:
        subprocess.run([str(helper), name], check=True, capture_output=True, text=True, timeout=60)
        created = True
        pg_env = parse_pg_env(store_dir / "pg.env")
        with psycopg.connect(
            host=pg_env["PGHOST"],
            port=pg_env["PGPORT"],
            dbname=pg_env["PGDATABASE"],
            user=pg_env["PGUSER"],
            password=pg_env["PGPASSWORD"],
            autocommit=True,
            row_factory=dict_row,
        ) as db:
            yield name, pg_env, db
    finally:
        if created:
            subprocess.run([str(helper), "--cleanup", name], check=False, capture_output=True, text=True, timeout=60)
        if store_dir.exists() and not store_dir.is_symlink():
            shutil.rmtree(store_dir, ignore_errors=True)


def truncate_service_tables(db) -> None:
    """Reset durable service tables between isolated test cases in the same ephemeral PG store."""
    db.execute(
        "TRUNCATE bindings, investigations, actions, attempts, requests, jobs, views, reports, audit, "
        "checkpoints, checkpoint_writes, checkpoint_blobs, heartbeats"
    )
    db.execute("UPDATE recovery_settings SET accepting=true, enabled=true")


def initialize_for_registry(registry_path: Path, env_vars: dict[str, str]) -> Settings:
    """Bootstrap schema (if needed) and register/verify current project bindings."""
    with patch.dict(os.environ, env_vars | {"ANALYZER_CONFIG": str(registry_path)}):
        settings = load_settings()
        initialize(settings)
        return settings


def build_service_config(
    *,
    origin: str,
    rp_project: str = DEFAULT_PROJECT,
    reader_id: str = DEFAULT_READER,
    project_alias: str = "clearing-lab",
    binding_id: str = "binding_m32r_replay",
    lab_mode: str | None = "replay_service",
    log_profile: str = "A",
    environment: str | None = None,
    m32r_arm: str | None = None,
    domain_digest: str | None = None,
    fixture_mode: bool = False,
    project_enabled: bool = True,
    lease_seconds: int = 10,
    heartbeat_seconds: int = 30,
    http_limit: int = 240,
    seconds: int = 120,
    rp_token: str | None = None,
    ci_token: str | None = None,
    dashboard_token: str | None = None,
) -> tuple[dict, dict[str, str]]:
    """Build ANALYZER_CONFIG registry dict and isolated environment secrets."""
    resolved_env = environment or ("m32r" if m32r_arm else ("m32" if lab_mode else "lab"))
    project = dict(
        project=project_alias,
        binding_id=binding_id,
        reader_id=reader_id,
        credential_ref="M32R_RP_READER",
        instance="m32r-replay-rp",
        environment=resolved_env,
        rp_project=rp_project,
        origin=origin,
        enabled=project_enabled,
        log_profile=log_profile,
    )
    if lab_mode is not None:
        project["lab_mode"] = lab_mode
    if m32r_arm is not None:
        project["m32r_arm"] = m32r_arm
    if domain_digest is not None:
        project["domain_digest"] = domain_digest
    if fixture_mode:
        project["fixture_mode"] = True

    callers = [
        dict(
            caller_id="m32r-ci",
            credential_ref="M32R_CI_CALLER",
            enabled=True,
            grants={project_alias: ["submit", "lookup", "status", "history", "revise"]},
        ),
        dict(
            caller_id="m32r-dashboard",
            credential_ref="M32R_DASHBOARD_CALLER",
            enabled=True,
            grants={project_alias: ["lookup", "status", "history", "report"]},
        ),
    ]
    registry = dict(
        projects=[project],
        callers=callers,
        lease_seconds=lease_seconds,
        heartbeat_seconds=heartbeat_seconds,
        http_limit=http_limit,
        seconds=seconds,
    )
    env_secrets = dict(
        M32R_RP_READER=rp_token or secrets.token_hex(24),
        M32R_CI_CALLER=ci_token or secrets.token_hex(24),
        M32R_DASHBOARD_CALLER=dashboard_token or secrets.token_hex(24),
    )
    return registry, env_secrets


def write_registry(path: Path, registry: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(registry, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def verify_multipage_trial(
    target: ReplayAttempt,
    observations: list[dict],
    visible: dict,
    *,
    page_size: int = PAGE_SIZE,
) -> dict:
    """Verify every page and every fragment across the full multi-page RP log stream.

    Unlike single-page checks, this verifies:
    - visible['coverage'] == 'complete' and exact ordered text parity with target.lines
    - every expected page 1..ceil(N / page_size) was observed with outcome == 'ok'
    - every page reports exact totalElements == len(target.lines)
    - no duplicate log IDs, no foreign owners, and exact text_digest parity for every fragment
    - multi-page inputs genuinely cite fragments across all expected pages
    """
    fragments = visible["fragments"]
    require(visible.get("coverage") == "complete", f"incomplete coverage: {visible.get('coverage')}")
    require([f["text"] for f in fragments] == target.lines, "visible fragment text drift")

    expected_count = len(target.lines)
    expected_pages = 1 if expected_count == 0 else (expected_count + page_size - 1) // page_size

    owners: dict[str, int] = {}
    observed_pages: dict[int, set[int]] = {}
    logs_by_ref: dict[str, tuple[str, str]] = {}
    seen_log_ids: set[tuple[int, int]] = set()

    for entry in observations:
        if entry["purpose"] != "observe" or entry["outcome"] != "ok":
            continue
        body = entry["response"]
        if entry["operation"] == "item":
            require(body["launchId"] == target.launch_id and body["id"] == entry["target"], "wrong launch or item")
            if body["id"] == target.failed_item_id:
                require(body["uuid"] == target.item_uuid and body["hasStats"], "wrong original attempt")
            else:
                require(not body["hasStats"] and body["parent"] == target.failed_item_id, "foreign child owner")
            owners[str(body["id"])] = body["parent"]
        elif entry["operation"] == "logs":
            owner = entry["target"]
            page_num = entry["page"]
            require(isinstance(page_num, int) and page_num >= 1, "missing log page number")
            if "page" in body and "totalElements" in body["page"]:
                require(
                    body["page"]["totalElements"] == expected_count,
                    f"totalElements mismatch on page {page_num}: {body['page']['totalElements']} vs {expected_count}",
                )
            observed_pages.setdefault(owner, set()).add(page_num)
            for log in body["content"]:
                require(log["itemId"] == owner, "foreign log owner")
                key = (owner, log["id"])
                require(key not in seen_log_ids, f"duplicate log id {log['id']} across pages")
                seen_log_ids.add(key)
                ref = f"item:{owner}:page:{page_num}:log:{log['id']}"
                logs_by_ref[ref] = (str(owner), log["text_digest"])

    require(str(target.failed_item_id) in owners, "original failed attempt item not observed")
    owner_pages = observed_pages.get(target.failed_item_id, set())
    expected_page_set = set(range(1, expected_pages + 1))
    require(
        owner_pages == expected_page_set,
        f"missing or unexpected log pages: observed {sorted(owner_pages)} vs expected {sorted(expected_page_set)}",
    )
    require(len({f["ref"] for f in fragments}) == len(fragments), "duplicate fragment reference")

    pages_spanned: set[int] = set()
    for fragment in fragments:
        ref = fragment["ref"]
        require(ref in logs_by_ref, f"fragment ref {ref} missing from observed pages")
        owner_str, checksum = logs_by_ref[ref]
        require(owner_str in owners, "fragment references unobserved owner")
        require(checksum == canonical_digest([fragment["text"], False]), f"text_digest mismatch for {ref}")
        match = re.fullmatch(r"item:\d+:page:(\d+):log:\d+", ref)
        require(match is not None, f"malformed fragment ref {ref}")
        pages_spanned.add(int(match.group(1)))

    if expected_count > 0:
        require(
            pages_spanned == expected_page_set,
            f"verified fragments spanned pages {sorted(pages_spanned)}, expected {sorted(expected_page_set)}",
        )

    return dict(
        expected_fragments=expected_count,
        expected_pages=expected_pages,
        observed_pages=sorted(owner_pages),
        pages_spanned=sorted(pages_spanned),
        verified_fragments=len(fragments),
        coverage=visible["coverage"],
        owners=owners,
    )


def verify_service_publication(
    db,
    client: TestClient,
    settings: Settings,
    *,
    job: str,
    revision: int,
    project_alias: str,
    submit_headers: dict[str, str],
    submit_body: dict,
    view_headers: dict[str, str],
) -> dict:
    """Verify PG publication row, idempotent duplicate submit, and 2 consistent authorized GETs."""
    project = next(p for p in settings.projects if p.project == project_alias)
    row, = db.execute(
        "SELECT * FROM jobs WHERE job=%s AND revision=%s",
        (job, revision),
    ).fetchall()
    require(row["state"] == "committed", f"expected committed job, got {row['state']} ({row['reason']})")
    saved, = db.execute(
        "SELECT * FROM reports WHERE job=%s AND revision=%s",
        (job, revision),
    ).fetchall()
    require(
        all(saved[k] == row[k] for k in ("execution", "generation", "revision")),
        "report row does not match winning worker execution",
    )
    require(
        canonical_digest([job, revision, row["spec"], row["snapshot"], saved["report_id"], saved["result"]])
        == saved["checksum"],
        "committed report checksum mismatch",
    )

    # Duplicate idempotent submit after completion returns 200 COMPLETED without scheduling new work.
    dup = client.post(api.BUSINESS, headers=submit_headers, json=submit_body)
    require(
        dup.status_code == 200
        and dup.json()["investigation_id"] == job
        and dup.json()["status"] == "COMPLETED",
        f"post-commit idempotent submit failed: {dup.status_code} {dup.text}",
    )

    endpoint = f"{api.BUSINESS}/{job}/revisions/{revision}/report"
    first = client.get(endpoint, headers=view_headers)
    require(first.status_code == 200, f"first authorized GET failed: {first.status_code}")
    second = client.get(endpoint, headers=view_headers)
    require(second.status_code == 200, f"second authorized GET failed: {second.status_code}")

    rendered = projection.render_saved(row, project, saved).model_dump(mode="json")
    require(first.json() == rendered == second.json(), "published report and 2 authorized GETs diverged")
    require(not run_one(settings, lambda _: None), "authorized GET unexpectedly scheduled new work")

    audit_rows = db.execute(
        "SELECT operation, outcome FROM audit WHERE job=%s AND revision=%s ORDER BY at",
        (job, revision),
    ).fetchall()
    view_rows = db.execute(
        "SELECT operation, outcome FROM views WHERE job=%s AND revision=%s ORDER BY requested_at",
        (job, revision),
    ).fetchall()
    report_ok = sum(1 for a in audit_rows if a == dict(operation="report", outcome="ok"))
    require(report_ok >= 2, f"expected >=2 audited report GETs, got {report_ok}")
    require(all(v["outcome"] == "ok" for v in view_rows), "view reauthorization had non-ok outcome")

    return dict(
        job=job,
        revision=revision,
        generation=row["generation"],
        execution=row["execution"],
        used=row["used"],
        report_version=saved["report_id"],
        checksum=saved["checksum"],
        published=rendered,
        business=saved["result"].get("business"),
        readback_first=first.json(),
        readback_second=second.json(),
        audit_report_ok=report_ok,
        view_checks=len(view_rows),
    )


def exercise_all_eight_routes(
    db,
    target: ReplayAttempt,
    *,
    registry_path: Path,
    env_vars: dict[str, str],
    project_alias: str = "clearing-lab",
) -> dict:
    """Exercise all 8 FastAPI v1 routes against real PG 18.6 and real worker.run_one()."""
    with patch.dict(os.environ, env_vars | {"ANALYZER_CONFIG": str(registry_path)}):
        settings = load_settings()
        initialize(settings)
        ci, dashboard = settings.callers
        submit_key = f"m32r-submit-{secrets.token_hex(8)}"
        revise_key = f"m32r-revise-{secrets.token_hex(8)}"
        submit_headers = {"Authorization": "Bearer " + ci.secret(), "Idempotency-Key": submit_key}
        ci_headers = {"Authorization": "Bearer " + ci.secret(), "X-Analyzer-Project": project_alias}
        view_headers = {"Authorization": "Bearer " + dashboard.secret(), "X-Analyzer-Project": project_alias}
        submit_body = dict(project=project_alias, launch_id=target.launch_id, failed_item_id=target.failed_item_id)

        with presence(), TestClient(api.app) as client:
            # 1. GET /health/live
            live_resp = client.get("/health/live")
            require(live_resp.status_code == 200 and live_resp.json() == {"status": "ok"}, "health/live failed")

            # 2. GET /health/ready
            ready_resp = client.get("/health/ready")
            require(ready_resp.status_code == 200 and ready_resp.json() == {"status": "ok"}, "health/ready failed")

            # 3. POST /api/v1/investigations (submit + idempotent duplicate)
            sub_resp = client.post(api.BUSINESS, headers=submit_headers, json=submit_body)
            require(sub_resp.status_code == 202 and sub_resp.json()["status"] == "QUEUED", "submit failed")
            job = sub_resp.json()["investigation_id"]
            dup_resp = client.post(api.BUSINESS, headers=submit_headers, json=submit_body)
            require(
                dup_resp.status_code == 200
                and dup_resp.json()["investigation_id"] == job
                and dup_resp.json()["status"] == "QUEUED",
                "duplicate submit failed",
            )

            # 4. GET /api/v1/investigations (lookup)
            lookup_resp = client.get(
                api.BUSINESS,
                params=dict(project=project_alias, launch_id=target.launch_id, failed_item_id=target.failed_item_id),
                headers={"Authorization": "Bearer " + dashboard.secret()},
            )
            require(
                lookup_resp.status_code == 200
                and len(lookup_resp.json()["items"]) == 1
                and lookup_resp.json()["items"][0]["investigation_id"] == job,
                "lookup failed",
            )

            # 5. GET /api/v1/investigations/{investigation_id} (status)
            status_resp = client.get(f"{api.BUSINESS}/{job}", headers=view_headers)
            require(
                status_resp.status_code == 200 and status_resp.json()["investigation_id"] == job,
                "status route failed",
            )

            # 6. GET /api/v1/investigations/{investigation_id}/revisions (history)
            hist_before = client.get(f"{api.BUSINESS}/{job}/revisions", headers=view_headers)
            require(
                hist_before.status_code == 200 and [i["revision"] for i in hist_before.json()["items"]] == [1],
                "history route before revise failed",
            )

            # Execute worker for revision 1
            require(run_one(settings, lambda _: None), "worker did not claim revision 1")

            # 7. GET /api/v1/investigations/{investigation_id}/revisions/1/report (2 consistent authorized GETs)
            pub_rev1 = verify_service_publication(
                db,
                client,
                settings,
                job=job,
                revision=1,
                project_alias=project_alias,
                submit_headers=submit_headers,
                submit_body=submit_body,
                view_headers=view_headers,
            )

            # 8. POST /api/v1/investigations/{investigation_id}/revisions (revise -> revision 2)
            rev_headers = ci_headers | {"Idempotency-Key": revise_key}
            rev_resp = client.post(
                f"{api.BUSINESS}/{job}/revisions",
                headers=rev_headers,
                json={"parent_revision": 1, "reason": "MANUAL_REVIEW"},
            )
            require(
                rev_resp.status_code == 202 and rev_resp.json()["revision"] == 2,
                f"revise route failed: {rev_resp.status_code} {rev_resp.text}",
            )
            require(run_one(settings, lambda _: None), "worker did not claim revision 2")
            rev2_report = client.get(f"{api.BUSINESS}/{job}/revisions/2/report", headers=view_headers)
            require(rev2_report.status_code == 200, "revision 2 report GET failed")

            hist_after = client.get(f"{api.BUSINESS}/{job}/revisions", headers=view_headers)
            require(
                hist_after.status_code == 200 and [i["revision"] for i in hist_after.json()["items"]] == [1, 2],
                "history route after revise failed",
            )

        return dict(
            routes_verified=list(ALL_EIGHT_OPERATIONS),
            investigation_id=job,
            revisions=[1, 2],
            rev1_report_version=pub_rev1["report_version"],
            rev2_report_version=rev2_report.json()["report_id"],
            audit_report_ok=pub_rev1["audit_report_ok"],
        )


def run_service_trial(
    db,
    target: ReplayAttempt,
    *,
    registry_path: Path,
    env_vars: dict[str, str],
    trial_dir: Path,
    project_alias: str = "clearing-lab",
    on_worker_event: Callable[[dict], None] | None = None,
    verify_complete: bool = True,
) -> dict:
    """Execute one full service trial (submit, duplicate submit, worker, 2 GETs, receipt verification)."""
    trial_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    trace_dir = trial_dir / "trace"
    audit_dir = trial_dir / "audit"
    trace_dir.mkdir(mode=0o700, exist_ok=True)
    audit_dir.mkdir(mode=0o700, exist_ok=True)

    run_env = env_vars | {
        "ANALYZER_CONFIG": str(registry_path),
        "RPA_TRACE_DIR": str(trace_dir),
        "M32_AUDIT_DIR": str(audit_dir),
    }
    events_seen: list[dict] = []

    def emit(event: dict) -> None:
        events_seen.append(dict(event))
        if on_worker_event is not None:
            on_worker_event(event)

    with patch.dict(os.environ, run_env):
        settings = load_settings()
        initialize(settings)
        ci, dashboard = settings.callers
        key = f"m32r-{target.example}-{secrets.token_hex(6)}"
        submit_headers = {"Authorization": "Bearer " + ci.secret(), "Idempotency-Key": key}
        view_headers = {"Authorization": "Bearer " + dashboard.secret(), "X-Analyzer-Project": project_alias}
        submit_body = dict(project=project_alias, launch_id=target.launch_id, failed_item_id=target.failed_item_id)

        with presence(), TestClient(api.app) as client:
            submit_resp = client.post(api.BUSINESS, headers=submit_headers, json=submit_body)
            require(submit_resp.status_code == 202, f"submit failed: {submit_resp.status_code}")
            job = submit_resp.json()["investigation_id"]
            dup_resp = client.post(api.BUSINESS, headers=submit_headers, json=submit_body)
            require(
                dup_resp.status_code == 200
                and dup_resp.json()["investigation_id"] == job
                and dup_resp.json()["status"] == "QUEUED",
                "pre-worker duplicate submit failed",
            )
            claimed = run_one(settings, emit)
            require(claimed, "worker failed to claim queued job")

            row, = db.execute("SELECT * FROM jobs WHERE job=%s AND revision=1", (job,)).fetchall()
            observations = db.execute(
                "SELECT generation, seq, purpose, operation, target, page, outcome, response, checksum "
                "FROM attempts WHERE job=%s AND revision=1 ORDER BY seq",
                (job,),
            ).fetchall()

            if row["state"] != "committed":
                reports = db.execute("SELECT * FROM reports WHERE job=%s", (job,)).fetchall()
                require(not reports, "uncommitted job unexpectedly persisted a report")
                get_resp = client.get(f"{api.BUSINESS}/{job}/revisions/1/report", headers=view_headers)
                require(get_resp.status_code in (404, 409), f"expected 404/409 for stopped job, got {get_resp.status_code}")
                return dict(
                    example=target.example,
                    job=job,
                    state=row["state"],
                    terminal_status=row["state"].upper(),
                    reason=row["reason"],
                    execution=row["execution"],
                    generation=row["generation"],
                    published=None,
                    readback=None,
                    report_version=None,
                    observations=observations,
                    events=events_seen,
                    trace_dir=str(trace_dir),
                )

            pub = verify_service_publication(
                db,
                client,
                settings,
                job=job,
                revision=1,
                project_alias=project_alias,
                submit_headers=submit_headers,
                submit_body=submit_body,
                view_headers=view_headers,
            )

    spool_path = audit_dir / f"{pub['execution']}.json"
    spool = json.loads(spool_path.read_bytes()) if spool_path.is_file() else None
    multipage = None
    if verify_complete and spool is not None:
        multipage = verify_multipage_trial(target, observations, spool["visible"])

    trace_spans = trace.events(trace_dir)
    secret = (trace_dir / "aliases.key").read_bytes() if (trace_dir / "aliases.key").is_file() else None
    aliased_exec = trace.alias(secret, "execution", pub["execution"]) if secret else pub["execution"]

    return dict(
        example=target.example,
        job=job,
        state="committed",
        terminal_status="COMPLETED",
        reason=None,
        generation=pub["generation"],
        raw_execution=pub["execution"],
        execution=aliased_exec,
        report_version=pub["report_version"],
        checksum=pub["checksum"],
        published=pub["published"],
        business=pub["business"],
        readback=pub["readback_second"],
        audit_report_ok=pub["audit_report_ok"],
        view_checks=pub["view_checks"],
        visible=spool["visible"] if spool else None,
        spool=spool,
        multipage=multipage,
        observations=observations,
        events=events_seen,
        trace_dir=str(trace_dir),
        trace_span_count=len(trace_spans),
        model_calls=sum(s["attrs"].get("calls", 0) for s in trace_spans),
    )


def _recovery_child_main(action: str, work_dir: Path, locator_json: str, idempotency_key: str, project_alias: str) -> None:
    """Child process entry point for genuine cross-process crash + lease-expiry recovery."""
    settings = load_settings()
    project = next(p for p in settings.projects if p.project == project_alias)
    ci, dashboard = settings.callers
    submit_headers = {"Authorization": "Bearer " + ci.secret(), "Idempotency-Key": idempotency_key}
    view_headers = {"Authorization": "Bearer " + dashboard.secret(), "X-Analyzer-Project": project_alias}
    body = json.loads(locator_json) | {"project": project_alias}
    receipt_path = work_dir / "receipt.json"
    prefix_path = work_dir / "prefix.json"

    with presence(), TestClient(api.app) as client, connect() as db:
        if action == "interrupt":
            start_ns = time.monotonic_ns()
            resp = client.post(api.BUSINESS, headers=submit_headers, json=body)
            require(resp.status_code == 202, f"child submit failed: {resp.status_code}")
            admitted = resp.json() | {"start_ns": start_ns}
            receipt_path.write_text(json.dumps(admitted), encoding="utf-8")
            dup = client.post(api.BUSINESS, headers=submit_headers, json=body)
            require(dup.status_code == 200 and dup.json()["status"] == "QUEUED", "child duplicate submit failed")
        else:
            admitted = json.loads(receipt_path.read_bytes())
            prefix = json.loads(prefix_path.read_bytes())
            dup = client.post(api.BUSINESS, headers=submit_headers, json=body)
            require(
                dup.status_code == 200 and dup.json()["status"] in ("RUNNING", "RECOVERING"),
                f"unexpected status before takeover: {dup.status_code} {dup.text}",
            )

        job = admitted["investigation_id"]

        def fetch_job() -> dict:
            row, = db.execute("SELECT * FROM jobs WHERE job=%s AND revision=1", (job,)).fetchall()
            return row

        def on_event(event: dict) -> None:
            if action != "interrupt" or event["event"] != "interpreted":
                return
            row = fetch_job()
            require(row["generation"] == 1 and bool(row["checkpoint_id"]) and row["used"] > 0, "missing prefix state")
            require(not db.execute("SELECT 1 FROM reports WHERE job=%s", (job,)).fetchone(), "premature commit")
            saved_prefix = {k: row[k] for k in ("execution", "job", "revision", "deadline", "checkpoint_id", "used")}
            prefix_path.write_text(json.dumps(saved_prefix, default=str), encoding="utf-8")
            # Hard process crash after interpretation and before publication.
            os._exit(86)

        deadline = time.monotonic() + 30.0
        while not run_one(settings, on_event):
            require(action == "recover" and time.monotonic() < deadline, "lease was not reclaimed before timeout")
            time.sleep(0.1)

        if action == "interrupt":
            raise RuntimeError("interrupt hook was never triggered")

        row = fetch_job()
        require(row["state"] == "committed", f"recovery worker stopped: {row['state']} {row['reason']}")
        require(row["generation"] == 2, f"expected generation 2, got {row['generation']}")
        require(
            prefix["job"] == job
            and prefix["revision"] == row["revision"]
            and prefix["execution"] != row["execution"]
            and prefix["deadline"] == str(row["deadline"])
            and prefix["used"] < row["used"]
            and prefix["checkpoint_id"] == row["checkpoint_id"],
            "inconsistent lease takeover state",
        )
        reports = db.execute("SELECT * FROM reports WHERE job=%s", (job,)).fetchall()
        require(len(reports) == 1, f"expected exactly 1 publication, got {len(reports)}")
        saved = reports[0]
        require(all(saved[k] == row[k] for k in ("execution", "generation", "revision")), "report execution drift")

        endpoint = f"{api.BUSINESS}/{job}/revisions/1/report"
        first = client.get(endpoint, headers=view_headers)
        second = client.get(endpoint, headers=view_headers)
        require(first.status_code == 200 and second.status_code == 200, "recovery GET failed")
        rendered = projection.render_saved(row, project, saved).model_dump(mode="json")
        require(first.json() == rendered == second.json(), "recovery publication and GETs diverged")

        dup_done = client.post(api.BUSINESS, headers=submit_headers, json=body)
        require(dup_done.status_code == 200 and dup_done.json()["status"] == "COMPLETED", "final idempotency failed")
        require(not run_one(settings, lambda _: None), "post-recovery GET scheduled extra work")

        secret = (Path(os.environ["RPA_TRACE_DIR"]) / "aliases.key").read_bytes()
        result = dict(
            job=job,
            generation=row["generation"],
            raw_execution=row["execution"],
            execution=trace.alias(secret, "execution", row["execution"]),
            previous_execution=trace.alias(secret, "execution", prefix["execution"]),
            report_version=saved["report_id"],
            published=rendered,
            readback=second.json(),
            publications=len(reports),
        )
        (work_dir / "result.json").write_text(json.dumps(result), encoding="utf-8")


def run_cross_process_recovery(
    db,
    target: ReplayAttempt,
    *,
    registry_path: Path,
    env_vars: dict[str, str],
    work_dir: Path,
    project_alias: str = "clearing-lab",
) -> dict:
    """Crash Process 1 after interpreted/before publish, wait for real lease expiry, recover in Process 2."""
    work_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    initialize_for_registry(registry_path, env_vars)
    trace_dir = work_dir / "trace"
    audit_dir = work_dir / "audit"
    trace_dir.mkdir(mode=0o700, exist_ok=True)
    audit_dir.mkdir(mode=0o700, exist_ok=True)

    locator = json.dumps(dict(launch_id=target.launch_id, failed_item_id=target.failed_item_id))
    idempotency_key = f"m32r-recover-{secrets.token_hex(8)}"
    repo_root = Path(__file__).resolve().parents[4]
    child_env = {
        k: os.environ[k]
        for k in ("PATH", "LANG", "LC_ALL", "HOME", "M32R_OFFLINE_ONLY", "M32R_LAB_DIR", "M32R_PG32R")
        if k in os.environ
    } | env_vars | {
        "ANALYZER_CONFIG": str(registry_path),
        "RPA_TRACE_DIR": str(trace_dir),
        "M32_AUDIT_DIR": str(audit_dir),
        "PYTHONPATH": f"{repo_root / 'src'}:{repo_root / 'test'}",
    }

    def spawn_child(action: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "rp_analyzer_quality.m32r.harness.service_runner",
                "--child",
                action,
                "--work-dir",
                str(work_dir),
                "--locator",
                locator,
                "--idempotency-key",
                idempotency_key,
                "--project-alias",
                project_alias,
            ],
            cwd=str(repo_root),
            env=child_env,
            capture_output=True,
            text=True,
            timeout=60,
        )

    proc1 = spawn_child("interrupt")
    require(
        proc1.returncode == 86,
        f"Process 1 expected exit 86, got {proc1.returncode}: {proc1.stderr[-400:]}",
    )
    prefix = json.loads((work_dir / "prefix.json").read_bytes())

    # Confirm 0 publications exist between Process 1 crash and Process 2 recovery.
    mid_reports = db.execute("SELECT count(*) AS n FROM reports WHERE job=%s", (prefix["job"],)).fetchone()["n"]
    require(mid_reports == 0, "report appeared after Process 1 crash before recovery")

    proc2 = spawn_child("recover")
    require(
        proc2.returncode == 0,
        f"Process 2 recovery failed with exit {proc2.returncode}: {proc2.stderr[-400:]}",
    )

    result = json.loads((work_dir / "result.json").read_bytes())
    observations = db.execute(
        "SELECT generation, seq, purpose, operation, target, page, outcome, response, checksum "
        "FROM attempts WHERE job=%s AND revision=1 ORDER BY seq",
        (result["job"],),
    ).fetchall()
    require(
        any(e["generation"] == 2 and e["purpose"] == "resume" and e["operation"] == "logs" and e["outcome"] == "ok"
            for e in observations),
        "missing generation-2 resume log verification",
    )

    spool = json.loads((audit_dir / f"{result['raw_execution']}.json").read_bytes())
    multipage = verify_multipage_trial(target, observations, spool["visible"])

    spans = trace.events(trace_dir)
    roots = [s for s in spans if s["name"] == "investigation.execute"]
    require(len(roots) == 2, f"expected 2 worker executions in trace, got {len(roots)}")
    require(roots[0]["end_ns"] is None and roots[0]["attrs"]["outcome"] == "missing_end", "killed root not preserved")
    require(
        roots[1]["attrs"].get("previous_execution") == roots[0]["attrs"]["execution"]
        and roots[1]["attrs"]["outcome"] == "finished",
        "recovery trace missing previous_execution link",
    )
    pub_spans = [s for s in spans if s["name"] == "publish"]
    require(len(pub_spans) == 1, f"expected 1 publish span, got {len(pub_spans)}")
    model_calls = sum(s["attrs"].get("calls", 0) for s in spans)
    require(model_calls == 0, f"expected 0 extra live model calls on recovery, got {model_calls}")

    return dict(
        result,
        prefix=prefix,
        multipage=multipage,
        trace_dir=str(trace_dir),
        worker_executions=len(roots),
        model_calls=model_calls,
    )


def run_live_rp_trial(
    *,
    rp_dir: Path,
    run_dir: Path,
    out_dir: Path,
    lab_dir: Path | None = None,
    pg32r_bin: Path | None = None,
    domain_digest: str | None = DEFAULT_PACK_DIGEST,
    mcs_port: int = DEFAULT_MCS_PORT,
    environment: str | None = None,
    m32r_arm: str | None = None,
    extra_env: dict[str, str] | None = None,
) -> dict:
    """Submit a live local RP captured attempt after proving MCS is stopped, using isolated PG 18.6."""
    mcs_proof = assert_mcs_stopped(port=mcs_port)
    rp_dir = rp_dir.resolve()
    run_dir = run_dir.resolve()
    out_dir = out_dir.resolve()
    out_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    require((rp_dir.stat().st_mode & 0o077) == 0, "private rp_dir required (0700)")
    reader_key_path = rp_dir / "reader.key"
    require((reader_key_path.stat().st_mode & 0o077) == 0, "private reader.key required (0600)")

    binding = json.loads((rp_dir / "binding.json").read_bytes())
    require(
        binding["origin"] == "http://127.0.0.1:18081" and binding["rp_project"].startswith("m32rclear_"),
        "binding must target dedicated M3.2-R local RP project",
    )
    readback_receipt = json.loads((run_dir / "readback_receipt.json").read_bytes())
    require(
        readback_receipt["rp_project"] == binding["rp_project"]
        and readback_receipt["reader_id"] == binding["reader_id"]
        and readback_receipt["userRole"] == "USER"
        and readback_receipt["projectRole"] == "MEMBER"
        and readback_receipt["text_digests_matched"] is True,
        "readback receipt must be verified by the ordinary MEMBER reader",
    )

    sent_groups = json.loads((run_dir / "sent-1.json").read_bytes())
    sent_lines = [line for group in sent_groups for line in group]
    resolved_env = environment or ("m32r" if m32r_arm else binding["environment"])
    target = ReplayAttempt(
        example=run_dir.name,
        lines=sent_lines,
        launch_id=readback_receipt["launch_id"],
        failed_item_id=readback_receipt["failed_item_id"],
        launch_uuid=readback_receipt["launch_uuid"],
        item_uuid=readback_receipt["item_uuid"],
        environment=resolved_env,
    )
    reader_token = reader_key_path.read_text(encoding="utf-8").strip()
    registry, env_secrets = build_service_config(
        origin=binding["origin"],
        rp_project=binding["rp_project"],
        reader_id=binding["reader_id"],
        project_alias=binding["project"],
        binding_id=binding["binding_id"],
        lab_mode="live_service",
        log_profile="A",
        environment=resolved_env,
        m32r_arm=m32r_arm,
        domain_digest=domain_digest,
        rp_token=reader_token,
    )
    # Match binding.json's credential_ref & instance exactly.
    registry["projects"][0]["credential_ref"] = binding["credential_ref"]
    registry["projects"][0]["instance"] = binding["instance"]
    env_secrets[binding["credential_ref"]] = reader_token

    reg_path = out_dir / "registry.json"
    write_registry(reg_path, registry)
    (out_dir / "mcs_stopped_proof.json").write_text(json.dumps(mcs_proof, indent=2, sort_keys=True) + "\n")

    with ephemeral_pg_store(lab_dir=lab_dir, pg32r_bin=pg32r_bin) as (_, pg_env, db):
        trial = run_service_trial(
            db,
            target,
            registry_path=reg_path,
            env_vars=pg_env | env_secrets | (extra_env or {}),
            trial_dir=out_dir / "trial",
            project_alias=binding["project"],
            verify_complete=False,
        )
    summary = dict(
        mode="live_service",
        rp_project=binding["rp_project"],
        reader_id=binding["reader_id"],
        mcs_proof=mcs_proof,
        trial=trial,
    )
    (out_dir / "live_trial.json").write_text(json.dumps(summary, indent=2, sort_keys=True, default=str) + "\n")
    return summary


def run_replay_batch(
    *,
    inputs_dir: Path,
    out_dir: Path,
    lab_dir: Path | None = None,
    pg32r_bin: Path | None = None,
    domain_digest: str | None = DEFAULT_PACK_DIGEST,
    mcs_port: int = DEFAULT_MCS_PORT,
) -> list[dict]:
    """Run all frozen JSON inputs in inputs_dir through isolated PG 18.6 + multi-page replay_server."""
    mcs_proof = assert_mcs_stopped(port=mcs_port)
    src_dir = (inputs_dir / "inputs") if (inputs_dir / "inputs").is_dir() else inputs_dir
    input_files = sorted(src_dir.glob("*.json"))
    require(bool(input_files), f"no JSON inputs found under {src_dir}")
    out_dir = out_dir.resolve()
    out_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    (out_dir / "mcs_stopped_proof.json").write_text(json.dumps(mcs_proof, indent=2, sort_keys=True) + "\n")

    token = secrets.token_hex(24)
    trials = []
    with ephemeral_pg_store(lab_dir=lab_dir, pg32r_bin=pg32r_bin) as (_, pg_env, db), replay_server(token) as (origin, controller):
        registry, env_secrets = build_service_config(
            origin=origin,
            rp_token=token,
            lab_mode="replay_service",
            log_profile="A",
            domain_digest=domain_digest,
        )
        reg_path = out_dir / "registry.json"
        write_registry(reg_path, registry)
        for path in input_files:
            lines = load_public_fragments(path)
            attempt = make_attempt(path.stem, lines)
            controller.load_wire(build_multipage_wire(attempt))
            trial = run_service_trial(
                db,
                attempt,
                registry_path=reg_path,
                env_vars=pg_env | env_secrets,
                trial_dir=out_dir / path.stem,
                verify_complete=True,
            )
            trials.append(trial)
    (out_dir / "trials.json").write_text(json.dumps(trials, indent=2, sort_keys=True, default=str) + "\n")
    return trials


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--child", choices=("interrupt", "recover"))
    mode.add_argument("--live", action="store_true", help="Run live RP trial with MCS-stopped proof")
    mode.add_argument("--inputs", type=Path, help="Run frozen multi-page JSON replay batch")
    parser.add_argument("--work-dir", type=Path)
    parser.add_argument("--locator")
    parser.add_argument("--idempotency-key")
    parser.add_argument("--project-alias", default="clearing-lab")
    parser.add_argument("--rp-dir", type=Path)
    parser.add_argument("--run-dir", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--lab-dir", type=Path, default=None)
    parser.add_argument("--pg32r", type=Path, default=None)
    parser.add_argument("--domain-digest", default=DEFAULT_PACK_DIGEST)
    parser.add_argument("--no-domain", action="store_true")
    parser.add_argument("--mcs-port", type=int, default=DEFAULT_MCS_PORT)
    args = parser.parse_args()

    domain = None if args.no_domain else args.domain_digest
    if args.child:
        require(
            args.work_dir is not None and args.locator is not None and args.idempotency_key is not None,
            "missing child recovery arguments",
        )
        _recovery_child_main(args.child, args.work_dir, args.locator, args.idempotency_key, args.project_alias)
        return
    if args.live:
        require(args.rp_dir is not None and args.run_dir is not None and args.out is not None,
                "--live requires --rp-dir, --run-dir, and --out")
        res = run_live_rp_trial(
            rp_dir=args.rp_dir,
            run_dir=args.run_dir,
            out_dir=args.out,
            lab_dir=args.lab_dir,
            pg32r_bin=args.pg32r,
            domain_digest=domain,
            mcs_port=args.mcs_port,
        )
        print(json.dumps(dict(state=res["trial"]["state"], report_version=res["trial"]["report_version"],
                              audit_report_ok=res["trial"].get("audit_report_ok"),
                              mcs_port_closed=res["mcs_proof"]["mcs_port_closed"]), sort_keys=True))
        return
    require(args.out is not None, "--inputs requires --out")
    trials = run_replay_batch(
        inputs_dir=args.inputs,
        out_dir=args.out,
        lab_dir=args.lab_dir,
        pg32r_bin=args.pg32r,
        domain_digest=domain,
        mcs_port=args.mcs_port,
    )
    print(json.dumps(dict(count=len(trials), committed=sum(t["state"] == "committed" for t in trials)), sort_keys=True))


if __name__ == "__main__":
    main()
