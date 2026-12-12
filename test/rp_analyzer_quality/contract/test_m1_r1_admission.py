"""Evaluator admission of the separate R1 public contrasts. Never add them to scored keys."""

from hashlib import sha256
import json
import unittest

from test.rp_analyzer_quality.evals.admission import DataError, check_amount_probe
from test.rp_analyzer_quality.evals.datasets.dev import make_m1, r1

VARIANTS_SHA = "dc27a5b78778c5b7c381717a64f7fcf6e21be3704c5a20cca76c69cc0067cae1"


class R1PublicContrasts(unittest.TestCase):
    def setUp(self):
        self.originals = {row["case_id"]: row for row in make_m1.build()}
        self.variants = r1.build()

    def test_variants_rebuild_as_a_separate_inventory(self):
        self.assertEqual(len(self.variants), 12)
        self.assertEqual(self.variants, r1.build())
        raw = (json.dumps(self.variants, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()
        self.assertEqual(sha256(raw).hexdigest(), VARIANTS_SHA)

    def test_only_the_marked_row_changes_owner(self):
        original = self.originals["K02"]
        scope = {key: original["request"][key] for key in ("instance", "project", "environment")}
        changes = {
            "foreign_reference": ("reference", {"attemptId": 102}),
            "foreign_trace": ("trace", {"attemptId": 102}),
            "wrong_assertion": ("trace", {"assertionId": "total-2"}),
            "mixed_trace": ("trace", {"attemptId": 102}),
            "foreign_project": ("reference", {"project": "other"}),
            "foreign_scope": ("trace", {"scope": scope | {"launchId": 62}}),
        }
        self.assertEqual(r1.MARKERS.keys(), changes.keys())
        self.assertEqual(len(set(r1.MARKERS.values())), 6)
        for key, (family, mutation) in changes.items():
            with self.subTest(key=key):
                row = self.variants[key]
                baseline, = original["evidence"][family]["rows"]
                batch = row["evidence"][family]["rows"]
                self.assertEqual(batch.pop(), baseline | mutation | {"id": r1.MARKERS[key]})
                if key != "mixed_trace":
                    batch.append(baseline)
                self.assertEqual(row, original)

    def test_rule_eligibility_uses_the_event_even_when_cutoff_differs(self):
        original = self.originals["K02"]
        event = original["evidence"]["reads"][0]["logs"][0]["time"]
        between = "2026-12-01T10:00:45Z"
        self.assertLess(event, between)
        self.assertLess(between, original["request"]["cutoff"])
        for key, field, instant in (
            ("expires_before_cutoff", "validUntil", between),
            ("starts_after_event", "validFrom", between),
            ("at_valid_from", "validFrom", event),
            ("at_valid_until", "validUntil", event),
        ):
            with self.subTest(key=key):
                row = self.variants[key]
                if key == "starts_after_event":
                    with self.assertRaisesRegex(DataError, "wrong rule dates"):
                        check_amount_probe(row)
                else:
                    check_amount_probe(row)
                reference, = row["evidence"]["reference"]["rows"]
                self.assertEqual(reference[field], instant)
                reference[field] = original["evidence"]["reference"]["rows"][0][field]
                self.assertEqual(row, original)

    def test_missing_assertion_time_blocks_mechanism_admission(self):
        row = self.variants["missing_event_time"]
        with self.assertRaisesRegex(DataError, "missing assertion event time"):
            check_amount_probe(row)
        row["evidence"]["reads"][0]["logs"][0]["time"] = "2026-12-01T10:00:29Z"
        self.assertEqual(row, self.originals["K02"])

    def test_decoy_is_a_distinct_same_name_test_on_the_same_launch(self):
        row = self.variants["multiple_decoys"]
        items = row["evidence"]["items"]
        extra = items.pop()
        self.assertEqual(row, self.originals["C01"])
        self.assertEqual(extra["id"], 104)
        self.assertNotIn(extra["uuid"], {item["uuid"] for item in items})
        self.assertNotIn(extra["testCaseId"], {item["testCaseId"] for item in items})
        self.assertEqual((extra["name"], extra["launchId"]), (items[0]["name"], 61))
