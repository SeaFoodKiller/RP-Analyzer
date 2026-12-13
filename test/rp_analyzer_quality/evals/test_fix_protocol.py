"""Exercise the new authority only against temporary public commitments."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import protected, protected_contract as contract
from .readiness import DataError
from .test_protected import PINS, public_controls


class SingleReassessment(unittest.TestCase):
    def test_independent_ruling_and_protocol_cannot_be_substituted(self):
        pins = contract.contract_pins(PINS["candidate"], PINS["wheel"], "P.2-R1")
        self.assertEqual(pins["contract"], contract.FIX_T0)
        with patch.object(contract, "FIX_T0", "0" * 64), self.assertRaises(DataError):
            contract.contract_pins(PINS["candidate"], PINS["wheel"], "P.2-R1")
        plan, raw, refs = public_controls()
        with self.assertRaises(DataError):
            contract.qualify_material(plan | contract.P2, raw, refs, PINS, [], "P.2-R1")
        rows, _ = contract.qualify_material(plan | contract.P2_R1, raw, refs, PINS, [], "P.2-R1")
        self.assertEqual(len(rows), 4)

    def test_both_predecessors_stay_consumed_and_no_new_group_can_enter(self):
        with TemporaryDirectory() as temporary:
            parent = Path(temporary).resolve()
            roots = {protocol: parent / protocol for protocol in contract.PROTOCOLS}
            fresh = roots["P.2-R1"]
            release = {
                "decision": "owner-approved", "custodian_uid": os.geteuid(),
                "admission": "original-digests-and-independence-verified",
                "review": "public-and-cross-split-controls-passed", "pins": PINS,
                "public_run": "a" * 32, "inputs_sha256": "b" * 64, "references_sha256": "c" * 64,
            }
            for number, (protocol, folder) in enumerate(roots.items()):
                folder.mkdir(mode=0o700)
                digest = str(number) * 64
                issued = release | contract.PROTOCOLS[protocol] | {"plan_sha256": digest}
                receipt = folder / "owner-release.json"
                receipt.write_text(json.dumps(issued))
                receipt.chmod(0o600)
                if folder != fresh:
                    marker = folder / "consumed"
                    marker.write_text(digest)
                    marker.chmod(0o600)
            with patch.object(protected, "custody_root", side_effect=roots.__getitem__):
                for protocol in ("P.1", "P.2"):
                    marker = roots[protocol] / "consumed"
                    digest = marker.read_bytes()
                    marker.write_text("0" * 63)
                    with self.assertRaises(protected.PendingAuthorization):
                        protected.owner_release(fresh, "P.2-R1")
                    marker.write_bytes(digest)
                scoped = protected.owner_release(fresh, "P.2-R1")
                receipt = fresh / "owner-release.json"
                receipt.write_text(json.dumps(scoped | {"inputs_sha256": "e" * 64}))
                with self.assertRaises(protected.PendingAuthorization):
                    protected.owner_release(fresh, "P.2-R1")
                receipt.write_text(json.dumps(scoped))
                protected.reserve_once(fresh, scoped)
                with self.assertRaises(protected.PendingAuthorization):
                    protected.reserve_once(fresh, scoped)
