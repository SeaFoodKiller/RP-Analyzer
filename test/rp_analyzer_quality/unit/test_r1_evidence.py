"""Tiny offline checks for input ownership, excluded cases and publication."""

import json
import unittest

from rp_analyzer_agent.investigation.execution import read_calculation_inputs
from rp_analyzer_agent.investigation.verification import publish_report, verify_claims
from test.rp_analyzer_quality.unit.test_m1_amounts import AMOUNT_REQUEST, amount_source
from test.rp_analyzer_quality.unit.test_m1_reads import OfflineSource, REQUEST, SCOPE


class CalculationOwnership(unittest.TestCase):
    def test_attempt_only_request_uses_the_bound_log_assertion(self):
        request = REQUEST | {"rule": "synthetic-amount-v1"}
        self.assertIn("input_error", amount_source().run(request)["report"]["facts"])
        source = amount_source()
        source.reads["reference"]["rows"][0].update(assertionId="different", id="foreign-record")
        result = source.run(request)
        self.assertEqual(["invalid_reference"], result["report"]["limitations"])
        self.assertIn("amount_difference", result["report"]["facts"])
        self.assertNotIn(("trace", 7), source.calls)
        self.assertNotIn("foreign-record", json.dumps(result))

    def test_read_cannot_take_its_assertion_id_from_the_untrusted_row(self):
        source = amount_source()
        payload = source.read("reference", 7)
        provenance = dict(source="reference", scope=SCOPE, attemptId=7,
                          capturedAt=payload["capturedAt"], version="m1.v1", eventTime=None, redacted=True)
        request = REQUEST | {"rule": "synthetic-amount-v1"}
        rejected = read_calculation_inputs(payload, provenance, request)
        self.assertEqual(("invalid_reference",), rejected.gaps)
        self.assertEqual([], rejected.evidence)
        accepted = read_calculation_inputs(payload, provenance, request, bound_assertion_id="sum")
        self.assertEqual("complete", accepted.outcome)

    def test_mixed_trace_keeps_counts_and_comparison_without_a_unique_mechanism(self):
        for change in (
            {"attemptId": 7.0}, {"attemptId": 8}, {"assertionId": " "}, {"assertionId": "other"},
            {"instance": "different"}, {"project": "other"}, {"environment": "other"},
            {"launchId": 5}, {"scope": SCOPE | {"launchId": 5}}, {"scope": None},
        ):
            with self.subTest(change=change):
                source = amount_source()
                rows = source.reads["trace"]["rows"]
                rows.append(rows[0] | change | {"id": "foreign-record"})
                result = source.run(AMOUNT_REQUEST)
                step = result["steps"][-2]
                self.assertEqual("invalid", step["outcome"])
                self.assertEqual([], step["refs"])
                self.assertEqual(2, step["coverage"]["returned"])
                self.assertEqual({"actions": 1, "reads": 1}, step["charged"])
                self.assertNotIn("foreign-record", json.dumps(result))
                report = result["report"]
                self.assertEqual(["invalid_trace"], report["limitations"])
                self.assertIn("reference_agreement", report["facts"])
                self.assertEqual(["possible_input_error"], report["hypotheses"])
                self.assertNotIn("input_error", report["facts"])

    def test_matching_row_scope_keeps_the_mechanism(self):
        source = amount_source()
        source.reads["reference"]["rows"][0].update(SCOPE)
        source.reads["trace"]["rows"][0].update(scope=SCOPE.copy())
        self.assertIn("input_error", source.run(AMOUNT_REQUEST)["report"]["facts"])


class Publication(unittest.TestCase):
    def test_exclusions_require_every_distinct_case_even_after_reordering(self):
        source = OfflineSource()
        original = source.items[0]
        original["name"] = "same title"
        source.items.append(original | dict(id=9, launchId=4, uuid="nine", testCaseId="other"))
        single = source.run()
        claim = next(c for c in single["claims"] if c["kind"] == "other_case")
        self.assertEqual({"itemId": 9}, claim["values"])

        source.items.append(original | dict(id=10, launchId=4, uuid="ten", testCaseId="third"))
        source.items.reverse()
        result = source.run()
        [claim] = [c for c in result["claims"] if c["kind"] == "other_case"]
        self.assertEqual({"itemIds": [9, 10]}, claim["values"])
        self.assertEqual(["item:7", "item:8", "item:9", "item:10"], claim["support"])
        self.assertEqual(1, result["report"]["facts"].count("other_case"))

        # Even a consistent single-item claim would now omit the second exclusion.
        claim["values"] = {"itemId": 9}
        claim["support"].remove("item:10")
        del claim["versions"]["item:10"]
        decision = next(d for d in verify_claims(result) if d["claimId"] == "other_case")
        self.assertEqual("rejected", decision["disposition"])
        self.assertFalse(decision["published"])

    def test_advice_follows_the_stop_and_keeps_the_scope(self):
        state = OfflineSource().run()
        self.assertIsNone(state["report"]["nextCheck"])
        for gaps, stop, expected in (
            (["partial", "denied"], "denied", "Recheck read permission before retrying this scope."),
            (["partial", "repeated_check"], "repeated_check", "Obtain the missing pages for the same query."),
            (["invalid_trace"], "evidence_gap", "Resolve the recorded evidence gap before retrying."),
        ):
            with self.subTest(stop=stop):
                self.assertEqual(expected, publish_report(state, gaps, stop)["nextCheck"])
