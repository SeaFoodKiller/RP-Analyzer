"""Inspect one real native checkpoint thread and its report in the disposable M2.2 database."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from ..evals.datasets.dev.m21.fix01 import LAST, PREFIX, ROOT
from ..evals.datasets.dev.m22.inputs import USERS, sources
from ..evals.m22_process import connect, run


def inspect_bytes(value):
    """Scan JSON fields as strings and native bytea values directly, before any escaping."""
    if isinstance(value, dict):
        for key, field in value.items():
            yield from inspect_bytes(key)
            yield from inspect_bytes(field)
    elif isinstance(value, (tuple, list)):
        for field in value:
            yield from inspect_bytes(field)
    elif isinstance(value, str):
        yield value.encode()
    elif isinstance(value, (bytes, bytearray, memoryview)):
        yield bytes(value)


class CheckpointPrivacy(unittest.TestCase):
    def test_no_raw_messages_identity_details_or_credentials_in_storage_or_delivery(self):
        from psycopg import sql

        case = sources()["complete"]
        prefix = uuid4().hex
        markers = {field: prefix + field for field in ("identity", "credential", "name", "text", "attachment")}
        replies = case["responses"]
        replies[USERS]["body"].update(email=markers["identity"], accessToken=markers["credential"])
        replies[ROOT + "/item/62"]["body"]["name"] = markers["name"]
        replies[PREFIX]["body"]["content"][0]["message"] = markers["text"]
        assertion = replies[LAST]["body"]["content"][0]
        assertion["attachment"] = markers["attachment"]
        # A distinctive but semantically identical JSON key distinguishes raw text from parsed fields.
        assertion["message"] = assertion["message"].replace("assertion", r"asse\u0072tion")
        markers["assertion encoding"] = r"\u0072tion"
        self.assertEqual(json.loads(assertion["message"])["assertion"]["actual"], "QUEUED")
        self.assertTrue(all(any(marker.encode() in raw for raw in inspect_bytes(case)) for marker in markers.values()))
        markers["database password"] = os.environ["PGPASSWORD"]

        def inspect(surface, value):
            for raw in inspect_bytes(value):
                for label, marker in markers.items():
                    self.assertFalse(marker.encode() in raw, f"{label} leaked into {surface}")

        key = uuid4().hex
        with TemporaryDirectory(prefix="impl-privacy-") as folder:
            directory = Path(folder)
            published = run(directory, key, case, observer="local")
            self.assertEqual(published["status"], "committed")
            viewed = run(directory, key, case, operation="view", observer="local")
            self.assertEqual(viewed["status"], "returned")
            self.assertEqual(published["report_id"], viewed["report_id"])
            inspect("worker reply", [published, viewed])
            self.assertEqual(published["result"]["report"]["facts"], ["attempt_failed", "status_mismatch"])
            self.assertEqual(published["result"], viewed["result"])
            files = list(directory.glob("*.jsonl"))
            self.assertEqual(len(files), 4)
            calls = 0
            for path in files:
                raw = path.read_bytes()
                self.assertTrue(raw)
                inspect("simulated origin and events", raw)
                if not path.name.endswith(".events.jsonl"):
                    calls += len(raw.splitlines())
            self.assertEqual(calls, 20)

        job = published["job"]
        counts = {}
        with connect() as db:
            for table, expected in (("jobs", 1), ("actions", 3), ("attempts", 19), ("reports", 1), ("views", 1)):
                query = sql.SQL("SELECT * FROM {} WHERE job=%s AND revision=1").format(sql.Identifier(table))
                rows = db.execute(query, (job,)).fetchall()
                counts[table] = len(rows)
                self.assertEqual(len(rows), expected)
                inspect(table, rows)
                if table == "attempts":
                    identity = [row for row in rows if row["operation"] == "identity"]
                    self.assertEqual(len(identity), 10)
                    self.assertTrue(all(row["response"] is None for row in identity))
                    self.assertFalse(any(b"message" in raw for raw in inspect_bytes(rows)))
            for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
                query = sql.SQL("SELECT * FROM {} WHERE thread_id LIKE %s").format(sql.Identifier(table))
                rows = db.execute(query, (job + ":1:%",)).fetchall()
                counts[table] = len(rows)
                self.assertGreater(len(rows), 0)
                inspect(table, rows)
                if table != "checkpoints":
                    blobs = [bytes(row["blob"]) for row in rows if row["blob"]]
                    self.assertTrue(any(b"QUEUED" in blob for blob in blobs), "Expected binary evidence missing")
        print("M2.2 privacy", job, counts)
