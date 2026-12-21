"""Public scope regressions. Use the same entry point as an authorized analysis."""
from unittest import TestCase
from .test_analysis import view
from rp_analyzer_agent.understanding.interpret import interpret
from rp_analyzer_agent.understanding.verify import supports


class Scopes(TestCase):
    def test_cells(self):
        for text in ("task|state|check\nIF|WAITING|7\nFO|CHECKING_FAILED|2",
                     "state|check|task\nWAITING|7|IF\nCHECKING_FAILED|2|FO"):
            v = view(text, goal="CCD")
            states = [r for r in interpret(v)["report"] if r["role"] == "observed"]
            self.assertEqual([(r["subject"], r["phase"], r["value"]) for r in states],
                             [("IF","check #7","WAITING"),("FO","check #2","CHECKING_FAILED")])
            self.assertTrue(all(len(r["evidence"]) == 2 for r in states))
            self.assertTrue(supports(states[0] | dict(subject="FO"), v))

    def test_two_rounds_one_second(self):
        v = view("IF[4] @ 01:23:00 HKT -> WAITING | IF[5] @ 01:23:00 HKT -> PROCESSING",
                 "holds on IF[4] = FO:CHECKING_FAILED", goal="CCD")
        rows = interpret(v)["report"]
        self.assertEqual([r["value"] for r in rows if r["role"]=="observed"],["WAITING","PROCESSING"])
        self.assertNotIn("conflict", [r["role"] for r in rows])
        self.assertNotIn("blockers",interpret(v)["gaps"])

    def test_same_revision(self):
        for revision, missing in [(2,True),(3,False)]:
            v = view("CCD C7 revision 3 | IF check #2 WAITING",
                     f"CCD C7 revision {revision} | IF check #2 blockers: TIME", goal="CCD")
            self.assertEqual("blockers" in interpret(v)["gaps"],missing)

    def test_status_conflict(self):
        for n in (1,2):
            r = interpret(view("IF check #1 WAITING", f"IF check #{n} COMPLETED", goal="CCD"))
            clashes = [c for c in r["report"] if c["role"] == "conflict"]
            self.assertEqual(len(clashes),int(n==1))
            self.assertEqual(len([s for s in r["report"] if s["role"]=="observed"]),2)
            if clashes:
                self.assertEqual(len(clashes[0]["evidence"]),2)

    def test_receipt_date(self):
        for day in ("01","02"):
            r = interpret(view("2026-03-01 stock leg 73:2 SETTLED",
                               f"2026-03-{day} cash leg 73:2 PENDING",goal="Exercise"))
            self.assertEqual("cash receipt" in r["gaps"],day=="02")
            self.assertNotIn("conflict",[s["role"] for s in r["report"]])

    def test_proof_cannot_be_a_plan(self):
        for suffix in ("Plan: G9 receiver confirmed.", "G8 receiver confirmed.", "G9 receiver not confirmed."):
            self.assertIn("receiving confirmation",interpret(view("Give-up G9 PENDING", suffix,
                           goal="Give-up"))["gaps"])

    def test_account_specific(self):
        v = view("A-HOUSE VA report R3 expected 65 HKD actual 61 HKD.",
                 "B-HOUSE report R3 engine used V1.")
        self.assertIn("engine price version",interpret(v)["gaps"])

    def test_round_in_structured_records(self):
        for text in ('Poll :: time=08:00:00 / scope=IF / attempt=9 / status=WAITING',
                     'Poll\ntime | scope | attempt | status\n08:00:00 | IF | 9 | WAITING',
                     'Poll {"time":"08:00:00","scope":"IF","attempt":9,"status":"WAITING"}',
                     'Waiting on :: scope=IF / attempt=9 / blockers=TIME, FO:SCHEDULED'):
            v=view(text,goal="CCD")
            event, = [r for r in interpret(v)["report"] if r["role"] in ("observed","blocked_by")]
            self.assertEqual(event["phase"], "check #9")
            self.assertTrue(supports(event | {"phase":""}, v))

    def test_not_a_submission(self):
        v=view('Close :: request=G3 / status=ACCEPTED','Take-Up G3 decision ACCEPTED',goal="Give-up")
        self.assertNotIn("accepted",[r["role"] for r in interpret(v)["report"]])

    def test_receipt_not_ack_and_header_not_lost(self):
        v=view('接着收到 C 给 G8 的回覆，ACCEPTED。',goal="Give-up")
        self.assertNotIn("accepted",[r["role"] for r in interpret(v)["report"]])
        v=view("2026-09-11 CCD C1 revision 2 check #8","State | Task\nWAITING | IF\nFAILED | FO",goal="CCD")
        self.assertEqual(["check #8"]*2, [r["phase"] for r in interpret(v)["report"] if r["role"]=="observed"])
