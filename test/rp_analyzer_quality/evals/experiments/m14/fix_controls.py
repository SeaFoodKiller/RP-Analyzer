"""Crash the public sender boundary without network, credentials, private labels or real receipts."""

from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unittest

import httpx

from ...datasets.dev.closure.fix_inputs import faults
from . import live, suffix
from .live_sender import send_once
from .navigation import navigate
from .provider import propose
from .sdk_checks import HANDLE, VIEW, reply


class DeliveryRecovery(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.order = [k for k in live.ORDER if k[2] != "A"][:5]
        self.key = self.order[0]
        self.proposal = propose(self.key[2], VIEW, monotonic() + 5)
        self.proof = dict(view_sha256=live.trials.fingerprint(VIEW), wire_bytes=100,
                          **{k: self.proposal[k] for k in ("request_sha256", "config_sha256")})
        self.scenarios = faults()

    def open(self):
        return closing(live.Journal(self.path, "fixture", suffix=self.order, dry=True))

    def prepare(self, book, *, permit=True):
        book.start(self.key)
        book.reserve(self.key, self.proof)
        if permit:
            book.record_permit(self.key, self.proof["request_sha256"])

    def persist(self, book, proposal, transport, navigation):
        case, rep, arm = self.key
        terminal = dict(case_no=case, rep=rep, arm=arm, state="completed", proposal=proposal,
                        navigation=navigation, transport=transport)
        live.append(self.path / "trials.jsonl", terminal)
        book.advance(terminal)

    def assert_stopped(self, book, reason):
        self.assertEqual((book.queue, book.stop_reason), ([], reason))
        self.assertEqual(book.stopped, set(live.PROFILES))
        with self.assertRaises(ValueError):
            book.start(self.order[1])

    def restart_twice(self, reason, counter, *, fallback=None):
        for _ in range(2):
            with self.open() as recovered:
                self.assert_stopped(recovered, reason)
                self.assertEqual(recovered.counts[self.key[2]][counter], 1)
                if fallback is not None:
                    self.assertEqual(recovered.counts[self.key[2]]['fallback'], fallback)

    def test_no_permission_no_retry(self):
        with self.open() as book:
            self.prepare(book, permit=False)
            blocked = book.record_unsent(self.key, "REVOKED")
            self.persist(book, blocked, None, {"origin": "withheld"})
            self.assertEqual(blocked["live_sends"], 0)
            self.assert_stopped(book, "NOT_SENT")
        self.restart_twice("NOT_SENT", "unsent")
        self.assertFalse((self.path / "permits.jsonl").exists())

    def test_sender_loss_after_durable_permission(self):
        with self.open() as book:
            self.prepare(book)
            self.assertEqual(book.pending, self.key)
        self.restart_twice("DELIVERY_UNKNOWN", "unknown")

    def test_parent_timeout_or_exit_keeps_hold_and_fallback(self):
        # Cross the real pipe and parent watchdog. The child never opens a network socket.
        for outcome in ("stall", "exit"):
            with self.subTest(outcome=outcome):
                self.path = self.path / outcome
                self.path.mkdir()
                program = ("import time,json\ninput()\nprint(" + repr(json.dumps(self.proof)) +
                           ", flush=True)\ninput()\n" + ("time.sleep(5)" if outcome == "stall" else ""))
                with self.open() as book:
                    book.start(self.key)
                    sender = object.__new__(live.Sender)
                    sender.journal, sender.connected, sender.transport = book, False, None
                    sender.admitted = {self.key: {"view_sha256": self.proof["view_sha256"],
                                                 "proposal": self.proposal}}
                    sender.child = subprocess.Popen([sys.executable, "-I", "-S", "-B", "-c", program],
                                                    env={}, text=True, stdin=subprocess.PIPE,
                                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                    with closing(sender):
                        nav = navigate(VIEW, HANDLE, {"remaining": {"actions": 1}}, monotonic()+1.75,
                                       lambda: True, lambda v, d: sender.submit(self.key, v, d, lambda: True))
                    p = nav.pop("proposal")
                    self.assertEqual((nav["origin"], nav["pointer"]), ("fallback", HANDLE))
                    self.assertEqual(p["status"], "DELIVERY_UNKNOWN")
                    self.assertIsNone(p["live_sends"])
                    self.assertIsNone(p["usage"])
                    self.persist(book, p, sender.transport, nav)
                    self.assert_stopped(book, "DELIVERY_UNKNOWN")
                    self.assertEqual(book.counts[self.key[2]]["fallback"], 1)
                self.restart_twice("DELIVERY_UNKNOWN", "unknown", fallback=1)
                self.assertEqual(len(live.records(self.path / "reservations.jsonl")), 1)
                self.assertFalse((self.path / "receipts.jsonl").exists())

    def test_receipt_before_display_never_synthesizes_terminal(self):
        for changed in (False, True):
            self.path = self.path / str(changed)
            self.path.mkdir()
            with self.open() as book:
                self.prepare(book)
                p = dict(self.proposal)
                if changed:
                    p["request_sha256"] = "other"
                live.append(self.path / "receipts.jsonl", dict(
                    key=self.key, proposal=p, transport=dict(http_status=200, stage="response")))
            for _ in range(2):
                with self.open() as recovered:
                    self.assert_stopped(recovered, "RECEIPT_MISMATCH" if changed else "RECEIPT_ONLY")
                    self.assertEqual(recovered.counts[self.key[2]]["sent"], int(not changed))
                    self.assertEqual(recovered.counts[self.key[2]]["terminal"], 0)

    def test_complete_receipts_resume_at_next_key(self):
        for event in ("timeout", "refusal", "200", "abstain"):
            self.path = self.path / self.scenarios[event][0]
            self.path.mkdir()
            def service(request):
                if event == "timeout":
                    raise httpx.ReadTimeout("simulated")
                if event == "refusal":
                    return httpx.Response(200, json=reply(finish="SAFETY"))
                return httpx.Response(200, json=reply(json.dumps({"log_ref": None if event == "abstain" else HANDLE})))
            with self.open() as book:
                self.prepare(book)
                response = send_once(self.key[2], VIEW, monotonic()+5, lambda proof: True,
                                     substitute=httpx.MockTransport(service))
                live.append(self.path / "receipts.jsonl", dict(key=self.key, **response))
                nav = navigate(VIEW, HANDLE, {"remaining": {"actions": 1}}, monotonic()+5,
                               lambda: True, lambda *_: response["proposal"])
                self.assertEqual(nav["origin"], "model" if event in ("abstain", "200") else "fallback")
                self.persist(book, nav.pop("proposal"), response["transport"], nav)
                self.assertEqual(book.queue, self.order[1:])
            for _ in range(2):
                with self.open() as recovered:
                    self.assertEqual(recovered.queue, self.order[1:])
                    self.assertEqual(recovered.counts[self.key[2]]["sent"], 1)
                    with self.assertRaises(ValueError):
                        recovered.start(self.key)

    def test_total_http_deadline_precedes_parent_guard(self):
        def slow(request):
            sleep(1)
            return httpx.Response(200, json=reply())
        r = send_once("B1", VIEW, monotonic()+0.65, lambda proof: True,
                      substitute=httpx.MockTransport(slow))
        self.assertEqual((r["transport"]["stage"], r["proposal"]["status"]), ("timeout", "TIMEOUT"))
        self.assertEqual((r["proposal"]["mock_sends"], r["proposal"]["live_sends"]), (1, 0))

    def test_outage_reset_and_global_stops(self):
        for scenario, stop in (("auth_401", "CREDENTIAL_REJECTED"), ("auth_403", "CREDENTIAL_REJECTED"),
                               ("outage", "SERVICE_UNAVAILABLE"), ("interrupted", None)):
            self.path = self.path / scenario
            self.path.mkdir()
            with self.open() as book:
                for event in self.scenarios[scenario]:
                    if book.stop_reason:
                        break
                    self.key = book.queue[0]
                    self.prepare(book)
                    p = self.proposal | dict(returned_model=live.PROFILES[self.key[2]][0])
                    network = dict(stage="http", http_status=int(event))
                    live.append(self.path / "receipts.jsonl", dict(key=self.key, proposal=p, transport=network))
                    self.persist(book, p, network, {"origin": "fallback"})
                self.assertEqual(book.stop_reason, stop)
            for _ in range(2):
                with self.open() as replay:
                    self.assertEqual(replay.stop_reason, stop)
                    self.assertEqual(len(replay.started), 5 if stop is None else 3 if scenario=="outage" else 1)

    def test_duplicate_or_moved_start_is_rejected(self):
        with self.open() as book:
            for bad in (self.order[1], (5, 1, "B3"), (1, 1, "B9")):
                with self.assertRaises(ValueError):
                    book.start(bad)
            book.start(self.key)
            with self.assertRaises(ValueError):
                book.start(self.key)
        self.restart_twice("NOT_SENT", "unsent")

    def test_known_credential_error_does_not_authorize_next_key(self):
        with self.open() as book:
            self.prepare(book)
            p = self.proposal | dict(mock_sends=0, live_sends=0, status="TRANSPORT")
            network = dict(stage="credential", http_status=None)
            live.append(self.path / "receipts.jsonl", dict(key=self.key, proposal=p, transport=network))
            self.persist(book, p, network, {"origin": "fallback"})
            self.assert_stopped(book, "NOT_SENT")
        self.restart_twice("NOT_SENT", "unsent")

    def test_shared_replay_refuses_corrupt_order(self):
        original = [dict(case_no=c, rep=r, arm=a) for c, r, a in live.ORDER]
        for altered in (live.ORDER[::-1], live.ORDER[:-1], live.ORDER + [self.key],
                        [(0, 0, "unknown"), *live.ORDER[1:]]):
            with self.assertRaises(ValueError):
                suffix.compare_replay(original, [dict(case_no=c, rep=r, arm=a) for c, r, a in altered])
