"""Synthetic evaluator controls. These fixed responses never contact RP."""

from copy import deepcopy
import unittest
from unittest.mock import Mock
from uuid import NAMESPACE_URL, uuid5

from .m20_live_admission import Rejected, admit, check_logs


def stamp(second: int) -> str:
    return f"2026-01-01T00:00:{second:02d}Z"


def listing(records: list, total: int, number: int = 1) -> dict:
    return dict(page=dict(number=number, size=20, totalElements=total, totalPages=(total + 19) // 20),
                content=deepcopy(records))


def sample() -> tuple[dict, list]:
    pin = dict(project="demo_personal", marker="m20-s1-" + "a" * 32, start=stamp(0))
    prefix = "rp-analyzer-m20-s1/demo_personal/" + pin["marker"] + "/"
    for name in ("launch", "suite", "parent", "a", "b"):
        pin[name + "_uuid"] = str(uuid5(NAMESPACE_URL, prefix + name))
    viewer = dict(userId="demo", userRole="ADMINISTRATOR", assignedProjects={"demo_personal": {"projectRole": "PROJECT_MANAGER"}})
    launch = dict(id=9, uuid=pin["launch_uuid"], mode="DEBUG", name="rp-analyzer-m20-s1", status="FAILED", hasRetries=False,
                  startTime=stamp(0), endTime=stamp(40),
                  attributes=[dict(key="pf.seed_run", value=pin["marker"]), dict(key="pf.env", value="sim")])
    suite = dict(launchId=9, id=10, uuid=pin["suite_uuid"], type="SUITE", status="FAILED", hasStats=True,
                 hasChildren=True, hasNestedSteps=False, startTime=stamp(1), endTime=stamp(39))
    parent = suite | dict(id=11, uuid=pin["parent_uuid"], parent=10, type="STEP", testCaseId="m20-status-check",
                          hasChildren=False, hasNestedSteps=True, startTime=stamp(2), endTime=stamp(38))
    first = parent | dict(id=12, uuid=pin["a_uuid"], parent=11, status="PASSED", hasStats=False,
                          hasChildren=False, hasNestedSteps=False, startTime=stamp(3), endTime=stamp(4))
    second = first | dict(id=13, uuid=pin["b_uuid"], status="FAILED", startTime=stamp(5), endTime=stamp(37))
    rows = [dict(id=100 + n, itemId=13, time=stamp(10 + n), level="info", message=f"Polling job status {n:02}")
            for n in range(20, 0, -1)]
    target = dict(id=100, itemId=13, time=stamp(10), level="error",
                  message='{"assertion":{"id":"state-1","expected":"READY","actual":"PENDING"}}')
    pages = [listing([], 0), listing(rows, 21), listing([target], 21, 2)]
    return pin, [viewer, listing([launch], 1), launch, listing([suite, parent], 2),
                 listing([second, first], 2), suite, parent, first, second, *pages, *deepcopy(pages)]


def transport(bodies: list, deny: int | None = None) -> Mock:
    reader = Mock()
    reader.get.side_effect = [dict(status=403 if index == deny else 200, body=body)
                              for index, body in enumerate(bodies)]
    return reader


class NestedAdmission(unittest.TestCase):
    def test_crossed_project_or_marker_never_enters_rp(self):
        for key, value in (("project", "other_personal"), ("marker", "m20-s1-" + "f" * 32),
                           ("a_uuid", "unlinked")):
            pin, bodies = sample()
            reader = transport(bodies)
            with self.assertRaises(Rejected):
                admit(reader, pin | {key: value})
            reader.get.assert_not_called()

    def test_reversed_inventory_keeps_pinned_owners_and_partial_unknown(self):
        pin, bodies = sample()
        self.assertEqual(check_logs(bodies[10]["content"], bodies[8]), "partial")
        reader = transport(bodies)
        self.assertEqual(admit(reader, pin)["target_position"], 21)
        paths = [call.args[0] for call in reader.get.call_args_list]
        self.assertEqual(paths[0], "/api/users")
        self.assertEqual(paths[9:], [
            f"/api/v1/demo_personal/log?filter.eq.item={item}&page.page={index}&page.size=20&page.sort=logTime,DESC"
            for item, index in [(12, 1), (13, 1), (13, 2)] * 2
        ])

    def test_scope_identity_and_parent_time_conflicts_stop_before_logs(self):
        for index, field, value in [
            (0, "userRole", "USER"), (0, "userId", "other"), (2, "uuid", "other"), (2, "endTime", stamp(38)),
            (6, "status", "PASSED"), (6, "hasNestedSteps", False), (6, "hasChildren", True), (7, "parent", 10),
            (8, "launchId", 10), (8, "uuid", "empty"), (8, "hasStats", True), (8, "endTime", stamp(39)),
        ]:
            with self.subTest(index=index, field=field):
                pin, bodies = sample()
                bodies[index][field] = value
                reader = transport(bodies)
                with self.assertRaises(Rejected):
                    admit(reader, pin)
                self.assertLessEqual(reader.get.call_count, 9)

    def test_denial_with_stale_success_body_never_admits_or_retries(self):
        for index in (0, 4, 9, 10, 11, 14):
            pin, bodies = sample()
            reader = transport(bodies, deny=index)
            with self.assertRaises(Rejected):
                admit(reader, pin)
            self.assertEqual(reader.get.call_count, index + 1)

    def test_inconsistent_paging_or_incomplete_siblings_never_prove_coverage(self):
        for index, field, value in [(4, "totalElements", 3), (9, "totalElements", False),
                                    (10, "totalElements", 20), (11, "number", 1), (11, "totalPages", 1)]:
            pin, bodies = sample()
            bodies[index]["page"][field] = value
            with self.assertRaises(Rejected):
                admit(transport(bodies), pin)

    def test_only_the_exact_assertion_is_admissible_on_page_two(self):
        for index, field, value in [
            (10, "message", "target"), (10, "assertion", "extra"), (11, "message", "READY != PENDING"),
            (11, "message", '{"assertion":{"id":"x","expected":"READY","actual":"PENDING"}}'),
            (11, "level", "info"), (11, "itemId", 12), (11, "launchId", 99), (11, "id", 101),
            (11, "time", stamp(11)), (11, "time", stamp(4)), (14, "id", 500),
        ]:
            with self.subTest(index=index, field=field):
                pin, bodies = sample()
                row = bodies[index]["content"][0]
                row[field] = bodies[11]["content"][0]["message"] if value == "target" else value
                with self.assertRaises(Rejected):
                    admit(transport(bodies), pin)
