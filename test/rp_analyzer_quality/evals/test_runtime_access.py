"""M2.0 controls for package acquisition and public evaluation setup."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import isolated, m1, offline, runner
from .datasets.dev.make_m1 import build
from .rubrics.public import PUBLIC
from .test_runner import evaluation


class RuntimeAccess(unittest.TestCase):
    def test_missing_or_ambiguous_index_cannot_fall_back_to_pip_defaults(self):
        for index in ("", "http://untrusted.invalid", "https://one.invalid https://two.invalid"):
            with (self.subTest(index=index), patch.dict(os.environ, RP_PIP_INDEX_URL=index),
                  patch.object(offline, "export_requirements") as export):
                with self.assertRaisesRegex(ValueError, "RP_PIP_INDEX_URL"):
                    offline.prepare(Path())
                export.assert_not_called()

    def test_only_pinned_wheels_from_one_explicit_index_without_inherited_config(self):
        selected = "https://approved.invalid/simple"
        ambient = {"PIP_EXTRA_INDEX_URL": "https://other.invalid", "PIP_FIND_LINKS": "/unapproved",
                   "PIP_INDEX_URL": "https://other.invalid", "RP_PIP_INDEX_URL": selected}
        with (patch.dict(os.environ, ambient), patch.object(offline, "export_requirements"),
              patch.object(subprocess, "run") as run):
            run.return_value.returncode = 1
            with self.assertRaisesRegex(offline.BuildFailed, "dependency_download"):
                offline.prepare(Path())
            self.assertEqual(run.call_count, 2)  # venv then one download, no retry against a second index
            command, env = run.call_args.args[0], run.call_args.kwargs["env"]
            self.assertEqual({k: v for k, v in env.items() if k.startswith("PIP_")},
                             {"PIP_INDEX_URL": selected, "PIP_CONFIG_FILE": os.devnull})
            self.assertTrue({"--require-hashes", "--no-deps", "--only-binary=:all:"} <= set(command))
            self.assertNotIn(selected, command)

    def test_unapproved_build_backend_stops_before_any_subprocess(self):
        with (TemporaryDirectory() as folder, patch.object(offline, "ROOT", Path(folder)),
              patch.object(offline, "UV", ["uv"]), patch.object(subprocess, "run") as start):
            (Path(folder) / "pyproject.toml").write_text('[build-system]\nbuild-backend="other"')
            with self.assertRaisesRegex(offline.BuildFailed, "unexpected_backend"):
                offline.prepare_candidate(Path(folder), public_dev=True)
            start.assert_not_called()

    def test_other_lanes_get_neither_linux_access_nor_an_in_checkout_install(self):
        expected = "linux_public_only" if sys.platform == "linux" else "build_inside_checkout"
        with patch.object(offline, "UV", ["uv"]), patch.object(subprocess, "run") as start:
            with self.assertRaisesRegex(offline.IsolationUnavailable, expected):
                offline.prepare_candidate(offline.ROOT)
            start.assert_not_called()

    def test_preflight_requires_both_denial_and_a_successful_worker(self):
        with (patch.object(isolated, "isolated_command"),
              patch.object(subprocess, "run") as probe):
            for code, label in ((11, "file_readable"), (12, "socket_allowed"),
                                (21, "landlock_unavailable"), (0, "preflight_failed")):
                probe.return_value = subprocess.CompletedProcess([], code, stdout="")
                with self.assertRaisesRegex(offline.IsolationUnavailable, label):
                    isolated.preflight(Path(), isolated.BRIDGE)

    def test_failed_setup_or_grading_preserves_denominator_and_safe_exit(self):
        for error, reason, code in (
            (offline.BuildFailed("offline_build"), "offline_build", 3),
            (offline.IsolationUnavailable("worker_preflight_failed"), "worker_preflight_failed", 5),
            (RuntimeError("grader private details"), "RuntimeError", 3),
        ):
            with (patch.object(m1, "evaluation_inputs", return_value=()),
                  patch.object(runner, "evaluate", side_effect=error)):
                result = m1.run(evaluation())
                self.assertEqual((result["reason"], result["scored"], result["blocked"],
                                  m1.EXIT[result["status"]]), (reason, 0, 52, code))

    def test_missing_build_launcher_cannot_be_treated_as_a_build_failure_or_retry(self):
        with (TemporaryDirectory() as folder, patch.object(offline, "UV", ["uv"]),
              patch.object(subprocess, "run", side_effect=FileNotFoundError) as launch):
            with self.assertRaisesRegex(offline.IsolationUnavailable, "build_launcher_unavailable"):
                offline.prepare_candidate(Path(folder), public_dev=True)
            launch.assert_called_once()

    def test_grading_exception_keeps_public_attempts_without_substitute_scores(self):
        from ..system.test_r1 import run_in_process

        def interrupted_grade(row, result, **evidence):
            if row["case_id"] == "C03":
                raise RuntimeError("synthetic grader detail")
            return runner.grade(row, result, **evidence)

        with (TemporaryDirectory() as folder, patch.object(runner, "run_candidate", run_in_process),
              patch.object(runner, "candidate_revision", return_value="unit")):
            output = Path(folder) / "interrupted"
            summary = runner._run_assigned(Path(), build(), PUBLIC, {"split": "dev", "candidate": "unit"},
                                           output, interrupted_grade)
            self.assertEqual((m1.EXIT[summary["status"]], summary["reason"]), (3, "grader_failed"))
            self.assertEqual((summary["trials"]["started"], summary["reads"]), (52, 122))
            self.assertEqual((summary["scored"], summary["unscored"]), (50, 2))
            self.assertNotIn("metrics", summary)
            text = (output / "trials.jsonl").read_text()
            self.assertNotIn("synthetic grader detail", text + json.dumps(summary))
            trials = [json.loads(line) for line in text.splitlines()]
            self.assertEqual(len(trials), 52)
            for trial in trials:
                self.assertTrue(trial["has_report"])
                self.assertEqual(trial["score"] is None, trial["key"][0] == "C03")
