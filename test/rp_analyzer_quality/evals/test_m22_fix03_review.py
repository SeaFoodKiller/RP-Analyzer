"""Independent public controls. Only in-memory RP reads and temporary mock ledgers."""

from contextlib import suppress
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

import httpx

from rp_analyzer_agent.investigation import revalidate_report

from ..integration.m22_fix02_direct import DirectInvestigation
from . import test_m2judge_ledger as mock_judge
from .datasets.dev.m21.fix01 import FIRST, LAST, PREFIX
from .datasets.dev.m21.inputs import combined_cases
from .datasets.dev.m22.inputs import USERS, sources
from .experiments.m2judge import transport
from .m22.fix02_grades import expected_findings, verify_scope
from .test_m21_rp import replay


class RestoredEvidence(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = combined_cases() | sources()

    def test_two_stale_summaries_cannot_block_an_affordable_check_or_refund_a_paid_one(self):
        for barrier, limit, remaining in ((1, 3, [FIRST, PREFIX, LAST]), (2, 3, [PREFIX, LAST]), (2, 2, [])):
            with self.subTest(barrier=barrier, limit=limit):
                trial = DirectInvestigation(self.cases["complete"])
                state = trial.after_review(barrier, budget=limit)
                state["gaps"] = ["denied", "budget_exhausted"]
                state["decisions"][0]["claimId"] = "retry_status"
                trial.paths.clear()
                result = trial.resume(state)
                expected = [USERS, *(leg for path in remaining for leg in (USERS, path)), USERS]
                self.assertEqual(trial.paths, expected)
                report = result["report"]
                self.assertEqual(result["remaining"], dict(actions=0, reads=0))
                self.assertEqual(report["limitations"], [] if remaining else ["budget_exhausted"])
                self.assertEqual(report["stopReason"], "complete" if remaining else "budget_exhausted")
                self.assertEqual(report["facts"], ["attempt_failed"] + (["status_mismatch"] if remaining else []))

    def test_last_review_reconstructs_distinct_failures_and_preserves_the_eligible_retry(self):
        controls = [
            ("denied_stale", "denied", ["denied"]),
            ("invalid_assertion", "evidence_gap", ["invalid_assertion"]),
            ("page2_missing", "partial", ["not_found", "partial"]),
            ("page2_timeout", "timeout", ["timeout", "partial"]),
            ("retry_failed", "complete", []),
            ("retry_passed", "complete", []),
        ]
        for source, stop, gaps in controls:
            retry = source.startswith("retry_")
            for summary in ([], ["budget_exhausted"]):
                with self.subTest(source=source, summary=summary):
                    trial = DirectInvestigation(self.cases[source])
                    state = trial.after_review(2 if retry else 3)
                    state["gaps"] = summary.copy()
                    trial.paths.clear()
                    result = trial.resume(state)
                    report, terminal = result["report"], result["steps"][-1]
                    self.assertEqual((report["stopReason"], report["limitations"]), (stop, gaps))
                    self.assertEqual((terminal["reason"], terminal["missing"]), (stop, gaps))
                    self.assertEqual(report["facts"], ["attempt_failed"] + (["retry_status", "logs_empty"] if retry else []))
                    self.assertEqual(revalidate_report(deepcopy(result), source=trial.active), result)
                    self.assertEqual(trial.paths, [USERS, USERS])

    def test_latest_uncited_event_bounds_both_the_full_query_and_the_returned_prefix(self):
        for key, name in (("B1_complete", "complete"), ("B1_timeout", "page2_timeout")):
            case = self.cases[name]
            plan = expected_findings(key, case)
            state = replay(case)[0]["investigation"]
            rows = [r for r in state["evidence"] if r["id"] in {"logs:79", "log:910"}]
            self.assertEqual(len(rows), 2 if name == "complete" else 1)
            for row in rows:
                row["capturedAt"] = "2026-01-02T22:05:35+08:00"
            verify_scope(state, plan, case)
            for row in rows:
                row["launchId"] = 172
                with self.subTest(key=key, ref=row["id"]), self.assertRaises(ValueError):
                    verify_scope(state, plan, case)
                del row["launchId"]
            for row in rows:
                row["capturedAt"] = "2026-01-02T14:05:34.999999Z"
            with self.subTest(key=key, reason="uncited event"), self.assertRaises(ValueError):
                verify_scope(state, plan, case)


class JudgeIdentity(TestCase):
    def test_one_bad_usage_is_recoverable_unless_a_conflicting_identity_was_already_returned(self):
        normal_send = transport.generate_once

        def sdk_error_after_response(*args, **kwargs):
            with suppress(mock_judge.Blocked):
                normal_send(*args, **kwargs)
            raise TimeoutError("synthetic error after the mock response")

        for conflict, sdk_error in (({}, False), (dict(modelVersion="other"), False),
                                    (dict(provider="other"), True), (dict(modelVersion="other"), True)):
            with self.subTest(conflict=conflict, sdk_error=sdk_error):
                fixture = mock_judge.SingleLedger()
                try:
                    fixture.setUp()
                    reply = mock_judge.envelope(usageMetadata=dict(promptTokenCount=True), **conflict)
                    with mock_judge.open_ledger(fixture.path, fixture.study) as ledger:
                        fixture.run_once(ledger, fixture.dev[0])
                        send = sdk_error_after_response if sdk_error else normal_send
                        with patch.object(transport, "generate_once", send):
                            second = fixture.run_once(ledger, fixture.dev[1], reply=reply)
                    with mock_judge.open_ledger(fixture.path, fixture.study) as restarted:
                        if conflict:
                            with self.assertRaisesRegex(mock_judge.Blocked, "provider_stopped"):
                                fixture.run_once(restarted, fixture.dev[2])
                            self.assertFalse(second["identity_verified"])
                            self.assertEqual(len(fixture.calls), 2)
                            self.assertEqual(restarted.summary()["dev"]["reserved"], 2)
                        else:
                            self.assertEqual(second["reason"], "usage")
                            self.assertEqual(fixture.run_once(restarted, fixture.dev[2])["status"], "valid")
                            self.assertEqual(len(fixture.calls), 3)
                finally:
                    fixture.doCleanups()

    def test_unambiguous_wrong_model_survives_duplicate_and_nonfinite_nested_fields(self):
        for invalid in ('"usageMetadata":{"n":1,"n":2}', '"candidates":[{"score":NaN}]'):
            with self.subTest(invalid=invalid):
                fixture = mock_judge.SingleLedger()
                try:
                    fixture.setUp()
                    body = '{"modelVersion":"other",' + invalid + '}'
                    wire = httpx.MockTransport(lambda request: httpx.Response(200, content=body))
                    with mock_judge.open_ledger(fixture.path, fixture.study) as ledger:
                        fixture.run_once(ledger, fixture.dev[0])
                        mock_judge.send_one(ledger, fixture.dev[1], ledger.summary()["after"], "unit-test", wire)
                    with mock_judge.open_ledger(fixture.path, fixture.study) as restarted:
                        with self.assertRaisesRegex(mock_judge.Blocked, "provider_stopped"):
                            fixture.run_once(restarted, fixture.dev[2])
                        self.assertEqual(restarted.summary()["dev"]["reserved"], 2)
                finally:
                    fixture.doCleanups()
