"""Recheck the original claims and decisions without repairing or rerunning the investigation."""

from copy import deepcopy
import unittest

from rp_analyzer_agent.investigation import investigate
from rp_analyzer_agent.investigation.verification import verify_claims
from ..evals.datasets.dev import make_m1
from ..evals.datasets.dev.closure import fix_inputs
from ..evals.datasets.dev.closure.fix_02_inputs import item_variants, log_variants, trace_before_reference
from ..evals.source import OfflineSource
from .test_amount_reads import restored
from .test_closure_evidence import republish


ATTEMPT = ["attempt_failed", "retry_status"]
STATUS = [*ATTEMPT, "other_case"]
COMPARISON = [*ATTEMPT, "amount_difference", "reference_agreement"]


def run_case(row: dict) -> dict:
    source = OfflineSource(row)
    return investigate(source.request, evidence_source=source, limits=source.limits)


class RestoredReads(unittest.TestCase):
    def setUp(self):
        self.cases = {row["case_id"]: row for row in make_m1.build()}

    def assert_retained_facts(self, state, expected):
        before = deepcopy(state)
        self.assertEqual(expected, [d["claimId"] for d in verify_claims(state) if d["published"]])
        report = republish(state)
        self.assertEqual(expected, report["facts"])
        self.assertEqual([], report["hypotheses"])
        self.assertEqual("evidence_gap", report["stopReason"])
        self.assertIn("unsupported_claim", report["limitations"])
        self.assertNotIn("denied", report["limitations"])
        self.assertEqual(before, state)

    def test_lost_log_read_withdraws_only_the_observation_or_absence(self):
        for case, facts, claim in (("C01", STATUS, "status_mismatch"), ("C02", ATTEMPT, "logs_empty")):
            original = run_case(self.cases[case])
            self.assertEqual([*facts, claim], republish(restored(original))["facts"])
            variants = log_variants(original)
            self.assertEqual({"denied", "unlinked", "uncharged", "missing_step"}, set(variants))
            for change, state in variants.items():
                with self.subTest(case=case, change=change):
                    self.assert_retained_facts(state, facts)

    def test_status_needs_the_bound_read_with_both_query_and_event(self):
        original = run_case(self.cases["C01"])
        for edit in (
            {"refs": ["logs:111"]}, {"refs": ["log:521"]}, {"itemId": 102}, {"attemptId": 102},
            {"scope": {}}, {"requestId": "foreign-2"}, {"step": 3}, {"action": "stop"},
            {"skill": "compare_reference"}, {"charged": {"actions": 0, "reads": 1}},
        ):
            with self.subTest(edit=edit):
                state = restored(original)
                state["steps"][1].update(edit)
                self.assert_retained_facts(state, STATUS)

    def test_partial_page_can_show_an_event_but_cannot_prove_absence(self):
        for case, facts in (("C01", [*STATUS, "status_mismatch"]), ("C02", ATTEMPT)):
            row = self.cases[case]
            row["evidence"]["reads"][0].update(outcome="partial", total=21)
            report = republish(restored(run_case(row)))
            self.assertEqual(facts, report["facts"])
            self.assertEqual("partial", report["stopReason"])
        denied = restored(run_case(self.cases["C03"]))
        self.assertIsNone(denied["steps"][1]["coverage"]["total"])
        self.assertEqual("denied", republish(denied)["stopReason"])

    def test_absence_requires_an_explicit_empty_first_page_on_the_step(self):
        original = run_case(self.cases["C02"])
        for edit in ({"pages": []}, {"pages": [True]}, {"total": None}, {"returned": False}):
            with self.subTest(edit=edit):
                state = restored(original)
                state["steps"][1]["coverage"].update(edit)
                self.assert_retained_facts(state, ATTEMPT)

    def test_incomplete_child_withdraws_all_dependent_amount_facts(self):
        for case in ("K02", "K03"):
            for change, state in item_variants(run_case(self.cases[case])).items():
                with self.subTest(case=case, change=change):
                    self.assert_retained_facts(state, ATTEMPT)

    def test_trace_before_reference_withdraws_only_the_confirmed_mechanism(self):
        for case, side in (("K02", "test"), ("K03", "system")):
            with self.subTest(case=case):
                original = run_case(self.cases[case])
                self.assertEqual([*COMPARISON, "input_error"], original["report"]["facts"])
                self.assertEqual(side, original["claims"][-1]["values"]["side"])
                self.assert_retained_facts(trace_before_reference(original), COMPARISON)

    def test_input_evidence_or_citation_order_does_not_change_execution_order(self):
        cases = fix_inputs.build()
        for case in ("K02", "K03"):
            original = run_case(cases[case, "two"])
            self.assertEqual(original["report"], run_case(cases[case, "two_reversed"])["report"])
            for field in ("evidence", "refs"):
                state = restored(original)
                values = state["evidence"] if field == "evidence" else state["steps"][1]["refs"]
                values.reverse()
                self.assertEqual(original["report"], republish(state))
