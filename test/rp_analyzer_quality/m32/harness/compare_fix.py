"""Check whether A preserved F's development observations through the authorized report."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

from ...m30.demo import check
from .receipts import digest


def replay_fix(fix: Path, inputs: list[dict]) -> list[dict]:
    """F receives only authorized visible text and temporary fragment IDs in a separate process."""
    runtime = [fix / "src", Path(sys.prefix), Path(sys.base_prefix).parent]
    allowed = " ".join(f"(subpath {json.dumps(str(p.resolve()))})" for p in runtime)
    profile = (f'(version 1)(allow default)(deny network*)(deny file-read* file-write* '
               f'(subpath {json.dumps(str(Path.home()))})(subpath "/private/tmp"))(allow file-read* {allowed})')
    code = """
import json,sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from rp_analyzer_agent.understanding import interpret
from rp_analyzer_agent.understanding.contract import Visible
if not Path(interpret.__file__).resolve().is_relative_to(sys.argv[1]):
    raise RuntimeError("wrong FIX checkout")
reports = [interpret.interpret(Visible.model_validate(data), "A") for data in json.load(sys.stdin)]
print(json.dumps(reports))
"""
    result = subprocess.run(["/usr/bin/sandbox-exec", "-p", profile, sys.executable, "-IB",
                             "-c", code, fix / "src"], cwd="/", env={}, input=json.dumps(inputs).encode(),
                            check=True, stdout=subprocess.PIPE, timeout=60)
    return json.loads(result.stdout)


def compare(trial: dict, baseline: dict) -> dict:
    report = trial["readback"]
    check(trial["arm"] == "A" and trial["mode"] == "replay_service" and trial["model_mode"] == "off"
          and report == trial["published"] and report["report_id"] == trial["report_version"], "wrong binding")
    fragments = trial["visible"]["fragments"]
    refs = {f"s{i}": f["ref"] for i, f in enumerate(fragments, 1)}
    # The replay scenario is neutral harness boilerplate. Exclude only the intent cited to that title.
    intent, = [f for f in baseline["report"] if f["role"] == "intent"]
    check(intent["value"] == trial["visible"]["scenario"] == "Check status"
          and {e["ref"] for e in intent["evidence"]} == {"scenario"}, "unexpected intent")
    facts = []
    for fact in baseline["report"]:
        if fact["role"] != "intent":
            evidence = [e | dict(ref=refs[e["ref"]]) for e in fact["evidence"]]
            facts.append(fact | dict(evidence=evidence))
    check(facts == trial["pre_projection"], "FIX changed before projection")
    observed = [f for f in report["facts"] if f["claim_id"].startswith("observation:")]
    for expected, actual in zip(facts, observed, strict=True):
        fields = [expected[k] for k in ("subject", "role", "value", "unit", "phase")]
        citations = [f'{e["ref"]}:cp:{e["start"]}-{e["end"]}' for e in expected["evidence"]]
        check(actual["summary"].split(" | ") == fields and actual["kind"] == expected["role"]
              and actual["evidence_refs"] == list(dict.fromkeys(citations)), "authorized observation changed")
    gaps = list(dict.fromkeys(g.replace(" ", "_") for g in baseline["gaps"]))
    check(gaps == report["limitations"] and (" ".join(baseline["next_check"]) or None) == report["next_check"],
          "gap or next action changed")
    return dict(example=trial["example"], execution=trial["execution"], observations=len(facts),
                citations=sum(len(f["evidence"]) for f in facts), gaps=len(gaps),
                scenario_intents_excluded=1, visible_sha256=digest(trial["visible"]),
                facts_sha256=digest(facts), readback_sha256=digest(report))


def verify(fix: Path, trials: Path) -> dict:
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=fix, text=True).strip()

    check(not git("status", "--porcelain", "--", "src"), "dirty FIX source")
    rows = json.loads(trials.read_bytes())
    check(rows and len({t["example"] for t in rows}) == len(rows), "missing or repeated example")
    inputs = []
    for t in rows:
        visible = t["visible"]
        lines = [dict(ref=f"s{i}", text=f["text"], kind=f["kind"]) for i, f in enumerate(visible["fragments"], 1)]
        inputs.append(dict(scenario=visible["scenario"], coverage=visible["coverage"], fragments=lines))
    receipts = [compare(t, baseline) for t, baseline in zip(rows, replay_fix(fix, inputs), strict=True)]
    return dict(fix=git("rev-parse", "HEAD"), trials_sha256=digest(rows), matched=receipts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fix", type=Path, required=True)
    parser.add_argument("--trials", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.fix.resolve(), args.trials), indent=2))
