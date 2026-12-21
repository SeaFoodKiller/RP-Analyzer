"""The recorded response is shared across verification arms without provider credentials."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .__main__ import proposal
from .recovery import first_pass
from .schedule import ready
from .verify import recording


class ResponseScope(unittest.TestCase):
    def test_blind_uses_c0_bytes_and_drops_unrelated_metadata(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "C0/2/sample.json"
            path.parent.mkdir(parents=True)
            data = dict(arm="C0", rep=2, example="sample", visible_digest="v", rules_digest="r", raw=[],
                        meter=dict(outcome="OK", template_digest="t", unneeded="discard"), ignored="discard")
            payload = json.dumps(data).encode()
            path.write_bytes(payload)
            direct, original = proposal(root, "C0", 2, "sample")
            blind, copied = proposal(root, "Cblind", 2, "sample")
            self.assertEqual(original, sha256(payload).hexdigest())
            self.assertEqual(original, copied)
            self.assertEqual(blind, direct | dict(arm="Cblind"))
            self.assertEqual(set(direct), {"arm", "rep", "visible_digest", "rules_digest", "raw", "meter"})
            self.assertEqual(set(direct["meter"]), {"outcome", "template_digest"})
            for field in (dict(arm="C"), dict(rep=1), dict(example="other")):
                path.write_text(json.dumps(data | field))
                with self.assertRaises(RuntimeError):
                    proposal(root, "Cblind", 2, "sample")

    def test_non_model_controls_need_no_response(self):
        for arm in ("B0", "Drop", "Swap"):
            self.assertEqual(proposal(Path("/missing"), arm, 1, "demo"), (dict(arm=arm, rep=1), None))

    def test_wait_for_whole_batch_and_verify_references(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "provider/C0/1/sample.json"
            path.parent.mkdir(parents=True)
            packet = dict(arm="C0", rep=1, visible_digest="v", rules_digest="r",
                          raw=[dict(evidence=[dict(ref="scenario"), dict(ref="s1")])],
                          meter=dict(outcome="OK", template_digest="t"))
            path.write_text(json.dumps(packet))
            self.assertFalse(ready(root, "Cblind", 1, ["sample", "other"]))
            self.assertFalse(ready(root, "C", 1, ["sample"]))
            self.assertTrue(ready(root, "Cblind", 1, ["sample"]))
            expected = sha256(path.read_bytes()).hexdigest()
            trial = dict(arm="Cblind", rep=1, model_mode="recorded", example="sample",
                         proposal_sha256=expected, visible=dict(fragments=[dict(ref="item:6:page:1:log:7")]),
                         readback=dict(failed_item_id=5), stages=dict(reasons=["role"], raw=[dict(
                             evidence=[dict(ref="item:5"), dict(ref="item:6:page:1:log:7")])]))
            self.assertEqual(recording(root / "provider", trial), expected)
            trial["readback"]["failed_item_id"] = 6
            with self.assertRaises(RuntimeError):
                recording(root / "provider", trial)

    def test_primary_failure_keeps_original_execution_and_unrelated_successes(self):
        with TemporaryDirectory() as tmp:
            batch = Path(tmp)
            binding = dict(arm="C0", rep=2, example="failed", proposal_sha256="sha", mode="replay_service")
            failure = binding | dict(ordinal=2, execution="original", reason="UPSTREAM_ERROR", readback=None)
            diagnostic = binding | dict(execution="separate", readback={"report_id": "new"})
            other = dict(example="sealed", execution="unrelated")
            result = first_pass(batch, [other, diagnostic], failure)
            self.assertEqual(result["first_execution"], "original")
            self.assertEqual(result["diagnostic_execution"], "separate")
            self.assertEqual(json.loads((batch / "first-pass.json").read_bytes()), [other, failure])
            with self.assertRaises(RuntimeError):
                first_pass(batch, [other, diagnostic | dict(proposal_sha256="changed")], failure)
            with self.assertRaises(RuntimeError):
                first_pass(batch, [other, failure], failure)
