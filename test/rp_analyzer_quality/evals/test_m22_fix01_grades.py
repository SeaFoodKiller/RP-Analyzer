"""Offline controls for FIX-01 scoring. The expected findings never come from the worker."""

from copy import deepcopy
import json
from unittest import TestCase

from .datasets.dev.m22 import fix01, inputs
from .m22.fix01_admission import admit_fix
from .m22.fix01_audit import verify_suite
from .m22.fix01_grades import MEMBER, check_reservation, verify_findings, verify_release
from .test_m21_rp import replay


class Fix01GraderControls(TestCase):
    def test_missing_time_boundary_or_restart_blocks_the_inventory(self):
        original, bundle = inputs.inventory(), fix01.inventory()

        def admit(value):
            return admit_fix((json.dumps(value, sort_keys=True) + "\n").encode(), original)

        admit(bundle)
        for group, key in (("sources", "end"), ("restarts", "stats_mid"), ("parents", "parent_null"),
                           ("legacy", "object"), ("clocks", "wait_30")):
            changed = deepcopy(bundle)
            del changed[group][key]
            with self.subTest(group=group), self.assertRaises(ValueError):
                admit(changed)

    def test_restoring_stale_complete_findings_is_rejected(self):
        case = fix01.inventory()["sources"]["complete"]
        state = replay(case)[0]["investigation"]
        verify_findings(state, case, "intact")
        for key in ("stats", "early", "after", "uuid", "stats_sibling", "parent_object"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify_findings(state, case, key)

    def test_crossed_subject_or_citation_invalidates_a_correct_summary(self):
        case = fix01.inventory()["sources"]["end"]
        complete = replay(case)[0]["investigation"]
        verify_findings(complete, case, "end")
        for edit in (
            lambda s: s["evidence"][0].update(uuid="other"),
            lambda s: s["claims"][1]["support"].remove("item:79"),
            lambda s: s["decisions"][1].update(checked=["logs:75"]),
            lambda s: s["evidence"][-1].update(eventTime="2026-01-02T14:05:44+00:00"),
            lambda s: s["steps"][2]["refs"].remove("log:910"),
        ):
            copy = deepcopy(complete)
            edit(copy)
            with self.subTest(line=edit.__code__.co_firstlineno), self.assertRaises(ValueError):
                verify_findings(copy, case, "end")

    def test_limited_report_must_keep_the_original_and_disclose_the_gap(self):
        case = fix01.inventory()["sources"]["before"]
        limited = replay(case)[0]["investigation"]
        verify_findings(limited, case, "before")
        for edit in (
            lambda s: s["report"]["facts"].clear(),
            lambda s: s["report"]["limitations"].clear(),
            lambda s: s["report"].update(nextCheck=None),
            lambda s: s["report"].update(limitations=["invalid"]),
            lambda s: s["report"].update(stopReason="evidence_gap", nextCheck="Reuse the old result."),
            lambda s: s["report"].update(stopReason="complete"),
            lambda s: s["decisions"].append(dict(claimId="status_mismatch", published=True)),
            lambda s: s["evidence"].append(dict(id="log:910")),
            lambda s: s["steps"][-2]["coverage"].update(total=0),
        ):
            copy = deepcopy(limited)
            edit(copy)
            with self.subTest(line=edit.__code__.co_firstlineno), self.assertRaises(ValueError):
                verify_findings(copy, case, "before")

    def test_nested_step_requires_specific_advice_and_sibling_assertion_survives(self):
        case = fix01.inventory()["sources"]["distinct"]
        state = replay(case)[0]["investigation"]
        state["report"].update(stopReason="evidence_gap", limitations=["invalid_child"],
                               nextCheck="Verify the nested step against the selected attempt before using its logs.")
        verify_release(state, "stats_sibling")
        for edit in (
            lambda s: s["report"].update(limitations=["unsupported_claim"]),
            lambda s: s["report"].update(nextCheck="Resolve the recorded evidence gap before retrying."),
            lambda s: s["report"].update(facts=["attempt_failed"]),
            lambda s: s["decisions"][1].update(checked=["item:62", "item:79", "logs:79", "log:910"]),
        ):
            copy = deepcopy(state)
            edit(copy)
            with self.subTest(line=edit.__code__.co_firstlineno), self.assertRaises(ValueError):
                verify_release(copy, "stats_sibling")

    def test_ambiguous_legacy_parent_cannot_be_a_verified_root(self):
        bundle = fix01.inventory()
        case = bundle["sources"]["parent_null"]
        legacy = [dict(operation="suite", response=bundle["legacy"]["object"]["response"])]
        verify_suite("legacy_null", legacy, case)
        with self.assertRaises(ValueError):
            verify_suite("parent_null", legacy, case)

    def test_late_send_double_charge_and_stale_timeout_fail_independently(self):
        launch = "/api/v1/demo_personal/launch/43"
        delayed = dict(reason="ok", attempts=[dict(path=MEMBER, sent=True, outcome="ok"),
                                               dict(path=launch, sent=True, outcome="ok")],
                       transport=[dict(path=MEMBER, timeout=30), dict(path=launch, timeout=1)])
        check_reservation("wait_29", delayed)
        with self.assertRaises(ValueError):
            check_reservation("wait_30", delayed)
        delayed["transport"][-1]["timeout"] = 30
        with self.assertRaises(ValueError):
            check_reservation("wait_29", delayed)
        delayed["attempts"].append(delayed["attempts"][-1])
        with self.assertRaises(ValueError):
            check_reservation("wait_0", delayed)
