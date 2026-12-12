"""Run separately in the locked base environment. All transports here are mocks."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch
from uuid import uuid4

import httpx

from . import gemini
from .samples import FAKE_KEY, SAMPLE, SCRIPTED_RESPONSES, SENTINELS
from .samples_r1 import SDK_REPLIES

MODEL = "gemini-3.8-flash"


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
                self.assertEqual(config["maxOutputTokens"], 16_384)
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
                     '{"expected":" ","actual":"b"}', '{"expected":"","actual":"b"}',
                     '{"expected":"a","actual":"b","extra":"c"}',
                     '{"expected":"a","actual":"b","actual":"c"}',
                     json.dumps({"actual": "x" * 65, "expected": "value"})):
            self.assertFalse(gemini.valid_status_pair(text))

    def test_r1_rejects_other_limits_and_changed_requests(self):
        sent = []

        def receive(request):
            sent.append(request)
            return httpx.Response(200, json={})

        wire = httpx.MockTransport(receive)
        gemini.generate(gemini.OneGeneration(MODEL, wire), FAKE_KEY)
        original, = sent
        body = json.loads(original.content)
        for change in ({"maxOutputTokens": 256}, {"maxOutputTokens": 16_385},
                       {"maxOutputTokens": 16_384.0}, {"thinkingConfig": {}}):
            altered = body | {"generationConfig": body["generationConfig"] | change}
            guard = gemini.OneGeneration(MODEL, wire)
            with self.subTest(change=change), self.assertRaises(ValueError):
                guard.handle_request(httpx.Request("POST", original.url, json=altered))
            self.assertEqual(guard.requests, 0)
        with self.assertRaises(ValueError):
            other = original.url.copy_with(path="/v1beta/models/gemini-other:generateContent")
            gemini.OneGeneration("gemini-other", wire).handle_request(httpx.Request("POST", other, json=body))
        self.assertEqual(len(sent), 1)

        class ForbiddenWire(httpx.BaseTransport):
            def handle_request(self, request):
                raise AssertionError("Historical model reached a non-mock wire")

        legacy = "gemini-2.5-flash"
        guard = gemini.OneGeneration(legacy, ForbiddenWire())
        target = original.url.copy_with(path=f"/v1beta/models/{legacy}:generateContent")
        with self.assertRaises(ValueError):
            guard.handle_request(httpx.Request("POST", target, json=body))
        self.assertEqual(guard.requests, 0)

    def test_r1_distinguishes_unchecked_invalid_and_valid(self):
        for name, status, valid in (
            ("stop", "OK", True), ("truncated", "INVALID", False),
            ("max_full", "INCOMPLETE", None), ("max_partial", "INCOMPLETE", None),
            ("continuation", "INCOMPLETE", None), ("denied", "DENIED", None),
            ("rate_limit", "FAILED", None), ("unavailable", "FAILED", None),
        ):
            code, payload = SDK_REPLIES[name]
            wire = httpx.MockTransport(lambda request: httpx.Response(code, json=payload))
            guard = gemini.OneGeneration(MODEL, wire)
            with (self.subTest(name=name),
                  patch.object(gemini, "valid_status_pair", wraps=gemini.valid_status_pair) as validate):
                receipt = gemini.generate(guard, FAKE_KEY)
                self.assertEqual((guard.entries, receipt["requests"]), (1, 1))
                self.assertEqual(receipt["status"], status)
                self.assertIs(receipt["schema_checked"], valid is not None)
                self.assertIs(receipt["schema_valid"], valid)
                self.assertEqual(validate.call_count, int(valid is not None))

    def test_r1_reservation_allows_only_one_concurrent_sender(self):
        start = Barrier(2)
        sends = []

        def dispatch(request):
            sends.append(marker.read_text().strip())
            raise httpx.ReadTimeout(SENTINELS["error"])

        def contender():
            start.wait(timeout=5)
            return gemini.live_once(MODEL, FAKE_KEY)

        with TemporaryDirectory() as directory:
            marker = Path(directory) / "gemini-r1.attempt"
            # The real deadline is process-wide and only available on the main thread.
            with (patch.object(gemini, "RESERVATION", marker), patch.object(gemini, "signal"),
                  patch.object(httpx, "HTTPTransport", return_value=httpx.MockTransport(dispatch)),
                  ThreadPoolExecutor(max_workers=2) as pool):
                futures = [pool.submit(contender) for _ in range(2)]
                results = [future.result() for future in futures]
            self.assertCountEqual([r["status"] for r in results], ["TIMEOUT", "BLOCKED"])
            winner, = [r for r in results if r["requests"]]
            self.assertEqual(sends, [winner["call_id"]])
            self.assertEqual(marker.read_text().strip(), winner["call_id"])
            self.assertIs(winner["schema_checked"], False)
            self.assertIsNone(winner["schema_valid"])

    def test_r1_preflight_rejects_unapproved_model_and_missing_configuration(self):
        with (TemporaryDirectory() as directory,
              patch.object(gemini, "RESERVATION", Path(directory) / "attempt") as marker,
              patch.object(httpx, "HTTPTransport") as wire):
            for model, key in (("", FAKE_KEY), ("gemini-2.5-flash", FAKE_KEY),
                               ("models/" + MODEL, FAKE_KEY), (MODEL, ""), (MODEL, " ")):
                receipt = gemini.live_once(model, key)
                self.assertEqual((receipt["status"], receipt["requests"]), ("BLOCKED", 0))
                self.assertIs(receipt["schema_checked"], False)
                self.assertIsNone(receipt["schema_valid"])
            wire.assert_not_called()
            self.assertFalse(marker.exists())
