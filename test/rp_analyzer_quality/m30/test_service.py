"""Fast checks for the in-memory wire contract and the local drill exception."""

import json
import os
from pathlib import Path
import secrets
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from rp_analyzer_agent.adapters.reportportal.access import Unreadable
from rp_analyzer_agent.recovery.database import Stop
from rp_analyzer_agent.service.api import app
from rp_analyzer_agent.service.config import Settings
from rp_analyzer_agent.service.evidence import ProjectReader, ProjectScope, current_project
from rp_analyzer_agent.service.messages import Status, Submit
from rp_analyzer_agent.service.operations import Access, Refusal
from rp_analyzer_agent.service.projection import claims

ROOT = Path(__file__).resolve().parents[3]
SAMPLES = ROOT / "examples/m30"


class Contract(unittest.TestCase):
    def test_closed_inputs_refuse_extras_and_non_integer_ids(self):
        message = json.loads((SAMPLES / "messages.json").read_text())["Submit"]
        self.assertEqual(Submit(**message).launch_id, 10562)
        for invalid in ({"role": "writer"}, {"launch_id": True}, {"launch_id": 1.0}, {"failed_item_id": "9"}):
            with self.subTest(invalid=invalid), self.assertRaises(ValidationError):
                Submit(**(message | invalid))

    def test_status_requires_reason_and_report_consistency(self):
        raw = json.loads((SAMPLES / "messages.json").read_text())["Status"]
        for state, reason, available in (("COMPLETED", None, False), ("QUEUED", None, True),
                                         ("STOPPED", "INTERNAL_ERROR", False), ("FAILED", None, False)):
            with self.assertRaises(ValidationError):
                Status.model_validate_json(json.dumps(raw | dict(status=state, reason=reason,
                                                                report_available=available)))

    def test_unknown_or_duplicate_parameters_do_not_reach_storage(self):
        client = TestClient(app)
        base = "/api/v1/investigations"
        with patch("rp_analyzer_agent.service.api.audit_failure"), patch("rp_analyzer_agent.service.api.connect") as db:
            for suffix in ("/abc?revision=1&revision=1", "/abc?unknown=bad", "/abc?revision=1.0",
                           "/abc/revisions?limit=+1", "/abc/revisions/-1/report"):
                response = client.get(base + suffix, headers={"X-Analyzer-Project": "lab"})
                self.assertEqual(response.status_code, 422)
                self.assertEqual(set(response.json()), {"request_id", "code"})
            db.assert_not_called()

    def test_projection_refuses_a_nonpublished_claim(self):
        result = dict(report=dict(facts=["attempt_failed"], attemptId=11),
                      claims=[dict(id="attempt_failed", kind="attempt_failed", attemptId=11,
                                   support=["item:11"], oppose=[])],
                      decisions=[dict(claimId="attempt_failed", published=False,
                                      missing=[], checked=["item:11"], disposition="verified")])
        with self.assertRaises(Stop):
            claims(result, "facts")
        result["decisions"][0]["published"] = True
        self.assertEqual(claims(result, "facts")[0].evidence_refs, ["item:11"])


class Registry(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((SAMPLES / "bindings.json").read_text())
        self.data.pop("example_only")
        for p in self.data["projects"]:
            p.update(origin="http://127.0.0.1:40001")
        self.keys = {x["credential_ref"]: secrets.token_hex(24)
                     for x in self.data["callers"] + self.data["projects"]}
        self.enterContext(patch.dict(os.environ, self.keys))

    def test_two_keys_cannot_masquerade_as_two_readers(self):
        first, second = self.data["projects"]
        Settings(**self.data)
        second.update(reader_id=first["reader_id"])
        with self.assertRaises(ValidationError):
            Settings(**self.data)

    def test_identical_tokens_and_remote_origins_are_rejected(self):
        with patch.dict(os.environ, RP_TRADING_KEY=self.keys["RP_CLEARING_KEY"]):
            with self.assertRaises(ValidationError):
                Settings(**self.data)
        self.data["projects"][0].update(origin="http://other.invalid")
        with self.assertRaises(ValidationError):
            Settings(**self.data)

    def test_recheck_caller_grants(self):
        first = Access("correlation", "submit")
        token = self.keys["ANALYZER_CI_CALLER"]
        self.assertEqual(first.authorize(Settings(**self.data), token, "clearing-lab").project, "clearing-lab")
        self.data["callers"][0]["grants"].clear()
        with self.assertRaises(Refusal) as error:
            first.authorize(Settings(**self.data), token, "clearing-lab")
        self.assertEqual(error.exception.status, 403)

    def test_local_exception_is_single_project_and_exact_target_only(self):
        sample = dict(launch_id=5, failed_item_id=7, launch_uuid="l", item_uuid="i")
        project = self.data["projects"][0]
        project.update(local_admin_sample=sample, environment="sim", reader_id="local",
                       rp_project="local_personal", origin="http://rp-2607.localhost:18080")
        with self.assertRaises(ValidationError):
            Settings(**self.data)
        self.data.update(projects=[project], callers=self.data["callers"][:1])
        settings = Settings(**self.data)
        scope = settings.projects[0].scope()
        job = dict(binding_id=project["binding_id"], spec=scope | dict(policy="rp-service-1"),
                   launch_id=5, failed_item_id=8)
        with patch("rp_analyzer_agent.service.evidence.verify_binding"), self.assertRaisesRegex(Stop, "INVALID_TARGET"):
            current_project(None, settings, job)

    def test_admin_and_ordinary_readers_are_never_interchangeable(self):
        reader = object.__new__(ProjectReader)
        reader.target = ProjectScope("local", "local_personal")
        admin = dict(userId="local", userRole="ADMINISTRATOR",
                     assignedProjects={"local_personal": {"projectRole": "PROJECT_MANAGER"}})
        with self.assertRaises(Unreadable):
            reader.verify_identity(admin)
        reader.sample = True
        reader.verify_identity(admin)
        with self.assertRaises(Unreadable):
            reader.verify_identity(admin | {"userRole": "USER"})
