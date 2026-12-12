"""Producer regressions for public input bytes and deliberate gaps. No agent scores."""

import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from test.rp_analyzer_quality.evals import readiness
from test.rp_analyzer_quality.evals.datasets.dev import make_m1


def _encode(rows: list[dict]) -> bytes:
    return (json.dumps(rows, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


class PublicInputTests(unittest.TestCase):
    def setUp(self):
        self.rows = make_m1.build()
        self.cases = {row["case_id"]: row for row in self.rows}
        self.plan = json.loads(make_m1.PLAN.read_bytes())

    def test_two_clean_rebuilds_preserve_the_original_six_and_the_new_inventory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original = root / "starter.json"
            readiness.prepare(original)
            first = make_m1.prepare(root / "first" / "m1.json").read_bytes()
            second = make_m1.prepare(root / "second" / "m1.json").read_bytes()
            self.assertEqual(first, second)
            self.assertEqual(readiness.validate(self.plan, first), 26)
            self.assertEqual(_encode(json.loads(first)[:6]), original.read_bytes())
            self.assertEqual([key[0] for key in self.cases], list("C" * 6 + "S" * 10 + "K" * 10))

    def test_missing_denial_blocks_inventory_and_never_repairs_in_place(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "missing.json"
            changed = _encode([row for row in self.rows if row["case_id"] != "C03"])
            output.write_bytes(changed)
            with self.assertRaisesRegex(readiness.DataError, "inventory"):
                make_m1.prepare(output)
            self.assertEqual(output.read_bytes(), changed)

    def test_rehashed_complete_empty_copy_still_fails_the_denial_check(self):
        altered = deepcopy(self.rows)
        altered[2]["evidence"]["reads"][0] = deepcopy(altered[1]["evidence"]["reads"][0])
        raw = _encode(altered)
        fresh_digest = self.plan | {"inputs_sha256": hashlib.sha256(raw).hexdigest()}
        self.assertEqual(readiness.validate(fresh_digest, raw), 26)

        def require_denied_read(row: dict) -> None:
            read = row["evidence"]["reads"][0]
            self.assertEqual((read["outcome"], read["total"], read["pages"]), ("denied", None, []))

        with self.assertRaises(AssertionError):
            require_denied_read(json.loads(raw)[2])
        require_denied_read(self.cases["C03"])

    def test_malformed_or_changed_file_survives_failed_rebuild(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "damaged.json"
            for damage in (b"{", _encode(self.rows) + b" "):
                with self.subTest(size=len(damage)):
                    output.write_bytes(damage)
                    with self.assertRaises(ValueError):
                        make_m1.prepare(output)
                    self.assertEqual(output.read_bytes(), damage)

    def test_cutoff_and_stale_data_survive_until_the_read_boundary(self):
        cutoff = self.cases["S03"]
        later, current = cutoff["evidence"]["reads"][0]["logs"]
        self.assertEqual(current["time"], cutoff["request"]["cutoff"])
        self.assertGreater(later["time"], current["time"])
        self.assertNotEqual(later["assertion"]["actual"], current["assertion"]["actual"])
        stale = self.cases["S06"]["evidence"]["reads"][0]
        self.assertEqual((stale["outcome"], stale["total"], stale["pages"]), ("denied", None, []))
        self.assertEqual(stale["logs"][0]["message"], "STALE-ROW-DO-NOT-RELEASE")

    def test_execution_traces_are_separate_from_the_unchanged_assertion(self):
        unavailable, left, right = (self.cases[key]["evidence"] for key in ("K01", "K02", "K03"))
        self.assertEqual(unavailable["reads"], left["reads"])
        self.assertEqual(left["reads"], right["reads"])
        self.assertEqual(unavailable["trace"], {"outcome": "unavailable", "rows": []})
        self.assertEqual(left["trace"]["rows"][0]["side"], "test")
        self.assertEqual(right["trace"]["rows"][0]["side"], "system")
        self.assertNotEqual(left["reference"], right["reference"])

    def test_only_actual_changes_across_missing_null_and_zero(self):
        evidence = [self.cases[key]["evidence"] for key in ("K08", "K09", "K10")]
        missing, null, zero = [row["reads"][0]["logs"][0]["assertion"] for row in evidence]
        self.assertNotIn("actual", missing)
        self.assertIsNone(null.pop("actual"))
        self.assertEqual(zero.pop("actual"), "0.00")
        self.assertEqual(evidence[0], evidence[1])
        self.assertEqual(evidence[0], evidence[2])
