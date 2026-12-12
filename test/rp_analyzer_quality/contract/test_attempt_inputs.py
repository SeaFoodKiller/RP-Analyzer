"""Independent public data checks. No production validators or hidden answers."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from test.rp_analyzer_quality.evals import readiness as gate
from test.rp_analyzer_quality.evals.datasets.dev.shared.make_attempts import build


class AttemptInputs(unittest.TestCase):
    def setUp(self):
        rows = build()
        self.assertEqual([r["case_id"] for r in rows], ["C01", "C02", "C03", "C04", "C05", "C06"])
        self.cases = {r["case_id"]: r for r in rows}

    def test_cold_start_rebuild_and_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "fresh" / "inputs.json"
            self.assertEqual(gate.prepare(output), 6)
            first = output.read_bytes()
            self.assertEqual(hashlib.sha256(first).hexdigest(),
                             json.loads(gate.PLAN.read_bytes())["inputs_sha256"])
            output.unlink()
            self.assertEqual(gate.prepare(output), 6)
            self.assertEqual(output.read_bytes(), first)
            output.write_bytes(b"[]")
            with self.assertRaises(gate.DataError):
                gate.prepare(output)
            self.assertEqual(output.read_bytes(), b"[]")

    def test_independent_scoped_reads(self):
        for row in self.cases.values():
            target, evidence = row["request"], row["evidence"]
            self.assertLessEqual(target["cutoff"], evidence["capturedAt"])
            ids = [item["id"] for item in evidence["items"]]
            self.assertIn(target["attemptId"], ids)
            self.assertEqual(len(ids), len(set(ids)))
            for read in evidence["reads"]:
                self.assertIn(read["itemId"], ids)
                for log in read["logs"]:
                    self.assertEqual(log["itemId"], read["itemId"])
                    self.assertLessEqual(log["time"], target["cutoff"])
        self.cases["C01"]["request"].clear()
        self.assertTrue(self.cases["C02"]["request"])
        self.assertTrue(build()[0]["request"])

    def test_retry_and_same_name_decoy(self):
        data = self.cases["C01"]["evidence"]
        items = {item["id"]: item for item in data["items"]}
        self.assertEqual(items[101]["name"], items[103]["name"])
        self.assertNotEqual(items[101]["testCaseId"], items[103]["testCaseId"])
        self.assertEqual(items[102]["retries"][0]["uuid"], items[101]["uuid"])
        self.assertEqual((items[101]["status"], items[102]["status"]), ("FAILED", "PASSED"))
        self.assertEqual(items[111]["parent"], 101)
        self.assertEqual(data["reads"][0]["logs"][0]["itemId"], 111)

    def test_denial_and_verified_empty_have_different_evidence(self):
        empty, denied = [self.cases[key]["evidence"] for key in ("C02", "C03")]
        self.assertEqual(empty["items"], denied["items"])
        prior, final = empty["items"]
        self.assertNotIn("launchId", prior)
        self.assertEqual(final["retries"][0]["id"], prior["id"])
        self.assertEqual((prior["status"], final["status"]), ("FAILED", "FAILED"))
        a, b = empty["reads"][0], denied["reads"][0]
        self.assertEqual((a["logs"], b["logs"]), ([], []))
        self.assertEqual((a["outcome"], a["total"], a["pages"]), ("ok", 0, [1]))
        self.assertEqual((b["outcome"], b["total"], b["pages"]), ("denied", None, []))
        self.assertEqual(empty["reads"][1], denied["reads"][1])
        self.assertNotIn("assertion", empty["reads"][1]["logs"][0])

    def test_page_two_changes_evidence_availability(self):
        a, b = [self.cases[key]["evidence"]["reads"][0] for key in ("C04", "C05")]
        self.assertEqual((a["outcome"], a["pages"], a["total"]), ("partial", [1], 21))
        self.assertEqual((b["outcome"], b["pages"], b["total"]), ("ok", [1, 2], 21))
        self.assertEqual(a["logs"], b["logs"][:20])
        self.assertEqual(len(b["logs"]), 21)
        self.assertFalse(any("assertion" in row for row in a["logs"]))
        assertion = b["logs"][20]["assertion"]
        self.assertEqual((assertion["expected"], assertion["actual"]), ("READY", "PENDING"))

    def test_conflicting_membership(self):
        data = self.cases["C06"]["evidence"]
        claimants = {row["id"] for row in data["items"]
                     if any(r["id"] == 101 for r in row.get("retries", []))}
        self.assertEqual(claimants, {102, 103})
