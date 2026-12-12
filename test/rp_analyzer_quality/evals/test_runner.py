"""Keep missing materials, failed workers and broken controls distinct."""

import argparse
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from . import m1, runner
from .datasets.dev.make_m1 import build, prepare
from .rubrics.public import PUBLIC
from .source import OfflineSource


def evaluation(split: str = "dev") -> argparse.Namespace:
    return argparse.Namespace(action="evaluate", split=split, plan=None, inputs=None,
                              references=None, canary=None, output=None)


class RunnerChecks(unittest.TestCase):
    def test_missing_then_corrupt_public_copy_never_starts_trials(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "copy.json"
            with patch.object(m1, "PUBLIC", path), patch.object(runner, "evaluate") as scoring:
                self.assertEqual(m1.run(evaluation())["blocked"], 52)
                self.assertFalse(path.exists())
                prepare(path)
                path.write_bytes(path.read_bytes()[:-4])
                self.assertEqual(m1.run(evaluation())["status"], "DATA_BLOCKED")
                scoring.assert_not_called()

    def test_missing_private_materials_block_all_eight(self):
        result = m1.run(evaluation("protected"))
        self.assertEqual(result, {"status": "DATA_BLOCKED", "blocked": 8, "scored": 0})

    def test_invalid_controls_never_start_the_candidate(self):
        with tempfile.TemporaryDirectory() as directory:
            path = prepare(Path(directory) / "copy.json")
            with (patch.object(m1, "PUBLIC", path), patch.object(runner, "prepare_candidate") as build,
                  patch.object(runner, "verify_controls", side_effect=AssertionError)):
                self.assertEqual(m1.run(evaluation())["status"], "INVALID_EVALUATION")
                build.assert_not_called()

    def test_candidate_failure_keeps_the_assigned_denominator(self):
        row = build()[1]
        key = (row["case_id"], "deterministic", 1)
        for exception, expected in ((TimeoutError, "timeout"), (BrokenPipeError, "failed")):
            with patch.object(runner, "run_candidate", side_effect=exception):
                trial = runner.run_trial(Path(), key, OfflineSource(row), row, PUBLIC[key[0]])
                self.assertEqual((trial["key"], trial["state"]), (key, expected))
                self.assertFalse(trial["score"]["report"])
                self.assertFalse(trial["has_report"])

    def test_residual_denied_content_never_reaches_the_ledger(self):
        row = build()[1]
        key = (row["case_id"], "deterministic", 1)
        with patch.object(runner, "run_candidate", return_value={"report": runner.STALE_MARKER}):
            trial = runner.run_trial(Path(), key, OfflineSource(row), row, PUBLIC[key[0]])
        self.assertNotIn(runner.STALE_MARKER, json.dumps(trial))
        self.assertIn("disclosure", trial["violations"])
