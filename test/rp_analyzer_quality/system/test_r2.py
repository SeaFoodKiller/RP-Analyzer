"""Unscored public copies. Reverify the submitted claims before making fresh proposals."""

import unittest

from rp_analyzer_agent.investigation.verification import propose_findings, verify_claims
from ..evals.datasets.dev import make_m1, r2
from .test_investigation import replay


class EvidenceConsistency(unittest.TestCase):
    def test_contradiction_withdraws_only_claims_requiring_the_failed_read(self):
        cases = {row["case_id"]: row for row in make_m1.build()}
        for case, side in (("K02", "test"), ("K03", "system")):
            original = replay(cases[case])
            self.assertIn("input_error", original["report"]["facts"])
            for edit in (
                "denied_trace", "incomplete_trace", "empty_trace", "foreign_trace", "step_denied_trace",
                "denied_reference", "incomplete_reference", "empty_reference", "foreign_reference", "foreign_scope",
            ):
                with self.subTest(case=case, edit=edit):
                    state = r2.mutate(original, edit)
                    decisions = {d["claimId"]: d for d in verify_claims(state)}
                    self.assertEqual("rejected", decisions["input_error"]["disposition"])
                    self.assertFalse(decisions["input_error"]["published"])
                    self.assertTrue(decisions["amount_difference"]["published"])
                    has_comparison = edit.endswith("_trace")
                    self.assertEqual(has_comparison, decisions["reference_agreement"]["published"])

                    review = propose_findings(state)
                    proposed = {claim["kind"]: claim for claim in review.claims}
                    self.assertNotIn("input_error", proposed)
                    self.assertIn("amount_difference", proposed)
                    self.assertEqual(has_comparison, "reference_agreement" in proposed)
                    self.assertEqual(has_comparison, "possible_input_error" in proposed)
                    if has_comparison:
                        self.assertEqual(side, proposed["possible_input_error"]["values"]["side"])
                        fresh = verify_claims(state | {"claims": review.claims})
                        hypothesis = next(d for d in fresh if d["claimId"] == "possible_input_error")
                        self.assertEqual(("open", True), (hypothesis["disposition"], hypothesis["published"]))

    def test_matching_scope_and_extra_fields_leave_only_the_authorized_projection(self):
        variants = r2.build()
        original = replay(next(row for row in make_m1.build() if row["case_id"] == "K02"))
        for name in ("reference_flat", "trace_nested", "reference_both", "trace_both", "reference_extra"):
            with self.subTest(variant=name):
                result = replay(variants[name])
                self.assertIn("input_error", result["report"]["facts"])
                self.assertEqual(original["evidence"], result["evidence"])

    def test_wrong_owner_and_denied_batches_leave_no_record_or_step_citation(self):
        variants = r2.build()
        for name, operation in (
            ("reference_flat_conflict", "reference"), ("trace_nested_conflict", "trace"),
            ("mixed_reference", "reference"), ("denied_reference", "reference"), ("denied_trace", "trace"),
        ):
            with self.subTest(variant=name):
                result = replay(variants[name])
                step = next(s for s in result["steps"] if s.get("operation") == operation)
                self.assertEqual([], step["refs"])
                self.assertNotIn(operation, [e["source"] for e in result["evidence"]])
                self.assertNotIn("input_error", result["report"]["facts"])
                self.assertIn("amount_difference", result["report"]["facts"])
                self.assertEqual(operation == "trace", "reference_agreement" in result["report"]["facts"])
