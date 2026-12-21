"""Mutation and accounting checks over synthetic evidence, using no provider or application code."""

import unittest
from copy import deepcopy

from ..evaluation.grade import FIELDS
from ..evaluation.test_grade import control, LINES, PACK, REFS
from .compare import aggregate_stage, compare_events, compare_facts, repeatability
from .plan import expand
from .stages import assess_candidates, model_transitions, stage_outcome
from .study import compare_snapshot, verify_crossover


def make_facts(reference: dict) -> list:
    facts = []
    for f in reference["facts"][:5]:
        index = f["supports"][0][0][0] - 1
        span = dict(ref=REFS[index], start=0, end=len(LINES[index]))
        facts.append(dict(zip(FIELDS, f["aliases"][0].split("|"), strict=True)) | dict(evidence=[span]))
    return facts


class Stages(unittest.TestCase):
    def setUp(self):
        self.trial, self.ref = control()
        self.facts = make_facts(self.ref)
        self.trial.update(pre_projection=self.facts, arm="C")

    def assess(self):
        return assess_candidates(self.facts, self.trial["visible"], self.ref)[0]

    def test_candidate_without_rule_is_distinct_from_report_without_rule(self):
        self.assertEqual(self.assess()["f1"], 1)
        self.trial["readback"]["facts"][1]["evidence_refs"].pop()
        stages = dict(raw=self.facts, verified=self.facts, added=[])
        result, metrics, detail = stage_outcome(self.trial, stages, self.ref, PACK)
        self.assertEqual(result["strict"], 0)
        self.assertEqual(metrics["raw"]["tp"], 5)
        self.assertEqual(metrics["added"]["tp"], 0)
        self.assertEqual(metrics["final"]["tp"], 4)
        self.assertEqual(detail["final"]["errors"][0][1], "MISSING_RULE")

    def test_wrong_role_subject_round_or_clipped_source_fails_raw_support(self):
        for change in (dict(role="actual"), dict(subject="FO"), dict(phase="check #2"),
                       dict(evidence=[dict(ref=REFS[0], start=0, end=2)])):
            trial = deepcopy(self.facts)
            trial[0].update(change)
            metrics, _ = assess_candidates(trial, self.trial["visible"], self.ref)
            self.assertEqual((metrics["tp"], metrics["critical"]), (4, 1))

    def test_duplicate_proposal_does_not_inflate_credit(self):
        self.facts.append(deepcopy(self.facts[0]))
        self.assertEqual((self.assess()["tp"], self.assess()["count"]), (5, 6))
        counts = model_transitions(dict(raw=self.facts, verified=self.facts[:5], added=[self.facts[2]]))
        self.assertEqual((counts["not_retained"], counts["verified_not_added"]), (1, 4))
        self.assertIsNone(aggregate_stage([None, None]))
        with self.assertRaises(ValueError):
            aggregate_stage([self.assess(), None])

    def test_wrong_snapshot_or_blind_binding_stops_study(self):
        t = self.trial | dict(mode="replay_service", model_mode="recorded",
                              proposal_sha256="a"*64, stages=dict(raw=self.facts))
        compare_snapshot(t, t)
        with self.assertRaises(ValueError):
            compare_snapshot(t | dict(visible={}), t)
        actual = {("x", a, 2): deepcopy(t) for a in ("C0", "Cblind")}
        verify_crossover(actual)
        actual["x", "Cblind", 2]["stages"]["raw"][1]["value"] = "FOREIGN"
        with self.assertRaises(ValueError):
            verify_crossover(actual)


class Accounting(unittest.TestCase):
    def test_repeated_outcomes_are_nested_and_not_treated_as_new_events(self):
        baseline = [dict(family=f, event=f, variant=v, example=f+v, arm="A", rep=1)
                    for f in ("J03", "J19") for v in ("rich", "limited")]
        plan = expand(baseline)
        self.assertEqual(len(plan), 56)
        scores = {(r["example"], r["arm"], r["rep"]): {"strict": int(r["arm"] == "C" and r["rep"] == 1)}
                  for r in plan}
        result = compare_events(plan, scores, "C", "B")["strata"]["all"]
        self.assertEqual((result["events"], result["delta"], result["wins"]), (2, 1/3, 2))
        with self.assertRaises(ValueError):
            compare_events([r for r in plan if r["rep"] != 3], scores, "C", "B")
        facts = {k: {s: dict(hits=["f"] if v["strict"] else [], fp=0, supported=[])
                     for s in ("raw", "verified", "added", "combined", "final")} for k, v in scores.items()}
        examples = {r["example"] for r in plan}
        self.assertEqual(compare_facts(examples, facts, "C", "B")["required_gained"], 4)
        stability = repeatability("C", examples, scores, facts)
        self.assertEqual((stability["same_strict"], stability["final"]["jaccard"]), (0, 0))


if __name__ == "__main__":
    unittest.main()
