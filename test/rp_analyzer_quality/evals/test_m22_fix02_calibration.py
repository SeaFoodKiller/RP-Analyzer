"""Toy control records only. Never open the study data, real labels, ledger or a client."""

from copy import deepcopy
from datetime import timedelta
from unittest import TestCase

from .m22.fix02_calibration import (
    DIMENSIONS, FIRST, MATERIALS, RELEASED, SECOND, analyze, comparison, summarize, verify_final, verify_plan,
)
from .m22.grades import digest


def toy_ratings(label: str) -> dict:
    return {d: dict(verdict=label, refs=["a"], no_ref=False, note="toy") for d in DIMENSIONS}


class CalibrationControls(TestCase):
    def test_draft_duplicate_stale_or_invalid_reference_cannot_count_as_human_final(self):
        data = dict(batch="toy", items=[dict(id=str(i), evidence=[dict(ref="a")]) for i in range(40)])
        final = dict(version="blind-review-v1", kind="final", batch="toy", input_sha256=MATERIALS,
                     reviewer="toy", exported_at=RELEASED.isoformat(),
                     records=[dict(id=r["id"], ratings=toy_ratings("UNCERTAIN")) for r in data["items"]])
        self.assertEqual(len(verify_final(final, data, "toy", RELEASED)), 40)
        for edit in (
            lambda r: r.update(kind="draft"),
            lambda r: r.update(input_sha256="bad"),
            lambda r: r.update(reviewer="wrong"),
            lambda r: r.update(exported_at=(RELEASED + timedelta(days=1)).isoformat()),
            lambda r: r["records"].pop(),
            lambda r: r["records"][1].update(id="0"),
            lambda r: r["records"][0]["ratings"].pop(DIMENSIONS[0]),
            lambda r: r["records"][1]["ratings"][DIMENSIONS[1]].update(refs=["x"]),
            lambda r: r["records"][2]["ratings"][DIMENSIONS[2]].update(note=" "),
            lambda r: r["records"][3]["ratings"][DIMENSIONS[3]].update(verdict=None),
        ):
            copy = deepcopy(final)
            edit(copy)
            with self.subTest(line=edit.__code__.co_firstlineno), self.assertRaises(ValueError):
                verify_final(copy, data, "toy", RELEASED)

    def test_false_acceptance_and_rejection_count_valid_applicable_human_classes(self):
        result = comparison([("PASS", "FAIL"), ("PASS", "PASS"), ("PASS", "NA"), ("FAIL", "PASS"),
                             ("FAIL", "UNCERTAIN"), ("FAIL", "FAIL"), ("FAIL", None), ("NA", "NA")])
        self.assertEqual((result["planned"], result["valid_applicable"]), (8, 5))
        self.assertEqual(result["false_acceptance"], 1/3)
        self.assertEqual(result["false_rejection"], 1/2)
        self.assertEqual(result["macro_f1"], (.5+.4+0)/3)
        self.assertEqual(result["missing_by_human"]["FAIL"], 1)
        self.assertEqual(result["applicability_disagreements"], 1)
        self.assertEqual(comparison([("PASS", "PASS")])["absent"], ["FAIL", "UNCERTAIN"])
        self.assertIsNone(comparison([])["macro_f1"])

    def test_a_valid_repeat_cannot_replace_a_failed_primary(self):
        def row(case, repeat, label):
            return dict(case=case, repeat=repeat, status="valid" if label else "timeout",
                        ratings=toy_ratings(label) if label else None, sent=True, latency_ms=10,
                        input_tokens=3, output_tokens=None, thinking_tokens=None, cost_usd=None)

        trials = [row("a", 1, None), row("a", 2, "PASS"), row("b", 1, "FAIL"), row("b", 2, "PASS")]
        result = summarize("confirm", trials, {"a": toy_ratings("FAIL"), "b": toy_ratings("FAIL")})
        self.assertEqual(result["valid_coverage"], .75)
        self.assertIsNone(result["usage"]["cost_usd"]["total"])
        for score in result["dimensions"].values():
            self.assertEqual(score["valid_applicable"], 1)
            self.assertEqual(score["false_acceptance"], 0)
            self.assertEqual(score["stability"], dict(equal=0, paired=1, unmatched=1, rate=0))


def toy_experiment():
    data = dict(items=[dict(id=f"toy-{i}", evidence=[dict(ref="a")]) for i in range(40)])
    human = {item["id"]: toy_ratings("FAIL") for item in data["items"]}
    first = []
    for index, item in enumerate(data["items"]):
        for repeat in ((1,) if index < 16 else (1, 2)):
            first.append(dict(study=FIRST, split="dev" if index < 16 else "confirm", profile="local_development",
                              case=item["id"], repeat=repeat, sha256=digest(item)))
    second = [r | dict(study=SECOND) for r in first if r["split"] == "confirm"]
    times = [RELEASED + timedelta(days=i) for i in range(4)]
    rows = []
    for n, key in enumerate(first + second, 1):
        time = (times[0 if key["study"] == FIRST else 2] + timedelta(seconds=n)).isoformat()
        rows.append(key | dict(status="valid", provider="google_genai", model="gemini-4-hydrogen",
                               prompt_sha256="9"*64, sent=True, sequence=n, call_id=f"toy-{n}",
                               reserved_at=time, dispatched_at=time, completed_at=time, transport_entries=1,
                               identity_verified=True, ratings=toy_ratings("FAIL"), latency_ms=n,
                               input_tokens=1, output_tokens=2, thinking_tokens=None, cost_usd=None))
    return rows, first, second, data, human, times


class TwoStageCalibration(TestCase):
    def test_disjoint_studies_and_identical_report_repeat_plan_are_required(self):
        _, first, second, data, _, _ = toy_experiment()
        verify_plan(first, second, data)
        for edit in (
            lambda a, b: a.pop(),
            lambda a, b: b.pop(),
            lambda a, b: b[0].update(study=FIRST),
            lambda a, b: b[0].update(sha256="0"*64),
            lambda a, b: b[0].update(case=a[0]["case"]),
            lambda a, b: b.reverse(),
            lambda a, b: a[0].update(repeat=True),
            lambda a, b: a.__setitem__(1, a[0]),
        ):
            a, b = deepcopy(first), deepcopy(second)
            edit(a, b)
            with self.subTest(line=edit.__code__.co_firstlineno), self.assertRaises(ValueError):
                verify_plan(a, b, data)

    def test_trial_timing_ledger_uniqueness_and_response_provenance(self):
        rows, first, second, material, human, times = toy_experiment()
        for edit in (
            lambda r: r.pop(),
            lambda r: r[0].update(sequence=r[1]["sequence"]),
            lambda r: r[-1].update(call_id=r[0]["call_id"]),
            lambda r: r[64].update(reserved_at=times[1].isoformat()),
            lambda r: r[63].update(completed_at=times[2].isoformat()),
            lambda r: r[64].update(prompt_sha256="8"*64),
            lambda r: r[0].update(identity_verified=False),
            lambda r: r[0].update(transport_entries=True),
            lambda r: r[0].update(transport_entries=2),
            lambda r: r[0].update(sent=False),
            lambda r: r[0].update(status="missing"),
            lambda r: r[0].update(ratings=None),
            lambda r: r[0].update(repeat=True),
        ):
            broken = deepcopy(rows)
            edit(broken)
            with self.subTest(line=edit.__code__.co_firstlineno), self.assertRaises(ValueError):
                analyze(broken, first, second, material, human, *times)

    def test_repeat_two_is_never_a_primary_and_no_approval_means_all_later_rows_missing(self):
        rows, first, second, material, human, times = toy_experiment()
        rows[16].update(status="timeout", ratings=None, sent=None)
        for row in rows[64:]:
            row.update(status="missing", ratings=None, sent=False, reason="awaiting_human_release")
            for key in ("reserved_at", "dispatched_at", "completed_at", "call_id", "sequence", "latency_ms",
                        "input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "transport_entries"):
                row[key] = None
        result = analyze(rows, first, second, material, human, *times)
        self.assertEqual(result["first"]["valid_coverage"], 47/48)
        self.assertEqual(result["first"]["held"], 1)
        self.assertEqual(result["second"]["remaining"], 48)
        for d in DIMENSIONS:
            self.assertEqual(result["first"]["dimensions"][d]["valid_applicable"], 23)
            self.assertEqual(result["second"]["dimensions"][d]["stability"]["unmatched"], 24)
            self.assertIsNone(result["paired"]["primary"][d]["agreement"])

    def test_within_and_between_stages_use_24_independent_reports(self):
        rows, first, second, material, human, times = toy_experiment()
        rows[16]["ratings"] = toy_ratings("PASS")
        rows[18]["ratings"] = toy_ratings("UNCERTAIN")
        rows[20].update(status="error", sent=False, ratings=None)
        rows[66]["ratings"] = toy_ratings("NA")
        rows[67]["ratings"] = toy_ratings("PASS")
        rows[70]["ratings"] = toy_ratings("PASS")
        stats = analyze(rows, first, second, material, human, *times)
        self.assertEqual((stats["first"]["remaining"], stats["first"]["unspent"]), (0, 1))
        for d in DIMENSIONS:
            primary = stats["paired"]["primary"][d]
            self.assertEqual((primary["paired"], primary["common_applicable"]), (23, 22))
            self.assertEqual(primary["newly_matching"], 1)
            self.assertEqual(primary["newly_different"], 1)
            self.assertEqual(primary["transitions"]["UNCERTAIN"]["NA"], 1)
            self.assertEqual(stats["paired"]["stability_only"][d]["agreement"], 23/24)
            self.assertEqual(stats["second"]["dimensions"][d]["stability"]["rate"], 22/24)
