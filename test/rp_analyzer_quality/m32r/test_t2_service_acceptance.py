"""M3.2-R T2 End-to-End Service Acceptance Suite (Gate SERVICE) over Real PostgreSQL 18.6.

Exercises ALL 33 business T2 synthetic cases from ``producer/t2_pack.py``
(T2-01..T2-05 + CCD regression), plus an explicit empty-candidate contrast on
``t2_01_valid_plus_one``, paired cross-case invariance checks, and a post-commit
access-revocation control through the exact production FastAPI + PostgreSQL 18.6
+ worker + ``render_saved`` + authorized GET pipeline.

Strictly offline (``M32R_OFFLINE_ONLY=1``, ZERO live Gemini API calls).
When ``M32R_T2_SERVICE_OUT`` is set, exports ``service_t2_cases.json`` and
``service_t2_summary.json`` containing exact verbatim HTTP GET reports and
public synthetic context metadata for independent evaluation.
"""

from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import tempfile
import time
from typing import Any
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest

from rp_analyzer_agent.domains.clearing.give_up_pack import PACK_DIGEST
from rp_analyzer_agent.m32r.contracts import ProposalBundle, canonical_bytes, canonical_digest
from rp_analyzer_agent.m32r.provider import (
    DEFAULT_MODEL,
    _packet_checksum,
    get_provider_dispatch_stats,
    is_offline_only,
    parse_extraction_envelope,
    reset_provider_dispatch_stats,
)
from rp_analyzer_agent.m32r.workflow import rules_payload_for_arm
from rp_analyzer_agent.service import api, projection
from rp_analyzer_agent.service.config import load_settings
from rp_analyzer_agent.service.runtime import presence
from rp_analyzer_agent.service.storage import initialize
from rp_analyzer_agent.service.worker import run_one

from rp_analyzer_quality.m32r.harness.replay_server import (
    DEFAULT_PROJECT,
    DEFAULT_READER,
    replay_server,
)
from rp_analyzer_quality.m32r.harness.service_runner import (
    build_service_config,
    canonical_digest as runner_digest,
    ephemeral_pg_store,
    resolve_pg32r_paths,
    truncate_service_tables,
    verify_multipage_trial,
    write_registry,
)
from rp_analyzer_quality.m32r.producer.t2_pack import (
    MaterializedT2Case,
    T2CaseSpec,
    build_t2_case_specs,
    materialize_t2_case,
    wrap_gemini_wire_envelope,
)

BUSINESS_SPECS: list[T2CaseSpec] = [s for s in build_t2_case_specs() if s.section != "T2-06"]
BUSINESS_SPECS_BY_ID: dict[str, T2CaseSpec] = {s.case_id: s for s in BUSINESS_SPECS}
assert len(BUSINESS_SPECS) == 33


def _safe_truncate(db) -> None:
    exists = db.execute("SELECT to_regclass('bindings') AS rel").fetchone()
    if exists and exists["rel"] is not None:
        truncate_service_tables(db)


def _seal_replay_packet_from_envelope(
    path: Path,
    *,
    mat: MaterializedT2Case,
    envelope: dict[str, Any],
    arm: str,
    pack_digest: str | None,
    study_key: str,
    allow_empty_control: bool = False,
) -> dict[str, Any]:
    """Parse a fixed Gemini wire envelope through the real unpacker and seal a replay packet."""
    ctx = mat.wire_context
    outcome, reason, bundle, unresolved = parse_extraction_envelope(envelope, ctx)
    if allow_empty_control and outcome == "INVALID" and reason == "empty":
        outcome = "OK"
        reason = "empty_candidate"
        bundle = ProposalBundle(events=[], links=[], notes=[])
    assert outcome in ("OK", "PARTIAL"), f"Envelope parse failed for {study_key}: {outcome} {reason} {unresolved}"
    assert bundle is not None

    rules_payload = rules_payload_for_arm(arm, pack_digest, context=ctx)
    rules_digest = canonical_digest(rules_payload)
    raw_sha = sha256(canonical_bytes(envelope)).hexdigest()
    pkt: dict[str, Any] = {
        "operation": "extract",
        "visible_digest": ctx.visible_digest(),
        "rules_digest": rules_digest,
        "receipt": {
            "call_id": f"t2-svc-{study_key}",
            "study_key": study_key,
            "model_version": DEFAULT_MODEL,
            "outcome": outcome,
            "reason": reason,
            "halt": False,
            "calls": 0,
            "raw_sha256": raw_sha,
            "visible_digest": ctx.visible_digest(),
            "rules_digest": rules_digest,
        },
        "proposal": bundle.model_dump(mode="json"),
        "unresolved": unresolved,
    }
    pkt["packet_checksum"] = _packet_checksum(pkt)
    path.write_text(json.dumps(pkt, ensure_ascii=False, indent=2), encoding="utf-8")
    return pkt


class _ServiceAcceptanceHarness:
    """Shared session harness over one isolated PG 18.6 cluster and loopback RP replay server."""

    def __init__(self, *, db, pg_env: dict[str, str], origin: str, controller, rp_token: str, work_dir: Path):
        self.db = db
        self.pg_env = pg_env
        self.origin = origin
        self.controller = controller
        self.rp_token = rp_token
        self.work_dir = work_dir
        self.records: list[dict[str, Any]] = []
        self.by_key: dict[tuple[str, str], dict[str, Any]] = {}
        self.passed_keys: set[tuple[str, str]] = set()
        self.revocation_control: dict[str, Any] | None = None
        self.started_monotonic = time.monotonic()

    def execute_case(
        self,
        spec: T2CaseSpec,
        *,
        variant: str = "primary",
        force_empty_rd_candidate: bool = False,
    ) -> dict[str, Any]:
        """Run one T2 case end-to-end through FastAPI -> PG -> worker -> 2 authorized GETs."""
        t0 = time.monotonic()
        mat = materialize_t2_case(spec)
        pack_digest = PACK_DIGEST if spec.pack_digest_ref else None

        if force_empty_rd_candidate:
            arm = "R-D"
        elif spec.model_wire_kind == "extract_envelope":
            arm = "R-D"
        else:
            arm = "R-S"

        _safe_truncate(self.db)
        self.controller.set_revoked(False)
        self.controller.clear_requests()
        self.controller.load_wire(mat.rp_wire)

        case_dir = self.work_dir / f"{spec.case_id}__{variant}"
        case_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        trace_dir = case_dir / "trace"
        audit_dir = case_dir / "audit"
        trace_dir.mkdir(mode=0o700, exist_ok=True)
        audit_dir.mkdir(mode=0o700, exist_ok=True)

        replay_env: dict[str, str] = {}
        if arm == "R-D":
            pkt_path = case_dir / "extract_packet.json"
            if force_empty_rd_candidate:
                envelope = wrap_gemini_wire_envelope({"events": [], "links": [], "notes": []})
                _seal_replay_packet_from_envelope(
                    pkt_path,
                    mat=mat,
                    envelope=envelope,
                    arm=arm,
                    pack_digest=pack_digest,
                    study_key=f"{spec.case_id}-{variant}",
                    allow_empty_control=True,
                )
            else:
                assert spec.model_extract_envelope is not None
                _seal_replay_packet_from_envelope(
                    pkt_path,
                    mat=mat,
                    envelope=spec.model_extract_envelope,
                    arm=arm,
                    pack_digest=pack_digest,
                    study_key=f"{spec.case_id}-{variant}",
                    allow_empty_control=False,
                )
            replay_env["M32R_REPLAY_PACKET"] = str(pkt_path)

        registry, secrets_env = build_service_config(
            origin=self.origin,
            rp_project=DEFAULT_PROJECT,
            reader_id=DEFAULT_READER,
            lab_mode="replay_service",
            log_profile="A",
            environment="m32r",
            m32r_arm=arm,
            domain_digest=pack_digest,
            rp_token=self.rp_token,
        )
        reg_path = case_dir / "registry.json"
        write_registry(reg_path, registry)

        run_env = self.pg_env | secrets_env | replay_env | {
            "ANALYZER_CONFIG": str(reg_path),
            "RPA_TRACE_DIR": str(trace_dir),
            "M32_AUDIT_DIR": str(audit_dir),
            "M32R_OFFLINE_ONLY": "1",
        }
        stats_before = get_provider_dispatch_stats()

        with patch.dict(os.environ, run_env, clear=False):
            os.environ.pop("M32R_REPLAY_EXPLANATION_PACKET", None)
            os.environ.pop("M32R_REPLAY_DIR", None)
            if "M32R_REPLAY_PACKET" not in replay_env:
                os.environ.pop("M32R_REPLAY_PACKET", None)

            assert is_offline_only() is True
            settings = load_settings()
            initialize(settings)
            project = settings.projects[0]
            ci, dashboard = settings.callers
            idempotency_key = f"t2svc-{spec.case_id}-{variant}-{secrets.token_hex(6)}"
            submit_headers = {
                "Authorization": "Bearer " + ci.secret(),
                "Idempotency-Key": idempotency_key,
            }
            view_headers = {
                "Authorization": "Bearer " + dashboard.secret(),
                "X-Analyzer-Project": project.project,
            }
            submit_body = {
                "project": project.project,
                "launch_id": mat.attempt.launch_id,
                "failed_item_id": mat.attempt.failed_item_id,
            }

            with presence(), TestClient(api.app) as client:
                # 1. Submit + immediate idempotent duplicate submit
                sub1 = client.post(api.BUSINESS, headers=submit_headers, json=submit_body)
                assert sub1.status_code == 202 and sub1.json()["status"] == "QUEUED", sub1.text
                job = sub1.json()["investigation_id"]
                revision = int(sub1.json()["revision"])
                assert revision == 1

                sub2 = client.post(api.BUSINESS, headers=submit_headers, json=submit_body)
                assert sub2.status_code == 200, sub2.text
                assert sub2.json()["investigation_id"] == job
                assert int(sub2.json()["revision"]) == revision
                assert sub2.json()["status"] == "QUEUED"
                jobs_count_pre = self.db.execute("SELECT count(*) AS n FROM jobs WHERE job=%s", (job,)).fetchone()["n"]
                assert jobs_count_pre == 1

                # 2. Execute real worker
                assert run_one(settings, lambda _: None) is True

                row, = self.db.execute(
                    "SELECT * FROM jobs WHERE job=%s AND revision=%s", (job, revision)
                ).fetchall()
                assert row["state"] == "committed", f"{spec.case_id}: job state={row['state']} reason={row['reason']}"

                saved, = self.db.execute(
                    "SELECT * FROM reports WHERE job=%s AND revision=%s", (job, revision)
                ).fetchall()
                assert (
                    runner_digest([job, revision, row["spec"], row["snapshot"], saved["report_id"], saved["result"]])
                    == saved["checksum"]
                )
                rendered = projection.render_saved(row, project, saved).model_dump(mode="json")

                # 3. Post-commit idempotent duplicate submit
                sub3 = client.post(api.BUSINESS, headers=submit_headers, json=submit_body)
                assert sub3.status_code == 200 and sub3.json()["investigation_id"] == job
                assert sub3.json()["status"] == "COMPLETED"
                jobs_count_post = self.db.execute("SELECT count(*) AS n FROM jobs WHERE job=%s", (job,)).fetchone()["n"]
                assert jobs_count_post == 1

                # 4. Authorized GET #1
                endpoint = f"{api.BUSINESS}/{job}/revisions/{revision}/report"
                resp1 = client.get(endpoint, headers=view_headers)
                assert resp1.status_code == 200, f"GET #1 failed: {resp1.status_code} {resp1.text}"
                get1 = resp1.json()

                # Snapshot state after GET #1, before GET #2
                rp_hits_after_get1 = len(self.controller.snapshot_requests())
                attempts_after_get1 = self.db.execute(
                    "SELECT count(*) AS n FROM attempts WHERE job=%s AND revision=%s", (job, revision)
                ).fetchone()["n"]
                views_after_get1 = self.db.execute(
                    "SELECT count(*) AS n FROM views WHERE job=%s AND revision=%s", (job, revision)
                ).fetchone()["n"]
                replays_after_get1 = get_provider_dispatch_stats()["recorded_replays"]

                # 5. Authorized GET #2
                resp2 = client.get(endpoint, headers=view_headers)
                assert resp2.status_code == 200, f"GET #2 failed: {resp2.status_code} {resp2.text}"
                get2 = resp2.json()

                rp_hits_after_get2 = len(self.controller.snapshot_requests())
                attempts_after_get2 = self.db.execute(
                    "SELECT count(*) AS n FROM attempts WHERE job=%s AND revision=%s", (job, revision)
                ).fetchone()["n"]
                views_after_get2 = self.db.execute(
                    "SELECT count(*) AS n FROM views WHERE job=%s AND revision=%s", (job, revision)
                ).fetchone()["n"]
                replays_after_get2 = get_provider_dispatch_stats()["recorded_replays"]
                row_after_get2 = self.db.execute(
                    "SELECT generation, execution, state FROM jobs WHERE job=%s AND revision=%s", (job, revision)
                ).fetchone()
                reports_count = self.db.execute(
                    "SELECT count(*) AS n FROM reports WHERE job=%s AND revision=%s", (job, revision)
                ).fetchone()["n"]
                second_get_worker_claimed = run_one(settings, lambda _: None)

                observations = self.db.execute(
                    "SELECT generation, seq, purpose, operation, target, page, outcome, response, checksum "
                    "FROM attempts WHERE job=%s AND revision=%s ORDER BY seq",
                    (job, revision),
                ).fetchall()
                view_rows = self.db.execute(
                    "SELECT operation, outcome FROM views WHERE job=%s AND revision=%s ORDER BY requested_at",
                    (job, revision),
                ).fetchall()

        # Verify GET parity, render_saved parity, and ZERO re-investigation on 2nd GET
        assert get1 == get2
        assert get1 == rendered
        assert attempts_after_get2 == attempts_after_get1
        assert replays_after_get2 == replays_after_get1
        assert second_get_worker_claimed is False
        assert reports_count == 1
        assert row_after_get2["generation"] == row["generation"]
        assert row_after_get2["execution"] == row["execution"]
        assert views_after_get2 > views_after_get1
        assert all(v["outcome"] == "ok" for v in view_rows)

        # Verify every page and fragment across RP multi-page wire matches spool visible context
        spool_path = audit_dir / f"{row['execution']}.json"
        assert spool_path.is_file(), f"Missing audit spool for {spec.case_id}"
        spool = json.loads(spool_path.read_bytes())
        multipage = verify_multipage_trial(mat.attempt, observations, spool["visible"])

        stats_after = get_provider_dispatch_stats()
        stats_delta = {
            k: stats_after[k] - stats_before[k]
            for k in ("live_network_calls", "mock_transport_calls", "offline_blocked_calls", "recorded_replays")
        }
        assert stats_delta["live_network_calls"] == 0
        if arm == "R-D":
            assert stats_delta["recorded_replays"] == 1
        else:
            assert stats_delta["recorded_replays"] == 0

        # Read-only view-reauthorization RP requests during GET #2 (zero investigation attempts)
        second_get_rp_reqs = self.controller.snapshot_requests()[rp_hits_after_get1:rp_hits_after_get2]
        assert all(r["method"] == "GET" and r["status"] == 200 for r in second_get_rp_reqs)

        elapsed_ms = max(0, round((time.monotonic() - t0) * 1000))
        record: dict[str, Any] = {
            "case_id": spec.case_id,
            "section": spec.section,
            "family": spec.family,
            "arm": arm,
            "variant": variant,
            "investigation_id": job,
            "revision": revision,
            "report_id": saved["report_id"],
            "checksum": saved["checksum"],
            "idempotent_duplicate_ok": True,
            "get1_equals_get2": True,
            "get_equals_render_saved": True,
            "second_get_rp_hits_delta": len(second_get_rp_reqs),
            "second_get_reinvestigation_attempts_delta": attempts_after_get2 - attempts_after_get1,
            "second_get_replay_dispatches_delta": replays_after_get2 - replays_after_get1,
            "second_get_worker_claimed": second_get_worker_claimed,
            "second_get_view_checks_delta": views_after_get2 - views_after_get1,
            "http_status": resp1.status_code,
            "get_report": get1,
            "published": rendered,
            "context": mat.wire_context.model_dump(mode="json"),
            "visible": spool["visible"],
            "seen_items": {str(mat.attempt.failed_item_id): None},
            "multipage": multipage,
            "dispatch_stats_delta": stats_delta,
            "elapsed_ms": elapsed_ms,
        }
        self.records.append(record)
        self.by_key[(spec.case_id, variant)] = record
        return record


@pytest.fixture(scope="module")
def service_env():
    """Provision ONE isolated PG 18.6 store and ONE loopback RP replay server for all 33+ cases."""
    resolved_lab, pg32r_bin = resolve_pg32r_paths()
    assert pg32r_bin.is_file(), (
        f"missing pg32r helper at {pg32r_bin}; set M32R_LAB_DIR / M32R_PG32R to the isolated T2 lab"
    )
    reset_provider_dispatch_stats()
    rp_token = secrets.token_hex(24)

    with (
        patch.dict(os.environ, {"M32R_OFFLINE_ONLY": "1"}),
        tempfile.TemporaryDirectory(prefix="m32r-t2-svc-") as tmp_root,
        ephemeral_pg_store("m32r-t2-service", lab_dir=resolved_lab, pg32r_bin=pg32r_bin) as (_, pg_env, db),
        replay_server(rp_token) as (origin, controller),
    ):
        work_dir = Path(tmp_root)
        work_dir.chmod(0o700)
        harness = _ServiceAcceptanceHarness(
            db=db,
            pg_env=pg_env,
            origin=origin,
            controller=controller,
            rp_token=rp_token,
            work_dir=work_dir,
        )
        yield harness

        final_stats = get_provider_dispatch_stats()
        assert final_stats["live_network_calls"] == 0, f"Unexpected live Gemini calls: {final_stats}"

        export_dir_raw = os.environ.get("M32R_T2_SERVICE_OUT", "").strip()
        if export_dir_raw:
            out_dir = Path(export_dir_raw).expanduser().resolve()
            out_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            total_elapsed_ms = max(0, round((time.monotonic() - harness.started_monotonic) * 1000))

            cases_payload = harness.records
            summary_payload = {
                "total_cases": len(harness.records),
                "passed_cases": len(harness.passed_keys),
                "primary_cases_count": sum(1 for r in harness.records if r["variant"] == "primary"),
                "empty_candidate_contrast_cases_count": sum(
                    1 for r in harness.records if r["variant"] == "empty_candidate_contrast"
                ),
                "revocation_control": harness.revocation_control,
                "live_network_calls": final_stats["live_network_calls"],
                "offline_blocked_calls": final_stats["offline_blocked_calls"],
                "recorded_replays": final_stats["recorded_replays"],
                "offline_only_env": final_stats["offline_only_env"],
                "total_elapsed_ms": total_elapsed_ms,
                "timing_disclaimer": (
                    "Offline synthetic RP + recorded-packet replay timing only; "
                    "does NOT represent live Gemini API latency or cost."
                ),
            }
            (out_dir / "service_t2_cases.json").write_text(
                json.dumps(cases_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            (out_dir / "service_t2_summary.json").write_text(
                json.dumps(summary_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )


def _facts_of(report: dict[str, Any], *kinds: str) -> list[dict[str, Any]]:
    if not kinds:
        return list(report["facts"])
    allowed = set(kinds)
    return [c for c in report["facts"] if c["kind"] in allowed]


def _rule_refs(report: dict[str, Any]) -> set[str]:
    return {
        ref
        for claim in report["facts"]
        for ref in claim.get("evidence_refs", [])
        if ref.startswith("rule:")
    }


def _all_report_text(report: dict[str, Any]) -> str:
    parts = [c["summary"] for c in report["facts"]]
    parts.extend(h["summary"] for h in report.get("hypotheses", []))
    if report.get("next_check"):
        parts.append(str(report["next_check"]))
    return "\n".join(parts)


def _assert_case_business_invariants(case_id: str, record: dict[str, Any]) -> None:
    """Assert core business contract invariants directly on the verbatim HTTP GET Report."""
    report = record["get_report"]
    discs = _facts_of(report, "discrepancy")
    assertion_only = _facts_of(report, "assertion_only")
    gaps = _facts_of(report, "gap")
    conflicts = _facts_of(report, "conflict")
    rule_refs = _rule_refs(report)
    text = _all_report_text(report)

    # Every non-boilerplate business claim must carry at least one evidence reference
    for claim in report["facts"]:
        assert claim["evidence_refs"], f"{case_id}: claim {claim['claim_id']} missing evidence_refs"

    # ---- T2-01: Field rejection persistence & non-empty failure completion ----
    if case_id == "t2_01_valid_plus_one":
        assert report["outcome"] == "COMPLETE"
        assert any("T17/L rev 2" in c["summary"] and "+1" in c["summary"] for c in discs)
        assert any("GU2R-05" in ref for ref in rule_refs)
        assert any(c["kind"] == "verified_link" for c in report["facts"])

    elif case_id in ("t2_01_rejected_999_with_actual", "t2_01_rejected_888_with_actual"):
        assert report["outcome"] == "EVIDENCE_GAP"
        assert not discs
        assert "999" not in text and "+993" not in text and "888" not in text and "+882" not in text
        assert any("T17/L rev 2" in c["summary"] and "6" in c["summary"] and "7" in c["summary"] for c in assertion_only)
        assert any("unverified_readback_field" in c["summary"] for c in gaps)
        assert any("账户" in c["summary"] and "B" in c["summary"] for c in report["facts"])
        assert report["next_check"] and "lots" in report["next_check"]

    elif case_id == "t2_01_rejected_999_no_actual":
        assert report["outcome"] == "EVIDENCE_GAP"
        assert not discs
        assert "999" not in text and "+993" not in text
        assert any("T17/L rev 2" in c["summary"] and "6" in c["summary"] for c in assertion_only)
        assert any("unverified_readback_field" in c["summary"] for c in gaps)
        assert any("账户" in c["summary"] and "B" in c["summary"] for c in report["facts"])

    elif case_id == "t2_01_omitted_lots":
        assert report["outcome"] == "EVIDENCE_GAP"
        assert not discs
        assert any("T17/L rev 2" in c["summary"] and "6" in c["summary"] and "7" in c["summary"] for c in assertion_only)
        assert any("unverified_readback_field" in c["summary"] for c in gaps)
        assert report["next_check"] and "lots" in report["next_check"]

    elif case_id == "t2_01_two_fields_one_resolved":
        assert report["outcome"] == "EVIDENCE_GAP"
        assert any("T17/L rev 2" in c["summary"] and "+1" in c["summary"] for c in discs)
        assert any(
            "T17/L rev 2" in c["summary"] and "价格" in c["summary"] and "125" in c["summary"] and "130" in c["summary"]
            for c in assertion_only
        )
        assert any("unverified_readback_field" in c["summary"] and "price" in c["summary"] for c in gaps)
        assert "unverified_readback_field" in report["limitations"]
        assert report["next_check"] and "price" in report["next_check"]

    # ---- T2-02: Relationship independence, cross-request, multipage ----
    elif case_id == "t2_02_dual_same_acct_unmapped":
        assert report["outcome"] == "EVIDENCE_GAP"
        assert not discs
        assert any("unbound_result" in c["summary"] for c in gaps)

    elif case_id in ("t2_02_dual_same_acct_mapped", "t2_02_dual_same_acct_swapped"):
        assert report["outcome"] == "COMPLETE"
        assert any("T17:B rev 2" in c["summary"] and "+1" in c["summary"] for c in discs)

    elif case_id == "t2_02_dual_same_acct_g2_changed":
        assert report["outcome"] == "COMPLETE"
        assert any("T17:B rev 2" in c["summary"] and "+1" in c["summary"] for c in discs)
        assert any("T18:B rev 2" in c["summary"] and "+3" in c["summary"] for c in discs)

    elif case_id == "t2_02_contradictory_mapping":
        assert report["outcome"] == "EVIDENCE_GAP"
        assert not discs
        assert any("unbound_result" in c["summary"] for c in gaps)

    elif case_id == "t2_02_ambiguous_multi_result":
        assert report["outcome"] == "CONFLICT"
        assert len(conflicts) == 1
        assert _facts_of(report, "ambiguous_target")
        assert any("ambiguous_result" in c["summary"] for c in gaps)

    elif case_id == "t2_02_stable_explicit_mapping_rs":
        assert record["arm"] == "R-S"
        assert report["outcome"] == "COMPLETE"
        assert any("T17:B rev 2" in c["summary"] and "+1" in c["summary"] for c in discs)

    elif case_id == "t2_02_multipage_21_two_pages":
        assert record["arm"] == "R-S"
        assert report["outcome"] == "COMPLETE"
        assert record["multipage"]["expected_pages"] == 2
        assert record["multipage"]["observed_pages"] == [1, 2]
        assert record["multipage"]["pages_spanned"] == [1, 2]
        assert any("T17:B rev 2" in c["summary"] and "+1" in c["summary"] for c in discs)

    # ---- T2-03: Source role, rollover, expectation origin, conflict ----
    elif case_id == "t2_03_rollover_not_readback":
        assert report["outcome"] == "EVIDENCE_GAP"
        assert not discs
        assert assertion_only
        assert any("missing_readback" in c["summary"] for c in gaps)

    elif case_id == "t2_03_rollover_restored_readback":
        assert report["outcome"] == "COMPLETE"
        assert any("T17:B rev 2" in c["summary"] and "+1" in c["summary"] for c in discs)

    elif case_id == "t2_03_expectation_6_8_7_unknown_origin":
        assert report["outcome"] == "COMPLETE"
        assert any("T17/L rev 2" in c["summary"] and "-1" in c["summary"] and "预期来源未明" in c["summary"] for c in discs)
        assert "8 来源于原腿 6" not in text

    elif case_id == "t2_03_expectation_6_8_7_explicit_origin":
        assert report["outcome"] == "COMPLETE"
        explicit_discs = [c for c in discs if "T17/L rev 2" in c["summary"] and "-1" in c["summary"]]
        assert explicit_discs
        assert all("预期来源未明" not in c["summary"] for c in explicit_discs)

    elif case_id == "t2_03_expectation_6_6_7_no_origin_proof":
        assert report["outcome"] == "COMPLETE"
        assert any("T17/L rev 2" in c["summary"] and "+1" in c["summary"] and "预期来源未明" in c["summary"] for c in discs)

    elif case_id == "t2_03_readback_6_vs_assertion_7":
        assert report["outcome"] == "CONFLICT"
        assert conflicts
        assert any("6" in c["summary"] and "7" in c["summary"] for c in conflicts)

    # ---- T2-04: Per-target rule scope (IF vs FX / SF / IF neighbor / unknown) ----
    elif case_id == "t2_04_if_in_scope":
        assert report["outcome"] == "COMPLETE"
        assert any("T17/L rev 2" in c["summary"] and "+1" in c["summary"] for c in discs)
        assert any("GU2R-05" in ref for ref in rule_refs)

    elif case_id in (
        "t2_04_fx_only",
        "t2_04_fx_with_sf_neighbor",
        "t2_04_fx_with_if_neighbor",
        "t2_04_unknown_product",
    ):
        assert report["outcome"] == "COMPLETE"
        assert any("+2" in c["summary"] for c in discs)
        assert rule_refs == set(), f"{case_id} leaked IF rules onto out-of-scope GET report: {rule_refs}"

    # ---- T2-05: E06/D04/Decimal units/reword/CCD regression ----
    elif case_id == "t2_05_rejected_neighbor_no_false_account_diff":
        assert report["outcome"] == "COMPLETE"
        assert any("T17:B rev 2" in c["summary"] and "+1" in c["summary"] for c in discs)
        assert not any("账户差异" in c["summary"] for c in discs)

    elif case_id == "t2_05_expired_sweep_status_not_account":
        assert report["outcome"] == "COMPLETE"
        assert any("G3" in c["summary"] and "EXPIRED" in c["summary"] for c in discs)
        assert any("GU2R-03" in ref for ref in rule_refs)
        assert not any("账户差异" in c["summary"] for c in discs)
        assert report["next_check"] and "G3" in report["next_check"]

    elif case_id == "t2_05_price_cnh_vs_table_no_unit":
        assert report["outcome"] == "COMPLETE"
        assert any("T51/L rev 2" in c["summary"] and "+1" in c["summary"] for c in discs)
        assert rule_refs == set()

    elif case_id == "t2_05_incompatible_points_vs_usd":
        incompat = _facts_of(report, "incompatible_unit")
        assert any(
            "T53/L rev 2" in c["summary"] and "points" in c["summary"] and "USD" in c["summary"]
            for c in incompat
        )
        assert not discs
        assert "incompatible_unit" in report["limitations"]

    elif case_id == "t2_05_d04_close_return_and_result":
        assert report["outcome"] == "COMPLETE"
        g1_discs = [c for c in discs if "G1" in c["summary"] and "PENDING" in c["summary"]]
        assert g1_discs
        assert all("独立查询读回 PENDING" not in c["summary"] for c in g1_discs)
        assert all("受理响应状态 PENDING" in c["summary"] for c in g1_discs)
        assert any("GU2R-03" in ref for ref in rule_refs)
        assert report["next_check"] and "G1" in report["next_check"]

    elif case_id == "t2_05_d04_remove_readback_gu2r06":
        assert report["outcome"] == "EVIDENCE_GAP"
        assert not discs
        assert assertion_only
        assert any("GU2R-06" in ref for ref in rule_refs)
        assert not any("GU2R-04" in ref or "GU2R-05" in ref for ref in rule_refs)

    elif case_id == "t2_05_reword_paraphrase_split_header":
        assert report["outcome"] == "COMPLETE"
        assert any(
            "T17/L rev 2" in c["summary"] and "+1" in c["summary"] and "断言实测 7" in c["summary"]
            for c in discs
        )

    elif case_id == "t2_05_ccd_regression_suspended_cancelled":
        assert record["arm"] == "R-S"
        assert any("IR-SEP" in c["summary"] and "SUSPENDED" in c["summary"] for c in assertion_only)
        assert any("FX-SEP" in c["summary"] and "CANCELLED" in c["summary"] for c in assertion_only)
        assert rule_refs == set()

    else:
        raise AssertionError(f"Unhandled business case_id: {case_id}")


@pytest.mark.parametrize("case_id", [s.case_id for s in BUSINESS_SPECS])
def test_t2_service_business_case_end_to_end_over_real_pg(service_env: _ServiceAcceptanceHarness, case_id: str):
    """Run each of the 33 business T2 cases end-to-end through FastAPI, PG 18.6, worker, and 2 authorized GETs."""
    spec = BUSINESS_SPECS_BY_ID[case_id]
    record = service_env.execute_case(spec, variant="primary")
    _assert_case_business_invariants(case_id, record)
    service_env.passed_keys.add((case_id, "primary"))


def test_t2_service_empty_candidate_contrast_on_t2_01_valid_plus_one(service_env: _ServiceAcceptanceHarness):
    """Same logs with empty R-D candidate must degrade cleanly from +1 COMPLETE to EVIDENCE_GAP without false +1."""
    spec = BUSINESS_SPECS_BY_ID["t2_01_valid_plus_one"]
    valid_rec = service_env.by_key.get((spec.case_id, "primary")) or service_env.execute_case(spec, variant="primary")
    empty_rec = service_env.execute_case(spec, variant="empty_candidate_contrast", force_empty_rd_candidate=True)

    valid_rep = valid_rec["get_report"]
    empty_rep = empty_rec["get_report"]

    assert valid_rep["outcome"] == "COMPLETE"
    assert empty_rep["outcome"] == "EVIDENCE_GAP"
    assert any("+1" in c["summary"] for c in _facts_of(valid_rep, "discrepancy"))
    assert not _facts_of(empty_rep, "discrepancy")
    assert _facts_of(empty_rep, "assertion_only")
    assert any("missing_readback" in c["summary"] for c in _facts_of(empty_rep, "gap"))
    assert valid_rep != empty_rep
    service_env.passed_keys.add((spec.case_id, "empty_candidate_contrast"))


def test_t2_service_cross_case_invariants_across_paired_controls(service_env: _ServiceAcceptanceHarness):
    """Verify single-variable invariance across paired committed GET reports."""
    # 1. Rejected 999 vs rejected 888 yield identical business report facts/outcome/next_check
    rep_999 = service_env.by_key[("t2_01_rejected_999_with_actual", "primary")]["get_report"]
    rep_888 = service_env.by_key[("t2_01_rejected_888_with_actual", "primary")]["get_report"]
    assert rep_999["outcome"] == rep_888["outcome"] == "EVIDENCE_GAP"
    assert rep_999["next_check"] == rep_888["next_check"]
    assert [(c["kind"], c["summary"]) for c in rep_999["facts"]] == [
        (c["kind"], c["summary"]) for c in rep_888["facts"]
    ]

    # 2. Swapping row order or mutating G2 leaves G1 discrepancy invariant
    rep_mapped = service_env.by_key[("t2_02_dual_same_acct_mapped", "primary")]["get_report"]
    rep_swapped = service_env.by_key[("t2_02_dual_same_acct_swapped", "primary")]["get_report"]
    rep_g2_changed = service_env.by_key[("t2_02_dual_same_acct_g2_changed", "primary")]["get_report"]
    g1_mapped = [c["summary"] for c in _facts_of(rep_mapped, "discrepancy") if "T17:B rev 2" in c["summary"]]
    g1_swapped = [c["summary"] for c in _facts_of(rep_swapped, "discrepancy") if "T17:B rev 2" in c["summary"]]
    g1_g2_changed = [c["summary"] for c in _facts_of(rep_g2_changed, "discrepancy") if "T17:B rev 2" in c["summary"]]
    assert g1_mapped == g1_swapped == g1_g2_changed
    assert len(g1_mapped) == 1 and "+1" in g1_mapped[0]

    # 3. Fixed FX target invariant when neighbor flips SF -> IF (both keep direct +2 and 0 IF rules)
    rep_fx_sf = service_env.by_key[("t2_04_fx_with_sf_neighbor", "primary")]["get_report"]
    rep_fx_if = service_env.by_key[("t2_04_fx_with_if_neighbor", "primary")]["get_report"]
    assert [c["summary"] for c in _facts_of(rep_fx_sf, "discrepancy")] == [
        c["summary"] for c in _facts_of(rep_fx_if, "discrepancy")
    ]
    assert _rule_refs(rep_fx_sf) == _rule_refs(rep_fx_if) == set()


def test_t2_service_post_commit_revocation_blocks_authorized_get(service_env: _ServiceAcceptanceHarness):
    """After committing a report and reading HTTP 200, revoking RP access MUST deny GET with 403 FORBIDDEN."""
    spec = BUSINESS_SPECS_BY_ID["t2_01_valid_plus_one"]
    mat = materialize_t2_case(spec)

    _safe_truncate(service_env.db)
    service_env.controller.set_revoked(False)
    service_env.controller.clear_requests()
    service_env.controller.load_wire(mat.rp_wire)

    rev_dir = service_env.work_dir / "post_commit_revocation"
    rev_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    pkt_path = rev_dir / "extract_packet.json"
    assert spec.model_extract_envelope is not None
    _seal_replay_packet_from_envelope(
        pkt_path,
        mat=mat,
        envelope=spec.model_extract_envelope,
        arm="R-D",
        pack_digest=PACK_DIGEST,
        study_key="t2-revocation-ctrl",
    )

    registry, secrets_env = build_service_config(
        origin=service_env.origin,
        rp_project=DEFAULT_PROJECT,
        reader_id=DEFAULT_READER,
        lab_mode="replay_service",
        log_profile="A",
        environment="m32r",
        m32r_arm="R-D",
        domain_digest=PACK_DIGEST,
        rp_token=service_env.rp_token,
    )
    reg_path = rev_dir / "registry.json"
    write_registry(reg_path, registry)

    run_env = service_env.pg_env | secrets_env | {
        "ANALYZER_CONFIG": str(reg_path),
        "M32R_REPLAY_PACKET": str(pkt_path),
        "M32R_OFFLINE_ONLY": "1",
    }

    with patch.dict(os.environ, run_env, clear=False):
        os.environ.pop("M32R_REPLAY_EXPLANATION_PACKET", None)
        os.environ.pop("M32R_REPLAY_DIR", None)
        settings = load_settings()
        initialize(settings)
        project = settings.projects[0]
        ci, dashboard = settings.callers
        submit_headers = {
            "Authorization": "Bearer " + ci.secret(),
            "Idempotency-Key": f"t2-revoke-{secrets.token_hex(6)}",
        }
        view_headers = {
            "Authorization": "Bearer " + dashboard.secret(),
            "X-Analyzer-Project": project.project,
        }
        submit_body = {
            "project": project.project,
            "launch_id": mat.attempt.launch_id,
            "failed_item_id": mat.attempt.failed_item_id,
        }

        with presence(), TestClient(api.app) as client:
            sub = client.post(api.BUSINESS, headers=submit_headers, json=submit_body)
            assert sub.status_code == 202
            job = sub.json()["investigation_id"]
            assert run_one(settings, lambda _: None) is True

            endpoint = f"{api.BUSINESS}/{job}/revisions/1/report"
            pre_revoke = client.get(endpoint, headers=view_headers)
            assert pre_revoke.status_code == 200

            # Revoke upstream RP access after commit -> authorized GET must return 403 FORBIDDEN
            service_env.controller.set_revoked(True)
            post_revoke = client.get(endpoint, headers=view_headers)
            assert post_revoke.status_code == 403
            assert post_revoke.json()["code"] == "FORBIDDEN"

    service_env.controller.set_revoked(False)
    service_env.revocation_control = {
        "status": "PASS",
        "investigation_id": job,
        "revision": 1,
        "pre_revoke_http_status": pre_revoke.status_code,
        "post_revoke_http_status": post_revoke.status_code,
        "post_revoke_error_code": post_revoke.json()["code"],
    }


def test_t2_service_zero_live_gemini_calls_verified_across_session(service_env: _ServiceAcceptanceHarness):
    """Cross-verify zero live Gemini network calls across all 33 primary cases + empty contrast + revocation."""
    assert len([r for r in service_env.records if r["variant"] == "primary"]) == 33
    assert len([r for r in service_env.records if r["variant"] == "empty_candidate_contrast"]) == 1
    assert service_env.revocation_control is not None and service_env.revocation_control["status"] == "PASS"

    stats = get_provider_dispatch_stats()
    assert stats["offline_only_env"] is True
    assert stats["live_network_calls"] == 0
    assert stats["recorded_replays"] >= 28
