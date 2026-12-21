"""Offline counterexamples for the explicit research process."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from rp_analyzer_agent.service import supplement
from rp_analyzer_agent.understanding import provider
from rp_analyzer_agent.understanding.contract import Visible, digest
from .dispatch import Dispatch, projection


def demo() -> Visible:
    lines = ["2026-09-11 IF give-up", "08:00 G6 request accepted PENDING.",
             "09:00 G6 expected ACCEPTED, actual PENDING.", "09:30 GIVE_RECEIPT G6 ACCEPTED."]
    return Visible(scenario="Check status", coverage="complete", fragments=[
        dict(ref=f"s{i}", kind="log", text=t) for i, t in enumerate(lines, 1)])


def probe(arm: str, **extra):
    visible = demo()
    stages = {}
    project = SimpleNamespace(environment="m32", lab_mode="replay_service", fixture_mode=False,
                              domain_digest=supplement.lab.PACK_DIGEST if arm in supplement.PACKED else None,
                              project="clearing-lab")
    result = supplement.run(visible, project, "original", "single", dict(arm=arm, **extra), stages)
    return result[0], stages


class KnowledgeTests(unittest.TestCase):
    def test_only_reviewed_text_changes(self):
        v, blind, empty = projection(demo().model_dump(), "C0")
        paired, prompt, pack = projection(demo().model_dump(), "C")
        self.assertEqual(v, paired)
        self.assertEqual(blind[:-2], prompt[:len(blind)-2])
        self.assertEqual(empty, digest({}))
        self.assertNotEqual(pack, empty)
        self.assertNotIn("GU-02", blind)
        self.assertIn("GU-02", prompt)

    def test_no_catalog_reads_or_citations_when_disabled(self):
        with patch.object(supplement.lab, "select_rules", side_effect=AssertionError):
            records, stages = probe("B0")
        self.assertTrue(records)
        self.assertTrue(all("rule" not in row for row in records + stages["raw"]))

    def test_wrong_clause_cannot_satisfy_required_identifier(self):
        expected, _ = probe("B")
        self.assertIn("GU-02", {r["rule"] for r in expected})
        for arm in ("Drop", "Swap"):
            result, _ = probe(arm)
            self.assertNotIn("GU-02", {r["rule"] for r in result})
            self.assertIn("GU-01", {r["rule"] for r in result})

    def test_cannot_rebind_blind_proposal_to_wrong_snapshot_or_rules(self):
        with self.assertRaises(ValueError):
            probe("Cblind", visible_digest="wrong")
        with self.assertRaises(ValueError):
            probe("Cblind", visible_digest=digest(demo().model_dump()), rules_digest="wrong")

    def test_no_answer_keeps_control(self):
        view = demo()
        result, stages = probe("Cblind", visible_digest=digest(view.model_dump()), rules_digest=digest({}),
                               meter={"outcome": "INVALID", "template_digest": digest("template")}, raw=[])
        self.assertEqual(result, probe("B")[0])
        self.assertEqual(stages["added"], [])

    def test_unreadable_context_not_exported(self):
        for state in ("denied", "partial", "invalid"):
            with self.assertRaises(ValueError):
                projection(demo().model_copy(update={"coverage": state}).model_dump(), "C")


class JournalTests(unittest.TestCase):
    def test_ambiguous_reservation_and_halt_cannot_send(self):
        with TemporaryDirectory() as root:
            base = Path(root)
            stream = Dispatch(base, "study", {"demo": demo().model_dump()}, "fixture")
            view, text, rules = projection(demo().model_dump(), "C0")
            with patch.object(provider, "prompt", lambda value: value):
                body = provider.request_body(text, view)
                item = dict(arm="C0", rep=1, example="demo", request_digest=digest(body),
                            rules_digest=rules, visible_digest=digest(view.model_dump()),
                            template_digest=digest(text))
                def fake(visible, template, key, reserve):
                    reserve()
                    return provider.empty_receipt() | dict(calls=1, outcome="UNKNOWN", halt=True, http_status=None,
                                                           request_sha256=digest(body), reason="delivery_unknown")
                with patch.object(provider, "generate", side_effect=fake) as mock:
                    stream.record(item)
                    self.assertTrue(stream.stopped.exists())
                    stream.record(item | {"rep": 2})
                    self.assertEqual(mock.call_count, 1)
                    self.assertIn("delivery_unknown", json.loads(stream.stopped.read_text()).values())
                    with self.assertRaises(ValueError):
                        stream.record(item)
                    self.assertEqual(mock.call_count, 1)
