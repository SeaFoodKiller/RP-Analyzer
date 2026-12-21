"""Accounting and attribution controls, independent of submitted service data."""

import copy
import unittest

from .grade import belongs_to_attempt, score
from .study import reconcile, summarize_events
from .test_grade import PACK, control


def inventory() -> tuple[list, list, dict]:
    plan, trials, references = [], [], {}
    for number in range(12):
        event, family = str(number), "J03" if number < 6 else "J19"
        for variant in ("rich", "limited"):
            example = event + variant
            for arm in "AB":
                obligation = dict(example=example, arm=arm, rep=1)
                plan.append(obligation | dict(family=family, event=event, variant=variant))
                trial, ref = control()
                trial.update(obligation, execution=example+arm, report_version="report"+example+arm,
                             mode="replay_service", model_mode="off")
                ref["scenarios"] = ["LAB"]
                trials.append(trial)
                references[example] = ref
    return plan, trials, references


class Accounting(unittest.TestCase):
    def test_require_exact_plan_and_distinct_executions(self):
        plan, trials, refs = inventory()
        self.assertEqual(len(reconcile(plan, trials, refs)), 48)
        for changed in (trials[:-1], trials + trials[-1:], [trials[1], *trials[1:]]):
            with self.assertRaisesRegex(ValueError, "duplicate trial"):
                reconcile(plan, changed, refs)
        for field in ("execution", "report_version"):
            changed = copy.deepcopy(trials)
            changed[0][field] = changed[1][field]
            with self.assertRaisesRegex(ValueError, "reused service artifact"):
                reconcile(plan, changed, refs)

    def test_metadata_leak_and_other_attempt_block(self):
        plan, trials, refs = inventory()
        trials[0]["visible"]["scenario"] = "Example 01: expected ACCEPTED"
        with self.assertRaisesRegex(ValueError, "unreviewed title"):
            reconcile(plan, trials, refs)
        trials[0]["visible"]["scenario"] = "LAB"
        trials[0]["visible"]["fragments"][0]["answer"] = 1
        with self.assertRaisesRegex(ValueError, "metadata leak"):
            reconcile(plan, trials, refs)
        self.assertTrue(belongs_to_attempt("item:7:page:2:log:13", 3, {"7": 4, "4": 3}))
        self.assertFalse(belongs_to_attempt("item:7:page:2:log:13", 3, {"7": 4, "4": 7}))
        self.assertFalse(belongs_to_attempt("item:7:page:2:log:13", 3, {"7": 4}))

    def test_variants_and_repetitions_do_not_inflate_events(self):
        plan, trials, refs = inventory()
        results = {k: {"strict": 0} for k in reconcile(plan, trials, refs)}
        results["0rich", "B", 1]["strict"] = 1
        results["6limited", "A", 1]["strict"] = 1
        summary = summarize_events(plan, results)
        self.assertEqual(summary["strata"]["all"]["delta"], 0)
        self.assertEqual(summary["strata"]["all"]["ties"], 10)
        plan.append(plan[1] | dict(rep=2))
        results["0rich", "B", 2] = {"strict": 0}
        summary = summarize_events(plan, results)
        self.assertEqual(summary["strata"]["J03"]["delta"], .25 / 6)
        self.assertEqual(summary["strata"]["J19"]["delta"], -.5 / 6)

    def test_failed_execution_zero_and_missing_receipt_blocked(self):
        trial, ref = control()
        trial.update(published=None, readback=None, report_version=None)
        with self.assertRaisesRegex(ValueError, "unverifiable trial"):
            score(trial, ref, PACK)
        trial["terminal_status"] = "TIMEOUT"
        receipt, detail = score(trial, ref, PACK)
        self.assertEqual((receipt["strict"], detail["tp"], detail["fn"]), (0, 0, 5))
        self.assertIsNone(receipt["projection_sha256"])
