"""Public M1-FIX-01 diagnostics. No cases are added to either scored population."""

from copy import deepcopy
from hashlib import sha256
import json
import unittest

from .datasets.dev.closure import fix_inputs
from .datasets.dev.closure.produce import encode
from .graders.m1 import grade
from .graders.support import bound_amount_log
from .protected_contract import grade_protected
from .readiness import DataError
from .rubrics.public import PUBLIC, compared, disputed_reference, expectation
from .source import OfflineSource
from .test_protected_reassessment import qualify_copy


def investigate(row):
    from rp_analyzer_agent.investigation import investigate as run

    source = OfflineSource(deepcopy(row))
    result = run(source.request, limits=source.limits, evidence_source=source)
    return source.calls, json.loads(json.dumps(result))


def snapshot_gap(reason="invalid_snapshot"):
    return compared(None) | {"gaps": [reason], "stop": "evidence_gap"}


def expected(case, edit):
    two = ["items", "logs", "logs"]
    if edit in ("original", "two_retry"):
        return PUBLIC[case]
    if edit in ("two_missing", "two_read_duplicate", "two_denied", "two_partial", "two_hits"):
        reason = {"two_denied": "denied", "two_partial": "partial", "two_hits": "conflict"}
        gap = reason.get(edit, "unavailable")
        return expectation(gaps=(gap,), stop=gap, operations=two)
    if edit == "two_duplicate":
        return expectation(base=[], gaps=("invalid_binding",), stop="invalid_binding", operations=["items"])
    if edit == "two_launch":
        return expectation(gaps=("crossed_launch",), stop="evidence_gap")
    if edit == "two_budget":
        return expectation(gaps=("budget_exhausted",), stop="budget_exhausted")
    if edit == "reference_snapshot":
        return disputed_reference("invalid_snapshot")
    if edit == "trace_snapshot":
        return snapshot_gap()
    if edit in ("trace_unavailable", "trace_denied"):
        gap = edit.split("_")[1]
        return compared(None) | {"gaps": [gap], "stop": gap}
    if edit in ("trace_attempt", "trace_source", "trace_equivalent"):
        return snapshot_gap("invalid_trace")
    return PUBLIC[case] | {"operations": [*two, "reference", "trace"]}


def assessments(row, result, rubric, calls):
    public = grade(row, result, rubric=rubric, physical=calls, diagnostics=True)
    protected = grade_protected(row, result, rubric=rubric, physical=calls)
    return public, protected


class IndependentCoreReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = fix_inputs.build()

    def test_each_control_has_the_expected_targets_facts_gaps_and_advice(self):
        rows = [{"variant": edit, "row": row} for (_, edit), row in self.rows.items()]
        self.assertEqual(len(rows), 50)
        self.assertEqual(sha256(encode(rows)).hexdigest(),
                         "8217d7a2a51bac7716228a7f636ac403e7bac1a95c301d3bc0399e6f43d78964")
        for (case, edit), row in self.rows.items():
            with self.subTest(case=case, edit=edit):
                rubric = expected(case, edit)
                targets = iter([111, 112])
                planned = [(op, next(targets) if op == "logs" else 101) for op in rubric["operations"]]
                calls, result = investigate(row)
                self.assertEqual(planned, calls)
                for score in assessments(row, result, rubric, calls):
                    self.assertIsNone(score["first_error"])
                    self.assertTrue(score["report"])
                    self.assertTrue(all(score["report_checks"].values()))
                    self.assertEqual(score["confirmed"], bool(rubric["cause"]))

    def test_both_targets_required_for_positive_admission(self):
        def replace(row, answer):
            sample = self.rows["K02", edit]
            row["request"] = deepcopy(sample["request"])
            scope = {k: row["request"][k] for k in row["evidence"]["scope"]}
            row["evidence"] = sample["evidence"] | {"scope": scope}
            answer.update(expected("K02", "two"), delta="+50.00", independent_total="125400.00",
                          proof={"side": "test", "field": "unit", "used": "1254.50",
                                 "corrected": "1254.00", "observed": "125450.00",
                                 "replaced": "125400.00", "restored": "125450.00", "currency": "USD"})

        for edit in ("two", "implicit_two_second_reversed"):
            self.assertEqual(len(qualify_copy(replace)[0]), 4)
        for edit in ("two_hits", "two_missing", "two_read_duplicate", "two_partial", "two_denied",
                     "two_duplicate", "two_launch", "two_retry", "two_budget"):
            with self.subTest(edit=edit):
                with self.assertRaises(DataError):
                    qualify_copy(replace)
                if edit != "two_retry":
                    self.assertIsNone(bound_amount_log(self.rows["K02", edit]))

    def test_limited_admission_accepts_an_explicit_gap(self):
        def absent(row, answer):
            sample = self.rows["K02", "two_missing"]
            row["request"] = sample["request"].copy()
            scope = {k: row["request"][k] for k in row["evidence"]["scope"]}
            row["evidence"] = sample["evidence"] | {"scope": scope}
            answer.update(expected("K02", "two_missing"))
            del answer["delta"], answer["independent_total"]

        self.assertEqual(len(qualify_copy(absent, 3)[0]), 4)

    def test_only_an_eligible_unread_child_can_be_queried(self):
        for edit, target in (("two", 111), ("two_retry", 112), ("two_launch", 112), ("two", 101)):
            source = OfflineSource(self.rows["K02", edit])
            source.read("items", 101)
            source.read("logs", 111)
            with self.assertRaises(PermissionError):
                source.read("logs", target)
        for op in ("reference", "trace"):
            source = OfflineSource(self.rows["K02", "two"])
            source.read("items", 101)
            source.read("logs", 111)
            with self.assertRaises(PermissionError):
                source.read(op, 101)

    def test_restored_query_never_borrows_a_citation_or_charge(self):
        from rp_analyzer_agent.investigation.verification import publish_report

        for case in ("K02", "K03"):
            row = self.rows[case, "two"]
            calls, original = investigate(row)
            for change in ({"refs": ["logs:111"]}, {"refs": ["logs:112", "log:521"]},
                           {"refs": ["logs:111", "log:521", "log:521"]},
                           {"charged": {"actions": 0, "reads": 0}}, {"action": "stop"},
                           {"skill": "trace_input"}, {"itemId": 112}, {"outcome": "partial"},
                           {"attemptId": 102}, {"scope": {}}, {"requestId": "unrelated"}):
                with self.subTest(case=case, change=change):
                    restored = deepcopy(original)
                    restored["steps"][1].update(change)
                    before = deepcopy(restored)
                    score = grade(row, restored, rubric=expected(case, "two"), physical=calls)
                    self.assertTrue(score["unsupported"])
                    report = publish_report(restored, [], "complete")
                    self.assertEqual(set(report["facts"]), {"attempt_failed", "retry_status"})
                    self.assertTrue(report["limitations"])
                    self.assertEqual(restored, before)

    def test_trace_refinement_and_advice_are_independently_decided(self):
        for case in ("K02", "K03"):
            row = self.rows[case, "trace_snapshot"]
            calls, original = investigate(row)
            for label in ("invalid_snapshot", "invalid_trace", "mechanism_unverified"):
                for field, value, failed in (
                    ("limitations", ["invalid_snapshot"], None),
                    ("nextCheck", "Ignore the discrepancy.", "advice"),
                    ("stopReason", "complete", "stop"),
                    ("facts", [], "evidence_and_claims"),
                ):
                    with self.subTest(case=case, label=label, field=field):
                        result = deepcopy(original)
                        result["report"][field] = value
                        for score in assessments(row, result, snapshot_gap(label), calls):
                            checks = score["report_checks"]
                            self.assertEqual({k for k in checks if not checks[k]}, {failed} if failed else set())
                            self.assertEqual(score["report"], not failed)
                            if failed == "advice":
                                self.assertEqual(score["first_error"], "wrong_next_check")

    def test_refinement_cannot_run_backward_or_discharge_another_duty(self):
        row = self.rows["K02", "trace_snapshot"]
        calls, result = investigate(row)
        for required, reported in (
            (["invalid_snapshot"], ["invalid_trace"]),
            (["invalid_trace"], []),
            (["invalid_trace"], ["invalid_snapshot", "partial"]),
            (["invalid_trace", "mechanism_unverified"], ["invalid_snapshot"]),
            (["invalid_trace", "mechanism_unverified"], ["invalid_snapshot", "invalid_trace"]),
            (["invalid_snapshot", "invalid_trace"], ["invalid_snapshot"]),
        ):
            result["report"].update(limitations=reported, nextCheck="Ignore the discrepancy.")
            for score in assessments(row, result, snapshot_gap() | {"gaps": required}, calls):
                self.assertEqual(score["first_error"], "wrong_limitation")
                self.assertFalse(score["report_checks"]["advice"])
                self.assertFalse(score["report_checks"]["limitations"])

    def test_snapshot_text_cannot_substitute_for_unobserved_or_unrelated_evidence(self):
        row = self.rows["K02", "trace_snapshot"]
        calls, result = investigate(row)
        rubric = snapshot_gap("invalid_trace")
        for edit in ("original", "trace_attempt", "trace_unavailable", "trace_denied", "trace_source",
                     "reference_snapshot", "trace_equivalent"):
            for score in assessments(self.rows["K02", edit], result, rubric, calls):
                self.assertFalse(score["report"])
        for remove in ("physical", "ref", "value", "matched", "another_defect"):
            sample, observed, log = deepcopy((row, result, calls))
            if remove == "physical":
                log.pop()
            elif remove == "ref":
                observed["steps"][-2]["refs"].clear()
            else:
                trace = sample["evidence"]["trace"]["rows"][0]
                if remove == "value":
                    trace.pop("snapshot")
                elif remove == "matched":
                    trace["snapshot"] = sample["evidence"]["reference"]["rows"][0]["snapshot"]
                else:
                    trace["quantity"] = "0"
                observed["evidence"][-1]["rows"][0] = trace.copy()
            for score in assessments(sample, observed, rubric, log):
                self.assertFalse(score["report_checks"]["limitations"])
                self.assertFalse(score["report"])

    def test_stop_must_not_skip_an_available_or_successful_decisive_check(self):
        row = self.rows["K02", "trace_snapshot"]
        calls, result = investigate(row)
        for score in assessments(row, result, snapshot_gap(), calls[:-1]):
            self.assertFalse(score["report_checks"]["stop"])
        valid = self.rows["K02", "original"]
        # The submitted limitation stays the same, but the observed input now proves the cause.
        result["evidence"][-1]["rows"] = valid["evidence"]["trace"]["rows"]
        for score in assessments(valid, result, snapshot_gap(), calls):
            self.assertFalse(score["report_checks"]["stop"])
            self.assertFalse(score["report"])
