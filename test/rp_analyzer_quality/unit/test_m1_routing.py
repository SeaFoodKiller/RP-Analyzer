"""Routing, authorization and charging do not depend on a data pack."""

from dataclasses import replace
import unittest

from rp_analyzer_agent.investigation.execution import execute_read
from rp_analyzer_agent.investigation.routing import Skill, select_next_check
from test.rp_analyzer_quality.unit.test_m1_reads import LIMITS, OfflineSource, REQUEST


CHECK = Skill("inspect", "logs", 7, "attempt", "assertion")
BUDGET = dict(actions=2, reads=3)


class TestNextCheck(unittest.TestCase):
    def test_cheapest_first_then_stable_skill_id(self):
        checks = [replace(CHECK, id="a", cost=2), CHECK, replace(CHECK, id="b")]
        for order in (checks, checks[::-1]):
            decision = select_next_check(order, [], BUDGET)
            self.assertEqual("b", decision["skill"])
            self.assertEqual("run", decision["action"])

    def test_no_skill_conflict_permission_and_limits_are_distinct(self):
        for gaps, reason in [([], "no_skill"), (["conflict"], "conflict"), (["denied"], "denied")]:
            self.assertEqual(reason, select_next_check([], gaps, BUDGET)["reason"])
        for field in ("actions", "reads"):
            result = select_next_check([CHECK], [], BUDGET | {field: 0})
            self.assertEqual("budget_exhausted", result["reason"])

    def test_unchanged_skill_stops_until_a_new_revision(self):
        previous = select_next_check([CHECK], [], BUDGET)
        stop = select_next_check([CHECK], [], BUDGET, tried=[previous])
        self.assertEqual("repeated_check", stop["reason"])
        changed = replace(CHECK, version="next")
        self.assertEqual("run", select_next_check([changed], [], BUDGET, tried=[previous])["action"])

    def test_partial_retry_hint_does_not_trigger_an_identical_second_read(self):
        source = OfflineSource()
        source.reads["logs"].update(outcome="partial", total=1, repeat=True)
        result = source.run()
        self.assertEqual("repeated_check", result["report"]["stopReason"])
        self.assertEqual([("items", 7), ("logs", 7)], source.calls)

    def test_binding_spends_the_only_action_and_preserves_facts(self):
        source = OfflineSource()
        result = source.run(limits=LIMITS | dict(actions=1, reads=1))
        self.assertEqual([("items", 7)], source.calls)
        self.assertEqual("budget_exhausted", result["report"]["stopReason"])
        self.assertIn("attempt_failed", result["report"]["facts"])
        self.assertEqual({"actions": 0, "reads": 0}, result["remaining"])

    def test_timeout_charges_failed_call_and_discards_late_rows(self):
        class SlowSource(OfflineSource):
            now = 0

            def read(self, operation, item_id):
                if operation == "logs":
                    self.now += 31
                return super().read(operation, item_id)

        source = SlowSource()
        result = source.run(clock=lambda: source.now)
        self.assertEqual("timeout", result["report"]["stopReason"])
        self.assertEqual({"actions": 6, "reads": 14}, result["remaining"])
        self.assertNotIn("logs_empty", result["report"]["facts"])

    def test_invalid_principal_stops_before_the_first_read(self):
        source = OfflineSource()
        result = source.run(request=REQUEST | dict(authority="unrecognized"))
        self.assertEqual("invalid_scope", result["report"]["stopReason"])
        self.assertEqual([], source.calls)

    def test_executor_rejects_a_swapped_target_or_non_read_operation(self):
        source = OfflineSource()
        check = Skill("bind_failed_attempt", "items", 7, "scope", "attempt")
        route = select_next_check([check], [], BUDGET)
        state = {"request": REQUEST, "steps": [], "remaining": BUDGET}
        for change in (dict(itemId=8), dict(operation="edit"), dict(skill="unknown")):
            result = execute_read(state, route | change, source, lambda: 0, 10)
            self.assertEqual("invalid", result.outcome)
        self.assertEqual([], source.calls)

    def test_resolver_respects_current_denial(self):
        source = OfflineSource()
        source.permitted = lambda operation: operation != "logs"
        result = source.run()
        self.assertEqual([("items", 7)], source.calls)
        self.assertEqual("denied", result["report"]["stopReason"])

    def test_revocation_before_publication_withdraws_only_dependent_evidence(self):
        class RevokedSource(OfflineSource):
            log_permissions = 0

            def permitted(self, operation):
                if operation == "logs":
                    self.log_permissions += 1
                # Resolve, execute, receive and verify succeed. Publication loses access.
                return operation != "logs" or self.log_permissions <= 4

        result = RevokedSource().run()
        self.assertEqual("denied", result["report"]["stopReason"])
        self.assertIn("attempt_failed", result["report"]["facts"])
        self.assertNotIn("logs_empty", result["report"]["facts"])
        self.assertNotIn("logs", {e["source"] for e in result["evidence"]})

    def test_profile_maxima_are_enforced_before_any_read(self):
        source = OfflineSource()
        for override in [dict(actions=9), dict(reads=17), dict(seconds=31)]:
            with self.assertRaises(ValueError):
                source.run(limits=LIMITS | override)
        self.assertEqual([], source.calls)
