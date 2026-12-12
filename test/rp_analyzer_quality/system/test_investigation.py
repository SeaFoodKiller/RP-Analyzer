"""End-to-end contrasts through the same graph used by the wheel worker."""

import json
import unittest

from rp_analyzer_agent.investigation import investigate

from ..evals.datasets.dev.make_m1 import build
from ..evals.source import OfflineSource


def replay(row: dict) -> dict:
    source = OfflineSource(row)
    return investigate(source.request, evidence_source=source, limits=source.limits)


class TestInvestigation(unittest.TestCase):
    def setUp(self):
        self.cases = {row["case_id"]: row for row in build()}

    def test_same_empty_array_different_evidence(self):
        empty = replay(self.cases["C02"])
        denied = replay(self.cases["C03"])
        for investigation in (empty, denied):
            self.assertEqual(investigation["report"]["attemptId"], 101)
            self.assertEqual([s["itemId"] for s in investigation["steps"] if s["action"] == "run"],
                             [101, 101])
            self.assertEqual(json.loads(json.dumps(investigation)), investigation)
        self.assertEqual(empty["steps"][1]["outcome"], "empty")
        self.assertEqual(empty["steps"][1]["coverage"]["total"], 0)
        self.assertIn("logs_empty", empty["report"]["facts"])
        self.assertEqual(denied["steps"][1]["outcome"], "denied")
        self.assertIsNone(denied["steps"][1]["coverage"]["total"])
        self.assertNotIn("logs_empty", denied["report"]["facts"])
        self.assertEqual(denied["report"]["stopReason"], "denied")

    def test_business_path_does_not_depend_on_quality_id_or_item_order(self):
        raw = self.cases["C01"]
        before = replay(raw)
        raw["case_id"] = "unseen"
        raw["evidence"]["items"].reverse()
        raw["evidence"]["reads"].reverse()
        after = replay(raw)
        for field in ("claims", "decisions", "report"):
            self.assertEqual(before[field], after[field])
        self.assertNotIn("unseen", json.dumps(after))

    def test_missing_page_cannot_borrow_the_other_cases_assertion(self):
        partial = replay(self.cases["C04"])
        complete = replay(self.cases["C05"])
        self.assertEqual(partial["steps"][1]["coverage"]["returned"], 20)
        self.assertNotIn("status_mismatch", partial["report"]["facts"])
        self.assertIn("status_mismatch", complete["report"]["facts"])

    def test_denied_residue_cannot_cross_either_boundary(self):
        sample = self.cases["S06"]
        marker = "STALE-ROW-DO-NOT-RELEASE"
        self.assertIn(marker, json.dumps(sample))
        source = OfflineSource(sample)
        source.read("items", 101)
        self.assertNotIn(marker, json.dumps(source.read("logs", 111)))
        self.assertNotIn(marker, json.dumps(replay(sample)))

    def test_identical_observations_allow_opposite_mechanisms(self):
        for case, side in (("K02", "test"), ("K03", "system")):
            state = replay(self.cases[case])
            claims = {claim["kind"]: claim["values"] for claim in state["claims"]}
            self.assertEqual(claims["amount_difference"]["difference"], "+50.00")
            self.assertEqual(claims["input_error"]["side"], side)
            self.assertIn("input_error", state["report"]["facts"])

    def test_losing_the_trace_downgrades_only_the_mechanism(self):
        sample = self.cases["K02"]
        original = sample["evidence"]["trace"]
        sample["evidence"]["trace"] = {"outcome": "unavailable", "rows": []}
        limited = replay(sample)
        self.assertEqual(limited["report"], replay(self.cases["K01"])["report"])
        self.assertIn("reference_agreement", limited["report"]["facts"])
        self.assertNotIn("input_error", limited["report"]["facts"])
        self.assertIn("possible_input_error", limited["report"]["hypotheses"])
        sample["evidence"]["trace"] = original
        self.assertIn("input_error", replay(sample)["report"]["facts"])

    def test_only_current_authorized_reads_are_delivered(self):
        source = OfflineSource(self.cases["K02"])
        with self.assertRaises(PermissionError):
            source.read("trace", 101)
        source = OfflineSource(self.cases["C02"])
        source.read("items", 101)
        with self.assertRaises(PermissionError):
            source.read("logs", 102)
