"""Exercise scoped log refusal and failed-query ownership across graph restarts."""

import unittest
from unittest.mock import call, patch

from rp_analyzer_agent.adapters.reportportal import run
from rp_analyzer_agent.investigation import revalidate_report

from ..integration.m22_fix02_direct import DirectInvestigation
from .datasets.dev.m21.fix01 import FIRST, LAST, LOGS, PREFIX
from .datasets.dev.m22.fix04 import sources
from .datasets.dev.m22.inputs import USERS


class LogOwnership(unittest.TestCase):
    def test_denial_survives_conflict_and_publication_without_replaying_denied_pages(self):
        for name, limits, facts in (
            ("denied_shared", ["denied", "invalid", "conflict"], ["attempt_failed"]),
            ("denied_distinct", ["denied"], ["attempt_failed", "status_mismatch"]),
        ):
            with self.subTest(source=name):
                trial = DirectInvestigation(sources()[name])
                state = run(trial.first)["investigation"]
                report = state["report"]
                self.assertEqual(report["facts"], facts)
                self.assertEqual(report["limitations"], limits)
                self.assertEqual(report["stopReason"], "denied")
                self.assertEqual(report["nextCheck"], "Recheck read permission before retrying this scope.")
                self.assertEqual(state["steps"][-1]["reason"], "denied")
                self.assertEqual(state["steps"][-1]["missing"], limits)
                if "conflict" in limits:
                    self.assertFalse(any(row["source"] == "logs" for row in state["evidence"]))
                    self.assertEqual([step["refs"] for step in state["steps"][1:3]], [[], []])
                denied_page = LOGS.format(75, 2)
                self.assertEqual([p for p in trial.paths if "/log?" in p], [FIRST, denied_page, PREFIX, LAST])
                self.assertEqual(state, revalidate_report(state, source=trial.first))
                offset = len(trial.paths)
                with patch.object(trial.ledger, "cached", wraps=trial.ledger.cached) as cached:
                    resumed = trial.resume(state | {"reader_state": trial.first.snapshot()})
                self.assertEqual(resumed, state)
                self.assertEqual(trial.paths[offset:], [USERS, USERS])
                self.assertNotIn(call(FIRST), cached.call_args_list)
                self.assertNotIn(call(denied_page), cached.call_args_list)

    def test_only_a_shared_id_withdraws_the_sibling_assertion_after_restart(self):
        for name, stop, limits, mismatch in (
            ("denied_shared", "denied", ["denied", "invalid", "conflict"], False),
            ("denied_distinct", "denied", ["denied"], True),
            ("tied_shared", "conflict", ["invalid", "conflict"], False),
            ("tied_distinct", "invalid", ["invalid_time", "invalid"], True),
        ):
            with self.subTest(source=name):
                trial = DirectInvestigation(sources()[name])
                state = trial.after_review(2)
                state["gaps"] = [] if stop == "denied" else ["denied"]
                offset = len(trial.paths)
                result = trial.resume(state)
                self.assertEqual(trial.paths[offset:], [USERS, USERS, PREFIX, USERS, LAST, USERS])
                self.assertEqual(result["remaining"], dict(actions=0, reads=0))
                self.assertEqual(result["report"]["stopReason"], stop)
                self.assertEqual(result["report"]["limitations"], limits)
                self.assertEqual("status_mismatch" in result["report"]["facts"], mismatch)
                self.assertEqual(result, revalidate_report(result, source=trial.active))

    def test_inconsistent_failed_query_ownership_blocks_resume_before_sibling_read(self):
        for change in ("missing", "extra"):
            with self.subTest(change=change):
                trial = DirectInvestigation(sources()["tied_shared"])
                state = trial.after_review(2)
                owners = state["reader_state"]["log_owners"]
                if change == "missing":
                    owners.remove([910, 75])
                else:
                    owners.append([7443, 75])
                offset = len(trial.paths)
                with self.assertRaisesRegex(ValueError, "incompatible"):
                    trial.resume(state)
                self.assertEqual(trial.paths[offset:], [USERS])

    def test_legacy_owner_lists_need_a_replayable_source(self):
        for name in ("tied_shared", "denied_shared"):
            with self.subTest(source=name):
                trial = DirectInvestigation(sources()[name])
                state = trial.after_review(2)
                del state["reader_state"]["withdrawn_ownership"]
                if name == "tied_shared":
                    report = trial.resume(state)["report"]
                    self.assertEqual(report["facts"], ["attempt_failed"])
                    self.assertEqual(report["stopReason"], "conflict")
                else:
                    offset = len(trial.paths)
                    with self.assertRaisesRegex(ValueError, "incompatible"):
                        trial.resume(state)
                    self.assertEqual(trial.paths[offset:], [USERS])
