"""Reader and graph unit controls. Process termination is tested separately with PostgreSQL."""

from functools import partial
import json
import unittest

from langgraph.checkpoint.memory import InMemorySaver

from rp_analyzer_agent.adapters.reportportal import RPSource, run
from rp_analyzer_agent.adapters.reportportal.access import Unreadable
from rp_analyzer_agent.adapters.reportportal.durable import DurableReader
from rp_analyzer_agent.investigation import build_graph, initial_state, revalidate_report

from .datasets.dev.m21.fix01 import FIRST, LAST, PREFIX, ROOT
from .datasets.dev.m22.inputs import USERS, sources


class Pause(Exception):
    """A test hook before or after recording one reply."""


class FakeLedger:
    """No durable storage. Exercise the order of reservation, delivery and save."""

    def __init__(self, limit=24):
        self.limit = limit
        self.seconds = 120.0
        self.attempts = []
        self.replies = {}
        self.pause = None

    def left(self):
        return self.limit - len(self.attempts), self.seconds

    def cached(self, path):
        assert path != USERS
        return self.replies.get(path)

    def reserve(self, operation, path, target, page):
        assert self.left()[0] > 0 and self.seconds > 0
        self.attempts.append(dict(path=path, delivered=False, outcome="unknown"))

    def sent(self):
        self.attempts[-1]["delivered"] = True
        if self.pause == ("sent", self.attempts[-1]["path"]):
            raise Pause

    def save(self, outcome, response=None):
        last = self.attempts[-1]
        assert last["outcome"] == "unknown"
        last["outcome"] = outcome
        if last["path"] == USERS:
            assert response is None
        else:
            self.replies[last["path"]] = outcome, response
        if self.pause == ("saved", last["path"]):
            raise Pause


class ReaderRecovery(unittest.TestCase):
    def setUp(self):
        self.cases = sources()
        self.paths = []

    def reader(self, ledger, case="complete", identity="investigation"):
        data = self.cases[case]

        def transport(path, timeout):
            self.assertTrue(0 < timeout <= min(ledger.seconds, 30))
            self.assertEqual(ledger.attempts[-1]["path"], path)
            self.assertEqual(ledger.attempts[-1]["outcome"], "unknown")
            self.paths.append(path)
            return data["responses"][path]

        return RPSource(data["target"], transport=transport, http_limit=ledger.limit,
                        reader_factory=partial(DurableReader, ledger=ledger), investigation_id=identity)

    def test_saved_page_replays_without_a_new_get_but_unknown_consumes_another_slot(self):
        for barrier, reads in (("sent", 2), ("saved", 1)):
            with self.subTest(barrier=barrier):
                self.paths.clear()
                ledger = FakeLedger()
                original = self.reader(ledger)
                original.read("items", 62)
                original.read("logs", 75)
                checkpoint = original.snapshot()
                ledger.pause = barrier, PREFIX
                with self.assertRaises(Pause):
                    original.read("logs", 79)
                self.assertEqual("unknown" if barrier == "sent" else "ok", ledger.attempts[-1]["outcome"])
                ledger.pause = None
                resumed = self.reader(ledger)
                resumed.restore(json.loads(json.dumps(checkpoint)))
                response = resumed.read("logs", 79)
                self.assertEqual(response["logs"][-1]["assertion"]["actual"], "QUEUED")
                self.assertEqual(self.paths.count(PREFIX), reads)
                self.assertEqual(self.paths.count(LAST), 1)
                self.assertEqual(len(ledger.attempts), 16 + 2 * reads)
                self.assertEqual(self.paths, [attempt["path"] for attempt in ledger.attempts])

    def test_redaction_precedes_storage_and_reuse_preserves_the_assertion(self):
        case = self.cases["complete"]["responses"]
        case[USERS]["body"]["apiKey"] = "PRIVATE-CREDENTIAL"
        case[ROOT + "/item/62"]["body"]["name"] = "PRIVATE-NAME"
        case[PREFIX]["body"]["content"][0]["message"] = "PRIVATE-ORDINARY"
        case[LAST]["body"]["content"][0]["attachment"] = "PRIVATE-BINARY"
        ledger = FakeLedger()
        original = self.reader(ledger)
        state = run(original)["investigation"]
        self.assertEqual(state["report"]["facts"], ["attempt_failed", "status_mismatch"])
        self.assertEqual(state["claims"][-1]["support"][-1], "log:910")
        stored = json.dumps([ledger.replies, original.snapshot(), state])
        self.assertNotIn("PRIVATE-", stored)
        self.assertNotIn('"message"', stored)
        self.assertNotIn(USERS, ledger.replies)
        self.assertNotIn("reader_state", state)
        self.assertEqual(len(self.paths), 19)

    def test_current_identity_does_not_come_from_the_page_cache(self):
        ledger = FakeLedger()
        original = self.reader(ledger)
        state = run(original)["investigation"]
        self.cases["complete"]["responses"][USERS]["status"] = 503
        resumed = self.reader(ledger)
        resumed.restore(original.snapshot())
        resumed.recheck_publication_access()
        self.assertEqual("unavailable", resumed.access_failure)
        self.assertEqual(self.paths[-1], USERS)
        self.assertEqual(len(self.paths), 20)
        reviewed = revalidate_report(state, source=resumed)
        self.assertEqual(reviewed["report"]["stopReason"], "unavailable")
        self.assertFalse(reviewed["evidence"] or reviewed["claims"] or reviewed["decisions"])
        self.assertEqual(len(self.paths), 20)

    def test_scoped_log_denial_and_global_revocation_remain_distinct_on_replay(self):
        for code in (401, 403):
            with self.subTest(code=code):
                self.cases["complete"]["responses"][FIRST]["status"] = code
                ledger = FakeLedger()
                original = self.reader(ledger)
                original.read("items", 62)
                checkpoint = original.snapshot()
                self.assertEqual("denied", original.read("logs", 75)["outcome"])
                resumed = self.reader(ledger)
                resumed.restore(checkpoint)
                before = list(self.paths)
                self.assertEqual("denied", resumed.read("logs", 75)["outcome"])
                self.assertEqual(before, self.paths)
                self.assertEqual(code == 403, 75 in resumed.denied_owners)
                if code == 401:
                    self.assertEqual("denied", resumed.access_failure)
                    with self.assertRaises(PermissionError):
                        resumed.read("logs", 79)
                else:
                    self.assertIsNone(resumed.access_failure)
                    self.assertEqual(21, resumed.read("logs", 79)["total"])

    def test_persisted_balance_and_time_bound_every_send(self):
        ledger = FakeLedger(18)
        state = run(self.reader(ledger))["investigation"]
        self.assertEqual(state["report"]["stopReason"], "budget_exhausted")
        self.assertEqual(state["steps"][2]["coverage"]["returned"], 20)
        self.assertNotIn(LAST, self.paths)
        self.assertEqual(self.paths[-1], USERS)
        self.assertEqual(len(ledger.attempts), 17)
        expired = FakeLedger()
        expired.seconds = 0
        self.assertEqual("timeout", self.reader(expired).read("items", 62)["outcome"])
        self.assertEqual([], expired.attempts)

    def test_checkpoint_carries_prior_owner_across_graph_instances(self):
        for case in ("distinct", "shared"):
            with self.subTest(case=case):
                self.paths.clear()
                ledger, saver = FakeLedger(), InMemorySaver()
                config = {"configurable": {"thread_id": case}}
                charges = []
                original = self.reader(ledger, case)
                graph = build_graph(original.request, evidence_source=original, limits=original.limits,
                                    checkpointer=saver, before_read=lambda *step: charges.append(step))
                graph.invoke(initial_state(original.request, original.limits), config,
                             interrupt_after=["perform_check"], durability="sync")
                graph.invoke(None, config, interrupt_after=["perform_check"], durability="sync")
                checkpoint = graph.get_state(config).values
                self.assertEqual(checkpoint["reader_state"]["log_owners"], [[7441, 75]])
                self.assertNotIn("message", json.dumps(checkpoint))
                with self.assertRaises(Unreadable):
                    self.reader(ledger, case, "different").restore(checkpoint["reader_state"])

                with self.assertRaises(Unreadable):
                    self.reader(ledger, "peer").restore(checkpoint["reader_state"])
                resumed = self.reader(ledger, case)
                resumed.recheck_resume_access()
                resumed.restore(checkpoint["reader_state"])
                graph = build_graph(resumed.request, evidence_source=resumed, limits=resumed.limits,
                                    checkpointer=saver, before_read=lambda *step: charges.append(step))
                state = graph.invoke(None, config, durability="sync")
                self.assertEqual(charges, [(1, "items", 62), (2, "logs", 75), (3, "logs", 79)])
                self.assertEqual(1, self.paths.count(FIRST))
                self.assertEqual(1, self.paths.count(PREFIX))
                self.assertEqual(case == "distinct", LAST in self.paths)
                self.assertEqual(case == "distinct", "status_mismatch" in state["report"]["facts"])
                self.assertEqual(case == "shared", state["report"]["stopReason"] == "conflict")
                self.assertEqual(state, revalidate_report(graph.get_state(config).values, source=resumed))

    def test_pending_report_loses_only_the_uncited_query(self):
        ledger = FakeLedger()
        original = self.reader(ledger)
        state = run(original)["investigation"]
        state["steps"][2]["refs"].remove("log:910")
        reviewed = revalidate_report(state, source=original)
        self.assertEqual(reviewed["report"]["facts"], ["attempt_failed"])
        self.assertEqual(reviewed["report"]["stopReason"], "evidence_gap")
        self.assertEqual(reviewed["steps"][1]["outcome"], "empty")
        self.assertEqual(reviewed["steps"][2]["refs"], [])
        self.assertNotIn("QUEUED", json.dumps(reviewed))
        self.assertEqual(len(self.paths), 19)
