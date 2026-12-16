"""Budget tests use only invented key plans, dummy admission digests and in-memory HTTP replies."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import subprocess
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch

import httpx

from test.rp_analyzer_quality.evals.experiments.m2judge.__main__ import send_one
from test.rp_analyzer_quality.evals.experiments.m2judge.contract import Blocked, canonical, digest, parse
from test.rp_analyzer_quality.evals.experiments.m2judge.ledger import initialize, key, open_ledger
from test.rp_analyzer_quality.evals.experiments.m2judge.study import SECOND, STUDY, admit, human_release, versions
from test.rp_analyzer_quality.evals.test_m2judge import envelope


def synthetic_fixture(root: Path) -> Path:
    """Hermetic file-format fixture. No reviewer data or grades."""
    items, plan = [], []
    for index in range(40):
        item = dict(id=f"T{index}", task="Synthetic unit test", report=f"Report {index}",
                    evidence=[dict(ref="A1", text="Denied")])
        items.append(item)
        for repeat in ([1] if index < 16 else [1, 2]):
            plan.append(dict(study="m22-shadow-v1", profile="local_development", case=item["id"],
                             split="dev" if index < 16 else "confirm", repeat=repeat,
                             sha256=digest(canonical(item).encode())))
    inputs = root / "synthetic.json"
    inputs.write_text(canonical(dict(version="blind-v1", batch="fixture", items=items)))
    manifest = root / "plan.json"
    manifest.write_text(canonical(plan))
    second = root / "second-plan.json"
    second.write_text(canonical([r | {"study": "m22-shadow-v2"} for r in plan if r["split"] == "confirm"]))
    rubric = root / "rules"
    rubric.write_text("offline test")
    admission = root / "test-only.json"
    admission.write_text(canonical(dict(
        kind="blind-input-admitted-v1", admitted_at="2000-01-01T00:00:00Z", count=40, public_synthetic=True,
        second_manifest_sha256=digest(second.read_bytes()),
        input_sha256=digest(inputs.read_bytes()), rules_sha256=digest(rubric.read_bytes()),
        manifest_sha256=digest(manifest.read_bytes()),
    )))
    path = root / "fixture.json"
    path.write_text(canonical(dict(
        candidate="0" * 40, ledger=str(root / "judge.sqlite"), admission_sha256=digest(admission.read_bytes()), runtime=versions(),
        second_manifest=str(second), manifest=str(manifest), materials=str(inputs), admission=str(admission), rules=str(rubric),
    )))
    return path


class SingleLedger(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("os.environ", {}))
        self.enterContext(patch.object(httpx.HTTPTransport, "handle_request", side_effect=AssertionError))
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.approval = synthetic_fixture(root)
        self.study = admit(self.approval)
        self.path = root / "judge.sqlite"
        initialize(self.path, self.study)
        self.dev = [key(row) for row in self.study.plan if row["split"] == "dev"]
        self.confirm = [key(r) for r in self.study.plan if r["study"] == STUDY and r["split"] == "confirm"]
        self.second = [key(r) for r in self.study.plan if r["study"] == SECOND]
        self.proof = root / "second-test-only.json"
        self.final = self.study.versions["admission"] | dict(
            kind="blind-final-admitted-v1", admitted_at="2000-01-02T00:00:00Z", final_sha256="f" * 64)
        self.proof.write_text(canonical(self.final))
        self.digest = digest(self.proof.read_bytes())
        self.calls = []

    def run_once(self, ledger, trial, *, after=None, reply=None):
        def respond(request):
            self.calls.append(request.content)
            if reply == "timeout":
                raise httpx.ReadTimeout("private")
            return httpx.Response(200, json=reply if reply is not None else envelope())

        return send_one(ledger, trial, after or ledger.summary()["after"], "unit-test", httpx.MockTransport(respond))

    def test_separate_16_48_48_limits_and_global_112_limit(self):
        with open_ledger(self.path, self.study) as ledger:
            self.assertEqual(len(ledger.records()), 112)
            self.assertTrue(all(r["status"] == "missing" for r in ledger.records()))
            self.assertTrue(all(r["reason"] == "awaiting_human_release" for r in ledger.records()[64:]))
            with self.assertRaisesRegex(Blocked, "release_order"):
                ledger.release(ledger.summary()["after"], self.proof, self.digest)
            with self.assertRaisesRegex(Blocked, "freeze_order"):
                ledger.freeze(ledger.summary()["after"])
            with self.assertRaisesRegex(Blocked, "freeze_required"):
                self.run_once(ledger, self.confirm[0])
            for trial in self.dev:
                self.assertEqual(self.run_once(ledger, trial)["status"], "valid")
            with self.assertRaisesRegex(Blocked, "split_limit"):
                self.run_once(ledger, (STUDY, "dev", "T16", 1))
            self.assertEqual(len(self.calls), 16)
            ledger.freeze(ledger.summary()["after"])
        with open_ledger(self.path, admit(self.approval)) as ledger:
            with self.assertRaisesRegex(Blocked, "repeat_order"):
                self.run_once(ledger, self.confirm[1])
            for trial in self.confirm:
                self.assertEqual(self.run_once(ledger, trial)["status"], "valid")
            with self.assertRaisesRegex(Blocked, "split_limit"):
                self.run_once(ledger, (STUDY, "confirm", "T0", 1))
            with self.assertRaisesRegex(Blocked, "human_release_required"):
                self.run_once(ledger, self.second[0])
            self.assertEqual(len(self.calls), 64)
            locked = ledger.summary()["after"]
            with self.assertRaisesRegex(Blocked, "release_digest"):
                ledger.release(locked, self.proof, "0" * 64)
            self.assertEqual(ledger.summary()["after"], locked)
            ledger.release(locked, self.proof, self.digest)
            with self.assertRaisesRegex(Blocked, "stale_summary"):
                self.run_once(ledger, self.second[0], after=locked)
        with open_ledger(self.path, admit(self.approval)) as ledger:
            self.assertTrue(ledger.summary()["released_at"])
            with self.assertRaisesRegex(Blocked, "release_order"):
                ledger.release(ledger.summary()["after"], self.proof, self.digest)
            with self.assertRaisesRegex(Blocked, "repeat_order"):
                self.run_once(ledger, self.second[1])
            for trial in self.second:
                self.assertEqual(self.run_once(ledger, trial)["status"], "valid")
            for extra in ((SECOND, "confirm", "T0", 1), (STUDY, "dev", "T16", 1)):
                with self.assertRaisesRegex(Blocked, "total_limit"):
                    self.run_once(ledger, extra)
            self.assertEqual(len(self.calls), 112)
            self.assertEqual(self.calls[16:64], self.calls[64:])
            self.assertEqual(self.calls[16::2], self.calls[17::2])
            self.assertEqual(len(set(r["call_id"] for r in ledger.records())), 112)
            for scope, n in (("dev", 16), ("confirm", 48), ("second_confirm", 48), ("total", 112)):
                state = ledger.summary()[scope]
                self.assertEqual((state["confirmed"], state["valid"], state["remaining"]), (n, n, 0))

    def test_input_admission_or_drift_cannot_release_the_second_confirmation(self):
        for changes in (dict(kind="blind-input-admitted-v1"), dict(final_sha256=""), dict(public_synthetic=False),
                        dict(count=39), dict(input_sha256="0"*64), dict(manifest_sha256="0"*64),
                        dict(second_manifest_sha256="0"*64), dict(rules_sha256="0"*64),
                        dict(admitted_at="1999-01-01T00:00:00Z"), dict(admitted_at="2999-01-01T00:00:00Z"),
                        dict(private="unapproved")):
            self.proof.write_text(canonical(self.final | changes))
            with self.subTest(changes=changes), self.assertRaises(Blocked):
                human_release(self.study, self.proof, digest(self.proof.read_bytes()))

    def test_second_plan_must_repeat_only_the_frozen_confirmation_keys_in_order(self):
        auth = parse(self.approval.read_bytes())
        path, proof = Path(auth["second_manifest"]), Path(auth["admission"])
        rows = parse(path.read_bytes())
        for changed in (rows[:-1], rows[::-1], [rows[0] | {"study": STUDY}] + rows[1:],
                        [rows[0] | {"repeat": True}] + rows[1:]):
            path.write_text(canonical(changed))
            proof.write_text(canonical(parse(proof.read_bytes()) | {"second_manifest_sha256": digest(path.read_bytes())}))
            auth["admission_sha256"] = digest(proof.read_bytes())
            self.approval.write_text(canonical(auth))
            with self.assertRaisesRegex(Blocked, "second_plan"):
                admit(self.approval)

    def test_test_fixture_cannot_acquire_a_real_transport_or_reserve_a_key_for_it(self):
        with open_ledger(self.path, self.study) as ledger, patch("httpx.HTTPTransport") as real:
            with self.assertRaisesRegex(Blocked, "unapproved_study"):
                send_one(ledger, self.dev[0], ledger.summary()["after"], "offline")
            with self.assertRaisesRegex(Blocked, "mock_only"):
                send_one(ledger, self.dev[0], ledger.summary()["after"], "offline", object())
            real.assert_not_called()
            self.assertEqual(ledger.summary()["total"]["reserved"], 0)

    def test_concurrent_reservations_have_one_owner(self):
        with open_ledger(self.path, self.study) as ledger:
            snapshot = ledger.summary()["after"]
        barrier = Barrier(4)

        def compete(_):
            barrier.wait()
            try:
                with open_ledger(self.path, self.study) as owner:
                    return owner.reserve(self.dev[0], snapshot)
            except Blocked as exc:
                self.assertIn(str(exc), ("busy", "stale_summary"))
                return None

        with ThreadPoolExecutor(max_workers=4) as workers:
            self.assertEqual(sum(bool(r) for r in workers.map(compete, range(4))), 1)
        with open_ledger(self.path, self.study) as ledger:
            self.assertEqual(ledger.records()[0]["status"], "reserved")
            self.assertEqual(ledger.summary()["dev"]["remaining"], 15)
            with self.assertRaisesRegex(Blocked, "first_sample_failed"):
                self.run_once(ledger, self.dev[1])

    def test_crash_during_dispatch_is_still_charged_and_cannot_be_replayed(self):
        with open_ledger(self.path, self.study) as ledger:
            self.run_once(ledger, self.dev[0])
        # A different process opens the same file, reaches the fake wire and dies without settlement.
        crash = """
import os, sys, httpx
from pathlib import Path
from test.rp_analyzer_quality.evals.experiments.m2judge.__main__ import send_one
from test.rp_analyzer_quality.evals.experiments.m2judge.ledger import open_ledger
from test.rp_analyzer_quality.evals.experiments.m2judge.study import admit
with open_ledger(Path(sys.argv[1]), admit(Path(sys.argv[2]))) as ledger:
    wire = httpx.MockTransport(lambda request: os._exit(41))
    send_one(ledger, ("m22-shadow-v1","dev","T1",1), ledger.summary()["after"], "offline", wire)
"""
        result = subprocess.run([sys.executable, "-B", "-c", crash, self.path, self.approval], env={}, timeout=30)
        self.assertEqual(result.returncode, 41)
        with open_ledger(self.path, self.study) as ledger:
            self.assertEqual(ledger.records()[1]["status"], "unknown")
            self.assertEqual(ledger.summary()["dev"]["remaining"], 14)
            with self.assertRaisesRegex(Blocked, "duplicate_trial"):
                self.run_once(ledger, self.dev[1])
            self.assertEqual(self.run_once(ledger, self.dev[2])["status"], "valid")
            self.assertEqual(ledger.summary()["dev"]["unknown"], 1)
            self.assertEqual(len(self.calls), 2)

    def test_missing_credential_stale_snapshot_and_duplicates_do_not_send(self):
        with open_ledger(self.path, self.study) as ledger:
            initial = ledger.summary()["after"]
            with self.assertRaisesRegex(Blocked, "credential"):
                send_one(ledger, self.dev[0], initial, "", httpx.MockTransport(self.fail))
            with self.assertRaisesRegex(Blocked, "unplanned"):
                self.run_once(ledger, (STUDY, "dev", "T0", True))
            self.run_once(ledger, self.dev[0])
            with self.assertRaisesRegex(Blocked, "stale_summary"):
                self.run_once(ledger, self.dev[1], after=initial)
            with self.assertRaisesRegex(Blocked, "duplicate_trial"):
                self.run_once(ledger, self.dev[0])
            call = ledger.records()[0]["call_id"]
            with self.assertRaisesRegex(Blocked, "dispatch_refused"):
                ledger.mark_dispatch(call)
            with self.assertRaisesRegex(Blocked, "already_settled"):
                ledger.finish(call, {})
            self.assertEqual(len(self.calls), 1)

    def test_identity_mismatch_permanently_stops_dispatch(self):
        with open_ledger(self.path, self.study) as ledger:
            self.run_once(ledger, self.dev[0])
            bad = self.run_once(ledger, self.dev[1], reply=envelope(modelVersion="wrong"))
            self.assertEqual(bad["reason"], "model_identity")
            with self.assertRaisesRegex(Blocked, "provider_stopped"):
                self.run_once(ledger, self.dev[2])
            self.assertEqual(ledger.summary()["dev"]["confirmed"], 2)

    def test_missing_first_usage_blocks_next_key(self):
        with open_ledger(self.path, self.study) as ledger:
            response = self.run_once(ledger, self.dev[0], reply=envelope(usageMetadata={}))
            self.assertEqual(response["stop"], "first_sample_failed")
            with self.assertRaisesRegex(Blocked, "first_sample_failed"):
                self.run_once(ledger, self.dev[1])
            self.assertEqual(len(self.calls), 1)

    def test_ambiguous_timeouts_consume_slots_and_repetition_stops_the_study(self):
        with open_ledger(self.path, self.study) as ledger:
            self.run_once(ledger, self.dev[0])
            for trial in self.dev[1:3]:
                self.assertEqual(self.run_once(ledger, trial, reply="timeout")["status"], "timeout")
            with self.assertRaisesRegex(Blocked, "repeated_failure"):
                self.run_once(ledger, self.dev[3])
            state = ledger.summary()["dev"]
            self.assertEqual((state["confirmed"], state["unknown"], state["remaining"]), (1, 2, 13))

    def test_drift_and_reinitialization_are_blocked(self):
        with self.assertRaises(FileExistsError):
            initialize(self.path, self.study)
        copy = self.path.parent / "copy" / "fixture.json"
        copy.parent.mkdir()
        copy.write_bytes(self.approval.read_bytes())
        with self.assertRaisesRegex(Blocked, "ledger_location"):
            admit(copy)
        self.approval.write_bytes(self.approval.read_bytes() + b"\n")
        with self.assertRaisesRegex(Blocked, "study_drift"), open_ledger(self.path, admit(self.approval)):
            self.fail()
        auth = parse(self.approval.read_bytes())
        for file, reason in (("materials", "input_drift"), ("rules", "input_drift"), ("manifest", "input_drift"),
                             ("second_manifest", "input_drift"), ("admission", "admission_digest")):
            path = Path(auth[file])
            original = path.read_bytes()
            path.write_bytes(original + b"\n")
            with self.assertRaisesRegex(Blocked, reason):
                admit(self.approval)
            path.write_bytes(original)
        auth["runtime"]["thinking_level"] = "LOW"
        self.approval.write_text(canonical(auth))
        with self.assertRaisesRegex(Blocked, "version_drift"):
            admit(self.approval)

    def test_wrong_split_duplicate_or_noninteger_repeat_are_not_admitted_even_with_matching_digest(self):
        auth = parse(self.approval.read_bytes())
        manifest, proof = Path(auth["manifest"]), Path(auth["admission"])
        original = parse(manifest.read_bytes())
        for row in (original[0], original[1] | {"repeat": True}, original[1] | {"split": "confirm"}):
            manifest.write_text(canonical([original[0], row] + original[2:]))
            proof.write_text(canonical(parse(proof.read_bytes()) | {"manifest_sha256": digest(manifest.read_bytes())}))
            auth["admission_sha256"] = digest(proof.read_bytes())
            self.approval.write_text(canonical(auth))
            with self.assertRaises(Blocked):
                admit(self.approval)
