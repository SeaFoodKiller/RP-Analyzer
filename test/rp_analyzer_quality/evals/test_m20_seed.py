"""Producer controls for the fixed local fixture. No service or credentials."""

import json
import unittest
from unittest.mock import patch

from .datasets.dev.m20 import seed

SCOPE = seed.locator("demo_personal", "m20-s1-" + "a" * 32, "2026-01-01T00:00:00Z")


class SeedControls(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.project = SCOPE["project"]
        self.viewer = dict(userId="demo", assignedProjects={self.project: dict(projectRole="PROJECT_MANAGER")})
        self.matches = []
        self.logs = [dict(id=n + 1, itemId=14, level="INFO" if n else "ERROR",
                          time=f"2026-01-01T00:00:{6 + n:02}Z",
                          message=f"Polling job status {n:02}" if n else seed.ASSERTION)
                     for n in range(20, -1, -1)]
        self.batch_status = 201

    def request(self, method, path, body=None):
        self.calls.append((method, path, body))
        if path == "/api/users":
            return self.viewer
        self.assertTrue(path.startswith("/api/v1/demo_personal/"))
        if method == "GET" and "/launch/uuid/" in path:
            return dict(id=7, uuid=SCOPE["launch_uuid"], mode="DEBUG")
        if method == "GET" and "/item/uuid/" in path:
            for index, key in enumerate(("suite", "parent", "a", "b"), start=11):
                if path.endswith(SCOPE[key + "_uuid"]):
                    return dict(id=index, uuid=SCOPE[key + "_uuid"], launchId=7,
                                parent=11 if key == "parent" else 12, hasStats=index < 13)
        if method == "GET" and "/log?" in path:
            number = 2 if "page.page=2" in path else 1
            rows = self.logs if "item=14" in path else []
            return dict(content=rows[(number - 1) * 20:number * 20],
                        page=dict(number=number, size=20, totalElements=len(rows),
                                  totalPages=(len(rows) + 19) // 20))
        if method == "GET":
            self.assertIn("/launch/mode?filter.has.compositeAttribute=pf.seed_run%3A" + SCOPE["marker"], path)
            return dict(content=self.matches, page=dict(number=1, size=2, totalElements=len(self.matches),
                                                         totalPages=int(bool(self.matches))))
        if path.endswith("/log"):
            return dict(status=self.batch_status)
        return {"id": body["uuid"]} if method == "POST" else {}

    def test_only_second_nested_step_receives_distinct_ordered_rows(self):
        self.assertEqual(seed.create_once(SCOPE, self.request), "CREATED_REQUIRES_READBACK")
        self.assertEqual([r[0] for r in self.calls], ["GET"] * 2 + ["POST"] * 4
                         + ["PUT", "POST", "POST"] + ["GET"] * 8 + ["PUT"] * 4)
        writes = [r for r in self.calls if r[0] != "GET"]
        launch, suite, parent, a, close_a, b, batch, close_b, close_parent, close_suite, end = writes
        self.assertEqual(launch[2]["mode"], "DEBUG")
        self.assertEqual(suite[2]["type"], "SUITE")
        self.assertTrue(parent[1].endswith("/item/" + suite[2]["uuid"]))
        self.assertTrue(parent[2]["hasStats"])
        self.assertEqual(close_parent[2]["status"], "failed")
        for child in (a, b):
            self.assertTrue(child[1].endswith("/item/" + parent[2]["uuid"]))
            self.assertEqual(child[2]["type"], "STEP")
            self.assertIs(child[2]["hasStats"], False)
        logs = sorted(batch[2], key=lambda row: int(row["time"]), reverse=True)
        self.assertEqual(len(logs), 21)
        self.assertEqual({row["itemUuid"] for row in logs}, {b[2]["uuid"]})
        self.assertEqual({row["launchUuid"] for row in logs}, {launch[2]["uuid"]})
        times = [int(x[2].get("startTime", x[2].get("endTime"))) for x in
                 (launch, suite, parent, a, close_a, b, close_b, close_parent, close_suite, end)]
        times[6:6] = [int(r["time"]) for r in reversed(logs)]
        self.assertEqual(times, sorted(set(times)))
        self.assertTrue(all(r["level"] == "info" and r["message"].startswith("Polling ") for r in logs[:20]))
        self.assertEqual(json.loads(logs[20]["message"]), {"assertion": {
            "id": "state-1", "expected": "READY", "actual": "PENDING"}})

    def test_existing_marker_is_read_only_even_if_partial_or_ambiguous(self):
        existing = seed.plan(SCOPE)[0][2] | {"status": "FAILED"}
        self.matches = [existing]
        self.assertEqual(seed.create_once(SCOPE, self.request), "EXISTING_READ_ONLY")
        for changed in ({"status": "IN_PROGRESS"}, {"uuid": "different"}, {"mode": "DEFAULT"},
                        {"attributes": []}, {}):
            self.matches = [existing | changed] if changed else [existing, existing]
            with self.assertRaises(ValueError):
                seed.create_once(SCOPE, self.request)
        self.assertEqual({r[0] for r in self.calls}, {"GET"})

    def test_wrong_project_or_changed_target_stops_before_writes(self):
        for scope in (SCOPE | {"b_uuid": SCOPE["a_uuid"]}, SCOPE | {"project": "other"},
                      seed.locator("other_personal", SCOPE["marker"], SCOPE["start"])):
            with self.assertRaises(ValueError):
                seed.create_once(scope, self.request)
        self.assertEqual([r[1] for r in self.calls], ["/api/users"])

    def test_successful_batch_with_missing_or_wrong_rows_cannot_finish(self):
        self.batch_status = 200
        intact = self.logs
        for change in ({"id": 21}, {"itemId": 13}, {"message": "different"},
                       {"time": intact[0]["time"]}, {"level": "INFO"}, None):
            self.calls.clear()
            self.logs = intact[:-1] + ([intact[-1] | change] if change else [])
            with self.assertRaises(ValueError):
                seed.create_once(SCOPE, self.request)
            writes = [r for r in self.calls if r[0] != "GET"]
            self.assertEqual(len(writes), 7)
            self.assertTrue(writes[-1][1].endswith("/log"))

    def test_omitted_and_matching_launch_ids_allow_new_and_existing_delivery(self):
        intact = self.logs
        for existing in (False, True):
            self.matches = [seed.plan(SCOPE)[0][2] | {"status": "FAILED"}] if existing else []
            expected = "EXISTING_READ_ONLY" if existing else "CREATED_REQUIRES_READBACK"
            for fields in ({}, {"launchId": 7}):
                with self.subTest(existing=existing, fields=fields):
                    self.logs = [row | fields for row in intact]
                    self.assertEqual(seed.create_once(SCOPE, self.request), expected)

    def test_wrong_launch_on_ordinary_or_assertion_row_blocks_both_delivery_paths(self):
        for existing in (False, True):
            self.matches = [seed.plan(SCOPE)[0][2] | {"status": "FAILED"}] if existing else []
            for index in (0, 20):
                for value in (None, True, False, 0, -1, 7.0, "7", 8):
                    with self.subTest(existing=existing, index=index, launch_id=value):
                        self.calls.clear()
                        with patch.dict(self.logs[index], launchId=value), self.assertRaises(ValueError):
                            seed.create_once(SCOPE, self.request)
                        writes = [path for method, path, _ in self.calls if method != "GET"]
                        if existing:
                            self.assertEqual(writes, [])
                        else:
                            self.assertEqual(writes[-1], "/api/v1/demo_personal/log")

    def test_error_response_stops_without_retry_or_further_finish(self):
        self.batch_status = 403
        with self.assertRaises(ValueError):
            seed.create_once(SCOPE, self.request)
        self.assertEqual(len(self.calls), 9)
        self.assertTrue(self.calls[-1][1].endswith("/log"))

    def test_batch_is_one_json_part_and_no_attachment(self):
        with patch.object(seed, "HTTPConnection") as connection, patch.dict(
                seed.os.environ, RP_API_KEY="harmless-synthetic"):
            response = connection.return_value.getresponse.return_value.__enter__.return_value
            response.status = 201
            rows = seed.plan(SCOPE)[6][2]
            reply = seed.local_request("POST", "/api/v1/demo_personal/log", rows)
            self.assertEqual(reply["status"], 201)
            body = connection.return_value.request.call_args.args[2]
        self.assertEqual(body.count(b'name="json_request_part"'), 1)
        self.assertEqual(json.loads(body.split(b"\r\n\r\n")[1].split(b"\r\n--")[0]), rows)
