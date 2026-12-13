"""An amount needs every eligible log read and a citation to the observed event."""

from copy import deepcopy
import json
import unittest

from rp_analyzer_agent.investigation import investigate
from rp_analyzer_agent.investigation.verification import publish_report, verify_claims
from ..evals.datasets.dev.closure.fix_inputs import build
from ..evals.source import OfflineSource
from .test_m1_amounts import AMOUNT_REQUEST, amount_source


def restored(state: dict) -> dict:
    return json.loads(json.dumps(state))


class RestoredAmountReads(unittest.TestCase):
    def assert_only_attempt_facts(self, state):
        before = deepcopy(state)
        expected = ["attempt_failed", "retry_status"]
        published = [d["claimId"] for d in verify_claims(state) if d["published"]]
        self.assertEqual(expected, published)
        report = publish_report(state, [], "complete")
        self.assertEqual(expected, report["facts"])
        self.assertEqual([], report["hypotheses"])
        self.assertEqual("evidence_gap", report["stopReason"])
        self.assertIn("unsupported_claim", report["limitations"])
        self.assertEqual(before, state)

    def test_removed_or_substituted_event_loses_all_amount_claims(self):
        for side in ("test", "system"):
            source = amount_source(side)
            original = source.run(AMOUNT_REQUEST)
            for refs in (["logs:7"], ["log:9"], ["logs:7", "log:91"], ["logs:7", "log:9", "log:9"]):
                with self.subTest(side=side, refs=refs):
                    state = restored(original)
                    state["steps"][1]["refs"] = refs
                    self.assert_only_attempt_facts(state)
            self.assertEqual(4, len(source.calls))

    def test_inconsistent_or_unexecuted_log_step_cannot_fund_a_diagnosis(self):
        original = amount_source().run(AMOUNT_REQUEST)
        for edit in (
            {"action": "stop"}, {"operation": "items"}, {"skill": "compare_reference"},
            {"itemId": 8}, {"attemptId": 8}, {"requestId": "foreign-2"}, {"scope": {}},
            {"charged": {"reads": 0, "actions": 1}}, {"charged": {"reads": 1, "actions": 0}},
            {"charged": {"reads": True, "actions": 1}}, {"charged": {"reads": 1, "actions": 2}},
        ):
            with self.subTest(edit=edit):
                state = restored(original)
                state["steps"][1].update(edit)
                self.assert_only_attempt_facts(state)
        state = restored(original)
        state["steps"].append(deepcopy(state["steps"][1]))
        self.assert_only_attempt_facts(state)

    def test_unfunded_calculation_withdraws_only_dependent_facts(self):
        for operation in ("reference", "trace"):
            with self.subTest(operation=operation):
                state = restored(amount_source().run(AMOUNT_REQUEST))
                step = next(s for s in state["steps"] if s.get("operation") == operation)
                step["charged"]["reads"] = 0
                report = publish_report(state, [], "complete")
                self.assertIn("amount_difference", report["facts"])
                self.assertEqual(operation == "trace", "reference_agreement" in report["facts"])
                self.assertNotIn("input_error", report["facts"])

    def test_reordered_evidence_and_citations_preserve_a_valid_diagnosis(self):
        state = restored(amount_source().run(AMOUNT_REQUEST))
        state["evidence"].reverse()
        state["steps"][1]["refs"].reverse()
        self.assertEqual(state["report"], publish_report(state, [], "complete"))

    def test_empty_sibling_still_needs_its_own_query_and_charge(self):
        source = OfflineSource(build()["K02", "two"])
        state = investigate(source.request, evidence_source=source, limits=source.limits)
        self.assertEqual([("items", 101), ("logs", 111), ("logs", 112),
                          ("reference", 101), ("trace", 101)], source.calls)
        self.assertEqual(["logs:112"], state["steps"][2]["refs"])
        self.assertIn("input_error", publish_report(restored(state), [], "complete")["facts"])
        for edit in ({"refs": []}, {"refs": ["logs:112", "log:521"]}, {"action": "stop"},
                     {"charged": {"reads": 0, "actions": 0}}):
            with self.subTest(edit=edit):
                changed = restored(state)
                changed["steps"][2].update(edit)
                self.assert_only_attempt_facts(changed)
        for ref in ("item:112", "logs:112"):
            changed = restored(state)
            next(row for row in changed["evidence"] if row["id"] == ref)["attemptId"] = 102
            self.assert_only_attempt_facts(changed)


class ScopedOfflineReads(unittest.TestCase):
    def test_no_early_reference_duplicate_or_foreign_query(self):
        cases = build()
        for name, operation, target in (
            ("two", "reference", 101), ("two", "logs", 111), ("two", "logs", 101),
            ("two_launch", "logs", 112), ("two_launch", "reference", 101), ("two_retry", "logs", 112),
            ("two_budget", "logs", 112),
        ):
            with self.subTest(name=name, operation=operation, target=target):
                source = OfflineSource(cases["K03", name])
                source.read("items", 101)
                source.read("logs", 111)
                with self.assertRaises(PermissionError):
                    source.read(operation, target)

    def test_incomplete_second_page_cannot_authorize_a_calculation(self):
        for edit in ({"pages": [2]}, {"pageSize": 0}, {"outcome": "denied"}, {"outcome": "partial"}):
            with self.subTest(edit=edit):
                row = build()["K03", "two"]
                row["evidence"]["reads"][1].update(edit)
                source = OfflineSource(row)
                source.read("items", 101)
                source.read("logs", 111)
                source.read("logs", 112)
                with self.assertRaises(PermissionError):
                    source.read("reference", 101)
