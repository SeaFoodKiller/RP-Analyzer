"""Adversarial checks of a single submission and the ordering of evidence withdrawal."""

from copy import deepcopy
from datetime import datetime, timedelta
from unittest import TestCase

from rp_analyzer_agent.adapters.reportportal import RPSource, run
from rp_analyzer_agent.observation import measure_investigation

from .datasets.dev.m21.fix01 import FIRST, LAST, PREFIX, identity_replies, ownership_cases, record_copies
from .datasets.dev.m21.inputs import combined_cases
from .m21_independent import verify_nested, verify_retry
from .test_m21_observation import view, walk
from .test_m21_rp import pair, replay


class SubmissionConsistency(TestCase):
    def setUp(self):
        case = combined_cases()["complete"]
        self.target = case["target"]
        self.full, _ = replay(case)

    def test_reject_each_contradiction_without_another_report(self):
        verify_nested(self.full, self.target, live=False)
        reasons = dict(owner_removed="citation", denied="log read outcome", unexecuted="executed request",
                       passed="original failure", reason="decision reason", late="assertion time")
        copies = record_copies(self.full)
        self.assertEqual(copies.keys(), reasons.keys())
        for name, reason in reasons.items():
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, reason):
                verify_nested(copies[name], self.target, live=False)

    def test_new_run_must_rebind_each_request_in_order(self):
        state = self.full["investigation"]
        state["request"]["investigationId"] = "separate-run"
        for index, step in enumerate(state["steps"][:-1], 1):
            step["requestId"] = f"separate-run-{index}"
        verify_nested(self.full, self.target, live=False)
        for index, edit, reason in (
            (2, dict(requestId="different-3"), "executed request"),
            (2, dict(requestId="separate-run-2"), "executed request"),
            (1, dict(step=3), "executed request"),
            (0, dict(charged=dict(actions=1, reads=0)), "logical budget"),
            (3, dict(charged=dict(actions=1, reads=1)), "terminal step"),
        ):
            altered = deepcopy(self.full)
            altered["investigation"]["steps"][index].update(edit)
            with self.subTest(edit=edit), self.assertRaisesRegex(ValueError, reason):
                verify_nested(altered, self.target, live=False)

    def test_complete_query_requires_consistent_page_receipt_and_references(self):
        for change, reason in (
            (lambda s: s["evidence"][-2].update(capturedAt=self.target["cutoff"]), "query time"),
            (lambda s: s["evidence"][-1].update(eventTime="private input"), "^invalid UTC time$"),
            (lambda s: s["steps"][1]["coverage"].update(total=False), "log coverage"),
            (lambda s: s["steps"][2]["coverage"].update(returned=20), "log coverage"),
            (lambda s: s["evidence"][-2].update(outcome="partial"), "log read outcome"),
            (lambda s: s["claims"][1]["support"].append("item:79"), "citation"),
            (lambda s: s["claims"][1]["versions"].update({"log:910": "old"}), "citation"),
            (lambda s: s["decisions"][1]["checked"].remove("logs:79"), "citation"),
        ):
            altered = deepcopy(self.full)
            change(altered["investigation"])
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                verify_nested(altered, self.target, live=False)
        self.full["access"]["requests"][-2]["outcome"] = "denied"
        with self.assertRaisesRegex(ValueError, "physical pages"):
            verify_nested(self.full, self.target, live=False)

    def test_last_instant_belongs_to_child_but_one_tick_later_does_not(self):
        rows = self.full["investigation"]["evidence"]
        event = rows[-1]
        end = datetime.fromisoformat(rows[2]["endTime"])
        event["eventTime"] = end.isoformat()
        verify_nested(self.full, self.target, live=False)
        for field, offset in (("eventTime", 1), ("capturedAt", -1)):
            altered = deepcopy(self.full)
            altered["investigation"]["evidence"][-1][field] = (end + timedelta(microseconds=offset)).isoformat()
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "assertion time"):
                verify_nested(altered, self.target, live=False)

    def test_only_changing_the_step_cannot_complete_a_short_search(self):
        record, _ = replay(combined_cases()["complete"], limit=17)
        verify_nested(record, self.target, live=False, short=True)
        record["investigation"]["steps"][2]["outcome"] = "complete"
        with self.assertRaisesRegex(ValueError, "log read outcome"):
            verify_nested(record, self.target, live=False, short=True)

    def test_prior_attempt_missing_launch_needs_its_own_retry_link(self):
        for status in ("PASSED", "FAILED"):
            case = pair(status)
            scope = case["target"] | dict(final=88, final_uuid="later")
            record, _ = replay(case, limit=13)
            verify_retry(record, scope, status, live=False)
            for links in ([], [dict(id=62, uuid="foreign", status="FAILED")]):
                altered = deepcopy(record)
                altered["investigation"]["evidence"][1]["retries"] = links
                with self.subTest(status=status, links=links), self.assertRaisesRegex(ValueError, "retry lineage"):
                    verify_retry(altered, scope, status, live=False)


class WithdrawalOrder(TestCase):
    def test_bad_row_later_on_same_page_cannot_erase_earlier_conflict(self):
        for key in ("distinct", "shared"):
            case = ownership_cases()[key]
            rows = case["responses"][PREFIX]["body"]["content"]
            rows[-1]["time"] = rows[0]["time"]
            with measure_investigation() as root:
                record, paths = replay(case)
            state = record["investigation"]
            self.assertEqual(paths[-3:], ["/api/users", PREFIX, "/api/users"])
            self.assertNotIn(LAST, paths)
            sent = [m for m in walk(root) if m.operation == "rp_request"]
            self.assertEqual(len(sent), len(paths))
            self.assertFalse(any(m.fields.get("page") == 2 for m in sent))
            if key == "distinct":
                self.assertIn("status_mismatch", state["report"]["facts"])
            else:
                self.assertEqual(state["report"]["facts"], ["attempt_failed"])
                self.assertIn("conflict", state["report"]["limitations"])
                self.assertFalse(record["access"]["ordered_sha256"])
                self.assertFalse(any(row["source"] == "logs" for row in state["evidence"]))

    def test_denied_or_wrong_owner_row_is_not_a_second_observation(self):
        for key in ("shared_denied", "shared"):
            case = ownership_cases()[key]
            if key == "shared":
                case["responses"][PREFIX]["body"]["content"][8]["itemId"] = 75
            record, _ = replay(case)
            report = record["investigation"]["report"]
            self.assertIn("status_mismatch", report["facts"])
            self.assertNotIn("conflict", report["limitations"])

    def test_global_identity_failure_supersedes_sibling_denial_or_conflict(self):
        denied = combined_cases()["complete"]
        denied["responses"][FIRST]["status"] = 403
        known, sent = replay(denied)
        self.assertIn(LAST, sent)
        self.assertIn("status_mismatch", known["investigation"]["report"]["facts"])
        for case, fault, expected in ((denied, "503", "unavailable"), (denied, "removed", "denied"),
                                      (ownership_cases()["shared"], "timeout", "timeout")):
            paths = []
            last_read = LAST if case is denied else PREFIX

            def inject(path, seconds):
                paths.append(path)
                if last_read in paths[:-1]:
                    self.assertEqual(path, "/api/users")
                    return identity_replies()[fault]
                return case["responses"][path]

            with measure_investigation() as root:
                record = run(RPSource(case["target"], transport=inject, http_limit=19))
            state, access = record["investigation"], record["access"]
            self.assertEqual(paths[-2:], [last_read, "/api/users"])
            self.assertEqual(access["counts"]["simulation"], len(paths))
            self.assertEqual(state["steps"][-1]["reason"], expected)
            self.assertEqual(state["report"]["stopReason"], expected)
            self.assertEqual(state["report"]["limitations"], [expected])
            self.assertFalse(state["report"]["facts"] or state["evidence"] or access["ordered_sha256"])
            self.assertFalse(state["claims"] or state["decisions"] or any(s["refs"] for s in state["steps"]))
            with self.assertRaises(ValueError):
                view(root, state)
