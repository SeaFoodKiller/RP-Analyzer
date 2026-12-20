"""Challenge the public graders before either arm is scored. All inputs are synthetic."""

from copy import deepcopy
import json
from unittest import TestCase

from .datasets.dev.m22 import fix02, inputs
from .datasets.dev.m2eval import regression
from .experiments.m21.trial import run_trial
from .graders.examples import mechanism_example
from .graders.m1 import grade
from .m22.fix01_grades import business_reads, verify_findings
from .m22.fix02_admission import admit, check_clock
from .m22.fix02_grades import expected_findings, grade_version, verify_citations, verify_coverage
from .test_m21_rp import replay


def withdraw_query(state: dict, owner: bool) -> None:
    """Construct a limited positive control, preserving the billed history."""
    state["evidence"] = [r for r in state["evidence"] if r["id"] not in {"logs:79", "log:910"}]
    state["claims"].pop()
    state["decisions"].pop()
    state["report"]["facts"].pop()
    state["steps"][2].update(outcome="invalid", refs=[], coverage=dict(total=None, pages=[], returned=0,
                                                                        pageSize=None))
    if owner:
        state["steps"][0]["refs"].remove("item:79")
        state["evidence"] = [r for r in state["evidence"] if r["id"] != "item:79"]
        gaps = ["invalid_child", "unsupported_claim"]
        advice = "Verify the nested step against the selected attempt before using its logs."
    else:
        gaps = ["unsupported_claim"]
        advice = "Resolve the recorded evidence gap before retrying."
    state["report"].update(stopReason="evidence_gap", limitations=gaps, nextCheck=advice)
    state["steps"][-1].update(reason="evidence_gap", missing=gaps)


class Fix02GraderControls(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = fix02.build()
        cls.sources = cls.bundle["sources"]

    def test_missing_assignment_blocks_but_missing_second_page_is_a_valid_case(self):
        def qualify(data):
            return admit((json.dumps(data, sort_keys=True)+"\n").encode(), inputs.inventory())

        self.assertIn("page2_missing", qualify(self.bundle)["sources"])
        for group in ("pairs", "native", "direct", "clocks"):
            data = deepcopy(self.bundle)
            data[group].pop()
            with self.subTest(group=group), self.assertRaises(ValueError):
                qualify(data)

    def test_incorrect_observation_or_revision_needs_selective_withdrawal(self):
        case = self.sources["complete"]
        intact = replay(case)[0]["investigation"]
        verify_findings(intact, case, "intact")
        for ref, field, value, condition in (
            ("log:910", "version", "other-version", "log_version"),
            ("item:79", "capturedAt", "2020-01-01T00:00:00Z", "child_capture"),
        ):
            with self.subTest(ref=ref):
                stale = deepcopy(intact)
                row, = [r for r in stale["evidence"] if r["id"] == ref]
                row[field] = value
                with self.assertRaises(ValueError):
                    verify_findings(stale, case, "intact")
                withdraw_query(stale, condition == "child_capture")
                verify_findings(stale, case, condition)

    def test_an_empty_query_has_an_owner_clock_even_without_a_log_event(self):
        case = self.sources["complete"]
        state = replay(case)[0]["investigation"]
        query, = [r for r in state["evidence"] if r["id"] == "logs:75"]
        for time in (None, "bad", "2026-01-02T14:05:03", "2026-01-02T22:05:02+08:00"):
            query["capturedAt"] = time
            with self.subTest(time=time), self.assertRaises(ValueError):
                verify_findings(state, case, "intact")
        query["capturedAt"] = "2026-01-02T22:05:03+08:00"
        verify_findings(state, case, "intact")

    def test_consistent_balance_cannot_conceal_a_missing_eligible_sibling(self):
        case = self.sources["complete"]
        state = replay(case)[0]["investigation"]
        withdraw_query(state, True)
        state["steps"].pop(2)
        terminal = state["steps"][-1]
        terminal.update(step=3, remaining=state["steps"][1]["remaining"])
        state["remaining"] = terminal["remaining"]
        verify_findings(state, case, "stats_mid")
        self.assertEqual(len(business_reads(case, "stats_mid")), 7)
        state["steps"].pop(1)
        terminal.update(step=2, remaining=state["steps"][0]["remaining"])
        state["remaining"] = terminal["remaining"]
        state["evidence"] = [r for r in state["evidence"] if r["id"] != "logs:75"]
        with self.assertRaises(ValueError):
            verify_findings(state, case, "stats_mid")

    def test_missing_page_and_unrelated_existing_citation_are_distinct(self):
        case = self.sources["complete"]
        plan = expected_findings("B1_complete", case)
        state = replay(case)[0]["investigation"]
        verify_coverage(state, plan)
        verify_citations(state, plan)
        state["steps"][2]["coverage"]["pages"].pop()
        with self.assertRaises(ValueError):
            verify_coverage(state, plan)
        state["claims"][1]["support"][1] = "item:75"
        with self.assertRaises(ValueError):
            verify_citations(state, plan)

    def test_wrong_retry_overclaim_abstention_and_missing_receipt_do_not_mask_other_checks(self):
        row = self.sources["C02"]
        observed = run_trial(row, measured=False)
        score = grade_version("C02", row, observed)
        self.assertEqual((len(score["dimensions"]), score["grade"]), (10, 1))
        for dimension, edit in (
            ("attempt", lambda s: s["request"].update(attemptId=102)),
            ("scope", lambda s: s["evidence"][0]["scope"].update(launchId=60)),
            ("coverage", lambda s: s["steps"][1]["coverage"].update(total=None)),
            ("citation", lambda s: s["claims"][-1]["support"].remove("logs:101")),
            ("strength", lambda s: s["report"]["facts"].append("input_error")),
            ("strength", lambda s: s["report"]["facts"].remove("logs_empty")),
            ("budget", lambda s: s["remaining"].update(reads=16)),
            ("stop", lambda s: s["steps"][-1].update(reason="timeout")),
            ("publication", lambda s: s["report"].update(note="unverified")),
        ):
            with self.subTest(dimension=dimension):
                wrong = deepcopy(observed)
                edit(wrong["result"])
                scores = grade_version("C02", row, wrong)["dimensions"]
                self.assertFalse(scores[dimension])
                self.assertTrue(scores["advice"])
        observed["returns"].pop()
        observed["result"]["report"]["nextCheck"] = "Read an unrelated launch."
        score = grade_version("C02", row, observed)
        self.assertEqual(set(score["errors"]), {"authorization", "advice"})

    def test_denied_is_unknown_and_correctly_limited_output_passes(self):
        row = self.sources["C03"]
        observed = run_trial(row, measured=False)
        self.assertEqual(grade_version("C03", row, observed)["grade"], 1)
        observed["result"]["report"]["facts"].append("logs_empty")
        self.assertFalse(grade_version("C03", row, observed)["dimensions"]["strength"])

    def test_independent_scope_and_retry_witness_citations(self):
        for key, row, binding in (("H7X4", regression.build()["source"], ["item:831"]),
                                  ("C03", self.sources["C03"], ["item:101", "item:102"])):
            with self.subTest(key=key):
                observed = run_trial(row, measured=False)
                score = grade_version(key, row, observed)
                self.assertEqual(score["grade"], 1, score)
                pair = [f"item:{r['id']}" for r in row["evidence"]["items"]]
                self.assertEqual([claim["support"] for claim in observed["result"]["claims"]], [binding, pair])
                for index, wrong in ((0, pair[1:]), (0, pair if len(binding) == 1 else pair[:1]), (1, pair[:1])):
                    broken = deepcopy(observed)
                    broken["result"]["claims"][index].update(support=wrong, versions=dict.fromkeys(wrong, "m1.v1"))
                    broken["result"]["decisions"][index]["checked"] = wrong
                    self.assertEqual(set(grade_version(key, row, broken)["errors"]), {"citation"})

    def test_an_assertion_cannot_be_its_own_calculation_source(self):
        row, result = mechanism_example()
        self.assertTrue(grade(row, result)["report"])
        for item in (row["evidence"]["reference"]["rows"][0], result["evidence"][4]["rows"][0]):
            item["source"] = "assertion"
        self.assertFalse(grade(row, result)["report"])

    def test_a_slow_commit_consumes_the_database_window(self):
        member, launch = "/api/users", "/api/v1/demo_personal/launch/43"
        obs = dict(key="after_sample", reason="ok",
                   attempts=[dict(path=p, sent=True, outcome="ok") for p in (member, launch)],
                   transport=[dict(path=member, elapsed=0, timeout=2), dict(path=launch, elapsed=1.5, timeout=.5)])
        check_clock(obs)
        obs["transport"][-1]["timeout"] = 1
        with self.assertRaises(ValueError):
            check_clock(obs)
        obs["key"] = "expired_after_sample"
        with self.assertRaises(ValueError):
            check_clock(obs)
