"""Implementation regressions for the local access probes. No external services."""

from copy import deepcopy
import unittest
from unittest.mock import Mock, patch

from .datasets.dev.m20.inputs import log_sequences
from .datasets.dev.make_m1 import build
from .experiments.m13 import probe
from .m20_postgres import initialize_store, verify_target
from .m20_rp import LogCoverage, inspect_pair, read_logs


def retry_pair() -> tuple[dict, list]:
    """One launch-scoped retry. The failed detail lacks its own launchId."""
    scope = dict(project="dev", reader="reader", environment="demo", launch=61,
                 launch_uuid="launch-id", seed_run="synthetic", original=101, final=102, page_limit=2)
    viewer = dict(userRole="USER", userId="reader", assignedProjects={"dev": {"projectRole": "MEMBER"}})
    launch = dict(id=61, uuid="launch-id", status="FAILED", hasRetries=True,
                  startTime="2026-01-01T01:00Z", endTime="2026-01-01T01:05Z",
                  attributes=[dict(key="pf.env", value="demo"), dict(key="pf.seed_run", value="synthetic")])
    suite = dict(type="SUITE", id=91, launchId=61)
    original = dict(type="STEP", id=101, uuid="original", status="FAILED", parent=91, testCaseId="t",
                    hasChildren=False, hasNestedSteps=False,
                    startTime="2026-01-01T01:01Z", endTime="2026-01-01T01:02Z")
    final = original | dict(id=102, uuid="final", status="PASSED", launchId=61,
                            startTime="2026-01-01T01:03Z", endTime="2026-01-01T01:04Z")
    overlay = dict(content=[deepcopy(final | dict(retries=[original]))],
                   page=dict(number=1, size=30, totalElements=1, totalPages=1))
    return scope, [viewer, launch, overlay, suite, original, final]


APPROVED = dict(db="rp_analyzer_probe", role="analyzer_probe", login="analyzer_probe",
                configured="analyzer", path=["analyzer"], resolved=["pg_catalog", "analyzer"],
                writable=["analyzer"], elevated=False)
RELATIONS = [dict(schemaname="analyzer", tablename=name, tableowner="analyzer_probe", ordinary=True)
             for name in ("checkpoint_blobs", "checkpoint_migrations", "checkpoint_writes", "checkpoints")]


class AccessTests(unittest.TestCase):
    def test_required_pages_and_failed_responses(self):
        expected = {
            "empty": LogCoverage("empty", 0, (1,)),
            "denied_stale": LogCoverage("denied"),
            "not_found": LogCoverage("not_found"),
            "timeout": LogCoverage("timeout"),
            "truncated": LogCoverage("partial", 21, (1,), 20),
            "page2_timeout": LogCoverage("timeout", 21, (1,), 20),
            "complete": LogCoverage("complete", 21, (1, 2), 21),
        }
        sequences = log_sequences()
        self.assertEqual(expected.keys(), sequences.keys())
        for name, replies in sequences.items():
            with self.subTest(name=name):
                fetch = Mock(side_effect=replies)
                self.assertEqual(read_logs(fetch, 111, len(replies)), expected[name])
                self.assertEqual([c.args[0] for c in fetch.call_args_list], list(range(1, len(replies) + 1)))

    def test_wrong_owner_or_count_cannot_establish_coverage(self):
        for field, value in (("itemId", 112), ("id", 501), ("time", "2026-12-01T10:01Z")):
            pages = log_sequences()["complete"]
            pages[1]["body"]["content"][0][field] = value
            self.assertEqual(read_logs(Mock(side_effect=pages), 111, 2), LogCoverage("invalid"))
        pages = log_sequences()["empty"]
        pages[0]["body"]["page"]["totalElements"] = False
        self.assertEqual(read_logs(Mock(side_effect=pages), 111, 1), LogCoverage("invalid"))

    def test_later_denial_suppresses_earlier_counts(self):
        pages = [log_sequences()["complete"][0], log_sequences()["denied_stale"][0]]
        self.assertEqual(read_logs(Mock(side_effect=pages), 111, 2), LogCoverage("denied"))

    def test_bind_both_details_before_reading_original_then_retry(self):
        scope, details = retry_pair()
        reader = Mock()
        reader.get.side_effect = [dict(status=200, body=d) for d in details] + 2 * log_sequences()["empty"]
        receipt = inspect_pair(reader, scope)
        paths = [c.args[0] for c in reader.get.call_args_list]
        self.assertEqual(receipt["retry"], "PASSED")
        self.assertEqual(paths[0], "/api/users")
        self.assertEqual(paths[4:6], ["/api/v1/dev/item/101", "/api/v1/dev/item/102"])
        self.assertIn("filter.eq.item=101&", paths[6])
        self.assertIn("filter.eq.item=102&", paths[7])

    def test_disagreeing_identity_scope_or_order_stops_before_logs(self):
        for field, value in (("hasNestedSteps", True), ("parent", 93), ("type", "SUITE"),
                             ("launchId", 62), ("startTime", "2026-01-01T01:04Z"), ("status", "PASSED")):
            scope, details = retry_pair()
            details[2]["content"][0]["retries"][0][field] = value
            reader = Mock()
            reader.get.side_effect = [dict(status=200, body=d) for d in details]
            with self.subTest(field=field), self.assertRaises(ValueError):
                inspect_pair(reader, scope)

    def test_local_administrator_exception_requires_explicit_opt_in(self):
        scope, details = retry_pair()
        details[0].update(userRole="ADMINISTRATOR", assignedProjects={"dev": {"projectRole": "PROJECT_MANAGER"}})
        reader = Mock()
        reader.get.return_value = dict(status=200, body=details[0])
        with self.assertRaises(ValueError):
            inspect_pair(reader, scope)
        reader.get.assert_called_once_with("/api/users")
        reader.get.side_effect = [dict(status=200, body=d) for d in details] + log_sequences()["denied_stale"]
        result = inspect_pair(reader, scope | {"local_admin": True})
        self.assertEqual((result["status"], result["identity"], result["logical_log_reads"]),
                         ("INCOMPLETE", "ADMINISTRATOR", 1))

    def test_wrong_database_role_or_schema_cannot_enter_setup(self):
        connection = Mock()
        row = connection.execute.return_value.fetchone
        row.return_value = APPROVED
        verify_target(connection)
        for change in (dict(db="other"), dict(role="other"), dict(login="other"), dict(path=["public"]),
                       dict(writable=["analyzer", "public"]), dict(elevated=True),
                       dict(configured="analyzer,public"), dict(configured="missing,analyzer"),
                       dict(resolved=["pg_temp_2", "pg_catalog", "analyzer"])):
            row.return_value = APPROVED | change
            saver = Mock()
            with self.subTest(change=change), self.assertRaises(ValueError):
                initialize_store(connection, saver)
            saver.setup.assert_not_called()
        connection.execute.return_value.fetchall.assert_not_called()

    def test_fresh_or_fully_initialized_probe_accepts_setup(self):
        versions = [{"v": 0}, {"v": 1}]
        for before in ([[]], [RELATIONS, versions]):
            connection = Mock()
            connection.execute.return_value.fetchone.return_value = APPROVED
            connection.execute.return_value.fetchall.side_effect = before + [RELATIONS, versions]
            saver = Mock(MIGRATIONS=["initial", "second"])
            fresh, tables = initialize_store(connection, saver)
            saver.setup.assert_called_once_with()
            self.assertEqual(fresh, before == [[]])
            self.assertEqual(tables, ["analyzer." + row["tablename"] for row in RELATIONS])

    def test_contradictory_catalog_or_migration_history_stops_before_setup(self):
        cases = [[RELATIONS[:-1]], [RELATIONS + RELATIONS[:1]]]
        for change in (dict(schemaname="public"), dict(tableowner="operator"), dict(ordinary=False)):
            cases.append([[RELATIONS[0] | change, *RELATIONS[1:]]])
        for versions in ([], [1], [0, 1, 2]):
            cases.append([RELATIONS, [{"v": v} for v in versions]])
        for responses in cases:
            connection = Mock()
            connection.execute.return_value.fetchone.return_value = APPROVED
            connection.execute.return_value.fetchall.side_effect = responses
            saver = Mock(MIGRATIONS=["initial", "second"])
            with self.subTest(responses=responses), self.assertRaises(ValueError):
                initialize_store(connection, saver)
            saver.setup.assert_not_called()

    def test_contradictory_log_coverage_withholds_trace_without_repairing_grade(self):
        rows = {row["case_id"]: row for row in build()}
        investigate = probe.investigate
        for case, change in (("C02", {"pages": []}), ("C02", {"total": None}),
                             ("C03", {"total": 0}), ("C03", {"returned": 1})):
            def contradict(*args, **kwargs):
                result = investigate(*args, **kwargs)
                result["steps"][1]["coverage"].update(change)
                return result

            with (self.subTest(case=case, change=change), patch.object(probe, "investigate", contradict),
                  patch.object(probe, "deliver") as deliver):
                receipt = probe.run_trial(rows[case], "local")
                deliver.assert_not_called()
                self.assertEqual(receipt["error"], "projection")
                self.assertIsNotNone(receipt["score"]["first_error"])
                self.assertNotIn("events", receipt)
