"""Recheck an existing investigation without reading any more evidence."""

from copy import deepcopy
import json
import unittest

from rp_analyzer_agent.investigation.verification import propose_findings, publish_report, verify_claims
from .test_m1_amounts import AMOUNT_REQUEST, amount_source
from .test_m1_reads import SCOPE


def republish(state):
    report = state["report"]
    return publish_report(state, report["limitations"], report["stopReason"])


class AssertionOwnership(unittest.TestCase):
    def test_missing_and_matching_scope_produce_the_same_observation(self):
        original = amount_source().run(AMOUNT_REQUEST)
        for fields in (SCOPE, {"scope": SCOPE}, SCOPE | {"scope": SCOPE}):
            with self.subTest(fields=fields):
                source = amount_source()
                source.reads["logs"]["logs"][0].update(fields)
                self.assertEqual(original, source.run(AMOUNT_REQUEST))

    def test_conflicting_assertion_never_funds_a_comparison(self):
        for fields in (
            {"project": "foreign"}, {"launchId": 5}, {"launchId": 4.0}, {"attemptId": 8},
            {"scope": SCOPE | {"environment": "foreign"}}, SCOPE | {"scope": SCOPE | {"launchId": 8}},
        ):
            with self.subTest(fields=fields):
                source = amount_source()
                source.reads["logs"]["logs"][0].update(fields)
                result = source.run(AMOUNT_REQUEST)
                self.assertEqual([("items", 7), ("logs", 7)], source.calls)
                self.assertEqual(["attempt_failed", "retry_status"], result["report"]["facts"])
                self.assertEqual(["invalid_scope"], result["report"]["limitations"])
                self.assertEqual([], result["steps"][1]["refs"])
                self.assertEqual({"actions": 1, "reads": 1}, result["steps"][1]["charged"])
                self.assertNotIn("foreign", json.dumps(result))
                self.assertNotIn("log:9", json.dumps(result))


class RestoredEvidence(unittest.TestCase):
    def test_batch_cannot_repeat_step_coverage_or_carry_an_extra_note(self):
        source = amount_source()
        source.reads["reference"]["rows"][0]["displayNote"] = "drop-me"
        state = source.run(AMOUNT_REQUEST)
        self.assertNotIn("drop-me", json.dumps(state))
        self.assertIn("input_error", state["report"]["facts"])
        for fields in ({"coverage": state["steps"][2]["coverage"]}, {"displayNote": "drop-me"}):
            with self.subTest(fields=fields):
                restored = deepcopy(state)
                next(e for e in restored["evidence"] if e["source"] == "reference").update(fields)
                self.assertNotIn("reference_agreement", republish(restored)["facts"])

    def test_recheck_and_publication_retain_only_supported_amounts(self):
        source = amount_source()
        state = source.run(AMOUNT_REQUEST)
        for operation in ("trace", "reference"):
            for change in ("time", "owner", "coverage", "capture"):
                with self.subTest(operation=operation, change=change):
                    restored = json.loads(json.dumps(state))
                    batch = next(e for e in restored["evidence"] if e["source"] == operation)
                    if change == "time":
                        batch["rows"][0]["time"] = "2026-01-01T10:00:01Z"
                    elif change == "owner":
                        batch["rows"][0]["scope"] = SCOPE | {"project": "foreign"}
                    elif change == "coverage":
                        batch["coverage"] = dict(total=0, returned=0, pages=[], pageSize=None)
                    else:
                        batch["capturedAt"] = "2026-01-01T09:58:00Z"
                    before = deepcopy(restored)
                    reviewed = {d["claimId"] for d in verify_claims(restored) if d["published"]}
                    report = republish(restored)
                    self.assertEqual(reviewed, set(report["facts"]))
                    self.assertIn("amount_difference", reviewed)
                    self.assertNotIn("input_error", reviewed)
                    self.assertEqual(operation == "trace", "reference_agreement" in reviewed)
                    self.assertIn("invalid_" + operation, report["limitations"])
                    proposals = propose_findings(restored).claims
                    fresh = verify_claims(restored | {"claims": proposals})
                    opened = [d["claimId"] for d in fresh if d["disposition"] == "open"]
                    self.assertEqual(["possible_input_error"] if operation == "trace" else [], opened)
                    self.assertEqual(before, restored)
                    self.assertEqual(4, len(source.calls))

    def test_erasing_an_unusable_reference_is_still_an_audit_gap(self):
        source = amount_source()
        source.reads["reference"]["rows"][0]["source"] = "checks"
        state = source.run(AMOUNT_REQUEST)
        self.assertIn("dependent_reference", state["report"]["limitations"])
        state["evidence"].pop()
        state["steps"][2]["refs"].clear()
        report = republish(state)
        self.assertIn("amount_difference", report["facts"])
        self.assertIn("invalid_reference", report["limitations"])


class RecordedDecisions(unittest.TestCase):
    def test_a_verified_claim_requires_one_matching_complete_decision(self):
        original = amount_source().run(AMOUNT_REQUEST)
        for change in ("overlap", "gap", "missing", "duplicate", "lost_reference"):
            with self.subTest(change=change):
                state = deepcopy(original)
                judgments = state["decisions"]
                decision = judgments[-1]
                if change == "overlap":
                    decision["missing"].append(decision["checked"][0])
                elif change == "gap":
                    decision["missing"].append("source_version")
                elif change == "missing":
                    judgments.pop()
                elif change == "duplicate":
                    judgments.append(deepcopy(decision))
                else:
                    decision["checked"].pop()
                self.assertFalse(verify_claims(state)[-1]["published"])
                report = republish(state)
                self.assertIn("invalid_decision", report["limitations"])
                self.assertIn("reference_agreement", report["facts"])
                self.assertNotIn("input_error", report["facts"])

    def test_open_hypothesis_can_name_an_unobtained_trace_only(self):
        source = amount_source()
        source.reads["trace"] = {"outcome": "unavailable"}
        state = source.run(AMOUNT_REQUEST)
        decision = state["decisions"][-1]
        decision["missing"].append("trace:7")
        self.assertEqual(decision, verify_claims(state)[-1])
        self.assertEqual(["possible_input_error"], republish(state)["hypotheses"])
        decision["missing"].append("reference:7")
        self.assertFalse(verify_claims(state)[-1]["published"])
        self.assertEqual([], republish(state)["hypotheses"])
