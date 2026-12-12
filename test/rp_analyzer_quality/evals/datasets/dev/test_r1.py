"""Check R1 changes against the public source records, without running the candidate."""

import json
import unittest
from copy import deepcopy

from . import make_m1, r1


class PublicVariantInputs(unittest.TestCase):
    def setUp(self):
        self.sources = {case["case_id"]: case for case in make_m1.build()}
        self.variants = r1.build()

    def test_each_rebuild_returns_independent_copies(self):
        self.assertEqual(len(self.variants), 12)
        self.assertEqual(self.variants, r1.build())
        self.variants["foreign_trace"]["request"].clear()
        self.assertEqual(self.variants["mixed_trace"]["request"], self.sources["K02"]["request"])
        self.assertEqual(r1.build()["foreign_trace"]["request"], self.sources["K02"]["request"])

    def test_only_the_selected_row_carries_the_marker_and_changed_binding(self):
        crossed = {"instance": "rp-fiction", "project": "demo", "environment": "sim", "launchId": 62}
        serialized = json.dumps(self.variants)
        self.assertEqual(len(r1.MARKERS), 6)
        for key, family, field, value in (
            ("foreign_reference", "reference", "attemptId", 102),
            ("foreign_trace", "trace", "attemptId", 102),
            ("wrong_assertion", "trace", "assertionId", "total-2"),
            ("mixed_trace", "trace", "attemptId", 102),
            ("foreign_project", "reference", "project", "other"),
            ("foreign_scope", "trace", "scope", crossed),
        ):
            with self.subTest(variant=key):
                case = self.variants[key]
                rows = case["evidence"][family]["rows"]
                marked = rows.pop()
                self.assertEqual(serialized.count(r1.MARKERS[key]), 1)
                self.assertEqual(marked.pop("id"), r1.MARKERS[key])
                self.assertEqual(marked.pop(field), value)
                original = self.sources["K02"]["evidence"][family]["rows"][0]
                self.assertEqual(marked, {k: v for k, v in original.items() if k not in ("id", field)})
                if key != "mixed_trace":
                    rows.append(original)
                self.assertEqual(case, self.sources["K02"])

    def test_rule_endpoints_move_without_shifting_any_observation(self):
        original = self.sources["K02"]
        event = original["evidence"]["reads"][0]["logs"][0]["time"]
        cutoff = original["request"]["cutoff"]
        self.assertLess(cutoff, original["evidence"]["capturedAt"])
        for key, field in (
            ("expires_before_cutoff", "validUntil"), ("starts_after_event", "validFrom"),
            ("at_valid_from", "validFrom"), ("at_valid_until", "validUntil"),
        ):
            with self.subTest(variant=key):
                case = self.variants[key]
                reference = case["evidence"]["reference"]["rows"][0]
                if key in ("at_valid_from", "at_valid_until"):
                    self.assertEqual(reference[field], event)
                else:
                    self.assertLess(event, reference[field])
                    self.assertLess(reference[field], cutoff)
                reference[field] = original["evidence"]["reference"]["rows"][0][field]
                self.assertEqual(case, original)
        missing = deepcopy(original)
        del missing["evidence"]["reads"][0]["logs"][0]["time"]
        self.assertEqual(self.variants["missing_event_time"], missing)

    def test_extra_same_name_item_has_its_own_identity(self):
        case = self.variants["multiple_decoys"]
        items = case["evidence"]["items"]
        extra = items.pop()
        self.assertEqual(case, self.sources["C01"])
        self.assertEqual((items[-1]["id"], extra["id"]), (103, 104))
        self.assertEqual(extra["name"], items[0]["name"])
        for field in ("uuid", "testCaseId"):
            self.assertNotIn(extra[field], [item[field] for item in items])
