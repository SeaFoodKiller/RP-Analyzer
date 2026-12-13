"""Independent F03 and subset admission challenges. No network, SDK or reference file."""

from copy import deepcopy
import unittest

from ...datasets.dev.closure.fix_inputs import faults
from . import live_checks, live_score, score, suffix_score
from .admission import digest
from .live_metrics import dispatch_policy


class StopSequence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo = live_checks.IndependentLiveReview()
        cls.demo.setUpClass()
        cls.trials = list(cls.demo.trials.values())
        cls.plan = live_score.PLAN
        cls.events = faults()

    def records(self, events):
        records = deepcopy(self.trials)
        for event, t in zip(events, (t for t in records if t["arm"] != "A")):
            if event == "200":
                continue
            transport = t["transport"]
            status = "TRANSPORT"
            if event == "identity":
                status = "IDENTITY"
                transport["audit"]["strict"] = status
            else:
                code = int(event) if event.isdigit() else None
                transport.update(audit=None, stage="http" if code else event, http_status=code)
                if code in (401, 403):
                    status = "REFUSED"
            t["proposal"].update(status=status, reason=status, schema_checked=False, schema_valid=None,
                                 log_ref=None, usage=live_checks.ZERO if event == "identity" else None,
                                 returned_model=None, finish_reason=None)
            t["navigation"].update(origin="fallback", reference="unchecked", reason=status)
        return records

    def test_producer_events_admission(self):
        self.assertEqual(digest(self.events), "000261b27bda94e81a89ad0af9c7c4c3a22ffa645a7141e315a1e843aee7747e")

    def test_reject_first_continuation_after_global_stop(self):
        for events, reason, trigger in (
            (self.events["auth_401"], "http_401", 2),
            (self.events["auth_403"], "http_403", 2),
            (self.events["outage"], "three_outages", 4),
            (("502", "connection", "504"), "three_outages", 4),
            (("delivery_unknown",), "delivery_unknown", 2),
        ):
            with self.subTest(events=events):
                report = self.demo.reconcile(self.records(events))
                self.assertEqual(report["status"], "INCONCLUSIVE")
                result = report["policy"]
                self.assertEqual(result["status"], "REJECTED")
                self.assertEqual(result["first_violation"], dict(
                    key=self.plan[trigger], trigger=trigger, cause=reason, position=trigger + 1))

    def test_recovery_between_failures_resets_streak(self):
        result = self.demo.reconcile(self.records(self.events["interrupted"]))
        self.assertEqual((result["status"], result["policy"]["status"]), ("COMPLETE", "OK"))

    def test_stopped_arm_and_other_arms(self):
        records = self.records(self.events["identity"])
        blocked = self.demo.reconcile(records)["policy"]
        self.assertEqual(blocked["first_violation"]["position"], 6)
        legal = self.demo.reconcile(records[:2] + [t for t in records[2:] if t["arm"] != "B1"])
        self.assertEqual(legal["policy"]["status"], "STOPPED")
        self.assertEqual(legal["execution"]["B2"]["checked_ok"], 48)
        self.assertEqual(legal["inventory"]["verified"], 193)

    def test_only_baselines_may_follow_auth_denial(self):
        records = self.records(self.events["auth_403"])
        result = self.demo.reconcile(records[:2] + [t for t in records[2:] if t["arm"] == "A"])
        self.assertEqual(result["policy"]["status"], "STOPPED")
        self.assertEqual(result["inventory"]["verified"], 49)
        self.assertEqual(result["status"], "INCONCLUSIVE")

    def test_missing_receipt_stops_before_terminal_and_survives_fallback(self):
        a, b, c = self.plan[:3]
        holds = {b: [{}]}
        for terminals in ({a: [{}]}, {a: [{}], b: [{"navigation": {"origin": "fallback"}}]}):
            result = dispatch_policy(self.plan, terminals, holds, {})
            self.assertEqual(result["global_stop"], dict(position=2, reason="delivery_unknown"))
            continued = dispatch_policy(self.plan, terminals, holds | {c: [{}]}, {})
            self.assertEqual(continued["first_violation"]["position"], 3)

    def test_receipt_before_terminal_still_triggers_auth_stop(self):
        a, b, c = self.plan[:3]
        refusal = {"transport": {"stage": "http", "http_status": 401}}
        decision = dispatch_policy(self.plan, {a: [{}]}, {b: [{}], c: [{}]}, {b: [refusal]})
        self.assertEqual(decision["first_violation"]["cause"], "http_401")

    def test_reordered_stream_with_unchanged_keys_is_rejected(self):
        a, b, c = self.plan[:3]
        result = dispatch_policy(self.plan, {a: [{}]}, {c: [{}], b: [{}]}, {})
        self.assertEqual(result["status"], "REJECTED")
        self.assertEqual(result["first_violation"]["cause"], "reordered_or_duplicate_reservations")


class BatchReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo = live_checks.IndependentLiveReview()
        cls.demo.setUpClass()
        cls.order = [key for key in live_score.PLAN[125:] if key[2] != "A"]
        cls.data = {name: [] for name in suffix_score.STREAMS}
        for key in cls.order:
            t = deepcopy(cls.demo.trials[key])
            t.update(run=suffix_score.RUN)
            hold, reply = live_checks.sidecars(key, t, cls.demo.rows[key[0]])
            start = dict(key=list(key), manifest=live_checks.MANIFEST)
            cls.data["starts"].append(start)
            cls.data["reservations"].append(hold)
            cls.data["permits"].append(dict(**start, request_sha256=hold["request_sha256"]))
            cls.data["receipts"].append(reply)
            cls.data["trials"].append(t)

    def bind(self, records):
        return suffix_score.bind_events(records, self.order, live_checks.MANIFEST, self.demo.rows)

    def grade(self, records, *, dry=False):
        policy, index = self.bind(records)
        self.assertIsNone(policy["first_violation"])
        return suffix_score.grade_batch(index, self.demo.rows, self.demo.refs, self.demo.blocks, set(),
                                        live_checks.MANIFEST, live_checks.CANDIDATE, dry)

    def test_all_teaching_pairs_and_coverage(self):
        self.assertEqual(digest(self.order), suffix_score.SUFFIX)
        outcomes, rescues, valid = self.grade(self.data)
        self.assertEqual((len(outcomes), sum(rescues.values()), sum(valid.values())), (92, 0, 92))
        for case, rep, arm in self.order:
            outcomes[case, rep, "A"] = score.Grade(success=True)
        arms = suffix_score.report_arms(self.data["trials"], self.data["receipts"], self.order,
                                        outcomes, self.demo.refs, holds=self.data['reservations'],
                                        permits=self.data['permits'])
        for stats in arms.values():
            self.assertEqual((stats["pairs"], stats["direct"], stats["verified"]["both"]), (23, 23, 23))

    def test_old_unknown_and_swapped_or_duplicate_starts_rejected(self):
        for operation in ("unknown", "swap", "duplicate", "missing"):
            records = deepcopy(self.data)
            starts = records["starts"]
            if operation == "unknown":
                starts[0]["key"] = [5, 1, "B3"]
            elif operation == "swap":
                starts[0], starts[1] = starts[1], starts[0]
            elif operation == "duplicate":
                starts.append(starts[0])
            else:
                starts.pop()
            self.assertEqual(self.bind(records)[0]["status"], "REJECTED")

    def test_reject_bad_permit_and_unplanned_arm(self):
        records = deepcopy(self.data)
        records["permits"][1]["request_sha256"] = "another"
        with self.assertRaises(ValueError):
            self.bind(records)
        records["starts"][0]["key"] = [4, 2, "B7"]
        with self.assertRaises(ValueError):
            self.bind(records)

    def test_dry_schedule_and_receipts_never_count_as_live(self):
        entries = deepcopy(self.data)
        for t in entries["trials"]:
            t.update(run=suffix_score.DRY, mode="dry")
            p = t["proposal"]
            choices = [*t["mapping"], None]
            pointer = choices[int(t["view_sha256"], 16) % len(choices)]
            p.update(live_sends=0, mock_sends=1, log_ref=pointer, usage=None)
            t["navigation"].update(pointer=pointer)
            t["transport"]["audit"]["token_fields"] = suffix_score.UNKNOWN
        self.assertFalse(self.grade(entries, dry=True)[0])
        for t in entries["trials"]:
            t.update(run=suffix_score.RUN, mode="live")
        with self.assertRaises(ValueError):
            self.grade(entries)

    def test_unconfirmed_permit_retains_fallback_but_no_paired_credit(self):
        first = {name: records[:1] for name, records in deepcopy(self.data).items()}
        first["receipts"].clear()
        t = first["trials"][0]
        t["transport"] = None
        t["proposal"] = dict(status="DELIVERY_UNKNOWN", reason="DELIVERY_UNKNOWN", live_sends=None,
                             mock_sends=0, usage=None, request_sha256=first["permits"][0]["request_sha256"])
        t["navigation"].update(origin="fallback", reason="DELIVERY_UNKNOWN", reference="unchecked")
        self.assertEqual(self.bind(first)[0]["global_stop"]["reason"], "delivery_unknown")
        graded, rescued, valid = self.grade(first)
        self.assertEqual((len(graded), rescued[t["arm"]], len(valid)), (0, 1, 0))
        t["proposal"]["live_sends"] = 0
        with self.assertRaises(ValueError):
            self.grade(first)

    def test_credential_error_must_stop_before_next_start(self):
        first = {name: records[:1] for name, records in deepcopy(self.data).items()}
        t = first["trials"][0]
        t["proposal"].update(status="TRANSPORT", reason="TRANSPORT", returned_model=None, log_ref=None,
                             schema_valid=None, schema_checked=False, finish_reason=None, live_sends=0, usage=None)
        t["transport"].update(stage="credential", http_status=None, audit=None)
        t["navigation"].update(origin="fallback", reason="TRANSPORT", reference="unchecked")
        self.assertFalse(self.grade(first)[0])
        first["starts"].append(self.data["starts"][1])
        self.assertEqual(self.bind(first)[0]["first_violation"]["cause"], "not_sent")

    def test_unsent_needs_evidence_and_no_permit(self):
        first = {name: records[:1] for name, records in deepcopy(self.data).items()}
        t = first["trials"][0]
        first["permits"].clear()
        first["receipts"].clear()
        t["transport"] = None
        t["proposal"] = dict(status="BLOCKED", reason="DEADLINE", live_sends=0, mock_sends=0, usage=None)
        t["navigation"].update(origin="fallback", reason="BLOCKED", reference="unchecked")
        with self.assertRaises(ValueError):
            self.grade(first)
        first["not_sent"] = [dict(**first["starts"][0], reason="DEADLINE")]
        self.assertFalse(self.grade(first)[0])
        first["permits"] = [self.data["permits"][0]]
        with self.assertRaises(ValueError):
            self.bind(first)


if __name__ == "__main__":
    unittest.main()
