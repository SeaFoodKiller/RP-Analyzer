"""A serialized finding still needs every read that originally supported it."""

from copy import deepcopy
import json
import unittest

from rp_analyzer_agent.investigation import investigate, revalidate_report
from rp_analyzer_agent.investigation.routing import applicable_checks
from rp_analyzer_agent.investigation.verification import propose_findings, publish_report, verify_claims

from .datasets.dev.make_m1 import build
from .source import OfflineSource


ATTEMPT = ["attempt_failed", "retry_status"]


def saved_case(name: str) -> tuple[OfflineSource, dict]:
    source = OfflineSource(next(row for row in build() if row["case_id"] == name))
    result = investigate(source.request, evidence_source=source, limits=source.limits)
    return source, json.loads(json.dumps(result))


class InventoryEvidence(unittest.TestCase):
    def test_denied_inventory_with_old_rows_has_no_facts_on_either_path(self):
        source, restored = saved_case("C02")
        self.assertEqual([*ATTEMPT, "logs_empty"], restored["report"]["facts"])
        restored["steps"][0]["outcome"] = "denied"
        self.assertFalse(propose_findings(restored).claims)
        self.assertFalse(any(d["published"] for d in verify_claims(restored)))
        self.assertFalse(applicable_checks(restored | {"steps": restored["steps"][:1]}))
        before = deepcopy(restored)
        report = publish_report(restored, ["logs_empty", "partial"], "complete")
        self.assertNotIn("logs_empty", report["limitations"])
        self.assertNotIn("partial", report["limitations"])
        self.assertFalse(report["facts"])
        self.assertNotEqual("complete", report["stopReason"])
        self.assertEqual(restored, before)
        reviewed = revalidate_report(restored, source=source)
        for field in ("claims", "decisions", "evidence"):
            self.assertEqual([], reviewed[field])
        self.assertTrue(all(not step["refs"] for step in reviewed["steps"]))
        self.assertEqual(restored["remaining"], reviewed["remaining"])

        class Denied(OfflineSource):
            def read(self, operation, item_id):
                return super().read(operation, item_id) | {"outcome": "denied"}

        denied = Denied(next(row for row in build() if row["case_id"] == "C02"))
        fresh = investigate(denied.request, evidence_source=denied, limits=denied.limits)
        self.assertEqual([("items", 101)], denied.calls)
        self.assertEqual([], fresh["report"]["facts"])
        self.assertEqual("denied", fresh["report"]["stopReason"])

    def test_one_inventory_read_funds_ordinary_empty_and_amount_claims(self):
        for name in ("C01", "C02", "C05", "K02"):
            source, original = saved_case(name)
            self.assertEqual(original, revalidate_report(original, source=source))
            first = original["steps"][0]
            refs = first["refs"]
            for edit in (
                {"itemId": 102}, {"scope": {}}, {"attemptId": 102}, {"skill": "read_attempt_logs"},
                {"action": "stop"}, {"policy": "past"}, {"operation": "logs"}, {"requestId": "other-1"},
                {"step": True}, {"outcome": "partial"}, {"refs": refs[:-1]}, {"refs": refs + refs[:1]},
                {"charged": {"actions": True, "reads": 1}}, {"charged": {"actions": 1, "reads": 0}},
                {"remaining": {"actions": 8, "reads": 16}},
                {"coverage": first["coverage"] | {"pages": [1]}},
                {"coverage": first["coverage"] | {"total": len(refs) + 1, "returned": len(refs) + 1}},
            ):
                with self.subTest(name=name, edit=edit):
                    state = deepcopy(original)
                    state["steps"][0].update(edit)
                    result = publish_report(state, [], "complete")
                    self.assertFalse(result["facts"] or result["hypotheses"])
                    self.assertTrue(result["limitations"])
                    self.assertNotEqual(result["stopReason"], "complete")

    def test_independent_claims_survive_a_missing_log_query_or_incomplete_child(self):
        for name in ("C02", "C05"):
            source, state = saved_case(name)
            if name == "C02":
                del state["steps"][1]
            else:
                child, = [row for row in state["evidence"] if row.get("type") == "STEP"]
                child["complete"] = False
            state["report"].update(nextCheck="OLD SUMMARY", limitations=["OLD SUMMARY"])
            self.assertEqual(ATTEMPT, publish_report(state, [], "complete")["facts"])
            revised = revalidate_report(state, source=source)
            self.assertEqual(ATTEMPT, revised["report"]["facts"])
            self.assertEqual(ATTEMPT, [claim["id"] for claim in revised["claims"]])
            self.assertEqual(ATTEMPT, [decision["claimId"] for decision in revised["decisions"]])
            self.assertTrue(revised["report"]["limitations"])
            self.assertNotIn("OLD SUMMARY", json.dumps(revised))
            self.assertTrue(all(row["source"] == "items" for row in revised["evidence"]))

    def test_execution_order_matters_but_citation_order_does_not(self):
        _, state = saved_case("C02")
        first, second = state["steps"][:2]
        first["refs"].reverse()
        state["evidence"].reverse()
        self.assertEqual(state["report"], publish_report(state, [], "complete"))
        for field in ("step", "requestId", "remaining"):
            first[field], second[field] = second[field], first[field]
        state["steps"][:2] = [second, first]
        reviewed = publish_report(state, [], "complete")
        self.assertNotIn("logs_empty", reviewed["facts"])
        self.assertNotEqual("complete", reviewed["stopReason"])

    def test_original_missing_launch_requires_an_intact_retry_binding(self):
        _, state = saved_case("C02")
        retry = next(row for row in state["evidence"] if row.get("retries"))
        for edit in ({"complete": 1}, {"redacted": False}, {"scope": {}}, {"capturedAt": None}):
            with self.subTest(edit=edit):
                self.assertFalse(publish_report(state | {
                    "evidence": [row | edit if row is retry else row for row in state["evidence"]],
                }, [], "complete")["facts"])
