"""Exercise P.1 with existing public, hand-built observations only. Never run a blind trial."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import m1, protected, runner
from .datasets.dev.make_m1 import build
from .graders.examples import SCOPE, denied_example, mechanism_example
from .graders.test_r1 import BROAD, missing_actual
from .ledger import planned_keys
from .protected_contract import (
    SCOPE as TERMS, contract_pins, evidence_pattern, grade_protected, qualify_material,
)
from .protected import custody_root
from .readiness import DataError
from .rubrics.public import PUBLIC

PINS = {"candidate": "1" * 40, "wheel": "2" * 64, "lock": "3" * 64,
        "grader": "4" * 64, "contract": "5" * 64, "public_inputs": "6" * 64}


def public_controls() -> tuple[dict, bytes, bytes]:
    """Re-use small published examples. This is neither a holdout nor a release."""
    observed, illustrated = mechanism_example()
    unavailable, _ = mechanism_example()
    unavailable["evidence"]["trace"] = {"outcome": "unavailable", "rows": []}
    empty, _ = denied_example()
    empty["evidence"]["reads"][0].update(outcome="ok", pages=[1], total=0)
    denied, _ = denied_example()
    rows = [empty, denied, observed, unavailable]
    refs = []
    for row, name in zip(rows, ["C02", "C03", "K02", "K01"], strict=True):
        row["case_id"] = f"public-example-{name}"
        row["evidence"]["scope"] = SCOPE.copy()
        rubric = PUBLIC[name] | {"input_sha256": sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()}
        if name in ("K01", "K02"):
            rubric.update(delta="+1.00", independent_total="4.00")
        if name == "K02":
            rubric["proof"] = illustrated["claims"][-1]["values"]
        refs.append({"case_id": row["case_id"], "rubric": rubric})
    raw, answers = json.dumps(rows).encode(), json.dumps(refs).encode()
    ids = [row["case_id"] for row in rows]
    return TERMS | {"case_ids": ids, "keys": planned_keys(ids), "pins": PINS.copy(),
                    "inputs_sha256": sha256(raw).hexdigest(),
                    "references_sha256": sha256(answers).hexdigest()}, raw, answers


class IndependentAdmission(unittest.TestCase):
    def setUp(self):
        self.plan, self.raw, self.answers = public_controls()
        self.comparison = build()

    def qualify(self):
        return qualify_material(self.plan, self.raw, self.answers, PINS, self.comparison)

    def test_four_strata_eight_keys(self):
        rows, answers = self.qualify()
        self.assertEqual(len(planned_keys(list(answers))), 8)
        self.assertEqual(len(rows), 4)

    def test_historical_plan_cannot_authorize_execution(self):
        self.plan["suite"] = "historical"
        with self.assertRaises(DataError):
            self.qualify()

    def test_digest_version_and_candidate_drift(self):
        for field in PINS:
            with self.subTest(field=field):
                self.plan["pins"] = PINS | {field: "unapproved"}
                with self.assertRaises(DataError):
                    self.qualify()
        self.plan["pins"] = PINS
        for field in ("inputs_sha256", "references_sha256", "version"):
            with self.subTest(field=field), patch.dict(self.plan, {field: "changed"}):
                with self.assertRaises(DataError):
                    self.qualify()

    def test_noninteger_missing_and_repeated_keys_do_not_qualify(self):
        keys = self.plan["keys"]
        for changed in (keys[:-1], keys[:1] + keys[:7], [(*keys[0][:2], True)] + keys[1:]):
            with patch.dict(self.plan, keys=changed), self.assertRaises(DataError):
                self.qualify()

    def test_rehashed_missing_stratum_is_blocked(self):
        answers = json.loads(self.answers)
        answers[0]["rubric"]["solvable"] = False
        self.answers = json.dumps(answers).encode()
        self.plan["references_sha256"] = sha256(self.answers).hexdigest()
        with self.assertRaises(DataError):
            self.qualify()

    def test_renamed_public_clone_is_detected_even_with_new_labels(self):
        source = json.loads(self.raw)[0]
        renamed = source | {"case_id": "alias"}
        renamed["request"] = source["request"] | {"project": "alias"}
        self.assertEqual(evidence_pattern(source), evidence_pattern(renamed))
        self.comparison.append(renamed)
        with self.assertRaisesRegex(DataError, "duplicate evidence pattern"):
            self.qualify()

    def test_drift_in_closure_freeze_blocks_pinning(self):
        with patch("test.rp_analyzer_quality.evals.protected_contract.digest", return_value="changed"):
            with self.assertRaises(DataError):
                contract_pins(PINS["candidate"], PINS["wheel"])


class CustodyBoundary(unittest.TestCase):
    def setUp(self):
        area = TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.root = Path(area.name).resolve()
        self.enterContext(patch.object(protected, "custody_root", return_value=self.root))
        self.files = protected.Files(*(self.root / name for name in
                                       ("plan", "rows", "answers", "canary", "output")))
        self.args = argparse.Namespace(action="evaluate", split="protected", **vars(self.files))
        self.release = TERMS | {
            "decision": "owner-approved", "custodian_uid": os.geteuid(),
            "admission": "original-digests-and-independence-verified",
            "review": "public-and-cross-split-controls-passed",
            "public_run": "a" * 32, "plan_sha256": "b" * 64,
            "inputs_sha256": "c" * 64, "references_sha256": "d" * 64,
            "pins": PINS,
        }

    def publish_fixture(self):
        release = self.root / "owner-release.json"
        release.write_text(json.dumps(self.release))
        release.chmod(0o600)
        self.files.canary.write_bytes(b"M1 public isolation marker")
        self.files.canary.chmod(0o600)

    def test_no_approval_reads_no_material_and_never_starts(self):
        with (patch.object(protected, "guarded_file") as read,
              patch.object(runner, "controls_before_observation") as start):
            result = m1.run(self.args)
            read.assert_not_called()
            start.assert_not_called()
        self.assertEqual(result, {"status": "PENDING_AUTHORIZATION", "blocked": 8, "scored": 0})

    def test_release_cannot_self_expand_or_change_recipient(self):
        for field, value in (("custodian_uid", -1), ("executions", 2), ("models", 1),
                             ("decision", "unapproved"), ("population", "new-group")):
            with patch.dict(self.release, {field: value}), self.subTest(field=field):
                self.publish_fixture()
                self.assertEqual(m1.run(self.args)["status"], "PENDING_AUTHORIZATION")

    def test_changed_candidate_blocks_before_private_admission(self):
        self.publish_fixture()
        with (patch.object(runner, "controls_before_observation"),
              patch.object(runner, "candidate_revision", return_value="0" * 40),
              patch.object(protected, "read_admitted_files") as read):
            self.assertEqual(m1.run(self.args)["status"], "DATA_BLOCKED")
            read.assert_not_called()

    def test_no_secondary_budget_via_new_root_or_worktree(self):
        fixed = custody_root()
        with patch.dict(os.environ, {"HOME": "/public/ignored"}):
            self.assertEqual(custody_root(), fixed)
        self.publish_fixture()
        result = []

        def reserve():
            try:
                protected.reserve_once(self.root, self.release)
                return True
            except protected.PendingAuthorization:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            result.extend(pool.map(lambda _: reserve(), range(2)))
        self.assertEqual(sorted(result), [False, True])
        self.args.output = self.root / "another"
        self.assertEqual(m1.run(self.args)["status"], "PENDING_AUTHORIZATION")

    def test_guarded_output_must_be_fresh_and_beside_marker(self):
        self.publish_fixture()
        for path in (self.root.parent / "unused", self.files.canary):
            self.args.output = path
            self.assertEqual(m1.run(self.args)["status"], "ISOLATION_BLOCKED")
        self.args.output = self.files.output
        self.files.output.mkdir()
        self.assertEqual(m1.run(self.args)["status"], "ISOLATION_BLOCKED")

    def test_probe_failure_never_echoes_a_locator(self):
        with patch.object(protected, "preflight", side_effect=ValueError("simulated-private-text")):
            with self.assertRaises(protected.IsolationBlocked):
                protected.probe_isolation(Path(), Path())
        with patch.object(protected, "evaluate", side_effect=protected.IsolationBlocked("sensitive")):
            result = m1.run(self.args)
        self.assertEqual(result, {"status": "ISOLATION_BLOCKED", "blocked": 8, "scored": 0})

    def test_no_material_before_independent_probe(self):
        self.publish_fixture()
        with (patch.object(runner, "controls_before_observation"),
              patch.object(runner, "candidate_revision", return_value=PINS["candidate"]),
              patch.object(protected, "contract_pins", return_value=PINS),
              patch.object(protected, "verify_public_success", return_value=build()),
              patch.object(protected, "prepare_candidate", return_value=(Path(), PINS["wheel"])),
              patch.object(protected, "preflight", side_effect=ValueError("denial not proven")),
              patch.object(protected, "read_admitted_files") as read,
              patch.object(protected, "reserve_once") as reserve):
            self.assertEqual(m1.run(self.args)["status"], "ISOLATION_BLOCKED")
            read.assert_not_called()
            reserve.assert_not_called()

    def test_release_swapped_before_start_consumes_no_key(self):
        self.publish_fixture()
        release = protected.owner_release(self.root)
        self.release["public_run"] = "f" * 32
        self.publish_fixture()
        with self.assertRaises(protected.PendingAuthorization):
            protected.reserve_once(self.root, release)
        self.assertFalse((self.root / "consumed").exists())

    def test_private_summary_projection_and_one_shot_before_dispatch(self):
        self.publish_fixture()
        public_result = {"status": "FAILED", "cases": 4, "trials": {"planned": 8}}
        hidden = {"plan": "simulated", "inputs": "simulated", "references": "simulated"}

        def dispatch(*args):
            self.assertTrue((self.root / "consumed").exists())
            return public_result | hidden

        with (patch.object(runner, "controls_before_observation"),
              patch.object(runner, "candidate_revision", return_value=PINS["candidate"]),
              patch.object(runner, "environment", return_value={}),
              patch.object(protected, "contract_pins", return_value=PINS),
              patch.object(protected, "verify_public_success", return_value=build()),
              patch.object(protected, "prepare_candidate", return_value=(Path(), PINS["wheel"])),
              patch.object(protected, "preflight"),
              patch.object(protected, "read_admitted_files", return_value=([], {})),
              patch.object(runner, "_run_assigned", side_effect=dispatch) as mocked):
            self.assertEqual(m1.run(self.args), public_result)
            self.assertEqual(m1.run(self.args)["status"], "PENDING_AUTHORIZATION")
            mocked.assert_called_once()

    def test_wrong_plan_digest_does_not_read_source_or_answers(self):
        self.publish_fixture()
        self.files.plan.write_text("{}")
        self.files.plan.chmod(0o600)
        with self.assertRaisesRegex(DataError, "unapproved plan"):
            protected.read_admitted_files(self.files, self.root, self.release, [])


class OneWayEvidence(unittest.TestCase):
    def test_only_observed_omission_can_narrow_one_gap(self):
        row, result = missing_actual()
        self.assertTrue(grade_protected(row, result, rubric=BROAD)["report"])
        for gaps in (["invalid_assertion", "missing_actual"], ["invalid_assertion", "invalid_assertion"]):
            self.assertFalse(grade_protected(row, result, rubric=BROAD | {"gaps": gaps})["report"])

    def test_wrong_null_missing_record_and_wrong_source(self):
        for field in ("null", "source", "absent"):
            row, result = missing_actual()
            raw = row["evidence"]["reads"][0]["logs"][0]["assertion"]
            evidence = result["evidence"][3]["assertion"]
            if field == "absent":
                result["evidence"].pop()
                result["steps"][1]["refs"].remove("log:3")
            elif field == "null":
                raw["actual"] = evidence["actual"] = None
            else:
                raw["source"] = evidence["source"] = "unrelated"
            with self.subTest(field=field):
                self.assertFalse(grade_protected(row, result, rubric=BROAD)["report"])

    def test_reversal_extra_gap_and_wrong_stop(self):
        for change in ({"limitations": ["invalid_assertion"]},
                       {"limitations": ["missing_actual", "denied"]}, {"stopReason": "complete"}):
            row, result = missing_actual()
            result["report"].update(change)
            self.assertFalse(grade_protected(row, result, rubric=PUBLIC["K08"])["report"])

    def test_false_confirmation_with_correct_code_still_fails(self):
        row, result = mechanism_example()
        result["claims"][-1]["values"]["side"] = "system"
        grade = grade_protected(row, result, rubric=PUBLIC["K02"])
        self.assertTrue(grade["unsupported"])
        self.assertFalse(grade["report"])
