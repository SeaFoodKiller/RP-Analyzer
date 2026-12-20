"""Offline producer regression on the real development receipts. No protected inputs."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

from build import operation_signature
from replay import compare, render, verify

DEV_SHA = "b2f5450b43f9a738e9ff97c212bbc062c54d4bdef14f6cfeda8d5721c325ede5"


class DevelopmentReplay(unittest.TestCase):
    root: Path

    def receipt(self, slot: str) -> dict:
        return json.loads((self.root / "events" / f"dev-{slot}.json").read_bytes())

    def test_rebuild_all_pairs_and_reject_a_copy_as_cold_run(self):
        records = verify(self.root, DEV_SHA, None)
        self.assertEqual(13, len(records))  # twelve events plus the separate twin
        with self.assertRaisesRegex(RuntimeError, "execution reused"):
            compare(records, records)

    def test_report_total_survives_deleting_test_quote(self):
        receipt = self.receipt("J02-01")
        pair = render(receipt, {})
        self.assertEqual(
            ("900", "800", "HKD"),
            tuple(receipt["assertion"][key] for key in ("expected", "actual", "unit")),
        )
        self.assertIn("test used quote V2", str(pair["rich"]))
        self.assertNotIn("V2", str(pair["limited"]))
        self.assertNotIn("V1", str(pair))
        self.assertEqual(pair["rich"]["fragments"][-1], pair["limited"]["fragments"][-1])
        self.assertIn("VA total 800 HKD", str(pair["limited"]))

    def test_report_must_match_the_assertion_revision(self):
        receipt = self.receipt("J02-02")
        render(receipt, {})
        receipt["snapshots"]["17"]["reports"][2]["revision"] = 2
        with self.assertRaises(ValueError):
            render(receipt, {})

    def test_only_close_and_receiver_decisions_are_removed(self):
        for slot, status in (("01", "EXPIRED"), ("02", "ACCEPTED"), ("03", "REJECTED")):
            pair = render(self.receipt("J03-" + slot), {})
            self.assertIn(status, str(pair["rich"]))
            self.assertNotIn(status, str(pair["limited"]))
            self.assertIn("PENDING", str(pair["limited"]))

    def test_waiting_does_not_require_visible_blockers(self):
        receipt = self.receipt("J19-01")
        pair = render(receipt, {})
        self.assertIn("TIME, FO:SCHEDULED", str(pair["rich"]))
        self.assertIn("FO:CHECKING_FAILED", str(pair["rich"]))
        self.assertNotIn("Blockers", str(pair["limited"]))
        self.assertIn("WAITING", str(pair["limited"]))
        receipt["snapshots"]["7"]["at"] = "09:00:00"
        with self.assertRaisesRegex(RuntimeError, "rejected exercise changed"):
            render(receipt, {})

    def test_cash_direction_and_stock_are_distinct_from_receipt(self):
        first = self.receipt("J12-01")
        pair = render(first, {})
        self.assertIn("16.50 HKD from B to A", str(pair["limited"]))
        self.assertIn("Stock leg 9:1 to A is SETTLED", str(pair["limited"]))
        self.assertNotIn("cash leg for 9:1 reads SETTLED", str(pair["limited"]))
        self.assertEqual("2665", first["assertion"]["actual"])
        other = self.receipt("J12-02")["snapshots"]["27"]["deliveries"]["9:1"]
        self.assertEqual("-16.50", other["fraction_net"])
        self.assertEqual("A", other["legs"]["fraction"]["payer"])
        self.assertEqual("DELAY", other["legs"]["fraction"]["status"])

    def test_renaming_and_rewriting_a_run_does_not_create_a_new_event(self):
        receipt = self.receipt("J19-03")
        original = operation_signature(receipt)
        receipt["run_ref"] = "other"
        receipt["parameters"].update(style="table", noise=0)
        self.assertEqual(original, operation_signature(receipt))
        self.assertNotEqual(original, operation_signature(self.receipt("J19-02")))

    def test_repeated_acknowledgement_in_place_of_later_observation_is_rejected(self):
        receipt = self.receipt("J03-02")
        receipt["history"][8] = receipt["history"][7]
        with self.assertRaisesRegex(RuntimeError, "command mismatch"):
            render(receipt, {})


if __name__ == "__main__":
    DevelopmentReplay.root = Path(sys.argv.pop(1))
    unittest.main()
