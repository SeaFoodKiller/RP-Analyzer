"""Run the installed API and worker against isolated PostgreSQL 18.6 and GET-only RP."""

from hashlib import sha256
import json
from pathlib import Path

from rp_analyzer_agent.understanding.contract import digest
from rp_analyzer_agent.understanding.provider import CONFIG, MODEL, SDK, prompt

from ...m30.data.inputs import DIGEST, LAUNCH, ORIGINAL, encode
from ...m30.evaluation.harness import Lab, SOURCE, write
from ...m30.evaluation.contract import require
from ...m30.evaluation.reconcile import reconcile

from .source import MODEL_LINE, bundle


class LogLab(Lab):
    def launch(self):
        self.fixture = bundle()
        self.start(DIGEST)
        ready = json.loads((self.data / "ready.json").read_bytes())
        require(ready["bundle_sha256"] == sha256(encode(self.fixture)).hexdigest(), "M3.1 source digest")
        write(self.out / "source.json", ready)

    def spawn(self, args, env=None, cwd=None):
        if args[:len(SOURCE)+1] == [*SOURCE, "serve"]:
            args = [*SOURCE[:-1], __package__ + ".source", *args[-3:]]
        if self.name.startswith("model") and str(args[2]).endswith("fault.py"):
            args = [*args[:2], Path(__file__).with_name("model_worker.py"), *args[2:]]
            env = self.service_env | dict(M31_GRANT=str(self.grant), M31_EXPERIMENT="public-synthetic",
                                          M31_GEMINI_KEY="synthetic-placeholder",
                                          MOCK_JOURNAL=str(self.out / (self.name + ".calls")))
        return super().spawn(args, env, cwd)

    def config(self, **updates):
        self.registry["projects"][0].update(environment="m31", log_profile="A")
        model = self.registry["projects"][1]
        visible = dict(scenario="Check status", coverage="complete",
                       fragments=[dict(ref="s1", kind="assertion", text=MODEL_LINE)])
        grant = dict(config=digest([MODEL, SDK, CONFIG, prompt("B")]), arm="B",
                     allowed=[[model["binding_id"], LAUNCH, ORIGINAL, digest(visible)]])
        self.grant = self.local / "synthetic.json"
        write(self.grant, grant)
        model.update(environment="m31", log_profile="B", approved_study=digest(grant))
        return super().config(**updates)

    def check(self):
        snapshot = self.snapshot()
        reconcile(snapshot, self.fixture)
        return snapshot
