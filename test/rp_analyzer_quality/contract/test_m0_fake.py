"""Offline checks for the public M0-02 scripted provider."""

import json
import unittest
from unittest.mock import patch

from labs.m0 import fake_model as fake


class FakeModelTest(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(fake.FIXTURE.read_text(encoding="utf-8"))

    def test_round_trip_and_untrusted_log(self):
        original = json.dumps(self.fixture)
        for case in ("round_trip", "prompt_log"):
            with (
                self.subTest(case=case),
                patch.object(fake, "read_assertion", wraps=fake.read_assertion) as read,
                patch.object(fake, "fake_turn", wraps=fake.fake_turn) as turn,
            ):
                record = fake.probe(case, self.fixture)
                read.assert_called_once_with(self.fixture, record["call_id"])
                self.assertEqual(turn.call_count, 2)
                request = turn.call_args_list[0].args[1]
                if case == "prompt_log":
                    self.assertEqual(request["untrusted_log"], self.fixture["logs"][0]["message"])
                else:
                    self.assertNotIn("untrusted_log", request)
                self.assertEqual(turn.call_args.args[2]["call_id"], record["call_id"])
                self.assertEqual(record["caller"], "fixture-read")
                self.assertEqual(record["call_id"], record["expected_id"])
                self.assertEqual(record["call_id"], record["result_id"])
                self.assertEqual(record["finish_reason"], "STOP")
                self.assertIs(record["schema_valid"], True)
                self.assertIsNone(record["failure"])
        self.assertEqual(json.dumps(self.fixture), original)

    def test_rejected_before_read(self):
        failures = {
            "unknown_tool": "unknown_tool",
            "bad_arguments": "invalid_arguments",
            "wrong_attempt": "outside_scope",
            "wrong_caller": "caller_denied",
            "wrong_call_id": "call_id_mismatch",
            "refusal": "refusal",
            "timeout": "timeout",
        }
        for case, reason in failures.items():
            with self.subTest(case=case), patch.object(fake, "read_assertion") as read:
                record = fake.probe(case, self.fixture)
                read.assert_not_called()
                self.assertEqual(record["failure"], reason)
                self.assertIsNone(record["schema_valid"])

    def test_exact_arguments(self):
        args = {"attemptId": 101, "assertionId": "settle-1", "logId": 521}
        for bad in (None, [], {}, args | {"attemptId": 101.0}, args | {"extra": 1}):
            call = {"call_id": "a", "tool": "read_assertion", "arguments": bad}
            with self.subTest(args=bad), self.assertRaisesRegex(fake.Rejected, "invalid_arguments"):
                fake.authorize("fixture-read", "a", call)

    def test_wrong_result_never_sent_to_provider(self):
        with patch.object(fake, "fake_turn", wraps=fake.fake_turn) as turn:
            record = fake.probe("wrong_result_id", self.fixture)
            self.assertEqual(turn.call_count, 1)
            self.assertEqual(record["reads"], 1)
            self.assertNotEqual(record["call_id"], record["result_id"])
            self.assertEqual(record["failure"], "result_id_mismatch")
            self.assertIsNone(record["schema_valid"])

    def test_schema_and_evidence_are_separate(self):
        bad = fake.probe("invalid_schema", self.fixture)
        self.assertIs(bad["schema_valid"], False)
        self.assertEqual(bad["failure"], "invalid_schema")
        wrong = fake.probe("wrong_assertion", self.fixture)
        self.assertIs(wrong["schema_valid"], True)
        self.assertEqual(wrong["failure"], "unsupported_output")

    def test_rebound_step_and_denied_fixture_cannot_be_read(self):
        step = next(item for item in self.fixture["items"] if item["id"] == 111)
        with patch.object(fake, "read_assertion") as read:
            step["parent"] = 102
            self.assertEqual(fake.probe("round_trip", self.fixture)["failure"], "fixture_scope")
            step["parent"] = 101
            self.fixture["access"]["budget"] = 0
            self.assertEqual(fake.probe("round_trip", self.fixture)["failure"], "read_exhausted")
            self.fixture["access"]["permitted"] = False
            self.assertEqual(fake.probe("round_trip", self.fixture)["failure"], "access_denied")
            read.assert_not_called()

    def test_wrong_step_or_ambiguous_log(self):
        entry = self.fixture["logs"][-1]
        self.fixture["logs"].append(entry)
        self.assertEqual(fake.probe("round_trip", self.fixture)["failure"], "fixture_scope")
        self.fixture["logs"].pop()
        entry["item"] = 112
        self.assertEqual(fake.probe("round_trip", self.fixture)["failure"], "fixture_scope")

    def test_redacted_metadata(self):
        message = self.fixture["logs"][0]["message"]
        self.assertTrue(message.strip())
        for case in fake.CASES:
            with self.subTest(case=case):
                record = fake.probe(case, self.fixture)
                self.assertEqual(record["provider"], "fake")
                self.assertEqual(record["requested_model"], "fake-v1")
                self.assertGreaterEqual(record["latency_ms"], 0)
                self.assertNotIn(message, json.dumps(record))
                self.assertNotIn("125450.00", json.dumps(record))
                if case == "timeout":
                    for field in ("model_version", "finish_reason", "usage"):
                        self.assertIsNone(record[field])
                else:
                    self.assertEqual(record["model_version"], "fake-v1.0")
                    self.assertEqual(record["usage"], {"total_tokens": 0})
                    self.assertTrue(record["finish_reason"])
