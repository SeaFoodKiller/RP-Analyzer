"""Offline nearest-counterexample checks for supplementary projections."""

from hashlib import sha256
import json

import pytest

from ..telemetry.controls import fixtures
from .project import (
    BASE, GRADER, copy_archived, joined_trials, prepare, provider_attributes,
    provider_run, stage_results,
)


def meter():
    return dict(model_revision="gemini-3.8-flash", outcome="OK", reason="", start_ns=20, end_ns=40,
                template_digest="e" * 64, request_digest="d" * 64, calls=1, total_tokens=10,
                input_tokens=8, output_tokens=2, unreviewed="private")


def test_provider_never_forwards_unknown_fields_or_automatic_text():
    assert "private" not in json.dumps(provider_attributes(meter()))
    for invalid in (dict(calls=2), dict(end_ns=10), dict(thinking_tokens=True),
                    dict(request_digest="private"), dict(reason="private"), dict(model_revision="private")):
        with pytest.raises(ValueError):
            provider_attributes(meter() | invalid)


def test_shared_response_has_one_real_provider_span(tmp_path):
    source = tmp_path / "C0/2"
    source.mkdir(parents=True)
    data = json.dumps(dict(arm="C0", rep=2, meter=meter(), raw="private")).encode()
    (source / "x.json").write_bytes(data)
    trial = dict(example="x", proposal_sha256=sha256(data).hexdigest(), execution="a" * 32)
    rows = []
    for arm in ("C0", "Cblind"):
        row = dict(output={}, spans=[], example="b" * 64, rep=2)
        provider_run(row, trial | dict(arm=arm), tmp_path, "supplement")
        rows.append(row)
    first, blind = rows
    assert len(first["spans"]) == 1 and not blind["spans"]
    assert first["output"]["provider_trace"] == blind["output"]["provider_trace"]
    assert blind["output"]["physical_calls"] == 0
    assert "private" not in json.dumps(rows)
    with pytest.raises(ValueError, match="wrong model receipt"):
        provider_run(blind, trial | dict(arm="Cblind", proposal_sha256="changed"), tmp_path, "supplement")


def test_archive_rekeys_trace_tree_without_changing_original_timestamps(tmp_path):
    trials, scores = fixtures(tmp_path)
    row = prepare(trials[0], scores[0])
    original = json.loads(json.dumps(row))
    for n, span in enumerate(original["spans"]):
        span["node"] = str(n)
    original.update(project="p", run="r", experiment="e")
    copy_archived(row, original, BASE)
    assert row["readback"] != original["readback"]
    assert row["workers"] != original["workers"]
    assert row["evaluation"] in row["spans"]
    root, child = row["spans"][:2]
    assert child["parent_id"] == root["context"]["span_id"]
    assert child["attributes"]["source_span"] == original["spans"][1]["context"]["span_id"]
    assert child["start_time"] == original["spans"][1]["start_time"]


def test_reject_swapped_repetition_and_invalid_stage_value():
    identity = dict(example="x", arm="C0", rep=2, execution="y", report_version="z")
    score = dict(identity, projection_sha256="a" * 64, grader_sha256=GRADER)
    assert len(joined_trials([identity], [score], [score])) == 1
    with pytest.raises(ValueError, match="stage assignment"):
        joined_trials([identity], [score], [score | dict(rep=1)])
    with pytest.raises(ValueError, match="stage counts"):
        stage_results(dict(evaluation=dict(attributes={})), dict(raw=dict(
            count="private", tp=0, fp=0, fn=0, supported=0, critical=0, f1=0)))


def test_offline_preview_counts_only_owned_model_calls(tmp_path):
    from .parallel import deliver

    plan = dict(examples=["x"], rows=[
        dict(spans=[{}], output={"physical_calls": 1}),
        dict(spans=[{}], output={"physical_calls": 0}),
    ])
    offline = deliver(plan, tmp_path, "confirmation", "off")
    assert offline["model_calls"] == 1
    assert offline["writes"] == offline["reads"] == 0
    assert not list(tmp_path.iterdir())


def test_interrupted_publication_requires_readback_before_any_new_dispatch(tmp_path):
    from .parallel import append, deliver, digest

    plan = dict(examples=["x"], rows=[])
    folder = tmp_path / "phoenix/confirmation"
    folder.mkdir(mode=0o700, parents=True)
    (folder / "batch").write_text(digest(plan))
    append(folder / "outcomes.ndjson", dict(mode="publish", status="started"))
    with pytest.raises(ValueError, match="verify before repair"):
        deliver(plan, tmp_path, "confirmation", "publish")
    with pytest.raises(ValueError, match="study drift"):
        deliver(dict(plan, examples=["y"]), tmp_path, "confirmation", "publish")


def test_stopped_before_replay_links_only_to_a_different_execution_of_the_same_receipt(tmp_path):
    from rp_analyzer_agent.service import trace
    from ..telemetry.test_trace import private_spool
    from ..telemetry.project import DIMENSIONS
    from .faults import failed_run

    with private_spool(tmp_path):
        with trace.span("investigation.execute", investigation="test", revision=1,
                        mode="replay_service", model_mode="off") as execution:
            trace.annotate(decision="STOP", reason="UPSTREAM_ERROR")
    event, = trace.events(tmp_path)
    identity = dict(arm="Cblind", rep=3, example="case", execution=execution, report_version=None)
    trial = dict(identity, mode="replay_service", model_mode="recorded", proposal_applied=False,
                 trace_dir=str(tmp_path), terminal_status="FAILED",
                 published=None, readback=None, reason="UPSTREAM_ERROR", proposal_sha256="b" * 64)
    score = dict(identity, grader_sha256=GRADER, projection_sha256=None, strict=0, critical=0,
                 dimensions=dict.fromkeys(DIMENSIONS), reasons=dict.fromkeys(DIMENSIONS, "NO_REPORT"),
                 start_ns=event["end_ns"], end_ns=event["end_ns"], steps=[])
    recovery = dict(trial, execution="d" * 32, readback={"report_id": "separate"})
    result = failed_run(trial, score, recovery, BASE)
    assert result["readback"] == event["span_id"]
    assert result["output"]["physical_calls"] == result["results"]["strict"]["score"] == 0
    assert "report" not in result["output"]
    assert result["results"]["scope"]["score"] is None
    assert [s["name"] for s in result["spans"]] == ["investigation.execute", "evaluation.score"]
    with pytest.raises(ValueError, match="different recovery input"):
        failed_run(trial, score, recovery | dict(proposal_sha256="f" * 64), BASE)


def test_each_example_opens_both_comparison_runs_and_includes_both_rule_controls():
    from html import unescape
    import re
    from urllib.parse import parse_qs, urlsplit
    from .project import STRATEGIES
    from .walk import contrasts

    rows = [dict(arm=arm, rep=rep, experiment=f"{arm}-{rep}", dataset_example="example")
            for arm, repeats in STRATEGIES.items() for rep in range(1, repeats + 1)]
    body = contrasts(dict(dataset="dataset"), rows)
    query = [parse_qs(urlsplit(unescape(link)).query) for link in re.findall(r'href="([^"]+)"', body)]
    assert len(query) == 19
    assert all(q["selectedExampleId"] == ["example"] and len(q["experimentId"]) == 2 for q in query)
    pairs = [q["experimentId"] for q in query]
    assert ["B-1", "Drop-1"] in pairs and ["B-1", "Swap-1"] in pairs
    assert all([f"Cblind-{i}", f"C-{i}"] in pairs for i in (1, 2, 3))
