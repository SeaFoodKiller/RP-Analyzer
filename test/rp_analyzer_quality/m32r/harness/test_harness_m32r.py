"""Offline and isolated PG 18.6 tests for the M3.2-R service harness."""

from copy import deepcopy
from http.client import HTTPConnection
import json
import os
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from rp_analyzer_agent.service import api
from rp_analyzer_agent.service.config import load_settings
from rp_analyzer_agent.service.runtime import presence
from rp_analyzer_agent.service.storage import initialize

from .replay_server import (
    DEFAULT_PROJECT,
    DEFAULT_READER,
    FaultPolicy,
    build_multipage_wire,
    build_synthetic_giveup_lines,
    make_attempt,
    replay_server,
)
from .service_runner import (
    DEFAULT_LAB_DIR,
    DEFAULT_PACK_DIGEST,
    build_service_config,
    canonical_digest,
    ephemeral_pg_store,
    exercise_all_eight_routes,
    run_cross_process_recovery,
    run_service_trial,
    truncate_service_tables,
    verify_multipage_trial,
    write_registry,
)


def _offline_observations_from_wire(attempt, wire):
    """Project replay wire payloads into the exact shape stored in PG attempts."""
    root = f"/api/v1/{DEFAULT_PROJECT}"
    item_body = wire[f"{root}/item/{attempt.failed_item_id}"]
    observations = [
        dict(
            purpose="observe",
            outcome="ok",
            operation="item",
            target=attempt.failed_item_id,
            page=None,
            response=item_body,
        )
    ]
    visible_fragments = []
    page_paths = sorted(
        (int(path.split("page.page=")[1].split("&")[0]), path)
        for path in wire
        if "/log?" in path
    )
    entries_chrono = []
    for page_num, path in page_paths:
        body = wire[path]
        projected_rows = []
        for row in body["content"]:
            projected = dict(
                id=row["id"],
                itemId=row["itemId"],
                time=row["time"],
                text_digest=canonical_digest([row["message"], False]),
            )
            projected_rows.append(projected)
            entries_chrono.append(
                (row["time"], f"item:{attempt.failed_item_id}:page:{page_num}:log:{row['id']}", row["message"])
            )
        observations.append(
            dict(
                purpose="observe",
                outcome="ok",
                operation="logs",
                target=attempt.failed_item_id,
                page=page_num,
                response=dict(content=projected_rows, page=body["page"]),
            )
        )
    entries_chrono.sort(key=lambda item: item[0])
    for _, ref, text in entries_chrono:
        visible_fragments.append(dict(ref=ref, text=text))
    return observations, dict(coverage="complete", fragments=visible_fragments)


# ---------------------------------------------------------------------------
# Offline unit tests (no PG or network dependency beyond loopback replay)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("count", "expected_page_sizes"),
    [
        (19, [19]),
        (20, [20]),
        (21, [20, 1]),
        (40, [20, 20]),
        (41, [20, 20, 1]),
    ],
)
def test_multipage_wire_and_verifier_cover_19_20_21_40_41_fragments(count, expected_page_sizes):
    lines = build_synthetic_giveup_lines(count)
    attempt = make_attempt(f"case-{count}", lines)
    wire = build_multipage_wire(attempt)

    page_paths = sorted(
        (int(path.split("page.page=")[1].split("&")[0]), path)
        for path in wire
        if "/log?" in path
    )
    assert [num for num, _ in page_paths] == list(range(1, len(expected_page_sizes) + 1))
    assert [len(wire[path]["content"]) for _, path in page_paths] == expected_page_sizes
    assert all(wire[path]["page"]["totalElements"] == count for _, path in page_paths)

    all_rows = [row for _, path in page_paths for row in wire[path]["content"]]
    assert [row["message"] for row in all_rows] == list(reversed(lines))

    observations, visible = _offline_observations_from_wire(attempt, wire)
    receipt = verify_multipage_trial(attempt, observations, visible)
    assert receipt["expected_fragments"] == count
    assert receipt["expected_pages"] == len(expected_page_sizes)
    assert receipt["observed_pages"] == list(range(1, len(expected_page_sizes) + 1))
    assert receipt["pages_spanned"] == list(range(1, len(expected_page_sizes) + 1))


@pytest.mark.parametrize(("count", "deleted_page"), [(21, 2), (41, 3)])
def test_verify_multipage_trial_rejects_deleted_page_or_tampered_digest(count, deleted_page):
    lines = build_synthetic_giveup_lines(count)
    attempt = make_attempt(f"deleted-{count}", lines)
    wire = build_multipage_wire(attempt)
    observations, visible = _offline_observations_from_wire(attempt, wire)

    # Deleting a later page from observed attempts must fail verification immediately.
    without_page = [e for e in observations if not (e["operation"] == "logs" and e["page"] == deleted_page)]
    with pytest.raises(RuntimeError, match="missing or unexpected log pages"):
        verify_multipage_trial(attempt, without_page, visible)

    # Incomplete coverage must fail even if all fragments are present.
    with pytest.raises(RuntimeError, match="incomplete coverage"):
        verify_multipage_trial(attempt, observations, dict(visible, coverage="partial"))

    # Tampered text_digest on the last page must fail verification.
    tampered = deepcopy(observations)
    tampered[-1]["response"]["content"][0]["text_digest"] = canonical_digest(["tampered", False])
    with pytest.raises(RuntimeError, match="text_digest mismatch"):
        verify_multipage_trial(attempt, tampered, visible)


def test_replay_server_enforces_bearer_token_and_fault_injection():
    lines = build_synthetic_giveup_lines(41)
    attempt = make_attempt("fault-probe", lines)
    wire = build_multipage_wire(attempt)
    root = f"/api/v1/{DEFAULT_PROJECT}"
    page2_path = f"{root}/log?filter.eq.item={attempt.failed_item_id}&page.page=2&page.size=20&page.sort=logTime,DESC"
    page3_path = f"{root}/log?filter.eq.item={attempt.failed_item_id}&page.page=3&page.size=20&page.sort=logTime,DESC"

    fault = FaultPolicy(missing_pages={2}, denied_pages={3})
    with replay_server("secret-replay-token", fault) as (origin, controller):
        controller.load_wire(wire)
        port = int(origin.rsplit(":", 1)[1])

        def fetch(path: str, token: str = "secret-replay-token") -> int:
            conn = HTTPConnection("127.0.0.1", port, timeout=2)
            try:
                conn.request("GET", path, headers={"Authorization": "Bearer " + token})
                return conn.getresponse().status
            finally:
                conn.close()

        assert fetch("/api/users", token="wrong") == 403
        assert fetch("/api/users") == 200
        assert fetch("/unknown/path") == 404
        assert fetch(page2_path) == 404
        assert fetch(page3_path) == 403

        controller.set_revoked(True)
        assert fetch("/api/users") == 403
        assert len(controller.snapshot_requests()) == 6


# ---------------------------------------------------------------------------
# Isolated PG 18.6 integration tests via pg32r
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def isolated_pg():
    """Provision one isolated PG 18.6 cluster for this test module via pg32r."""
    pg32r_bin = DEFAULT_LAB_DIR / "bin" / "pg32r"
    if not pg32r_bin.is_file():
        pytest.skip("pg32r helper not installed in $RUN/lab/bin")
    with ephemeral_pg_store(lab_dir=DEFAULT_LAB_DIR, pg32r_bin=pg32r_bin) as (name, pg_env, db):
        # Bootstrap schema once via real service initialize().
        with replay_server("bootstrap-token-0001") as (origin, _):
            registry, env_secrets = build_service_config(origin=origin, rp_token="bootstrap-token-0001")
            with patch.dict(os.environ, pg_env | env_secrets):
                settings_obj = None
                import tempfile

                with tempfile.TemporaryDirectory() as tmp:
                    reg_path = Path(tmp) / "registry.json"
                    write_registry(reg_path, registry)
                    with patch.dict(os.environ, {"ANALYZER_CONFIG": str(reg_path)}):
                        settings_obj = load_settings()
                        initialize(settings_obj)
        yield pg_env, db


@pytest.fixture(autouse=False)
def clean_pg(isolated_pg):
    pg_env, db = isolated_pg
    truncate_service_tables(db)
    return pg_env, db


def test_pg_all_eight_api_v1_routes_and_idempotency(clean_pg, tmp_path):
    pg_env, db = clean_pg
    attempt = make_attempt("eight-routes", build_synthetic_giveup_lines(21))
    wire = build_multipage_wire(attempt)
    token = "replay-eight-routes-token-01"

    with replay_server(token) as (origin, controller):
        controller.load_wire(wire)
        registry, env_secrets = build_service_config(
            origin=origin,
            rp_token=token,
            lab_mode="replay_service",
            log_profile="A",
            domain_digest=DEFAULT_PACK_DIGEST,
        )
        reg_path = tmp_path / "registry.json"
        write_registry(reg_path, registry)
        receipt = exercise_all_eight_routes(
            db,
            attempt,
            registry_path=reg_path,
            env_vars=pg_env | env_secrets,
        )

    assert receipt["routes_verified"] == [
        "live", "ready", "submit", "lookup", "status", "history", "revise", "report",
    ]
    assert receipt["revisions"] == [1, 2]
    assert receipt["rev1_report_version"] != receipt["rev2_report_version"]
    assert receipt["audit_report_ok"] >= 2


@pytest.mark.parametrize("fragment_count", [19, 20, 21, 40, 41])
def test_pg_multipage_complete_for_19_20_21_40_41_fragments(clean_pg, tmp_path, fragment_count):
    pg_env, db = clean_pg
    attempt = make_attempt(f"mp-{fragment_count}", build_synthetic_giveup_lines(fragment_count))
    wire = build_multipage_wire(attempt)
    token = f"replay-mp-{fragment_count}-token-001"

    with replay_server(token) as (origin, controller):
        controller.load_wire(wire)
        registry, env_secrets = build_service_config(
            origin=origin,
            rp_token=token,
            lab_mode="replay_service",
            log_profile="A",
            domain_digest=DEFAULT_PACK_DIGEST,
        )
        reg_path = tmp_path / "registry.json"
        write_registry(reg_path, registry)
        trial = run_service_trial(
            db,
            attempt,
            registry_path=reg_path,
            env_vars=pg_env | env_secrets,
            trial_dir=tmp_path / f"trial-{fragment_count}",
            verify_complete=True,
        )

    expected_pages = (fragment_count + 19) // 20
    assert trial["state"] == "committed"
    assert trial["audit_report_ok"] == 2
    assert trial["model_calls"] == 0
    assert trial["multipage"]["expected_fragments"] == fragment_count
    assert trial["multipage"]["expected_pages"] == expected_pages
    assert trial["multipage"]["observed_pages"] == list(range(1, expected_pages + 1))
    assert trial["multipage"]["pages_spanned"] == list(range(1, expected_pages + 1))


def test_pg_deleted_page_and_denied_page_are_detected(clean_pg, tmp_path):
    pg_env, db = clean_pg

    # Case 1: 21 fragments with page 2 deleted (HTTP 404) -> partial coverage, verifier rejects.
    attempt_21 = make_attempt("deleted-page-21", build_synthetic_giveup_lines(21))
    wire_21 = build_multipage_wire(attempt_21)
    token_21 = "replay-deleted-page-token-01"
    with replay_server(token_21, FaultPolicy(missing_pages={2})) as (origin, controller):
        controller.load_wire(wire_21)
        registry, env_secrets = build_service_config(
            origin=origin, rp_token=token_21, lab_mode="replay_service", log_profile="A",
        )
        reg_path = tmp_path / "reg21.json"
        write_registry(reg_path, registry)
        trial_21 = run_service_trial(
            db,
            attempt_21,
            registry_path=reg_path,
            env_vars=pg_env | env_secrets,
            trial_dir=tmp_path / "trial-del21",
            verify_complete=False,
        )

    assert trial_21["state"] == "committed"
    assert trial_21["visible"]["coverage"] == "partial"
    assert len(trial_21["visible"]["fragments"]) == 20
    assert "incomplete_context" in trial_21["readback"]["limitations"]
    with pytest.raises(RuntimeError, match="incomplete coverage"):
        verify_multipage_trial(attempt_21, trial_21["observations"], trial_21["visible"])

    # Case 2: 41 fragments with page 3 denied (HTTP 403) -> owner withheld, no complete report.
    truncate_service_tables(db)
    attempt_41 = make_attempt("denied-page-41", build_synthetic_giveup_lines(41))
    wire_41 = build_multipage_wire(attempt_41)
    token_41 = "replay-denied-page-token-01"
    with replay_server(token_41, FaultPolicy(denied_pages={3})) as (origin, controller):
        controller.load_wire(wire_41)
        registry, env_secrets = build_service_config(
            origin=origin, rp_token=token_41, lab_mode="replay_service", log_profile="A",
        )
        reg_path = tmp_path / "reg41.json"
        write_registry(reg_path, registry)
        trial_41 = run_service_trial(
            db,
            attempt_41,
            registry_path=reg_path,
            env_vars=pg_env | env_secrets,
            trial_dir=tmp_path / "trial-deny41",
            verify_complete=False,
        )

    assert trial_41["state"] == "committed"
    # Denied owner is withheld from audit and business facts.
    assert trial_41["visible"] is None
    assert "denied" in trial_41["readback"]["limitations"]


def test_pg_cross_process_recovery_after_interpreted_before_publish(clean_pg, tmp_path):
    pg_env, db = clean_pg
    attempt = make_attempt("recovery-21", build_synthetic_giveup_lines(21))
    wire = build_multipage_wire(attempt)
    token = "replay-recovery-token-0001"

    with replay_server(token) as (origin, controller):
        controller.load_wire(wire)
        registry, env_secrets = build_service_config(
            origin=origin,
            rp_token=token,
            lab_mode="replay_service",
            log_profile="A",
            domain_digest=DEFAULT_PACK_DIGEST,
            lease_seconds=2,
        )
        reg_path = tmp_path / "registry.json"
        write_registry(reg_path, registry)
        recovered = run_cross_process_recovery(
            db,
            attempt,
            registry_path=reg_path,
            env_vars=pg_env | env_secrets,
            work_dir=tmp_path / "recovery",
        )

    assert recovered["generation"] == 2
    assert recovered["publications"] == 1
    assert recovered["model_calls"] == 0
    assert recovered["worker_executions"] == 2
    assert recovered["execution"] != recovered["previous_execution"]
    assert recovered["published"] == recovered["readback"]
    assert recovered["multipage"]["observed_pages"] == [1, 2]
    assert recovered["multipage"]["verified_fragments"] == 21


def test_pg_revocation_before_publish_blocks_publication(clean_pg, tmp_path):
    pg_env, db = clean_pg
    attempt = make_attempt("revoke-before-pub", build_synthetic_giveup_lines(21))
    wire = build_multipage_wire(attempt)
    token = "replay-revoke-before-token"

    with replay_server(token) as (origin, controller):
        controller.load_wire(wire)
        registry, env_secrets = build_service_config(
            origin=origin, rp_token=token, lab_mode="replay_service", log_profile="A",
        )
        reg_path = tmp_path / "registry.json"
        write_registry(reg_path, registry)

        def revoke_on_interpreted(event: dict) -> None:
            if event["event"] == "interpreted":
                controller.set_revoked(True)

        trial = run_service_trial(
            db,
            attempt,
            registry_path=reg_path,
            env_vars=pg_env | env_secrets,
            trial_dir=tmp_path / "revoke-before",
            on_worker_event=revoke_on_interpreted,
            verify_complete=False,
        )

    assert trial["state"] == "stopped"
    assert trial["reason"] == "ACCESS_REVOKED"
    assert trial["published"] is None
    assert trial["readback"] is None
    assert trial["report_version"] is None


def test_pg_revocation_after_publish_blocks_authorized_get(clean_pg, tmp_path):
    pg_env, db = clean_pg
    attempt = make_attempt("revoke-after-pub", build_synthetic_giveup_lines(19))
    wire = build_multipage_wire(attempt)
    token = "replay-revoke-after-token"

    with replay_server(token) as (origin, controller):
        controller.load_wire(wire)
        registry, env_secrets = build_service_config(
            origin=origin, rp_token=token, lab_mode="replay_service", log_profile="A",
        )
        reg_path = tmp_path / "registry.json"
        write_registry(reg_path, registry)
        trial = run_service_trial(
            db,
            attempt,
            registry_path=reg_path,
            env_vars=pg_env | env_secrets,
            trial_dir=tmp_path / "revoke-after",
            verify_complete=True,
        )
        assert trial["state"] == "committed"

        # Revoke upstream RP access after publication -> GET must return 403 FORBIDDEN.
        controller.set_revoked(True)
        with patch.dict(os.environ, pg_env | env_secrets | {"ANALYZER_CONFIG": str(reg_path)}):
            settings = load_settings()
            dashboard = settings.callers[1]
            headers = {
                "Authorization": "Bearer " + dashboard.secret(),
                "X-Analyzer-Project": "clearing-lab",
            }
            with TestClient(api.app) as client:
                blocked = client.get(
                    f"{api.BUSINESS}/{trial['job']}/revisions/1/report",
                    headers=headers,
                )
        assert blocked.status_code == 403
        assert blocked.json()["code"] == "FORBIDDEN"


def test_pg_disable_switch_and_idempotency_conflict(clean_pg, tmp_path):
    pg_env, db = clean_pg
    attempt = make_attempt("disable-switch", build_synthetic_giveup_lines(19), environment="lab")
    other = make_attempt("disable-other", build_synthetic_giveup_lines(19), environment="lab")
    wire = build_multipage_wire(attempt)
    token = "replay-disable-token-0001"

    with replay_server(token) as (origin, controller):
        controller.load_wire(wire)

        # 1. Disable LAB/model analysis (M3.0 default path: lab_mode=None, log_profile="off").
        registry, env_secrets = build_service_config(
            origin=origin, rp_token=token, lab_mode=None, log_profile="off", domain_digest=None,
        )
        reg_path = tmp_path / "default_reg.json"
        write_registry(reg_path, registry)
        trial = run_service_trial(
            db,
            attempt,
            registry_path=reg_path,
            env_vars=pg_env | env_secrets,
            trial_dir=tmp_path / "default-path",
            verify_complete=False,
        )
        assert trial["state"] == "committed"
        assert trial["visible"] is None
        assert trial["model_calls"] == 0

        # 2. Idempotency conflict: reusing the same Idempotency-Key for a different target -> 409.
        with patch.dict(os.environ, pg_env | env_secrets | {"ANALYZER_CONFIG": str(reg_path)}):
            settings = load_settings()
            ci, dashboard = settings.callers
            shared_key = "conflict-key-001"
            submit_headers = {"Authorization": "Bearer " + ci.secret(), "Idempotency-Key": shared_key}
            with presence(), TestClient(api.app) as client:
                r1 = client.post(
                    api.BUSINESS,
                    headers=submit_headers,
                    json=dict(project="clearing-lab", launch_id=attempt.launch_id, failed_item_id=attempt.failed_item_id),
                )
                assert r1.status_code == 200
                r2 = client.post(
                    api.BUSINESS,
                    headers=submit_headers,
                    json=dict(project="clearing-lab", launch_id=other.launch_id, failed_item_id=other.failed_item_id),
                )
                assert r2.status_code == 409
                assert r2.json()["code"] == "IDEMPOTENCY_CONFLICT"

        # 3. Project disable switch (enabled=False) blocks both submit and report readback with 403.
        disabled_reg, _ = build_service_config(
            origin=origin, rp_token=token, lab_mode=None, log_profile="off", project_enabled=False,
            ci_token=env_secrets["M32R_CI_CALLER"], dashboard_token=env_secrets["M32R_DASHBOARD_CALLER"],
        )
        write_registry(reg_path, disabled_reg)
        with patch.dict(os.environ, pg_env | env_secrets | {"ANALYZER_CONFIG": str(reg_path)}):
            settings = load_settings()
            ci, dashboard = settings.callers
            with TestClient(api.app) as client:
                sub = client.post(
                    api.BUSINESS,
                    headers={"Authorization": "Bearer " + ci.secret(), "Idempotency-Key": "disabled-submit"},
                    json=dict(project="clearing-lab", launch_id=other.launch_id, failed_item_id=other.failed_item_id),
                )
                get_rep = client.get(
                    f"{api.BUSINESS}/{trial['job']}/revisions/1/report",
                    headers={"Authorization": "Bearer " + dashboard.secret(), "X-Analyzer-Project": "clearing-lab"},
                )
        assert sub.status_code == 403 and sub.json()["code"] == "FORBIDDEN"
        assert get_rep.status_code == 403 and get_rep.json()["code"] == "FORBIDDEN"


def test_m30_regression_exposes_all_43_assignments():
    from ...m30.evaluation import __main__ as m30_main
    from .m30_regression import Pg32rLab

    plan = m30_main.assignments()
    assert len(plan) == 43
    assert {"contract", "projects", "page-one", "lost-on-publication", "lost-on-view", "lost-on-resume"} <= set(plan)
    assert issubclass(Pg32rLab, object)


def test_assert_mcs_stopped_passes_on_closed_port_and_rejects_open_port():
    import socket
    from .service_runner import assert_mcs_stopped

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        with pytest.raises(RuntimeError, match="still listening"):
            assert_mcs_stopped(port=port)

    proof = assert_mcs_stopped(port=port)
    assert proof["mcs_port"] == port
    assert proof["mcs_port_closed"] is True


