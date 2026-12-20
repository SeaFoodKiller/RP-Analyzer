"""Explicit tests for the disposable recovery database. Run separately from the scored matrix."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from langgraph.checkpoint.postgres import PostgresSaver

from rp_analyzer_agent.recovery.database import Stop, configure, connect, digest, setup
from ..evals.datasets.dev.m22.inputs import sources
from ..evals.m22_process import await_pause, finish, halt, launch, resume, run


class Storage(unittest.TestCase):
    def setUp(self):
        self.db = connect()
        self.addCleanup(self.db.close)
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.key = uuid4().hex
        self.case = sources()["retry_passed"]

    def test_wrong_schema_and_incompatible_migrations_are_not_repaired(self):
        # With an empty database this is also the pre-migration target check.
        with self.db.transaction(force_rollback=True):
            self.db.execute("SET LOCAL search_path TO public")
            with self.assertRaises(Stop):
                setup(self.db)
            self.assertIsNone(self.db.execute("""
                SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname='public' AND c.relname='checkpoints'
            """).fetchone())
        setup(self.db)
        for change in ("ALTER TABLE jobs ADD COLUMN unexpected bigint",
                       "UPDATE recovery_settings SET version='future'",
                       "INSERT INTO checkpoint_migrations VALUES(999)"):
            with self.db.transaction(force_rollback=True):
                self.db.execute(change)
                with self.assertRaises(Stop):
                    setup(self.db)
        setup(self.db)

    def test_drain_pause_then_transfer_keeps_history(self):
        setup(self.db)
        self.addCleanup(configure, self.db, accepting=True, enabled=True)
        done = run(self.folder, self.key, self.case)
        self.assertEqual(done["status"], "committed")
        setup(self.db)
        pending = uuid4().hex
        first = launch(self.folder, pending, self.case, pause="checkpoint", match="items")
        barrier = await_pause(first)
        configure(self.db, accepting=False, enabled=True)
        self.assertEqual(run(self.folder, uuid4().hex, self.case)["status"], "paused")
        configure(self.db, accepting=False, enabled=False)
        resume(first)
        self.assertEqual(finish(first)["status"], "paused")
        self.assertEqual(run(self.folder, pending, self.case, takeover=barrier["generation"])["status"], "paused")
        copy = run(self.folder, self.key, self.case, operation="view")
        self.assertEqual(copy["status"], "returned")
        self.assertEqual(copy["report_id"], done["report_id"])
        self.assertEqual(copy["result"], done["result"])
        configure(self.db, accepting=False, enabled=True)
        second = run(self.folder, pending, self.case, takeover=barrier["generation"])
        self.assertEqual(second["status"], "committed")
        self.assertEqual(second["job"], barrier["job"])

    def test_repeat_crash_before_first_graph_save_does_not_reset_occupied_access(self):
        setup(self.db)
        first = launch(self.folder, self.key, self.case, pause="claimed")
        await_pause(first)
        halt(first)
        second = launch(self.folder, self.key, self.case, takeover=1, pause="saved", match="identity")
        event = await_pause(second)
        halt(second)
        restored = run(self.folder, self.key, self.case, takeover=2)
        self.assertEqual(restored["status"], "committed")
        self.assertEqual(restored["job"], event["job"])
        self.assertEqual(self.db.execute("SELECT used FROM jobs WHERE job=%s", (event["job"],)).fetchone()["used"], 15)

    def test_semantically_stale_but_intact_native_checkpoint_rechecks_inventory(self):
        setup(self.db)
        child = launch(self.folder, self.key, self.case, pause="before_commit")
        event = await_pause(child)
        halt(child)
        job = self.db.execute("SELECT * FROM jobs WHERE job=%s", (event["job"],)).fetchone()
        saver = PostgresSaver(self.db)
        config = dict(configurable=dict(thread_id=job["thread_id"], checkpoint_id=job["checkpoint_id"],
                                        checkpoint_ns=""))
        old = saver.get_tuple(config)
        state = old.checkpoint["channel_values"]
        self.assertIn("logs_empty", state["report"]["facts"])
        self.assertTrue(state["decisions"] and state["evidence"])
        # Model a validly serialized old decision with a withdrawn prerequisite. Exercise
        # semantic validation independently of the corruption guard in the S3 trial.
        state["steps"][0]["outcome"] = "denied"
        channel = old.checkpoint["channel_versions"]["steps"]
        old.checkpoint["channel_versions"]["steps"] = saver.get_next_version(channel, None)
        saver.put(config, old.checkpoint, old.metadata, {"steps": old.checkpoint["channel_versions"]["steps"]})
        binding = {k: old.metadata[k] for k in ("job", "revision", "generation", "version", "snapshot", "policy")}
        checksum = digest([binding, old.metadata["step"], old.checkpoint])
        self.db.execute("UPDATE jobs SET checkpoint_hash=%s WHERE job=%s", (checksum, event["job"]))
        reply = run(self.folder, self.key, self.case, takeover=event["generation"])
        self.assertEqual(reply["status"], "committed")
        result = reply["result"]
        self.assertFalse(result["report"]["facts"] or result["claims"] or result["decisions"] or result["evidence"])
        self.assertNotEqual(result["report"]["stopReason"], "complete")
        self.assertNotIn("logs_empty", str(result))
