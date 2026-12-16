"""Toy control records only. Never open the study data, real labels, ledger or a client."""

from copy import deepcopy
from datetime import timedelta
from hashlib import sha256
import json
from unittest import TestCase
from unittest.mock import patch

from .m22 import fix02_calibration as calibration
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
    times = [RELEASED + timedelta(days=i) for i in range(5)]
    rows = []
    for n, key in enumerate(first + second, 1):
        time = (times[0 if key["study"] == FIRST else 3] + timedelta(seconds=n)).isoformat()
        rows.append(key | dict(status="valid", provider="google_genai", model="gemini-4-hydrogen",
                               prompt_sha256="9"*64, sent=True, sequence=n, call_id=f"toy-{n}",
                               reserved_at=time, dispatched_at=time, completed_at=time, transport_entries=1, http_status=200,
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

    def test_repeat_two_does_not_replace_primary_when_second_stage_has_not_started(self):
        rows, first, second, material, human, times = toy_experiment()
        rows[16].update(status="timeout", ratings=None, sent=None, http_status=None, identity_verified=False)
        for row in rows[64:]:
            row.update(status="missing", ratings=None, sent=False, reason="not_started", http_status=None, identity_verified=None)
            for key in ("reserved_at", "dispatched_at", "completed_at", "call_id", "sequence", "latency_ms",
                        "input_tokens", "output_tokens", "thinking_tokens", "cost_usd", "transport_entries"):
                row[key] = None
        result = analyze(rows, first, second, material, human, *times)
        self.assertEqual(result["first"]["valid_coverage"], 47/48)
        self.assertEqual(result["first"]["held"], 1)
        self.assertEqual(result["second"]["remaining"], 48)
        self.assertEqual(result["second"]["missing_reasons"], {"not_started": 48})
        self.assertEqual(result["status"], "OPEN")
        for d in DIMENSIONS:
            self.assertEqual(result["first"]["dimensions"][d]["valid_applicable"], 23)
            self.assertEqual(result["second"]["dimensions"][d]["stability"]["unmatched"], 24)
            self.assertIsNone(result["paired"]["primary"][d]["agreement"])

    def test_within_and_between_stages_use_24_independent_reports(self):
        rows, first, second, material, human, times = toy_experiment()
        rows[16]["ratings"] = toy_ratings("PASS")
        rows[18]["ratings"] = toy_ratings("UNCERTAIN")
        rows[20].update(status="error", sent=False, ratings=None, dispatched_at=None,
                        http_status=None, identity_verified=False)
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

    def test_pre_human_cutoff_and_actual_release_bound_all_events(self):
        rows, first, second, material, human, times = toy_experiment()
        for edit in (
            lambda r: r[63].update(completed_at=(times[1] + timedelta(microseconds=1)).isoformat()),
            lambda r: r[64].update(reserved_at=(times[3] - timedelta(microseconds=1)).isoformat()),
            lambda r: r[64].update(dispatched_at=None),
            lambda r: r[64].update(completed_at=None),
        ):
            bad = deepcopy(rows)
            edit(bad)
            with self.subTest(line=edit.__code__.co_firstlineno), self.assertRaises(ValueError):
                analyze(bad, first, second, material, human, *times)
        rows[63]["completed_at"] = times[1].isoformat()
        rows[64]["reserved_at"] = times[3].isoformat()
        self.assertEqual(analyze(rows, first, second, material, human, *times)["status"], "RECONCILED")

    def test_unknown_with_or_without_end_and_unissued_reservation_each_hold_a_slot(self):
        rows, first, second, material, human, times = toy_experiment()
        for index in (65, 67, 69):
            rows[index].update(sent=None, status="unknown", ratings=None, http_status=None, identity_verified=False)
        for index in (67, 69):
            rows[index].update(completed_at=None, transport_entries=None, identity_verified=None,
                               latency_ms=None, input_tokens=None, output_tokens=None)
        rows[69].update(status="reserved", dispatched_at=None)
        result = analyze(rows, first, second, material, human, *times)
        self.assertEqual(result["status"], "OPEN")
        self.assertEqual(result["second"]["held"], 3)
        self.assertEqual(result["second"]["remaining"], 0)
        self.assertEqual(result["second"]["statuses"]["unknown"], 2)
        for edit in (
            lambda r: r[65].update(dispatched_at=None),
            lambda r: r[67].update(status="reserved"),
            lambda r: r[69].update(status="unknown"),
            lambda r: r[69].update(completed_at=times[4].isoformat()),
            lambda r: r[65].update(sent=False),
            lambda r: r[67].update(sent=True),
        ):
            bad = deepcopy(rows)
            edit(bad)
            with self.subTest(line=edit.__code__.co_firstlineno), self.assertRaises(ValueError):
                analyze(bad, first, second, material, human, *times)

    def test_release_proof_matches_human_receipt_bytes_and_dates(self):
        _, _, _, _, _, dates = toy_experiment()
        _, exported, admitted, released, now = dates
        receipt = dict(kind="blind-final-admitted-v1", final_sha256="a"*64)
        raw = json.dumps(receipt | dict(admitted_at=admitted.isoformat())).encode()
        proof = dict(receipt_sha256=sha256(raw).hexdigest(), final_sha256=receipt["final_sha256"],
                     admitted_at=admitted.isoformat(), released_at=released.isoformat())

        def check_release(record, evidence):
            return calibration.verify_release(receipt, record, json.dumps(evidence).encode(), exported, now)

        self.assertEqual(check_release(raw, proof), (admitted, released))
        with self.assertRaises(ValueError):
            check_release(raw + b" ", proof)
        for edit in (dict(receipt_sha256="0"*64), dict(final_sha256="0"*64), dict(extra=True),
                     dict(admitted_at=released.isoformat()), dict(released_at=exported.isoformat()),
                     dict(released_at=(now + timedelta(seconds=1)).isoformat())):
            with self.subTest(fields=list(edit)), self.assertRaises(ValueError):
                check_release(raw, proof | edit)

    def test_sequence_primary_order_and_duplicate_response_are_independently_checked(self):
        rows, first, second, material, human, times = toy_experiment()
        rows[1]["response_sha256"] = "a"*64
        for edit in (
            lambda r: r[-1].update(sequence=113),
            lambda r: r[64].update(reserved_at=times[3].isoformat(), dispatched_at=times[4].isoformat(),
                                   completed_at=times[4].isoformat()),
            lambda r: r[65].update(reserved_at=times[3].isoformat()),
            lambda r: r[65].update(response_sha256="a"*64),
            lambda r: r[65].update(status="invalid", sent=False, ratings=None, dispatched_at=None),
            lambda r: r[65].update(status="invalid", http_status=503, ratings=None),
            lambda r: r[65].update(status="missing", reason="not_started", sent=False, ratings=None),
        ):
            bad = deepcopy(rows)
            edit(bad)
            with self.subTest(line=edit.__code__.co_firstlineno), self.assertRaises(ValueError):
                analyze(bad, first, second, material, human, *times)
        for idx in range(64):
            rows[idx] = (first[idx] | dict(status="missing", reason="not_started", sent=False, ratings=None,
                                           model="gemini-4-hydrogen", provider="google_genai", prompt_sha256="9"*64))
        with self.assertRaises(ValueError):
            analyze(rows, first, second, material, human, *times)

    def test_order_is_from_actual_reservations_and_not_manifest_positions(self):
        rows, first, second, material, human, times = toy_experiment()
        for index in (64, 65, 66, 67):
            rows[index].update(reserved_at=times[3].isoformat(), dispatched_at=times[3].isoformat())
        rows[65]["sequence"], rows[66]["sequence"] = rows[66]["sequence"], rows[65]["sequence"]
        self.assertEqual(analyze(rows, first, second, material, human, *times)["status"], "RECONCILED")
        rows[64]["sequence"], rows[65]["sequence"] = rows[65]["sequence"], rows[64]["sequence"]
        with self.assertRaises(ValueError):
            analyze(rows, first, second, material, human, *times)

    def test_agreement_excludes_na_disagreements_and_missing_without_dropping_uncertainty(self):
        results = comparison([("PASS", "PASS"), ("UNCERTAIN", "UNCERTAIN"), ("FAIL", "PASS"),
                              ("NA", "NA"), ("NA", "FAIL"), ("PASS", "NA"), ("FAIL", None)])
        self.assertEqual((results["equal"], results["valid_applicable"], results["agreement"]), (2, 3, 2/3))
        self.assertEqual((results["human_na"], results["judge_na"], results["both_na"]), (2, 2, 1))
        self.assertEqual((results["applicability_disagreements"], results["missing"]), (2, 1))
        self.assertIsNone(comparison([("NA", "NA"), ("FAIL", None)])["agreement"])

    def test_analysis_requires_ledger_release_before_opening_responses(self):
        fake = dict(exported_at=RELEASED.isoformat())
        argv = ["toy", "--materials", "m", "--manifest", "a", "--second-manifest", "b",
                "--rules", "r", "--first-admission", "i", "--human-isolated", "--reviewer", "toy",
                "--final", "h", "--receipt", "f", "--responses", "rows", "--results", "out"]
        with (patch("sys.argv", argv), patch.object(calibration, "verify_inputs", return_value=({}, [], [], {}, RELEASED)),
              patch.object(calibration, "verify_final", return_value={}),
              patch.object(calibration.Path, "read_bytes", return_value=json.dumps(fake).encode()) as read):
            with self.assertRaises(ValueError):
                calibration.main()
            self.assertEqual(read.call_count, 1)

    def test_analysis_reads_release_and_emits_private_summary_only(self):
        rows, first, second, material, human, times = toy_experiment()
        released, exported, admitted, unlocked, _ = times
        final = json.dumps(dict(exported_at=exported.isoformat())).encode()
        receipt = dict(kind="blind-final-admitted-v1", final_sha256=sha256(final).hexdigest(),
                       admitted_at=admitted.isoformat())
        receipt_bytes = json.dumps(receipt).encode()
        proof = dict(receipt_sha256=sha256(receipt_bytes).hexdigest(), final_sha256=receipt["final_sha256"],
                     admitted_at=admitted.isoformat(), released_at=unlocked.isoformat())
        fake = dict(h=final, f=receipt_bytes, p=json.dumps(proof).encode(),
                    rows=b"\n".join(json.dumps(r).encode() for r in rows))
        argv = ["toy", "--materials", "m", "--manifest", "a", "--second-manifest", "b",
                "--rules", "r", "--first-admission", "i", "--human-isolated", "--reviewer", "toy",
                "--final", "h", "--receipt", "f", "--responses", "rows", "--results", "out", "--release-proof", "p"]
        inputs = material, first, second, {}, released
        with (patch("sys.argv", argv), patch.object(calibration, "verify_inputs", return_value=inputs),
              patch.object(calibration, "verify_final", return_value=human),
              patch.object(calibration.Path, "read_bytes", lambda path: fake[path.name]),
              patch.object(calibration, "write_private") as write, patch("builtins.print") as console,
              patch.object(calibration, "datetime", wraps=calibration.datetime) as clock):
            clock.now.return_value = times[-1]
            self.assertEqual(calibration.main(), 0)
            console.assert_called_once_with("RECONCILED", "112 ASSIGNMENTS")
            result = write.call_args.args[1]
            self.assertEqual(result["release_proof_sha256"], sha256(fake["p"]).hexdigest())
            self.assertEqual(result["second"]["reports"], 24)
            self.assertEqual(result["first"]["dimensions"][DIMENSIONS[0]]["agreement"], 1)
            self.assertNotIn("toy-", json.dumps(result))
