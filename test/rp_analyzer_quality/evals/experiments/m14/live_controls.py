"""No network or development credentials. Exercise the same SDK transport and durable permit."""

from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
import unittest

import httpx

from . import live
from .live_sender import send_once
from .navigation import navigate
from .provider import propose
from .sdk_checks import HANDLE, VIEW, reply


class Delivery(unittest.TestCase):
    def dispatch(self, response, arm="B1", *, permit=True):
        arrivals = []
        proofs = []

        def accept(proof):
            proofs.append(proof)
            return permit

        def service(request):
            self.assertNotIn("x-goog-api-key", request.headers)
            arrivals.append(request)
            if isinstance(response, Exception):
                raise response
            return response if isinstance(response, httpx.Response) else httpx.Response(200, json=response)

        receipt = send_once(arm, VIEW, monotonic() + 10, accept, substitute=httpx.MockTransport(service))
        self.assertEqual(len(arrivals), int(permit))
        self.assertEqual(receipt["proposal"]["live_sends"], 0)
        proof, = proofs
        if permit:
            self.assertEqual(proof["wire_bytes"], len(json.dumps(json.loads(arrivals[0].content)).encode()))
        return receipt

    def test_all_profiles_and_passive_fields(self):
        for arm, (model, level) in live.PROFILES.items():
            body = reply(parts=[dict(text='{"log_ref":null}', thoughtSignature="c2ln")],
                         modelVersion=model, modelStatus={"modelStage": "STABLE"})
            r = self.dispatch(body, arm)
            audit, p = r["transport"]["audit"], r["proposal"]
            self.assertEqual((p["returned_model"], p["level"], p["log_ref"]), (model, level, None))
            self.assertEqual((audit["strict"], audit["projected"], audit["applied"]), ("INVALID", "OK", True))

    def test_active_part_or_unknown_field_never_trimmed(self):
        for part in (dict(functionCall={}), dict(newField=True), dict(thoughtSignature="!")):
            body = reply(parts=[dict(text='{"log_ref":null}', **part)], modelStatus={"modelStage": "STABLE"})
            self.assertEqual(self.dispatch(body)["proposal"]["status"], "INVALID")

    def test_b4_cannot_borrow_flash_or_spend_without_permission(self):
        self.assertEqual(self.dispatch(reply(), "B4")["proposal"]["status"], "IDENTITY")
        self.assertEqual(self.dispatch(reply(), permit=False)["proposal"]["mock_sends"], 0)

    def test_timeout_throttle_and_uncertain_transport(self):
        timeout = self.dispatch(httpx.ReadTimeout("test"))
        self.assertEqual(timeout["proposal"]["status"], "TIMEOUT")
        self.assertEqual(self.dispatch(httpx.ReadError("test"))["transport"]["stage"], "delivery_unknown")
        self.assertEqual(self.dispatch(httpx.Response(429, headers={"Retry-After": "2"}))
                         ["transport"]["retry_after"], 2)

    def test_only_technical_failure_can_fall_back(self):
        for body, origin, pointer in [(reply(), "model", None), (reply(extra=True), "fallback", HANDLE),
                                      (reply('{"log_ref":"r1"}'), "fallback", HANDLE)]:
            p = self.dispatch(body)["proposal"]
            for revoked in (True, False):
                checks = iter([True, not revoked])
                outcome = navigate(VIEW, HANDLE, {"remaining": {"actions": 1}}, monotonic() + 10,
                                   lambda: next(checks), lambda *_: p)
                self.assertEqual((outcome["origin"], outcome["pointer"]),
                                 ("withheld", None) if revoked else (origin, pointer))


class Restart(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.a, self.b = live.ORDER[:2]
        self.finish(self.a)

    def finish(self, key, proposal=None, network=None):
        case, rep, arm = key
        live.append(self.folder / "trials.jsonl", dict(case_no=case, rep=rep, arm=arm,
                    state="completed", proposal=proposal, transport=network, navigation=dict(
                        origin="A" if arm == "A" else "fallback", reference="unchecked")))

    def test_pending_dispatch_and_parallel_release_are_blocked(self):
        with closing(live.Journal(self.folder, "pin")) as book:
            self.assertEqual(book.queue[0], self.b)
            with self.assertRaises(BlockingIOError):
                live.Journal(self.folder, "pin")
            book.reserve(self.b, {})
            with self.assertRaises(ValueError):
                book.reserve(self.b, {})
        with self.assertRaises(ValueError):
            live.Journal(self.folder, "pin")

    def test_known_attribution_stop_survives_restart(self):
        with closing(live.Journal(self.folder, "pin")) as book:
            book.reserve(self.b, dict(request_sha256="req"))
        p = dict(status="IDENTITY", request_sha256="req", returned_model=None, live_sends=1, mock_sends=0)
        network = dict(stage="response", http_status=200, retry_after=None)
        live.append(self.folder / "receipts.jsonl", dict(key=self.b, proposal=p, transport=network))
        self.finish(self.b, p, network)
        with closing(live.Journal(self.folder, "pin")) as book:
            self.assertNotIn(self.b[2], {key[2] for key in book.queue})
            self.assertEqual(book.queue[0], live.ORDER[2])

    def test_read_order_survives_json_and_drift_blocks_dispatch(self):
        calls = [("items", 1), ("logs", 2)]
        row = dict(reads=calls, reads_sha256=live.trials.fingerprint(calls),
                   view_sha256="view", mapping={}, core_sha256="core", baseline=None)
        stored = json.loads(json.dumps(row))
        self.assertTrue(live.same_investigation(row, stored))
        calls.reverse()
        self.assertFalse(live.same_investigation(row, stored))

    def test_no_release_by_cli_or_file_presence(self):
        path = self.folder / live.RUN
        path.mkdir()
        live.append(path / "plan.json", {})
        with self.assertRaises(FileNotFoundError):
            live.released(path, live.digest(path / "plan.json"))


def rehearsal() -> None:
    """Run the actual process and both sides of the permit protocol without network privileges."""
    with TemporaryDirectory() as scratch:
        folder = Path(scratch).resolve()
        python, _ = live.prepare_candidate(folder)
        with closing(live.Journal(folder, "dry")) as book:
            book.advance(dict(case_no=live.ORDER[0][0], rep=live.ORDER[0][1], arm="A", state="completed"))
            cases = {key: dict(view_sha256=live.trials.fingerprint(VIEW),
                               proposal=propose(key[2], VIEW, monotonic() + 10)) for key in live.ORDER[1:5]}
            with closing(live.Sender(python, book, cases)) as sender:
                for key in cases:
                    p = sender.submit(key, VIEW, monotonic() + 10, lambda: True)
                    if (p["live_sends"], p["mock_sends"], p["status"]) != (0, 1, "OK"):
                        raise ValueError("process rehearsal failed")
                    # Exercise the next isolated call. The live journal rejects a substitute as evidence.
                    book.queue.pop(0)
                    book.pending = None
            print("REHEARSAL 4/4 mock only")


if __name__ == "__main__":
    rehearsal()
