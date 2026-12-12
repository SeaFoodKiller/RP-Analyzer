"""Inventory defects must block a run before it can claim a score."""

import hashlib
import json
import unittest

from test.rp_analyzer_quality.evals import readiness as gate


def digest(data):
    return hashlib.sha256(data).hexdigest()


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.rows = [{"case_id": key, "request": {"subject": 1}, "evidence": {"reads": [1]}}
                     for key in ("one", "two")]
        self.raw = json.dumps(self.rows).encode()
        self.plan = {"suite": "unit", "split": "dev", "case_ids": ["one", "two"],
                     "inputs_sha256": digest(self.raw)}

    def test_empty_missing_duplicate_and_extra_rows_even_with_fresh_hashes(self):
        for rows in ([], self.rows[:-1], self.rows[:-1] + self.rows[:1],
                     self.rows + [self.rows[0] | {"case_id": "unexpected"}]):
            raw = json.dumps(rows).encode()
            with self.subTest(count=len(rows)), self.assertRaises(gate.DataError):
                gate.validate(self.plan | {"inputs_sha256": digest(raw)}, raw)

    def test_empty_and_duplicate_requirements(self):
        for keys in ([], ["one", "two", "one"], ["one", " "]):
            with self.subTest(keys=keys), self.assertRaises(gate.DataError):
                gate.validate(self.plan | {"case_ids": keys}, self.raw)

    def test_missing_plan_inventory_or_digest(self):
        for field in ("inputs_sha256", "case_ids", "split", "suite"):
            with self.subTest(field=field), self.assertRaises(gate.DataError):
                gate.validate({k: v for k, v in self.plan.items() if k != field}, self.raw)

    def test_changed_evidence_cannot_reuse_original_plan(self):
        self.rows[0]["evidence"]["reads"] = []
        with self.assertRaisesRegex(gate.DataError, "digest"):
            gate.validate(self.plan, json.dumps(self.rows).encode())

    def test_empty_payload_and_exposed_label(self):
        for patch in ({"evidence": {}}, {"request": None}, {"answer": "leaked"}):
            raw = json.dumps([self.rows[0] | patch] + self.rows[1:]).encode()
            with self.subTest(patch=patch), self.assertRaises(gate.DataError):
                gate.validate(self.plan | {"inputs_sha256": digest(raw)}, raw)

    def test_public_bundle_cannot_satisfy_protected_request(self):
        with self.assertRaisesRegex(gate.DataError, "unexpected split"):
            gate.validate(self.plan, self.raw, split="protected")

    def test_protected_requires_one_independent_reference_per_case(self):
        # Dummy references exercise the join only. They are never evaluation answers.
        plan = self.plan | {"split": "protected"}
        with self.assertRaises(gate.DataError):
            gate.validate(plan, self.raw, split="protected")
        refs = [{"case_id": key, "rubric": {"example": True}} for key in plan["case_ids"]]
        for rows in ([], refs[:-1], refs[:-1] + refs[:1], refs[:-1] + [refs[-1] | {"rubric": {}}]):
            raw = json.dumps(rows).encode()
            with self.subTest(count=len(rows)), self.assertRaises(gate.DataError):
                gate.validate(plan | {"references_sha256": digest(raw)}, self.raw, raw, split="protected")
        raw = json.dumps(refs).encode()
        pinned = plan | {"references_sha256": digest(raw)}
        self.assertEqual(gate.validate(pinned, self.raw, raw, split="protected"), 2)
        with self.assertRaisesRegex(gate.DataError, "digest"):
            gate.validate(pinned, self.raw, raw + b" ", split="protected")
        with self.assertRaises(gate.DataError):
            gate.validate(self.plan, self.raw, raw)
