"""Adjacent graph controls for FIX-04. No PostgreSQL, live origin or model."""

import unittest
from unittest.mock import patch

from rp_analyzer_agent.adapters.reportportal import run
from rp_analyzer_agent.investigation import revalidate_report

from ..integration.m22_fix02_direct import DirectInvestigation
from .datasets.dev.m21.fix01 import FIRST, LAST, LOGS, PREFIX
from .datasets.dev.m22.fix04 import sources
from .datasets.dev.m22.inputs import USERS
from .m22.fix04_audit import verify_findings


class FailedQueryOwnership(unittest.TestCase):
    def check_restart(self, case: dict, change: str) -> None:
        trial = DirectInvestigation(case)
        publishing = change == "publish"
        if publishing:
            state = run(trial.first)["investigation"] | {"reader_state": trial.first.snapshot()}
        else:
            state = trial.after_review(2)
        owners = state["reader_state"]["log_owners"]
        if change == "clear":
            state["gaps"] = []
        elif change == "stale":
            state["gaps"] = ["denied", "budget_exhausted", "conflict"]
        elif change == "remove-first":
            del owners[0]
        elif change == "remove-last":
            del owners[-1]
        elif change == "remove-all":
            owners.clear()
        elif change == "add-owner":
            owners.append([8963, 75])

        offset = len(trial.paths)
        with patch.object(trial.ledger, "cached", wraps=trial.ledger.cached) as lookup:
            try:
                result = trial.resume(state)
            except ValueError as exc:
                # Only an inconsistent ownership table permits a refusal.
                self.assertIn(change, ("remove-first", "remove-last", "remove-all", "add-owner"))
                self.assertEqual(str(exc), "incompatible")
                self.assertEqual(trial.paths[offset:], [USERS])
            else:
                verify_findings(case, result)
                self.assertEqual(revalidate_report(result, source=trial.active), result)
                expected = [USERS, USERS] if publishing else [USERS, USERS, PREFIX, USERS, LAST, USERS]
                self.assertEqual(trial.paths[offset:], expected)

        self.assertEqual(trial.paths, [entry["path"] for entry in trial.ledger.attempts])
        denied_page = LOGS.format(75, 2)
        if denied_page in case["responses"]:
            self.assertEqual(trial.paths.count(denied_page), 1)
            self.assertFalse({FIRST, denied_page} & {call.args[0] for call in lookup.call_args_list})

    def test_false_summary_cannot_erase_a_refusal_or_invent_one(self):
        for name, case in sources().items():
            for change in ("intact", "publish", "clear", "stale"):
                with self.subTest(case=name, change=change):
                    self.check_restart(case, change)

    def test_missing_denied_owner_cannot_license_a_conflicting_sibling(self):
        for name in ("denied_shared", "denied_distinct"):
            for change in ("remove-first", "remove-last", "remove-all", "add-owner"):
                with self.subTest(case=name, change=change):
                    self.check_restart(sources()[name], change)

    def test_tied_log_times_do_not_erase_ownership_on_restart(self):
        for name in ("tied_shared", "tied_distinct"):
            for change in ("remove-first", "remove-last", "remove-all", "add-owner"):
                with self.subTest(case=name, change=change):
                    self.check_restart(sources()[name], change)
