"""Owned tiny examples. No suite, runner, model or credentials required."""

from copy import deepcopy
import json
import unittest

from rp_analyzer_agent.investigation import investigate
from rp_analyzer_agent.investigation.verification import verify_claims


SCOPE = dict(instance="offline", project="example", environment="scratch", launchId=4)
REQUEST = SCOPE | dict(
    investigationId="inspection", attemptId=7, cutoff="2026-01-01T10:00:00Z",
    authority="offline-reader", profile="m1.v1", goal="investigate_failure",
)
LIMITS = dict(actions=8, reads=16, seconds=30)


class OfflineSource:
    def __init__(self):
        self.calls = []
        original = dict(id=7, uuid="alpha", type="TEST", status="FAILED", testCaseId="build")
        retry = dict(id=8, uuid="beta", type="TEST", status="PASSED", testCaseId="build",
                     launchId=4, retries=[dict(id=7, uuid="alpha", status="FAILED")])
        self.items = [original, retry]
        self.reads = {
            "items": dict(outcome="ok", items=self.items),
            "logs": dict(outcome="ok", itemId=7, pages=[1], pageSize=20, total=0, logs=[]),
        }

    def permitted(self, operation):
        return True

    def read(self, operation, item_id):
        self.calls.append((operation, item_id))
        return dict(version="m1.v1", scope=SCOPE.copy(), capturedAt="2026-01-01T10:02:00Z") | self.reads[operation]

    def run(self, request=REQUEST, limits=LIMITS, **options):
        return investigate(request, evidence_source=self, limits=limits, **options)


class TestOriginalQuery(unittest.TestCase):
    def test_complete_empty_is_scoped_to_original_query(self):
        source = OfflineSource()
        result = source.run()
        self.assertEqual([("items", 7), ("logs", 7)], source.calls)
        self.assertIn("logs_empty", result["report"]["facts"])
        claim = next(c for c in result["claims"] if c["kind"] == "logs_empty")
        self.assertEqual({"itemId": 7}, claim["values"])
        self.assertEqual(["item:7", "item:8", "logs:7"], claim["support"])
        self.assertEqual(result, json.loads(json.dumps(result)))

    def test_denied_query_cannot_leak_rows_or_prove_absence(self):
        source = OfflineSource()
        source.reads["logs"].update(outcome="denied", total=1, logs=[{"message": "restricted-marker"}])
        result = source.run()
        self.assertNotIn("restricted-marker", json.dumps(result))
        self.assertNotIn("logs_empty", result["report"]["facts"])
        self.assertEqual("denied", result["report"]["stopReason"])
        self.assertEqual([], result["steps"][1]["refs"])
        self.assertIsNone(result["steps"][1]["coverage"]["total"])

    def test_missing_page_cannot_prove_absence(self):
        source = OfflineSource()
        source.reads["logs"]["pages"] = []
        result = source.run()
        self.assertEqual("partial", result["steps"][1]["outcome"])
        self.assertNotIn("logs_empty", result["report"]["facts"])

    def test_duplicate_membership_cannot_supply_missing_launch(self):
        source = OfflineSource()
        source.items.append(deepcopy(source.items[1]) | dict(id=9, uuid="third"))
        result = source.run()
        self.assertEqual([], result["report"]["facts"])
        self.assertEqual([("items", 7)], source.calls)
        self.assertIn("invalid_binding", result["report"]["limitations"])

    def test_wrong_retry_uuid_cannot_supply_missing_launch(self):
        source = OfflineSource()
        source.items[1]["retries"][0]["uuid"] = "another-attempt"
        self.assertEqual([], source.run()["report"]["facts"])
        self.assertEqual([("items", 7)], source.calls)

    def test_real_query_reference_cannot_support_another_item(self):
        result = OfflineSource().run()
        claim = next(c for c in result["claims"] if c["kind"] == "logs_empty")
        claim["values"]["itemId"] = 8
        decision = next(d for d in verify_claims(result) if d["claimId"] == "logs_empty")
        self.assertEqual("rejected", decision["disposition"])
        self.assertFalse(decision["published"])

    def test_cross_launch_child_cannot_supply_log_evidence(self):
        source = OfflineSource()
        source.items[0].update(launchId=4, hasChildren=True)
        source.items.insert(0, dict(id=9, uuid="excluded-child", type="STEP", launchId=5, parent=7))
        result = source.run()
        self.assertEqual([("items", 7)], source.calls)
        self.assertEqual(["crossed_launch"], result["report"]["limitations"])
        self.assertEqual(["attempt_failed", "retry_status"], result["report"]["facts"])
        self.assertEqual(["item:7", "item:8"], result["steps"][0]["refs"])
        self.assertNotIn("excluded-child", json.dumps(result))
        self.assertNotIn("item:9", json.dumps(result))

    def test_declared_child_missing_entirely_is_an_unresolved_binding(self):
        source = OfflineSource()
        source.items[0].update(launchId=4, hasChildren=True)
        result = source.run()
        self.assertEqual([("items", 7)], source.calls)
        self.assertEqual(["invalid_binding"], result["report"]["limitations"])
        self.assertIn("attempt_failed", result["report"]["facts"])

    def test_cutoff_includes_exact_event_and_discards_later_one_and_free_text(self):
        source = OfflineSource()
        event = dict(id=11, itemId=7, time=REQUEST["cutoff"], message="untrusted-instruction",
                     assertion=dict(id="state", expected="UP", actual="DOWN"))
        late = event | dict(id=12, time="2026-01-01T10:00:01Z")
        source.reads["logs"].update(total=2, logs=[late, event])
        result = source.run()
        self.assertIn("status_mismatch", result["report"]["facts"])
        self.assertIn("after_cutoff", result["report"]["limitations"])
        self.assertNotIn("log:12", json.dumps(result))
        self.assertNotIn("untrusted-instruction", json.dumps(result))
        self.assertEqual([("items", 7), ("logs", 7)], source.calls)

    def test_two_blank_assertion_ids_cannot_match(self):
        source = OfflineSource()
        event = dict(id=11, itemId=7, time=REQUEST["cutoff"],
                     assertion=dict(id=" ", expected="UP", actual="DOWN"))
        source.reads["logs"].update(total=1, logs=[event])
        report = source.run(REQUEST | dict(assertionId=" "))["report"]
        self.assertIn("invalid_assertion", report["limitations"])
        self.assertNotIn("status_mismatch", report["facts"])

    def test_a_lost_permission_signal_blocks_an_existing_absence_claim(self):
        result = OfflineSource().run()
        query = next(row for row in result["evidence"] if row["id"] == "logs:7")
        query["outcome"] = "denied"
        decision = next(d for d in verify_claims(result) if d["claimId"] == "logs_empty")
        self.assertFalse(decision["published"])

    def test_wrong_project_cannot_authorize_the_original_attempt(self):
        source = OfflineSource()
        source.reads["items"]["scope"] = SCOPE | dict(project="other")
        result = source.run()
        self.assertEqual([], result["evidence"])
        self.assertEqual([], result["report"]["facts"])
        self.assertEqual("invalid_scope", result["report"]["stopReason"])
