"""Run separately in the locked base environment. All transports here are mocks."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

import httpx

from . import gemini
from .samples import FAKE_KEY, SAMPLE, SCRIPTED_RESPONSES, SENTINELS

MODEL = "gemini-2.5-flash"


class GeminiBudget(unittest.TestCase):
    def test_sdk_sends_only_the_synthetic_request_and_never_retries(self):
        self.assertEqual(gemini.genai.__version__, "3.6.1")
        continuation = {"candidates": [{"finishReason": "CONTINUATION", "continuationToken": "YQ=="}]}
        for reply, status in (
            (httpx.Response(200, json=SCRIPTED_RESPONSES["success"][0]), "OK"),
            (httpx.Response(200, json=continuation), "INCOMPLETE"),
            (httpx.Response(503, json={"error": {"message": SENTINELS["error"]}}), "FAILED"),
            (httpx.Response(307, headers={"Location": "https://example.invalid/"}), "FAILED"),
            (httpx.ReadTimeout(SENTINELS["error"]), "TIMEOUT"),
        ):
            with self.subTest(status=status):
                received = []

                def respond(request):
                    received.append(request)
                    if isinstance(reply, Exception):
                        raise reply
                    return reply

                transport = gemini.OneGeneration(MODEL, httpx.MockTransport(respond))
                receipt = gemini.generate(transport, FAKE_KEY)
                self.assertEqual((transport.entries, len(received), receipt["requests"]), (1, 1, 1))
                self.assertEqual(receipt["status"], status)
                request, = received
                self.assertEqual(request.method, "POST")
                self.assertEqual(str(request.url), "https://generativelanguage.googleapis.com/"
                                 f"v1beta/models/{MODEL}:generateContent")
                self.assertEqual(request.extensions["timeout"], dict.fromkeys(
                    ("connect", "read", "write", "pool"), 30.0))
                body = json.loads(request.content)
                self.assertEqual(set(body), {"contents", "generationConfig"})
                self.assertEqual(body["contents"], [{"parts": [{"text": gemini.PROMPT}], "role": "user"}])
                self.assertIn(SAMPLE, gemini.PROMPT)
                config = body["generationConfig"]
                self.assertEqual(config["maxOutputTokens"], 256)
                self.assertEqual(config["responseMimeType"], "application/json")
                self.assertEqual(set(config["responseJsonSchema"]["properties"]), {"expected", "actual"})
                for marker in SENTINELS.values():
                    self.assertNotIn(marker, json.dumps(receipt))
                    self.assertNotIn(marker.encode(), request.content)

    def test_second_entry_and_untrusted_target_cannot_reach_the_wire(self):
        seen = []

        def respond(request):
            seen.append(request)
            return httpx.Response(200, json=SCRIPTED_RESPONSES["success"][0])

        wire = httpx.MockTransport(respond)
        transport = gemini.OneGeneration(MODEL, wire)
        self.assertEqual(gemini.generate(transport, FAKE_KEY)["requests"], 1)
        with self.assertRaises(ValueError):
            transport.handle_request(seen[0])
        with self.assertRaises(ValueError):
            gemini.OneGeneration(MODEL, wire).handle_request(httpx.Request("POST", "https://example.invalid"))
        with self.assertRaises(ValueError):
            gemini.OneGeneration(MODEL, wire).handle_request(httpx.Request("POST", seen[0].url, json={}))
        self.assertEqual(len(seen), 1)

    def test_reserved_attempt_cannot_be_reclaimed_after_failure(self):
        with TemporaryDirectory() as directory:
            marker = Path(directory) / "attempt"
            first = uuid4().hex
            gemini.reserve(marker, first)
            with self.assertRaises(FileExistsError):
                gemini.reserve(marker, uuid4().hex)
            self.assertEqual(marker.read_text().strip(), first)

    def test_schema_requires_exactly_two_short_nonblank_strings(self):
        self.assertTrue(gemini.valid_status_pair('{"expected":"a","actual":"b"}'))
        for text in ('[]', 'null', 'bad', '{"actual":"b"}', '{"expected":"a","actual":1}',
                     '{"expected":"","actual":"b"}', '{"expected":"a","actual":"b","extra":"c"}',
                     '{"expected":"a","actual":"b","actual":"c"}',
                     json.dumps({"actual": "x" * 65, "expected": "value"})):
            self.assertFalse(gemini.valid_status_pair(text))
