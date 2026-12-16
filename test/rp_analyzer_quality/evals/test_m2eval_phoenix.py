"""All controls use ordinary values. No database, collector, SDK or keys required."""

from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .experiments.m2eval import registration
from .experiments.m2eval.annotations import annotations, public_review, shadow_projection
from .experiments.m2eval.projection import CANARY, DIMENSIONS, Trial, assessment, recorded_decisions, timed, window
from .experiments.m2eval.readback import check_result
from .experiments.m2judge.contract import DIMENSIONS as SHADOW


class PublicMeasurements(TestCase):
    def test_empty_and_denied_have_different_counts_and_no_private_values(self):
        raw = dict(outcome="empty", target=910, total=0, returned=0, refs=[CANARY], exception=CANARY)
        empty = timed("read_attempt_logs", 1, 4, raw, {})
        denied = timed("read_attempt_logs", 1, 4, dict(raw, outcome="denied"), {})
        self.assertEqual((empty.fields["total"], empty.fields["returned"]), (0, 0))
        self.assertFalse({"total", "returned", "refs", "target"} & denied.fields.keys())
        self.assertNotIn(CANARY, json.dumps([asdict(empty), asdict(denied)]))

    def test_recorded_decisions_are_instants_not_read_durations(self):
        record = dict(operation="verify_claims", fields={}, started=100, ended=140, children=[],
                      events=[[120, dict(claim="logs_empty", refs=[CANARY])]])
        read, decision = recorded_decisions(record, {})
        self.assertEqual((read.fields["source"], read.end_ns - read.start_ns), ("measured", 40))
        self.assertEqual((decision.fields["source"], decision.start_ns, decision.end_ns), ("recorded", 120, 120))
        with self.assertRaises(ValueError):
            recorded_decisions(dict(record, ended=10), {})

    def test_restore_reuses_only_the_opaque_checkpoint_and_session(self):
        fields = dict(generation=1, version="recovery-1", checkpoint_id=CANARY)
        saved = timed("put", 10, 20, fields, {})
        resumed = timed("resume", 30, 40, dict(fields, generation=2, hit=True), {})
        first = window([saved], {"session.id": "a"*24}, "first")
        second = window([resumed], {"session.id": "a"*24}, "second")
        self.assertEqual(saved.fields["checkpoint"], resumed.fields["checkpoint"])
        self.assertNotIn(CANARY, json.dumps(asdict(second)))
        self.assertNotEqual(first.fields["execution"], second.fields["execution"])
        with self.assertRaises(ValueError):
            timed("resume", 30, 40, dict(fields, hit=False), {})

    def test_missing_dimensions_and_invalid_scores_never_become_passes(self):
        row = dict(grade=0, dimensions=dict.fromkeys(DIMENSIONS, True), start_ns=100, end_ns=150,
                   grader="x", errors={CANARY: CANARY})
        for dimensions in ({}, row["dimensions"], dict(row["dimensions"], advice=0)):
            with self.assertRaises(ValueError):
                assessment(dict(row, dimensions=dimensions), {}, "x")
        row["dimensions"]["advice"] = False
        audit, scores = assessment(row, {}, "x")
        self.assertFalse(scores["audit"])
        self.assertTrue(scores["coverage"])
        self.assertNotIn(CANARY, json.dumps(asdict(audit)))
        with self.assertRaises(ValueError):
            assessment(row, {}, "y")

    def test_readback_rejects_duplicate_grade_private_output_and_unbound_audit(self):
        audit, scores = assessment(dict(grade=1, dimensions=dict.fromkeys(DIMENSIONS, True),
                                        start_ns=20, end_ns=21, grader="x"), {}, "x")
        trial = Trial({}, {}, 1, 10, [], audit, scores)
        grades = [dict(name=k, annotator_kind="CODE", metadata={}, error=None, explanation=None,
                       trace_id="grade" if k == "audit" else None, label="pass", score=1) for k in scores]
        row = dict(input={}, output=dict(traces=["first", "last"]), trace_id="last", example_id="one",
                   repetition_number=1, error=None, reference_output={}, annotations=grades)
        check_result(row, trial, "one", ["first", "last"], "grade")
        for changes in (dict(annotations=grades + grades[:1]), dict(output=dict(debug=CANARY)),
                        dict(annotations=[*grades[:-1], dict(grades[-1], trace_id=None)])):
            with self.assertRaises(ValueError):
                check_result(row | changes, trial, "one", ["first", "last"], "grade")

    def test_registered_and_ambiguous_writes_are_never_redispatched(self):
        with TemporaryDirectory() as tmp, patch.object(registration, "phoenix") as client:
            path = Path(tmp) / "run.json"
            client.return_value = {"data": {"id": "run"}}
            for _ in range(2):
                self.assertEqual(registration.register(path, "runs", {}), {"id": "run"})
            with self.assertRaises(ValueError):
                registration.register(path, "runs", {"debug": CANARY})
            client.side_effect = TimeoutError
            for error in (TimeoutError, FileExistsError):
                with self.assertRaises(error):
                    registration.register(path.with_name("other.json"), "runs", {})
            self.assertEqual(client.call_count, 2)

    def test_annotation_readback_accepts_exact_numeric_scores_without_coercing_opinions(self):
        note = dict(span_id="example", name="audit", annotator_kind="CODE", result=dict(score=1, label="pass"))
        with TemporaryDirectory() as tmp, patch(annotations.__module__ + ".phoenix") as client:
            path = Path(tmp) / "receipt"
            path.write_text('[{"id": "one"}]')

            def read(expected, score):
                returned = dict(expected, id="one", metadata={},
                                result=dict(expected["result"], explanation=None, score=score))
                client.return_value = dict(data=[returned])
                annotations(path, "project", [expected], False)

            for value in (1.0, 1):
                read(note, value)
            for value in (True, "1", 0, 0.999, None):
                with self.assertRaises(ValueError):
                    read(note, value)
            for kind in ("HUMAN", "LLM"):
                category = dict(note, annotator_kind=kind, result=dict(label="UNCERTAIN"))
                read(category, None)
                with self.assertRaises(ValueError):
                    read(category, 0.0)

    def test_human_annotation_requires_explicit_public_consent_and_no_comment(self):
        for review in (dict(authorized=False), dict(authorized=1), dict(authorized=True, notes=CANARY)):
            with self.assertRaises(ValueError):
                public_review(dict(review, id="H7X4", explanation_fidelity="NA"), 1)

    def test_shadow_projection_drops_rationales_and_rejects_missing_judgments(self):
        row = dict(status="valid", sent=True, identity_verified=True, transport_entries=1,
                   provider="google_genai", model="gemini-4-hydrogen", profile="local_development",
                   study="m22-shadow-v1", call_id=CANARY, prompt_sha256="a"*64, sha256="c"*64,
                   dispatched_at="2026-01-01T00:00:00Z", completed_at="2026-01-01T00:00:01Z",
                   ratings={d: dict(verdict="UNCERTAIN", note=CANARY, refs=[CANARY]) for d in SHADOW})
        trace, categories = shadow_projection(row, "b"*40)
        self.assertNotIn(CANARY, json.dumps([asdict(trace), categories]))
        self.assertNotIn("input_tokens", trace.fields)
        self.assertEqual(set(categories.values()), {"UNCERTAIN"})
        for change in (dict(status="timeout"), dict(identity_verified=False), dict(ratings={}), dict(model=CANARY)):
            with self.assertRaises(ValueError):
                shadow_projection(row | change, "b"*40)
