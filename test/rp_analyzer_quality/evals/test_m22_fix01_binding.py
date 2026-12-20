"""Check the RP evidence boundary with a simulated GET origin and a new reader."""

from copy import deepcopy
from functools import partial
import json
import unittest
from unittest.mock import call, patch

from langgraph.checkpoint.memory import InMemorySaver

from rp_analyzer_agent.adapters.reportportal import RPSource, run
from rp_analyzer_agent.adapters.reportportal.access import Unreadable
from rp_analyzer_agent.adapters.reportportal.durable import DurableReader
from rp_analyzer_agent.investigation import build_graph, initial_state, revalidate_progress, revalidate_report
from rp_analyzer_agent.investigation.verification import publish_report

from .datasets.dev.m21.fix01 import FIRST, LAST, PREFIX, ROOT
from .datasets.dev.m22.inputs import USERS, sources
from .test_m22_recovery_reader import FakeLedger


def evidence(state: dict, ref: str) -> dict:
    row, = [item for item in state["evidence"] if item["id"] == ref]
    return row


class RecordedBinding(unittest.TestCase):
    def setUp(self):
        self.origins = sources()
        self.case = self.origins["complete"]
        self.ledger = FakeLedger()
        self.paths = []

    def reader(self) -> RPSource:
        def get(path, timeout):
            self.paths.append(path)
            return deepcopy(self.case["responses"][path])

        return RPSource(self.case["target"], transport=get, http_limit=24, investigation_id="binding",
                        reader_factory=partial(DurableReader, ledger=self.ledger))

    def pending(self) -> tuple[dict, RPSource]:
        first = self.reader()
        state = json.loads(json.dumps(run(first)["investigation"]))
        self.paths.clear()
        restored = self.reader()
        restored.recheck_resume_access()
        restored.restore(json.loads(json.dumps(first.snapshot())))
        restored.recheck_publication_access()
        self.addCleanup(self.assertEqual, self.paths, [USERS, USERS])
        return state, restored

    def test_reordering_inventory_and_log_citations_preserves_the_report(self):
        state, reader = self.pending()
        state["evidence"].reverse()
        for step in state["steps"]:
            step["refs"].reverse()
        self.assertEqual(state, revalidate_report(state, source=reader))

    def test_peer_uuid_blocks_progress_and_withdraws_every_dependent_record(self):
        state, reader = self.pending()
        evidence(state, "item:62")["uuid"] = self.origins["peer"]["target"]["original_uuid"]
        with self.assertRaises(ValueError):
            revalidate_progress(state, source=reader)
        self.assertFalse(publish_report(state, [], "complete", source=reader)["facts"])
        result = revalidate_report(state, source=reader)
        self.assertEqual("invalid_binding", result["report"]["stopReason"])
        for field in ("evidence", "claims", "decisions"):
            self.assertFalse(result[field])
        self.assertTrue(all(not step["refs"] for step in result["steps"]))
        self.assertNotIn("QUEUED", json.dumps(result))

    def test_lost_child_withdraws_its_evidence_but_preserves_the_empty_sibling(self):
        original, reader = self.pending()
        for change in ({"hasStats": True}, {"hasStats": 0}, {"hasChildren": True}, {"hasNestedSteps": True},
                       {"parent": 75}, {"itemId": 75}, {"rawType": "TEST"}, {"mapping": "final_attempt"},
                       {"uuid": "different"}, {"complete": False}, {"launchId": 44},
                       {"eventTime": "2026-01-02T14:05:02+00:00"}):
            with self.subTest(change=change):
                state = deepcopy(original)
                evidence(state, "item:79").update(change)
                state["report"]["nextCheck"] = "OLD ADVICE"
                result = revalidate_report(state, source=reader)
                self.assertEqual(result["report"]["facts"], ["attempt_failed"])
                self.assertIn("invalid_child", result["report"]["limitations"])
                self.assertEqual(result["steps"][1], original["steps"][1])
                self.assertEqual(result["steps"][0]["refs"], ["item:62", "item:75"])
                self.assertIsNone(result["steps"][2]["coverage"]["total"])
                self.assertEqual(result["steps"][2]["refs"], [])
                for text in ("OLD ADVICE", "item:79", "logs:79", "log:910", "status_mismatch", "QUEUED"):
                    self.assertNotIn(text, json.dumps(result))

    def test_valid_sibling_assertion_remains_after_the_other_child_is_withdrawn(self):
        self.case = self.origins["distinct"]
        state, reader = self.pending()
        evidence(state, "item:79")["hasStats"] = True
        result = revalidate_report(state, source=reader)
        self.assertEqual(result["report"]["facts"], ["attempt_failed", "status_mismatch"])
        self.assertEqual(result["claims"][1]["support"], ["item:62", "item:75", "logs:75", "log:7441"])
        self.assertNotEqual("complete", result["report"]["stopReason"])

    def test_out_of_window_or_misattributed_event_loses_only_its_cited_query(self):
        original, reader = self.pending()
        # A changed time inside the owner window also disagrees with the saved page.
        for change in ({"eventTime": "2026-01-02T14:05:05+00:00"},
                       {"eventTime": "2026-01-02T14:05:44+00:00"},
                       {"eventTime": "2026-01-02T14:05:14+00:00"}, {"page": 1}, {"itemId": 75}):
            with self.subTest(change=change):
                state = deepcopy(original)
                evidence(state, "log:910").update(change)
                result = revalidate_report(state, source=reader)
                self.assertEqual(result["report"]["facts"], ["attempt_failed"])
                self.assertEqual(result["report"]["stopReason"], "evidence_gap")
                self.assertTrue(result["report"]["limitations"])
                self.assertTrue(result["report"]["nextCheck"])
                if change.get("eventTime", "").endswith(("05+00:00", "44+00:00")):
                    self.assertIn("invalid_time", result["report"]["limitations"])
                self.assertEqual(result["steps"][0:2], original["steps"][0:2])
                self.assertEqual(result["steps"][2]["refs"], [])
                self.assertNotIn("QUEUED", json.dumps(result))

    def test_one_page_keeps_both_exact_owner_endpoints_without_an_ordering_conflict(self):
        for second in (9, 43):
            with self.subTest(second=second):
                self.ledger = FakeLedger()
                self.paths = []
                replies = self.case["responses"]
                only = replies[LAST]["body"]["content"][0] | {"time": f"2026-01-02T14:05:{second:02d}Z"}
                replies[PREFIX]["body"]["content"] = [only]
                replies[PREFIX]["body"]["page"].update(totalElements=1, totalPages=1)
                state, reader = self.pending()
                self.assertEqual(state["report"]["facts"], ["attempt_failed", "status_mismatch"])
                self.assertEqual(state, revalidate_report(state, source=reader))

    def test_child_b_invalid_after_inventory_cannot_receive_a_log_request(self):
        first = self.reader()
        saver = InMemorySaver()
        config = {"configurable": {"thread_id": "post-inventory"}}
        graph = build_graph(first.request, evidence_source=first, limits=first.limits, checkpointer=saver)
        graph.invoke(initial_state(first.request, first.limits), config, interrupt_after=["perform_check"])
        saved = graph.get_state(config).values
        evidence(saved, "item:79")["hasStats"] = True
        graph.update_state(config, {"evidence": saved["evidence"]}, as_node="perform_check")
        resumed = self.reader()
        resumed.recheck_resume_access()
        resumed.restore(saved["reader_state"])
        revalidate_progress(saved, source=resumed)
        graph = build_graph(resumed.request, evidence_source=resumed, limits=resumed.limits, checkpointer=saver)
        result = graph.invoke(None, config)
        self.assertEqual([path for path in self.paths if "/log?" in path], [FIRST])
        self.assertEqual(result["report"]["facts"], ["attempt_failed"])
        self.assertIn("invalid_child", result["report"]["limitations"])
        self.assertNotIn("item:79", json.dumps(result))

    def test_log_only_denial_preserves_inventory_without_replaying_either_denied_page(self):
        self.case = self.origins["denied_stale"]
        first = self.reader()
        state = run(first)["investigation"]
        self.paths.clear()
        resumed = self.reader()
        resumed.recheck_resume_access()
        with patch.object(self.ledger, "cached", wraps=self.ledger.cached) as cached:
            resumed.restore(first.snapshot())
            self.assertIn(call(ROOT + "/item/79"), cached.call_args_list)
            self.assertIn(call(FIRST), cached.call_args_list)
            self.assertNotIn(call(PREFIX), cached.call_args_list)
            self.assertNotIn(call(LAST), cached.call_args_list)
        self.assertEqual(resumed.denied_owners, {79})
        with self.assertRaises(PermissionError):
            resumed.read("logs", 79)
        resumed.recheck_publication_access()
        result = revalidate_report(state, source=resumed)
        self.assertEqual(state, result)
        self.assertEqual(result["report"]["facts"], ["attempt_failed"])
        self.assertEqual(result["report"]["stopReason"], "denied")
        self.assertEqual(self.paths, [USERS, USERS])

    def test_resume_authorization_cannot_replace_the_publication_check(self):
        first = self.reader()
        state = run(first)["investigation"]
        resumed = self.reader()
        resumed.recheck_resume_access()
        resumed.restore(first.snapshot())
        with self.assertRaises(ValueError):
            revalidate_report(state, source=resumed)
        resumed.recheck_publication_access()
        self.assertEqual(state, revalidate_report(state, source=resumed))

    def test_an_unknown_inventory_format_or_missing_record_never_triggers_another_get(self):
        first = self.reader()
        first.read("items", 62)
        old = first.snapshot()
        del old["bound"]
        self.paths.clear()
        for snapshot in (old, first.snapshot()):
            with self.subTest(legacy="bound" not in snapshot):
                if "bound" in snapshot:
                    del self.ledger.replies[ROOT + "/item/62"]
                resumed = self.reader()
                resumed.recheck_resume_access()
                with self.assertRaises(Unreadable):
                    resumed.restore(snapshot)
        self.assertEqual(self.paths, [USERS, USERS])
