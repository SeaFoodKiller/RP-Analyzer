"""B1 and B4. Run only in the optional environment, without a collector or provider."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import logging
import os
import sys
from time import time_ns
import unittest
from unittest.mock import patch
from uuid import uuid4

from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

from ...datasets.dev import make_m1
from ...graders.m1 import grade
from . import __main__ as cli, model, probe, telemetry
from .observation import Measurement, deliver
from .probe import recorded_events
from .samples import SAMPLE, SCRIPTED_RESPONSES, SENTINELS
from .samples_r1 import MARKERS, mutate, otlp_replies


class ExportBoundary(unittest.TestCase):
    def setUp(self):
        self.output = StringIO()
        self.enterContext(redirect_stdout(self.output))
        self.enterContext(redirect_stderr(self.output))
        logger = logging.getLogger()
        capture = logging.StreamHandler(self.output)
        self.addCleanup(logger.removeHandler, capture)
        self.addCleanup(logger.setLevel, logger.level)
        logger.addHandler(capture)
        logger.setLevel(logging.DEBUG)

    def tearDown(self):
        self.check_clean(self.output.getvalue().encode())

    def check_clean(self, data: bytes):
        for forbidden in [*SENTINELS.values(), SAMPLE, "m13-fake-provider-269d",
                          "exception.message", "exception.stacktrace", "x-goog-api-key"]:
            self.assertNotIn(forbidden.encode(), data)

    def inspect_batch(self, recording: Measurement):
        spans, payload = telemetry.encode(recording)
        self.check_clean(payload)
        for span in spans:
            self.check_clean(span.to_json().encode())
            self.assertFalse(span.status.description or span.links)
            self.assertFalse(any(event.name == "exception" for event in span.events))
            self.assertEqual(dict(span.resource.attributes), {"openinference.project.name": "m13-local-403a87e"})
        message = ExportTraceServiceRequest.FromString(payload)
        resource, = message.resource_spans
        scope, = resource.scope_spans
        self.assertEqual((scope.scope.name, scope.scope.version), ("m13", "1"))
        self.assertFalse(scope.scope.attributes)
        for span in scope.spans:
            self.assertFalse(span.links or span.status.message or span.trace_state)
            self.assertIn(span.name, ("investigate", "read", "model_call", "generate_content"))
            self.assertLessEqual({field.key for field in span.attributes}, {
                "openinference.span.kind", "investigation_id", "step", "operation",
                "call_id", "model", "prompt_version", "attempt", "outcome",
                "candidate_tokens", "prompt_tokens", "thought_tokens", "total_tokens",
            })
            for event in span.events:
                self.assertIn(event.name, ("perform_check", "verify_claims", "publish_report"))
                self.assertLessEqual({field.key for field in event.attributes}, {
                    "origin", "step", "operation", "skill", "reason", "outcome", "total",
                    "returned", "claim", "disposition", "checked",
                })
        return spans, payload

    def test_raw_fields_do_not_reach_the_batch_or_inherited_cloud_exporters(self):
        step = dict(SENTINELS, step=1, action="run", operation="logs", skill="read_attempt_logs",
                    reason="obtain_assertion", outcome="empty", coverage=dict(total=0, returned=0, pages=[1], pageSize=20))
        decision = dict(SENTINELS, claimId="logs_empty", disposition="verified", reason="complete_empty",
                        checked=[SENTINELS["restricted"]])
        result = dict(SENTINELS, steps=[step, dict(action="stop", step=2)], decisions=[decision],
                      report=dict(SENTINELS, stopReason="complete"))
        now = time_ns()
        batch = Measurement("investigate", now, now, dict(investigation_id=uuid4().hex),
                            [Measurement("read", now, now, dict(operation="logs", step=1))],
                            recorded_events(result))
        noise = dict(OTEL_RESOURCE_ATTRIBUTES="tag=" + SENTINELS["label"],
                     OTEL_EXPORTER_OTLP_ENDPOINT=SENTINELS["url"],
                     OTEL_EXPORTER_OTLP_HEADERS="auth=" + SENTINELS["header"])
        with patch.dict(os.environ, noise), patch.object(telemetry, "post_local") as post:
            spans, _ = self.inspect_batch(batch)
            self.assertEqual(len(spans[-1].events), 3)
            self.assertTrue(all(e.attributes["origin"] == "record" for e in spans[-1].events))
            self.assertEqual(deliver("memory", batch)["export"], "ok")
            for bad in ({"reason": SENTINELS["error"]}, {"header": "constant"}, {"total": "private"}):
                batch.events = [("perform_check", bad)]
                self.assertEqual(deliver("local", batch)["export"], "failed")
            post.assert_not_called()

    def test_rejected_projection_keeps_investigation_and_score(self):
        row = next(row for row in make_m1.build() if row["case_id"] == "C03")
        investigate = probe.investigate
        submitted = []

        def unexpected_claim(*args, **kwargs):
            result = mutate(investigate(*args, **kwargs), "claim_id")
            submitted.extend((result, deepcopy(result)))
            return result

        with patch.object(probe, "investigate", unexpected_claim), patch.object(telemetry, "encode") as encode:
            receipt = probe.run_trial(row, "local")
        encode.assert_not_called()
        result, original = submitted
        self.assertEqual(result, original)
        self.assertEqual(receipt["score"], grade(row, original))
        self.assertIsNotNone(receipt["score"]["first_error"])
        self.assertEqual((receipt["export"], receipt["error"]), ("failed", "projection"))
        self.assertFalse({"events", "published"} & receipt.keys())
        self.check_clean(json.dumps(receipt).encode())

    def test_bounded_acknowledgement_distinguishes_unknown_from_refusal(self):
        now = time_ns()
        batch = Measurement("investigate", now, now, dict(investigation_id=uuid4().hex))
        with patch.object(telemetry, "HTTPConnection") as client:
            connection = client.return_value
            connection.request.side_effect = ConnectionRefusedError(MARKERS)
            refused = deliver("local", batch)
            self.assertEqual((refused["error"], refused["lost_spans"]), ("refused", 1))
            connection.getresponse.assert_not_called()

            connection.request.side_effect = None
            response = connection.getresponse.return_value.__enter__.return_value
            response.status, mime, oversize = otlp_replies()["oversize"]
            response.getheader.side_effect = {"Content-Type": mime}.get
            response.read.side_effect = lambda size: oversize[:size]
            unknown = deliver("local", batch)
            response.read.assert_called_once_with(65537)
            self.assertEqual((unknown["error"], unknown["lost_spans"]), ("response", None))
            connection.getresponse.side_effect = ConnectionRefusedError(MARKERS)
            interrupted = deliver("local", batch)
            self.assertEqual((interrupted["export"], interrupted["lost_spans"]), ("failed", None))
            self.assertEqual(connection.request.call_count, 3)
            self.check_clean(json.dumps([refused, unknown, interrupted]).encode())

    def test_cli_errors_do_not_echo_arguments_or_exceptions(self):
        with patch.object(sys, "argv", ["m13", "--unknown", MARKERS]):
            with self.assertRaises(SystemExit) as rejected:
                cli.main()
            self.assertEqual(rejected.exception.code, 2)
        out = StringIO()
        with (patch.dict(os.environ, {}, clear=True), patch.object(sys, "argv", ["m13"]),
              patch.object(probe, "run_pair", side_effect=ValueError(MARKERS)), redirect_stdout(out)):
            self.assertEqual(cli.main(), 1)
        self.assertEqual(json.loads(out.getvalue()), dict(status="FAILED", reason="execution"))

    def test_model_errors_and_exporter_exceptions_stay_local(self):
        inspect = telemetry.encode
        inspected = []

        def capture(recording):
            with patch.object(telemetry, "encode", inspect):
                inspected.append(self.inspect_batch(recording))
            return inspected[-1]

        with patch.object(telemetry, "encode", capture):
            for name in ("success", "denied", "timeout", "layered", "retry"):
                reply = model.scripted(name, "memory")
                self.assertEqual(reply["export"], "ok")
                self.check_clean(json.dumps(reply).encode())
                spans, _ = inspected[-1]
                root = spans[-1]
                self.assertEqual(root.attributes["call_id"], reply["call_id"])
                self.assertEqual([s.attributes["attempt"] for s in spans[:-1]],
                                 list(range(1, reply["requests"] + 1)))
                self.assertTrue(all(s.parent.span_id == root.context.span_id and
                                    s.attributes["call_id"] == reply["call_id"] for s in spans[:-1]))
            with patch.object(telemetry, "post_local", side_effect=OSError(SENTINELS["url"])):
                receipt = model.scripted("denied", "failed")
                self.check_clean(json.dumps(receipt).encode())
                self.assertEqual((receipt["export"], receipt["attempts"][0]["status"]), ("failed", "DENIED"))


class ModelParity(unittest.TestCase):
    def test_collector_failure_cannot_change_any_script_or_duplicate_a_request(self):
        expected = {
            "success": ["OK"], "timeout": ["TIMEOUT"], "denied": ["DENIED"],
            "missing_usage": ["OK"], "zero_usage": ["OK"], "missing_id": ["OK"],
            "retry": ["TIMEOUT", "OK"], "layered": ["OK"],
        }
        self.assertEqual(set(SCRIPTED_RESPONSES), set(expected))
        for name, outcomes in expected.items():
            with self.subTest(script=name):
                off = model.scripted(name, "off")
                failed = model.scripted(name, "failed")
                self.assertEqual(off["export"], "off")
                self.assertEqual(failed["export"], "failed")
                self.assertIn(failed.get("error"), ("refused", "timeout"))
                self.assertLess(failed["export_ms"], 2000)
                self.assertEqual(failed["lost_spans"], len(outcomes) + 1)
                for reply in (off, failed):
                    self.assertEqual(reply["requests"], len(outcomes))
                    attempts = reply["attempts"]
                    self.assertEqual([a["status"] for a in attempts], outcomes)
                    for number, attempt in enumerate(attempts, 1):
                        self.assertEqual((attempt["attempt"], attempt["entries"], attempt["requests"]),
                                         (number, 1, 1))
                        attempt.pop("elapsed_ms")
                self.assertEqual(off["attempts"], failed["attempts"])
                last = off["attempts"][-1]
                if name == "missing_usage":
                    self.assertIsNone(last["usage"])
                if name == "zero_usage":
                    self.assertEqual(last["usage"]["total_tokens"], 0)
                if outcomes[-1] == "OK":
                    self.assertTrue(last["schema_valid"])
                    self.assertEqual(last["provider_id_present"], name != "missing_id")
