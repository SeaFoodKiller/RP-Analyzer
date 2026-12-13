"""Check delivery of the public response pairs without running the candidate."""

import unittest

from .datasets.dev.m21.fix01 import FIRST, LAST, PREFIX, identity_replies, ownership_cases
from .datasets.dev.m21.inputs import combined_cases


class Fix01Inputs(unittest.TestCase):
    def test_only_one_middle_id_changes_even_with_a_later_duplicate(self):
        cases = ownership_cases()
        self.assertEqual(set(cases), {"distinct", "shared", "distinct_duplicate", "shared_duplicate",
                                      "shared_bad_time", "shared_total", "shared_timeout", "shared_denied"})
        for suffix in ("", "_duplicate"):
            with self.subTest(suffix=suffix):
                separate = cases["distinct" + suffix]
                replies = separate["responses"]
                assertion, = replies[FIRST]["body"]["content"]
                rows = replies[PREFIX]["body"]["content"]
                self.assertNotIn(assertion["id"], {row["id"] for row in rows})
                self.assertNotEqual(assertion["itemId"], rows[8]["itemId"])
                if suffix:
                    self.assertEqual(replies[LAST]["body"]["content"][0]["id"], rows[0]["id"])
                rows[8]["id"] = assertion["id"]
                self.assertEqual(separate, cases["shared" + suffix])

    def test_later_faults_are_present_even_if_the_reader_will_stop_early(self):
        cases = ownership_cases()
        for name in ("shared_bad_time", "shared_total", "shared_duplicate"):
            with self.subTest(name=name):
                modified = cases[name]
                supplied = modified["responses"][LAST]["body"]
                self.assertNotEqual(supplied, cases["shared"]["responses"][LAST]["body"])
                self.assertEqual(len(supplied["content"]), supplied["page"]["totalElements"] - 20)
                modified["responses"][LAST] = cases["shared"]["responses"][LAST]
                self.assertEqual(modified, cases["shared"])

    def test_timeout_retains_a_reply_slot_and_denial_keeps_the_stale_payload(self):
        cases = ownership_cases()
        replies = cases["shared_timeout"]["responses"]
        self.assertEqual(replies[LAST], {"status": None, "body": None})
        replies[LAST] = cases["shared"]["responses"][LAST]
        self.assertEqual(cases["shared_timeout"], cases["shared"])
        cases["shared"]["responses"][PREFIX]["status"] = 403
        self.assertEqual(cases["shared_denied"], cases["shared"])

    def test_identity_faults_keep_the_reader_fixed(self):
        viewer = combined_cases()["complete"]["responses"]["/api/users"]["body"]
        replies = identity_replies()
        self.assertEqual(set(replies), {"401", "403", "503", "timeout", "removed"})
        for code in (401, 403, 503):
            self.assertEqual(replies[str(code)], {"status": code, "body": viewer})
        self.assertEqual(replies["removed"], {"status": 200, "body": viewer | {"assignedProjects": {}}})
        self.assertEqual(replies["timeout"], {"status": None, "body": None})
