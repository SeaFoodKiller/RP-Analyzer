"""Hand-written public examples of event selection and calculation ownership."""

import json
import unittest

from rp_analyzer_agent.investigation.verification import verify_claims
from .test_m1_amounts import AMOUNT_REQUEST, amount_source
from .test_m1_reads import REQUEST, SCOPE


class AmountBinding(unittest.TestCase):
    def test_repeated_owners_preserve_a_unique_event_from_an_alternate_producer(self):
        source = amount_source()
        log = source.reads["logs"]["logs"][0]
        log["assertion"]["source"] = "qa-assertion-producer"
        owner = SCOPE | {"attemptId": 7, "itemId": 7}
        for row in (log, log["assertion"], source.reads["reference"]["rows"][0],
                    source.reads["trace"]["rows"][0]):
            row.update(owner, scope=owner.copy())
        report = source.run(REQUEST | {"rule": AMOUNT_REQUEST["rule"]})["report"]
        self.assertIn("input_error", report["facts"])
        self.assertEqual("complete", report["stopReason"])

    def test_partial_log_cannot_establish_a_unique_amount_event(self):
        for request in (AMOUNT_REQUEST, REQUEST | {"rule": AMOUNT_REQUEST["rule"]}):
            for outcome in ("partial", "ok"):
                with self.subTest(request=request, outcome=outcome):
                    source = amount_source()
                    source.reads["logs"].update(outcome=outcome, total=2)
                    report = source.run(request)["report"]
                    self.assertEqual([("items", 7), ("logs", 7)], source.calls)
                    self.assertEqual(["attempt_failed", "retry_status"], report["facts"])
                    self.assertEqual("partial", report["stopReason"])

    def test_conflicting_event_owner_stops_before_comparison(self):
        for fields in ({"itemId": 8}, {"scope": SCOPE | {"attemptId": 8}},
                       {"scope": SCOPE | {"itemId": 8}}):
            with self.subTest(fields=fields):
                source = amount_source()
                source.reads["logs"]["logs"][0]["assertion"].update(fields)
                result = source.run(AMOUNT_REQUEST)
                self.assertEqual([("items", 7), ("logs", 7)], source.calls)
                self.assertEqual([], result["steps"][1]["refs"])
                self.assertEqual(["invalid_scope"], result["report"]["limitations"])

    def test_wrong_nested_attempt_withdraws_only_the_dependent_findings(self):
        for operation in ("reference", "trace"):
            with self.subTest(operation=operation):
                source = amount_source()
                source.reads[operation]["rows"][0]["scope"] = SCOPE | {"attemptId": 8}
                result = source.run(AMOUNT_REQUEST)
                report = result["report"]
                self.assertEqual((operation, 7), source.calls[-1])
                self.assertEqual({"actions": 1, "reads": 1}, result["steps"][-2]["charged"])
                self.assertEqual([], result["steps"][-2]["refs"])
                self.assertIn("amount_difference", report["facts"])
                self.assertEqual(operation == "trace", "reference_agreement" in report["facts"])
                self.assertEqual(["possible_input_error"] if operation == "trace" else [], report["hypotheses"])
                self.assertNotIn("input_error", report["facts"])

    def test_restored_incomplete_query_invalidates_a_prior_confirmation(self):
        original = amount_source().run(AMOUNT_REQUEST)
        for change in ("partial", "missing_page", "wrong_total", "read_disagrees"):
            with self.subTest(change=change):
                state = json.loads(json.dumps(original))
                query = next(row for row in state["evidence"] if row["id"] == "logs:7")
                if change == "partial":
                    query.update(outcome="partial", complete=False)
                elif change == "missing_page":
                    query["coverage"]["pages"] = []
                elif change == "wrong_total":
                    query["coverage"]["total"] = 2
                else:
                    state["steps"][1]["coverage"]["total"] = 2
                published = [d["claimId"] for d in verify_claims(state) if d["published"]]
                self.assertEqual(["attempt_failed", "retry_status"], published)

    def test_restored_trace_from_another_item_keeps_only_the_comparison(self):
        state = json.loads(json.dumps(amount_source().run(AMOUNT_REQUEST)))
        trace = next(row for row in state["evidence"] if row["id"] == "trace:7")
        trace["scope"]["itemId"] = 8
        published = [d["claimId"] for d in verify_claims(state) if d["published"]]
        self.assertIn("reference_agreement", published)
        self.assertNotIn("input_error", published)

    def test_trace_copied_from_reference_cannot_confirm_the_mechanism(self):
        source = amount_source()
        source.reads["trace"]["rows"][0]["source"] = source.reads["reference"]["rows"][0]["source"]
        report = source.run(AMOUNT_REQUEST)["report"]
        self.assertIn("reference_agreement", report["facts"])
        self.assertEqual(["possible_input_error"], report["hypotheses"])
        self.assertNotIn("input_error", report["facts"])
