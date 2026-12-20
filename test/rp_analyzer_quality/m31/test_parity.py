"""C05 controls. A matching context alone cannot attest to the disclosed evidence."""

from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch

from . import parity


class ReplayChecks(unittest.TestCase):
    def setUp(self):
        self.locator = dict(launch_id=1, failed_item_id=2)
        fact = dict(kind="actual", summary="800 HKD", evidence_refs=["item:2:page:1:log:5:cp:0-7"])
        observation = dict(context_digest="original", facts=[fact])
        self.replay = dict(business=observation, cutoff="2026-12-01T09:00:00Z", facts=[fact])
        self.saved = {"jobs.json": [], "contexts.json": []}
        for revision, name in enumerate(("J02.json", "restored.json"), 1):
            key = dict(job="case", revision=revision)
            self.saved["jobs.json"].append(dict(**key, state="committed", generation=revision))
            self.saved["contexts.json"].append(dict(**key, observations=deepcopy(observation)))
            self.saved[name] = dict(**self.locator, investigation_id="case", report_id=f"report{revision}",
                                    revision=revision, project="clearing", cutoff=self.replay["cutoff"],
                                    outcome="COMPLETE", facts=[deepcopy(fact)])

    def compare(self):
        with patch.object(parity, "read", side_effect=lambda path: self.saved[path.name]):
            return parity.check_publications(Path("."), "J02", self.locator, self.replay)

    def test_same_digest_and_amount_cannot_hide_a_moved_span(self):
        self.assertEqual(2, self.compare())
        self.saved["restored.json"]["facts"][0]["evidence_refs"] = ["item:2:page:1:log:5:cp:1-8"]
        with self.assertRaisesRegex(ValueError, "published facts or spans"):
            self.compare()

    def test_same_facts_cannot_hide_a_changed_context_on_resume(self):
        self.saved["contexts.json"][1]["observations"]["context_digest"] = "changed"
        with self.assertRaisesRegex(ValueError, "visible context"):
            self.compare()

    def test_repeated_first_publication_is_not_recovery(self):
        self.saved["restored.json"]["report_id"] = self.saved["J02.json"]["report_id"]
        with self.assertRaisesRegex(ValueError, "duplicate report"):
            self.compare()
