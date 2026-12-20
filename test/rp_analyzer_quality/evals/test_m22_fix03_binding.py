"""Changing an application or observation invalidates even an otherwise identical passing grade."""

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from .datasets.dev.m22 import fix02
from .experiments.m21.trial import run_trial
from .m22.fix02_admission import PIN
from .m22.fix03_regrade import assignment, grader_id, measured_grade, verified_arm


class ComparisonReceipts(TestCase):
    def test_equal_scores_cannot_authorize_reassignment_or_a_different_observation(self):
        case = fix02.build()["sources"]["C02"]
        bundle = dict(pairs=[dict(key="C02", source="C02")], sources=dict(C02=case))
        app = dict(inputs=PIN, revision="1"*40, wheel="2"*64, driver="3"*64)
        plan = dict(inputs=PIN, revisions=dict(candidate=app["revision"]), driver=app["driver"], grader=grader_id())
        reader = sha256(Path(__file__).with_name("source.py").read_bytes()).hexdigest()
        obs = run_trial(case, measured=False) | dict(reader=reader, wheel=app["wheel"],
                                                   assignment=assignment("candidate", "C02", app))
        grade = measured_grade("candidate", "C02", case, obs, app)
        self.assertEqual(grade["grade"], 1)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            slot = root / "candidate" / "C02"
            slot.mkdir(parents=True)
            (root / "candidate.json").write_text(json.dumps(app))
            for change in ({}, {"arm": "baseline"}, {"revision": "4"*40}, {"key": "C03"},
                           {"wheel": "0"*64}, {"observations": "5"*64}):
                with self.subTest(change=change):
                    saved = grade | dict(binding=grade["binding"] | change)
                    (slot / "grade.json").write_text(json.dumps(saved))
                    (slot / "observations.json").write_text(json.dumps(obs))
                    if change:
                        with self.assertRaisesRegex(ValueError, "grade differs"):
                            verified_arm(root, "candidate", bundle, plan)
                    else:
                        verified_arm(root, "candidate", bundle, plan)
            (slot / "grade.json").write_text(json.dumps(grade))
            for changed in (dict(elapsed=39.5), dict(reader="6"*64), dict(wheel="7"*64),
                            dict(assignment=assignment("baseline", "C02", app))):
                (slot / "observations.json").write_text(json.dumps(obs | changed))
                with self.subTest(changed=changed), self.assertRaises(ValueError):
                    verified_arm(root, "candidate", bundle, plan)
