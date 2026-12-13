"""Offline C.2 authorization, attempt retention and terminal controls."""

from contextlib import contextmanager
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest

from . import run
from .sender import read_key, inspect_envelope
import httpx
import json


@contextmanager
def rehearsal():
    original = os.umask(0o077)
    try:
        with TemporaryDirectory() as temp:
            folder = Path(temp).resolve()
            plan = {"sender": "fictional"}
            decision = dict(scope=run.SERIES, manifest=run.policy.checksum(plan), matrix=0, decision="Owner",
                            public_research_exception=True, sender=plan["sender"], expires=time.time()+60)
            run.write_once(folder / "c2-r2-release.json", decision)
            yield folder, plan
    finally:
        os.umask(original)


def record(folder: Path, plan: dict, outcome: str):
    with run.allocate(folder, plan, None) as (path, assignment, _):
        receipt = dict(mode="live", manifest_sha256=assignment["manifest"], technical=outcome)
        run.write_once(path / "receipt.json", receipt)
        result = assignment | dict(receipt=run.digest(path / "receipt.json"), mode="live",
                                   stage="connection", technical=outcome)
        run.write_once(path / "result.json", result)
    return path


class RetainFirstAttempt(unittest.TestCase):
    def test_technical_success_stops_even_when_the_log_did_not_help(self):
        for status in ("OK", "WITHHELD"):
            with rehearsal() as (root, plan):
                record(root, plan, status)
                with self.assertRaises(PermissionError):
                    run.next_attempt(root, plan, "connection")

    def test_without_diagnosis_or_corrective_record_no_second_start(self):
        with rehearsal() as (root, plan):
            first = record(root, plan, "FAILED")
            for cause in (None, "response", "connection"):
                with self.assertRaises(OSError), run.allocate(root, plan, cause):
                    self.fail()
            assignment = run.next_attempt(root, plan, "connection")
            review = dict(assignment=assignment, resolution="environment_corrected")
            run.write_once(root / "diagnosis-00000002.json", review)
            with run.allocate(root, plan, "connection") as (path, retry, _):
                self.assertEqual(retry["attempt"], 2)
                self.assertEqual(retry["previous"], run.digest(first / "result.json"))
                self.assertNotEqual(path, first)

    def test_incomplete_ledger_or_concurrent_start_blocks_reuse(self):
        with rehearsal() as (root, plan):
            with run.allocate(root, plan, None):
                with self.assertRaises(BlockingIOError), run.allocate(root, plan, None):
                    self.fail()
            with self.assertRaises(OSError), run.allocate(root, plan, None):
                self.fail()

    def test_previous_manifest_alone_cannot_qualify_a_different_first_result(self):
        with rehearsal() as (root, plan):
            first = record(root, plan, "FAILED")
            path = first / "result.json"
            path.write_bytes(run.policy.canonical_bytes(run.load(path) | dict(manifest=run.FIRST_MANIFEST)))
            with self.assertRaises(PermissionError):
                run.next_attempt(root, plan, "connection")

    def test_receipt_change_or_manifest_change_blocks_dispatch(self):
        with rehearsal() as (root, plan):
            with self.assertRaises(PermissionError):
                run.authorization(root, plan | dict(sender="different"))
            first = record(root, plan, "FAILED")
            (first / "receipt.json").write_bytes(b"{}")
            with self.assertRaises(PermissionError):
                run.next_attempt(root, plan, "connection")

    def test_expired_wrong_scope_and_matrix_permission_are_rejected(self):
        for edit in (dict(expires=1), dict(scope="other"), dict(matrix=192),
                     dict(public_research_exception=False)):
            with rehearsal() as (root, plan):
                path = root / "c2-r2-release.json"
                path.write_bytes(run.policy.canonical_bytes(run.load(path) | edit))
                with self.assertRaises(PermissionError):
                    run.authorization(root, plan)

    def test_literal_assignment_is_unique_and_never_evaluated(self):
        with rehearsal() as (root, plan):
            path = root / "example"
            fake = "x" * 30
            line = f'GEMINI_API_KEY="{fake}"\n'
            path.write_text("OTHER=ignored\n"+line)
            self.assertEqual(read_key(path), fake)
            for broken in (line+line, "", "GEMINI_API_KEY=$(false)"):
                path.write_text(broken)
                with self.assertRaises(PermissionError):
                    read_key(path)


class TechnicalEnvelope(unittest.TestCase):
    def sample(self, **metadata):
        part = dict(text='{"log_ref":null}', **metadata)
        candidate = dict(finishReason="STOP", content=dict(role="model", parts=[part]))
        return dict(modelVersion="gemini-3.8-flash", candidates=[candidate])

    def test_only_passive_fields_removed_and_original_rejection_kept(self):
        body = self.sample(thoughtSignature="YQ==")
        body["modelStatus"] = {"modelStage": "STABLE"}
        body["usageMetadata"] = dict(promptTokenCount=6, candidatesTokenCount=2, totalTokenCount=8)
        adapted, audit = inspect_envelope(httpx.Response(200, json=body))
        self.assertEqual(audit["strict"], "INVALID")
        self.assertTrue(audit["applied"])
        self.assertEqual(audit["projected"], "OK")
        self.assertIsNone(audit["token_fields"]["thought"])
        self.assertNotIn("YQ==", json.dumps(audit))
        self.assertEqual(adapted.json(), self.sample() | dict(usageMetadata=body["usageMetadata"]))

    def test_no_hidden_thought_tool_extra_content_or_malformed_field_is_repaired(self):
        for extra in (dict(thought=True), dict(functionCall={}), dict(extra="x"),
                      dict(thoughtSignature="invalid"), dict(thoughtSignature=1)):
            body = self.sample(**({"thoughtSignature": "YQ=="} | extra))
            response = httpx.Response(200, json=body)
            adapted, audit = inspect_envelope(response)
            self.assertFalse(audit["applied"])
            self.assertIs(response, adapted)

    def test_cannot_promote_different_identity_stop_reason_or_wrong_answer_shape(self):
        for edit in ("identity", "truncated", "parts", "schema", "root", "status", "duplicate"):
            body = self.sample(thoughtSignature="YQ==")
            candidate = body["candidates"][0]
            parts = candidate["content"]["parts"]
            if edit == "identity":
                body["modelVersion"] = "other"
            elif edit == "truncated":
                candidate["finishReason"] = "MAX_TOKENS"
            elif edit == "parts":
                parts.append({"text": "extra"})
            elif edit == "schema":
                parts[0]["text"] = '{"log_ref":null,"other":true}'
            elif edit == "duplicate":
                parts[0]["text"] = '{"log_ref":null,"log_ref":null}'
            elif edit == "root":
                body["other"] = "extra"
            else:
                body["modelStatus"] = {"modelStage": "RETIRED"}
            response = httpx.Response(200, json=body)
            adapted, audit = inspect_envelope(response)
            self.assertIs(response, adapted)
            self.assertFalse(audit["applied"])

    def test_original_success_duplicate_transport_and_zero_usage(self):
        body = self.sample()
        body["usageMetadata"] = dict(promptTokenCount=0, candidatesTokenCount=0,
                                     thoughtsTokenCount=0, totalTokenCount=0)
        response = httpx.Response(200, json=body)
        adapted, audit = inspect_envelope(response)
        self.assertIs(response, adapted)
        self.assertEqual(audit["strict"], "OK")
        self.assertEqual(audit["token_fields"]["thought"], 0)
        with self.assertRaises(ValueError):
            inspect_envelope(httpx.Response(200, content=b'{"a":1,"a":1}'))


if __name__ == "__main__":
    unittest.main()
