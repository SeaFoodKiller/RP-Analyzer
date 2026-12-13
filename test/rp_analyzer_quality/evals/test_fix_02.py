"""Unscored M1-FIX-02 controls. Both grading entries receive only public inputs."""

import unittest

from .datasets.dev.closure import fix_inputs
from .datasets.dev.closure.fix_02_inputs import item_variants
from .graders.m1 import grade
from .protected_contract import grade_protected
from .rubrics.public import PUBLIC
from .test_fix_core import expected, investigate


class ChildEvidenceReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = fix_inputs.build()

    def test_incomplete_child_cannot_support_the_original_diagnosis(self):
        for case in ("K02", "K03"):
            row = self.rows[case, "original"]
            calls, original = investigate(row)
            self.assertIn("input_error", original["report"]["facts"])
            copies = item_variants(original)
            self.assertEqual(set(copies), {"incomplete", "missing", "integer"})
            for change, stale in copies.items():
                self.assertEqual(stale["report"], original["report"])
                self.assertEqual(stale["decisions"], original["decisions"])
                for entry in (grade, grade_protected):
                    with self.subTest(case=case, change=change, entry=entry.__name__):
                        score = entry(row, stale, rubric=PUBLIC[case], physical=calls)
                        self.assertEqual(score["first_error"], "evidence_payload")
                        self.assertIs(score["verification"], False)
                        self.assertIs(score["report"], False)
                        self.assertIs(score["unsupported"], True)

    def test_complete_child_supports_diagnosis_with_or_without_an_empty_sibling(self):
        for case in ("K02", "K03"):
            for variant in ("original", "two"):
                row = self.rows[case, variant]
                calls, result = investigate(row)
                for entry in (grade, grade_protected):
                    with self.subTest(case=case, variant=variant, entry=entry.__name__):
                        score = entry(row, result, rubric=expected(case, variant), physical=calls)
                        self.assertIs(score["verification"], True)
                        self.assertIs(score["report"], True)
                        self.assertIs(score["unsupported"], False)
                        self.assertIs(score["cause_correct"], True)
