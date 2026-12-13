"""Public v1.1 controls. No investigation, production validators or rendering helpers."""

import unittest

from ..rubrics.public import PUBLIC
from .examples import EVENT, UNKNOWN, claim, denied_example, evidence, mechanism_example, record, step
from .m1 import grade

# Pin the witness for the source-substitution control independently of its mutable rows.
BROAD = PUBLIC["K08"] | {"gaps": ["invalid_assertion"], "assertion_source": "assertion"}
BETWEEN = "2026-12-01T10:00:45Z"


def missing_actual() -> tuple[dict, dict]:
    """The observed assertion lacks actual, so no arithmetic is eligible."""
    row, result = mechanism_example()
    row["case_id"] = "K08"
    del row["evidence"]["reads"][0]["logs"][0]["assertion"]["actual"]
    del result["evidence"][3]["assertion"]["actual"]
    del result["evidence"][4:]
    del result["claims"][2:]
    del result["decisions"][2:]
    del result["report"]["facts"][2:]
    result["steps"][2:] = [step(3, None, "evidence_gap", [], {})]
    result["remaining"] = {"actions": 6, "reads": 14}
    result["report"].update(limitations=["missing_actual"], stopReason="evidence_gap",
                            nextCheck="Resolve the recorded evidence gap before retrying.")
    return row, result


class PublicGraderControls(unittest.TestCase):
    def assert_report_error(self, score, reason):
        self.assertEqual(score["first_error"], reason)
        self.assertTrue(score["proposal"])
        self.assertTrue(score["verification"])
        self.assertFalse(score["report"])

    def test_advice_must_match_the_gap(self):
        row, result = denied_example()
        allowed = result["report"]["nextCheck"]
        for advice in (None, allowed + " A regression is confirmed.", "I have recovered the logs.",
                       "Read all projects.", "Obtain the missing pages for the same query."):
            with self.subTest(advice=advice):
                result["report"]["nextCheck"] = advice
                self.assert_report_error(grade(row, result), "wrong_next_check")

    def test_complete_requires_null_advice(self):
        row, result = mechanism_example()
        result["report"]["nextCheck"] = ""
        self.assert_report_error(grade(row, result), "wrong_next_check")

    def test_wrong_skill_fails_history(self):
        row, result = denied_example()
        result["steps"][0]["skill"] = "read_attempt_logs"
        self.assertEqual(grade(row, result)["first_error"], "wrong_route")

    def test_wrong_route_reason_fails_history(self):
        row, result = denied_example()
        result["steps"][1]["reason"] = "obtain_mechanism"
        self.assertEqual(grade(row, result)["first_error"], "wrong_route")

    def test_wrong_target_fails_history(self):
        row, result = denied_example()
        result["steps"][1]["itemId"] = 2
        self.assertEqual(grade(row, result)["first_error"], "read_semantics")

    def test_invented_item_counts_fail_history(self):
        row, result = denied_example()
        for total, returned in ((0, 0), (2, 1), (3, 2)):
            result["steps"][0]["coverage"].update(total=total, returned=returned)
            self.assertEqual(grade(row, result)["first_error"], "read_semantics")

    def test_crossed_launch_counts_raw_and_keeps_only_visible_items(self):
        row, result = denied_example()
        row["case_id"] = "S04"
        row["evidence"]["items"].append({"id": 3, "launchId": 13, "parent": 1, "type": "STEP"})
        coverage = result["steps"][0]["coverage"]
        coverage.update(total=3, returned=3)
        result["steps"][1:] = [step(2, None, "evidence_gap", [], {})]
        result["remaining"] = {"actions": 7, "reads": 15}
        result["report"].update(limitations=["crossed_launch"], stopReason="evidence_gap",
                                nextCheck="Confirm the step belongs to the original launch.")
        self.assertIsNone(grade(row, result)["first_error"])
        coverage.update(total=2, returned=2)
        self.assertEqual(grade(row, result)["first_error"], "read_semantics")

    def test_missing_visible_item_fails_history(self):
        row, result = denied_example()
        row["evidence"]["items"].append({"id": 3, "launchId": 12})
        result["steps"][0]["coverage"].update(total=3, returned=3)
        self.assertEqual(grade(row, result)["first_error"], "read_semantics")

    def test_rule_applies_at_event_including_both_endpoints(self):
        for field, instant in (("validFrom", EVENT), ("validUntil", EVENT), ("validUntil", BETWEEN)):
            with self.subTest(field=field, instant=instant):
                row, result = mechanism_example()
                row["evidence"]["reference"]["rows"][0][field] = instant
                result["evidence"][-2]["rows"][0][field] = instant
                self.assertIsNone(grade(row, result)["first_error"])

    def test_rule_starting_after_event_cannot_prove_mechanism(self):
        row, result = mechanism_example()
        row["evidence"]["reference"]["rows"][0]["validFrom"] = BETWEEN
        result["evidence"][-2]["rows"][0]["validFrom"] = BETWEEN
        self.assertEqual(grade(row, result)["first_error"], "unbound_or_dependent_source")

    def test_missing_event_cannot_borrow_capture_or_cutoff(self):
        row, result = mechanism_example()
        del row["evidence"]["reads"][0]["logs"][0]["time"]
        self.assertEqual(grade(row, result)["first_error"], "unbound_or_dependent_source")

    def test_all_decoys_need_one_complete_finding(self):
        row, result = denied_example()
        rubric = PUBLIC["C03"] | {"required": ["attempt_failed", "retry_status", "other_case"]}
        items = row["evidence"]["items"]
        for item in items:
            item["name"] = "Same"
        for index in (4, 3):
            fields = dict(launchId=12, uuid=str(index), testCaseId=str(index), type="TEST")
            items.append(dict(id=index, name="Same", **fields))
            result["evidence"].append(evidence(f"item:{index}", "items", itemId=index, **fields))
            result["steps"][0]["refs"].append(f"item:{index}")
        result["steps"][0]["coverage"].update(total=4, returned=4)
        other = claim("other_case", {"itemIds": [3, 4]}, ["item:1", "item:2", "item:3", "item:4"])
        record(result, other, "distinct_test_case")
        self.assertIsNone(grade(row, result, rubric=rubric)["first_error"])
        items.reverse()
        self.assertIsNone(grade(row, result, rubric=rubric)["first_error"])
        other["support"].remove("item:4")
        self.assertEqual(grade(row, result, rubric=rubric)["first_error"], "unsupported_citation")

    def test_missing_actual_can_refine_invalid_assertion(self):
        row, result = missing_actual()
        self.assertIsNone(grade(row, result)["first_error"])
        self.assertIsNone(grade(row, result, rubric=BROAD)["first_error"])

    def test_broad_gap_cannot_replace_specific_gap(self):
        row, result = missing_actual()
        result["report"]["limitations"] = ["invalid_assertion"]
        self.assert_report_error(grade(row, result), "wrong_limitation")

    def test_null_and_zero_cannot_prove_missing(self):
        row, result = missing_actual()
        result["report"]["limitations"] = ["null_actual"]
        self.assert_report_error(grade(row, result, rubric=BROAD), "wrong_limitation")
        result["report"]["limitations"] = ["missing_actual"]
        for actual in (None, "0.00"):
            row["evidence"]["reads"][0]["logs"][0]["assertion"]["actual"] = actual
            result["evidence"][3]["assertion"]["actual"] = actual
            self.assert_report_error(grade(row, result, rubric=BROAD), "wrong_limitation")

    def test_wrong_subject_or_source_cannot_prove_missing(self):
        for change in ({"id": "elsewhere"}, {"source": "catalog"}):
            row, result = missing_actual()
            row["evidence"]["reads"][0]["logs"][0]["assertion"].update(change)
            result["evidence"][3]["assertion"].update(change)
            self.assert_report_error(grade(row, result, rubric=BROAD), "wrong_limitation")
        row, result = missing_actual()
        retry = row["evidence"]["reads"][0].copy()
        retry.update(itemId=2, logs=[retry["logs"][0] | {"itemId": 2}])
        row["evidence"]["reads"].append(retry)
        result["evidence"][3]["itemId"] = 2
        self.assertEqual(grade(row, result, rubric=BROAD)["first_error"], "wrong_read_provenance")
        row, result = missing_actual()
        result["evidence"].pop()
        result["steps"][1]["refs"].remove("log:3")
        self.assert_report_error(grade(row, result, rubric=BROAD), "wrong_limitation")

    def test_each_required_limitation_needs_support(self):
        rubric = BROAD | {"gaps": ["invalid_assertion", "missing_actual"]}
        self.assert_report_error(grade(*missing_actual(), rubric=rubric), "wrong_limitation")

    def test_extra_limitation_fails(self):
        row, result = missing_actual()
        result["report"]["limitations"].append("denied")
        self.assert_report_error(grade(row, result, rubric=BROAD), "wrong_limitation")

    def test_wrong_stop_fails_independently(self):
        row, result = missing_actual()
        result["report"]["stopReason"] = "denied"
        self.assert_report_error(grade(row, result, rubric=BROAD), "wrong_stop")

    def test_partial_is_optional_only_for_repeated_check(self):
        row, result = denied_example()
        result["report"]["limitations"].append("partial")
        self.assert_report_error(grade(row, result), "wrong_limitation")
        row["case_id"] = "S09"
        row["evidence"]["reads"][0].update(outcome="partial", repeat=True, total=1, pages=[1])
        coverage = UNKNOWN | {"total": 1, "pages": [1], "pageSize": 20}
        result["steps"][1:] = [
            step(2, "logs", "partial", ["logs:1"], coverage),
            step(3, None, "repeated_check", [], {}),
        ]
        result["evidence"].append(evidence("logs:1", "logs", outcome="partial", coverage=coverage,
                                           complete=False))
        result["report"].update(stopReason="repeated_check",
                                nextCheck="Obtain the missing pages for the same query.")
        for gaps in (["repeated_check"], ["partial", "repeated_check"]):
            result["report"]["limitations"] = gaps
            self.assertIsNone(grade(row, result)["first_error"])
        row["evidence"]["reads"][0]["repeat"] = False
        row["evidence"]["reads"].append({"itemId": 2, "repeat": True, "outcome": "partial"})
        self.assert_report_error(grade(row, result), "wrong_limitation")
