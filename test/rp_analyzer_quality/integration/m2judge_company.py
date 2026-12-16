"""Explicit loopback integration only. Both model names and every response are synthetic."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from time import sleep
import unittest
from unittest.mock import patch

import httpx

from ..evals.experiments.m2judge import transport
from ..evals.experiments.m2judge.contract import DIMENSIONS, Judge, material


class Substitute(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.seen.append((self.path, self.headers["Authorization"], body))
        action = self.server.action
        if action == "timeout":
            sleep(0.4)
            return
        if action == "redirect":
            self.send_response(307)
            self.send_header("Location", "/forbidden")
            self.end_headers()
            return
        review = dict.fromkeys(DIMENSIONS, dict(verdict="FAIL", note="Read denied.", refs=["E1"], no_ref=False))
        choice = dict(finish_reason="stop", message=dict(role="assistant", content=json.dumps(review)))
        model = body["model"] if action != "identity" else "different"
        payload = json.dumps(dict(model=model, choices=[choice])).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class CompanyProtocol(unittest.TestCase):
    def test_two_models_and_no_fallback(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Substitute)
        server.seen = []
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        endpoint = f"http://127.0.0.1:{server.server_port}/v1"
        item = material(dict(id="withheld", task="Review", report="Zero",
                             evidence=[dict(ref="E1", text="Denied")]), "Review four dimensions")

        def submit(model: str) -> dict:
            judge = Judge("company_quality", "shadow", "openai_compatible", model, endpoint, "public_synthetic")
            wire = httpx.HTTPTransport(retries=0, trust_env=False)
            return transport._judge_once(judge, item, transport.MOCK_KEY, wire, lambda: None)

        try:
            for model in ("Qwen", "GLM"):
                for action, expected in (("ok", "valid"), ("redirect", "error"), ("identity", "invalid"),
                                         ("timeout", "timeout")):
                    with self.subTest(model=model, action=action), patch.object(transport, "TIMEOUT", 0.2):
                        server.seen.clear()
                        server.action = action
                        receipt = submit(model)
                        self.assertEqual(receipt["status"], expected)
                        self.assertEqual(receipt["transport_entries"], 1)
                        self.assertEqual(len(server.seen), 1)
                        path, auth, body = server.seen[0]
                        self.assertEqual((path, auth), ("/v1/chat/completions", "Bearer synthetic-loopback-only"))
                        self.assertEqual(body.keys(), {"model", "messages", "response_format"})
                        self.assertEqual(body["model"], model)
                        self.assertEqual([m["role"] for m in body["messages"]], ["system", "user"])
                        self.assertEqual(body["response_format"]["type"], "json_schema")
                        self.assertNotIn("withheld", json.dumps(body))
                        if action == "ok":
                            self.assertEqual(receipt["ratings"]["explanation_fidelity"]["verdict"], "FAIL")
        finally:
            server.shutdown()
            server.server_close()
            server_thread.join()
        self.assertEqual(submit("Qwen")["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
