"""Check public input delivery and the listening source without running Analyzer."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
from secrets import token_hex
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest

from .inputs import DIGEST, PROJECTS, encode, prepare, verify


class PublicSource(unittest.TestCase):
    def setUp(self):
        storage = TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        self.root = Path(storage.name)
        self.bundle = prepare(self.root)

    def test_cold_rebuild_and_missing_view(self):
        prepare(self.root / "second")
        raw = (self.root / "bundle.json").read_bytes()
        self.assertEqual(raw, (self.root / "second/bundle.json").read_bytes())
        self.assertEqual(sha256(raw).hexdigest(), DIGEST)
        for views in self.bundle["projects"].values():
            self.assertEqual(len(views), 31)
            del views["truncated"]
        (self.root / "bundle.json").write_bytes(encode(self.bundle))
        with self.assertRaises(ValueError):
            verify(self.root)

    def test_http_reads_are_journaled_before_the_selected_delay(self):
        keys = {ref: token_hex(16) for reader, ref in PROJECTS.values()}
        server = subprocess.Popen(
            [sys.executable, "-BS", "-m", "test.rp_analyzer_quality.m30.data", "serve", str(self.root)],
            env=keys,
        )
        self.addCleanup(server.wait, 3)
        self.addCleanup(server.terminate)
        ready = self.root / "ready.json"
        self.wait_for(ready)
        port = json.loads(ready.read_bytes())["port"]

        def get(path: str, key: str, timeout: float = 2) -> tuple[int, bytes]:
            conn = HTTPConnection("127.0.0.1", port, timeout=timeout)
            try:
                conn.request("GET", path, headers={"Authorization": "Bearer " + key})
                with conn.getresponse() as reply:
                    return reply.status, reply.read()
            finally:
                conn.close()

        original, other = keys.values()
        launch = "/api/v1/demo_clearing/launch/10562"
        self.assertEqual(get(launch, other)[0], 403)
        self.assertEqual(get(launch, "unregistered")[0], 401)
        self.assertEqual(get(launch, original)[0], 200)
        (self.root / "control.json").write_bytes(encode(dict(scenario="stable", rules=[
            dict(operation="identity", ordinal=1, scenario="revoked"),
            dict(operation="identity", ordinal=2, scenario="identity_timeout"),
        ])))
        self.assertEqual(get("/api/users", original)[0], 403)
        with self.assertRaises(TimeoutError):
            get("/api/users", original, timeout=0.2)
        journal = self.root / "journal.jsonl"
        self.assertIsNone(json.loads(journal.read_bytes().splitlines()[4])["status"])
        with ThreadPoolExecutor(4) as callers:
            reads = list(callers.map(lambda _: get("/api/users", original), range(8)))
        self.assertEqual([status for status, _ in reads], [200] * 8)
        records = journal.read_bytes()
        for key in keys.values():
            self.assertNotIn(key.encode(), records)
        rows = [json.loads(line) for line in records.splitlines()]
        self.assertEqual([row["seq"] for row in rows], list(range(1, 14)))
        self.assertEqual([row["ordinal"] for row in rows[3:]], list(range(1, 11)))
        self.assertEqual(rows[-1]["body_sha256"], sha256(reads[-1][1]).hexdigest())

    def wait_for(self, path: Path):
        deadline = time.monotonic() + 3
        while not path.exists():
            if time.monotonic() >= deadline:
                self.fail("source startup timed out")
            time.sleep(0.01)
