"""Reconcile graph diagnostics with the real RP reader on synthetic replies."""

import unittest

from langgraph.checkpoint.memory import InMemorySaver

from rp_analyzer_agent.adapters.reportportal import run
from rp_analyzer_agent.investigation import build_graph, initial_state, revalidate_report
from rp_analyzer_agent.investigation.verification import publish_report

from ..integration.m22_fix02_direct import DirectInvestigation
from .datasets.dev.m21.fix01 import FIRST, LAST, PREFIX, ROOT
from .datasets.dev.m21.inputs import combined_cases
from .datasets.dev.m22.inputs import USERS, sources
from .test_m22_fix01_binding import evidence


class RecordedLimits(unittest.TestCase):
    def test_stale_barriers_do_not_skip_a_pending_owner_or_taint_a_complete_report(self):
        for count, remaining in ((1, [FIRST, PREFIX, LAST]), (2, [PREFIX, LAST]), (3, [])):
            with self.subTest(after_review=count):
                trial = DirectInvestigation(sources()["complete"])
                state = trial.after_review(count)
                state["gaps"] = ["budget_exhausted", "invalid_scope", "conflict", "denied", "invalid_assertion"]
                trial.paths.clear()
                result = trial.resume(state)
                self.assertEqual(trial.paths, [USERS, *(p for path in remaining for p in (USERS, path)), USERS])
                self.assertEqual(result["report"]["facts"], ["attempt_failed", "status_mismatch"])
                self.assertEqual(result["report"]["limitations"], [])
                self.assertEqual(result["report"]["stopReason"], "complete")
                self.assertEqual(result, revalidate_report(result, source=trial.active))

    def test_publication_recovers_known_limits_even_with_a_false_complete_stop(self):
        cases = combined_cases() | sources()
        for name, stop, limits in (
            ("invalid_assertion", "evidence_gap", ["invalid_assertion"]),
            ("denied_stale", "denied", ["denied"]),
            ("page2_timeout", "timeout", ["timeout", "partial"]),
            ("page2_missing", "partial", ["not_found", "partial"]),
            ("wrong_owner", "invalid_binding", ["invalid_binding", "invalid"]),
        ):
            with self.subTest(name=name):
                trial = DirectInvestigation(cases[name])
                state = run(trial.first)["investigation"]
                state["steps"][-1].update(reason="complete", missing=[])
                state["report"].update(stopReason="complete", limitations=[], nextCheck=None)
                trial.paths.clear()
                direct = publish_report(state, [], "complete", source=trial.first)
                self.assertEqual((direct["stopReason"], direct["limitations"]), (stop, limits))
                restored = trial.resume(state | {"reader_state": trial.first.snapshot(), "gaps": []})
                self.assertEqual(restored["report"], direct)
                self.assertEqual(restored["steps"][-1]["missing"], limits)
                self.assertEqual(restored["steps"][-1]["reason"], stop)
                self.assertEqual(restored, revalidate_report(restored, source=trial.active))
                self.assertEqual(trial.paths, [USERS, USERS])

    def test_only_valid_owners_contribute_parse_errors_after_withdrawal(self):
        for malformed_sibling in (False, True):
            with self.subTest(malformed_sibling=malformed_sibling):
                trial = DirectInvestigation(combined_cases()["invalid_assertion"])
                if malformed_sibling:
                    first = trial.case["responses"][FIRST]["body"]
                    first["page"].update(totalElements=1, totalPages=1)
                    first["content"] = [dict(id=7441, itemId=75, time="2026-01-02T14:05:06Z", message="{broken")]
                state = run(trial.first)["investigation"]
                evidence(state, "item:79")["hasStats"] = True
                trial.paths.clear()
                direct = revalidate_report(state, source=trial.first)
                restored = trial.resume(state | {"reader_state": trial.first.snapshot(), "gaps": []})
                self.assertEqual(restored, direct)
                self.assertEqual(restored, revalidate_report(restored, source=trial.active))
                self.assertEqual(restored["steps"][1], state["steps"][1])
                self.assertEqual(restored["steps"][2]["refs"], [])
                limits = ["invalid_child", "unsupported_claim"]
                if malformed_sibling:
                    limits.insert(0, "invalid_assertion")
                self.assertEqual(restored["report"]["limitations"], limits)
                self.assertEqual(trial.paths, [USERS, USERS])

    def test_unsent_second_page_and_saved_service_failure_have_distinct_limits(self):
        for limit, reason in ((18, "budget_exhausted"), (24, "unavailable")):
            with self.subTest(limit=limit):
                trial = DirectInvestigation(sources()["complete"])
                trial.ledger.limit = limit
                trial.case["responses"][LAST]["status"] = 503
                state = trial.after_review(3)
                self.assertEqual(LAST in trial.paths, limit == 24)
                state["gaps"] = []
                trial.paths.clear()
                result = trial.resume(state)
                self.assertEqual(result["report"]["stopReason"], reason)
                self.assertEqual(result["report"]["limitations"], [reason, "partial"])
                self.assertEqual(result, revalidate_report(result, source=trial.active))
                self.assertEqual(trial.paths, [USERS, USERS])

    def test_denial_cannot_be_relabelled_as_a_transport_failure_to_resume(self):
        trial = DirectInvestigation(sources()["denied_stale"])
        state = trial.after_review(3)
        state["steps"][-1]["outcome"] = "timeout"
        state["gaps"] = []
        trial.paths.clear()
        with self.assertRaisesRegex(ValueError, "Inconsistent log denials"):
            trial.resume(state)
        self.assertEqual(trial.paths, [USERS])

    def test_terminal_balance_must_still_match_the_paid_reads(self):
        trial = DirectInvestigation(sources()["complete"])
        state = run(trial.first)["investigation"]
        state["remaining"] = state["steps"][-1]["remaining"] = dict(actions=1, reads=1)
        with self.assertRaisesRegex(ValueError, "Inconsistent investigation budget"):
            revalidate_report(state, source=trial.first)

    def test_failed_inventory_is_rebuilt_from_the_recorded_lookup(self):
        for status, stop, limits in (
            (503, "unavailable", ["unavailable"]),
            (404, "unavailable", ["not_found", "unavailable"]),
            (None, "timeout", ["timeout"]),
            (200, "invalid_binding", ["invalid_binding", "invalid"]),
        ):
            for stale in ([], ["denied"]):
                with self.subTest(status=status, stale=stale):
                    trial = DirectInvestigation(sources()["complete"])
                    launch = trial.case["responses"][ROOT + "/launch/43"]
                    launch["status"] = status
                    if status == 200:
                        del launch["body"]["uuid"]
                    saver = InMemorySaver()
                    config = {"configurable": {"thread_id": "failed-inventory"}}
                    first = trial.first
                    graph = build_graph(first.request, evidence_source=first, limits=first.limits, checkpointer=saver)
                    graph.invoke(initial_state(first.request, first.limits), config, interrupt_after=["review_findings"],
                                 durability="sync")
                    trial.saved = saver.get_tuple(config)
                    state = trial.saved.checkpoint["channel_values"]
                    state["gaps"] = stale
                    trial.paths.clear()
                    result = trial.resume(state)
                    report = result["report"]
                    self.assertEqual((report["stopReason"], report["limitations"]), (stop, limits))
                    self.assertEqual(report, publish_report(result, [], "complete", source=trial.active))
                    self.assertEqual(result, revalidate_report(result, source=trial.active))
                    self.assertFalse(result["evidence"] or report["facts"])
                    self.assertEqual(trial.paths, [USERS, USERS])

    def test_an_unexplained_terminal_edge_cannot_skip_a_permitted_read(self):
        for count, budget in ((1, 3), (2, 3), (1, 1)):
            with self.subTest(review=count, budget=budget):
                trial = DirectInvestigation(sources()["complete"])
                state = trial.after_review(count, budget)
                state["gaps"] = ["budget_exhausted"]
                # Let the previous worker consume the bad gap and save a stop.
                saver = InMemorySaver()
                config = {"configurable": {"thread_id": "early-stop", "checkpoint_ns": ""}}
                saved = trial.saved
                saver.put(config, saved.checkpoint, saved.metadata, saved.checkpoint["channel_versions"])
                graph = build_graph(trial.first.request, evidence_source=trial.first, limits=state["limits"],
                                    checkpointer=saver)
                graph.invoke(None, config, interrupt_before=["publish_report"], durability="sync")
                self.assertEqual(graph.get_state(config).next, ("publish_report",))
                trial.saved = saver.get_tuple(config)
                state = trial.saved.checkpoint["channel_values"]
                trial.paths.clear()
                if budget > count:
                    with self.assertRaisesRegex(ValueError, "Inconsistent stop"):
                        trial.resume(state)
                    self.assertEqual(trial.paths, [USERS])
                else:
                    result = trial.resume(state)
                    self.assertEqual(result["report"]["stopReason"], "budget_exhausted")
                    self.assertEqual(trial.paths, [USERS, USERS])
