"""Run only the pinned SDK adapter in a single deny-default mock process."""

from pathlib import Path
from threading import Timer
from time import monotonic
import json
import subprocess

from ...isolated import isolated_command
from .budget import PROFILES, Reservations

# No trial index, expected answer, deterministic recommendation or core report.
# Each invocation constructs its own SDK client and transport.
LOOP = """
import json, sys

def one_message():
    arm, view, deadline = json.loads(input())
    print(json.dumps(propose(arm, view, deadline)), flush=True)

print("ready", flush=True)
while True:
    try:
        one_message()
    except EOFError:
        break
"""


class MockSender:
    """The only actor allowed to draw from this mock run's allocation."""

    def __init__(self, python: Path, book: Reservations):
        self.book = book
        code = Path(__file__).with_name("provider.py").read_text()
        self.child = subprocess.Popen(
            isolated_command(python, code + "\n" + LOOP), cwd=python.parent.parent,
            env={}, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        try:
            if self.exchange(None, monotonic() + 30) != "ready":
                raise ValueError("isolated mock adapter unavailable")
        except Exception:
            self.close()
            raise

    def close(self):
        self.child.kill()
        self.child.communicate(timeout=5)

    def exchange(self, message: list | None, deadline: float) -> str:
        seconds = deadline - monotonic()
        if seconds <= 0:
            raise TimeoutError
        guard = Timer(seconds, self.child.kill)
        guard.start()
        try:
            if message is not None:
                self.child.stdin.write(json.dumps(message) + "\n")
                self.child.stdin.flush()
            reply = self.child.stdout.readline(65536)
            if monotonic() >= deadline:
                raise TimeoutError
            if not reply.endswith("\n"):
                raise OSError("lost adapter receipt")
            return reply.strip()
        finally:
            guard.cancel()

    def submit(self, key: tuple, view: dict, deadline: float, permitted) -> dict:
        with self.book.sender:
            arm = key[2]
            if not permitted():
                return {"status": "REVOKED"}
            if monotonic() >= deadline:
                raise TimeoutError
            try:
                self.book.reserve(*key)
            except PermissionError:
                return {"status": "BLOCKED"}
            if not permitted():
                return {"status": "REVOKED"}
            self.book.dispatching()
            try:
                receipt = json.loads(self.exchange([arm, view, deadline], deadline))
            except (OSError, TimeoutError, ValueError):
                # No replacement sender. Keep uncertain charges and all assigned keys.
                self.book.stopped.update(PROFILES)
                return {"status": "DELIVERY_UNKNOWN", "reserved": True}
            model, level = PROFILES[arm]
            if (receipt.get("model"), receipt.get("level")) != (model, level) or receipt.get("live_sends") != 0:
                self.book.received(tuple(PROFILES))
                return {"status": "ATTRIBUTION", "mock_sends": receipt.get("mock_sends", 0),
                        "live_sends": receipt.get("live_sends", 0)}
            if (receipt["status"] == "IDENTITY" or
                    (receipt["status"] == "OK" and receipt.get("returned_model") != model)):
                self.book.received((arm,))
                return receipt | {"status": "IDENTITY", "log_ref": None}
            self.book.received()
            return receipt
