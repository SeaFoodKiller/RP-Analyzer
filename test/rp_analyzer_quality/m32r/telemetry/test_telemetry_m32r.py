"""Offline tests for M3.2-R Phoenix projection redaction, paged readback, fault isolation, and walkthrough."""

from copy import deepcopy
from html import unescape
import json
import os
from pathlib import Path
import re
from time import time_ns
from unittest.mock import patch
from urllib.parse import parse_qs, unquote, urlsplit

import pytest

from rp_analyzer_agent.service import trace
from rp_analyzer_quality.m31.telemetry.publish import MissingObservation, canonical, digest

from .project import (
    DIMENSIONS,
    M32R_ARMS,
    STEPS,
    assert_redacted_payload,
    build_study_projection,
    report_hash,
)
from .publish import ANNOTATION_IDENTIFIER, M32RPhoenix, deliver, run_fault_matrix
from .walkthrough import DEFAULT_PHOENIX_HOST, write_walkthrough


def _make_meter(request_tag: str, *, calls: int = 1, revision: str = "gemini-2.5-flash") -> dict:
    now = time_ns()
    return dict(
        model_revision=revision,
        outcome="OK",
        reason="",
        calls=calls,
        start_ns=now,
        end_ns=now + 5_000_000,
        input_tokens=120,
        output_tokens=45,
        thinking_tokens=0,
        total_tokens=165,
        template_digest=digest(["tmpl", request_tag]),
        request_digest=digest(["req", request_tag]),
        cost_status="unknown",
        # Deliberately include unreviewed/private fields to verify provider_attributes strips them.
        prompt="private-raw-prompt-do-not-export",
        raw_response="private-raw-response-do-not-export",
        reasoning="secret-cot-reasoning-do-not-export",
    )


def _make_sealed_trial(
    base_dir: Path,
    *,
    arm: str,
    rep: int = 1,
    example: str = "ex-01",
    stopped: bool = False,
    provider_meter: dict | None = None,
    frozen_facts_digest: str | None = None,
) -> tuple[dict, dict]:
    spool = base_dir / f"{example}-{arm}-{rep}"
    spool.mkdir(mode=0o700, parents=True, exist_ok=True)
    with patch.dict(os.environ, {"RPA_TRACE_DIR": str(spool)}):
        attrs = dict(
            investigation=f"private-inv-{example}-{arm}-{rep}",
            revision=1,
            execution=f"private-exec-{example}-{arm}-{rep}",
            mode="replay_service",
        )
        if stopped:
            with trace.span("investigation.execute", **attrs, model_mode="off"):
                trace.annotate(decision="STOP", reason="ACCESS_REVOKED")
            report = None
        else:
            report = dict(
                report_id=f"private-report-{example}-{arm}-{rep}",
                revision=1,
                investigation_id=attrs["investigation"],
                facts=[
                    dict(
                        claim_id="observation:1",
                        kind="actual",
                        summary="G1 | actual | PENDING |  | 09:00",
                        evidence_refs=["item:10:page:2:log:21:cp:0-10", "rule:GU-01:1.0.0:" + "a" * 64],
                    )
                ],
            )
            with trace.span("investigation.execute", **attrs, model_mode="off"):
                with trace.span("read_pages", pages=2, count=21, coverage="complete"):
                    pass
                with trace.span("select_context", coverage="complete", visible=21, total=21, clipped=0,
                                snapshot=f"private-snap-{example}"):
                    pass
                with trace.span("resolve_domain", decision="ACCEPT", reason="SELECTED", rules=["GU-01"]):
                    pass
                with trace.span("verify_claim", decision="ACCEPT", reason="SAME_REQUEST",
                                subject="private-G1", evidence=["private-raw-log-line"]):
                    trace.annotate(role="actual", rule="GU-01")
                with trace.span("publish", report_version=report["report_id"], state="published", count=1):
                    pass
            with trace.span("authorized_readback", **attrs):
                trace.annotate(decision="ACCEPT", report_version=report["report_id"], projection=report)
        events = trace.events(spool)
        execution = events[0]["attrs"]["execution"]
        end_ns = events[-1]["end_ns"]

    identity = dict(
        example=example,
        arm=arm,
        rep=rep,
        execution=execution,
        report_version=None if stopped else report["report_id"],
    )
    trial = dict(
        identity,
        mode="replay_service",
        model_mode="recorded" if provider_meter is not None else "off",
        trace_dir=str(spool),
        published=report,
        readback=report,
        context_version="m32r-ctx-v1",
        attempt_kind="first",
    )
    if stopped:
        trial["terminal_status"] = "STOPPED"
    if provider_meter is not None:
        trial["provider_meter"] = provider_meter
    if frozen_facts_digest is not None:
        trial["frozen_facts_digest"] = frozen_facts_digest

    if stopped:
        score = dict(
            identity,
            grader_sha256=digest("m32r-grader-v1"),
            projection_sha256=None,
            strict=0,
            critical=0,
            dimensions=dict.fromkeys(DIMENSIONS),
            reasons=dict.fromkeys(DIMENSIONS, "NO_REPORT"),
            start_ns=end_ns,
            end_ns=end_ns,
            steps=[],
        )
    else:
        t0 = end_ns + 1_000
        steps = [dict(name=name, start_ns=t0 + i * 1000, end_ns=t0 + (i + 1) * 1000) for i, name in enumerate(STEPS)]
        strict = 0 if arm == "R-A" else 1
        dims = dict.fromkeys(DIMENSIONS, 1)
        dims["gaps"] = None
        if strict == 0:
            dims["scope"] = 0
        reasons = {
            k: ("NOT_APPLICABLE" if v is None else "SUPPORTED" if v == 1 else DIMENSIONS[k])
            for k, v in dims.items()
        }
        score = dict(
            identity,
            grader_sha256=digest("m32r-grader-v1"),
            projection_sha256=report_hash(report),
            strict=strict,
            critical=int(strict == 0),
            dimensions=dims,
            reasons=reasons,
            start_ns=steps[0]["start_ns"],
            end_ns=steps[-1]["end_ns"],
            steps=steps,
        )
    return trial, score


class FakePaginatedPhoenix(M32RPhoenix):
    """Faithful in-memory Phoenix 23.0.0 mock supporting cursor pagination and fault toggles."""

    page_size = 1
    store: dict = {}
    fault_mode: str | None = None

    def __init__(self, key: Path, directory: Path, mode: str):
        super().__init__(key, directory, mode)
        self._db = type(self).store

    def _paginate(self, items: list, query: dict) -> dict:
        limit = int(query.get("limit", [self.page_size])[0])
        offset = int(query.get("cursor", ["0"])[0])
        chunk = items[offset : offset + limit]
        next_cursor = str(offset + limit) if offset + limit < len(items) else None
        if self.fault_mode == "truncated_page" and next_cursor is not None:
            chunk = []
        return {"data": deepcopy(chunk), "next_cursor": next_cursor}

    def request(self, path: str, body: dict | None = None):
        parsed = urlsplit("/" + path)
        route = parsed.path.lstrip("/")
        query = parse_qs(parsed.query)
        db = self._db
        db.setdefault("seq", 0)
        db.setdefault("datasets", {})
        db.setdefault("examples", {})
        db.setdefault("experiments", {})
        db.setdefault("projects", {})
        db.setdefault("spans", {})
        db.setdefault("runs", {})
        db.setdefault("evals", {})
        db.setdefault("annotations", {})

        def next_id(prefix: str) -> str:
            db["seq"] += 1
            return f"{prefix}_{db['seq']}"

        if body is None:
            if route == "user":
                return {"data": {"role": "SYSTEM"}}
            if route == "datasets":
                name_filter = query.get("name", [None])[0]
                rows = [d for d in db["datasets"].values() if name_filter is None or d["name"] == name_filter]
                return self._paginate(rows, query)
            if re.fullmatch(r"datasets/[^/]+/examples", route):
                ds_id = route.split("/")[1]
                return {"data": {"version_id": f"ver_{ds_id}", "examples": deepcopy(db["examples"][ds_id])}}
            if re.fullmatch(r"datasets/[^/]+/experiments", route):
                ds_id = route.split("/")[1]
                exps = []
                for exp in db["experiments"].values():
                    if exp["dataset_id"] != ds_id:
                        continue
                    runs = db["runs"].get(exp["id"], [])
                    failed = sum(bool(r["error"]) for r in runs)
                    entry = dict(
                        exp,
                        failed_run_count=failed,
                        successful_run_count=len(runs) - failed,
                        missing_run_count=len(db["examples"][ds_id]) - len(runs),
                    )
                    exps.append(entry)
                return self._paginate(exps, query)
            if re.fullmatch(r"projects/[^/]+", route):
                proj_name = unquote(route.split("/")[1])
                return {"data": deepcopy(db["projects"][proj_name])}
            if re.fullmatch(r"projects/[^/]+/spans", route):
                proj_name = unquote(route.split("/")[1])
                return self._paginate(db["spans"].get(proj_name, []), query)
            if re.fullmatch(r"projects/[^/]+/span_annotations", route):
                proj_name = unquote(route.split("/")[1])
                wanted = set(query.get("span_ids", []))
                notes = [n for n in db["annotations"].get(proj_name, []) if not wanted or n["span_id"] in wanted]
                return self._paginate(notes, query)
            if re.fullmatch(r"experiments/[^/]+/runs", route):
                exp_id = route.split("/")[1]
                return self._paginate(db["runs"].get(exp_id, []), query)
            if re.fullmatch(r"experiments/[^/]+/json", route):
                exp_id = route.split("/")[1]
                exp = db["experiments"][exp_id]
                ex_by_id = {e["id"]: e for e in db["examples"][exp["dataset_id"]]}
                exported = []
                for run in db["runs"].get(exp_id, []):
                    evals = deepcopy(db["evals"].get(run["id"], []))
                    if self.fault_mode == "tampered_score" and evals:
                        evals[0]["score"] = -1
                    exported.append(
                        dict(
                            example_id=run["dataset_example_id"],
                            input=ex_by_id[run["dataset_example_id"]]["input"],
                            reference_output=None,
                            output=deepcopy(run["output"]),
                            error=run["error"],
                            trace_id=run["trace_id"],
                            start_time=run["start_time"],
                            end_time=run["end_time"],
                            repetition_number=run["repetition_number"],
                            annotations=evals,
                        )
                    )
                return exported
            raise RuntimeError(f"Unhandled fake GET {route}")

        # POST routes
        if route == "datasets/upload":
            ds_id = next_id("ds")
            ds = dict(id=ds_id, name=body["name"], metadata={}, example_count=len(body["inputs"]))
            db["datasets"][ds_id] = ds
            db["examples"][ds_id] = [
                dict(id=next_id("ex"), input=inp, output={}, metadata={}, source=None) for inp in body["inputs"]
            ]
            return {"data": deepcopy(ds)}
        if re.fullmatch(r"datasets/[^/]+/experiments", route):
            ds_id = route.split("/")[1]
            exp_id = next_id("exp")
            proj_name = f"proj-{exp_id}"
            proj_id = next_id("proj")
            db["projects"][proj_name] = dict(id=proj_id, name=proj_name)
            db["experiments"][exp_id] = dict(
                id=exp_id,
                name=body["name"],
                dataset_id=ds_id,
                dataset_version_id=body["version_id"],
                repetitions=body["repetitions"],
                description="",
                metadata=deepcopy(body["metadata"]),
                project_name=proj_name,
            )
            return {"data": deepcopy(db["experiments"][exp_id])}
        if re.fullmatch(r"projects/[^/]+/spans", route):
            proj_name = unquote(route.split("/")[1])
            bucket = db["spans"].setdefault(proj_name, [])
            for item in body["data"]:
                bucket.append(dict(item, id=next_id("node")))
            n = len(body["data"])
            return {"total_received": n, "total_queued": n}
        if re.fullmatch(r"experiments/[^/]+/runs", route):
            exp_id = route.split("/")[1]
            run_id = next_id("run")
            row = dict(body, id=run_id, experiment_id=exp_id)
            db["runs"].setdefault(exp_id, []).append(row)
            if self.fault_mode == "drop_run_ack":
                raise TimeoutError("simulated lost acknowledgement after run write")
            return {"data": {"id": run_id}}
        if route == "experiment_evaluations":
            eval_id = next_id("eval")
            record = dict(
                id=eval_id,
                name=body["name"],
                annotator_kind=body["annotator_kind"],
                trace_id=body["trace_id"],
                start_time=body["start_time"],
                end_time=body["end_time"],
                score=body["result"]["score"],
                label=body["result"]["label"],
                explanation=body["result"]["explanation"],
                error=None,
                metadata={},
            )
            db["evals"].setdefault(body["experiment_run_id"], []).append(record)
            return {"data": {"id": eval_id}}
        if route == "span_annotations":
            span_to_proj = {
                s["context"]["span_id"]: proj
                for proj, spans in db["spans"].items()
                for s in spans
            }
            for item in body["data"]:
                proj = span_to_proj[item["span_id"]]
                note = dict(
                    id=next_id("note"),
                    span_id=item["span_id"],
                    name=item["name"],
                    identifier=item["identifier"],
                    annotator_kind=item["annotator_kind"],
                    result=deepcopy(item["result"]),
                    metadata={},
                )
                db["annotations"].setdefault(proj, []).append(note)
            return {"data": []}
        raise RuntimeError(f"Unhandled fake POST {route}")


# ---------------------------------------------------------------------------
# Unit tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"raw_text": "09:00 Give-Up G1"},
        {"nested": {"prompt": "analyze this"}},
        {"nested": {"reasoning": "step-by-step thought"}},
        {"nested": {"hidden_reference": "gold"}},
        {"nested": {"api_key": "value"}},
        {"nested": {"http.url": "http://127.0.0.1:18081/api/v1"}},
        {"span": {"events": [{"name": "exception"}]}},
        {"note": "Authorization: Bearer abcdef1234567890"},
        {"note": "key=AIzaSyB12345678901234567890123456"},
        {"note": "PGPASSWORD=supersecret"},
        {"note": "x" * 300},
    ],
)
def test_redaction_gate_blocks_raw_text_secrets_private_refs_and_reasoning(bad_payload):
    with pytest.raises(ValueError):
        assert_redacted_payload(bad_payload)


def test_projection_covers_all_seven_arms_without_double_counting_shared_calls(tmp_path):
    meter_b = _make_meter("ex-01-B-1", calls=1)
    meter_c = _make_meter("ex-01-C-1", calls=1)
    meter_e = _make_meter("ex-01-E-1", calls=1)
    frozen_digest = digest(["frozen-d-facts", "ex-01"])

    trials, scores = [], []
    configs = [
        ("R-A", None, None),
        ("R-S", None, None),
        ("R-B", meter_b, None),
        ("R-C", meter_c, None),
        ("R-D0", meter_b, None),
        ("R-D", meter_c, None),
        ("R-E", meter_e, frozen_digest),
    ]
    for arm, meter, fdigest in configs:
        t, s = _make_sealed_trial(tmp_path, arm=arm, rep=1, example="ex-01",
                                  provider_meter=meter, frozen_facts_digest=fdigest)
        trials.append(t)
        scores.append(s)

    plan = build_study_projection(trials, scores, "development", "a" * 40, "b" * 64)
    serialized = canonical(plan).decode("utf-8")
    for forbidden in ("private-", "secret-cot", "do-not-export"):
        assert forbidden not in serialized

    by_arm = {r["arm"]: r for r in plan["rows"]}
    assert set(by_arm) == set(M32R_ARMS)
    assert by_arm["R-B"]["output"]["physical_calls"] == 1
    assert by_arm["R-C"]["output"]["physical_calls"] == 1
    assert by_arm["R-E"]["output"]["physical_calls"] == 1
    assert by_arm["R-D0"]["output"]["physical_calls"] == 0
    assert by_arm["R-D0"]["output"]["shared_response"] is True
    assert by_arm["R-D0"]["output"]["provider_trace"] == by_arm["R-B"]["output"]["provider_trace"]
    assert by_arm["R-D"]["output"]["physical_calls"] == 0
    assert by_arm["R-D"]["output"]["shared_response"] is True
    assert by_arm["R-D"]["output"]["provider_trace"] == by_arm["R-C"]["output"]["provider_trace"]
    assert by_arm["R-A"]["output"]["physical_calls"] == 0
    assert by_arm["R-S"]["output"]["physical_calls"] == 0

    total_calls = sum(r["output"]["physical_calls"] for r in plan["rows"])
    assert total_calls == 3
    llm_spans = [s["name"] for r in plan["rows"] for s in r["spans"] if s["span_kind"] == "LLM"]
    assert sorted(llm_spans) == ["model.explain", "model.propose", "model.propose"]


def test_stopped_no_report_trial_scores_zero_and_stays_in_denominator(tmp_path):
    t_ok, s_ok = _make_sealed_trial(tmp_path, arm="R-S", example="ex-ok")
    t_stop, s_stop = _make_sealed_trial(tmp_path, arm="R-S", example="ex-stop", stopped=True)

    plan = build_study_projection([t_ok, t_stop], [s_ok, s_stop], "probe", "a" * 40, "b" * 64)
    assert len(plan["rows"]) == 2
    stopped_row = next(r for r in plan["rows"] if "terminal_status" in r["output"])
    assert stopped_row["output"]["terminal_status"] == "STOPPED"
    assert stopped_row["output"]["stop"] == "ACCESS_REVOKED"
    assert "report" not in stopped_row["output"]
    assert stopped_row["results"]["strict"]["score"] == 0
    assert all(stopped_row["results"][d]["score"] is None for d in DIMENSIONS)
    assert all(stopped_row["results"][d]["label"] == "NO_REPORT" for d in DIMENSIONS)

    bad_score = deepcopy(s_stop) | {"strict": 1}
    with pytest.raises(ValueError, match="strict=0"):
        build_study_projection([t_stop], [bad_score], "probe", "a" * 40, "b" * 64)


def test_paged_readback_publish_verify_idempotency_and_fault_recovery(tmp_path):
    meter_b = _make_meter("ex-pg-B-1", calls=1)
    meter_c = _make_meter("ex-pg-C-1", calls=1)
    trials, scores = [], []
    for arm, meter in (("R-S", None), ("R-B", meter_b), ("R-C", meter_c), ("R-D", meter_c)):
        t, s = _make_sealed_trial(tmp_path / "traces", arm=arm, rep=1, example="ex-pg", provider_meter=meter)
        trials.append(t)
        scores.append(s)
    plan = build_study_projection(trials, scores, "probe", "c" * 40, "d" * 64)

    key = tmp_path / "evaluator.key"
    key.write_text("m32r-test-key-0001", encoding="utf-8")
    key.chmod(0o600)

    # 1. Off mode performs 0 reads and 0 writes.
    off = deliver(plan, None, None, "off")
    assert off["status"] == "off" and off["reads"] == 0 and off["writes"] == 0 and off["model_calls"] == 2

    # 2. Lost acknowledgement on run POST forces GET-only verify before repair publish.
    class RunDropPhoenix(FakePaginatedPhoenix):
        store = {}
        fault_mode = "drop_run_ack"

    receipts = tmp_path / "receipts"
    with pytest.raises(TimeoutError):
        deliver(plan, receipts, key, "publish", RunDropPhoenix)

    class CleanPhoenix(FakePaginatedPhoenix):
        store = RunDropPhoenix.store
        fault_mode = None

    with pytest.raises(ValueError, match="verify first"):
        deliver(plan, receipts, key, "publish", CleanPhoenix)
    with pytest.raises(MissingObservation):
        deliver(plan, receipts, key, "verify", CleanPhoenix)

    repaired = deliver(plan, receipts, key, "publish", CleanPhoenix)
    assert repaired["status"] == "verified"
    assert repaired["continuations"] > 0
    assert repaired["run_scores"] == 4 * 6
    assert repaired["span_annotations"] == 4 * 6

    # 3. Idempotent re-run writes 0 and traverses multiple pages on readback.
    repeat = deliver(plan, receipts, key, "publish", CleanPhoenix)
    assert repeat["status"] == "verified" and repeat["writes"] == 0 and repeat["continuations"] > 0

    verify_only = deliver(plan, receipts, key, "verify", CleanPhoenix)
    assert verify_only["status"] == "verified" and verify_only["writes"] == 0 and verify_only["continuations"] > 0

    # 4. Truncated intermediate page and tampered CODE score are both rejected.
    class TruncatedPhoenix(FakePaginatedPhoenix):
        store = RunDropPhoenix.store
        fault_mode = "truncated_page"

    with pytest.raises(ValueError, match="truncated page"):
        deliver(plan, receipts, key, "verify", TruncatedPhoenix)

    class TamperedPhoenix(FakePaginatedPhoenix):
        store = RunDropPhoenix.store
        fault_mode = "tampered_score"

    with pytest.raises(ValueError, match="CODE score mismatch"):
        deliver(plan, receipts, key, "verify", TamperedPhoenix)


def test_fault_isolation_matrix_preserves_business_results(tmp_path):
    t, s = _make_sealed_trial(tmp_path / "traces", arm="R-S", example="ex-fault")
    plan = build_study_projection([t], [s], "control", "e" * 40, "f" * 64)
    key = tmp_path / "evaluator.key"
    key.write_text("m32r-test-key-0002", encoding="utf-8")
    key.chmod(0o600)

    class LocalFake(FakePaginatedPhoenix):
        store = {}
        fault_mode = None

    business_snapshot = dict(reports=[t["readback"]], scores=[s])
    verdict = run_fault_matrix(plan, business_snapshot, tmp_path / "faults", key, normal_client_type=LocalFake)

    assert set(verdict["modes"]) == {"off", "normal", "unreachable", "timeout"}
    digests = {m["business_sha256"] for m in verdict["modes"].values()}
    assert digests == {verdict["business_sha256"]}
    assert verdict["modes"]["off"]["writes"] == 0 and verdict["modes"]["off"]["reads"] == 0
    assert verdict["modes"]["normal"]["status"] == "verified"
    assert verdict["modes"]["unreachable"]["writes"] == 0 and verdict["modes"]["unreachable"]["reads"] == 1
    assert verdict["modes"]["timeout"]["writes"] == 0 and verdict["modes"]["timeout"]["reads"] == 1


def test_walkthrough_html_and_guide_include_all_five_m32r_comparison_pairs(tmp_path):
    meter_b = _make_meter("ex-walk-B-1", calls=1)
    meter_c = _make_meter("ex-walk-C-1", calls=1)
    meter_e = _make_meter("ex-walk-E-1", calls=1)
    frozen_digest = digest(["frozen-d-walk", "ex-walk"])

    trials, scores = [], []
    for arm, meter, fdigest in (
        ("R-A", None, None),
        ("R-S", None, None),
        ("R-B", meter_b, None),
        ("R-C", meter_c, None),
        ("R-D0", meter_b, None),
        ("R-D", meter_c, None),
        ("R-E", meter_e, frozen_digest),
    ):
        t, s = _make_sealed_trial(tmp_path / "traces", arm=arm, rep=1, example="ex-walk",
                                  provider_meter=meter, frozen_facts_digest=fdigest)
        trials.append(t)
        scores.append(s)

    plan = build_study_projection(trials, scores, "confirmation", "a" * 40, "b" * 64)
    key = tmp_path / "evaluator.key"
    key.write_text("m32r-test-key-0003", encoding="utf-8")
    key.chmod(0o600)

    class WalkFake(FakePaginatedPhoenix):
        store = {}
        fault_mode = None

    receipts = tmp_path / "receipts"
    deliver(plan, receipts, key, "publish", WalkFake)
    index = json.loads((receipts / "index.json").read_bytes())

    out_dir = tmp_path / "proof_phoenix"
    result = write_walkthrough([index], out_dir, host=DEFAULT_PHOENIX_HOST)
    html = Path(result["html"]).read_text(encoding="utf-8")
    guide = Path(result["guide"]).read_text(encoding="utf-8")

    # Map experiment IDs back to (arm, rep) to confirm all 5 required side-by-side pairs exist.
    exp_to_arm = {r["experiment"]: f"{r['arm']}-{r['rep']}" for r in index["runs"]}
    compare_pairs = []
    for href in re.findall(r'href="([^"]+)"', html):
        url = unescape(href)
        if "/compare?" in url:
            assert url.startswith(DEFAULT_PHOENIX_HOST + "/datasets/")
            qs = parse_qs(urlsplit(url).query)
            pair = [exp_to_arm[eid] for eid in qs["experimentId"]]
            compare_pairs.append(pair)

    for required_pair in (
        ["R-B-1", "R-C-1"],
        ["R-C-1", "R-D-1"],
        ["R-D0-1", "R-D-1"],
        ["R-S-1", "R-D-1"],
        ["R-D-1", "R-E-1"],
    ):
        assert required_pair in compare_pairs, f"missing comparison pair {required_pair}"

    for token in ("16331", "R-B", "R-C", "R-D0", "R-D", "R-S", "R-E", "可见决策依据", "私有推理"):
        assert token in guide
    for forbidden in ("private-", "secret-cot", "do-not-export"):
        assert forbidden not in html and forbidden not in guide
