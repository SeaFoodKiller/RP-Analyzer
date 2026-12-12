"""Independent R1 provider checks. Use the base environment with no credentials."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import logging
import os
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

from . import __main__ as cli, gemini
from .samples import FAKE_KEY, SAMPLE, SENTINELS
from .samples_r1 import MARKERS, SDK_REPLIES

MODEL = "gemini-3.8-flash"
TARGET = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"
TEXT = ("Extract the expected and actual states as short strings. Return only JSON.\n"
        "Batch status was QUEUED. Expected FINISHED.")
BODY = {
    "contents": [{"role": "user", "parts": [{"text": TEXT}]}],
    "generationConfig": {
        "maxOutputTokens": 16384, "responseMimeType": "application/json",
        "responseJsonSchema": {
            "type": "object", "additionalProperties": False, "required": ["expected", "actual"],
            "properties": {"expected": {"type": "string"}, "actual": {"type": "string"}},
        },
    },
}


class OfflineBoundary(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.blocked = self.enterContext(patch.object(socket.socket, "connect", side_effect=AssertionError))
        self.output = StringIO()
        self.enterContext(redirect_stdout(self.output))
        self.enterContext(redirect_stderr(self.output))
        logger = logging.getLogger()
        handler = logging.StreamHandler(self.output)
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)
        self.addCleanup(logging.disable, logger.manager.disable)

    def check_redacted(self, data: bytes):
        for text in (*SENTINELS.values(), SAMPLE, "m13-fake-provider-269d", "x-goog-api-key",
                     "https://", "http://", "Traceback", "exception.message", "exception.stacktrace"):
            self.assertFalse(text.encode() in data, "Unsafe output withheld")

    def tearDown(self):
        self.check_redacted(self.output.getvalue().encode())
        self.assertFalse(self.blocked.called, "Unexpected network activity")


class ProviderContract(OfflineBoundary):
    def test_serialized_request_and_response_states(self):
        states = {
            "OK": "stop limit missing_usage zero_usage missing_id",
            "INVALID": "truncated duplicate extra non_string blank overlong",
            "INCOMPLETE": "max_full max_partial continuation safety no_candidates multiple",
            "DENIED": "denied", "FAILED": "rate_limit unavailable wire", "TIMEOUT": "timeout",
        }
        expected = {name: status for status, group in states.items() for name in group.split()}
        faults = {"timeout": httpx.ReadTimeout(MARKERS), "wire": httpx.ReadError(MARKERS)}
        self.assertEqual(set(SDK_REPLIES), set(expected) - faults.keys())
        self.assertEqual(gemini.genai.__version__, "3.6.1")
        for name, status in expected.items():
            with self.subTest(reply=name):
                sent = []

                def answer(request):
                    sent.append(request)
                    if name in faults:
                        raise faults[name]
                    code, reply = SDK_REPLIES[name]
                    return httpx.Response(code, json=reply)

                wire = gemini.OneGeneration(MODEL, httpx.MockTransport(answer))
                with patch.object(gemini, "valid_status_pair", wraps=gemini.valid_status_pair) as validate:
                    receipt = gemini.generate(wire, FAKE_KEY)
                self.check_redacted(json.dumps(receipt).encode())
                self.assertEqual((wire.entries, wire.requests, len(sent), receipt["requests"]), (1, 1, 1, 1))
                request, = sent
                self.assertTrue(request.method == "POST" and str(request.url) == TARGET)
                body = json.dumps(json.loads(request.content), sort_keys=True)
                self.assertTrue(body == json.dumps(BODY, sort_keys=True))
                self.assertEqual(request.extensions["timeout"], dict.fromkeys(
                    ("connect", "read", "write", "pool"), 30.0))
                checked = status in ("OK", "INVALID")
                self.assertEqual(receipt["status"], status)
                stops = {"max_full": "MAX_TOKENS", "max_partial": "MAX_TOKENS",
                         "continuation": "CONTINUATION", "safety": "SAFETY"}
                self.assertEqual(receipt["finish_reason"], "STOP" if checked else stops.get(name))
                self.assertIs(receipt["schema_checked"], checked)
                self.assertIs(receipt["schema_valid"], status == "OK" if checked else None)
                self.assertEqual(validate.call_count, int(checked))
                if name == "missing_usage":
                    self.assertIsNone(receipt["usage"])
                if name == "zero_usage":
                    self.assertEqual(receipt["usage"]["total_tokens"], 0)
                if name == "missing_id":
                    self.assertIs(receipt["provider_id_present"], False)

    def test_redirect_cannot_resend(self):
        def redirect(request):
            return httpx.Response(307, headers={"Location": "https://example.invalid/"})

        wire = gemini.OneGeneration(MODEL, httpx.MockTransport(redirect))
        result = gemini.generate(wire, FAKE_KEY)
        self.check_redacted(json.dumps(result).encode())
        self.assertEqual((result["status"], wire.entries, result["requests"]), ("FAILED", 1, 1))
        self.assertIs(result["schema_checked"], False)
        self.assertIsNone(result["schema_valid"])

    def test_only_r1_can_reserve_before_dispatch(self):
        self.assertEqual(gemini.RESERVATION.name, "gemini-r1.attempt")
        marker = Path(self.enterContext(TemporaryDirectory())) / "fake.attempt"
        seen = []

        def answer(request):
            seen.append(marker.read_text().strip())
            raise httpx.ReadTimeout(MARKERS)

        self.enterContext(patch.object(gemini, "RESERVATION", marker))
        self.enterContext(patch.object(httpx, "HTTPTransport", return_value=httpx.MockTransport(answer)))
        flag = "--gemini-live-r1"
        os.environ.update(GEMINI_MODEL=MODEL, GEMINI_API_KEY=FAKE_KEY)
        for flags in (["--gemini-live"], [flag, "--trace-local"], [flag, "--trace-failure"]):
            with patch.object(sys, "argv", ["m13", *flags]), self.assertRaises(SystemExit) as stop:
                cli.main()
            self.assertNotEqual(stop.exception.code, 0)
            self.assertFalse(marker.exists() or seen)
        for expected in ("TIMEOUT", "BLOCKED"):
            output = StringIO()
            os.environ.update(GEMINI_MODEL=MODEL, GEMINI_API_KEY=FAKE_KEY)
            with patch.object(sys, "argv", ["m13", flag]), redirect_stdout(output):
                self.assertNotEqual(cli.main(), 0)
            self.check_redacted(output.getvalue().encode())
            receipt = json.loads(output.getvalue())
            self.assertEqual(receipt["status"], expected)
            self.assertIs(receipt["schema_checked"], False)
            self.assertIsNone(receipt["schema_valid"])
            self.assertEqual(receipt["requests"], int(expected == "TIMEOUT"))
            if expected == "TIMEOUT":
                self.assertEqual(receipt["attempt"], 1)
                self.assertEqual(receipt["max_output_tokens"], 16_384)
                self.assertEqual(receipt["model"], MODEL)
                self.assertEqual(receipt["prompt_version"], "status-v1")
                self.assertEqual(seen, [receipt["call_id"]])
            self.assertEqual(seen, [marker.read_text().strip()])
