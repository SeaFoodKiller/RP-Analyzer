"""Public controls for the service boundary. No database or application invocation."""

from copy import deepcopy
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .compare_fix import compare
from .receipts import digest, verify_original
from .source import Attempt, public_lines, replay_attempts, replay_server, replies


class ReplayScope(unittest.TestCase):
    def test_only_the_supplied_lines_are_available_under_a_stable_original(self):
        lines = [f"第 {i} 行\nsecond column" for i in range(21)]
        data = {"fragments": [{"ref": "private-coordinates", "text": line} for line in lines]}
        with TemporaryDirectory() as temp:
            path = Path(temp) / "hidden-name.json"
            path.write_text(json.dumps(data))
            a, = replay_attempts(path.parent)
            path.with_name("another-name.json").write_text(json.dumps(data))
            other, b = replay_attempts(path.parent)
            self.assertEqual(a, b)
            self.assertNotEqual(a.failed_item_id, other.failed_item_id)
            self.assertNotEqual(a.launch_uuid, other.launch_uuid)
            wire = replies(a)
            self.assertEqual(wire, replies(b))
            for forbidden in ("hidden-name", "private-coordinates", "attachment", "PENDING"):
                self.assertNotIn(forbidden, json.dumps(wire))
            pages = [v for k, v in wire.items() if "/log?" in k]
            self.assertEqual([len(v["content"]) for v in pages], [20, 1])
            rows = [r for page in pages for r in page["content"]]
            self.assertEqual([r["message"] for r in rows], list(reversed(lines)))
            self.assertEqual({r["itemId"] for r in rows}, {a.failed_item_id})
            path.write_text(json.dumps(data | {"answer": "do not forward"}))
            with self.assertRaises(RuntimeError):
                public_lines(path)

    def test_replay_demands_its_own_token_and_exposes_only_the_current_route(self):
        with replay_server("opaque-token") as (origin, wire):
            wire["/api/users"] = {"userRole": "USER"}
            for path, key, status in (("/api/users", "other", 403), ("/unseen", "opaque-token", 404),
                                      ("/api/users", "opaque-token", 200)):
                client = HTTPConnection("127.0.0.1", int(origin.rsplit(":", 1)[1]), timeout=2)
                try:
                    client.request("GET", path, headers={"Authorization": "Bearer " + key})
                    with client.getresponse() as response:
                        self.assertEqual(response.status, status)
                finally:
                    client.close()


class ObservationScope(unittest.TestCase):
    def test_a_real_log_on_another_failure_cannot_support_this_one(self):
        target = Attempt("demo", ["09:00 expected ACCEPTED"], 1, 5, "launch", "original")
        original = dict(id=5, hasStats=True, launchId=1, uuid="original", parent=4)
        step = dict(id=6, hasStats=False, launchId=1, uuid="nested", parent=5)
        log = dict(id=10, itemId=6, text_digest=digest([target.lines[0], False]))
        ok = dict(purpose="observe", outcome="ok")
        items = [ok | dict(operation="item", target=row["id"], response=row) for row in (original, step)]
        page = ok | dict(operation="logs", target=6, page=2, response={"content": [log]})
        visible = dict(coverage="complete", fragments=[dict(ref="item:6:page:2:log:10", text=target.lines[0])])
        self.assertEqual(verify_original(target, [*items, page], visible)["6"], 5)
        for changed in ({"parent": 8}, {"launchId": 2}, {"hasStats": True}):
            wrong = deepcopy(items)
            wrong[-1]["response"].update(changed)
            with self.assertRaises(RuntimeError):
                verify_original(target, [*wrong, page], visible)
        for altered in ({"itemId": 9}, {"text_digest": digest(["replacement", False])}):
            wrong = deepcopy(page)
            wrong["response"]["content"][0].update(altered)
            with self.assertRaises(RuntimeError):
                verify_original(target, [*items, wrong], visible)


class FixControl(unittest.TestCase):
    def test_equal_facts_still_need_identical_authorized_citations(self):
        ref = "item:5:page:2:log:8"
        intent = dict(role="intent", value="Check status", evidence=[dict(ref="scenario")])
        observed = dict(role="actual", subject="G1", value="PENDING", unit="", phase="09:00")
        extent = dict(start=0, end=7)
        baseline = dict(report=[intent, observed | dict(evidence=[extent | dict(ref="s1")])],
                        gaps=[], next_check=[])
        observation = dict(claim_id="observation:1", kind="actual", summary="G1 | actual | PENDING |  | 09:00",
                           evidence_refs=[ref + ":cp:0-7"])
        report = dict(report_id="r", facts=[observation], limitations=[], next_check=None)
        trial = dict(example="demo", arm="A", mode="replay_service", model_mode="off", execution="e",
                     published=report, readback=report, report_version="r",
                     visible=dict(scenario="Check status", fragments=[dict(ref=ref, text="PENDING")]),
                     pre_projection=[observed | dict(evidence=[extent | dict(ref=ref)])])
        self.assertEqual(compare(trial, baseline)["observations"], 1)
        observation["evidence_refs"] = [ref + ":cp:1-7"]
        with self.assertRaises(RuntimeError):
            compare(trial, baseline)


if __name__ == "__main__":
    unittest.main()
