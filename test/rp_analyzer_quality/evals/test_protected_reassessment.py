"""P.2 public controls. All material, authorizations and reservations are synthetic."""

from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import protected, protected_contract as contract
from .readiness import DataError
from .rubrics.public import disputed_reference
from .test_protected import PINS, public_controls


def qualify_copy(edit, index: int = 2) -> tuple:
    """Update all commitments so the evidence check alone must detect an impossible expectation."""
    plan, raw, answers = public_controls()
    rows, rubrics = json.loads(raw), json.loads(answers)
    row, rubric = rows[index], rubrics[index]["rubric"]
    edit(row, rubric)
    rubric["input_sha256"] = sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
    raw, answers = json.dumps(rows).encode(), json.dumps(rubrics).encode()
    plan.update(contract.P2, inputs_sha256=sha256(raw).hexdigest(),
                references_sha256=sha256(answers).hexdigest())
    return contract.qualify_material(plan, raw, answers, PINS, [], "P.2")


class ReassessmentAdmission(unittest.TestCase):
    def test_rehashed_unsupportable_agreement_or_cause_is_rejected(self):
        for origin, change in [
            ("reference", {"attemptId": 2}), ("reference", {"source": "assertion"}),
            ("reference", {"validUntil": "2025-01-01T00:00:00Z"}),
            ("trace", {"currency": "CAD"}), ("trace", {"version": ""}),
            ("trace", {"source": "catalog"}), ("trace", {"snapshot": "other"}),
            ("trace", {"unit": "1.00"}), ("trace", {"time": "2027-01-01T00:00:00Z"}),
        ]:
            with self.subTest(origin=origin, change=change), self.assertRaises(DataError):
                qualify_copy(lambda row, _: row["evidence"][origin]["rows"][0].update(change))

    def test_independent_source_and_implicit_binding_qualify(self):
        def alternate(row, _):
            del row["request"]["assertionId"]
            row["evidence"]["reads"][0]["logs"][0]["assertion"]["source"] = "qa-event-feed"

        self.assertEqual(len(qualify_copy(alternate)[0]), 4)

    def test_unavailable_reference_still_permits_the_observed_difference(self):
        def unavailable(row, answer):
            row["evidence"]["reference"] = {"outcome": "unavailable", "rows": []}
            answer.update(disputed_reference("unavailable"), stop="unavailable")
            del answer["independent_total"]

        self.assertEqual(len(qualify_copy(unavailable, 3)[0]), 4)

    def test_p1_plan_and_modified_t0_cannot_authorize_p2(self):
        plan, raw, answers = public_controls()
        with self.assertRaises(DataError):
            contract.qualify_material(plan, raw, answers, PINS, [], "P.2")
        pins = contract.contract_pins(PINS["candidate"], PINS["wheel"], "P.2")
        self.assertEqual(pins["contract"], contract.P2_T0)
        with patch.object(contract, "P2_T0", "0" * 64), self.assertRaises(DataError):
            contract.contract_pins(PINS["candidate"], PINS["wheel"], "P.2")


class ReassessmentAuthority(unittest.TestCase):
    def test_new_protocol_requires_the_consumed_original_and_unchanged_material(self):
        with TemporaryDirectory() as area:
            previous, current = (Path(area).resolve() / part for part in ("old", "new"))
            for folder in (previous, current):
                folder.mkdir(mode=0o700)
            release = contract.P2 | {
                "decision": "owner-approved", "custodian_uid": os.geteuid(),
                "admission": "original-digests-and-independence-verified",
                "review": "public-and-cross-split-controls-passed",
                "public_run": "a" * 32, "plan_sha256": "b" * 64,
                "inputs_sha256": "c" * 64, "references_sha256": "d" * 64, "pins": PINS,
            }
            original = release | contract.SCOPE | {"plan_sha256": "e" * 64}
            for folder, decision in ((previous, original), (current, release)):
                receipt = folder / "owner-release.json"
                receipt.write_text(json.dumps(decision))
                receipt.chmod(0o600)
            marker = previous / "consumed"
            marker.write_text(original["plan_sha256"])
            marker.chmod(0o600)
            with patch.object(protected, "custody_root", return_value=previous):
                with self.assertRaises(protected.PendingAuthorization):
                    protected.owner_release(current)
                receipt.write_text(json.dumps(release | {"references_sha256": "f" * 64}))
                with self.assertRaises(protected.PendingAuthorization):
                    protected.owner_release(current, "P.2")
                receipt.write_text(json.dumps(release))
                protected.reserve_once(current, release)
                with self.assertRaises(protected.PendingAuthorization):
                    protected.reserve_once(current, release)
                self.assertEqual(marker.read_text(), original["plan_sha256"])

    def test_isolation_probes_both_materials_before_any_dispatch(self):
        with patch.object(protected, "preflight", side_effect=[None, None, None, ValueError()]) as probe:
            with self.assertRaises(protected.IsolationBlocked):
                protected.probe_isolation(Path(), Path("marker"), Path("inputs"), Path("answers"))
            self.assertEqual([call.args[1].name for call in probe.call_args_list],
                             ["marker", "m1.py", "inputs", "answers"])
