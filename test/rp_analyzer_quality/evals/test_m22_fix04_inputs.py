"""Check assignment coverage and source evidence without running or scoring a worker."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .datasets.dev.m21.fix01 import FIRST, LAST, LOGS, PREFIX, ROOT
from .datasets.dev.m22 import fix02, fix03, fix04, inputs
from .datasets.dev.m2eval import regression


class Fix04Inputs(unittest.TestCase):
    def setUp(self):
        self.plan = fix04.build()
        self.sources = self.plan["sources"]

    def test_only_one_a_log_id_changes_while_b_keeps_its_page_two_assertion(self):
        base = inputs.sources()["complete"]
        for family, local_id in (("denied", 7441), ("tied", 7442)):
            shared = deepcopy(self.sources[family + "_shared"])
            replies = shared["responses"]
            self.assertEqual(set(shared), {"target", "responses"})
            self.assertEqual(shared["target"], base["target"])
            for path in (PREFIX, LAST):
                self.assertEqual(replies[path], base["responses"][path])
            self.assertEqual(len(replies[PREFIX]["body"]["content"]), 20)
            last, = replies[LAST]["body"]["content"]
            self.assertEqual((last["itemId"], last["id"]), (79, 910))
            self.assertIn("assertion", json.loads(last["message"]))
            first = replies[FIRST]["body"]["content"][0]
            self.assertEqual((first["itemId"], first["id"]), (75, 910))
            first["id"] = local_id
            self.assertEqual(shared, self.sources[family + "_distinct"])

    def test_denied_page_and_tied_times_are_explicit_observations(self):
        denied = self.sources["denied_shared"]["responses"]
        page = denied[FIRST]["body"]
        self.assertEqual((len(page["content"]), page["page"]["totalElements"]), (20, 21))
        times = [row["time"] for row in page["content"]]
        self.assertEqual(times, sorted(set(times), reverse=True))
        self.assertEqual(denied[LOGS.format(75, 2)], {"status": 403})
        tied = self.sources["tied_shared"]["responses"][FIRST]["body"]
        self.assertEqual(tied["page"]["totalElements"], 2)
        left, right = tied["content"]
        self.assertEqual((left["id"], right["id"]), (910, 7441))
        self.assertEqual(left["time"], right["time"])

    def test_only_digest_refresh_differs_between_the_two_owner_edits(self):
        self.assertEqual(self.plan["budget"], dict(actions=3, reads=3, seconds=120, http_limit=24))
        scripts = self.plan["native"]
        self.assertEqual(len(scripts), 14)
        self.assertEqual(len({row["key"] for row in scripts}), 14)
        self.assertEqual({(r["source"], r["checkpoint"]) for r in scripts if r["change"] == "intact"},
                         {(name, stage) for name in self.sources for stage in ("none", "review_a", "publish")})
        self.assertEqual({(r["source"], r["checkpoint"], r["change"]) for r in scripts if r["change"] != "intact"},
                         {("tied_shared", "review_a", edit) for edit in ("drop_owner", "stale_digest")})
        edit = dict(path="reader_state.log_owners", remove=[910, 75])
        self.assertEqual(self.plan["changes"], dict(drop_owner=dict(edit, refresh_digest=True),
                                                   stale_digest=dict(edit, refresh_digest=False)))

    def test_receipt_sources_match_the_pinned_public_tasks(self):
        refs = self.plan["receipts"]
        second, third, teaching = fix02.build(), fix03.build(), regression.build()
        for bundle, checksum in ((second, refs["dispatch"]["inputs"]), (third, refs["capture"]["inputs"]),
                                 (teaching, refs["teaching"]["H7X4"]), (second, refs["teaching"]["C03"])):
            raw = (json.dumps(bundle, sort_keys=True, ensure_ascii=bundle is not teaching) + "\n").encode()
            self.assertEqual(sha256(raw).hexdigest(), checksum)
        dispatch = [r["key"] for r in second["native"] if r["checkpoint"] == "dispatch"]
        self.assertEqual(refs["dispatch"]["keys"], dispatch)
        capture = refs["capture"]
        plan, = [r for r in third["native"] if r["key"] == capture["key"]]
        replies = third["sources"][plan["source"]]["responses"]
        for item in capture["items"]:
            self.assertTrue(replies[f"{ROOT}/item/{item}"]["body"]["endTime"])
        for source, original in ((teaching["source"], 831), (second["sources"]["C03"], 101)):
            read = source["evidence"]["reads"][0]
            self.assertEqual((read["itemId"], read["outcome"], read["total"]), (original, "denied", None))

    def test_missing_bundle_assignment_or_denied_route_blocks_replay(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "inputs.json"
            with self.assertRaises(FileNotFoundError):
                fix04.verify(path)
            path.write_text(json.dumps(self.plan, sort_keys=True) + "\n")
            self.assertEqual(fix04.verify(path), self.plan)
            missing = deepcopy(self.plan)
            del missing["sources"]["denied_shared"]["responses"][LOGS.format(75, 2)]
            for reduced in (missing, self.plan | dict(native=self.plan["native"][:-1])):
                path.write_text(json.dumps(reduced, sort_keys=True) + "\n")
                with self.assertRaises(ValueError):
                    fix04.verify(path)
