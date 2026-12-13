"""Trace controls share a single business invocation. No exporter dependency or network."""

from dataclasses import asdict
import json
from unittest import TestCase
from unittest.mock import patch

from rp_analyzer_agent.observation import measure_investigation, span

from .datasets.dev.m21.inputs import combined_cases
from .experiments.m21.public import inventory
from .experiments.m21.trace import deliver, projection
from .experiments.m21.trial import run_trial
from .test_m21_rp import replay


def walk(record):
    yield record
    for child in record.children:
        yield from walk(child)


def view(measured, result):
    return projection(measured, result, execution="0" * 32, example="1" * 12, arm="replay")


class TraceControls(TestCase):
    def test_untrusted_nested_fields_and_exception_text_do_not_escape(self):
        secret = "M21-PRIVATE-SENTINEL"
        with measure_investigation() as root:
            with self.assertRaises(RuntimeError):
                with span("choose_check", action={"value": secret}, operation=secret,
                          target=9812345, refs=[secret, {"id": secret}]):
                    raise RuntimeError(secret)
        row = next(iter(inventory().values()))
        result = run_trial(row, measured=False)["result"]
        trace = view(root, result)
        self.assertEqual(trace.children[0].fields, {"failed": True, "refs": []})
        rendered = json.dumps(asdict(trace))
        self.assertNotIn(secret, rendered)
        self.assertNotIn("9812345", rendered)
        self.assertEqual(deliver(None, result, mode="off", example="", arm="")["export"], "off")
        with patch("builtins.__import__", side_effect=ImportError(secret)):
            receipt = deliver(root, result, mode="local", example="1" * 12, arm="control")
        self.assertEqual(receipt["export"], "failed")
        self.assertNotIn(secret, json.dumps(receipt))

    def test_zero_and_unknown_are_distinct_and_offline_pages_are_not_http(self):
        for row in list(inventory().values())[:4]:
            trial = run_trial(row, measured=True)
            trace = view(trial["measured"], trial["result"])
            calls = [s for s in walk(trace) if s.name.startswith("Search logs")]
            self.assertEqual(len(calls), 1)
            fields = calls[0].fields
            self.assertFalse(any("transport" in s.fields for s in walk(trace)))
            if row["case_id"] == "C03":
                self.assertEqual(fields["outcome"], "denied")
                self.assertFalse({"total", "returned", "pages", "refs"} & fields.keys())
            else:
                self.assertEqual(fields["total"], row["evidence"]["reads"][0]["total"])
                self.assertEqual(fields["pages"], len(row["evidence"]["reads"][0]["pages"]))

    def test_real_boundaries_alias_the_same_owner_and_do_not_invent_a_page(self):
        for limit in (19, 17):
            with measure_investigation() as root:
                run, paths = replay(combined_cases()["complete"], limit)
            trace = view(root, run["investigation"])
            nodes = list(walk(trace))
            self.assertEqual(sum("transport" in s.fields for s in nodes), len(paths))
            for s in nodes:
                self.assertTrue(trace.start_ns <= s.start_ns <= s.end_ns <= trace.end_ns)
                self.assertTrue(all(s.start_ns <= stamp <= s.end_ns for stamp, _ in s.events))
            pages = [s.fields["page"] for s in nodes if s.name.startswith("Validate log page · Child B")]
            self.assertEqual(pages, [1, 2] if limit == 19 else [1])
            verify, = [s for s in nodes if s.name == "Verify final citations"]
            decisions = {d["claim"]: d for _, d in verify.events}
            if limit == 19:
                self.assertEqual(decisions["status_mismatch"]["refs"],
                                 ["Original", "Child B", "Child B query", "Child B assertion"])
            else:
                self.assertNotIn("status_mismatch", decisions)
                self.assertTrue(any(s.name.startswith("Stop before request") for s in nodes))

    def test_revoked_owner_withholds_earlier_trace(self):
        with measure_investigation() as root:
            run, _ = replay(combined_cases()["denied_stale"])
        with self.assertRaises(ValueError):
            view(root, run["investigation"])
