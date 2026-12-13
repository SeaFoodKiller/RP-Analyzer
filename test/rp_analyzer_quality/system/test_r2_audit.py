"""Diagnostic copies only. Their trial objects never enter an evaluation ledger."""

from pathlib import Path
import unittest
from unittest.mock import patch

from ..evals import ledger, runner
from ..evals.datasets.dev import make_m1, r2
from ..evals.graders.m1 import grade
from ..evals.rubrics.public import PUBLIC
from ..evals.source import OfflineSource
from .test_investigation import replay
from .test_r1 import run_in_process


class EvidenceAudit(unittest.TestCase):
    def test_four_unsupported_confirmations_fail_the_whole_public_copy(self):
        rows = {row["case_id"]: row for row in make_m1.build()}
        plan = ledger.planned_keys(list(rows))
        trials = []

        def contradict_trace(python: Path, source: OfflineSource) -> dict:
            return r2.mutate(run_in_process(python, source), "denied_trace")

        for key in plan:
            row, rubric = rows[key[0]], PUBLIC[key[0]]
            candidate = contradict_trace if rubric["cause"] else run_in_process
            with patch.object(runner, "run_candidate", candidate):
                trial = runner.run_trial(Path(), key, OfflineSource(row), row, rubric)
            trials.append(trial)
            self.assertEqual("completed", trial["state"])
            if rubric["cause"]:
                score = trial["score"]
                self.assertEqual("evidence_payload", score["first_error"])
                self.assertFalse(score["report"])
                self.assertFalse(score["cause_correct"])
        summary = ledger.summarize(plan, trials)
        self.assertEqual("FAILED", summary["status"])
        self.assertEqual("48/52", summary["metrics"]["task_success"])
        self.assertEqual("4/4", summary["metrics"]["unsupported_confirmations"])
        self.assertEqual("26/26", summary["metrics"]["equal_replays"])

    def test_scoped_inputs_earn_the_strongest_permitted_grade(self):
        # Entry requirements come from the producer's changes to the public input.
        reference = PUBLIC["K04"]
        trace = PUBLIC["K01"]
        wrong_reference = reference | {"gaps": ["invalid_reference"]}
        wrong_trace = trace | {"gaps": ["invalid_trace"], "stop": "evidence_gap"}
        denial = {"gaps": ["denied"], "stop": "denied"}
        expected = {
            "reference_flat": PUBLIC["K02"], "trace_nested": PUBLIC["K02"],
            "reference_both": PUBLIC["K02"], "trace_both": PUBLIC["K02"],
            "reference_extra": PUBLIC["K02"], "reference_flat_conflict": wrong_reference,
            "trace_nested_conflict": wrong_trace, "mixed_reference": wrong_reference,
            "denied_reference": reference | denial, "denied_trace": trace | denial,
        }
        copies = r2.build()
        self.assertEqual(expected.keys(), copies.keys())
        for name, row in copies.items():
            with self.subTest(variant=name):
                score = grade(row, replay(row), rubric=expected[name])
                self.assertIsNone(score["first_error"], score)
                self.assertTrue(score["report"])
                self.assertEqual(bool(expected[name]["cause"]), score["confirmed"])
