"""Small controls for the regression gate itself. These never count as Analyzer methods."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test.rp_analyzer_quality.evals import checks
from .regression import GROUPS, count_groups


def pass_case():
    pass


def fail_case():
    raise AssertionError("controlled failure")


def skip_case():
    raise unittest.SkipTest("controlled skip")


def fixture(name, action=pass_case):
    case = unittest.FunctionTestCase(action)
    case.id = lambda: name
    return case


class RegressionGate(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.destination = Path(directory) / "methods.json"
        self.history = {label: [label] for label in GROUPS}
        self.suites = {label: unittest.TestSuite([fixture(label)]) for label in GROUPS}

    def run_groups(self) -> tuple[int, dict]:
        with (patch.object(checks, "required_groups", return_value=self.suites),
              redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):
            status = checks.main(self.destination)
        return status, json.loads(self.destination.read_bytes())

    def test_addition_keeps_all_historical_methods(self):
        self.suites["runner"].addTest(fixture("extra"))
        status, methods = self.run_groups()
        self.assertEqual(0, status)
        self.assertEqual(1, count_groups(methods, self.history)["runner"]["added"])

    def test_absent_group_fails_even_when_all_remaining_methods_pass(self):
        del self.suites["contract"]
        status, methods = self.run_groups()
        self.assertNotEqual(0, status)
        with self.assertRaisesRegex(ValueError, "group"):
            count_groups(methods, self.history)

    def test_empty_group_fails(self):
        self.suites["producer"] = unittest.TestSuite()
        self.assertNotEqual(0, self.run_groups()[0])

    def test_failed_method_fails_but_later_groups_still_run(self):
        self.suites["unit"] = unittest.TestSuite([fixture("unit", fail_case)])
        status, methods = self.run_groups()
        self.assertNotEqual(0, status)
        self.assertEqual(["unit"], methods["unit"]["failed"])
        self.assertEqual(["runner"], methods["runner"]["passed"])

    def test_skip_is_not_a_pass(self):
        self.suites["system"] = unittest.TestSuite([fixture("system", skip_case)])
        status, methods = self.run_groups()
        self.assertNotEqual(0, status)
        self.assertEqual(["system"], methods["system"]["skipped"])

    def test_error_cannot_be_reported_as_an_assertion_failure(self):
        def broken_method():
            raise RuntimeError("controlled error")

        self.suites["contract"] = unittest.TestSuite([fixture("contract", broken_method)])
        status, methods = self.run_groups()
        self.assertNotEqual(0, status)
        self.assertEqual(["contract"], methods["contract"]["errors"])
        self.assertEqual([], methods["contract"]["failed"])

    def test_two_failed_subtests_count_as_one_failed_method(self):
        class TwoFailures(unittest.TestCase):
            def runTest(self):
                for n in range(2):
                    with self.subTest(n=n):
                        self.fail("controlled subtest")

        case = TwoFailures()
        self.suites["unit"] = unittest.TestSuite([case])
        status, methods = self.run_groups()
        self.assertNotEqual(0, status)
        self.assertEqual([case.id()], methods["unit"]["failed"])

    def test_equal_total_cannot_cover_a_replaced_method(self):
        self.suites["grader"] = unittest.TestSuite([fixture("substitute")])
        status, methods = self.run_groups()
        self.assertEqual(0, status)
        with self.assertRaisesRegex(ValueError, "missing FIX-03"):
            count_groups(methods, self.history)

    def test_execution_substitution_fails_even_when_all_methods_report_success(self):
        suite = self.suites["unit"]
        suite.addTest(fixture("second"))
        repeated = unittest.TestSuite([fixture("unit"), fixture("unit")])
        with patch.object(suite, "run", repeated.run):
            self.assertNotEqual(0, self.run_groups()[0])


if __name__ == "__main__":
    unittest.main()
