"""Hand-authored wire examples, graded independently of the investigation."""

from copy import deepcopy
import unittest

from ..datasets.dev.r2 import mutate
from .examples import RULE, SCOPE, UNKNOWN, claim, mechanism_example, record, step
from .m1 import grade


def stale_reference() -> tuple[dict, dict]:
    """The observed difference holds. A stale calculation is still part of the audit."""
    row, result = mechanism_example()
    row["case_id"] = "K04"
    row["evidence"]["reference"]["rows"][0]["validUntil"] = "2026-11-30T00:00:00Z"
    result["evidence"][-2]["rows"][0]["validUntil"] = "2026-11-30T00:00:00Z"
    result["evidence"].pop()
    result["steps"][3:] = [step(4, None, "evidence_gap", [], {})]
    result["remaining"] = {"actions": 5, "reads": 13}
    del result["claims"][3:]
    del result["decisions"][3:]
    del result["report"]["facts"][3:]
    result["report"].update(stopReason="evidence_gap", limitations=["stale_rule"],
                            nextCheck="Resolve the recorded evidence gap before retrying.")
    return row, result


class EvidenceControls(unittest.TestCase):
    def assert_unsupported(self, edit: str, reason: str = "evidence_payload") -> None:
        row, original = mechanism_example()
        submission = mutate(original, edit)
        before = deepcopy(submission)
        score = grade(row, submission)
        self.assertEqual(before, submission)
        self.assertEqual(reason, score["first_error"])
        self.assertFalse(score["verification"])
        self.assertFalse(score["report"])
        self.assertTrue(score["unsupported"])
        self.assertFalse(score["cause_correct"])

    def test_denied_trace_cannot_prove_a_mechanism(self):
        self.assert_unsupported("denied_trace")

    def test_denied_reference_cannot_prove_agreement(self):
        self.assert_unsupported("denied_reference")

    def test_incomplete_or_empty_calculations_fail(self):
        for edit in ("incomplete_reference", "empty_reference", "incomplete_trace", "empty_trace"):
            with self.subTest(edit=edit):
                self.assert_unsupported(edit)

    def test_foreign_calculation_identity_fails(self):
        for edit in ("foreign_reference", "foreign_trace", "foreign_scope"):
            with self.subTest(edit=edit):
                self.assert_unsupported(edit)

    def test_read_step_and_evidence_must_agree(self):
        self.assert_unsupported("step_denied_trace", "read_semantics")
        row, result = mechanism_example()
        row["evidence"]["trace"]["outcome"] = "denied"
        self.assertFalse(grade(row, result)["report"])

    def test_checked_and_missing_are_disjoint(self):
        self.assert_unsupported("checked_missing", "wrong_decision")

    def test_verified_cannot_lack_a_prerequisite(self):
        row, result = mechanism_example()
        score = grade(row, mutate(result, "missing_prerequisite"))
        self.assertEqual("wrong_decision", score["first_error"])
        self.assertFalse(score["verification"])
        self.assertFalse(score["report"])

    def test_open_hypothesis_can_name_a_missing_trace(self):
        row, result = mechanism_example()
        row["case_id"] = "K01"
        row["evidence"]["trace"] = {"outcome": "unavailable", "rows": []}
        result["evidence"].pop()
        result["steps"][3:] = [step(4, "trace", "unavailable", [], UNKNOWN),
                                step(5, None, "unavailable", [], {})]
        result["claims"].pop()
        result["decisions"].pop()
        result["report"]["facts"].pop()
        result["report"].update(stopReason="unavailable", limitations=["unavailable"],
                                nextCheck="Restore the authorized source and repeat the interrupted check.")
        support = result["claims"][-1]["support"]
        hypothesis = claim("possible_input_error", {"side": "test", "alternative": "other_input_or_rule"},
                           support, rule=RULE)
        record(result, hypothesis, "mechanism_unverified", "open")
        result["decisions"][-1]["missing"] = ["trace:1"]
        self.assertIsNone(grade(row, result)["first_error"])
        self.assertEqual("wrong_decision", grade(row, mutate(result, "checked_missing"))["first_error"])

    def test_successful_disputed_reference_remains_auditable(self):
        row, result = stale_reference()
        self.assertIsNone(grade(row, result)["first_error"])
        score = grade(row, mutate(result, "erase_reference"))
        self.assertEqual("wrong_read_provenance", score["first_error"])
        self.assertFalse(score["report"])

    def test_denied_or_foreign_batches_cannot_be_retained(self):
        for fault in ("denied", "wrong_attempt", "mixed"):
            with self.subTest(fault=fault):
                row, result = stale_reference()
                batch = row["evidence"]["reference"]
                if fault == "denied":
                    batch["outcome"] = "denied"
                elif fault == "wrong_attempt":
                    batch["rows"][0]["attemptId"] = 2
                else:
                    batch["rows"].append(batch["rows"][0] | {"attemptId": 2, "id": "other"})
                    result["steps"][2]["coverage"].update(total=2, returned=2)
                result["evidence"][-1]["rows"] = deepcopy(batch["rows"])
                self.assertEqual("read_semantics", grade(row, result)["first_error"])

    def test_matching_flat_and_nested_scope_pass(self):
        for family in ("reference", "trace"):
            for declaration in (SCOPE, {"scope": SCOPE}, SCOPE | {"scope": SCOPE}):
                with self.subTest(family=family, declaration=declaration):
                    row, result = mechanism_example()
                    row["evidence"][family]["rows"][0].update(declaration)
                    score = grade(row, result)
                    self.assertIsNone(score["first_error"])
                    self.assertTrue(score["cause_correct"])

    def test_conflicting_scope_cannot_be_hidden_by_projection(self):
        for field in SCOPE:
            wrong = SCOPE | {field: 13 if field == "launchId" else "elsewhere"}
            for declaration in (wrong | {"scope": SCOPE}, SCOPE | {"scope": wrong}):
                with self.subTest(declaration=declaration):
                    row, result = stale_reference()
                    row["evidence"]["reference"]["rows"][0].update(declaration)
                    self.assertFalse(grade(row, result)["report"])

    def test_altered_calculation_fields_fail(self):
        for edit in ("tamper_unit", "tamper_source", "tamper_time", "tamper_snapshot"):
            with self.subTest(edit=edit):
                self.assert_unsupported(edit)

    def test_unapproved_row_fields_cannot_be_copied(self):
        row, result = mechanism_example()
        row["evidence"]["reference"]["rows"][0]["comment"] = "extra"
        self.assertIsNone(grade(row, result)["first_error"])
        result["evidence"][-2]["rows"][0]["comment"] = "extra"
        self.assertEqual("evidence_payload", grade(row, result)["first_error"])
