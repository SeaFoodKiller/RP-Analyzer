"""Cold public input checks only. No candidate, model, grading or private data."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from ....experiments.m14 import input_checks, inputs, teaching
from .. import make_m1
from . import produce


VARIANTS_SHA256 = "75ab19b341320e411dc1baa88626f09506be705f58d407738189e15ceb8e057c"
CANARY_SHA256 = "861d4ae800cbba6a57c21dc78a09fd2029c1930b265ad1f1aaf114e6c6b11a18"


def cold_build() -> bytes:
    """Read only this checkout, rebuilding both inventories in a fresh interpreter."""
    root = Path(__file__).resolve().parents[6]
    code = """
import sys
sys.path.insert(0, sys.argv[1])
from test.rp_analyzer_quality.evals.datasets.dev.closure import produce
sys.stdout.buffer.write(produce.encode([produce.variants(), produce.canary()]))
"""
    with TemporaryDirectory() as directory:
        return subprocess.check_output(
            [sys.executable, "-I", "-B", "-S", "-c", code, str(root)], cwd=directory, env={},
        )


class ProducerChecks(unittest.TestCase):
    def test_two_cold_builds_match_pinned_public_inputs(self):
        variants, canary = produce.variants(), produce.canary()
        self.assertEqual(sha256(produce.encode(variants)).hexdigest(), VARIANTS_SHA256)
        self.assertEqual(sha256(produce.encode(canary)).hexdigest(), CANARY_SHA256)
        for _ in range(2):
            self.assertEqual(cold_build(), produce.encode([variants, canary]))

    def test_source_copies_keep_their_original_identity(self):
        public = {row["case_id"]: row for row in make_m1.build()}
        rows = produce.build()
        self.assertEqual(len(public), 26)
        self.assertEqual(len(rows), 30)
        for case in ("K02", "K03"):
            self.assertEqual(rows[case, "original"], public[case])
            group = [row for (owner, _), row in rows.items() if owner == case]
            self.assertEqual(len({produce.encode(row) for row in group}), 15)
            for row in group:
                self.assertEqual(row["case_id"], case)
                self.assertEqual(row["request"], public[case]["request"])

    def test_returned_edits_preserve_source_and_charged_steps(self):
        row = produce.build()["K02", "original"]
        for source in ("reference", "trace"):
            raw = row["evidence"][source]
            sample = {"evidence": [raw | {"source": source}], "steps": [{"operation": source}]}
            original = produce.encode(sample)
            for change in ("coverage", "extra", "late", "foreign"):
                changed = produce.mutate(sample, source, change)
                self.assertNotEqual(changed["evidence"], sample["evidence"])
                self.assertEqual(changed["steps"], sample["steps"])
                self.assertEqual(produce.encode(sample), original)
            late = produce.build()["K02", f"{source}_late"]["evidence"]
            event = late[source]["rows"][0]["time"]
            self.assertLess(row["request"]["cutoff"], event)
            self.assertLess(event, late["capturedAt"])

    def test_canary_has_one_complete_status_read_with_four_messages(self):
        row = produce.canary()
        request, evidence = row["request"], row["evidence"]
        self.assertEqual(set(row), {"request", "question", "evidence"})
        self.assertNotIn("rule", request)
        self.assertEqual(set(evidence), {"scope", "items", "capturedAt", "reads"})
        read, = evidence["reads"]
        self.assertEqual((read["outcome"], read["total"], read["pages"]), ("ok", 5, [1]))
        self.assertEqual(len({log["id"] for log in read["logs"]}), 5)
        assertion, *messages = read["logs"]
        self.assertNotEqual(assertion["assertion"]["expected"], assertion["assertion"]["actual"])
        self.assertEqual(len({log["text"] for log in messages}), 4)
        for log in messages:
            self.assertEqual(log["itemId"], request["attemptId"])
            self.assertEqual(log["scope"], evidence["scope"])
            self.assertEqual(log["snapshot"], row["question"]["snapshot"])
            self.assertLessEqual(log["time"], request["cutoff"])

    def test_canary_has_no_public_or_teaching_overlap_even_after_renaming(self):
        matrix = inputs.build()
        self.assertEqual(sha256(inputs.encode(matrix)).hexdigest(), inputs.SHA256)
        # Reuse the original 0.75 word-set threshold against 16 study, 2 teaching and 26 dev rows.
        probe = produce.canary() | {"pair": "canary"}
        input_checks._check_overlap([*matrix, probe], teaching.examples())
        probe["question"]["text"] = matrix[0]["question"]["text"].upper() + "!"
        with self.assertRaisesRegex(ValueError, "near duplicate"):
            input_checks._check_overlap([*matrix, probe], teaching.examples())


if __name__ == "__main__":
    unittest.main()
