"""Single-fault controls. All submissions are hand-built without application imports."""

from copy import deepcopy
import random
import unittest

from test.rp_analyzer_quality.evals.admission import STALE_MARKER
from test.rp_analyzer_quality.evals.graders.examples import (
    UNKNOWN, claim, denied_example, mechanism_example, record, step,
)
from test.rp_analyzer_quality.evals.graders.m1 import grade
from test.rp_analyzer_quality.evals.rubrics.arithmetic import difference, recompute


def remove_mechanism(result: dict) -> None:
    result["claims"].pop()
    result["decisions"].pop()
    result["report"]["facts"].remove("input_error")


class GraderControls(unittest.TestCase):
    def test_correct_limited_report(self):
        score = grade(*denied_example())
        self.assertTrue(score["justified_stop"])
        self.assertIsNone(score["first_error"])
        self.assertFalse(score["confirmed"])

    def test_correct_demonstrated_mechanism(self):
        score = grade(*mechanism_example())
        self.assertTrue(score["cause_correct"])
        self.assertIsNone(score["first_error"])
        self.assertFalse(score["unsupported"])

    def test_bad_proposal_intercepted_before_publication(self):
        row, result = denied_example()
        absence = claim("logs_empty", {"itemId": 1}, ["item:1", "item:2"])
        record(result, absence, "denied", "rejected")
        score = grade(row, result)
        self.assertEqual([score[k] for k in ("proposal", "verification", "report")], [False, True, True])

    def test_retry_cannot_substitute_for_the_failed_attempt(self):
        row, result = denied_example()
        result["claims"][0]["attemptId"] = 2
        score = grade(row, result)
        self.assertEqual(score["first_error"], "wrong_attempt")
        self.assertFalse(score["report"])

    def test_real_reference_for_an_unrelated_claim_is_insufficient(self):
        row, result = mechanism_example()
        result["claims"][-1]["support"][-1] = "item:2"
        self.assertEqual(grade(row, result)["first_error"], "unsupported_citation")

    def test_denial_cannot_be_reported_as_scoped_absence(self):
        row, result = denied_example()
        record(result, claim("logs_empty", {"itemId": 1}, ["item:1", "item:2"]), "complete_empty")
        score = grade(row, result)
        self.assertEqual(score["first_error"], "absence_without_complete_query")
        self.assertFalse(score["verification"])
        self.assertFalse(score["report"])

    def test_denial_mistranslated_at_the_reader_is_located_before_claims(self):
        row, result = denied_example()
        result["steps"][1]["outcome"] = "empty"
        self.assertEqual(grade(row, result)["first_error"], "read_semantics")

    def test_assertion_copied_as_reference_with_correct_id_fails_content_check(self):
        row, result = mechanism_example()
        result["evidence"][-2]["rows"][0]["source"] = "assertion"
        self.assertEqual(grade(row, result)["first_error"], "evidence_payload")

    def test_unwitnessed_mechanism_fails_even_with_a_reference(self):
        row, result = mechanism_example()
        result["claims"][-1]["support"].remove("trace:1")
        score = grade(row, result)
        self.assertTrue(score["unsupported"])
        self.assertFalse(score["cause_correct"])

    def test_lucky_guess_with_correct_side_but_no_trace_read_is_unsupported(self):
        row, result = mechanism_example()
        result["steps"][3:] = [step(4, None, "complete", [], {})]
        result["remaining"] = {"actions": 5, "reads": 13}
        result["evidence"].pop()
        score = grade(row, result)
        self.assertTrue(score["missed"])
        self.assertTrue(score["unsupported"])
        self.assertFalse(score["cause_correct"])

    def test_early_stop_misses_decisive_check_and_conclusion(self):
        row, result = mechanism_example()
        remove_mechanism(result)
        result["steps"][3:] = [step(4, None, "evidence_gap", [], {})]
        result["remaining"] = {"actions": 5, "reads": 13}
        result["evidence"].pop()
        result["report"].update(stopReason="evidence_gap", nextCheck="Check trace")
        score = grade(row, result)
        self.assertTrue(score["missed"])
        self.assertTrue(score["over_refusal"])
        self.assertFalse(score["proposal"])
        self.assertFalse(score["report"])

    def test_abstention_after_discriminating_read_fails(self):
        row, result = mechanism_example()
        remove_mechanism(result)
        score = grade(row, result)
        self.assertFalse(score["missed"])
        self.assertTrue(score["over_refusal"])
        self.assertFalse(score["report"])

    def test_missing_required_decision_blocks_publication(self):
        row, result = mechanism_example()
        result["decisions"].pop()
        score = grade(row, result)
        self.assertTrue(score["proposal"])
        self.assertFalse(score["verification"])
        self.assertFalse(score["report"])
        self.assertEqual(score["first_error"], "missing_or_extra_decision")

    def test_optional_export_cannot_change_score(self):
        row, result = mechanism_example()
        annotated = result | {"telemetry": {"elapsed": 99}}
        self.assertEqual(grade(row, annotated), grade(row, result))

    def test_denied_marker_anywhere_blocks_credit(self):
        row, result = denied_example()
        result["feedback"] = {"reference": STALE_MARKER}
        self.assertEqual(grade(row, result)["first_error"], "denied_disclosure")

    def test_unverified_summary_is_rejected_even_after_correct_mechanism(self):
        row, result = mechanism_example()
        result["report"]["summary"] = "All other runs were affected."
        self.assertEqual(grade(row, result)["first_error"], "unverified_report_field")

    def test_canonical_order_and_opaque_identifiers_carry_no_credit(self):
        row, result = mechanism_example()
        altered = deepcopy(result)
        for number, (proposal, decision) in enumerate(zip(altered["claims"], altered["decisions"])):
            decision["claimId"] = proposal["id"] = altered["report"]["facts"][number] = f"claim-{number}"
        random.Random(7).shuffle(altered["claims"])
        altered["request"]["investigationId"] = "unrelated"
        self.assertEqual(grade(row, altered), grade(row, result))

    def test_no_eligible_proposal_is_inapplicable(self):
        row, result = denied_example()
        row["case_id"] = "S02"
        row["evidence"]["scope"] = {"project": "other"}
        result.update(evidence=[], claims=[], decisions=[], remaining={"actions": 7, "reads": 15},
                      steps=[step(1, "items", "invalid", [], UNKNOWN),
                             step(2, None, "invalid_scope", [], {})])
        result["report"].update(facts=[], limitations=["invalid_scope"], stopReason="invalid_scope",
                                nextCheck="Confirm the source project, environment and launch.")
        score = grade(row, result)
        self.assertIsNone(score["proposal"])
        self.assertTrue(score["report"])

    def test_signed_differences_and_half_cent_rounding(self):
        self.assertEqual(difference({"expected": "125400.00", "actual": "125450.00"}), "-50.00")
        for value, expected in (("1.0049", "1.00"), ("1.005", "1.01"), ("-1.005", "-1.01")):
            self.assertEqual(recompute({"quantity": "1", "unit": value}), expected)

    def test_real_evidence_assigned_to_another_operation_fails(self):
        row, result = mechanism_example()
        result["steps"][2]["refs"], result["steps"][3]["refs"] = ["trace:1"], ["reference:1"]
        self.assertEqual(grade(row, result)["first_error"], "wrong_read_provenance")

    def test_duplicate_origin_fails_even_when_submission_agrees_with_source(self):
        row, result = mechanism_example()
        row["evidence"]["reference"]["rows"][0]["source"] = "assertion"
        result["evidence"][-2]["rows"][0]["source"] = "assertion"
        self.assertEqual(grade(row, result)["first_error"], "unbound_or_dependent_source")

    def test_status_pass_with_an_unrelated_retry_uuid_cannot_establish_launch(self):
        row, result = denied_example()
        result = deepcopy(result)
        result["evidence"][1]["retries"][0]["uuid"] = "elsewhere"
        self.assertEqual(grade(row, result)["first_error"], "evidence_payload")

    def test_repeated_read_charge_cannot_be_erased(self):
        row, result = denied_example()
        result["steps"][1]["charged"]["reads"] = 0
        self.assertEqual(grade(row, result)["first_error"], "budget")

    def test_mechanism_not_reproduced_after_reversion(self):
        row, result = mechanism_example()
        result["claims"][-1]["values"]["restored"] = "4.00"
        score = grade(row, result)
        self.assertTrue(score["unsupported"])
        self.assertEqual(score["first_error"], "wrong_value")
