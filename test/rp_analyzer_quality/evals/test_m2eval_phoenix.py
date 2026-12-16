"""All controls use ordinary values. No database, collector, SDK or keys required."""

from dataclasses import asdict
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .experiments.m2eval import __main__ as cli, annotations as reporting, registration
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


class ShadowRelease(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.argv = ["m2eval", "shadow", "--receipts", str(self.root), "--revision", "d"*40]
        for key in ("manifest", "second-manifest", "judge-rows", "judge-summary", "input-admission",
                    "admission", "release-proof"):
            self.argv.extend(["--" + key, str(self.root / key)])
        first = [dict(study="m22-shadow-v1", case=f"{CANARY}-{i}", repeat=n, profile="local_development",
                      split="dev" if i < 16 else "confirm", sha256=f"{i:064x}")
                 for i in range(40) for n in range(1, 2 if i < 16 else 3)]
        second = [dict(r, study="m22-shadow-v2") for r in first[16:]]
        frozen = dict(manifest_sha256=self.save("manifest", first),
                      second_manifest_sha256=self.save("second-manifest", second),
                      input_sha256="a"*64, rules_sha256="b"*64)
        self.enterContext(patch.object(reporting, "PUBLIC_DIGESTS", frozen))
        admitted = dict(kind="blind-input-admitted-v1", count=40, public_synthetic=True,
                        admitted_at="2025-01-01T00:00:00Z", **frozen)
        self.save("input-admission", admitted)
        self.final = dict(admitted, kind="blind-final-admitted-v1", admitted_at="2025-01-05T00:00:00Z",
                          final_sha256="c"*64)
        self.argv.extend(["--admission-sha256", self.save("admission", self.final)])
        self.rows = []
        for i, assignment in enumerate(first + second):
            day, minute = (2, i) if i < 16 else (4, i-16) if i < 64 else (7, i-64)
            start = f"2025-01-0{day}T00:{minute:02d}:"
            ratings = {k: dict(verdict="UNCERTAIN", note=CANARY, refs=[CANARY]) for k in SHADOW}
            self.rows.append(dict(assignment, status="valid", reason=None, sent=True, identity_verified=True,
                                  provider="google_genai", model="gemini-4-hydrogen", transport_entries=1,
                                  reserved_at=start + "01Z", dispatched_at=start + "02Z", completed_at=start + "03Z",
                                  ratings=ratings, call_id=f"{i:032x}", prompt_sha256="e"*64))
        self.rows[63].update(status="timeout", reason="timeout", ratings=None, sent=None)
        dev = dict(planned=16, reserved=16, confirmed=16, unknown=0, unsent=0, valid=16, remaining=0)
        second_confirm = dict(dev, planned=48, reserved=48, confirmed=48, valid=48)
        self.summary = dict(after="f"*64, frozen_at="2025-01-03T00:00:00Z", released_at="2025-01-06T00:00:00Z",
                            dev=dev, confirm=dict(second_confirm, confirmed=47, valid=47, unknown=1),
                            second_confirm=second_confirm,
                            total=dict(dev, planned=112, reserved=112, confirmed=111, unknown=1, valid=111))
        self.proof = dict(receipt_sha256=self.argv[-1], final_sha256=self.final["final_sha256"],
                          admitted_at=self.final["admitted_at"], released_at=self.summary["released_at"])
        self.save("release-proof", self.proof)
        self.trace = self.enterContext(patch.object(reporting, "publish_or_verify", return_value="opaque"))
        self.notes = self.enterContext(patch.object(reporting, "annotations"))

    def save(self, name, value):
        data = json.dumps(value).encode()
        (self.root / name).write_bytes(data)
        return sha256(data).hexdigest()

    def run_cli(self, success):
        self.save("judge-summary", self.summary)
        (self.root / "judge-rows").write_text("".join(json.dumps(r) + "\n" for r in self.rows))
        self.trace.reset_mock()
        self.notes.reset_mock()
        with patch("sys.argv", self.argv), patch("sys.stdout", new_callable=StringIO) as output:
            self.assertEqual(cli.main(), 0 if success else 1)
        for private in (CANARY, "UNCERTAIN", "ratings", "final_sha256"):
            self.assertNotIn(private, output.getvalue())
        if not success:
            self.trace.assert_not_called()
            self.notes.assert_not_called()
        return json.loads(output.getvalue())

    def test_both_studies_share_one_redacted_export_and_readback_without_replacing_a_timeout(self):
        result = self.run_cli(True)
        self.assertEqual(result["counts"], {"valid": 111, "timeout": 1})
        self.assertEqual(result["annotations"], 444)
        traces = [asdict(call.args[3]) for call in self.trace.call_args_list]
        self.assertEqual(len({m["fields"]["execution"] for m in traces}), 111)
        self.assertEqual({m["fields"]["study"] for m in traces}, {"m22-shadow-v1", "m22-shadow-v2"})
        notes = [note for call in self.notes.call_args_list for note in call.args[2]]
        self.assertEqual(len(notes), 444)
        self.assertTrue(all(n["annotator_kind"] == "LLM" and n["result"] == {"label": "UNCERTAIN"} for n in notes))
        self.assertNotIn(CANARY, json.dumps([notes, traces]))
        self.argv[1] = "verify-shadow"
        self.assertEqual(self.run_cli(True), result)
        self.assertTrue(all(not c.args[-1] for c in self.trace.call_args_list + self.notes.call_args_list))
        self.argv[1] = "shadow"
        self.rows[-1]["ratings"][SHADOW[0]]["verdict"] = "NA"
        self.run_cli(False)

    def test_input_only_drifted_or_incomplete_final_receipts_block_before_export(self):
        for change in (dict(kind="blind-input-admitted-v1"), dict(final_sha256=""), dict(rules_sha256="9"*64),
                       dict(count=40.0), dict(public_synthetic=1), dict(admitted_at="2025-01-07T00:00:00Z")):
            with self.subTest(fields=list(change)):
                self.argv[-1] = self.save("admission", self.final | change)
                self.run_cli(False)
        self.save("admission", self.final)  # Content valid but independently supplied digest stale.
        self.run_cli(False)

    def test_each_manifest_and_the_summary_must_match_the_export(self):
        for name in ("manifest", "second-manifest"):
            path = self.root / name
            data = path.read_bytes()
            path.write_bytes(data + b" ")
            self.run_cli(False)
            path.write_bytes(data)
        with patch.dict(self.summary, released_at=None):
            self.run_cli(False)
        with patch.dict(self.summary["second_confirm"], valid=47):
            self.run_cli(False)
        with patch.dict(self.summary["total"], planned=64):
            self.run_cli(False)

    def test_release_proof_binds_the_exact_final_receipt_and_ledger_time(self):
        for field in self.proof:
            with self.subTest(field=field):
                self.save("release-proof", self.proof | {field: CANARY})
                self.run_cli(False)
        self.save("release-proof", self.proof)
        self.argv[-1] = self.save("admission", dict(self.final, final_sha256="9"*64))
        self.run_cli(False)

    def test_stage_boundaries_and_duplicate_keys_are_checked_before_the_first_write(self):
        for index, change in ((15, dict(completed_at=self.summary["frozen_at"])),
                              (16, dict(reserved_at="2025-01-02T00:00:00Z")),
                              (63, dict(completed_at=self.final["admitted_at"])),
                              (64, dict(reserved_at=self.final["admitted_at"])),
                              (65, dict(reason="awaiting_human_release")),
                              (-1, dict(study="m22-shadow-v1")),
                              (-1, dict(call_id=self.rows[0]["call_id"]))):
            with self.subTest(index=index), patch.dict(self.rows[index], change):
                self.run_cli(False)
