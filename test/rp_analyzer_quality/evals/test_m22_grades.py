"""Offline controls for the M2.2 evaluator. No PostgreSQL or live connections."""

from copy import deepcopy
import json
from unittest import TestCase

from .datasets.dev.m22.inputs import inventory
from .m22.admission import KEYS, admit
from .m22.audit import check_charges, check_publication, check_views, verify_pin
from .m22.grades import business_paths, verify_report
from .test_m21_rp import replay


class IndependentAdmission(TestCase):
    def test_every_single_omission_blocks_but_a_supplied_404_is_admissible(self):
        def encode(value):
            return (json.dumps(value, sort_keys=True) + "\n").encode()

        bundle = admit(encode(inventory()))
        self.assertEqual(len(KEYS), 45)
        for key in KEYS:
            altered = deepcopy(bundle)
            del altered["scenarios"][key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                admit(encode(altered))
        complete = bundle["sources"]["complete"]
        last = business_paths(complete)[-1]
        self.assertEqual(bundle["sources"]["page2_missing"]["responses"][last]["status"], 404)
        del complete["responses"][last]
        with self.assertRaises(ValueError):
            admit(encode(bundle))


class FindingControls(TestCase):
    def test_lost_inventory_or_crossed_citation_invalidates_a_matching_answer(self):
        case = inventory()["sources"]["complete"]
        original = replay(case)[0]["investigation"]
        verify_report(original, case, "complete")
        for edit in (
            lambda s: s["steps"][0].update(outcome="denied"),
            lambda s: s["steps"][0].update(itemId=79),
            lambda s: s["steps"][0]["charged"].update(reads=False),
            lambda s: s["evidence"][-1].update(itemId=75),
            lambda s: s["steps"][-2]["refs"].pop(),
            lambda s: s["steps"].reverse(),
            lambda s: s["claims"][1]["support"].remove("item:79"),
            lambda s: s["decisions"][1].update(reason="bound_attempt"),
            lambda s: s["report"]["facts"].remove("status_mismatch"),
            lambda s: s["report"].update(nextCheck="Blame a retry."),
        ):
            copy = deepcopy(original)
            edit(copy)
            with self.subTest(line=edit.__code__.co_firstlineno), self.assertRaises(ValueError):
                verify_report(copy, case, "complete")

    def test_independent_failure_survives_only_with_its_exact_limit(self):
        cases = inventory()["sources"]
        for name, stop, limit in (
            ("page2_timeout", "timeout", 19), ("page2_missing", "partial", 19),
            ("complete", "budget_exhausted", 18), ("denied_stale", "denied", 19), ("shared", "conflict", 19),
        ):
            with self.subTest(case=name):
                record = replay(cases[name], limit=limit)[0]["investigation"]
                verify_report(record, cases[name], stop)
                for wrong in ([], ["attempt_failed", "logs_empty"], ["attempt_failed", "status_mismatch"]):
                    record["report"]["facts"] = wrong
                    with self.assertRaisesRegex(ValueError, "visible report"):
                        verify_report(record, cases[name], stop)

    def test_changing_only_later_status_changes_only_the_retry_fact(self):
        cases = inventory()["sources"]
        for name in ("retry_passed", "retry_failed"):
            case = cases[name]
            state = replay(case)[0]["investigation"]
            verify_report(state, case, "complete")
            state["claims"][1]["values"]["itemId"] = 103
            with self.assertRaisesRegex(ValueError, "claim support"):
                verify_report(state, case, "complete")


class RecoveryControls(TestCase):
    def test_two_writes_disguised_as_one_and_wrong_revision(self):
        owner = dict(job="job", revision=1, execution="first", generation=1)
        report = dict(**owner, result={"facts": []}, report_id="published")
        history = [dict(job="job", revision=1, report_id="published", operation="INSERT")]
        sql = dict(job=dict(**owner, state="committed"), reports=[report], history=history)
        reply = dict(report, execution="second", status="returned")
        check_publication(sql, [reply], True)
        with self.assertRaisesRegex(ValueError, "wrong report"):
            check_publication(sql, [reply | dict(revision=2)], True)
        history.append(history[0] | dict(operation="UPDATE"))
        with self.assertRaisesRegex(ValueError, "publication history"):
            check_publication(sql, [reply], True)

    def test_reuse_after_exhaustion_requires_an_independent_authorized_view(self):
        views = [dict(execution="view", outcome="ok")]
        journal = [dict(execution="view", path="/api/users", status=200)]
        replies = [dict(execution="view", status="returned")]
        check_views(views, journal, replies)
        for altered in ([], [journal[0] | dict(status=403)]):
            with self.assertRaisesRegex(ValueError, "view authorization"):
                check_views(views, altered, replies)

    def test_both_unknowns_cost_a_slot_but_only_one_was_observed(self):
        calls = [dict(job="job", revision=1, execution=str(index//2), generation=index//2+1,
                      seq=index+1, path=path, status=200)
                 for index, path in enumerate(("/api/users", "/launch", "/api/users", "/launch"))]
        ledger = [dict(r, outcome="unknown" if r["seq"] == 2 else "ok", response=None) for r in calls]
        for delivered in (False, True):
            seen = calls if delivered else calls[:1] + calls[2:]
            balance = check_charges(ledger, seen, limit=5, sent=delivered, reserved=not delivered)
            self.assertEqual((balance["unknown"], balance["remaining"]), (1, 1))
        ledger[1]["outcome"] = "ok"
        with self.assertRaisesRegex(ValueError, "unknown occupancy"):
            check_charges(ledger, calls, limit=5, sent=True, reserved=False)

    def test_new_owner_cannot_reset_budget_or_deadline(self):
        admitted = dict(job="job", revision=1, parent=None, actor="actor", request_key="key",
                        spec=dict(limit=24), deadline=120, snapshot="snapshot", version="version")
        verify_pin(admitted | dict(generation=2), admitted)
        for edit in (dict(deadline=121), dict(spec=dict(limit=25))):
            with self.assertRaisesRegex(ValueError, "admission or deadline"):
                verify_pin(admitted | edit, admitted)
