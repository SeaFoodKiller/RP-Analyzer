"""Exercise the study accounting on synthetic controls in a temporary directory."""
import csv
import sqlite3
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .__main__ import evaluate, reconcile, review_queue
from .grading import grade_trial
from .inventory import (
    INPUTS, Case, check_receipt, digest, encode, expected_cases, expected_trials, read_json, scorer_pins,
)
from .metrics import Trial, deletion, distribution, paired_interval, stability
from .receipts import check_physical, fingerprint, original_location
from .test_grading import TEXT, control


def control_row(case: str, arm: str, rep: int) -> dict:
    facts, _ = control()
    return dict(case_id=case, arm=arm, rep=rep, tested_sha="a" * 40, study_sha256="b" * 64,
                input_sha256="c" * 64, gold_sha256="d" * 64, proof=f"{case}.{arm}.{rep}",
                model_revision="OFF" if arm == "A" else "offline-control",
                calls=int(arm != "A"), elapsed_ms=4, model_ms=None, input_tokens=None,
                output_tokens=None, thinking_tokens=None, cached_tokens=None, total_tokens=None,
                cost_usd=None, selection_map={k:[k,0] for k in [*TEXT, "extra"]}, outcome="OK", raw=facts, verified=facts, report=facts)


def dispatch(row: dict) -> dict:
    receipt = {key: row[key] for key in (
        "calls", "raw", "request_sha256", "model_revision", "model_ms", "input_tokens",
        "output_tokens", "thinking_tokens", "cached_tokens", "total_tokens", "cost_usd", "outcome",
    )}
    parts = [row["proof"], row["study_sha256"], row["selection_sha256"], row["request_sha256"]]
    return dict(proof=parts[0], config=parts[1], input_digest=parts[2], payload_digest=parts[3],
                state="complete", receipt=encode(receipt).decode(), checksum=fingerprint(parts+[receipt]))


class Receipts(unittest.TestCase):
    def test_original_offset_adjustment_does_not_rescue_unresolved_citations(self):
        mapping = {"clip9": ["s5", 1250]}
        resolved = dict(ref="clip9", start=1, end=8)
        self.assertEqual(original_location(resolved, mapping), dict(ref="s5", start=1251, end=1258))
        unresolved = dict(resolved, start=-1, end=-1)
        self.assertEqual(original_location(unresolved, mapping), dict(ref="s5", start=-1, end=-1))

    def test_ledger_catches_changed_receipts_or_missing_dispatch(self):
        row = dict(control_row("dev-J03-01-rich", "C", 1), selection_sha256="e"*64, request_sha256="f"*64)
        send = dispatch(row)
        pin = row["study_sha256"]
        check_physical(send, row, pin)
        check_physical(send, dict(row, outcome="PARTIAL"), pin)
        for change in (dict(receipt="{}"), dict(config="other"), dict(payload_digest="other"),
                       dict(state="reserved"), dict(checksum="wrong"), dict(proof="other")):
            with self.assertRaises(ValueError):
                check_physical(dict(send, **change), row, pin)
        for change in (dict(calls=2), dict(model_revision="other"), dict(raw=[]), dict(total_tokens=0)):
            with self.assertRaises(ValueError):
                check_physical(send, dict(row, **change), pin)
        sent = dict(send, state="sent", receipt=None)
        with self.assertRaises(ValueError):
            check_physical(sent, row, pin)
        check_physical(sent, dict(row, outcome="UNKNOWN", raw=[], verified=[], model_revision="UNOBSERVED"), pin)

    def test_omitted_timeout_remains_a_missing_trial(self):
        plan = expected_trials()
        rows = {key: dict(outcome="OK") for key in plan}
        rows[plan[-1]] = dict(outcome="TIMEOUT")
        receipt = reconcile(plan, rows)
        self.assertEqual((receipt["executed"], receipt["outcomes"]["TIMEOUT"]), (544, 1))
        del rows[plan[-1]]
        self.assertEqual(reconcile(plan, rows)["missing"], [plan[-1]])

    def test_wrong_model_unobserved_success_or_substitution_is_rejected(self):
        row = control_row("dev-J03-01-rich", "B", 1)
        config = dict(model_revision=row["model_revision"], tested_sha=row["tested_sha"])
        case = Case(row, {}, {})
        check_receipt(row, case, config, row["study_sha256"])
        for change in (dict(model_revision="other"), dict(model_revision="UNOBSERVED"),
                       dict(calls=0), dict(arm="A"), dict(gold_sha256="e"*64),
                       dict(input_sha256="x"), dict(outcome="UNSENT"),
                       dict(study_sha256="new"), dict(raw=None), dict(elapsed_ms=-1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check_receipt(dict(row, **change), case, config, row["study_sha256"])
        timeout = dict(row, model_revision="UNOBSERVED", outcome="TIMEOUT", raw=[], verified=[])
        check_receipt(timeout, case, config, row["study_sha256"])

    def test_paired_interval_preserves_family_strata(self):
        values = {x["event"]: {"A": Fraction(0), "C": Fraction(int(x["family"] == "J19"))}
                  for x in expected_cases().values() if x["split"] == "confirm"}
        self.assertEqual(paired_interval(values), [25, 25])
        values.popitem()
        with self.assertRaises(ValueError):
            paired_interval(values)

    def test_missing_latency_is_unknown_and_p95_uses_nearest_rank(self):
        self.assertEqual(distribution([None]), dict(n=0, unknown=1, median=None, p95=None))
        self.assertEqual(distribution(list(range(1, 21)))["p95"], 19)

    def test_deleted_fact_still_asserted_and_unaffected_fact_lost(self):
        _, rich = control()
        _, limited = control()
        limited["units"].pop(2)
        full = control_row("full", "C", 1)
        reduced = dict(full, verified=full["verified"][1:])
        first = Trial(Case({}, rich, TEXT), full, grade_trial(full, rich, TEXT))
        second = Trial(Case({}, limited, TEXT), reduced, grade_trial(reduced, limited, TEXT))
        paired = deletion({"x-rich": [first], "x-limited": [second]}, "verified")
        self.assertEqual(paired, dict(asserted_after_deletion=[1, 1], lost_unchanged=[1, 3]))
        self.assertEqual(stability({"x": [first, first, second]})["identical_sets"], [0, 1])


class OfflineExport(unittest.TestCase):
    def test_review_packet_omits_arm_and_receipt_identity(self):
        with TemporaryDirectory() as private:
            root = Path(private)
            _, ref = control()
            trials = []
            for arm in "BC":
                row = control_row("dev-J02-01-rich", arm, 1)
                row["raw"][1]["value"] = "999"
                trials.append(Trial(Case({}, ref, TEXT), row, grade_trial(row, ref, TEXT)))
            review_queue(root, trials)
            packets = (root / "review.jsonl").read_text().splitlines()
            self.assertEqual(len(packets), 1)
            self.assertNotIn("dev-J02", packets[0])
            self.assertNotIn('"arm"', packets[0])
            links = read_json(root / "review-links.json")
            self.assertEqual(len(next(iter(links.values()))), 6)

    def test_544_controls_pair_the_last_timeout_without_diluting_it_with_fallback(self):
        with TemporaryDirectory() as private:
            root = Path(private)
            for name in ("admitted/inputs", "references", "rows"):
                (root / name).mkdir(parents=True)
            inputs = root / "admitted/inputs.csv"
            cases = {}
            with inputs.open("x", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=INPUTS)
                writer.writeheader()
                for i, (case, metadata) in enumerate(expected_cases().items()):
                    payload = dict(coverage="complete", scenario=TEXT["scenario"],
                                   fragments=[dict(ref=k, kind="log", text=v)
                                              for k, v in TEXT.items() if k != "scenario"])
                    payload["fragments"].append(dict(ref="extra", kind="log", text=f"control {i}"))
                    visible = root / f"admitted/inputs/{case}.json"
                    visible.write_bytes(encode(payload))
                    _, ref = control()
                    if metadata["view"] == "limited":
                        ref["units"][-1]["id"] = "different-limit"
                    ref.update(case_id=case, input_sha256=digest(visible),
                               mechanism_sha256=metadata["event"], unresolved=[])
                    gold = root / f"references/{case}.json"
                    gold.write_bytes(encode(ref))
                    cases[case] = dict(input_sha256=digest(visible), gold_sha256=digest(gold))
                    writer.writerow(dict(metadata, case_id=case, **cases[case], style="test",
                                         source_group=metadata["event"], gold_units=4))
            study = root / "study.json"
            study.write_bytes(encode(dict(**scorer_pins(), tested_sha="a"*40,
                                          inventory_sha256=digest(inputs), model_revision="offline-control",
                                          selection={k: v["input_sha256"] for k, v in cases.items()})))
            pin = digest(study)
            plan = expected_trials()
            db = sqlite3.connect(root / "trials.db")
            self.addCleanup(db.close)
            db.execute("CREATE TABLE sends(proof,config,input_digest,payload_digest,state,receipt,checksum)")
            for key in plan:
                row = control_row(*key)
                row.update(**cases[key[0]], study_sha256=pin, selection_sha256=cases[key[0]]["input_sha256"],
                           proof=fingerprint([pin, *key]), request_sha256=fingerprint(["control", *key]))
                if key == plan[-1]:
                    row.update(model_revision="UNOBSERVED", outcome="TIMEOUT", raw=[], verified=[])
                if row["arm"] != "A":
                    db.execute("INSERT INTO sends VALUES (?,?,?,?,?,?,?)", tuple(dispatch(row).values()))
                path = root / "rows" / (".".join(map(str, key)) + ".json")
                path.write_bytes(encode(row))
            db.commit()
            db.close()
            self.assertEqual(evaluate(root, root, "a"*40, pin, root / "score"), 0)
            confirm = read_json(root / "score/summary.json")["confirm"]
            primary = confirm["verified"]["overall"]
            self.assertAlmostEqual(primary["delta_pp"]["C-A"], -100 / 192, places=4)
            self.assertEqual(primary["wins_ties_losses"]["C-A"], [0, 31, 1])
            self.assertEqual(confirm["reviewable"]["overall"]["percent"]["C"], 100)
            self.assertEqual(confirm["stability"]["C"]["all_successful"], [63, 64])
            self.assertEqual(len((root / "score/trials.csv").read_text().splitlines()), 545)
            path.unlink()
            self.assertEqual(evaluate(root, root, "a"*40, pin, root / "partial"), 2)
            self.assertEqual(read_json(root / "partial/summary.json")["confirm"]["status"], "BLOCKED")
            self.assertEqual(read_json(root / "partial/reconciliation.json")["missing"], [list(plan[-1])])
