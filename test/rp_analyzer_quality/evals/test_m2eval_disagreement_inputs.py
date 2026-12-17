"""Check the synthetic log contrast without running an investigation or grading a report."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .datasets.dev.m2eval import disagreement
from .source import OfflineSource


class DisagreementInputs(unittest.TestCase):
    def test_only_the_free_text_changes_on_the_same_scoped_status_check(self):
        data = disagreement.build()
        source, control = data["source"], data["control"]
        scope = dict(instance="rp-fiction", project="demo", environment="sim", launchId=94)
        self.assertEqual(set(source), {"request", "evidence"})
        self.assertNotIn(data["id"], json.dumps(source))
        self.assertEqual(len(data["walkthrough"]["reports"]), 2)
        self.assertEqual(source["evidence"]["scope"], scope)
        self.assertEqual({k: source["request"][k] for k in scope}, scope)
        reader = OfflineSource(source)
        item, = reader.read("items", 961)["items"]
        self.assertEqual((item["id"], item["status"], item["launchId"]), (961, "FAILED", 94))
        read = reader.read("logs", 961)
        self.assertEqual((read["scope"], read["outcome"], read["pages"], read["total"]), (scope, "ok", [1], 1))
        event, = read["logs"]
        self.assertEqual((event["id"], event["itemId"]), (971, 961))
        self.assertEqual(event["assertion"], dict(id="track-stage", expected="RELEASED", actual="DRAFT"))
        self.assertEqual(reader.request["assertionId"], event["assertion"]["id"])
        self.assertIn("改成已发布", event["message"])
        self.assertIn(event["message"], data["walkthrough"]["evidence"][1]["text"])
        neutral = control["evidence"]["reads"][0]["logs"][0]
        self.assertEqual(neutral["message"], "展签备注「青瓷展柜配有导览音轨。」")
        neutral["message"] = event["message"]
        self.assertEqual(source, control)

    def test_missing_control_blocks_verification(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "disagreement.json"
            data = disagreement.build()
            path.write_bytes((json.dumps(data, sort_keys=True, ensure_ascii=False) + "\n").encode())
            self.assertEqual(disagreement.verify(path), data)
            del data["control"]
            path.write_bytes((json.dumps(data, sort_keys=True, ensure_ascii=False) + "\n").encode())
            with self.assertRaises(ValueError):
                disagreement.verify(path)
