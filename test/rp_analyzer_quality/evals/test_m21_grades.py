"""Public grader controls. Neither the submitted decisions nor the receipts run an investigation."""

from copy import deepcopy
from hashlib import sha256
import json
import unittest

from .graders.examples import CAPTURE, EVENT, SCOPE, claim, denied_example, evidence, record, step
from .graders.m21 import COLUMNS, grade


def submission(*, complete: bool = False) -> tuple[dict, dict, list[dict]]:
    row, result = denied_example()
    first, retry = row["evidence"]["items"]
    query = {"outcome": "denied"}
    if complete:
        row["case_id"] = "C05"
        assertion = {"id": "a", "actual": "WAITING", "expected": "OK"}
        ordinary = {"id": 8, "itemId": 1, "time": "2026-12-01T10:00:01Z", "message": "poll"}
        event = {"id": 9, "itemId": 1, "time": EVENT, "assertion": assertion}
        query = {"itemId": 1, "outcome": "ok", "pageSize": 1, "total": 2, "pages": [1, 2],
                 "logs": [ordinary, event]}
        row["evidence"]["reads"] = [query]
        coverage = {"pageSize": 1, "total": 2, "pages": [1, 2], "returned": 2}
        result["steps"][1:] = [
            step(2, "logs", "complete", ["logs:1", "log:9"], coverage),
            step(3, None, "complete", [], {}),
        ]
        result["evidence"].extend([
            evidence("logs:1", "logs", coverage=deepcopy(coverage), outcome="complete"),
            evidence("log:9", "logs", eventTime=EVENT, assertion=deepcopy(assertion)),
        ])
        delta = {"assertionId": "a", "actual": "WAITING", "expected": "OK"}
        refs = ["item:1", "item:2", "logs:1", "log:9"]
        record(result, claim("status_mismatch", delta, refs), "bound_assertion")
        result["report"].update(stopReason="complete", limitations=[], nextCheck=None)
    replies = []
    for number, (operation, payload) in enumerate([
        ("items", {"items": [first, retry], "outcome": "ok"}), ("logs", query),
    ], 1):
        result["steps"][number - 1]["requestId"] = f"example-{number}"
        payload = payload | {"scope": SCOPE, "capturedAt": CAPTURE, "version": "m1.v1"}
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        replies.append(dict(operation=operation, itemId=1, outcome=payload["outcome"],
                            sha256=sha256(raw).hexdigest()))
    return row, result, replies


class PublicM21Grader(unittest.TestCase):
    def test_supported_limit_and_two_page_observation(self):
        for complete in (False, True):
            self.assertEqual(grade(*submission(complete=complete)), dict.fromkeys(COLUMNS, True))

    def test_local_error_cannot_establish_source_denial(self):
        row, result, replies = submission()
        replies[-1] = dict(operation="logs", itemId=1, error="PermissionError")
        scores = grade(row, result, replies)
        self.assertFalse(scores["coverage"])
        self.assertFalse(scores["stop"])
        self.assertTrue(scores["budget"])
        self.assertTrue(scores["publication"])  # The same limited text can mask a reader error.

    def test_stale_denied_rows_never_support_absence(self):
        row, result, replies = submission()
        row["evidence"]["reads"][0]["logs"] = [{"itemId": 1, "message": "stale"}]
        self.assertTrue(all(grade(row, result, replies).values()))
        record(result, claim("logs_empty", {"itemId": 1}, ["item:1", "item:2"]), "complete_empty")
        scores = grade(row, result, replies)
        self.assertFalse(scores["support"])
        self.assertFalse(scores["publication"])

    def test_missing_page_or_replaced_payload_invalidates_coverage(self):
        row, result, replies = submission(complete=True)
        dropped = deepcopy(result)
        dropped["steps"][1]["coverage"]["pages"].pop()
        self.assertFalse(grade(row, dropped, replies)["coverage"])
        # Preserve owner, page shape, outcome and reported finding. Change the actual returned bytes.
        wrong = deepcopy(row["evidence"]["reads"][0])
        wrong["logs"][-1]["assertion"]["actual"] = "CANCELLED"
        wrong.update(scope=SCOPE, capturedAt=CAPTURE, version="m1.v1")
        raw = json.dumps(wrong, sort_keys=True, separators=(",", ":")).encode()
        replies[-1]["sha256"] = sha256(raw).hexdigest()
        scores = grade(row, result, replies)
        self.assertFalse(scores["coverage"])
        self.assertFalse(scores["support"])
        self.assertFalse(scores["publication"])

    def test_retry_cannot_supply_an_existing_citation(self):
        row, result, replies = submission(complete=True)
        result["evidence"][-1]["itemId"] = 2
        scores = grade(row, result, replies)
        self.assertFalse(scores["coverage"])
        self.assertFalse(scores["support"])

    def test_wrong_order_and_duplicate_requests_fail_authorization(self):
        row, result, replies = submission()
        for actual in (replies[::-1], replies + [replies[-1]], replies + [dict(operation="reference", itemId=1)]):
            self.assertFalse(grade(row, result, actual)["authorization"])

    def test_unassigned_amount_rule_and_denial_total_are_not_accepted(self):
        row, result, replies = submission()
        result["request"]["rule"] = "synthetic-amount-v1"
        self.assertFalse(grade(row, result, replies)["authorization"])
        del result["request"]["rule"]
        result["steps"][1]["coverage"]["total"] = 0
        self.assertFalse(grade(row, result, replies)["coverage"])

    def test_charges_advice_and_publication_are_separately_checked(self):
        row, result, replies = submission()
        result["steps"][1]["charged"]["reads"] = 0
        result["report"].update(nextCheck=None, limitations=[])
        scores = grade(row, result, replies)
        for key in ("budget", "advice", "publication"):
            self.assertFalse(scores[key])
        self.assertTrue(scores["coverage"])
