"""Small synthetic amounts with hand-worked alternatives and no suite inputs."""

from decimal import Decimal
import unittest

from rp_analyzer_agent.domains.clearing.synthetic import calculate
from rp_analyzer_agent.investigation.verification import verify_claims
from test.rp_analyzer_quality.unit.test_m1_reads import OfflineSource, REQUEST


AMOUNT_REQUEST = REQUEST | dict(assertionId="sum", rule="synthetic-amount-v1")


def amount_source(side: str = "test") -> OfflineSource:
    source = OfflineSource()
    source.items[0]["launchId"] = 4
    assertion = dict(id="sum", expected="13.10", actual="13.07", currency="EUR",
                     snapshot="snapshot-3", source="checks", version="test-2")
    log = dict(id=9, itemId=7, time=REQUEST["cutoff"], assertion=assertion)
    source.reads["logs"].update(total=1, logs=[log])
    inputs = dict(
        time="2026-01-01T09:59:00Z", attemptId=7, assertionId="sum",
        currency="EUR", snapshot="snapshot-3", rule="synthetic-amount-v1", quantity="3",
    )
    reference = inputs | dict(
        id="record", source="independent", version="quote-1",
        unit="4.355" if side == "test" else "4.365",
        validFrom="2025-09-01T00:00:00Z", validUntil="2026-01-08T00:00:00Z",
    )
    trace = inputs | dict(
        id="trace", source="execution", version="run-2", side=side,
        unit="4.365" if side == "test" else "4.355",
    )
    source.reads["reference"] = dict(outcome="ok", rows=[reference])
    source.reads["trace"] = dict(outcome="ok", rows=[trace])
    return source


def values(result, kind):
    return next(c["values"] for c in result["claims"] if c["kind"] == kind)


class TestIndependentAmounts(unittest.TestCase):
    def test_round_after_multiplication_at_half_cent(self):
        self.assertEqual(Decimal("13.07"), calculate(Decimal("3"), Decimal("4.355")))
        self.assertEqual(Decimal("-13.07"), calculate(Decimal("-3"), Decimal("4.355")))

    def test_no_rule_means_no_domain_checks(self):
        source = amount_source()
        result = source.run()
        self.assertNotIn("amount_difference", result["report"]["facts"])
        self.assertEqual([("items", 7), ("logs", 7)], source.calls)

    def test_test_input_requires_positive_reproduction_and_reversal(self):
        result = amount_source().run(AMOUNT_REQUEST)
        self.assertIn("input_error", result["report"]["facts"])
        self.assertEqual([], result["report"]["hypotheses"])
        self.assertEqual({
            "side": "test", "field": "unit", "used": "4.365", "corrected": "4.355",
            "observed": "13.10", "replaced": "13.07", "restored": "13.10", "currency": "EUR",
        }, values(result, "input_error"))

    def test_same_assertion_with_other_reference_requires_system_reproduction(self):
        result = amount_source("system").run(AMOUNT_REQUEST)
        self.assertEqual("expected", values(result, "reference_agreement")["side"])
        self.assertEqual("system", values(result, "input_error")["side"])
        self.assertEqual("13.10", values(result, "input_error")["replaced"])

    def test_removed_trace_retains_comparison_and_only_an_open_hypothesis(self):
        source = amount_source()
        source.reads["trace"] = dict(outcome="unavailable")
        result = source.run(AMOUNT_REQUEST)
        self.assertIn("reference_agreement", result["report"]["facts"])
        self.assertNotIn("input_error", result["report"]["facts"])
        self.assertEqual(["possible_input_error"], result["report"]["hypotheses"])
        self.assertEqual("unavailable", result["report"]["stopReason"])
        self.assertEqual(("trace", 7), source.calls[-1])

    def test_two_changed_inputs_cannot_prove_one_bad_unit(self):
        source = amount_source()
        source.reads["trace"]["rows"][0].update(quantity="1", unit="13.10")
        result = source.run(AMOUNT_REQUEST)
        self.assertNotIn("input_error", result["report"]["facts"])
        self.assertEqual(["possible_input_error"], result["report"]["hypotheses"])

    def test_stale_or_non_independent_reference_preserves_only_the_observation(self):
        for change, gap in [
            (dict(validUntil="2025-10-01T00:00:00Z"), "stale_rule"),
            (dict(source="checks"), "dependent_reference"),
            (dict(currency="GBP"), "invalid_currency"),
            (dict(attemptId=10), "invalid_reference"),
        ]:
            with self.subTest(gap=gap):
                source = amount_source()
                source.reads["reference"]["rows"][0].update(change)
                report = source.run(AMOUNT_REQUEST)["report"]
                self.assertIn(gap, report["limitations"])
                self.assertIn("amount_difference", report["facts"])
                self.assertNotIn("reference_agreement", report["facts"])
                self.assertNotIn(("trace", 7), source.calls)

    def test_two_null_snapshot_ids_do_not_match(self):
        source = amount_source()
        source.reads["logs"]["logs"][0]["assertion"]["snapshot"] = None
        source.reads["reference"]["rows"][0]["snapshot"] = None
        report = source.run(AMOUNT_REQUEST)["report"]
        self.assertIn("invalid_snapshot", report["limitations"])
        self.assertIn("amount_difference", report["facts"])
        self.assertNotIn("reference_agreement", report["facts"])

    def test_missing_null_and_signed_zero_are_different(self):
        for value, gap in [({}, "missing_actual"), (dict(actual=None), "null_actual")]:
            source = amount_source()
            assertion = source.reads["logs"]["logs"][0]["assertion"]
            del assertion["actual"]
            assertion.update(value)
            result = source.run(AMOUNT_REQUEST)
            self.assertIn(gap, result["report"]["limitations"])
            self.assertNotIn("amount_difference", result["report"]["facts"])
        source = amount_source()
        source.reads["logs"]["logs"][0]["assertion"]["expected"] = "0.00"
        result = source.run(AMOUNT_REQUEST)
        self.assertEqual("-13.07", values(result, "amount_difference")["difference"])

    def test_conflicting_reference_withdraws_agreement_and_mechanism_on_recheck(self):
        result = amount_source().run(AMOUNT_REQUEST)
        rows = next(e["rows"] for e in result["evidence"] if e["source"] == "reference")
        rows.append(rows[0] | dict(id="contrary", unit="4.365"))
        decisions = {d["claimId"]: d for d in verify_claims(result)}
        self.assertTrue(decisions["amount_difference"]["published"])
        self.assertFalse(decisions["reference_agreement"]["published"])
        self.assertFalse(decisions["input_error"]["published"])

    def test_duplicate_trace_is_not_a_unique_mechanism(self):
        source = amount_source()
        rows = source.reads["trace"]["rows"]
        rows.append(rows[0].copy())
        report = source.run(AMOUNT_REQUEST)["report"]
        self.assertIn("invalid_trace", report["limitations"])
        self.assertNotIn("input_error", report["facts"])
