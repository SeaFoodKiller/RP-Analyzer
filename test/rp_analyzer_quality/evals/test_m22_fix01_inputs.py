"""Verify the FIX-01 inputs without importing the application, driver or graders."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .datasets.dev.m21.fix01 import FIRST, LAST, PREFIX, ROOT
from .datasets.dev.m22 import fix01, inputs


class Fix01Inputs(unittest.TestCase):
    def setUp(self):
        self.bundle = fix01.inventory()
        self.cases = self.bundle["sources"]
        self.complete = self.cases["complete"]

    def test_public_sources_keep_the_frozen_recovery_inventory(self):
        original = inputs.inventory()
        raw = (json.dumps(original, sort_keys=True) + "\n").encode()
        self.assertEqual(sha256(raw).hexdigest(), self.bundle["base_sha256"])
        self.assertEqual(len(original["scenarios"]), 45)
        for name in ("complete", "peer", "distinct"):
            self.assertEqual(self.cases[name], original["sources"][name])
        self.assertEqual(len(self.cases), 19)
        for case in self.cases.values():
            self.assertEqual(case.keys(), {"target", "responses"})

    def test_each_issue_changes_one_field_and_keeps_the_admitted_subject(self):
        other = self.cases["peer"]["responses"][ROOT + "/item/63"]["body"]["uuid"]
        self.assertNotEqual(other, self.complete["target"]["original_uuid"])
        uuid = deepcopy(self.complete)
        uuid["responses"][ROOT + "/item/62"]["body"]["uuid"] = other
        self.assertEqual(uuid, self.cases["uuid"])
        stats = deepcopy(self.complete)
        stats["responses"][ROOT + "/item/79"]["body"]["hasStats"] = True
        self.assertEqual(stats, self.cases["stats"])
        early = deepcopy(self.complete)
        rows = early["responses"][PREFIX]["body"]["content"]
        tail, = early["responses"][LAST]["body"]["content"]
        self.assertEqual((len(rows), tail["itemId"], tail["id"]), (20, 79, 910))
        tail["time"] = "2026-01-02T14:05:05Z"
        self.assertEqual(early, self.cases["early"])
        stamps = [row["time"] for row in [*rows, tail]]
        self.assertEqual(stamps, sorted(set(stamps), reverse=True))
        self.assertEqual(self.bundle["mutations"]["uuid"], dict(ref="item:62", field="uuid", value=other))
        self.assertEqual(self.bundle["mutations"]["stats"], dict(ref="item:79", field="hasStats", value=True))

    def test_boundary_events_move_only_log_910_on_its_own_page_inside_the_launch(self):
        replies = self.complete["responses"]
        child = replies[ROOT + "/item/79"]["body"]
        control = deepcopy(self.complete)
        routes = control["responses"]
        routes[PREFIX]["body"] = dict(content=routes.pop(LAST)["body"]["content"],
                                      page=dict(number=1, size=20, totalElements=1, totalPages=1))
        self.assertEqual(self.cases["single"], control)
        row, = routes[PREFIX]["body"]["content"]
        self.assertEqual((row["id"], row["itemId"]), (910, 79))
        times = dict(before="2026-01-02T14:05:08Z", start=child["startTime"], end=child["endTime"],
                     after="2026-01-02T14:05:44Z")
        self.assertLess(self.complete["target"]["start"], times["before"])
        self.assertLess(times["before"], child["startTime"])
        self.assertLess(child["endTime"], times["after"])
        self.assertLess(times["after"], self.complete["target"]["cutoff"])
        for name, stamp in times.items():
            row["time"] = stamp
            self.assertEqual(self.cases[name], control)
        for name, second in (("early", "05"), ("after", "44")):
            self.assertEqual(self.bundle["mutations"][name],
                             dict(ref="log:910", field="eventTime", value=f"2026-01-02T14:05:{second}+00:00"))

    def test_mid_investigation_and_pending_report_use_separate_barriers(self):
        scripts = self.bundle["restarts"]
        self.assertEqual(len(scripts), 11)
        for key, script in scripts.items():
            self.assertIn(script["source"], self.cases)
            if script["mutation"] is not None:
                self.assertIn(script["mutation"], self.bundle["mutations"])
            self.assertEqual(script["barrier"], "items_checkpoint" if key.endswith("_mid") else "before_commit")
        for name in ("uuid", "stats"):
            self.assertEqual(scripts[name + "_mid"], scripts[name] | dict(barrier="items_checkpoint"))
        self.assertEqual(scripts["reverse"], scripts["intact"] | dict(mutation="reverse"))
        self.assertEqual(scripts["after"], scripts["end"] | dict(mutation="after"))
        self.assertEqual(scripts["stats_sibling"], scripts["stats"] | dict(source="distinct"))
        other, = self.cases["distinct"]["responses"][FIRST]["body"]["content"]
        self.assertEqual(other["itemId"], 75)
        self.assertIn("assertion", json.loads(other["message"]))

    def test_suite_sources_differ_only_in_the_parent_field(self):
        path = ROOT + "/item/51"
        self.assertNotIn("parent", self.complete["responses"][path]["body"])
        self.assertEqual(self.cases["parent_missing"], self.complete)
        values = dict(null=None, int=999, object={"id": 999}, array=[999], float=1.5, bool=False, empty="")
        for name, value in values.items():
            case = deepcopy(self.cases["parent_" + name])
            parent = case["responses"][path]["body"].pop("parent")
            self.assertIs(type(parent), type(value))
            self.assertEqual(parent, value)
            self.assertEqual(case, self.complete)
        self.assertEqual(len(self.bundle["parents"]), 8)
        for key, script in self.bundle["parents"].items():
            self.assertEqual(script, dict(source=key, barrier="suite_ledger", operation="suite", path=path))

    def test_distinct_origins_have_the_same_legacy_suite_projection(self):
        null, obj, committed = (self.bundle["legacy"][key] for key in ("null", "object", "committed"))
        self.assertNotEqual(inputs.snapshot(self.cases[null["source"]]), inputs.snapshot(self.cases[obj["source"]]))
        self.assertEqual(obj, null | dict(source="parent_object"))
        self.assertEqual(null["response"], committed["response"] | dict(parent=None))
        self.assertEqual(committed["response"], self.complete["responses"][ROOT + "/item/51"]["body"])
        self.assertEqual((null["barrier"], committed["barrier"]), ("suite_ledger", "before_ack"))

    def test_each_clock_changes_at_one_reservation(self):
        clocks = self.bundle["clocks"]
        self.assertEqual(len(clocks), 8)
        launch = dict(operation="launch", reader_seconds=30, db_seconds=120, wait=0, transfer=False, http_limit=24)
        for seconds in (0, 29, 30, 31):
            self.assertEqual(clocks[f"wait_{seconds}"], launch | dict(wait=seconds))
        self.assertEqual(clocks["db_short"], launch | dict(db_seconds=2, wait=1))
        self.assertEqual(clocks["db_expired"], launch | dict(db_seconds=2, wait=2))
        self.assertEqual(clocks["takeover"], launch | dict(transfer=True))
        self.assertEqual(clocks["final"], launch | dict(operation="identity", http_limit=1))

    def test_each_missing_source_change_or_script_blocks_replay(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "inputs.json"

            def save(bundle: dict) -> None:
                path.write_text(json.dumps(bundle, sort_keys=True) + "\n", encoding="utf-8")

            save(self.bundle)
            self.assertEqual(fix01.load_inventory(path), self.bundle)
            for group in ("sources", "mutations", "restarts", "parents", "legacy", "clocks"):
                for key in self.bundle[group]:
                    with self.subTest(group=group, key=key):
                        reduced = self.bundle[group].copy()
                        del reduced[key]
                        save(self.bundle | {group: reduced})
                        with self.assertRaises(ValueError):
                            fix01.load_inventory(path)
            del self.complete["responses"][LAST]
            save(self.bundle)
            with self.assertRaises(ValueError):
                fix01.load_inventory(path)
