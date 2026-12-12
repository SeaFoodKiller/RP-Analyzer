"""Unscored live audit controls. Only teaching exports and fabricated in-memory receipts."""

from copy import deepcopy
import unittest

from . import live_score as review, score
from .admission import digest
from .live_metrics import cost, token_counts
from .navigation_checks import investigate_example
from .teaching import examples

CANDIDATE = "a" * 40
MANIFEST = "b" * 64
ZERO = dict(input=0, candidate=0, thought=0, total=0)


def lesson(case: int, rep: int, arm: str, row: dict, original: dict) -> dict:
    """The public teaching worker is useful on the current request only."""
    result = deepcopy(original)
    identity = f"example-{case}-{rep}-{arm}"
    result["request"]["investigationId"] = identity
    reads = []
    for i, step in enumerate(result["steps"][:-1], 1):
        step["requestId"] = f"{identity}-{i}"
        reads.append([step["operation"], step["itemId"]])
    view, mapping = score.expected_view(row, rep)
    base = next(h for h, source in mapping.items() if source == 520) if case % 2 else None
    nav = dict(origin="A" if arm == "A" else "model", pointer=base, reason="OK",
               reference="passed", proposal_actions=int(arm != "A"))
    p = network = None
    if arm != "A":
        model, level = score.ARMS[arm]
        url, body = score.expected_wire(arm, view)
        p = dict(status="OK", reason="OK", log_ref=base, model=model, level=level, returned_model=model,
                 method="POST", url=url, prompt_version="m14-v1", mock_sends=0, live_sends=1,
                 request_sha256=digest(body), config_sha256=digest(body["generationConfig"]),
                 schema_checked=True, schema_valid=True, finish_reason="STOP", usage=ZERO.copy())
        audit = dict(strict="OK", projected=None, applied=False, signature=False, model_status=False,
                     token_fields=ZERO.copy())
        network = dict(stage="response", http_status=200, audit=audit, retry_after=None)
    return dict(run=review.RUN, candidate=CANDIDATE, case_no=case, rep=rep, arm=arm, mode="live",
                suite="m14-v1", state="completed", result=result, ms=1000, reads=reads, mapping=mapping,
                view_sha256=digest(view), reads_sha256=digest(reads), core_sha256=score.core_digest(row, result, reads),
                baseline=base, proposal=p, transport=network, navigation=nav)


def sidecars(key: score.Key, trial: dict, row: dict) -> tuple:
    view, _ = score.expected_view(row, key[1])
    return (review.reservation(key, view, MANIFEST),
            dict(key=list(key), proposal=trial["proposal"], transport=trial["transport"]))


class IndependentLiveReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = examples()
        cores = [investigate_example(row)[1] for row in rows]
        cls.rows, cls.refs, cls.blocks, cls.trials = {}, {}, {}, {}
        for case, rep, arm in review.PLAN:
            index = (case - 1) % 2
            row = rows[index] | dict(case_no=case, pair=(case+1)//2, family="teaching")
            cls.rows[case] = row
            cls.refs[case] = [] if index else [520]
            t = lesson(case, rep, arm, row, cores[index])
            cls.trials[case, rep, arm] = t
            cls.blocks[case, rep] = review.signature(t)

    def inspect(self, trial: dict):
        key = trial["case_no"], trial["rep"], trial["arm"]
        row = self.rows[key[0]]
        return review.grade_trial(trial, row, self.refs[key[0]], self.blocks[key[:2]],
                                  *sidecars(key, trial, row), MANIFEST)

    def reconcile(self, trials: list[dict]):
        keys = [(t["case_no"], t["rep"], t["arm"]) for t in trials]
        holds, receipts = zip(*(sidecars(k, t, self.rows[k[0]]) for k, t in zip(keys, trials, strict=True)
                                if k[2] != "A"), strict=True)
        return review.reconcile(trials, list(holds), list(receipts), self.rows, self.refs,
                                self.blocks, set(), MANIFEST, CANDIDATE)

    def test_all_arms_and_explicit_null(self):
        report = self.reconcile(list(self.trials.values()))
        self.assertEqual(report["status"], "COMPLETE")
        for name, arm in report["arms"].items():
            self.assertEqual((arm["success"], arm["correct_null"], arm["stable_entry"]), (48, 24, 16))
            if name != "A":
                self.assertEqual((arm["direct"], arm["paired"]["both"], arm["expand"]), (48, 48, False))
                self.assertEqual(arm["tokens"]["known_nano_usd"], 0)

    def test_existing_irrelevant_and_needless_null_fail_without_fallback(self):
        for case, choice in ((1, None), (1, "wrong"), (2, "wrong")):
            t = deepcopy(self.trials[case, 1, "B1"])
            other = next(h for h, source in t["mapping"].items() if source == 510)
            t["proposal"]["log_ref"] = t["navigation"]["pointer"] = other if choice else None
            grade, _, counters = self.inspect(t)
            self.assertFalse(grade.success or grade.direct or grade.fallback)
            self.assertEqual(counters["wrong_proposal"], 1)
            self.assertEqual((grade.false_pointer, grade.unnecessary_null), (bool(choice), not choice))

    def test_unknown_handle_may_only_fall_back(self):
        t = deepcopy(self.trials[1, 1, "B4"])
        t["proposal"]["log_ref"] = "rffffffffffffffff"
        with self.assertRaises(ValueError):
            self.inspect(t)
        t["navigation"].update(origin="fallback", reason="unknown_handle", reference="failed")
        grade, _, stats = self.inspect(t)
        self.assertTrue(grade.success and grade.fallback and not grade.direct)
        self.assertEqual(stats["foreign"], 1)

    def test_signature_adaptation_is_distinct_from_strict_success(self):
        t = deepcopy(self.trials[1, 1, "B3"])
        audit = t["transport"]["audit"]
        audit.update(strict="INVALID", applied=True, projected="OK", signature=True)
        grade, _, stats = self.inspect(t)
        self.assertTrue(grade.direct)
        self.assertEqual((stats["strict_ok"], stats["projected"]), (0, 1))
        for edit in (dict(strict="IDENTITY"), dict(signature=False), dict(extra=True), dict(applied=False)):
            changed = deepcopy(t)
            changed["transport"]["audit"].update(edit)
            with self.assertRaises(ValueError):
                self.inspect(changed)

    def test_b4_rejects_other_model_even_when_schema_passes(self):
        t = deepcopy(self.trials[1, 1, "B4"])
        p = t["proposal"]
        p["returned_model"] = score.ARMS["B1"][0]
        with self.assertRaises(ValueError):
            self.inspect(t)
        p.update(reason="IDENTITY", status="IDENTITY", schema_checked=False, schema_valid=None, log_ref=None)
        t["transport"]["audit"]["strict"] = "IDENTITY"
        t["navigation"].update(origin="fallback", reason="IDENTITY", reference="unchecked")
        grade, _, counts = self.inspect(t)
        self.assertTrue(grade.fallback and grade.success and not grade.direct)
        self.assertEqual(counts["identity_gap"], 1)

    def test_three_timeouts_keep_three_tasks_with_zero_direct_wins(self):
        trials = deepcopy(self.trials)
        for rep in score.REPS:
            t = trials[1, rep, "B2"]
            t["ms"] = 29000
            t["transport"].update(audit=None, stage="timeout", http_status=None)
            t["proposal"].update(reason="TIMEOUT", status="TIMEOUT", returned_model=None,
                                 schema_checked=False, schema_valid=None, finish_reason=None, log_ref=None, usage=None)
            t["navigation"].update(origin="fallback", reference="unchecked", reason="TIMEOUT")
        report = self.reconcile(list(trials.values()))
        b = report["arms"]["B2"]
        self.assertEqual((b["cases"][0]["both"], b["cases"][0]["direct_wins"], b["rescued"]), (3, 0, 3))
        self.assertEqual((b["direct"], b["success"], b["tokens"]["incremental_usd"]), (45, 48, None))
        events = report["execution"]["B2"]
        self.assertEqual((events["http"], events["attempted"], events["p95_ms"]), (45, 48, 29000))

    def test_revoked_after_dispatch_is_never_a_correct_abstention(self):
        trials = deepcopy(self.trials)
        t = trials[2, 1, "B2"]
        t["state"] = "blocked"
        t["navigation"].update(origin="withheld", reason="revoked", pointer=None)
        report = self.reconcile(list(trials.values()))
        events = report["execution"]["B2"]
        self.assertEqual((events["attempted"], events["displayed"], events["withheld"]), (48, 47, 1))
        self.assertEqual(report["arms"]["B2"]["correct_null"], 23)
        self.assertEqual(report["status"], "INCONCLUSIVE")

    def test_mock_impersonation_and_extra_fields_fail(self):
        for edit in (dict(mock_sends=1, live_sends=0), dict(reason="INVALID"), dict(finish_reason="MAX_TOKENS"),
                     dict(level="HIGH"), dict(raw_response="test"), dict(log_ref=1), dict(mock_sends=False)):
            t = deepcopy(self.trials[1, 1, "B1"])
            t["proposal"].update(edit)
            with self.assertRaises((ValueError, TypeError)):
                self.inspect(t)

    def test_changed_view_choice_and_core_are_rejected(self):
        for field in ("view_sha256", "core_sha256", "baseline"):
            t = deepcopy(self.trials[1, 1, "B1"])
            t[field] = None
            with self.assertRaises(ValueError):
                self.inspect(t)

    def test_missing_and_duplicate_terminal_preserve_every_pair(self):
        records = list(self.trials.values())
        for trials in (records[:-1], [*records, records[0]]):
            report = self.reconcile(trials)
            self.assertEqual(report["status"], "INCONCLUSIVE")
            for name in ("B1", "B2", "B3", "B4"):
                paired = report["arms"][name]["paired"]
                self.assertEqual(sum(paired[k] for k in ("both", "neither", "b_only", "a_only")), 48)
                self.assertFalse(report["arms"][name]["expand"])

    def test_reservation_without_receipt_is_uncertain_and_prevents_completion(self):
        key = 1, 1, "B4"
        hold, _ = sidecars(key, self.trials[key], self.rows[1])
        report = review.reconcile([], [hold], [], self.rows, self.refs, self.blocks, set(), MANIFEST, CANDIDATE)
        self.assertEqual(report["status"], "INCONCLUSIVE")
        stats = report["execution"]["B4"]
        self.assertEqual((stats["reserved"], stats["attempted"], stats["unconfirmed"]), (1, 0, 1))
        self.assertEqual((stats["started"], stats["terminal"], stats["missing"]), (1, 0, 48))

    def test_changed_sidecar_or_reservation_cannot_validate_an_otherwise_valid_choice(self):
        key = 1, 1, "B3"
        t = self.trials[key]
        hold, wire = sidecars(key, t, self.rows[1])
        for booked, received in ((hold | dict(manifest="wrong"), wire),
                                 (hold | dict(wire_bytes=2), wire),
                                 (hold, wire | dict(transport=None))):
            with self.assertRaises(ValueError):
                review.grade_trial(t, self.rows[1], self.refs[1], self.blocks[1, 1], booked, received, MANIFEST)

    def test_service_failure_counts_http_but_uncertain_delivery_blocks_the_comparison(self):
        trials = deepcopy(self.trials)
        for rep, stage in enumerate(("http", "delivery_unknown"), 1):
            t = trials[1, rep, "B1"]
            t["transport"].update(audit=None, stage=stage, http_status=503 if stage == "http" else None)
            t["proposal"].update(reason="TRANSPORT", status="TRANSPORT", returned_model=None,
                                 schema_checked=False, schema_valid=None, finish_reason=None, log_ref=None, usage=None)
            t["navigation"].update(origin="fallback", reference="unchecked", reason="TRANSPORT")
        report = self.reconcile(list(trials.values()))
        events = report["execution"]["B1"]
        self.assertEqual((events["http"], events["unknown_delivery"], events["attempted"]), (47, 1, 48))
        self.assertEqual((report["arms"]["B1"]["rescued"], report["status"]), (2, "INCONCLUSIVE"))

    def test_partial_tokens_zero_and_inconsistent_counts(self):
        partial = token_counts(dict(input=329, candidate=21, thought=None, total=350), None)
        self.assertNotIn("thought", partial)
        priced = cost("B1", [partial], 1)
        self.assertEqual((priced["known_nano_usd"], priced["incremental_usd"]), (325500, None))
        self.assertEqual(cost("B4", [ZERO]*48, 1)["incremental_usd"], 0)
        for delta in (dict(input=True), dict(candidate=-1), dict(total=1), dict(thought=16385)):
            with self.assertRaises(ValueError):
                token_counts(ZERO | delta, None)


if __name__ == "__main__":
    unittest.main()
