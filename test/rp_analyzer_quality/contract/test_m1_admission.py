"""Independent M1 qualification and clean-copy corruption controls."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test.rp_analyzer_quality.evals.admission import DEV_IDS, DEV_SHA, DataError, admit
from test.rp_analyzer_quality.evals.datasets.dev.make_m1 import PLAN, prepare


class InputAdmission(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "fresh" / "cases.json"
        self.raw = prepare(self.path).read_bytes()
        self.plan = json.loads(PLAN.read_bytes())
        self.rows = json.loads(self.raw)

    def test_public_revision_can_be_rebuilt_twice_without_prior_material(self):
        second = prepare(self.path.with_name("repeat.json")).read_bytes()
        self.assertEqual(sha256(self.raw).hexdigest(), DEV_SHA)
        self.assertEqual(second, self.raw)
        self.assertEqual([row["case_id"] for row in admit(self.plan, second)], DEV_IDS)

    def test_removing_denied_case_blocks_inventory(self):
        without_denied = [row for row in self.rows if row["case_id"] != "C03"]
        with self.assertRaisesRegex(DataError, "case inventory"):
            admit(self.plan, json.dumps(without_denied).encode())

    def test_rehashed_complete_empty_copy_cannot_replace_denial(self):
        self.rows[2]["evidence"]["reads"][0] = self.rows[1]["evidence"]["reads"][0]
        raw = json.dumps(self.rows).encode()
        plan = self.plan | {"inputs_sha256": sha256(raw).hexdigest()}
        with self.assertRaisesRegex(DataError, "complete-empty versus denied"):
            admit(plan, raw)
        self.assertEqual(admit(self.plan, self.path.read_bytes())[2]["case_id"], "C03")

    def test_regeneration_preserves_a_corrupt_copy(self):
        self.path.write_bytes(self.raw[:-10])
        with self.assertRaises(ValueError):
            prepare(self.path)
        self.assertEqual(self.path.read_bytes(), self.raw[:-10])
        with self.assertRaises(DataError):
            admit(self.plan, self.path.read_bytes())

    def test_rehashed_unchanged_inputs_with_unapproved_revision_are_blocked(self):
        raw = self.raw + b"\n"
        with self.assertRaisesRegex(DataError, "unreviewed"):
            admit(self.plan | {"inputs_sha256": sha256(raw).hexdigest()}, raw)

    def test_rehashed_execution_without_the_controlled_change_fails(self):
        case = next(row for row in self.rows if row["case_id"] == "K02")
        case["evidence"]["trace"]["rows"][0]["quantity"] = "10"
        raw = json.dumps(self.rows).encode()
        with self.assertRaises(DataError):
            admit(self.plan | {"inputs_sha256": sha256(raw).hexdigest()}, raw)
