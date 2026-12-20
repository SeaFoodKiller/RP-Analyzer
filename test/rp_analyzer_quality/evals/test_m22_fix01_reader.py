"""Projection and dispatch rules shared by first reads and fresh, authorized readers."""

from copy import deepcopy
import unittest

from rp_analyzer_agent.adapters.reportportal.access import Target, Unreadable
from rp_analyzer_agent.adapters.reportportal.durable import DurableReader, retain_response

from .datasets.dev.m22.fix01 import SUITE
from .datasets.dev.m22.inputs import USERS, sources
from .test_m22_recovery_reader import FakeLedger


class SuiteProjection(unittest.TestCase):
    def setUp(self):
        self.case = sources()["complete"]
        self.wire = self.case["responses"][SUITE]["body"]
        self.ledger = FakeLedger()
        self.sent = []

    def reader(self):
        def get(path, timeout):
            self.sent.append(path)
            return deepcopy(self.case["responses"][path])
        return DurableReader(Target(**self.case["target"]), get, 24, 30, ledger=self.ledger)

    def test_only_checked_null_can_be_reused_as_an_explicit_root(self):
        self.wire.update(parent=None, rootVerified=False)
        suite = self.reader().get("suite", "/item/51", 51)
        self.assertIsNone(suite["parent"])
        self.assertIs(suite["rootVerified"], True)
        fresh = self.reader()
        fresh.check_membership()
        self.assertEqual(suite, fresh.get("suite", "/item/51", 51))
        self.assertEqual([USERS, SUITE, USERS], self.sent)
        del suite["rootVerified"]
        self.ledger.replies[SUITE] = ("ok", suite)
        with self.assertRaisesRegex(Unreadable, "invalid_binding"):
            fresh.get("suite", "/item/51", 51)
        self.assertEqual(1, self.sent.count(SUITE))

    def test_an_untrusted_marker_cannot_hide_an_invalid_parent(self):
        self.wire.update(parent={"nested": ["private"]}, rootVerified=True)
        with self.assertRaisesRegex(Unreadable, "invalid_binding"):
            self.reader().get("suite", "/item/51", 51)
        self.assertEqual(("invalid_binding", None), self.ledger.replies[SUITE])
        self.assertNotIn("private", str(self.ledger.replies))
        fresh = self.reader()
        fresh.check_membership()
        with self.assertRaisesRegex(Unreadable, "invalid_binding"):
            fresh.get("suite", "/item/51", 51)
        self.assertEqual([USERS, SUITE, USERS], self.sent)

    def test_absent_parent_is_not_synthesized_from_an_input_marker(self):
        projected = retain_response("suite", self.wire | {"rootVerified": True})
        self.assertNotIn("parent", projected)
        self.assertNotIn("rootVerified", projected)
        for value in (False, True, 0, [], {}, "", 1.5):
            with self.subTest(value=value), self.assertRaisesRegex(Unreadable, "invalid_binding"):
                retain_response("suite", self.wire | {"parent": value})


class ReservationWindow(unittest.TestCase):
    def setUp(self):
        self.case = sources()["complete"]
        self.observed = []
        self.now = 0.0

    def reader(self, ledger, wait, remaining, *, fail=False):
        reserve = ledger.reserve

        def advance(operation, *args):
            reserve(operation, *args)
            self.now += wait
            ledger.seconds = remaining

        def send(path, timeout):
            self.observed.append((path, timeout))
            if fail:
                raise TimeoutError
            return self.case["responses"][path]

        ledger.reserve = advance
        return DurableReader(Target(**self.case["target"]), send, ledger.limit, 30,
                             lambda: self.now, ledger=ledger)

    def test_final_authorization_uses_its_paid_slot_and_the_tightest_limit(self):
        for before, wait, after, expected in ((4, 1, 6, 4), (120, 29, 90, 1), (3, 0, 0.25, 0.25)):
            with self.subTest(before=before, wait=wait, after=after):
                ledger = FakeLedger(limit=1)
                ledger.seconds = before
                self.observed.clear()
                self.reader(ledger, wait, after).check_membership()
                self.assertEqual([(USERS, expected)], self.observed)
                self.assertEqual(0, ledger.left()[0])
                self.assertEqual("ok", ledger.attempts[0]["outcome"])

    def test_expiry_before_dispatch_cannot_be_counted_as_a_transport_timeout(self):
        for wait, left in ((30, 10), (30.01, 10), (0, 0), (0, -0.1)):
            with self.subTest(wait=wait, left=left):
                ledger = FakeLedger(limit=1)
                with self.assertRaisesRegex(Unreadable, "timeout"):
                    self.reader(ledger, wait, left).check_membership()
                self.assertEqual([], self.observed)
                self.assertEqual(0, ledger.left()[0])
                self.assertEqual("not_sent", ledger.attempts[0]["outcome"])

    def test_a_timeout_in_transport_is_a_distinct_charged_failure(self):
        ledger = FakeLedger(limit=1)
        with self.assertRaisesRegex(Unreadable, "timeout"):
            self.reader(ledger, 29, 8, fail=True).check_membership()
        self.assertEqual([(USERS, 1)], self.observed)
        self.assertEqual("timeout", ledger.attempts[0]["outcome"])
        self.assertEqual(0, ledger.left()[0])
