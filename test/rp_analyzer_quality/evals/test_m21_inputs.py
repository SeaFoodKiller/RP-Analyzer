"""Public data contracts. Check input delivery and provenance without running an investigation."""

import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .datasets.dev.m21.inputs import combined_cases, inventory, load_inventory


def encode(bundle: dict) -> bytes:
    return (json.dumps(bundle, sort_keys=True) + "\n").encode()


def logs(item: int, number: int) -> str:
    return f"/api/v1/demo_personal/log?filter.eq.item={item}&page.page={number}&page.size=20&page.sort=logTime,DESC"


class PublicInputs(unittest.TestCase):
    def test_clean_builds_keep_m20_and_pin_the_new_cases_including_the_missing_page(self):
        bundle = inventory()
        legacy = {key: bundle[key] for key in ("r4", "logs")}
        self.assertEqual(sha256(encode(legacy)).hexdigest(),
                         "15aec6b1402e92e535dfee8cd7edf3819b04e27c4e611b649eaa67c4f2bee370")
        self.assertEqual([len(bundle[key]) for key in ("r4", "logs", "combined")], [3, 7, 7])
        with TemporaryDirectory() as directory:
            path = Path(directory) / "public.json"
            path.write_bytes(encode(inventory()))
            self.assertEqual(load_inventory(path), bundle)
            self.assertNotIn(logs(79, 2), bundle["combined"]["truncated"]["responses"])

    def test_each_missing_input_and_accidental_loss_of_page_two_block_the_inventory(self):
        bundle = inventory()
        with TemporaryDirectory() as directory:
            path = Path(directory) / "missing.json"
            with self.assertRaises(FileNotFoundError):
                load_inventory(path)
            for family, cases in bundle.items():
                for key in range(len(cases)) if isinstance(cases, list) else cases:
                    with self.subTest(family=family, key=key):
                        changed = deepcopy(bundle)
                        del changed[family][key]
                        path.write_bytes(encode(changed))
                        with self.assertRaises(ValueError):
                            load_inventory(path)
            del bundle["combined"]["complete"]["responses"][logs(79, 2)]
            path.write_bytes(encode(bundle))
            with self.assertRaises(ValueError):
                load_inventory(path)

    def test_empty_and_paged_children_belong_to_the_same_failed_step(self):
        case = combined_cases()["complete"]
        target, replies = case["target"], case["responses"]
        self.assertEqual(set(target), {"project", "reader", "environment", "launch", "launch_uuid",
                                       "original", "original_uuid", "start", "cutoff"})
        parent = replies["/api/v1/demo_personal/item/62"]["body"]
        self.assertEqual(parent["uuid"], target["original_uuid"])
        self.assertEqual((parent["type"], parent["status"]), ("STEP", "FAILED"))
        self.assertFalse(parent["hasChildren"])
        self.assertTrue(parent["hasNestedSteps"])
        children, = [reply["body"]["content"] for path, reply in replies.items() if "/item?" in path]
        self.assertEqual([child["id"] for child in children], [75, 79])
        for child in children:
            self.assertFalse(child["hasStats"])
            self.assertEqual(child["parent"], target["original"])
            self.assertEqual(child["launchId"], target["launch"])
            self.assertEqual(child, replies[f"/api/v1/demo_personal/item/{child['id']}"]["body"])
        empty, prefix, tail = [replies[path]["body"] for path in (logs(75, 1), logs(79, 1), logs(79, 2))]
        for body, number, total, count in ((empty, 1, 0, 0), (prefix, 1, 21, 20), (tail, 2, 21, 1)):
            self.assertEqual(body["page"], dict(number=number, size=20, totalElements=total,
                                                totalPages=2 if total else 0))
            self.assertEqual(len(body["content"]), count)
        rows = prefix["content"] + tail["content"]
        self.assertEqual(len({row["id"] for row in rows}), 21)
        self.assertEqual({row["itemId"] for row in rows}, {79})
        times = [row["time"] for row in rows]
        self.assertEqual(times, sorted(set(times), reverse=True))
        self.assertTrue(children[1]["startTime"] <= times[-1] <= times[0] <= children[1]["endTime"])
        self.assertTrue(all(row["level"] == "info" and row["message"].startswith("Check queue ")
                            for row in prefix["content"]))
        self.assertEqual(json.loads(rows[-1]["message"]),
                         {"assertion": {"id": "queue-7", "expected": "DONE", "actual": "QUEUED"}})

    def test_variants_change_only_the_second_page_of_the_same_read(self):
        cases = combined_cases()
        last = logs(79, 2)
        common = cases["truncated"]
        pages = {}
        for key, case in cases.items():
            if key != "truncated":
                pages[key] = case["responses"].pop(last)
                self.assertEqual(case, common)
        self.assertEqual(pages["page2_timeout"], {"status": None, "body": None})
        self.assertEqual(pages["denied_stale"], pages["complete"] | {"status": 403})
        first_id = common["responses"][logs(79, 1)]["body"]["content"][0]["id"]
        for key, field, value in (("duplicate_id", "id", first_id), ("wrong_owner", "itemId", 75),
                                  ("invalid_assertion", "message",
                                   '{"assertion":{"id":"queue-7","expected":"DONE","actual":false}}')):
            expected = deepcopy(pages["complete"])
            expected["body"]["content"][0][field] = value
            self.assertEqual(pages[key], expected)
