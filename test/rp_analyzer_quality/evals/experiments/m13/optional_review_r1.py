"""Independent CLI and OTLP checks against public copies and a fake collector."""

from contextlib import redirect_stdout
from copy import deepcopy
from email.message import Message
from io import BytesIO
import json
import logging
import socket
import sys
from tempfile import TemporaryFile
from unittest.mock import patch

from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

from ...datasets.dev import make_m1
from . import __main__ as cli, probe, readback, telemetry
from .review_r1 import OfflineBoundary
from .samples_r1 import MARKERS, PROJECTIONS, mutate, otlp_replies

FLAGS = {"off": [], "local": ["--trace-local"], "failed": ["--trace-failure"]}
PROJECTION_IDS = ("free_text", "step_reason", "decision_reason", "claim_id", "stop_reason",
                  "total", "returned", "negative_total", "bool_step")
RESPONSES = {
    "empty": (0, None), "warning": (0, None), "one": (1, "rejected"), "all": (3, "rejected"),
    "negative": (None, "response"), "excess": (None, "response"), "malformed": (None, "response"),
    "oversize": (None, "response"), "mime": (None, "response"), "redirect": (None, "http"),
    "unavailable": (None, "http"), "timeout": (None, "timeout"), "refused": (3, "refused"),
}


def attributes(fields) -> dict:
    return {f.key: getattr(f.value, f.value.WhichOneof("value")) for f in fields}


class CollectorContract(OfflineBoundary):
    def setUp(self):
        super().setUp()
        logger = logging.getLogger()
        self.addCleanup(logger.setLevel, logger.level)
        logger.setLevel(logging.DEBUG)
        self.replies = otlp_replies()
        pair = [row for row in make_m1.build() if row["case_id"] in ("C02", "C03")]
        self.enterContext(patch.object(probe, "public_inputs", return_value=pair))
        self.enterContext(patch.object(socket.socket, "bind"))
        self.enterContext(patch.object(socket.socket, "getsockname", return_value=("127.0.0.1", 54321)))

    def check_batch(self, case, row, batch, post):
        spans, payload = batch
        self.assertEqual(len(spans), 3)
        for span in spans:
            self.check_redacted(span.to_json().encode())
            self.assertFalse(span.status.description or span.links)
        self.check_redacted(payload)
        self.assertEqual(post.args[:2], ("POST", "/v1/traces"))
        self.assertTrue(post.args[2] == payload)
        self.assertEqual(post.args[3], {"Content-Type": "application/x-protobuf"})
        resource, = ExportTraceServiceRequest.FromString(payload).resource_spans
        self.assertEqual(attributes(resource.resource.attributes),
                         {"openinference.project.name": "m13-local-403a87e"})
        scope, = resource.scope_spans
        self.assertEqual((scope.scope.name, scope.scope.version), ("m13", "1"))
        self.assertFalse(scope.scope.attributes)
        self.assertEqual(len(scope.spans), 3)
        for span in scope.spans:
            self.assertFalse(span.links or span.status.message or span.trace_state)
            self.assertEqual(span.trace_id.hex(), row["trace_id"])
        root, = [s for s in scope.spans if not s.parent_span_id]
        self.assertEqual(root.name, "investigate")
        self.assertEqual(attributes(root.attributes), {"openinference.span.kind": "CHAIN",
                                                       "investigation_id": row["investigation_id"]})
        self.assertEqual([[e.name, attributes(e.attributes)] for e in root.events],
                         readback.expected_events(case == "C02"))
        self.assertTrue(all(e.time_unix_nano == root.end_time_unix_nano for e in root.events))
        reads = [s for s in scope.spans if s.parent_span_id == root.span_id]
        for step, (child, operation) in enumerate(zip(reads, ("items", "logs"), strict=True), 1):
            self.assertTrue(child.name == "read" and not child.events)
            self.assertEqual(attributes(child.attributes),
                             {"openinference.span.kind": "TOOL", "step": step, "operation": operation})

    def run_cli(self, mode, projection=None, reply="empty"):
        investigate, encode = probe.investigate, telemetry.encode
        results, batches = [], []

        def submit(*args, **kwargs):
            original = investigate(*args, **kwargs)
            submitted = mutate(original, projection) if projection else original
            results.append((submitted, deepcopy(submitted)))
            return submitted

        def capture(recording):
            batches.append(encode(recording))
            return batches[-1]

        def acknowledge():
            if reply == "timeout":
                raise TimeoutError(MARKERS)
            status, mime, body = self.replies[reply]
            stream = BytesIO(body)
            stream.status = status
            headers = Message()
            headers["Content-Type"] = mime
            headers["Location"] = "https://example.invalid/"
            stream.getheader = headers.get
            return stream

        with (patch.object(sys, "argv", ["m13", *FLAGS[mode]]),
              patch.object(probe, "investigate", submit), patch.object(telemetry, "encode", capture),
              patch.object(telemetry, "HTTPConnection") as collector,
              TemporaryFile(mode="w+", encoding="utf-8") as output, redirect_stdout(output)):
            connection = collector.return_value
            connection.getresponse.side_effect = acknowledge
            if reply == "refused":
                connection.request.side_effect = ConnectionRefusedError(MARKERS)
            code = cli.main()
            output.seek(0)
            raw = output.read()
        self.check_redacted(raw.encode())
        receipt = json.loads(raw)
        self.assertEqual(receipt["mode"], mode)
        self.assertEqual(len(receipt["trials"]), 2)
        self.assertEqual(len(results), 2)
        self.assertTrue(all(result == before for result, before in results))
        valid = projection in (None, "free_text")
        passed = valid and (mode != "local" or reply in ("empty", "warning"))
        self.assertEqual(code == 0, passed)
        self.assertEqual(receipt["status"], "OK" if passed else "FAILED")
        posts = connection.request.call_args_list
        expected = 2 if valid and mode != "off" else 0
        self.assertEqual((len(batches), len(posts), collector.call_count), (expected,) * 3)
        for call in collector.call_args_list:
            self.assertEqual(call.args, ("127.0.0.1", 54321 if mode == "failed" else 16006))
        for i, (case, row) in enumerate(zip(("C02", "C03"), receipt["trials"], strict=True)):
            if not valid:
                self.assertEqual((row["error"], row["export"]), ("projection", "failed"))
                self.assertFalse(row.get("events") or row.get("published"))
                continue
            readback.check_result(case, row)
            if projection:
                readback.check_export(mode, row)
            if expected:
                self.check_batch(case, row, batches[i], posts[i])
        return receipt["trials"]

    def test_cli_projection_in_all_modes(self):
        self.assertEqual(set(PROJECTIONS), set(PROJECTION_IDS))
        for mode in FLAGS:
            for name in PROJECTION_IDS:
                with self.subTest(mode=mode, projection=name):
                    self.run_cli(mode, name, "refused" if mode == "failed" else "empty")

    def test_acknowledgement_preserves_both_business_results(self):
        self.assertEqual(set(self.replies), set(RESPONSES) - {"timeout", "refused"})
        baseline = self.run_cli("off")
        for name, (lost, error) in RESPONSES.items():
            with self.subTest(reply=name):
                trials = self.run_cli("local", reply=name)
                for row, reference in zip(trials, baseline, strict=True):
                    self.assertEqual(row["export"], "ok" if lost == 0 else "failed")
                    self.assertEqual(row["lost_spans"], lost)
                    self.assertEqual(row.get("error"), error)
                    self.assertEqual(row.get("warning"), "collector" if name == "warning" else None)
                    for field in ("report_hash", "references_hash", "semantic_hash", "physical_hash", "score"):
                        self.assertEqual(row[field], reference[field])
