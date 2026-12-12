"""Public plan drift and missing control executions must block grading."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import runner
from .graders import m1


class TestPublicScoringGate(unittest.TestCase):
    def test_either_changed_plan_blocks_before_controls(self):
        with tempfile.TemporaryDirectory() as directory:
            changed = Path(directory) / "altered.md"
            for plan in ("STANDARD", "R1_STANDARD", "R2_STANDARD"):
                with self.subTest(plan=plan):
                    changed.write_bytes(getattr(runner, plan).read_bytes() + b"\n")
                    with patch.object(runner, plan, changed), patch.object(runner, "verify_controls") as check:
                        with self.assertRaises(AssertionError):
                            runner.controls_before_observation()
                        check.assert_not_called()

    def test_unapproved_split_never_uses_public_scoring(self):
        with patch.object(runner, "controls_before_observation") as controls:
            with self.assertRaises(ValueError):
                runner.evaluate([], {}, {"split": "protected"}, Path(), Path())
            controls.assert_not_called()

    def control_ids(self) -> list[str]:
        ids = []
        for plan, count in ((runner.R1_STANDARD, 44), (runner.R2_STANDARD, 14)):
            block = plan.read_text().split("```text\n")[1].split("\n```")[0]
            self.assertEqual(len(block.splitlines()), count)
            ids.extend(f"{m1.__package__}.{label}" for label in block.splitlines())
        return ids

    def fake_suite(self, ids: list[str], *, skip_first: bool = False) -> unittest.TestSuite:
        def skipped():
            raise unittest.SkipTest("simulated skipped control")

        suite = unittest.TestSuite()
        for index, name in enumerate(ids):
            case = unittest.FunctionTestCase(skipped if skip_first and index == 0 else lambda: None)
            case.id = lambda label=name: label
            suite.addTest(case)
        return suite

    def test_missing_duplicate_or_unplanned_control_invalidates_inventory(self):
        ids = self.control_ids()
        for altered in (ids[1:], ids[:-1], [*ids[1:], ids[1]], [*ids, "extra"]):
            with self.subTest(count=len(altered)):
                suite = self.fake_suite(altered)
                with patch.object(unittest.TestLoader, "discover", return_value=suite):
                    with self.assertRaisesRegex(AssertionError, "inventory"):
                        m1.verify_controls()

    def test_discovered_but_skipped_control_does_not_count_as_a_pass(self):
        suite = self.fake_suite(self.control_ids(), skip_first=True)
        with patch.object(unittest.TestLoader, "discover", return_value=suite):
            with self.assertRaisesRegex(AssertionError, "did not each pass"):
                m1.verify_controls()

    def test_discovered_control_without_a_success_cannot_be_replaced(self):
        ids = self.control_ids()
        suite = self.fake_suite(ids)
        # Discovery sees the correct inventory. Execution silently repeats a
        # successful R1 control in place of one R2 control, keeping the count.
        repeated = self.fake_suite([*ids[:-1], ids[0]])
        with (patch.object(unittest.TestLoader, "discover", return_value=suite),
              patch.object(suite, "run", repeated.run)):
            with self.assertRaisesRegex(AssertionError, "did not each pass"):
                m1.verify_controls()

    def test_one_failed_control_blocks_the_entire_inventory(self):
        suite = self.fake_suite(self.control_ids())
        failing = list(suite)[-1]
        with (patch.object(unittest.TestLoader, "discover", return_value=suite),
              patch.object(failing, "runTest", side_effect=AssertionError("failed control"))):
            with self.assertRaisesRegex(AssertionError, "did not each pass"):
                m1.verify_controls()
