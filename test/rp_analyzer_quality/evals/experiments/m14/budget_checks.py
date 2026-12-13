"""Exercise reservation failures using scratch books and no network."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import json
from time import monotonic

from .sender import MockSender

from .budget import CEILING, PROFILES, Reservations, full_reservation, require_mock


def check() -> list[str]:
    expect = unittest.TestCase()
    passed = []
    with TemporaryDirectory() as folder:
        root = Path(folder)
        with expect.assertRaises(PermissionError):
            require_mock("live")
        passed.append("CAP-live")
        with closing(Reservations(root, "mock", ceiling=full_reservation("B1"))) as book:
            with expect.assertRaises(BlockingIOError):
                Reservations(root, "mock")
            def contest():
                with book.sender:
                    try:
                        book.reserve(1, 1, "B1")
                    except PermissionError:
                        return 0
                    return 1

            with ThreadPoolExecutor(2) as pool:
                expect.assertEqual(sum(pool.map(lambda _: contest(), range(2))), 1)
            passed.append("CAP-concurrent")
            with expect.assertRaises(PermissionError):
                book.reserve(1, 2, "B2")
            expect.assertEqual(sum(48 * full_reservation(a) for a in PROFILES), 11_314_790_400)
            expect.assertLess(book.held, CEILING)
            passed.append("CAP-exhausted")
        # The first sender disappeared after reserving. Delivery was never confirmed.
        with closing(Reservations(root, "mock")) as restart:
            expect.assertEqual(restart.held, full_reservation("B1"))
            with expect.assertRaises(PermissionError):
                restart.reserve(1, 1, "B1")
        passed.append("CAP-restart")
        with (root / "reservations.jsonl").open("a") as damaged:
            damaged.write("[2,")
        with expect.assertRaises(ValueError):
            Reservations(root, "mock")
        passed.append("CAP-ambiguous")
    return passed + dispatch_checks(expect)


class InterruptedSender(MockSender):
    """Exercise the actual reservation boundary without starting a worker."""

    def __init__(self, book, fault):
        self.book = book
        self.fault = fault
        self.attempts = 0

    def exchange(self, message, deadline):
        arm = message[0]
        self.attempts += 1
        if message[0] not in self.book.counts:
            raise AssertionError("unreserved dispatch")
        if self.fault == "timeout":
            raise TimeoutError
        if self.fault == "lost":
            raise BrokenPipeError
        model, level = PROFILES[arm]
        return json.dumps(dict(model=model, level=level, live_sends=0, status="IDENTITY",
                               returned_model=None))


def dispatch_checks(expect) -> list[str]:
    passed = []
    for fault in ("timeout", "lost", "identity"):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with closing(Reservations(root, "mock")) as book:
                adapter = InterruptedSender(book, fault)
                deadline = monotonic() + 5
                receipt = adapter.submit((1, 1, "B2"), {}, deadline, lambda: True)
                status = "IDENTITY" if fault == "identity" else "DELIVERY_UNKNOWN"
                expect.assertEqual(receipt["status"], status)
                expect.assertEqual(book.stopped, {"B2"} if fault == "identity" else set(PROFILES))
                duplicate = adapter.submit((2, 1, "B2"), {}, deadline, lambda: True)
                expect.assertEqual(duplicate["status"], "BLOCKED")
                expect.assertEqual(adapter.attempts, 1)
            with closing(Reservations(root, "mock")) as restart:
                expect.assertEqual(restart.held, full_reservation("B2"))
                with expect.assertRaises(PermissionError):
                    restart.reserve(1, 1, "B2")
            passed.append("SENDER-" + fault)

    with TemporaryDirectory() as folder, closing(Reservations(Path(folder), "mock")) as book:
        for case in range(1, 17):
            for rep in range(1, 4):
                for arm in PROFILES:
                    book.reserve(case, rep, arm)
        expect.assertEqual(len(book.keys), 192)
        expect.assertEqual(book.held, 11_314_790_400)
        for key in ((17, 1, "B1"), (1, 4, "B4"), (1, 1, "A"), (1, 1, "B5")):
            with expect.assertRaises(PermissionError):
                book.reserve(*key)
        passed.append("SENDER-quota")
    return passed
