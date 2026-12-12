"""Public contrasts through the graph and the trial recorder, outside formal scoring."""

from dataclasses import asdict
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from rp_analyzer_agent import investigation
from rp_analyzer_agent.investigation import execution

from ..evals import ledger, m1, runner
from ..evals.datasets.dev import make_m1, r1
from ..evals.graders.m1 import grade
from ..evals.rubrics.public import PUBLIC
from ..evals.source import OfflineSource
from .test_investigation import replay


def run_in_process(python: Path, source: OfflineSource) -> dict:
    return investigation.investigate(source.request, evidence_source=source, limits=source.limits)


class RemediationChecks(unittest.TestCase):
    def test_wrong_batch_never_reaches_state_report_or_ledger(self):
        variants = r1.build()
        for name, marker in r1.MARKERS.items():
            with self.subTest(variant=name):
                row = variants[name]
                family = "reference" if name in ("foreign_reference", "foreign_project") else "trace"
                gap = "invalid_" + family
                # Reuse the frozen limited obligations for A alone or A+B with open C.
                limited = PUBLIC["K04" if family == "reference" else "K01"]
                obligations = limited | {"gaps": [gap], "stop": "evidence_gap"}
                adapter_reads, states = [], []
                read_inputs = execution.read_calculation_inputs
                verify = investigation.verify_claims

                def observe_read(*args, **kwargs):
                    read = read_inputs(*args, **kwargs)
                    adapter_reads.append(asdict(read))
                    return read

                def observe_review(state):
                    states.append(json.dumps(state))
                    return verify(state)

                with (patch.object(execution, "read_calculation_inputs", observe_read),
                      patch.object(investigation, "verify_claims", observe_review),
                      patch.object(runner, "run_candidate", run_in_process)):
                    trial = runner.run_trial(Path(), (name, "deterministic", 1),
                                             OfflineSource(row), row, obligations)
                self.assertIn(marker, json.dumps(row["evidence"][family]))
                self.assertTrue(states)
                self.assertEqual(adapter_reads[-1]["evidence"], [])
                self.assertNotIn(marker, json.dumps([adapter_reads, states, trial]))
                step = trial["result"]["steps"][-2]
                count = len(row["evidence"][family]["rows"])
                self.assertEqual((step["operation"], step["outcome"], step["refs"]), (family, "invalid", []))
                self.assertEqual((step["coverage"]["returned"], step["coverage"]["total"]), (count, count))
                self.assertEqual(step["charged"], {"actions": 1, "reads": 1})
                self.assertEqual(trial["reads"], len(obligations["operations"]))
                report = trial["result"]["report"]
                self.assertEqual(report["limitations"], [gap])
                self.assertNotIn("input_error", report["facts"])
                self.assertIsNone(trial["score"]["first_error"])

    def test_both_tampered_recommendations_fail_only_at_publication(self):
        def altered_report(python, source):
            result = run_in_process(python, source)
            result["report"]["nextCheck"] += " The cause has already been confirmed."
            return result

        row = next(r for r in make_m1.build() if r["case_id"] == "C03")
        plan = ledger.planned_keys(["C03"])
        with patch.object(runner, "run_candidate", altered_report):
            trials = [runner.run_trial(Path(), key, OfflineSource(row), row, PUBLIC["C03"])
                      for key in plan]
        for trial in trials:
            score = trial["score"]
            self.assertTrue(score["proposal"] and score["verification"])
            self.assertFalse(score["report"])
            self.assertEqual(score["first_error"], "wrong_next_check")
        summary = ledger.summarize(plan, trials)
        self.assertEqual(summary["metrics"]["task_success"], "0/2")
        self.assertEqual(summary["status"], "FAILED")

    def test_every_exclusion_survives_reordering_and_demo_rendering(self):
        row = r1.build()["multiple_decoys"]
        reports = []
        for _ in range(2):
            result = replay(row)
            self.assertIsNone(grade(row, result)["first_error"])
            demo = m1.demonstrate([row], ["C01"])["demonstrations"]["C01"]
            [exclusion] = [d for d in demo["decisions"] if d["claim"] == "other_case"]
            self.assertEqual(exclusion["values"], {"itemIds": [103, 104]})
            self.assertEqual(exclusion["refs"], ["item:101", "item:103", "item:104"])
            reports.append((result["claims"], result["decisions"], demo["report"]))
            row["evidence"]["items"].reverse()
        self.assertEqual(*reports)

    def test_rule_window_follows_the_assertion_event(self):
        variants = r1.build()
        for key in ("at_valid_from", "at_valid_until", "expires_before_cutoff"):
            row = variants[key]
            result = replay(row)
            self.assertIn("input_error", result["report"]["facts"])
            self.assertIsNone(grade(row, result)["first_error"])
        for key, gap in (("starts_after_event", "stale_rule"), ("missing_event_time", "invalid_time")):
            report = replay(variants[key])["report"]
            self.assertIn(gap, report["limitations"])
            self.assertNotIn("input_error", report["facts"])

    def test_trace_read_changes_only_the_supported_hypothesis(self):
        verify = investigation.verify_claims
        for row in (r for r in make_m1.build() if r["case_id"] in ("K01", "K02")):
            judgments = {}

            def observe_review(state):
                decisions = verify(state)
                judgments[state["steps"][-1]["operation"]] = {d["claimId"]: d for d in decisions}
                return decisions

            with patch.object(investigation, "verify_claims", observe_review):
                result = replay(row)
            before = judgments["reference"]["possible_input_error"]
            self.assertEqual(before["disposition"], "open")
            self.assertIn("reference:101", before["checked"])
            after = judgments["trace"]
            self.assertIn("reference_agreement", after)
            if row["case_id"] == "K01":
                self.assertEqual(before, after["possible_input_error"])
                self.assertNotIn("input_error", after)
                self.assertEqual(result["report"]["stopReason"], "unavailable")
            else:
                self.assertNotIn("possible_input_error", after)
                self.assertEqual(after["input_error"]["disposition"], "verified")
                self.assertIn("trace:101", after["input_error"]["checked"])
