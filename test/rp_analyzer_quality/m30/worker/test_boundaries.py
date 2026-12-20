"""Worker policy checks. Native recovery requires the separate process suite."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from rp_analyzer_agent.adapters.reportportal.access import Reader, Unreadable
from rp_analyzer_agent.recovery.database import Stop
from rp_analyzer_agent.service.evidence import (
    ProjectReader, ProjectScope, ProjectSource, compare_sources, require_finished,
)
from rp_analyzer_agent.service.worker_ledger import ServiceLedger, attempt_digest, checked_attempts


class ReaderBoundary(unittest.TestCase):
    def test_ordinary_account_and_exact_project_are_required(self):
        scope = SimpleNamespace(target=ProjectScope("reader", "lab"))
        body = dict(userId="reader", userRole="USER", assignedProjects={"lab": {"projectRole": "MEMBER"}})
        ProjectReader.verify_identity(scope, body)
        for changed in (dict(userId="other"), dict(assignedProjects={}), dict(userRole="ADMINISTRATOR")):
            with self.subTest(changed=changed), self.assertRaises(Unreadable):
                ProjectReader.verify_identity(scope, body | changed)
        with self.assertRaises(Unreadable):
            Reader.verify_identity(scope, body)

    def test_unfinished_is_distinct_from_a_passed_attempt(self):
        require_finished({"status": "FAILED", "endTime": "2026-01-01T00:00:00Z"})
        with self.assertRaisesRegex(Stop, "NOT_READY"):
            require_finished({"status": "IN_PROGRESS"})
        with self.assertRaisesRegex(Stop, "INVALID_TARGET"):
            require_finished({"status": "PASSED", "endTime": "2026-01-01T00:00:00Z"})

    def test_fresh_comparison_ignores_json_key_order_but_not_changed_assertions(self):
        assertion = {"id": "status", "expected": "READY", "actual": "PENDING"}
        meta = dict(number=1, size=20, totalElements=1, totalPages=1)
        entry = dict(operation="logs", purpose="observe", outcome="ok", target=1,
                     response=dict(content=[dict(id=10, assertion=assertion)], page=meta))
        ledger = SimpleNamespace(journal=lambda: [entry])
        message = '{"assertion":{"actual":"PENDING","id":"status","expected":"READY"}}'
        body = dict(content=[dict(id=10, message=message)], page=meta)
        reader = SimpleNamespace(fresh=lambda row: body)
        self.assertEqual(compare_sources(ledger, reader, "publish"), set())
        body["content"][0]["message"] = message.replace("PENDING", "CANCELLED")
        with self.assertRaisesRegex(Stop, "SOURCE_CHANGED"):
            compare_sources(ledger, reader, "publish")

    def test_crash_after_changed_response_does_not_erase_a_conflict(self):
        original = dict(operation="item", purpose="observe", outcome="ok", path="/item/1",
                        response={"uuid": "old"})
        changed = original | dict(purpose="publish", response={"uuid": "new"})
        ledger = SimpleNamespace(journal=lambda: [original, changed])
        reader = SimpleNamespace(check_membership=lambda: None, fresh=lambda _: self.fail("retried"))
        with self.assertRaisesRegex(Stop, "SOURCE_CHANGED"):
            compare_sources(ledger, reader, "resume")

    def test_page_refusal_blocks_all_physical_rereads_of_that_owner(self):
        page = dict(operation="logs", purpose="observe", outcome="ok", target=3, path="/logs", response={})
        refused = page | dict(outcome="denied", response={"status": 403})
        ledger = SimpleNamespace(journal=lambda: [page, refused])
        reader = SimpleNamespace(check_membership=lambda: None, fresh=lambda _: self.fail("reopened"))
        self.assertEqual(compare_sources(ledger, reader, "resume"), {3})

    def test_late_log_refusal_preserves_only_independently_verified_claims(self):
        source = SimpleNamespace(_reader=SimpleNamespace(withheld=set(), denied_owners=set()),
                                 _queries={}, _query_failures={}, _digests={"3": "digest"}, snapshot=lambda: {})
        state = dict(
            steps=[dict(operation="logs", itemId=3, outcome="complete", refs=["log:4"])],
            evidence=[dict(source="items", id="item:3"), dict(source="logs", id="log:4", itemId=3)],
            claims=[dict(id="attempt_failed", support=["item:3"], oppose=[]),
                    dict(id="status_mismatch", support=["item:3", "log:4"], oppose=[])],
            decisions=[dict(claimId="attempt_failed"), dict(claimId="status_mismatch")],
        )
        ProjectSource.withdraw(source, state, {3})
        self.assertEqual([claim["id"] for claim in state["claims"]], ["attempt_failed"])
        self.assertEqual(state["decisions"], [{"claimId": "attempt_failed"}])
        self.assertEqual(state["steps"][0]["outcome"], "denied")
        self.assertEqual(state["steps"][0]["refs"], [])
        self.assertFalse(source._digests)


class LedgerBoundary(unittest.TestCase):
    def test_expiry_exception_is_not_a_lease_extension(self):
        deadline = datetime(2026, 1, 1, tzinfo=UTC)
        row = dict(lease_until=deadline, deadline=deadline)
        ServiceLedger.check_lease(row, deadline, True)
        with self.assertRaisesRegex(Stop, "DEADLINE_EXCEEDED"):
            ServiceLedger.check_lease(row, deadline, False)
        row["lease_until"] -= timedelta(seconds=1)
        with self.assertRaisesRegex(Stop, "stale"):
            ServiceLedger.check_lease(row, row["lease_until"], True)

    def test_observation_cannot_be_reused_as_a_recheck_or_early_expiry(self):
        deadline = datetime(2026, 1, 1, tzinfo=UTC)
        row = dict(job="a", revision=1, generation=1, snapshot="scope", used=1,
                   spec=dict(http_limit=2), deadline=deadline)
        entry = dict(job="a", revision=1, generation=1, execution="run", seq=1, purpose="observe",
                     operation="identity", path="/api/users", target=None, page=None,
                     outcome="not_sent", saved_at=deadline, response=None)
        entry["checksum"] = attempt_digest(entry, "scope")
        db = SimpleNamespace(execute=lambda *_: SimpleNamespace(fetchall=lambda: [entry]))
        self.assertEqual(checked_attempts(db, row), [entry])
        for change in (dict(purpose="resume"), dict(saved_at=deadline - timedelta(microseconds=1))):
            with patch.dict(entry, change), self.assertRaises(Stop):
                checked_attempts(db, row)
