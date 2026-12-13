"""Recheck an existing claim after a calculation record loses support."""

from copy import deepcopy
import unittest

from rp_analyzer_agent.investigation.verification import propose_findings, verify_claims
from .test_m1_amounts import AMOUNT_REQUEST, amount_source


class CalculationSupport(unittest.TestCase):
    def test_trace_must_be_complete_and_belong_to_the_cited_attempt(self):
        original = amount_source().run(AMOUNT_REQUEST)
        for change in (
            {"outcome": "denied"}, {"outcome": "empty"}, {"complete": False},
            {"id": "trace:8"}, {"itemId": 8}, {"attemptId": 8}, {"version": "old"},
            {"rows": []}, {"rows": [None]},
        ):
            with self.subTest(change=change):
                state = deepcopy(original)
                trace = next(e for e in state["evidence"] if e["source"] == "trace")
                trace.update(change)
                decisions = {d["claimId"]: d for d in verify_claims(state)}
                self.assertFalse(decisions["input_error"]["published"])
                self.assertTrue(decisions["reference_agreement"]["published"])
                self.assertIn("possible_input_error", [c["kind"] for c in propose_findings(state).claims])

    def test_reference_requires_one_matching_successful_read(self):
        original = amount_source().run(AMOUNT_REQUEST)
        for change in (
            {"refs": []}, {"outcome": "partial"}, {"itemId": 8},
            {"coverage": {"total": 2, "returned": 1}},
        ):
            with self.subTest(change=change):
                state = deepcopy(original)
                step = next(s for s in state["steps"] if s.get("operation") == "reference")
                step.update(change)
                decisions = {d["claimId"]: d for d in verify_claims(state)}
                self.assertTrue(decisions["amount_difference"]["published"])
                self.assertFalse(decisions["reference_agreement"]["published"])
                self.assertFalse(decisions["input_error"]["published"])
                self.assertIn("invalid_reference", propose_findings(state).gaps)

    def test_duplicate_trace_or_read_leaves_the_comparison_intact(self):
        original = amount_source().run(AMOUNT_REQUEST)
        for section, field in (("evidence", "source"), ("steps", "operation")):
            with self.subTest(section=section):
                state = deepcopy(original)
                trace = next(row for row in state[section] if row.get(field) == "trace")
                state[section].append(deepcopy(trace))
                decisions = {d["claimId"]: d for d in verify_claims(state)}
                self.assertTrue(decisions["reference_agreement"]["published"])
                self.assertFalse(decisions["input_error"]["published"])
                self.assertIn("invalid_trace", propose_findings(state).gaps)
