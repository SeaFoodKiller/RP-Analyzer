"""Check public replay inputs and injection positions without an investigation or a database."""

from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .datasets.dev.m21.fix01 import FIRST, LAST, LOGS, PREFIX, ROOT
from .datasets.dev.m22.inputs import RETRIES, USERS, inventory, load_inventory, snapshot


class RecoveryInputs(unittest.TestCase):
    def setUp(self):
        self.bundle = inventory()
        self.sources = self.bundle["sources"]
        self.scripts = self.bundle["scenarios"]

    def test_required_sources_and_identity_faults_are_used_by_the_seven_groups(self):
        self.assertEqual(Counter(key[:2] for key in self.scripts), dict(S1=5, S2=1, S3=9, S4=4, S5=5, S6=11, S7=10))
        sources, identities = set(), set()
        for script in self.scripts.values():
            sources.add(script["source"])
            self.assertEqual(script["events"][0], "admit")
            for event in script["events"]:
                if event.startswith(("switch:", "parallel:", "redeliver:")):
                    sources.add(event.split(":")[1])
                if event.startswith("identity:"):
                    identities.add(event.split(":")[1])
        self.assertEqual(sources, set(self.sources))
        self.assertEqual(identities, set(self.bundle["identity"]))
        for case in self.sources.values():
            self.assertEqual(set(case), {"target", "responses"})

    def test_omissions_block_even_when_the_missing_reply_was_a_timeout(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "inputs.json"

            def save(bundle: dict) -> None:
                path.write_text(json.dumps(bundle, sort_keys=True) + "\n", encoding="utf-8")

            save(inventory())
            self.assertEqual(load_inventory(path), self.bundle)
            for group in ("sources", "scenarios", "identity"):
                for key in self.bundle[group]:
                    with self.subTest(group=group, key=key):
                        changed = deepcopy(self.bundle)
                        del changed[group][key]
                        save(changed)
                        with self.assertRaises(ValueError):
                            load_inventory(path)
            del self.sources["page2_timeout"]["responses"][LAST]
            save(self.bundle)
            with self.assertRaises(ValueError):
                load_inventory(path)

    def test_page_two_faults_preserve_the_entire_twenty_row_prefix(self):
        complete = self.sources["complete"]
        replies = complete["responses"]
        self.assertEqual(replies[FIRST]["body"]["page"]["totalElements"], 0)
        self.assertEqual(len(replies[PREFIX]["body"]["content"]), 20)
        self.assertEqual(replies[PREFIX]["body"]["page"]["totalElements"], 21)
        last, = replies[LAST]["body"]["content"]
        self.assertEqual(json.loads(last["message"])["assertion"]["actual"], "QUEUED")
        for name, reply in (("page2_timeout", dict(status=None, body=None)),
                            ("page2_missing", dict(status=404, body=None)),
                            ("denied_stale", replies[LAST] | dict(status=403))):
            changed = deepcopy(complete)
            changed["responses"][LAST] = reply
            self.assertEqual(self.sources[name], changed)

    def test_continuous_and_interrupted_pairs_differ_only_by_the_page_one_barrier(self):
        for single, restart in (("S7-complete", "S3-page1"), ("S7-page2_timeout", "S7-resume_timeout")):
            control = self.scripts[single]
            self.assertEqual(control["events"], ["admit", "run"])
            self.assertEqual(self.scripts[restart], control | dict(events=["admit", "kill:page1", "resume"]))
        self.assertEqual(self.scripts["S7-exact"]["http_limit"], self.scripts["S7-short"]["http_limit"] + 1)

    def test_even_a_message_change_with_the_same_page_totals_changes_the_business_snapshot(self):
        base = self.sources["complete"]
        altered = deepcopy(base)
        altered["responses"][LAST]["body"]["content"][0]["message"] = (
            altered["responses"][LAST]["body"]["content"][0]["message"].replace("QUEUED", "CANCELLED")
        )
        self.assertEqual(self.sources["same_total"], altered)
        self.assertNotEqual(snapshot(base), snapshot(altered))
        for fault in self.bundle["identity"].values():
            changed = deepcopy(base)
            changed["responses"][USERS] = fault
            self.assertEqual(snapshot(base), snapshot(changed))

    def test_late_changes_preserve_subject_and_cutoff(self):
        for key, script in self.scripts.items():
            if key.startswith("S5-"):
                before = self.sources[script["source"]]
                switch, = [event for event in script["events"] if event.startswith("switch:")]
                after = self.sources[switch.split(":")[1]]
                self.assertEqual(before["target"], after["target"])
                self.assertNotEqual(snapshot(before), snapshot(after))
        late = self.sources["late_log"]["responses"]
        old = self.sources["complete"]["responses"]
        added, *rest = late[PREFIX]["body"]["content"] + late[LAST]["body"]["content"]
        self.assertEqual(rest, old[PREFIX]["body"]["content"] + old[LAST]["body"]["content"])
        self.assertLess(added["time"], old[ROOT + "/item/79"]["body"]["endTime"])

    def test_only_one_b_row_reuses_the_earlier_owner_id_after_the_checkpoint(self):
        separate = self.sources["distinct"]
        replies = separate["responses"]
        earlier, = replies[FIRST]["body"]["content"]
        row = replies[PREFIX]["body"]["content"][8]
        self.assertNotEqual(earlier["itemId"], row["itemId"])
        self.assertNotEqual(earlier["id"], row["id"])
        row["id"] = earlier["id"]
        self.assertEqual(separate, self.sources["shared"])
        self.assertEqual(self.scripts["S3-shared"]["events"], ["admit", "kill:a_checkpoint", "resume"])

    def test_same_name_peer_has_disjoint_locations_and_log_ids(self):
        main, peer = (self.sources[key]["responses"] for key in ("complete", "peer"))
        self.assertEqual(set(main) & set(peer), {USERS})
        original, other = main[ROOT + "/item/62"]["body"], peer[ROOT + "/item/63"]["body"]
        self.assertEqual(original["name"], other["name"])
        for key in ("testCaseId", "id", "uuid", "launchId"):
            self.assertNotEqual(original[key], other[key])
        rows = [row for page in (1, 2) for row in peer[LOGS.format(80, page)]["body"]["content"]]
        self.assertEqual({row["itemId"] for row in rows}, {80})
        self.assertEqual({row["id"] for row in rows}, set(range(1910, 1931)))

    def test_retry_status_and_conflicting_retry_link_change_separately(self):
        failed = self.sources["retry_failed"]
        replies = failed["responses"]
        self.assertEqual(replies[LOGS.format(101, 1)]["body"]["content"], [])
        later, = replies[LOGS.format(102, 1)]["body"]["content"]
        self.assertEqual(later["itemId"], 102)
        for name, owners in (("retry_failed", [101, 104]), ("ambiguous", [101, 101])):
            listed = self.sources[name]["responses"][RETRIES]["body"]["content"]
            self.assertEqual([item["retries"][0]["id"] for item in listed], owners)
            self.assertEqual(listed[0]["name"], listed[1]["name"])
            for item in listed:
                self.assertEqual(item, self.sources[name]["responses"][f"{ROOT}/item/{item['id']}"]["body"])
        replies[ROOT + "/item/102"]["body"]["status"] = "PASSED"
        replies[RETRIES]["body"]["content"][0]["status"] = "PASSED"
        self.assertEqual(failed, self.sources["retry_passed"])
