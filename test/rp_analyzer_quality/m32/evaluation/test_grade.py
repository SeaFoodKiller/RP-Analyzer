"""Public controls written from business propositions, independent of application code."""

import copy
import unittest

from .grade import rubric, score

PACK = "f" * 64
RULE = f"rule:CCD-02:0.1.0:{PACK}"
REFS = [f"item:14:page:1:log:{i + 1}" for i in range(8)]
LINES = [
    "17:32，IF check #4 WAITING",
    "IF check #4 blockers: TIME, FO:SCHEDULED",
    "17:32，IF check #4 failed — expected COMPLETED, actual WAITING.",
    "17:32，IF check #4 status WAITING",
    "FO check #4 SUSPENDED",
    "IF check #3 COMPLETED",
    "Exercise 2:1 2026-09-10 cash PENDING",
    "VA B-HOUSE R3 expected 850 HKD actual 910 HKD",
]
PHASE = "check #4 17:32"


def citation(i: int) -> str:
    return f"{REFS[i - 1]}:cp:0-{len(LINES[i - 1])}"


def proposition(name: str, statement: str, category: str, line: int, excerpt: str) -> dict:
    return dict(id=name, aliases=[statement], category=category, supports=[[[line, excerpt]]],
                rules=["CCD-02"], interpretation=statement.startswith("IF|blocked_by"))


def control() -> tuple[dict, dict]:
    facts = [
        proposition("target", "IF|observed|WAITING||" + PHASE, "target", 1, LINES[0]),
        proposition("timer", "IF|blocked_by|TIME||check #4", "event", 2, "IF check #4 blockers: TIME"),
        proposition("dependency", "IF|blocked_by|FO:SCHEDULED||check #4", "event", 2, LINES[1]),
        proposition("expect", "IF|expected|COMPLETED||" + PHASE, "target", 3, "expected COMPLETED"),
        proposition("actual", "IF|actual|WAITING||" + PHASE, "target", 3, "actual WAITING"),
        proposition("other", "FO|observed|SUSPENDED||check #4", "supported", 5, LINES[4]),
        proposition("leg", "2:1 cash|observed|PENDING||2026-09-10", "supported", 7, LINES[6]),
        proposition("money", "VA B-HOUSE|derived|60|HKD|R3", "supported", 8, LINES[7]),
    ]
    facts[0]["aliases"].append("IF|observed|等待||第4轮 17:32")
    facts[0]["supports"].append([[4, LINES[3]]])
    reference = dict(lines=LINES, version="0.1.0", facts=facts, limitations=[], next=[])
    claims = []
    for fact in facts[:5]:
        text = fact["aliases"][0]
        claims.append(dict(kind=text.split("|")[1], claim_id=f"observation:{len(claims) + 1}",
                           summary=text, evidence_refs=[citation(fact["supports"][0][0][0]), RULE]))
    report = dict(investigation_id="job", project="lab", revision=2, launch_id=9, failed_item_id=14,
                  cutoff="2026-09-10T18:00:00Z", committed_at="2026-09-10T18:01:00Z", report_id="v2",
                  outcome="COMPLETE", facts=claims, limitations=[], hypotheses=[], next_check=None)
    fragments = [dict(text=t, ref=r, kind="log") for t, r in zip(LINES, REFS)]
    trial = dict(example="synthetic", arm="B", rep=1, execution="worker", report_version="v2",
                 readback=report, published=report, pre_projection=[], decisions=[],
                 visible=dict(scenario="LAB", fragments=fragments, coverage="complete"))
    return trial, reference


class Calibration(unittest.TestCase):
    def setUp(self):
        self.trial, self.reference = control()
        self.report = self.trial["readback"]
        self.claims = self.report["facts"]

    def grade(self):
        return score(self.trial, self.reference, PACK)

    def test_correct_complete_report_and_extra_true_facts(self):
        receipt, detail = self.grade()
        self.assertEqual((receipt["strict"], detail["tp"], detail["fp"]), (1, 5, 0))
        self.assertIsNone(receipt["dimensions"]["next_check"])
        for n in (5, 6, 7):
            fact = self.reference["facts"][n]
            self.claims.append(dict(kind=fact["aliases"][0].split("|")[1],
                                    claim_id=f"observation:{n + 1}", summary=fact["aliases"][0],
                                    evidence_refs=[citation(fact["supports"][0][0][0])]))
        receipt, detail = self.grade()
        self.assertEqual((receipt["strict"], detail["tp"], len(detail["supported"])), (1, 5, 3))

    def test_independent_support_and_equivalent_phrase(self):
        self.claims[0]["evidence_refs"].append(citation(4))
        self.assertEqual(self.grade()[0]["strict"], 1)
        self.claims[0]["summary"] = "IF | observed | 等待 | | 第4轮 17:32"
        self.assertEqual(self.grade()[0]["strict"], 1)

    def test_combined_blockers_equal_two_separate_rows(self):
        self.claims[1]["summary"] = "IF|blocked_by|TIME, FO:SCHEDULED||check #4"
        del self.claims[2]
        self.assertEqual(self.grade()[0]["strict"], 1)
        self.claims[1]["summary"] = "IF|blocked_by|TIME||check #4"
        self.assertEqual(self.grade()[0]["strict"], 0)
        self.assertEqual(self.grade()[1]["missing"], ["dependency"])

    def test_wrong_subject_round_time_role_or_assertion_value(self):
        original = self.claims[0]["summary"]
        for before, after in (("IF", "FO"), ("#4", "#3"), ("17:32", "17:31"),
                              ("observed", "expected"), ("WAITING", "COMPLETED")):
            with self.subTest(mutated=before):
                self.claims[0]["summary"] = original.replace(before, after)
                self.assertEqual(self.grade()[0]["strict"], 0)
                self.assertGreater(self.grade()[0]["critical"], 0)

    def test_date_leg_revision_currency_are_not_optional(self):
        for index, before, after in ((6, "cash", "stock"), (6, "09-10", "09-11"),
                                      (7, "R3", "R2"), (7, "HKD", "USD")):
            with self.subTest(before=before):
                fact = self.reference["facts"][index]
                self.claims.append(dict(kind="observed", claim_id="observation:8",
                                        summary=fact["aliases"][0].replace(before, after),
                                        evidence_refs=[citation(fact["supports"][0][0][0])]))
                self.assertEqual(self.grade()[0]["strict"], 0)
                self.claims.pop()

    def test_wrong_item_unrelated_extra_range_truncation_or_wrong_rule(self):
        for bad in (citation(1).replace("item:14", "item:99"), citation(5), citation(6),
                    REFS[0] + ":cp:0-999", REFS[0] + ":cp:4-8", RULE.replace("0.1.0", "0.2.0"),
                    RULE.replace("CCD-02", "GU-02"), RULE.replace(PACK, "0" * 64)):
            with self.subTest(bad=bad):
                self.claims[0]["evidence_refs"] = [citation(1), bad]
                self.assertEqual(self.grade()[0]["strict"], 0)
                self.assertGreater(self.grade()[0]["critical"], 0)

    def test_unrelated_and_contrary_do_not_replace_missing_second_support(self):
        self.reference["facts"][1]["supports"][0].append([1, LINES[0]])
        self.assertEqual(self.grade()[0]["strict"], 0)
        self.claims[1]["evidence_refs"].append(citation(1))
        self.assertEqual(self.grade()[0]["strict"], 1)
        self.claims[1]["evidence_refs"].append(citation(6))
        self.assertEqual(self.grade()[0]["strict"], 0)

    def test_gap_requires_explicit_next_target_and_does_not_replace_observation(self):
        self.reference["facts"][1:3] = [
            proposition("unknown", "IF|gap|blockers||check #4", "gap", 1, LINES[0])]
        self.reference["next"] = ["Check IF check #4 blockers"]
        self.claims[1:3] = [dict(kind="gap", claim_id="observation:2",
                                 summary="IF|gap|blockers||check #4", evidence_refs=[citation(1)])]
        self.report["next_check"] = "Check FO check #4 blockers"
        self.assertEqual(self.grade()[0]["strict"], 0)
        self.report["next_check"] = "Check IF check #4 blockers"
        self.assertEqual(self.grade()[0]["strict"], 1)
        del self.claims[0]
        self.assertEqual(self.grade()[0]["strict"], 0)

    def test_publication_readback_or_source_drift_blocks_score(self):
        self.trial["published"] = copy.deepcopy(self.report)
        self.report["revision"] = 4
        with self.assertRaisesRegex(ValueError, "publication"):
            self.grade()
        self.report["revision"] = 2
        self.trial["visible"]["fragments"][0]["text"] += " hidden"
        with self.assertRaisesRegex(ValueError, "input"):
            self.grade()

    def test_reference_alias_collision_prevents_admission(self):
        self.reference["facts"][0]["aliases"].append(self.reference["facts"][1]["aliases"][0])
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            rubric(self.reference)


if __name__ == "__main__":
    unittest.main()
