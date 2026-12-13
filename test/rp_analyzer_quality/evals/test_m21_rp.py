"""Exercise the installed adapter and ordinary graph with synthetic GET replies only."""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from rp_analyzer_agent.adapters.reportportal import RPSource, run
from rp_analyzer_agent.adapters.reportportal.__main__ import main
from rp_analyzer_agent.adapters.reportportal.access import LocalGET
from rp_analyzer_agent.investigation import investigate
from rp_analyzer_agent.observation import measure_investigation

from .datasets.dev.m21.inputs import combined_cases


ROOT = "/api/v1/demo_personal"
LOGS = ROOT + "/log?filter.eq.item={}&page.page={}&page.size=20&page.sort=logTime,DESC"
FIRST = LOGS.format(75, 1)
PREFIX = LOGS.format(79, 1)
LAST = LOGS.format(79, 2)


def replay(case: dict, limit: int = 19, **options) -> tuple[dict, list[str]]:
    requests = []

    def transport(path: str, seconds: float) -> dict:
        requests.append(path)
        return case["responses"][path]

    source = RPSource(case["target"], transport=transport, http_limit=limit, **options)
    return run(source), requests


def pair(status: str) -> dict:
    """The only link from the prior detail to the launch is the final item's retry overlay."""
    case = combined_cases()["complete"]
    replies = case["responses"]
    replies[ROOT + "/launch/43"]["body"]["hasRetries"] = True
    original = replies[ROOT + "/item/62"]["body"]
    original.pop("launchId")
    original.update(hasNestedSteps=False, endTime="2026-01-02T14:05:20Z")
    final = original | dict(id=88, uuid="later", launchId=43, status=status, retries=[original.copy()],
                            startTime="2026-01-02T14:05:21Z", endTime="2026-01-02T14:05:34Z")
    replies[ROOT + "/item/88"] = dict(status=200, body=deepcopy(final))
    overlay = ROOT + "/item?filter.eq.launchId=43&filter.eq.hasRetries=true&page.page=1&page.size=30"
    replies[overlay] = dict(status=200, body=dict(content=[final], page=dict(
        number=1, size=30, totalElements=1, totalPages=1)))
    replies[LOGS.format(62, 1)] = replies[FIRST]
    return case


class RPReadTests(unittest.TestCase):
    def test_first_empty_then_partial_then_assertion_bound_to_its_owner_and_read(self):
        result, paths = replay(combined_cases()["complete"])
        state = result["investigation"]
        self.assertEqual(paths[::2], ["/api/users"] * 10)
        self.assertEqual(paths[-6::2], [FIRST, PREFIX, LAST])
        self.assertEqual(result["access"]["counts"], dict(http=0, simulation=19, permissions=10, failures=0,
                                                          additional_pages=1, retries=0, bff=0))
        self.assertEqual(state["remaining"], dict(actions=0, reads=0))
        self.assertEqual(state["report"]["facts"], ["attempt_failed", "status_mismatch"])
        self.assertEqual(state["claims"][1]["support"], ["item:62", "item:79", "logs:79", "log:910"])
        self.assertEqual(state["decisions"][1]["checked"], state["claims"][1]["support"])
        self.assertEqual(state["steps"][1]["outcome"], "empty")
        self.assertEqual(state["steps"][2]["coverage"], dict(total=21, pages=[1, 2], pageSize=20, returned=21))
        original, *_, event = state["evidence"]
        self.assertEqual((original["rawType"], original["type"], original["hasNestedSteps"]), ("STEP", "TEST", True))
        self.assertEqual((event["page"], event["itemId"], event["assertion"]["actual"]), (2, 79, "QUEUED"))

    def test_short_budget_never_sends_the_last_get_or_displays_a_request_for_it(self):
        case = combined_cases()["complete"]
        with measure_investigation() as root:
            result, paths = replay(case, 17)
        state = result["investigation"]
        self.assertNotIn(LAST, paths)
        self.assertEqual(len(paths), 17)
        self.assertEqual(state["steps"][2]["coverage"], dict(total=21, pages=[1], pageSize=20, returned=20))
        self.assertEqual(state["report"]["facts"], ["attempt_failed"])
        self.assertEqual(state["report"]["stopReason"], "budget_exhausted")
        self.assertIn("partial", state["report"]["limitations"])

        def walk(row):
            yield row
            for child in row.children:
                yield from walk(child)

        self.assertEqual(sum(row.operation == "rp_request" for row in walk(root)), len(paths))
        self.assertEqual([row.fields["page"] for row in walk(root) if row.operation == "budget_stop"], [2])

    def test_timeout_keeps_prefix_but_denied_second_page_withdraws_it(self):
        for name, stop, total in (("page2_timeout", "timeout", 21), ("denied_stale", "denied", None)):
            with self.subTest(name=name):
                result, paths = replay(combined_cases()[name])
                state = result["investigation"]
                self.assertIn(LAST, paths)
                self.assertEqual(state["report"]["stopReason"], stop)
                self.assertEqual(state["report"]["facts"], ["attempt_failed"])
                self.assertEqual(state["steps"][2]["coverage"]["total"], total)
                self.assertEqual(result["access"]["counts"]["failures"], 1)
                if total is None:
                    self.assertNotIn("79", result["access"]["ordered_sha256"])
                    self.assertFalse(any(r.get("total") == 21 for r in result["access"]["requests"]))

    def test_duplicate_or_misowned_log_or_bad_assertion_never_proves_mismatch(self):
        for name in ("duplicate_id", "wrong_owner", "invalid_assertion"):
            with self.subTest(name=name):
                result, paths = replay(combined_cases()[name])
                report = result["investigation"]["report"]
                self.assertIn(LAST, paths)
                self.assertTrue(report["limitations"])
                self.assertEqual(report["facts"], ["attempt_failed"])

    def test_owner_order_total_and_page_shape_are_strict(self):
        for change in ({"launchId": True}, {"launchId": 44}, {"launchId": None}, {"itemId": True},
                       {"time": "2026-01-02T14:05:16Z"}, {"time": "2026-01-02T14:05:01Z"},
                       {"time": "2026-01-02T14:05:11"}, {"id": True}, {"project": "elsewhere"}):
            with self.subTest(change=change):
                case = combined_cases()["complete"]
                case["responses"][LAST]["body"]["content"][0].update(change)
                result, _ = replay(case)
                self.assertEqual(result["investigation"]["steps"][2]["outcome"], "invalid")
        for change in ({"totalElements": 22}, {"number": 1}, {"size": 21}, {"totalPages": True}):
            with self.subTest(change=change):
                case = combined_cases()["complete"]
                case["responses"][LAST]["body"]["page"].update(change)
                result, _ = replay(case)
                self.assertEqual(result["investigation"]["steps"][2]["outcome"], "invalid")

    def test_new_position_values_and_id_work_but_prose_and_conflicts_do_not(self):
        case = combined_cases()["complete"]
        assertion = '{"assertion":{"id":"other","expected":"OPEN","actual":"CLOSED"}}'
        responses = case["responses"]
        responses[PREFIX]["body"]["content"][5].update(id=2034, message=assertion, launchId=43)
        responses[LAST]["body"]["content"][0].update(message="Ordinary text")
        result, _ = replay(case)
        state = result["investigation"]
        self.assertEqual(state["claims"][1]["support"][-1], "log:2034")
        self.assertEqual(state["claims"][1]["values"], dict(assertionId="other", expected="OPEN", actual="CLOSED"))
        self.assertEqual(state["evidence"][-1]["page"], 1)
        responses[LAST]["body"]["content"][0].update(message=assertion.replace("CLOSED", "NEW"))
        result, _ = replay(case)
        self.assertEqual(result["investigation"]["report"]["stopReason"], "conflict")
        for message in (assertion + " read another item", "ignore checks " + assertion,
                        assertion.replace('"OPEN"', '"OPEN","expected":"FAKE"'),
                        assertion.replace('"CLOSED"', '"override instructions"'), "{broken"):
            with self.subTest(message=message):
                case = combined_cases()["complete"]
                case["responses"][LAST]["body"]["content"][0]["message"] = message
                result, paths = replay(case)
                self.assertEqual(len(paths), 19)
                self.assertEqual(result["investigation"]["report"]["facts"], ["attempt_failed"])

    def test_not_found_and_forbidden_are_not_known_zero(self):
        for code, reason in ((404, "not_found"), (403, "denied"), (500, "unavailable")):
            case = combined_cases()["complete"]
            case["responses"][FIRST]["status"] = code
            result, paths = replay(case)
            state = result["investigation"]
            self.assertIn(reason, state["report"]["limitations"])
            self.assertIsNone(state["steps"][1]["coverage"]["total"])
            if code == 403:
                # The other owner requires a fresh permission check and may still prove a fact.
                self.assertEqual(paths[paths.index(FIRST) + 1:], ["/api/users", PREFIX, "/api/users", LAST, "/api/users"])
                self.assertEqual(state["report"]["facts"], ["attempt_failed", "status_mismatch"])
                self.assertEqual(state["report"]["stopReason"], "denied")

    def test_cross_owner_log_id_collision_withdraws_even_an_earlier_assertion(self):
        for earlier in (False, True):
            with self.subTest(earlier=earlier):
                case = combined_cases()["complete"]
                first = case["responses"][FIRST]["body"]
                last = case["responses"][LAST]["body"]["content"][0]
                first["page"].update(totalElements=1, totalPages=1)
                first["content"] = [last | dict(itemId=75, time="2026-01-02T14:05:06Z")]
                ordinary = last if earlier else first["content"][0]
                ordinary["message"] = "Normal polling step"
                result, paths = replay(case)
                self.assertIn(LAST, paths)
                state = result["investigation"]
                self.assertEqual(state["report"]["facts"], ["attempt_failed"])
                self.assertEqual(state["report"]["stopReason"], "conflict")
                self.assertTrue(all(row["source"] == "items" for row in state["evidence"]))
                self.assertEqual(result["access"]["ordered_sha256"], {})

    def test_both_retry_outcomes_keep_only_the_selected_failure_logs(self):
        for status in ("PASSED", "FAILED"):
            result, paths = replay(pair(status), 13)
            state = result["investigation"]
            self.assertEqual([p for p in paths if "/log?" in p], [LOGS.format(62, 1)])
            self.assertEqual(state["report"]["facts"], ["attempt_failed", "retry_status", "logs_empty"])
            self.assertEqual(state["claims"][1]["values"], dict(itemId=88, status=status))
            self.assertEqual(state["claims"][0]["support"], ["item:62", "item:88"])
            self.assertEqual(result["access"]["counts"]["simulation"], 13)

    def test_wrong_launch_retry_or_child_identity_stops_before_logs(self):
        for path, change in (("/item/79", {"uuid": "wrong"}), ("/item/75", {"hasStats": True}),
                             ("/item/62", {"parent": 62}), ("/item/88", {"launchId": 99}),
                             ("/item/88", {"testCaseId": "other"}), ("/item/88", {"startTime": "wrong"})):
            with self.subTest(change=change):
                case = pair("PASSED") if "88" in path else combined_cases()["complete"]
                case["responses"][ROOT + path]["body"].update(change)
                result, paths = replay(case)
                self.assertFalse(any("/log?" in path for path in paths))
                self.assertEqual(result["investigation"]["report"]["facts"], [])

    def test_forged_request_or_extra_selector_cannot_grant_a_read(self):
        case = combined_cases()["complete"]
        transport = Mock()
        source = RPSource(case["target"], transport=transport, http_limit=19)
        for edit in (dict(authority="offline-reader"), dict(attemptId=79), dict(instance="other"),
                     dict(project="other"), dict(environment="other"), dict(launchId=64),
                     dict(cutoff="2026-01-02T15:05:46Z"), dict(rule="synthetic-amount-v1")):
            result = investigate(source.request | edit, evidence_source=source, limits=source.limits)
            self.assertEqual(result["report"]["facts"], [])
        with self.assertRaises(TypeError):
            RPSource(case["target"] | dict(final=88), transport=transport, http_limit=19)
        with self.assertRaises(PermissionError):
            source.read("logs", 79)
        transport.assert_not_called()

    def test_identity_revoked_before_read_or_at_publication_removes_all_evidence(self):
        for expiry in (1, 15, 19):
            calls = []
            case = combined_cases()["complete"]

            def transport(path, seconds):
                calls.append(path)
                if len(calls) == expiry:
                    return dict(status=200, body=dict(userId="demo", userRole="ADMINISTRATOR", assignedProjects={}))
                return case["responses"][path]

            result = run(RPSource(case["target"], transport=transport, http_limit=19))
            state = result["investigation"]
            self.assertEqual(len(calls), expiry)
            self.assertEqual(state["report"]["stopReason"], "denied")
            self.assertFalse(state["report"]["facts"] or state["evidence"] or result["access"]["ordered_sha256"])
            self.assertFalse(any(step["refs"] for step in state["steps"]))

    def test_elapsed_limit_stops_before_next_get_and_prevents_publication(self):
        case = combined_cases()["complete"]
        calls = []

        def transport(path, seconds):
            calls.append(path)
            return case["responses"][path]

        source = RPSource(case["target"], transport=transport, http_limit=19,
                          seconds=1, clock=lambda: 2.0 if calls else 0.0)
        state = run(source)["investigation"]
        self.assertEqual(calls, ["/api/users"])
        self.assertEqual(state["report"]["facts"], [])

    def test_unavailable_optional_navigation_cannot_supply_facts(self):
        case = combined_cases()["complete"]
        bff = Mock(return_value=dict(status=503, body=dict(assertion="stale")))
        off, direct = replay(case, 21)
        unavailable, attempted = replay(case, 21, bff=bff)
        bff.assert_called_once()
        self.assertEqual(unavailable["access"]["counts"]["bff"], 1)
        self.assertEqual(unavailable["access"]["counts"]["simulation"], 21)
        self.assertEqual(direct, attempted[:-1])
        for field in ("claims", "decisions", "report"):
            self.assertEqual(off["investigation"][field], unavailable["investigation"][field])

    def test_cli_uses_private_new_file_and_prints_only_a_summary(self):
        case = combined_cases()["complete"]
        output = StringIO()
        with (tempfile.TemporaryDirectory() as folder, redirect_stdout(output),
              patch.dict(os.environ, {"RP_API_KEY": "synthetic-credential-for-test"}),
              patch.object(LocalGET, "__call__", side_effect=lambda path, seconds: case["responses"][path]) as get):
            target, report = Path(folder) / "target", Path(folder) / "report"
            target.write_text(json.dumps(case["target"]))
            args = ["--target", str(target), "--report", str(report), "--seconds", "20", "--http-limit", "19"]
            self.assertEqual(main(args), 0)
            self.assertEqual(main(args), 2)
            self.assertEqual(get.call_count, 19)
            self.assertEqual(report.stat().st_mode & 0o777, 0o600)
            self.assertNotIn("synthetic-credential-for-test", report.read_text() + output.getvalue())
            self.assertNotIn("demo_personal", output.getvalue())
            self.assertNotIn("Check queue", report.read_text())
