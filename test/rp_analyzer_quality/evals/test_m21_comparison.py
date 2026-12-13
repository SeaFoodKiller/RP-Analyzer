"""Public comparison tests only. No dispatch, credentials, model or collector."""

from copy import deepcopy
import json
from unittest import TestCase
from unittest.mock import patch

from .experiments.m21 import public
from .experiments.m21.comparison import output


class ComparisonControls(TestCase):
    def test_required_key_and_corrupt_public_evidence_block_before_export(self):
        rows = public.build()
        with patch.object(public, "build", return_value=rows[1:]):
            self.assertEqual(len(public.inventory()), 7)  # C01 is outside this comparison.
        partial = deepcopy(rows)
        partial[4]["evidence"]["reads"][0]["pages"] = [1]
        for altered in (rows[:2] + rows[3:], partial):
            with patch.object(public, "build", return_value=altered), self.assertRaises(ValueError):
                public.inventory()

    def test_same_denied_stop_distinguishes_failed_delivery_and_hides_stale_counts(self):
        secret = "M21-PRIVATE-SENTINEL"
        result = dict(report=dict(stopReason="denied", facts=["attempt_failed", secret], nextCheck=secret),
                      steps=[dict(operation="logs", outcome="denied", coverage=dict(total=0, returned=0))])
        telemetry = dict(execution="1" * 32, export="off")
        for reply, delivered in (({"error": secret}, "reader error"), ({"outcome": "denied"}, "denied")):
            summary = output(dict(returns=[reply], result=result), telemetry)
            self.assertEqual(summary["delivery"], [delivered])
            self.assertFalse(summary["reports_empty"])
            self.assertEqual(summary["stop"], "denied")
            self.assertFalse({"total", "returned"} & summary.keys())
            self.assertNotIn(secret, json.dumps(summary))
