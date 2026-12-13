"""Replay schedule controls for ordinary siblings and the separate reference permission."""

from unittest import TestCase

from rp_analyzer_agent.investigation import investigate

from .datasets.dev.m20.inputs import r4_cases
from .source import OfflineSource


class ReplayControls(TestCase):
    def test_actual_reply_precedes_the_decision_and_only_method_authority_applies(self):
        for row in r4_cases():
            source = OfflineSource(row)
            replies = []
            original = source.read

            def observe(operation, item_id):
                result = original(operation, item_id)
                replies.append((operation, item_id, result["outcome"]))
                return result

            source.read = observe
            result = investigate(source.request, evidence_source=source, limits=source.limits)
            denied = row["case_id"] == "R4c"
            self.assertEqual(replies, [("items", 101, "ok"), ("logs", 111, "ok"),
                                       ("logs", 112, "denied" if denied else "ok")])
            self.assertEqual("status_mismatch" in result["report"]["facts"], not denied)
            self.assertNotIn("logs_empty", result["report"]["facts"])
            self.assertIn("other_case", result["report"]["facts"])
            with self.assertRaises(PermissionError):
                source.read("reference", 101)

    def test_sibling_permission_cannot_reuse_an_owner_or_read_an_unassigned_target(self):
        for owner in (111, 102, 103, 999, True):
            source = OfflineSource(r4_cases()[0])
            source.read("items", 101)
            source.read("logs", 111)
            with self.assertRaises(PermissionError):
                source.read("logs", owner)

    def test_reader_string_does_not_convert_a_replay_into_an_online_investigation(self):
        source = OfflineSource(r4_cases()[0])
        result = investigate(source.request | {"authority": "rp-reader"},
                             evidence_source=source, limits=source.limits)
        self.assertEqual(source.calls, [])
        self.assertEqual(result["report"]["stopReason"], "invalid_scope")
