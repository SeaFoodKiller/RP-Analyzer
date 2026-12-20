"""Check QA-facing facts on synthetic pages or the public development readback.

python -m test.rp_analyzer_quality.m31.test_rp_semantics --lab LAB/rp
"""

import argparse
from pathlib import Path
import re
import unittest

from test.rp_analyzer_quality.m31 import parity


def synthetic_pages(family: str) -> tuple[dict, dict]:
    """Exercise the same archived reader without requiring RP or local captures in CI."""
    from test.rp_analyzer_quality.m31.faults import source

    title, lines = {
        "J02": ("Check the daily VA for Q-HOUSE", [
            "Business date 2025-12-31.",
            "Requested a VA account check.",
            "Report R4 revision 3, 2025-12-31. Q-HOUSE VA total 800 HKD. The SIM-X component is 800 HKD.",
            "Q-HOUSE VA account total R4 revision 3. Expected 900 HKD, actual 800 HKD.",
        ]),
        "J12": ("Check early exercise", [
            "Test plan — Check exercise in whole shares.",
            "A requested early exercise of 5 contracts.",
            "The fractional cash leg for 6:2 reads SETTLED.",
            "Early delivery 6:2. Expected 420 shares, actual 415 shares.",
        ]),
        "J19": ("Check IF readiness", [
            "Business day 2025-12-31.",
            "IF check #3 returned WAITING.",
            "Blockers for IF check #3 were FO:CHECKING_FAILED.",
            "IF check #3. Expected COMPLETED, actual WAITING.",
        ]),
    }[family]
    pages = {k: v["body"] for k, v in source.nested().items()}
    parent = pages[f"{source.ROOT}/item/{source.ORIGINAL}"]
    parent["name"] = "Scenario: " + title
    pages[source.LAST]["content"][0]["message"] = "Observation recorded."
    for owner, text in zip(source.STEPS, lines, strict=True):
        pages[source.log_path(source.ROOT, owner, 1)]["content"][0]["message"] = text
    launch = pages[f"{source.ROOT}/launch/{source.LAUNCH}"]
    return dict(launch_id=launch["id"], launch_uuid=launch["uuid"],
                failed_item_id=parent["id"], item_uuid=parent["uuid"]), pages


def original_logs(locator: dict, pages: dict) -> list[dict]:
    parent = locator["failed_item_id"]
    owners = {r["id"] for k, r in pages.items() if "/item/" in k and r.get("parent") == parent}
    owners.add(parent)
    return [r for k, page in pages.items() if "/log?" in k for r in page["content"]
            if r["itemId"] in owners and not r.get("binaryContent")
            and r.get("message") and not r["message"].startswith("##")]


def cited_logs(fact: dict) -> set[int]:
    return {int(ref.split(":log:")[1].split(":")[0]) for ref in fact["evidence_refs"] if ":log:" in ref}


def facts(report: dict, kind: str) -> list[dict]:
    return [f for f in report["facts"] if f["kind"] == kind]


class OriginalBusiness(unittest.TestCase):
    lab: Path | None = None

    def case(self, family: str):
        if self.lab is None:
            return synthetic_pages(family)
        locator = parity.read(self.lab / "locators.json")[family]
        path = locator["readback"]
        self.assertRegex(path, family + r"-[0-9a-f]{32}/readback\.json\Z")
        self.assertEqual((self.lab / path).resolve(), self.lab.resolve() / path)
        return locator, parity.read(self.lab / path)

    def adjustment(self):
        locator, pages = self.case("J02")
        logs = original_logs(locator, pages)
        report, = [r for r in logs if "VA total 800 HKD" in r["message"]]
        assertion, = [r for r in logs if "actual 800 HKD" in r["message"]]
        self.assertNotEqual(report["id"], assertion["id"])
        self.assertIn("component is 800 HKD", report["message"])
        return locator, pages, report, assertion

    def check_total_sources(self, fact: dict, report: dict, assertion: dict, amount: str):
        self.assertEqual({report["id"], assertion["id"]}, cited_logs(fact))
        for row in (report, assertion):
            ref, = [r for r in fact["evidence_refs"] if f":log:{row['id']}:" in r]
            start, end = map(int, ref.split(":cp:")[1].split("-"))
            if row is assertion:
                self.assertEqual((0, len(row["message"])), (start, end))
            else:
                cited = row["message"][start:end]
                self.assertTrue(f"VA total {amount} HKD" in cited and "component" not in cited
                                and "revision 7" not in cited,
                                "The reference must isolate the account total")

    def test_actual_and_difference_cite_independent_report_and_assertion(self):
        locator, pages, report, assertion = self.adjustment()
        result = parity.investigate_archive(locator, pages)
        for kind, value in (("actual", "800 HKD"), ("derived", "-100 HKD")):
            with self.subTest(kind=kind):
                fact, = facts(result, kind)
                self.assertIn(value, fact["summary"])
                self.check_total_sources(fact, report, assertion, "800")

    def test_contrary_account_total_with_same_revision_withholds_actual_and_difference(self):
        locator, pages, report, assertion = self.adjustment()
        report["message"] = report["message"].replace("total 800 HKD", "total 801 HKD")
        result = parity.investigate_archive(locator, pages, expect_conflict=True)
        self.assertTrue(facts(result, "conflict"), "The contradictory account total was ignored")
        conflict, = facts(result, "conflict")
        self.check_total_sources(conflict, report, assertion, "801")
        self.assertFalse(facts(result, "actual") or facts(result, "derived"))

    def test_component_change_cannot_replace_the_account_total(self):
        locator, pages, report, _ = self.adjustment()
        report["message"] = report["message"].replace("component is 800 HKD", "component is 801 HKD")
        result = parity.investigate_archive(locator, pages)
        self.assertFalse(facts(result, "conflict"))
        self.assertIn("800 HKD", facts(result, "actual")[0]["summary"])
        self.assertIn("-100 HKD", facts(result, "derived")[0]["summary"])

    def test_other_scope_is_neither_corroboration_nor_conflict(self):
        for field, pattern, replacement in (("account", r"\b[A-Z]-HOUSE\b", "Z-HOUSE"),
                                            ("revision", r"revision \d+", "revision 7"),
                                            ("currency", r"\bHKD\b", "USD")):
            with self.subTest(field=field):
                locator, pages, report, assertion = self.adjustment()
                changed, n = re.subn(pattern, replacement, report["message"])
                self.assertGreater(n, 0)
                report["message"] = changed.replace("total 800", "total 801")
                result = parity.investigate_archive(locator, pages)
                self.assertFalse(facts(result, "conflict"))
                for kind in ("actual", "derived"):
                    self.assertEqual({assertion["id"]}, cited_logs(facts(result, kind)[0]))

    def test_each_header_governs_only_its_own_total_within_one_log(self):
        for matching_first in (True, False):
            with self.subTest(matching_first=matching_first):
                locator, pages, report, assertion = self.adjustment()
                matching = report["message"]
                other = re.sub(r"revision \d+", "revision 7", matching)
                self.assertNotEqual(matching, other)
                first, second = (matching, other) if matching_first else (other, matching)
                report["message"] = first + "\n" + second.replace("total 800 HKD", "total 801 HKD")
                result = parity.investigate_archive(locator, pages, expect_conflict=not matching_first)
                if matching_first:
                    self.assertFalse(facts(result, "conflict"))
                    self.check_total_sources(facts(result, "actual")[0], report, assertion, "800")
                    self.assertIn("-100 HKD", facts(result, "derived")[0]["summary"])
                else:
                    self.assertFalse(facts(result, "actual") or facts(result, "derived"))
                    self.check_total_sources(facts(result, "conflict")[0], report, assertion, "801")

    def test_only_the_real_exercise_request_counts(self):
        locator, pages = self.case("J12")
        logs = original_logs(locator, pages)
        plan, = [r for r in logs if r["message"].startswith("Test plan")]
        self.assertIn("exercise", plan["message"].lower())
        sent, = [r for r in logs if "requested" in r["message"].lower() and "5" in r["message"]]
        result = parity.investigate_archive(locator, pages)
        requests = facts(result, "request")
        self.assertEqual(1, len(requests))
        self.assertEqual({sent["id"]}, cited_logs(requests[0]))
        self.assertIn("5 contracts", requests[0]["summary"])

    def test_resolved_evidence_leaves_specific_guidance_without_inventing_a_gap(self):
        for family, gap, follow_up in (
            ("J12", "cash receipt", r"round|allocat|deliver|whole.share|entitlement|exercis"),
            ("J19", "blockers", r"\bFO\b|dependency|predecessor|failed check|readiness"),
        ):
            with self.subTest(family=family):
                locator, pages = self.case(family)
                result = parity.investigate_archive(locator, pages)["business"]
                self.assertNotIn(gap, result["gaps"])
                self.assertRegex(" ".join(result["next_check"]), re.compile(follow_up, re.I))

    def test_missing_evidence_still_prioritizes_the_open_question(self):
        for family, marker, gap, question in (
            ("J12", "fractional cash leg", "cash receipt", "cash"),
            ("J19", "blockers", "blockers", "blocker"),
        ):
            with self.subTest(family=family):
                locator, pages = self.case(family)
                missing = [r for r in original_logs(locator, pages) if marker in r["message"].lower()]
                self.assertTrue(missing)
                for r in missing:
                    r["message"] = "Observation unavailable."
                result = parity.investigate_archive(locator, pages)["business"]
                self.assertIn(gap, result["gaps"])
                self.assertIn(question, result["next_check"][0].lower())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab", type=Path, help="Use only local development readbacks")
    OriginalBusiness.lab = parser.parse_args().lab
    unittest.main(argv=[__file__], verbosity=2)
