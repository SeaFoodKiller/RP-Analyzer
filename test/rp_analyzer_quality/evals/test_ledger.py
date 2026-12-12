"""Negative controls for trial integrity, independent of the application."""

import unittest

from .ledger import planned_keys, ratio, reconcile, semantic_record, summarize


class LedgerControls(unittest.TestCase):
    def setUp(self):
        self.plan = planned_keys(["example"])
        self.trials = [dict(key=key, state="completed", has_report=True) for key in self.plan]

    def test_removed_trial_does_not_change_denominator(self):
        counts = reconcile(self.plan, self.trials[:1])
        self.assertEqual((counts["planned"], counts["missing"], counts["valid"]), (2, 1, False))

    def test_duplicate_is_not_a_replacement(self):
        counts = reconcile(self.plan, self.trials[:1] * 2)
        self.assertEqual((counts["duplicate"], counts["missing"], counts["valid"]), (1, 1, False))

    def test_empty_suite_cannot_pass(self):
        with self.assertRaises(ValueError):
            planned_keys([])
        with self.assertRaises(ValueError):
            reconcile([], [])

    def test_timeout_and_failed_submission_are_counted(self):
        for state, trial in zip(("timeout", "failed"), self.trials):
            trial.update(state=state, has_report=False, semantic_hash=None, ms=1, reads=0,
                         violations=[], score=dict(proposal=False, verification=False, report=False,
                         first_error=state, confirmed=False, unsupported=False, decisive=False,
                         missed=False, justified_stop=False, solvable=False, over_refusal=False,
                         cause_correct=None))
        summary = summarize(self.plan, self.trials)
        self.assertEqual(summary["trials"]["no_report"], 2)
        self.assertEqual(summary["metrics"]["task_success"], "0/2")
        self.assertEqual(summary["status"], "FAILED")
        self.assertEqual(ratio(0, 0), "N/A")

    def test_only_measurements_and_run_identity_can_change(self):
        def sample(identity):
            return {"request": {"investigationId": identity, "cutoff": "10:01"},
                    "steps": [{"requestId": identity + "-1", "reason": "scope"}]}
        first = semantic_record(sample("one"))
        second = sample("two")
        second["telemetry"] = {"elapsed": 1}
        self.assertEqual(first, semantic_record(second))
        second["request"]["cutoff"] = "10:02"
        self.assertNotEqual(first, semantic_record(second))
        second = sample("two")
        second["steps"][0]["reason"] = "other"
        self.assertNotEqual(first, semantic_record(second))
