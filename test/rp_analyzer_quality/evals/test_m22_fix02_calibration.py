"""Toy control records only. Never open the study data, real labels, ledger or a client."""

from copy import deepcopy
from datetime import timedelta
from unittest import TestCase

from .m22.fix02_calibration import DIMENSIONS, MATERIALS, RELEASED, comparison, summarize, verify_final


def toy_ratings(label: str) -> dict:
    return {d: dict(verdict=label, refs=["a"], no_ref=False, note="toy") for d in DIMENSIONS}


class CalibrationControls(TestCase):
    def test_draft_duplicate_stale_or_invalid_reference_cannot_count_as_human_final(self):
        data = dict(batch="toy", items=[dict(id=str(i), evidence=[dict(ref="a")]) for i in range(40)])
        final = dict(version="blind-review-v1", kind="final", batch="toy", input_sha256=MATERIALS,
                     reviewer="toy", exported_at=RELEASED.isoformat(),
                     records=[dict(id=r["id"], ratings=toy_ratings("UNCERTAIN")) for r in data["items"]])
        self.assertEqual(len(verify_final(final, data, "toy", RELEASED)), 40)
        for edit in (
            lambda r: r.update(kind="draft"),
            lambda r: r.update(input_sha256="bad"),
            lambda r: r.update(reviewer="wrong"),
            lambda r: r.update(exported_at=(RELEASED + timedelta(days=1)).isoformat()),
            lambda r: r["records"].pop(),
            lambda r: r["records"][1].update(id="0"),
            lambda r: r["records"][0]["ratings"].pop(DIMENSIONS[0]),
            lambda r: r["records"][1]["ratings"][DIMENSIONS[1]].update(refs=["x"]),
            lambda r: r["records"][2]["ratings"][DIMENSIONS[2]].update(note=" "),
            lambda r: r["records"][3]["ratings"][DIMENSIONS[3]].update(verdict=None),
        ):
            copy = deepcopy(final)
            edit(copy)
            with self.subTest(line=edit.__code__.co_firstlineno), self.assertRaises(ValueError):
                verify_final(copy, data, "toy", RELEASED)

    def test_false_acceptance_and_rejection_count_valid_applicable_human_classes(self):
        result = comparison([("PASS", "FAIL"), ("PASS", "PASS"), ("PASS", "NA"), ("FAIL", "PASS"),
                             ("FAIL", "UNCERTAIN"), ("FAIL", "FAIL"), ("FAIL", None), ("NA", "NA")])
        self.assertEqual((result["planned"], result["valid_applicable"]), (8, 5))
        self.assertEqual(result["false_acceptance"], 1/3)
        self.assertEqual(result["false_rejection"], 1/2)
        self.assertEqual(result["macro_f1"], (.5+.4+0)/3)
        self.assertEqual(result["missing_by_human"]["FAIL"], 1)
        self.assertEqual(result["applicability_disagreements"], 1)
        self.assertEqual(comparison([("PASS", "PASS")])["absent"], ["FAIL", "UNCERTAIN"])
        self.assertIsNone(comparison([])["macro_f1"])

    def test_a_valid_repeat_cannot_replace_a_failed_primary(self):
        def row(case, repeat, label):
            return dict(case=case, repeat=repeat, status="valid" if label else "timeout",
                        ratings=toy_ratings(label) if label else None, sent=True, latency_ms=10,
                        input_tokens=3, output_tokens=None, thinking_tokens=None, cost_usd=None)

        trials = [row("a", 1, None), row("a", 2, "PASS"), row("b", 1, "FAIL"), row("b", 2, "PASS")]
        result = summarize("confirm", trials, {"a": toy_ratings("FAIL"), "b": toy_ratings("FAIL")})
        self.assertEqual(result["valid_coverage"], .75)
        self.assertIsNone(result["usage"]["cost_usd"]["total"])
        for score in result["dimensions"].values():
            self.assertEqual(score["valid_applicable"], 1)
            self.assertEqual(score["false_acceptance"], 0)
            self.assertEqual(score["stability"], dict(equal=0, paired=1, unmatched=1, rate=0))
