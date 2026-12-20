"""Public receipt controls. No collector, database or human review is required."""

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time_ns
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from .datasets.dev.m22 import fix02, fix03
from .datasets.dev.m2eval import regression
from .experiments.m21.trial import run_trial
from .experiments.m2eval import annotations
from .experiments.m2eval.projection import BASE
from .m22.fix03_audit import verify_evidence
from .m22.fix03_regrade import assignment, driver_id, grader_id, measured_grade
from .test_m21_rp import replay


class ReceiptControls(TestCase):
    def test_each_retained_item_must_have_finished_at_capture(self):
        case = fix03.build()["sources"]["complete"]
        plan = dict(change="intact", source="complete")
        result = replay(case)[0]["investigation"]
        items = [row for row in result["evidence"] if row["source"] == "items"]
        self.assertEqual(len(items), 3)
        for row in items:
            end = datetime.fromisoformat(row["endTime"])
            row["capturedAt"] = (end - timedelta(microseconds=1)).isoformat()
            with self.subTest(item=row["id"]), self.assertRaisesRegex(ValueError, "item provenance"):
                verify_evidence(plan, case, result)
            row["capturedAt"] = end.astimezone(timezone(timedelta(hours=8))).isoformat()
            verify_evidence(plan, case, result)

    def test_teaching_requires_its_own_worker_and_grade_before_registration(self):
        comparison = fix02.build()
        lesson = regression.build()
        app = dict(revision="1"*40, wheel="2"*64, driver=driver_id(), inputs=fix02.INPUTS_SHA256)
        plan = dict(driver=app["driver"], inputs=app["inputs"], grader=grader_id(), repeat=1,
                    revisions=dict(baseline=BASE, candidate=app["revision"]),
                    keys=[p["key"] for p in comparison["pairs"]])
        reader = sha256(Path(__file__).with_name("source.py").read_bytes()).hexdigest()
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            slot = root / "teaching" / "H7X4"
            slot.mkdir(parents=True)
            (root / "candidate.json").write_text(json.dumps(app))
            args = SimpleNamespace(folder=root, receipts=root / "export", rerun=slot,
                                   teaching=root / "input.json", review=root / "mock.json")
            args.teaching.write_text(json.dumps(lesson, sort_keys=True, ensure_ascii=False) + "\n")
            args.receipts.mkdir()
            args.review.write_text("{}")
            dataset = dict(dataset="d", version="v", examples={})
            (args.receipts / "dataset.json").write_text(json.dumps(dataset))
            for arm, key, case in (("candidate", "C03", comparison["sources"]["C03"]),
                                   ("teaching", "H7X4", lesson["source"])):
                worker = app if arm == "candidate" else app | dict(inputs=regression.INPUTS_SHA256)
                start = time_ns()
                observed = run_trial(case, measured=True) | dict(
                    reader=reader, wheel=app["wheel"], assignment=assignment(arm, key, worker),
                    start_ns=start, end_ns=time_ns())
                observed["measured"] = asdict(observed["measured"])
                grade = measured_grade(arm, key, case, observed, worker)
                self.assertEqual((grade["grade"], observed["result"]["report"]["stopReason"]), (1, "denied"))
                (slot / "observations.json").write_text(json.dumps(observed))
                (slot / "grade.json").write_text(json.dumps(grade))
                with (patch.object(annotations, "examples", return_value=dataset),
                      patch.object(annotations, "public_review") as consent,
                      patch.object(annotations, "register", side_effect=RuntimeError("mock upload")) as receiver):
                    if key == "C03":
                        with self.assertRaisesRegex(ValueError, "wrong execution assignment"):
                            annotations.teach(args, plan, {"candidate": {}}, publish=True)
                        consent.assert_not_called()
                        receiver.assert_not_called()
                        self.assertFalse((args.receipts / "teaching").exists())
                    else:
                        with self.assertRaisesRegex(RuntimeError, "mock upload"):
                            annotations.teach(args, plan, {"candidate": {}}, publish=True)
                        receiver.assert_called_once()
