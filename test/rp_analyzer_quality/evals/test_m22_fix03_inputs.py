"""Public checkpoint scripts and synthetic routes only."""

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .datasets.dev.m21.fix01 import FIRST, LAST, PREFIX, ROOT
from .datasets.dev.m21.inputs import combined_cases
from .datasets.dev.m22 import fix03, inputs


class Fix03Inputs(unittest.TestCase):
    def setUp(self):
        self.plan = fix03.build()
        self.sources = self.plan["sources"]

    def test_each_checkpoint_edit_has_an_intact_twin_with_the_same_source_and_budget(self):
        self.assertEqual(self.plan["budget"], dict(actions=3, reads=3, seconds=120, http_limit=24))
        self.assertEqual(self.plan["changes"], {
            "stale_budget": dict(path="gaps", value=["budget_exhausted"]),
            "clear_gaps": dict(path="gaps", value=[]),
            "stats": dict(ref="item:79", field="hasStats", value=True),
        })
        scripts = self.plan["native"]
        self.assertEqual(len(scripts), 12)
        self.assertEqual(len({row["key"] for row in scripts}), 12)
        for control, edited in zip(scripts[::2], scripts[1::2], strict=True):
            self.assertEqual(control["change"], "intact")
            self.assertEqual(edited["source"], control["source"])
            self.assertEqual(edited["checkpoint"], control["checkpoint"])
            self.assertEqual(edited["key"], control["key"].removesuffix("_intact") + "_" + edited["change"])
        self.assertEqual({(row["checkpoint"], row["source"], row["change"]) for row in scripts[1::2]}, {
            ("review_items", "complete", "stale_budget"),
            ("review_a", "complete", "stale_budget"),
            ("review_b", "invalid_assertion", "clear_gaps"),
            ("review_b", "denied_stale", "clear_gaps"),
            ("publish", "invalid_assertion", "stats"),
            ("publish", "both_invalid", "stats"),
        })

    def test_stale_denial_and_malformed_second_page_keep_their_original_inputs(self):
        original = inputs.sources()
        for name in ("complete", "denied_stale"):
            self.assertEqual(self.sources[name], original[name])
        denied = deepcopy(self.sources["denied_stale"])
        self.assertEqual(denied["responses"][LAST]["status"], 403)
        denied["responses"][LAST]["status"] = 200
        self.assertEqual(denied, self.sources["complete"])
        invalid = self.sources["invalid_assertion"]
        self.assertEqual(invalid, combined_cases()["invalid_assertion"])
        self.assertEqual(invalid["responses"][FIRST]["body"]["content"], [])
        self.assertEqual(len(invalid["responses"][PREFIX]["body"]["content"]), 20)
        tail, = invalid["responses"][LAST]["body"]["content"]
        self.assertIs(json.loads(tail["message"])["assertion"]["actual"], False)

    def test_both_invalid_adds_a_malformed_row_on_a_without_changing_b(self):
        both = deepcopy(self.sources["both_invalid"])
        replies = both["responses"]
        first = replies[ROOT + "/item/75"]["body"]
        listing, = (reply["body"]["content"] for path, reply in replies.items() if "/item?" in path)
        self.assertEqual(first, listing[0])
        self.assertEqual((first["status"], first["parent"], first["hasStats"]), ("FAILED", 62, False))
        row, = replies[FIRST]["body"]["content"]
        self.assertEqual((row["itemId"], row["id"]), (75, 7441))
        self.assertLess(first["startTime"], row["time"])
        self.assertLess(row["time"], first["endTime"])
        self.assertIs(json.loads(row["message"])["assertion"]["actual"], False)
        self.assertTrue(all(log["itemId"] == 79 and log["id"] != row["id"]
                            for page in (PREFIX, LAST) for log in replies[page]["body"]["content"]))
        original = self.sources["invalid_assertion"]
        first["status"] = listing[0]["status"] = "PASSED"
        replies[FIRST] = original["responses"][FIRST]
        self.assertEqual(both, original)

    def test_missing_assignment_or_altered_denial_blocks_replay(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "inputs.json"

            def save(plan):
                path.write_text(json.dumps(plan, sort_keys=True) + "\n", encoding="utf-8")

            save(self.plan)
            self.assertEqual(fix03.verify(path), self.plan)
            for index, script in enumerate(self.plan["native"]):
                with self.subTest(key=script["key"]):
                    reduced = self.plan["native"].copy()
                    reduced.pop(index)
                    save(self.plan | {"native": reduced})
                    with self.assertRaises(ValueError):
                        fix03.verify(path)
            self.sources["denied_stale"]["responses"][LAST]["status"] = 200
            save(self.plan)
            with self.assertRaises(ValueError):
                fix03.verify(path)
