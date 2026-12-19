"""Run with -BS against M2_BUNDLE and its independent M2_BUNDLE_SHA256. No live service."""

from argparse import Namespace
from dataclasses import asdict
from io import StringIO
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch

from test.rp_analyzer_quality.evals.experiments.m21 import public
from test.rp_analyzer_quality.evals.experiments.m2eval import readback, registration
from test.rp_analyzer_quality.evals.experiments.m2eval.readback import check_result
from . import phoenix


class Receiver:
    """A local double for Phoenix REST resources and the OTLP boundary."""

    def __init__(self):
        self.experiments, self.runs, self.grades = {}, {}, {}
        self.traces, self.notes, self.posts = {}, {}, []

    def request(self, path, payload=None):
        if payload is None:
            return self.get(path)
        self.posts.append((path, payload))
        if path == "datasets/upload?sync=true":
            self.examples = {str(i): value for i, value in enumerate(payload["inputs"])}
            data = {"dataset_id": "fresh"}
        elif path == "datasets/fresh/experiments":
            arm = payload["metadata"]["arm"]
            data = dict(id=arm, project_name=arm, metadata=payload["metadata"], repetitions=payload["repetitions"],
                        dataset_id="fresh", dataset_version_id=payload["version_id"], example_count=len(self.examples))
            self.experiments[arm] = data
        elif path.endswith("/runs"):
            arm = path.split("/")[1]
            key = arm + payload["dataset_example_id"]
            self.runs[key] = data = dict(payload, id=key, experiment_id=arm, error=None)
            self.grades[key] = []
        elif path == "experiment_evaluations":
            key = payload["experiment_run_id"]
            self.grades[key].append(dict(name=payload["name"], annotator_kind=payload["annotator_kind"],
                                         trace_id=payload.get("trace_id"), metadata={}, error=None,
                                         explanation=None, **payload["result"]))
            data = dict(id=key + payload["name"])
        elif path == "span_annotations?sync=true":
            note, = payload["data"]
            span = note["span_id"]
            self.notes[span] = dict(note, id=span, metadata={})
            data = [dict(id=span)]
        else:
            raise AssertionError(path)
        return dict(data=data)

    def get(self, path):
        if path.startswith("datasets/fresh/examples"):
            examples = [dict(id=key, input=value, metadata={}, source=None, output={})
                        for key, value in self.examples.items()]
            return dict(data=dict(dataset_id="fresh", version_id="version", examples=examples))
        if "/span_annotations?" in path:
            return dict(data=[self.notes[path.split("=")[1]]])
        if "/spans?" in path:
            trace = path.split("=")[1].split("&")[0]
            if self.traces[trace][0] != path.split("/")[1]:
                raise AssertionError("different project")
            return dict(data=self.traces[trace][1])
        arm = path.split("/")[1]
        runs = [r for r in self.runs.values() if r["experiment_id"] == arm]
        if path.endswith("/runs"):
            return dict(data=runs)
        if path.endswith("/json"):
            return [dict(run, input=self.examples[run["dataset_example_id"]], example_id=run["dataset_example_id"],
                         reference_output={}, annotations=self.grades[run["id"]]) for run in runs]
        return dict(data=dict(self.experiments[arm], successful_run_count=len(runs),
                              missing_run_count=0, failed_run_count=0))

    def export(self, path, project, window):
        trace = f"{len(self.traces) + 1:032x}"
        root = trace[-16:]
        rows = []
        for index, point in enumerate([window, *window.children]):
            fields = point.fields | {"output.value": json.dumps(point.fields), "output.mime_type": "application/json"}
            rows.append(dict(name=point.name, attributes=fields, events=[], status_message="", status_code="UNSET",
                             span_kind="CHAIN", parent_id=root if index else None,
                             context=dict(trace_id=trace, span_id=root + str(index) if index else root),
                             start_time=registration.timestamp(point.start_ns),
                             end_time=registration.timestamp(point.end_ns)))
        self.traces[trace] = project, rows
        public.save(path.with_suffix(".intent"), dict(trace_id=trace, projection=public.digest([project, asdict(window)]),
                                                     spans=len(rows)))
        public.save(path.with_suffix(".ack"), dict(lost_spans=0))
        receipt = dict(trace_id=trace, span_id=root, export="ok", lost_spans=0, spans=len(rows))
        public.save(path, receipt)
        return receipt


class QualityReplay(TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(TemporaryDirectory()))
        bundle = Path(os.environ["M2_BUNDLE"])
        self.args = Namespace(inventory=bundle / "fix02.json", folder=bundle / "compare",
                              receipts=self.tmp / "batch", sha256=os.environ["M2_BUNDLE_SHA256"])
        self.network = self.enterContext(patch.object(public, "HTTPConnection", side_effect=AssertionError))
        self.enterContext(patch.object(phoenix, "require_exporter"))

    def run_stage(self, action):
        self.args.action = action
        return phoenix.evaluate(self.args)

    def test_offline_preserves_verified_zero_and_denial_without_revealing_the_attempt(self):
        first = self.run_stage("prepare")
        self.assertEqual(first, self.run_stage("prepare"))
        self.assertEqual((first["export"], first["judge"]), ("off", "off"))
        pairs = first["pairs"]
        self.assertTrue(all(re.fullmatch("[a-f0-9]{12}", key) for key in pairs))
        self.assertEqual(pairs["8c5b45a8f9d4"]["candidate"]["logs"], [dict(outcome="empty", returned=0, total=0)])
        self.assertEqual(pairs["3ff8c094df6d"]["candidate"]["logs"], [dict(outcome="denied")])
        for private in (phoenix.CANARY, "attemptId", "checkpoint_id", "investigationId", "execution_id",
                        "observations", "request_key", "C02", "C03", "exception.message"):
            self.assertNotIn(private, json.dumps(first))
        self.network.assert_not_called()

    def test_missing_grade_or_substituted_same_score_stops_before_registration(self):
        self.run_stage("prepare")
        copy = self.tmp / "changed"
        phoenix.snapshot(self.args.inventory, self.args.folder, copy)
        self.args.folder = copy / "compare"
        grade = self.args.folder / "candidate/C02/grade.json"
        grade.unlink()
        with patch.object(phoenix, "publish") as writer:
            with self.assertRaisesRegex(ValueError, "missing or linked"):
                self.run_stage("publish")
            grade.write_bytes((self.args.folder / "candidate/C03/grade.json").read_bytes())
            with self.assertRaisesRegex(ValueError, "input drift"):
                self.run_stage("publish")
            self.args.sha256 = phoenix.snapshot(self.args.inventory, self.args.folder, self.tmp / "repinned")
            with self.assertRaises(ValueError):
                self.run_stage("publish")
            writer.assert_not_called()
        self.assertFalse((self.args.receipts / "publish.intent").exists())

    def test_wrong_checkout_or_prepared_batch_blocks_before_write(self):
        with patch.object(phoenix, "checkout_revision", return_value="a" * 40):
            with self.assertRaisesRegex(ValueError, "wrong candidate"):
                self.run_stage("prepare")
        self.assertFalse(self.args.receipts.exists())
        self.run_stage("prepare")
        (self.args.receipts / "prepared.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "different submission"):
            self.run_stage("publish")
        self.network.assert_not_called()

    def test_ambiguous_dataset_write_stays_pending_without_redispatch_or_score_change(self):
        original = self.run_stage("prepare")
        with patch.object(registration, "phoenix", side_effect=TimeoutError(phoenix.CANARY)) as server:
            argv = ["phoenix", "publish", "--inventory", str(self.args.inventory), "--folder", str(self.args.folder),
                    "--receipts", str(self.args.receipts), "--sha256", self.args.sha256]
            with patch.object(sys, "argv", argv), patch("sys.stdout", new_callable=StringIO) as out:
                self.assertEqual(phoenix.main(), 1)
                self.assertEqual(json.loads(out.getvalue())["export"], "pending")
                self.assertNotIn(phoenix.CANARY, out.getvalue())
            self.assertTrue((self.args.receipts / "phoenix/created.intent").is_file())
            with self.assertRaises(FileNotFoundError):
                self.run_stage("publish")
            server.assert_called_once()
            resource, payload = server.call_args.args
            self.assertEqual(resource, "datasets/upload?sync=true")
            self.assertEqual((payload["action"], len(payload["inputs"])), ("create", 10))
            self.assertNotIn(phoenix.CANARY, json.dumps(payload))
            with self.assertRaisesRegex(ValueError, "registration drift"):
                registration.register(self.args.receipts / "phoenix/created.json", resource, {})
        self.assertEqual(self.run_stage("prepare"), original)

    def test_lost_readback_ack_retries_only_gets_and_preserves_every_projection_and_grade(self):
        original = self.run_stage("prepare")
        receiver = Receiver()
        self.enterContext(patch.object(registration, "phoenix", receiver.request))
        self.enterContext(patch.object(registration, "export", receiver.export))
        with patch.object(readback, "phoenix", side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                self.run_stage("publish")
        self.enterContext(patch.object(readback, "phoenix", receiver.request))
        verified = self.run_stage("publish")
        self.assertEqual(self.run_stage("readback"), verified)
        self.assertEqual((len(receiver.posts), len(receiver.traces)), (263, 56))
        names = [payload["name"] for resource, payload in receiver.posts
                 if resource.startswith("datasets/")]
        self.assertEqual(len(set(names)), 3)
        self.assertTrue(all(self.args.sha256[:20] in name for name in names))
        self.assertNotIn(phoenix.CANARY, json.dumps([receiver.posts, receiver.traces]))
        trace = next(iter(receiver.traces))
        attrs = receiver.traces[trace][1][0]["attributes"]
        with patch.dict(attrs, debug=phoenix.CANARY), self.assertRaisesRegex(ValueError, "span attributes"):
            self.run_stage("readback")
        intent = self.args.receipts / "phoenix/candidate/C02/score-audit.intent"
        intent.write_text('"drift"')
        with self.assertRaisesRegex(ValueError, "publication ledger drift"):
            self.run_stage("publish")
        self.assertEqual(len(receiver.posts), 263)
        self.assertEqual((verified["tasks"], verified["traces"], verified["audits"]), (20, 36, 20))
        self.assertEqual(verified["export"], "verified")
        self.assertEqual(verified["pairs"], original["pairs"])
        self.assertEqual(verified["passed"], original["passed"])

    def test_existing_experiment_cannot_receive_traces_or_tasks(self):
        self.run_stage("prepare")
        receiver = Receiver()
        receiver.runs["prior"] = {"experiment_id": "baseline"}
        with patch.object(registration, "phoenix", receiver.request), patch.object(registration, "export") as writer:
            with self.assertRaisesRegex(ValueError, "expected fresh experiment"):
                self.run_stage("publish")
            writer.assert_not_called()
        self.assertEqual([path for path, _ in receiver.posts],
                         ["datasets/upload?sync=true", "datasets/fresh/experiments"])

    def test_index_lag_has_a_deadline_and_does_not_send_a_replacement_trace(self):
        _, arms = phoenix.prepare(self.args.inventory, self.args.folder)
        trial = arms["candidate"]["C03"]
        with patch.object(registration, "monotonic", side_effect=[0, 10]), \
                patch.object(registration, "phoenix", return_value={"data": []}) as server:
            with self.assertRaises(TimeoutError):
                registration.inspect_trace("project", "opaque", trial.traces[0])
            server.assert_called_once_with("projects/project/spans?trace_id=opaque&limit=1000")

    def test_readback_rejects_private_values_boolean_scores_and_wrong_trace(self):
        _, arms = phoenix.prepare(self.args.inventory, self.args.folder)
        trial = arms["candidate"]["C03"]
        grades = [dict(name=k, annotator_kind="CODE", metadata={}, error=None, explanation=None,
                       trace_id="grade" if k == "audit" else None, **registration.score(v))
                  for k, v in trial.scores.items()]
        row = dict(input=trial.example, output=dict(trial.output, traces=["last"]), trace_id="last",
                   example_id="one", repetition_number=1, error=None, reference_output={}, annotations=grades)
        check_result(row, trial, "one", ["last"], "grade")
        for changes in (dict(output=dict(row["output"], debug=phoenix.CANARY)), dict(trace_id="other"),
                        dict(annotations=[dict(grades[0], score=bool(grades[0]["score"])), *grades[1:]])):
            with self.assertRaises(ValueError):
                check_result(row | changes, trial, "one", ["last"], "grade")


if __name__ == "__main__":
    main(verbosity=2)
