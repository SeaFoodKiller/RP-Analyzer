"""Read one anonymous context per line. Model access needs an explicit local grant."""

import json
import os
from pathlib import Path
import sys
from time import monotonic

from .contract import Visible, canonical, digest, select
from .dispatch import extract
from .interpret import interpret
from .provider import request_body


def trial(data):
    started = monotonic()
    visible = Visible.model_validate(data["visible"])
    selected, mapping, _ = select(visible)
    arm = data["arm"]
    config = data["config"]
    proof = data["proof"]

    def send(context, group):
        path = Path(os.environ["M31_STUDY_HOME"])
        grant = path/"permitted.json"
        payload = digest(request_body(group, context))

        def eligible():
            permissions = json.loads(grant.read_bytes())
            return (os.getenv("M31_EXPERIMENT") == "public-synthetic"
                    and group == arm and context == selected and config == permissions["study"]
                    and permissions["entries"].get(proof) == [digest(visible.model_dump()), group, payload]
                    and digest(permissions) == os.environ["M31_GRANT_PIN"])

        return extract(path/"trials.db", proof, config, context, group, os.environ["M31_GEMINI_KEY"], eligible)

    result = interpret(visible, arm, send)
    return result | dict(selection_map=mapping, elapsed_ms=round((monotonic()-started)*1000))


def main():
    if sys.argv[1:] == ["--offline"]:
        result = interpret(Visible.model_validate_json(sys.stdin.buffer.read()))
        print(canonical(result).decode())
    elif sys.argv[1:] == ["--anonymous"]:
        for line in sys.stdin.buffer:
            try:
                result = trial(json.loads(line))
            except Exception:
                result = dict(halt=True, calls=0, outcome="UNSENT", reason="local_guard")
            print(canonical(result).decode(), flush=True)
    else:
        raise SystemExit("Use --offline with one authorized JSON input on stdin")


if __name__ == "__main__":
    main()
