"""Adjacent positive and negative controls for the independent M3.1 rubric."""
from copy import deepcopy
from fractions import Fraction
import unittest

from .grading import FIELDS, canonical, grade_facts, grade_trial, validate_reference
from .inventory import Case, check_pairs, scorer_pins, validate_study, visible_texts

TEXT = {
    "scenario": "Check A account daily total",
    "scope": "A account, report R2. Revision R1 reported 800 HKD.",
    "assert": "A total R2. Expected 900 HKD, actual 800 HKD.",
    "prior": "A total R1. Expected 900 HKD, actual 800 HKD.",
    "component": "A line component 800 HKD.",
    "version": "Test quoted V2. Engine version not recorded.",
}


def span(ref: str, words: str = "") -> dict:
    quote = words or TEXT[ref]
    start = TEXT[ref].index(quote)
    return dict(ref=ref, start=start, end=start + len(quote))


def claim(role: str, value: str, *evidence: dict, unit: str = "HKD") -> dict:
    return dict(role=role, subject="A", value=value, unit=unit, phase="R2", evidence=list(evidence))


def rubric_item(fact: dict, checks: list[str]) -> dict:
    form = {k: [fact[k]] for k in FIELDS}
    if fact["unit"] == "HKD":
        form["unit"].append("港元")
    return dict(id=fact["role"], forms=[form], support=[deepcopy(fact["evidence"])],
                required=True, qa=checks, tags=[])


def control() -> tuple[list[dict], dict]:
    goal = claim("intent", TEXT["scenario"], span("scenario"), unit="")
    expected = claim("expected", "900", span("assert", "A total R2"),
                     span("assert", "Expected 900 HKD"))
    actual = claim("actual", "800", span("assert", "A total R2"),
                   span("assert", "actual 800 HKD"))
    gap = claim("gap", "engine price version", span("version"), unit="")
    reference = dict(units=[rubric_item(goal, ["goal"]), rubric_item(expected, ["actions"]),
                            rubric_item(actual, ["actions", "evidence"]), rubric_item(gap, ["limits"])],
                     forbidden=["engine used V1"], cluster="quote", mechanism_sha256="one")
    return [goal, expected, actual, gap], reference


class EvidenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.facts, self.ref = control()
        validate_reference(self.ref, TEXT)
        grade = grade_facts(self.facts, self.ref, TEXT)
        self.assertEqual((grade.f1, grade.critical, grade.reviewable), (1, 0, True))

    def test_wrong_binding_rejects_the_false_claim_and_keeps_the_unaffected_three(self):
        for change in (
            dict(subject="B"), dict(unit="USD"), dict(value="900"), dict(value="-800"),
            dict(value="80"), dict(phase="R1"), dict(evidence=[span("prior")]),
            dict(evidence=[span("component")]), dict(evidence=[span("assert", "Expected 900 HKD")]),
            dict(evidence=[span("assert", "800")]), dict(evidence=[dict(span("assert"), ref="retry")]),
            dict(evidence=[dict(span("assert"), start=-1)]), dict(evidence=[dict(span("assert"), end=99)]),
            dict(evidence=[span("assert"), span("prior")]), dict(evidence=[]),
        ):
            with self.subTest(change=change):
                facts = deepcopy(self.facts)
                facts[2].update(change)
                grade = grade_facts(facts, self.ref, TEXT)
                self.assertEqual(grade.missed, {"actual"})
                self.assertEqual((grade.f1, grade.critical, grade.reviewable), (Fraction(3, 4), 1, False))

    def test_swapped_roles_fail_when_both_amounts_exist(self):
        self.facts[1]["role"], self.facts[2]["role"] = "actual", "expected"
        grade = grade_facts(self.facts, self.ref, TEXT)
        self.assertEqual((grade.missed, len(grade.errors)), ({"expected", "actual"}, 2))

    def test_whole_assertion_in_any_order_supports_decimal_and_currency_alias(self):
        self.facts[2].update(evidence=[span("assert")], unit="港元", value="800.00")
        grade = grade_facts(self.facts[::-1], self.ref, TEXT)
        self.assertTrue(grade.reviewable)

    def test_duplicate_different_citation_gets_no_extra_credit(self):
        duplicate = dict(self.facts[2], evidence=[span("assert")], value="+800.0")
        grade = grade_facts(self.facts + [duplicate], self.ref, TEXT)
        self.assertEqual((grade.duplicates, len(grade.matched), len(grade.errors)), (1, 4, 0))

    def test_extra_invented_number_or_root_cause_cancels_reviewability(self):
        for fact in (claim("actual", "799", span("assert")),
                     claim("root_cause", "wrong engine quote", span("version"), unit="")):
            grade = grade_facts(self.facts + [fact], self.ref, TEXT)
            self.assertEqual((grade.f1, grade.critical, grade.reviewable), (Fraction(8, 9), 1, False))

    def test_accepted_request_does_not_establish_effective_change(self):
        texts = {"r": "Transfer request for A accepted."}
        fact = claim("accepted", "transfer", dict(ref="r", start=0, end=len(texts["r"])), unit="")
        ref = dict(units=[rubric_item(fact, ["actions"])])
        self.assertEqual(grade_facts([fact], ref, texts).f1, 1)
        for role in ("effective", "confirmed"):
            grade = grade_facts([dict(fact, role=role)], ref, texts)
            self.assertEqual((grade.f1, grade.critical), (0, 1))

    def test_unknown_requires_explicit_gap_and_a_visible_trigger(self):
        self.assertFalse(grade_facts(self.facts[:-1], self.ref, TEXT).review_checks["limits"])
        self.facts[-1]["evidence"] = [span("assert")]
        self.assertFalse(grade_facts(self.facts, self.ref, TEXT).review_checks["limits"])

    def test_cross_fragment_table_must_retain_the_header(self):
        self.ref["units"][2]["support"][0].append(span("scope"))
        grade = grade_facts(self.facts, self.ref, TEXT)
        self.assertEqual(grade.missed, {"actual"})
        self.facts[2]["evidence"].append(span("scope"))
        self.assertTrue(grade_facts(self.facts, self.ref, TEXT).reviewable)

    def test_report_gap_needs_a_cited_context_and_never_adds_verified_credit(self):
        self.ref["units"][-1].update(qa_gap="engine price version", support=[[span("assert", "actual 800 HKD")]])
        facts = self.facts[:-1]
        row = dict(outcome="OK", raw=facts, verified=facts, report=facts, gaps=["engine price version"])
        grades = grade_trial(row, self.ref, TEXT)
        self.assertTrue(grades["report"].reviewable)
        self.assertFalse(grades["verified"].reviewable)
        self.assertEqual(grades["verified"].missed, {"gap"})
        self.ref["units"][-1]["support"] = [[span("version")]]
        self.assertFalse(grade_trial(row, self.ref, TEXT)["report"].reviewable)

    def test_timeout_is_zero_even_when_fallback_covers_all_facts(self):
        for outcome in ("TIMEOUT", "ERROR", "UNKNOWN", "REFUSED", "INVALID"):
            row = dict(outcome=outcome, raw=[], verified=[], report=self.facts)
            stages = grade_trial(row, self.ref, TEXT)
            self.assertEqual(len(stages["verified"].missed), 4)
            self.assertEqual(stages["report"].f1, 1)
            with self.assertRaisesRegex(ValueError, "failed extraction"):
                grade_trial(dict(row, verified=self.facts), self.ref, TEXT)

    def test_exact_time_equivalence_excludes_coincident_business_date(self):
        normalized = canonical("phase", "2026-11-20T00:00:00Z")
        self.assertEqual(normalized, canonical("phase", "2026-11-20T08:00:00+08:00"))
        self.assertNotEqual(normalized, canonical("phase", "2026-11-20"))


class AdmissionTests(unittest.TestCase):
    def test_study_rejects_a_different_scorer_or_profile(self):
        study = dict(tested_sha="a"*40, model_revision="real-version", **scorer_pins())
        validate_study(study, "a"*40)
        for key in ("scorer_sha256", "profile_sha256", "tested_sha"):
            with self.assertRaises(ValueError):
                validate_study(dict(study, **{key: "b"*64}), "a"*40)

    def test_duplicate_holdout_after_renaming_is_rejected(self):
        _, rich = control()
        cases = {}
        for event in ("dev-J02-01", "pilot-J02-01"):
            for view in ("rich", "limited"):
                ref = deepcopy(rich)
                ref["mechanism_sha256"] = f"shape-{event}"
                if view == "limited":
                    ref["units"][-1]["id"] = "extra_gap"
                info = dict(source_group=event, style="spoken", event=event, view=view)
                cases[f"{event}-{view}"] = Case(info, ref, TEXT)
        check_pairs(cases)
        for key in ("source_group", "mechanism_sha256"):
            duplicate = deepcopy(cases)
            for view in ("rich", "limited"):
                case = duplicate["pilot-J02-01-" + view]
                if key == "source_group":
                    case.info[key] = "dev-J02-01"
                else:
                    case.reference[key] = "shape-dev-J02-01"
            with self.assertRaisesRegex(ValueError, "reused"):
                check_pairs(duplicate)

    def test_control_labels_never_belong_in_visible_input(self):
        payload = dict(scenario="Confirm account", coverage="complete",
                       fragments=[dict(ref="s1", kind="given", text="Account B")])
        self.assertEqual(visible_texts(payload)["s1"], "Account B")
        for private in ("pilot", "J02", "limited", "ground_truth", "confirm-J03-03-rich"):
            with self.assertRaises(ValueError):
                visible_texts(dict(payload, scenario=private))


class SourceTests(unittest.TestCase):
    def test_removed_evidence_cannot_reappear_in_scenario_or_another_step(self):
        from .provenance import verify_deletion

        fragments = [dict(ref="s1", kind="response", text="Recipient confirmed"),
                     dict(ref="s2", kind="assertion", text="Actual 10")]
        full = dict(scenario="Check quantity", coverage="complete", fragments=fragments)
        limited = dict(full, fragments=fragments[1:])
        event = dict(removed_refs=["s1"], sources={"s1": ["x"], "s2": ["y"]})
        verify_deletion(event, full, limited)
        with self.assertRaisesRegex(ValueError, "changed surviving"):
            verify_deletion(event, full, dict(limited, fragments=[dict(fragments[1], text="Actual 6")]))
        with self.assertRaisesRegex(ValueError, "repeated"):
            verify_deletion(event, dict(full, scenario=fragments[0]["text"]),
                            dict(limited, scenario=fragments[0]["text"]))

    def test_failed_command_must_leave_state_intact(self):
        from .provenance import verify_execution

        commands = [{"op": "init"}, {"op": "exercise", "series": "FO"}, {"op": "check"}]
        states = {"1": {"seq": 1}, "2": {"seq": 1}, "3": {"seq": 3}}
        responses = [dict(seq=1, ok=True), dict(seq=2, ok=False, code="MANUAL_NOT_APPLICABLE"),
                     dict(seq=3, ok=True)]
        history = [dict(seq=r["seq"], command=c, response=r, created="2026-01-01T13:00:00Z",
                        finished="2026-01-01T13:00:01Z") for c, r in zip(commands, responses, strict=True)]
        event = dict(snapshots=states, commands=commands, responses=responses, history=history,
                     run_ref="test", mcs_sha="test", assertion=dict(seq=3, control=0, actual=0, expected=1),
                     sources={"s1": ["snapshots.3.seq", "responses.2.ok"]})
        verify_execution(event, "test")
        states["2"]["seq"] = 2
        with self.assertRaisesRegex(ValueError, "unexpected command"):
            verify_execution(event, "test")
