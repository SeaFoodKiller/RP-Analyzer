"""Public fault controls for scheduling, durable stops and the single Canary gate."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from functools import partial
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from . import budget, canary_policy as policy, canary_wire, navigation, trials
from .budget_checks import InterruptedSender
from .canary import make_manifest
from .provider import verified_usage


def demonstration_plan() -> dict:
    return make_manifest("1" * 40, "a" * 64, dict(
        config_sha256=policy.CONFIG_DIGEST, view_sha256="2" * 64,
        request_sha256="3" * 64, wire_bytes=2048))


def fake_release(plan: dict, now: int) -> dict:
    # Never write a release to a real anchor. Exercise admission with fictional pins only.
    return dict(approval="Owner", manifest_sha256=policy.checksum(plan), run=policy.RUN,
                sender=policy.EXECUTOR, scope=policy.STUDY, physical=1, matrix=0,
                ceiling_nano_usd=100_000_000, public_gates_verified=True, account_terms_verified=True,
                total_output_includes_thinking=True, accepted_history=True,
                core_scope="PUBLIC_CANARY_ONLY", issued_utc=now-1, expires_utc=now+600,
                whole_request_token_bound=4096, input_nano_usd=750, output_nano_usd=3750,
                other_nano_usd=0)


class ReleaseControls(unittest.TestCase):
    def test_only_the_pinned_offer_fits_within_the_owner_ceiling(self):
        plan = demonstration_plan()
        now = int(time.time())
        decision = fake_release(plan, now)
        policy.check_release(plan, decision, now)
        for field, wrong in dict(candidate="2"*40, wheel="b"*64, run="new", input_sha256="4"*64,
                                 arm="B2", model="other", level="MEDIUM", request_sha256="9"*64,
                                 view_sha256="5"*64, sdk="0", endpoint="elsewhere",
                                 sender="second", config_sha256="6"*64).items():
            with self.subTest(field=field), self.assertRaises(PermissionError):
                policy.check_release(plan | {field: wrong}, decision, now)
        for field, wrong in dict(approval=None, physical=2, matrix=192, whole_request_token_bound=4097,
                                 ceiling_nano_usd=1, output_nano_usd=7000, account_terms_verified=False,
                                 total_output_includes_thinking=False, public_gates_verified=False,
                                 expires_utc=now, core_scope="unresolved", accepted_history=False).items():
            with self.subTest(field=field), self.assertRaises(PermissionError):
                policy.check_release(plan, decision | {field: wrong}, now)

    def test_consumption_survives_no_response_and_duplicate_launch(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp).resolve()
            plan = demonstration_plan()
            decision = fake_release(plan, int(time.time()))
            with self.assertRaises(OSError):
                policy.reserve_once(folder, plan, decision)
            release = folder / "owner-release.json"
            release.write_bytes(policy.canonical_bytes(decision))
            release.chmod(0o600)

            def compete(_):
                try:
                    policy.reserve_once(folder, plan, decision)
                    return 1
                except OSError:
                    return 0

            with ThreadPoolExecutor(4) as workers:
                self.assertEqual(sum(workers.map(compete, range(4))), 1)
            self.assertEqual(compete(0), 0)
            receipt = folder / "consumed.json"
            self.assertEqual(json.loads(receipt.read_bytes())["held_nano_usd"], 100_000_000)
            receipt.write_bytes(b"{")
            with self.assertRaises(PermissionError):
                policy.reserve_once(folder, plan, decision)

    def test_transmission_is_single_post_to_the_fixed_endpoint_only_with_time_left(self):
        with TemporaryDirectory() as temp, patch.object(canary_wire.httpx, "Client") as client:
            token = Path(temp) / "fictional"
            token.write_text("teaching")
            token.chmod(0o600)
            offers = []
            request = SimpleNamespace(content=b"{}")
            post = client.return_value.__enter__.return_value.post
            for deadline, expiry in [(0, time.time()+10), (time.monotonic()+10, 0)]:
                with self.assertRaises(PermissionError):
                    canary_wire.transmit(request, token, deadline, expiry, lambda: offers.append(1))
            post.assert_not_called()
            self.assertEqual(offers, [])
            canary_wire.transmit(request, token, time.monotonic()+10, time.time()+10, lambda: offers.append(1))
            self.assertEqual(offers, [1])
            self.assertFalse(client.call_args.kwargs["follow_redirects"])
            self.assertFalse(client.call_args.kwargs["trust_env"])
            post.assert_called_once()
            self.assertEqual(post.call_args.args, (policy.ENDPOINT,))
            self.assertEqual(post.call_args.kwargs["content"], request.content)

    def test_dedicated_anchor_does_not_follow_home_or_checkout(self):
        root = policy.authority_directory()
        with patch.dict(os.environ, {"HOME": "/nonexistent", "GIT_DIR": "elsewhere"}):
            self.assertEqual(root, policy.authority_directory())
        with self.assertRaises(PermissionError):
            budget.require_mock("live")

    def test_usage_preserves_zero_and_rejects_missing_or_inconsistent_counts(self):
        zero = dict(promptTokenCount=0, candidatesTokenCount=0, thoughtsTokenCount=0, totalTokenCount=0)
        self.assertEqual(verified_usage(zero)["total"], 0)
        self.assertIsNone(verified_usage(zero | dict(thoughtsTokenCount=1)))
        self.assertIsNone(verified_usage({}))


class RecoveryControls(unittest.TestCase):
    def test_affected_arm_stays_stopped_and_uncertain_delivery_stops_every_arm(self):
        for fault in ("identity", "lost", "crash"):
            with self.subTest(fault=fault), TemporaryDirectory() as temp:
                root = Path(temp)
                with closing(budget.Reservations(root, "mock")) as book:
                    if fault == "crash":
                        book.reserve(1, 1, "B1")
                        book.dispatching()
                    else:
                        InterruptedSender(book, fault).submit((1, 1, "B1"), {}, time.monotonic()+5, lambda: True)
                with closing(budget.Reservations(root, "mock")) as reopened:
                    for arm in budget.PROFILES:
                        if fault == "identity" and arm != "B1":
                            reopened.reserve(2, 1, arm)
                        else:
                            with self.assertRaises(PermissionError):
                                reopened.reserve(2, 1, arm)

    def test_one_slow_offer_never_spends_the_next_investigations_time(self):
        # Use the real scheduling loop with an intentionally impossible first service time.
        clock = SimpleNamespace(now=0.0)

        def now():
            return clock.now

        def ready(*_):
            source = SimpleNamespace(authorized=lambda: True)
            return dict(baseline=None, result={"remaining": {"actions": 1}}), source, {}, now(), now()+30

        class Service:
            def __init__(self, python, book):
                self.book = book

            def submit(self, key, view, deadline, permitted):
                self.book.reserve(*key)
                cost = 40 if key[2] == "B1" else 8
                clock.now = min(deadline, now()+cost)
                if now() >= deadline:
                    raise TimeoutError
                return dict(status="OK", log_ref=None)

            def close(self):
                pass

        with TemporaryDirectory() as temp:
            root = Path(temp)
            trials.inputs.write(root / "inputs.json")
            with patch.multiple(trials, candidate_revision=lambda: "fake", study_root=lambda: root,
                                run_path=lambda run: root / run, prepare_candidate=lambda path: (None, "x"),
                                preflight=lambda *_: None, MockSender=Service, investigate_once=ready,
                                monotonic=now, navigate=partial(navigation.navigate, clock=now)):
                folder = trials.evaluate("slow", "mock")
            rows = [json.loads(line) for line in (folder / "trials.jsonl").read_bytes().splitlines()]
        self.assertEqual(len(rows), 240)
        for row in rows:
            arm = row["arm"]
            expected = {"A": (0, "A"), "B1": (29000, "fallback")}.get(arm, (8000, "model"))
            self.assertEqual((row["ms"], row["navigation"]["origin"]), expected)


if __name__ == "__main__":
    unittest.main()
