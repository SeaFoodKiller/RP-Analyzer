"""Offline production counterchecks on public development receipts."""
from __future__ import annotations

import sys
import unittest
from copy import deepcopy
from pathlib import Path

from build import paired_inputs
from replay import business_keys, compare_events, read, replay_log, verify_split
from recipes import DEV


class InputChecks(unittest.TestCase):
    def setUp(self) -> None:
        self.transfer = read(ROOT / "receipts/J03.json")
        self.batch = read(ROOT / "receipts/J19.json")

    def test_control_agrees_and_both_deliberate_mismatches_survive(self) -> None:
        self.assertEqual(len(verify_split(ROOT, DEV)), 4)

    def test_only_the_close_observation_disappears(self) -> None:
        pair = paired_inputs(self.transfer)
        self.assertEqual(pair["rich"]["fragments"][:-1], pair["limited"]["fragments"])
        text = str(pair["limited"])
        self.assertIn("G2 — receiver C returned ACCEPTED", text)
        self.assertIn("09:00 G1 check failed", text)
        self.assertNotIn("EXPIRED", text)

    def test_same_second_poll_survives_without_blocker_list(self) -> None:
        text = str(paired_inputs(self.batch)["limited"])
        self.assertIn("FO check #2 returned CHECKING_FAILED", text)
        self.assertIn("IF check #3 returned WAITING", text)
        self.assertNotIn("FO:CHECKING_FAILED", text)

    def test_cannot_erase_two_groups(self) -> None:
        self.batch["removed_refs"].append("s2")
        with self.assertRaisesRegex(ValueError, "one deletion"):
            paired_inputs(self.batch)

    def test_cannot_relabel_receiver(self) -> None:
        self.transfer["fragments"][3]["text"] = "GIVE_RECEIPT for G1 accepted"
        with self.assertRaisesRegex(ValueError, "source map"):
            replay_log(self.transfer, False)

    def test_rejected_check_cannot_change_the_book(self) -> None:
        self.batch["snapshots"]["7"]["revision"] = 42
        with self.assertRaisesRegex(ValueError, "changed the book"):
            replay_log(self.batch, False)

    def test_renaming_a_run_does_not_create_an_independent_event(self) -> None:
        duplicate = deepcopy(self.transfer)
        duplicate.update(run_ref="another", event="alias")
        self.assertEqual(business_keys(self.transfer), business_keys(duplicate))
        with self.assertRaisesRegex(ValueError, "business overlap"):
            compare_events([duplicate], [self.transfer])


if __name__ == "__main__":
    ROOT = Path(sys.argv.pop(1))
    unittest.main()
