"""Independent public P.2 controls. Synthetic contrasts contribute no scored tasks."""

from copy import deepcopy
from hashlib import sha256
import unittest

from .datasets.dev.closure import sources
from .datasets.dev.closure.produce import encode
from .graders.examples import SCOPE, mechanism_example
from .graders.m1 import grade
from .graders.support import bound_amount_log
from .graders.test_r1 import BROAD, missing_actual
from .rubrics.public import PUBLIC, compared, disputed_reference, expectation
from .runner import audit_execution
from .source import OfflineSource


def obligations(case: str, variant: str) -> dict:
    if variant in ("original", "alternate_label", "implicit_join"):
        return PUBLIC[case]
    if variant in ("conflicting_id", "blank_id", "empty_id", "null_id"):
        return expectation(gaps=("invalid_assertion",), stop="evidence_gap")
    if variant in ("multiple", "implicit_multiple"):
        return expectation(gaps=("conflict",), stop="conflict")
    if variant in ("actual_missing", "actual_null"):
        return PUBLIC["K08" if variant == "actual_missing" else "K09"]
    if variant == "actual_zero":
        # Only K03 still has a calculation matching one side. Its execution cannot reproduce zero.
        if case != "K03":
            return disputed_reference("invalid_reference")
        return compared(None) | {"gaps": ["mechanism_unverified"], "stop": "evidence_gap"}
    if variant == "dependent":
        return disputed_reference("dependent_reference")
    source, change = variant.split("_", 1)
    gap = {
        "late": "after_cutoff", "snapshot": "invalid_snapshot", "attempt": "invalid_" + source,
        "version": "invalid_" + source, "reference_source": "mechanism_unverified",
        "source": "dependent_reference" if source == "reference" else "invalid_trace",
        "conflict": "conflict" if source == "reference" else "invalid_trace",
    }[change]
    if source == "reference":
        return disputed_reference(gap)
    return compared(None) | {"gaps": [gap], "stop": "evidence_gap"}


class IndependentSourceChecks(unittest.TestCase):
    def test_new_contrasts_retain_only_supported_findings_and_all_reads(self):
        from rp_analyzer_agent.investigation import investigate

        rows = sources.build()
        encoded = encode([{"variant": name, "row": row} for (_, name), row in rows.items()])
        self.assertEqual(sha256(encoded).hexdigest(),
                         "8f94d875e0083d6e89683fa4fe0b518684a132251d471bcb5e66ea45ac006146")
        originals = {}
        challenged = 0
        for (case, variant), row in rows.items():
            with self.subTest(case=case, variant=variant):
                required = obligations(case, variant)
                source = OfflineSource(deepcopy(row))
                result = investigate(source.request, evidence_source=source, limits=source.limits)
                self.assertIsNone(audit_execution(source, result))
                score = grade(row, result, rubric=required)
                self.assertIsNone(score["first_error"])
                self.assertTrue(score["report"] and score["verification"] and score["proposal"])
                self.assertFalse(score["unsupported"] or score["missed"])
                self.assertEqual(len(source.calls), len(required["operations"]))
                if variant == "original":
                    originals[case] = result
                elif variant in ("alternate_label", "implicit_join"):
                    self.assertEqual(result["report"], originals[case]["report"])
                else:
                    # A previously valid stronger conclusion must fail on the altered source.
                    forged = grade(row, originals[case], rubric=required)
                    self.assertFalse(forged["report"])
                    self.assertEqual(forged["unsupported"], case != "K01")
                    challenged += 1
        self.assertEqual((len(rows), challenged), (71, 62))

    def test_a_reference_cannot_choose_its_own_assertion(self):
        row, result = mechanism_example()
        for request in (row["request"], result["request"]):
            del request["assertionId"]
        self.assertTrue(grade(row, result)["cause_correct"])
        for family, index in (("reference", -2), ("trace", -1)):
            row["evidence"][family]["rows"][0]["assertionId"] = "different"
            result["evidence"][index]["rows"][0]["assertionId"] = "different"
        self.assertTrue(grade(row, result)["unsupported"])

    def test_matching_submissions_cannot_override_bad_provenance(self):
        for family in ("reference", "trace"):
            for invalid in ({"version": " "}, {"source": ""}, {"source": "assertion"},
                            {"source": "catalog" if family == "trace" else "execution"},
                            {"snapshot": "other"}, {"rule": "other"}, {"currency": "CAD"}):
                with self.subTest(family=family, invalid=invalid):
                    row, result = mechanism_example()
                    row["evidence"][family]["rows"][0].update(invalid)
                    result["evidence"][-2 if family == "reference" else -1]["rows"][0].update(invalid)
                    score = grade(row, result)
                    self.assertEqual(score["first_error"], "unbound_or_dependent_source")
                    self.assertTrue(score["unsupported"])

    def test_repeated_scope_must_match_even_after_projection(self):
        for field in ("attemptId", "itemId"):
            for target in ("log", "assertion", "reference", "trace"):
                with self.subTest(target=target, owner=field):
                    row, result = mechanism_example()
                    source = row["evidence"]
                    log = source["reads"][0]["logs"][0]
                    entry = {"log": log, "assertion": log["assertion"],
                             "reference": source["reference"]["rows"][0],
                             "trace": source["trace"]["rows"][0]}[target]
                    entry["scope"] = SCOPE | {field: 1}
                    self.assertTrue(grade(row, result)["cause_correct"])
                    entry["scope"][field] = 2
                    self.assertTrue(grade(row, result)["unsupported"])

    def test_incomplete_observation_cannot_supply_an_implicit_join(self):
        for outcome in ("partial", "ok"):
            row, result = mechanism_example()
            for request in (row["request"], result["request"]):
                del request["assertionId"]
            row["evidence"]["reads"][0].update(outcome=outcome, total=2)
            self.assertEqual(grade(row, result)["first_error"], "unbound_or_dependent_source")

    def test_another_child_requires_complete_coverage_before_selecting_an_event(self):
        row, _ = mechanism_example()
        del row["request"]["assertionId"]
        evidence = row["evidence"]
        evidence["items"].extend({"id": child, "type": "STEP", "parent": 1,
                                   "launchId": row["request"]["launchId"]} for child in (11, 12))
        first = evidence["reads"][0]
        first["itemId"] = first["logs"][0]["itemId"] = 11
        self.assertIsNone(bound_amount_log(row))
        other = first | {"itemId": 12, "logs": [], "total": 0}
        evidence["reads"].append(other)
        self.assertIsNotNone(bound_amount_log(row))
        for change in ({"outcome": "denied"}, {"outcome": "partial"}, {"pages": [2]}):
            evidence["reads"][-1] = other | change
            self.assertIsNone(bound_amount_log(row))

    def test_a_narrower_gap_needs_the_same_bound_witness(self):
        row, result = missing_actual()
        for label in ("qa-producer", "", " "):
            for entry in (row["evidence"]["reads"][0]["logs"][0], result["evidence"][3]):
                entry["assertion"]["source"] = label
            self.assertEqual(grade(row, result, rubric=BROAD)["first_error"], "wrong_limitation")
            matching = BROAD | {"assertion_source": label}
            self.assertEqual(grade(row, result, rubric=matching)["report"], bool(label.strip()))
