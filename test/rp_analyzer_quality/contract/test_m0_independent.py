"""M0-03 test-r1. Public development checks only. See M0_CASES.md."""

import unittest
from decimal import ROUND_HALF_EVEN, Decimal

from labs.m0.evidence import load_fixture, replay


class WorkedExamples(unittest.TestCase):
    """Independent arithmetic for the two public traces, outside the probe."""

    @staticmethod
    def amount(adjustment):
        return (Decimal("125400.00") + Decimal(adjustment)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_EVEN
        )

    def test_d01_replace_only_the_test_input(self):
        reference = Decimal(12_540_000 + 0).scaleb(-2)
        expected, actual = self.amount("50.00"), self.amount("0.00")
        self.assertEqual(expected - actual, Decimal("50.00"))
        self.assertEqual(reference, actual)
        self.assertEqual(self.amount("0.00") - actual, Decimal("0.00"))

    def test_d02_replace_only_the_system_input(self):
        reference = Decimal(12_540_000 + 5_000).scaleb(-2)
        expected, actual = self.amount("50.00"), self.amount("0.00")
        self.assertEqual(expected - actual, Decimal("50.00"))
        self.assertEqual(reference, expected)
        self.assertEqual(expected - self.amount("50.00"), Decimal("0.00"))


class PublicReplay(unittest.TestCase):
    """Mutate one fresh fixture per trial. Expected facts come from test-r1."""

    def setUp(self):
        self.data = load_fixture()
        self.log = self.data["logs"][-1]
        self.assertion = self.log["assertion"]

    def assert_no_observation(self, status, reason=None):
        result = replay(self.data)
        self.assertEqual(result["status"], status)
        self.assertIsNone(result["delta"])
        self.assertIsNone(result["agreement"])
        self.assertEqual(result["action"], "stop")
        self.assertEqual(result["reason"], reason or status)

    def assert_bound(self, *, agreement=True, action="check_source"):
        result = replay(self.data)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["attempt"], 101)
        self.assertEqual(result["step"], 111)
        self.assertEqual(result["log"], 521)
        self.assertEqual(result["assertion"], "settle-1")
        self.assertEqual(result["observed"], self.log["time"])
        self.assertEqual(result["captured"], self.data["source"]["capturedAt"])
        self.assertEqual(result["cutoff"], self.data["target"]["cutoff"])
        if agreement:
            self.assertEqual(result["reference"], "125400.00")
        self.assertEqual(result["delta"], "+50.00")
        self.assertIs(result["agreement"], agreement)
        self.assertEqual(result["action"], action)
        return result["reason"]

    def test_d03_source_denied_after_comparison(self):
        self.data["access"]["permitted"] = False
        self.assertEqual(self.assert_bound(action="stop"), "permission")

    # Read failures here precede A. The source examples in M0_CASES.md
    # illustrate the separate case of a failed check after A and B.
    def test_d03_denied_log_read(self):
        self.data["read"]["outcome"] = "denied"
        self.assert_no_observation("denied")

    def test_d04_complete_empty_log_read(self):
        self.data["logs"] = []
        self.data["read"]["total"] = 0
        self.data["read"]["pages"] = [1]
        self.assert_no_observation("empty")

    def test_d05_inconsistent_empty_page_count(self):
        self.data["logs"] = []
        self.data["read"]["total"] = 0
        self.assert_no_observation("partial")

    def test_d05_incomplete_first_page(self):
        self.data["read"]["pages"] = [1]
        self.data["logs"] = self.data["logs"][:20]
        self.assert_no_observation("partial")

    def test_d05_empty_page_with_unseen_members(self):
        self.data["read"]["pages"] = [1]
        self.data["logs"] = []
        self.assert_no_observation("partial")

    def test_d06_passing_retry_log_in_place_of_failure(self):
        self.log["item"] = 102
        self.assert_no_observation("invalid", "identity")

    def test_d06_step_belongs_to_retry(self):
        self.data["items"][-1]["parent"] = 102
        self.assert_no_observation("invalid", "identity")

    def test_d06_attempt_unknown(self):
        self.data["target"]["attemptId"] = 999
        self.assert_no_observation("invalid", "identity")

    def test_d07_ambiguous_execution(self):
        self.data["items"].append(dict(self.data["items"][0]))
        self.assert_no_observation("invalid", "identity")

    def test_d07_ambiguous_assertion(self):
        duplicate = dict(self.assertion, actual="125401.00")
        self.data["logs"][-2]["assertion"] = duplicate
        self.assert_no_observation("invalid", "identity")

    def test_d08_stale_version(self):
        self.data["rule"]["version"] = "old"
        self.assertEqual(self.assert_bound(agreement=None, action="stop"), "reference")

    def test_d09_shared_calculation(self):
        self.data["rule"]["independent"] = False
        self.assertEqual(self.assert_bound(agreement=None, action="stop"), "reference")

    def test_d10_zero_actual(self):
        self.assertion["actual"] = "0.00"
        result = replay(self.data)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["delta"], "+125450.00")
        self.assertIs(result["agreement"], False)

    def test_d11_null_actual(self):
        self.assertion["actual"] = None
        self.assert_no_observation("invalid", "amount")

    def test_d12_missing_actual(self):
        del self.assertion["actual"]
        self.assert_no_observation("invalid", "amount")

    def test_d13_no_budget_after_comparison(self):
        self.data["access"]["budget"] = 0
        self.assertEqual(self.assert_bound(action="stop"), "budget")

    def test_d14_timeout(self):
        self.data["read"]["outcome"] = "timeout"
        self.assert_no_observation("timeout")

    def test_d14_unavailable(self):
        self.data["read"]["outcome"] = "unavailable"
        self.assert_no_observation("unavailable")

    def test_d15_wrong_project(self):
        self.data["target"]["project"] = "another-project"
        self.assert_no_observation("invalid", "identity")

    def test_d15_late_observation(self):
        self.log["time"] = "2026-12-01T10:01:01Z"
        self.assert_no_observation("invalid", "cutoff")

    def test_d16_reordered_attempts(self):
        self.data["items"].reverse()
        self.assertEqual(self.assert_bound(), "unresolved_source")

    def test_d16_reconstruct_failed_attempt(self):
        self.assertEqual(self.data["target"]["attemptId"], 101)
        members = {row["id"]: row for row in self.data["items"]}
        target = self.data["target"]
        for field in ("instance", "project", "environment", "launchId", "launchUuid"):
            self.assertEqual(target[field], self.data["source"][field])
        self.assertEqual(members[101]["uuid"], target["attemptUuid"])
        self.assertEqual(members[101]["launchId"], target["launchId"])
        self.assertEqual(members[101]["status"], "FAILED")
        self.assertEqual(members[102]["retries"][0]["uuid"], target["attemptUuid"])
        self.assertEqual(members[103]["name"], members[101]["name"])
        self.assertEqual(members[102]["status"], "PASSED")
        self.assertEqual(members[111]["parent"], 101)
        self.assertEqual(self.data["read"]["pageSize"], 20)
        self.assertEqual(self.data["read"]["pages"], [1, 2])
        self.assertEqual(len(self.data["logs"]), 21)
        self.assertEqual(self.log["id"], 521)
        self.assertEqual(self.log["item"], 111)
        self.assertLessEqual(self.log["time"], target["cutoff"])
        self.assertLessEqual(target["cutoff"], self.data["source"]["capturedAt"])
        self.assertEqual(self.assertion["id"], "settle-1")
        self.assertEqual(self.assertion["currency"], "USD")
        self.assertEqual(self.assertion["expected"], "125450.00")
        self.assertEqual(self.assertion["actual"], "125400.00")
        # Independently check the public reference using whole cents.
        rule = self.data["rule"]
        self.assertEqual(int(rule["units"]), 2508)
        self.assertEqual(Decimal(rule["unitValue"]), Decimal("50.00"))
        cents = int(rule["units"]) * int(Decimal(rule["unitValue"]) * 100)
        self.assertEqual(cents, 12_540_000)
        self.assertEqual(cents, Decimal(self.assertion["actual"]) * 100)
        self.assertEqual(self.assert_bound(), "unresolved_source")
