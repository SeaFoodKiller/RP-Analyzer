"""M0-01 additional public checks for the limits of the offline read."""

import unittest

from labs.m0.evidence import load_fixture, replay


class EvidenceControls(unittest.TestCase):
    def test_incomplete_scan_cannot_prove_absence(self):
        for change in ({"pages": [1]}, {"pages": [2, 2]}, {"limit": 20}, {"total": 22}):
            with self.subTest(change=change):
                data = load_fixture()
                data["read"].update(change)
                self.assertEqual(replay(data)["status"], "partial")
        data = load_fixture()
        del data["read"]["total"]
        self.assertEqual(replay(data)["status"], "partial")
        data = load_fixture()
        data["logs"][0] = data["logs"][1]
        self.assertEqual(replay(data)["status"], "partial")

    def test_input_binding_and_applicability(self):
        for change in ({"snapshot": "other"}, {"attemptId": 102}, {"currency": "EUR"},
                       {"origin": "assertion"}, {"effectiveUntil": "2026-12-01T10:00:29Z"}):
            with self.subTest(change=change):
                data = load_fixture()
                data["rule"].update(change)
                result = replay(data)
                self.assertEqual(result["delta"], "+50.00")
                self.assertIsNone(result["agreement"])
                self.assertEqual(result["reason"], "reference")

    def test_amount_quality(self):
        data = load_fixture()
        assertion = data["logs"][-1]["assertion"]
        del assertion["expected"]
        self.assertEqual(replay(data)["detail"], "expected_missing")
        assertion["expected"] = None
        self.assertEqual(replay(data)["detail"], "expected_null")
        for value in (1.1, "NaN", "125450.001", "1e3"):
            assertion["expected"] = value
            self.assertEqual(replay(data)["reason"], "amount")
        assertion.update(expected="125450.00", currency="EUR")
        self.assertEqual(replay(data)["reason"], "currency")

    def test_scope_and_cutoff(self):
        for change in ({"attemptUuid": "101"}, {"attemptId": 102}, {"attemptId": 103},
                       {"attemptId": "101"}, {"launchId": 62}, {"environment": "other"}):
            with self.subTest(change=change):
                data = load_fixture()
                data["target"].update(change)
                self.assertEqual(replay(data)["reason"], "identity")
        data = load_fixture()
        data["source"]["capturedAt"] = "2026-12-01T10:00:45Z"
        self.assertEqual(replay(data)["reason"], "cutoff")

    def test_stop_when_permission_or_untried_check_is_missing(self):
        data = load_fixture()
        data["access"]["tried"] = True
        self.assertEqual(replay(data)["reason"], "exhausted")
        del data["access"]
        result = replay(data)
        self.assertEqual(result["reason"], "permission")
        self.assertEqual(result["action"], "stop")
        self.assertTrue(result["agreement"])
