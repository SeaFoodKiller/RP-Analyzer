"""Restore a reviewed graph and check a pending report against recorded RP responses."""

from copy import deepcopy
import unittest

from langgraph.checkpoint.memory import InMemorySaver

from rp_analyzer_agent.adapters.reportportal import run
from rp_analyzer_agent.investigation import build_graph, initial_state, revalidate_report
from rp_analyzer_agent.investigation.verification import publish_report

from ..integration.m22_fix02_direct import DirectInvestigation
from .datasets.dev.m21.fix01 import FIRST, LAST, PREFIX
from .datasets.dev.m22.inputs import USERS, sources
from .test_m22_fix01_binding import evidence


class ReviewedGraph(unittest.TestCase):
    def after_review(self, count, *, budget=3, name="complete"):
        self.trial = DirectInvestigation(sources()[name])
        self.state = self.trial.after_review(count, budget)
        self.trial.paths.clear()
        return self.state

    def resume(self):
        result = self.trial.resume(self.state)
        self.assertEqual(result, revalidate_report(result, source=self.trial.active))
        return result

    def test_rebuild_decisions_before_routing_and_never_repeat_completed_queries(self):
        for count in (1, 2, 3):
            for change in ("intact", "crossed", "cleared"):
                with self.subTest(after=count, change=change):
                    state = self.after_review(count)
                    if change == "crossed":
                        state["decisions"][0]["claimId"] = "retry_status"
                    elif change == "cleared":
                        state["decisions"].clear()
                    result = self.resume()
                    needed = {1: [FIRST, PREFIX, LAST], 2: [PREFIX, LAST], 3: []}[count]
                    self.assertEqual(self.trial.paths, [USERS, *(p for path in needed for p in (USERS, path)), USERS])
                    self.assertEqual(result["report"]["facts"], ["attempt_failed", "status_mismatch"])
                    self.assertEqual(result["claims"][1]["support"], ["item:62", "item:79", "logs:79", "log:910"])
                    self.assertEqual(result["report"]["stopReason"], "complete")
                    self.assertEqual(result["remaining"], {"actions": 0, "reads": 0})
                    self.assertEqual(result["steps"][:count], state["steps"])

    def test_unread_owner_or_missing_action_prevents_complete_even_at_publication(self):
        for count in (1, 2):
            with self.subTest(after=count):
                state = self.after_review(count)
                active = self.trial.reader()
                active.recheck_resume_access()
                active.restore(state["reader_state"])
                active.recheck_publication_access()
                report = publish_report(state, [], "complete", source=active)
                self.assertEqual(report["stopReason"], "evidence_gap")
                self.assertIn("missing_log_read", report["limitations"])
                self.assertEqual(report["facts"], ["attempt_failed"])
                self.assertEqual(self.trial.paths, [USERS, USERS])

    def test_inconsistent_pending_work_or_ledger_cannot_trigger_another_read(self):
        for change in ("drop_owner", "unpaid", "reset"):
            with self.subTest(change=change):
                state = self.after_review(2)
                if change == "drop_owner":
                    state["reader_state"]["pending"].clear()
                elif change == "unpaid":
                    state["steps"][1]["charged"]["reads"] = 0
                else:
                    state["remaining"] = dict(actions=3, reads=3)
                with self.assertRaises(ValueError):
                    self.resume()
                self.assertEqual(self.trial.paths, [USERS])

    def test_rebuilding_does_not_restore_budget_or_read_an_invalid_child(self):
        state = self.after_review(1, budget=1)
        state["decisions"].clear()
        result = self.resume()
        self.assertEqual(result["report"]["stopReason"], "budget_exhausted")
        self.assertEqual(result["report"]["facts"], ["attempt_failed"])
        self.assertEqual(self.trial.paths, [USERS, USERS])

        state = self.after_review(1)
        evidence(state, "item:79")["hasStats"] = True
        result = self.resume()
        self.assertEqual(self.trial.paths, [USERS, USERS, FIRST, USERS])
        self.assertEqual(result["report"]["facts"], ["attempt_failed"])
        self.assertIn("invalid_child", result["report"]["limitations"])

    def test_denied_owner_does_not_become_an_unread_owner(self):
        state = self.after_review(3, name="denied_stale")
        state["decisions"].clear()
        result = self.resume()
        self.assertEqual(self.trial.paths, [USERS, USERS])
        self.assertEqual(result["report"]["stopReason"], "denied")
        self.assertEqual(result["report"]["facts"], ["attempt_failed"])

    def pending(self, name, *, sibling_status=200):
        self.trial = DirectInvestigation(sources()[name])
        if sibling_status != 200:
            self.trial.case["responses"][FIRST]["status"] = sibling_status
        state = run(self.trial.first)["investigation"]
        self.trial.paths.clear()
        result = self.trial.resume(state | {"reader_state": self.trial.first.snapshot()})
        self.assertEqual(state, result)
        return state, self.trial.active

    def test_query_observation_is_bound_to_the_owner_start_even_without_events(self):
        for name in ("retry_passed", "retry_failed"):
            state, active = self.pending(name)
            self.assertIn("logs_empty", state["report"]["facts"])
            for value in (None, "bad", "2026-01-02T14:05:01Z", "2026-01-02T22:05:01+08:00",
                          "2026-01-02T14:05:02"):
                with self.subTest(source=name, observed=value):
                    altered = deepcopy(state)
                    query = evidence(altered, "logs:101")
                    if value is None:
                        del query["capturedAt"]
                    else:
                        query["capturedAt"] = value
                    self.assertFalse(active.matches_query(query, []))
                    result = revalidate_report(altered, source=active)
                    self.assertEqual(result["report"]["facts"], ["attempt_failed", "retry_status"])
                    self.assertIn("invalid_query_time", result["report"]["limitations"])
                    self.assertEqual(result["report"]["stopReason"], "evidence_gap")
                    self.assertEqual(result, revalidate_report(result, source=active))
            for value in ("2026-01-02T14:05:02Z", "2026-01-02T22:05:02+08:00", "2026-01-02T14:05:47Z"):
                with self.subTest(source=name, observed=value):
                    altered = deepcopy(state)
                    evidence(altered, "logs:101")["capturedAt"] = value
                    self.assertEqual(altered, revalidate_report(altered, source=active))
            self.assertEqual(self.trial.paths, [USERS, USERS])

    def test_withdrawal_replaces_expired_paging_advice_and_preserves_denial_and_charges(self):
        for name in ("page2_missing", "complete", "page2_timeout", "denied_stale"):
            with self.subTest(source=name):
                state, active = self.pending(name)
                evidence(state, "item:79")["hasStats"] = True
                before = deepcopy((state, self.trial.ledger.attempts, self.trial.ledger.replies))
                result = revalidate_report(state, source=active)
                self.assertEqual(result, revalidate_report(result, source=active))
                self.assertEqual(before, (state, self.trial.ledger.attempts, self.trial.ledger.replies))
                self.assertEqual(self.trial.paths, [USERS, USERS])
                report = result["report"]
                self.assertEqual(report["facts"], ["attempt_failed"])
                self.assertEqual([row["id"] for row in result["evidence"]], ["item:62", "item:75", "logs:75"])
                self.assertEqual(result["steps"][1], state["steps"][1])
                self.assertEqual(result["steps"][2]["refs"], [])
                self.assertIsNone(result["steps"][2]["coverage"]["total"])
                for step, old in zip(result["steps"], state["steps"], strict=True):
                    for key in ("action", "operation", "itemId", "charged", "remaining", "requestId"):
                        self.assertEqual(step.get(key), old.get(key))
                self.assertIn("invalid_child", report["limitations"])
                self.assertFalse({"timeout", "partial", "not_found"}.intersection(report["limitations"]))
                self.assertEqual(result["steps"][-1]["missing"], report["limitations"])
                self.assertEqual(result["steps"][-1]["reason"], report["stopReason"])
                if name == "denied_stale":
                    self.assertIn("denied", report["limitations"])
                    self.assertEqual(report["stopReason"], "denied")
                    self.assertIn("permission", report["nextCheck"])
                else:
                    self.assertEqual(report["stopReason"], "evidence_gap")
                    self.assertIn("nested step", report["nextCheck"])

    def test_sibling_denial_and_timeout_remain_after_withdrawing_a_partial_owner(self):
        for status, reason in ((403, "denied"), (None, "timeout")):
            with self.subTest(status=status):
                state, active = self.pending("page2_timeout", sibling_status=status)
                evidence(state, "item:79")["hasStats"] = True
                result = revalidate_report(state, source=active)
                self.assertIn(reason, result["report"]["limitations"])
                self.assertIn("invalid_child", result["report"]["limitations"])
                self.assertNotIn("partial", result["report"]["limitations"])
                self.assertEqual(result["report"]["stopReason"], reason)
                self.assertEqual(result, revalidate_report(result, source=active))
                self.assertEqual(self.trial.paths, [USERS, USERS])

    def before_report(self, trial):
        first = trial.first
        saver = InMemorySaver()
        config = {"configurable": {"thread_id": "selected-stop"}}
        graph = build_graph(first.request, evidence_source=first, limits=first.limits, checkpointer=saver)
        graph.invoke(initial_state(first.request, first.limits), config, interrupt_before=["publish_report"],
                     durability="sync")
        self.assertEqual(graph.get_state(config).next, ("publish_report",))
        trial.saved = saver.get_tuple(config)
        return trial.saved.checkpoint["channel_values"]

    def test_expired_stop_is_replaced_on_both_sides_of_the_final_route(self):
        for name in ("page2_missing", "page2_timeout", "denied_stale"):
            for routed in (False, True):
                with self.subTest(source=name, already_routed=routed):
                    trial = DirectInvestigation(sources()[name])
                    state = self.before_report(trial) if routed else trial.after_review(3)
                    evidence(state, "item:79")["hasStats"] = True
                    trial.paths.clear()
                    result = trial.resume(state)
                    report, stop = result["report"], result["steps"][-1]
                    self.assertEqual(report["stopReason"], "denied" if name == "denied_stale" else "evidence_gap")
                    self.assertFalse({"partial", "not_found", "timeout"}.intersection(report["limitations"]))
                    self.assertIn("invalid_child", report["limitations"])
                    self.assertEqual(stop["reason"], report["stopReason"])
                    self.assertEqual(stop["missing"], report["limitations"])
                    self.assertEqual(result, revalidate_report(result, source=trial.active))
                    self.assertEqual(trial.paths, [USERS, USERS])

    def test_only_the_siblings_own_404_survives_a_withdrawn_second_page(self):
        for status in (404, 503):
            with self.subTest(sibling=status):
                trial = DirectInvestigation(sources()["page2_missing"])
                trial.case["responses"][FIRST]["status"] = status
                state = run(trial.first)["investigation"]
                self.assertIn("not_found", state["report"]["limitations"])
                evidence(state, "item:79")["hasStats"] = True
                trial.paths.clear()
                direct = revalidate_report(state, source=trial.first)
                result = trial.resume(state | {"reader_state": trial.first.snapshot()})
                self.assertEqual(result, direct)
                self.assertEqual(result["report"]["stopReason"], "unavailable")
                self.assertEqual("not_found" in result["report"]["limitations"], status == 404)
                self.assertNotIn("partial", result["report"]["limitations"])
                self.assertEqual(result["steps"][1], state["steps"][1])
                self.assertEqual(trial.paths, [USERS, USERS])

    def test_withdrawn_query_cannot_clear_budget_or_override_a_failed_authorization(self):
        trial = DirectInvestigation(sources()["complete"])
        trial.ledger.limit = 18
        state = self.before_report(trial)
        self.assertEqual(state["route"]["reason"], "budget_exhausted")
        evidence(state, "item:79")["hasStats"] = True
        trial.paths.clear()
        result = trial.resume(state)
        self.assertEqual(result["report"]["stopReason"], "budget_exhausted")
        self.assertIn("budget_exhausted", result["report"]["limitations"])
        self.assertNotIn("partial", result["report"]["limitations"])
        self.assertEqual(trial.paths, [USERS, USERS])

        trial = DirectInvestigation(sources()["page2_missing"])
        state = run(trial.first)["investigation"]
        evidence(state, "item:79")["hasStats"] = True
        trial.paths.clear()
        reader = trial.reader()
        reader.recheck_resume_access()
        reader.restore(trial.first.snapshot())
        trial.case["responses"][USERS]["status"] = 403
        reader.recheck_publication_access()
        denied = revalidate_report(state, source=reader)
        self.assertEqual(denied["report"]["stopReason"], "denied")
        self.assertEqual(denied["report"]["limitations"], ["denied"])
        self.assertFalse(denied["evidence"] or denied["report"]["facts"])
        self.assertEqual(denied, revalidate_report(denied, source=reader))
        self.assertEqual(trial.paths, [USERS, USERS])
