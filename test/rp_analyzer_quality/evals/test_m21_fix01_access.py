"""Source and publication checks with synthetic transport and in-process observation."""

from copy import deepcopy
from unittest import TestCase

from rp_analyzer_agent.adapters.reportportal import RPSource, run
from rp_analyzer_agent.observation import measure_investigation

from .datasets.dev.m21.fix01 import identity_replies, ownership_cases
from .datasets.dev.m21.inputs import combined_cases
from .test_m21_observation import view, walk
from .test_m21_rp import FIRST, LAST, PREFIX, replay


class OwnershipTests(TestCase):
    def test_collision_on_first_page_stops_paging_and_withdraws_the_prior_finding(self):
        cases = ownership_cases()
        for name in ("shared", "shared_bad_time", "shared_duplicate", "shared_total", "shared_timeout"):
            with self.subTest(name=name), measure_investigation() as root:
                record, paths = replay(cases[name])
                self.assertEqual(paths[-4:], [FIRST, "/api/users", PREFIX, "/api/users"])
                self.assertNotIn(LAST, paths)
                self.assertEqual(len(paths), 17)
                requests = [node.fields for node in walk(root) if node.operation == "rp_request"]
                self.assertEqual(len(requests), len(paths))
                self.assertEqual([r["page"] for r in requests if r["operation"] == "logs"], [1, 1])
                self.assertEqual(record["access"]["counts"]["simulation"], len(paths))
                self.assertEqual(record["access"]["ordered_sha256"], {})
                state = record["investigation"]
                self.assertEqual(state["report"]["facts"], ["attempt_failed"])
                self.assertEqual(state["report"]["stopReason"], "conflict")
                self.assertTrue(all(e["source"] == "items" for e in state["evidence"]))
                self.assertFalse(any(s["refs"] for s in state["steps"] if s.get("operation") == "logs"))
                self.assertEqual([d["claimId"] for d in state["decisions"]], ["attempt_failed"])
                with self.assertRaises(ValueError):
                    view(root, state)

    def test_local_duplicate_or_out_of_scope_row_cannot_erase_the_first_assertion(self):
        cases = ownership_cases()
        for name, edit in (("distinct_duplicate", {}), ("shared_denied", {}),
                           ("shared", {"launchId": 45}), ("shared", {"time": "2026-01-02T14:05:00Z"})):
            with self.subTest(name=name, edit=edit):
                case = deepcopy(cases[name])
                responses = case["responses"]
                first_id = responses[FIRST]["body"]["content"][0]["id"]
                for row in responses[PREFIX]["body"]["content"]:
                    if row["id"] == first_id:
                        row.update(edit)
                record, _ = replay(case)
                report = record["investigation"]["report"]
                self.assertEqual(report["facts"], ["attempt_failed", "status_mismatch"])
                self.assertNotIn("conflict", report["limitations"])
                self.assertEqual(set(record["access"]["ordered_sha256"]), {"75"})


class MembershipTests(TestCase):
    def test_membership_failure_preserves_cost_reason_and_advice_at_each_boundary(self):
        case = combined_cases()["complete"]
        replies = identity_replies()
        for index in (1, 17, 19):
            for fault, reason, advice in (
                ("401", "denied", "permission"), ("403", "denied", "permission"),
                ("removed", "denied", "permission"), ("503", "unavailable", "restore the identity service"),
                ("timeout", "timeout", "timeout"), ("socket", "timeout", "timeout"),
            ):
                with self.subTest(index=index, fault=fault), measure_investigation() as root:
                    calls = []

                    def transport(path, seconds):
                        calls.append(path)
                        if len(calls) == index:
                            self.assertEqual(path, "/api/users")
                            if fault == "socket":
                                raise TimeoutError
                            return replies[fault]
                        return case["responses"][path]

                    record = run(RPSource(case["target"], transport=transport, http_limit=19))
                    access, state = record["access"], record["investigation"]
                    self.assertEqual(len(calls), index)
                    self.assertEqual(access["counts"]["simulation"], index)
                    self.assertEqual(access["counts"]["failures"], 1)
                    self.assertEqual(access["ordered_sha256"], {})
                    self.assertFalse(any("target" in row or "total" in row for row in access["requests"]))
                    self.assertFalse(state["evidence"] or state["claims"] or state["decisions"])
                    self.assertFalse(any(s["refs"] for s in state["steps"]))
                    stop, report = state["steps"][-1], state["report"]
                    self.assertEqual((stop["action"], stop["reason"], stop["missing"]), ("stop", reason, [reason]))
                    self.assertEqual(report["stopReason"], reason)
                    self.assertEqual(report["limitations"], [reason])
                    self.assertIn(advice, report["nextCheck"].lower())
                    self.assertFalse(report["facts"] or report["hypotheses"])
                    physical = [node for node in walk(root) if node.operation == "rp_request"]
                    self.assertEqual(len(physical), index)
                    self.assertEqual(physical[-1].fields["outcome"], reason)
                    with self.assertRaises(ValueError):
                        view(root, state)

    def test_log_401_blocks_the_session_but_log_403_allows_a_fresh_check_for_the_sibling(self):
        for status in (401, 403):
            case = combined_cases()["complete"]
            case["responses"][FIRST]["status"] = status
            record, paths = replay(case)
            report = record["investigation"]["report"]
            self.assertEqual(report["stopReason"], "denied")
            if status == 401:
                self.assertEqual(paths[-1], FIRST)
                self.assertFalse(report["facts"])
            else:
                self.assertEqual(paths[paths.index(FIRST) + 1:][:2], ["/api/users", PREFIX])
                self.assertEqual(report["facts"], ["attempt_failed", "status_mismatch"])
