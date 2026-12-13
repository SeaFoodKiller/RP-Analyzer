"""No collector or worker. Challenge the saved observation and registration boundaries."""

from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from .experiments.m22.comparison import CONTROL, check_decision, timestamp
from .experiments.m22.readback import check_run, inspect_span
from .experiments.m22.trace import compare_controls, deliver, marker, recorded_trial

PRIVATE = "M22-PRIVATE-SENTINEL"


class RecoveryObservation(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        (self.folder / CONTROL).mkdir()
        self.events = [
            [dict(event="admitted"), dict(event="saved", operation="logs", page=1, seq=16,
                                           outcome="ok", returned=20, total=21), dict(event="killed")],
            [dict(event="admitted"), dict(event="authorized"), dict(event="restored", hit=True, remaining=7),
             dict(event="cached", operation="logs", page=1, seq=16),
             dict(event="saved", operation="logs", page=2, seq=19, outcome="ok", returned=1, total=21),
             dict(event="verified", outcome="complete"), dict(event="committed"), dict(event="finished")],
        ]
        self.result = dict(key=CONTROL, job=PRIVATE, revision=1, executions=["a" * 32, "b" * 32],
                           grade=1, grade_ns=100_000, stop="complete", facts=["attempt_failed", "status_mismatch", PRIVATE],
                           business=9, identity=11, attempts=20, commits=1, digest="e" * 64,
                           reads=3, known=20, failed=0, unknown=0, remaining=4)

    def trial(self, **changes):
        for i, execution in enumerate(self.result["executions"]):
            stem = self.folder / CONTROL / execution
            record = dict(job=PRIVATE, revision=1, execution=execution, path=PRIVATE, target=90123456, error=PRIVATE)
            stem.with_suffix(".jsonl").write_text(json.dumps(record | dict(seq=i, status=200)))
            stem.with_suffix(".events.jsonl").write_text("\n".join(
                json.dumps(record | dict(time_ns=(20*i + j + 1)*1000) | event)
                for j, event in enumerate(self.events[i])))
        return recorded_trial(self.folder, CONTROL, self.result | changes, {"example": "c" * 12}, resumed=True)

    def test_two_recordings_share_one_private_link_and_keep_crash_markers_instant(self):
        trial = self.trial()
        check_decision(trial)
        first, last = trial.traces
        self.assertEqual(first.fields["session.id"], last.fields["session.id"])
        self.assertEqual(last.fields["previous_execution"], first.fields["execution"])
        self.assertNotIn("facts", first.fields)
        self.assertTrue(all(e.end_ns == e.start_ns for t in trial.traces for e in t.children))
        for sensitive in (PRIVATE, "90123456", "a" * 32):
            self.assertNotIn(sensitive, json.dumps(asdict(trial)))
        self.events[1][3]["seq"] = 15
        with self.assertRaises(ValueError):
            check_decision(self.trial())

    def test_a_timeout_cannot_retain_stale_counts_or_confirm_a_mismatch(self):
        self.events[1][4]["outcome"] = "timeout"
        with self.assertRaises(ValueError):
            self.trial(stop="timeout")
        trial = self.trial(stop="timeout", facts=["attempt_failed"])
        self.assertFalse({"returned", "total"} & trial.traces[-1].children[4].fields.keys())
        with self.assertRaises(ValueError):
            check_decision(trial)

    def test_missing_grade_revoked_access_and_cross_revision_block_before_upload(self):
        for changes in (dict(grade=None), dict(stop="denied"), dict(revision=2)):
            with self.assertRaises(ValueError):
                self.trial(**changes)
        self.events[1][1]["outcome"] = "denied"
        with self.assertRaises(ValueError):
            self.trial()

    def test_mode_comparison_detects_changed_reads_costs_semantics_or_grade(self):
        normal = self.trial()
        compare_controls(normal, self.trial())
        for changes in (dict(attempts=19), dict(digest="d" * 64), dict(grade=0)):
            with self.assertRaises(ValueError):
                compare_controls(normal, self.trial(**changes))
        changed = self.trial()
        changed.requests.reverse()
        with self.assertRaises(ValueError):
            compare_controls(normal, changed)
        with patch(__package__ + ".experiments.m22.trace.encode") as encode:
            self.assertEqual(deliver(None, "", "off")["export"], "off")
            encode.assert_not_called()

    def test_failed_export_never_retries_or_surfaces_exception_text(self):
        window = self.trial().traces[0]
        telemetry = Mock()
        telemetry.post_local.side_effect = TimeoutError(PRIVATE)
        with patch.dict("sys.modules", {__package__ + ".experiments.m13.telemetry": telemetry}), \
                patch(__package__ + ".experiments.m22.trace.encode", return_value=("trace", 4, b"safe")):
            receipt = deliver(window, "project", "failed")
        telemetry.post_local.assert_called_once_with(b"safe", "failed", 4)
        self.assertEqual(receipt, dict(export="failed", trace_id="trace", spans=4, lost_spans=4, error="timeout"))

    def test_readback_checks_grade_completeness_and_both_trace_ids(self):
        trial = self.trial()
        grade = dict(name="m22-recovery", annotator_kind="CODE", label="pass", score=1.0,
                     error=None, explanation=None, metadata={}, trace_id=None)
        row = dict(example_id="pair", trace_id="second", input=trial.example, error=None, reference_output={},
                   output=trial.output | dict(traces=["first", "second"]), repetition_number=1, annotations=[grade])
        check_run(row, trial, "pair", ["first", "second"])
        for changes in (dict(annotations=[]), dict(annotations=[grade | dict(score=0)]), dict(trace_id="first"),
                        dict(output=row["output"] | dict(body=PRIVATE))):
            with self.assertRaises(ValueError):
                check_run(row | changes, trial, "pair", ["first", "second"])

    def test_received_exception_or_nested_output_fails_inspection(self):
        point = marker(dict(event="killed", time_ns=1000), 1)
        attrs = point.fields | {"output.value": json.dumps(point.fields), "output.mime_type": "application/json"}
        row = dict(name=point.name, attributes=attrs, status_code="UNSET", status_message="", events=[],
                   span_kind="CHAIN", start_time=timestamp(1000), end_time=timestamp(1000))
        inspect_span(row, point)
        for changes in (dict(events=[{"exception": PRIVATE}]), dict(status_message=PRIVATE),
                        dict(attributes=attrs | {"output.value": json.dumps({"debug": PRIVATE})})):
            with self.assertRaises(ValueError):
                inspect_span(row | changes, point)
