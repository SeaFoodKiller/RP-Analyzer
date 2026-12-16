"""Producer checks for the public inputs only. No investigator or evaluator imports."""

from copy import deepcopy
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .datasets.dev.m21.fix01 import FIRST, LAST, LOGS, PREFIX, ROOT
from .datasets.dev.m22 import fix02, inputs
from .datasets.dev.m2eval import regression


class Fix02Inputs(unittest.TestCase):
    def setUp(self):
        self.plan = fix02.build()
        self.sources = self.plan["sources"]

    def test_original_recovery_sources_and_cutoff_are_unchanged(self):
        base = inputs.inventory()
        raw = (json.dumps(base, sort_keys=True) + "\n").encode()
        self.assertEqual(sha256(raw).hexdigest(), self.plan["base_sha256"])
        self.assertEqual(len(base["scenarios"]), 45)
        self.assertEqual(self.plan["budget"], dict(actions=3, reads=3, seconds=120, http_limit=24))
        self.assertEqual(len(self.sources), 8)
        for key in ("complete", "retry_passed", "retry_failed", "page2_timeout", "page2_missing", "denied_stale"):
            self.assertEqual(self.sources[key], base["sources"][key])
        self.assertEqual(self.plan["changes"]["denied"]["resume_identity"], base["identity"]["403"])

    def test_only_the_last_response_changes_between_complete_and_gaps(self):
        complete = self.sources["complete"]["responses"]
        self.assertEqual(complete[FIRST]["body"]["content"], [])
        self.assertEqual(len(complete[PREFIX]["body"]["content"]), 20)
        last, = complete[LAST]["body"]["content"]
        self.assertEqual((last["itemId"], last["id"]), (79, 910))
        for key, status in (("page2_missing", 404), ("page2_timeout", None), ("denied_stale", 403)):
            variant = deepcopy(self.sources[key])
            response = variant["responses"].pop(LAST)
            self.assertEqual(response["status"], status)
            if status == 403:
                self.assertEqual(response["body"], complete[LAST]["body"])
            variant["responses"][LAST] = complete[LAST]
            self.assertEqual(variant, self.sources["complete"])

    def test_both_reviews_preserve_the_admitted_subject_and_change_one_field(self):
        native = {script["key"]: script for script in self.plan["native"]}
        self.assertEqual(len(native), 21)
        for count, point in enumerate(("review_items", "review_a"), 1):
            for change in ("intact", "wrong", "empty"):
                key = f"review{count}_{change}"
                self.assertEqual(native[key], dict(key=key, source="complete", checkpoint=point, change=change))
        changes = self.plan["changes"]
        self.assertEqual(changes["wrong"], dict(path="decisions.0.claimId", value="retry_status"))
        self.assertEqual(changes["empty"], dict(path="decisions", value=[]))
        self.assertEqual(changes["stats"], dict(ref="item:79", field="hasStats", value=True))
        self.assertEqual(changes["drop_pending"], dict(path="reader_state.pending", remove_id=79))
        self.assertEqual(changes["budget"], dict(actions=2, reads=2))
        self.assertEqual(changes["missing"], dict(ref="logs:101", remove="capturedAt"))

    def test_empty_query_capture_moves_relative_to_original_start_and_cutoff(self):
        stamps = self.plan["captured_at"]
        for result in ("passed", "failed"):
            source = self.sources["retry_" + result]
            responses = source["responses"]
            self.assertEqual(responses[ROOT + "/item/102"]["body"]["status"], result.upper())
            self.assertEqual(responses[LOGS.format(101, 1)]["body"]["page"]["totalElements"], 0)
            start = datetime.fromisoformat(responses[ROOT + "/item/101"]["body"]["startTime"])
            for key in ("early", "offset_early"):
                self.assertEqual(datetime.fromisoformat(stamps[key]), start - timedelta(seconds=1))
            for key in ("equal", "offset"):
                self.assertEqual(datetime.fromisoformat(stamps[key]), start)
            self.assertGreater(datetime.fromisoformat(stamps["late"]), datetime.fromisoformat(source["target"]["cutoff"]))
            with self.assertRaises(ValueError):
                datetime.fromisoformat(stamps["malformed"])

    def test_native_and_direct_lanes_have_distinct_inventories(self):
        for group, count in (("native", 21), ("direct", 36), ("pairs", 10), ("clocks", 5)):
            keys = {row["key"] for row in self.plan[group]}
            self.assertEqual(len(self.plan[group]), count)
            self.assertEqual(len(keys), count)
        native = {row["key"] for row in self.plan["native"]}
        direct = {row["key"] for row in self.plan["direct"]}
        self.assertEqual(native - direct, {"dispatch_short", "dispatch_expired", "dispatch_takeover"})
        self.assertEqual(direct - native, {
            "review1_drop_pending", "review2_drop_pending", "review_b_intact", "review2_denied",
            "review2_budget", "review2_stats",
            *(f"retry_{status}_{change}" for status in ("passed", "failed")
              for change in ("missing", "malformed", "equal", "offset", "offset_early", "late")),
        })
        self.assertEqual(self.plan["clock_setup"], dict(operation="launch", db_ms=2000,
                                                       reader_ms=30000, after="identity"))
        self.assertEqual([(row["reserve_ms"], row["return_ms"]) for row in self.plan["clocks"]],
                         [(1000, 0), (2000, 0), (1000, 500), (1000, 1000), (1995, 10)])

    def test_paired_tasks_share_six_exact_native_scripts_and_two_b1_sources(self):
        native = {row["key"]: row for row in self.plan["native"]}
        pairs = {row["key"]: row for row in self.plan["pairs"]}
        shared = {"review1_intact", "review1_wrong", "review2_intact", "review2_wrong",
                  "retry_passed_early", "page2_missing_stats"}
        self.assertEqual(set(native) & set(pairs), shared)
        for key in shared:
            self.assertEqual(native[key], pairs[key])
        for key, source in (("B1_complete", "complete"), ("B1_timeout", "page2_timeout")):
            self.assertEqual(pairs[key], dict(key=key, source=source, checkpoint="b1", change="intact"))
        for key in ("C02", "C03"):
            self.assertEqual(pairs[key], dict(key=key, source=key, checkpoint="none", change="intact"))
            self.assertEqual(set(self.sources[key]), {"request", "evidence"})
        control = deepcopy(self.sources["C02"])
        read = control["evidence"]["reads"][0]
        self.assertEqual((read["outcome"], read["total"], read["logs"], read["pages"]), ("ok", 0, [], [1]))
        read.update(outcome="denied", total=None, pages=[])
        self.assertEqual(control, self.sources["C03"])

    def test_separate_regression_uses_fresh_attempts_and_keeps_the_example_outside_the_task(self):
        bundle = regression.build()
        source = bundle["source"]
        self.assertEqual(set(source), {"request", "evidence"})
        self.assertNotIn(bundle["teaching"]["id"], json.dumps(source))
        first, retry = source["evidence"]["items"]
        self.assertEqual(source["request"]["attemptId"], first["id"])
        self.assertNotIn(first["id"], {101, 102})
        self.assertEqual(retry["retries"], [dict(id=first["id"], uuid=first["uuid"], status="FAILED")])
        self.assertEqual(retry["status"], "PASSED")
        denied, empty = source["evidence"]["reads"]
        self.assertEqual((denied["itemId"], denied["outcome"], denied["total"]), (first["id"], "denied", None))
        self.assertEqual((empty["itemId"], empty["outcome"], empty["total"]), (retry["id"], "ok", 0))

    def test_missing_assignment_or_deleted_route_blocks_replay_but_designed_404_is_admitted(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "public.json"

            def save(value):
                path.write_text(json.dumps(value, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")

            save(self.plan)
            self.assertEqual(fix02.verify(path), self.plan)
            for group in ("native", "direct", "pairs", "clocks"):
                for index in range(len(self.plan[group])):
                    rows = self.plan[group].copy()
                    rows.pop(index)
                    save(self.plan | {group: rows})
                    with self.assertRaises(ValueError):
                        fix02.verify(path)
            del self.sources["page2_missing"]["responses"][LAST]
            save(self.plan)
            with self.assertRaises(ValueError):
                fix02.verify(path)
            bundle = regression.build()
            save(bundle)
            self.assertEqual(regression.verify(path), bundle)
            del bundle["source"]
            save(bundle)
            with self.assertRaises(ValueError):
                regression.verify(path)


class TeachingInputScope(unittest.TestCase):
    def test_explicit_scope_matches_both_items_and_exposes_only_the_original_denied_read(self):
        from .source import OfflineSource

        bundle = regression.build()
        self.assertEqual(bundle["version"], "m2eval-regression-v2")
        source = bundle["source"]
        scope = dict(instance="rp-fiction", project="demo", environment="sim", launchId=85)
        self.assertEqual(source["evidence"]["scope"], scope)
        self.assertEqual({k: source["request"][k] for k in scope}, scope)
        self.assertEqual([item["launchId"] for item in source["evidence"]["items"]], [85, 85])
        reader = OfflineSource(source)
        self.assertEqual(reader.read("items", 831)["scope"], scope)
        self.assertEqual(reader.log_owners, {831})
        read = reader.read("logs", 831)
        self.assertEqual((read["scope"], read["outcome"]), (scope, "denied"))
        self.assertNotIn("total", read)

    def test_historical_unscoped_and_crossed_snapshots_do_not_match_the_requested_launch(self):
        from .source import OfflineSource

        bundle = regression.build()
        source = bundle["source"]
        del source["evidence"]["scope"]
        bundle["version"] = "m2eval-regression-v1"
        raw = (json.dumps(bundle, sort_keys=True, ensure_ascii=False) + "\n").encode()
        self.assertEqual(sha256(raw).hexdigest(), "07af437ee6dc15eded98ce21317949fc917eedfb53f92295212dced9f193fcb6")
        crossed = deepcopy(source)
        crossed["evidence"]["scope"] = dict(instance="rp-fiction", project="demo", environment="sim", launchId=61)
        for row in (source, crossed):
            reader = OfflineSource(row)
            self.assertEqual(reader.request["launchId"], 85)
            self.assertEqual(reader.read("items", 831)["scope"]["launchId"], 61)
            self.assertEqual(reader.log_owners, set())
