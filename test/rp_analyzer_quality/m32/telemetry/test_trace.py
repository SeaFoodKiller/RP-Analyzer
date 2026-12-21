"""Telemetry failures must not change service control flow."""

from contextlib import contextmanager
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from rp_analyzer_agent.service import trace
from .controls import fixtures
from .project import digest, study


@contextmanager
def private_spool(path: Path):
    path.chmod(0o700)
    with patch.dict("os.environ", RPA_TRACE_DIR=str(path)):
        yield


def test_private_payloads_never_reach_the_spool(tmp_path):
    with private_spool(tmp_path):
        with trace.span("investigation.execute", investigation="private", revision=1):
            with pytest.raises(RuntimeError, match="private"):
                with trace.span("read_pages", subject="private", reason="PRIVATE", http="private"):
                    trace.annotate(coverage="denied", visible=0, total=None)
                    raise RuntimeError("private")
    root, page = trace.events(tmp_path)
    assert page["parent_id"] == root["span_id"]
    assert page["attrs"]["outcome"] == "interrupted" and page["attrs"]["coverage"] == "denied"
    assert "total" not in page["attrs"] and page["attrs"]["visible"] == 0
    assert "private" not in json.dumps([root, page]).lower()


def test_killed_execution_preserves_start_only_and_links_takeover(tmp_path):
    with private_spool(tmp_path):
        with trace.span("investigation.execute", investigation="job", execution="one", revision=1) as first:
            pass
        path = tmp_path / (first + ".ndjson")
        path.write_bytes(path.read_bytes().splitlines(keepends=True)[0])
        with trace.span("investigation.execute", investigation="job", execution="two", revision=1,
                        previous_execution="one"):
            pass
    old, new = trace.events(tmp_path)
    assert old["end_ns"] is None and old["attrs"]["outcome"] == "missing_end"
    assert old["trace_id"] != new["trace_id"]
    assert old["attrs"]["investigation"] == new["attrs"]["investigation"]
    assert old["attrs"]["execution"] == new["attrs"]["previous_execution"]


def test_missing_and_failed_observer_cannot_swallow_the_application_error(tmp_path):
    with private_spool(tmp_path), patch.object(trace.Window, "append", side_effect=OSError):
        with pytest.raises(ValueError, match="business"):
            with trace.span("resolve_attempt"):
                raise ValueError("business")
    with patch.dict("os.environ", RPA_TRACE_DIR=""):
        with trace.span("resolve_attempt") as inactive:
            assert inactive is None


def test_projection_and_wiring_validated_before_export(tmp_path):
    trials, scores = fixtures(tmp_path)
    args = (trials, scores, "probe", digest(1)[:40], digest(2))
    plan = study(*args)
    assert len(plan["examples"]) == 2 and len(plan["rows"]) == 4
    assert all(r["results"]["gaps"]["score"] is None for r in plan["rows"])
    scores[0]["report_version"] = "unrelated"
    with pytest.raises(ValueError, match="score binding"):
        study(*args)
