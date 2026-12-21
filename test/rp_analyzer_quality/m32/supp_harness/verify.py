"""Reconcile sealed supplementary service executions without scoring or provider requests."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from rp_analyzer_agent.service import trace

from ...m30.demo import check
from ..harness.receipts import digest
from .__main__ import INSTALL, MODEL, load, proposal

BASELINE = "98bad709b86c722e8927113152da30e9f16e2e80aa428ff8075ba7a69a1b32de"
CONTROLS = (("B0", 1), ("Drop", 1), ("Swap", 1))
REPEATS = tuple((arm, rep) for arm in ("C0", "C", "Cblind") for rep in range(1, 4))
DEV = {
    "live": ("live-t", "eb0e89a1aab1f9ab88039a35f8fdb472260c5b9cbbd7252f8e21750ee3aca9d1"),
    "replay": ("dev-b-1", "1f6763b2b9370f964d37b37336123a32ce8964162504aab8abd6354a763d3891"),
}
WORKER = sha256(INSTALL + (Path(__file__).parents[1] / "harness/worker.py").read_bytes()).hexdigest()


def recording(provider: Path, trial: dict) -> str:
    packet, source = proposal(provider, trial["arm"], trial["rep"], trial["example"])
    check(source and source == trial["proposal_sha256"] and trial["model_mode"] == "recorded",
          "wrong proposal")
    fragments = trial["visible"]["fragments"]
    refs = {f"s{i}": f["ref"] for i, f in enumerate(fragments, 1)}
    refs["scenario"] = f"item:{trial['readback']['failed_item_id']}"
    original = [row | dict(evidence=[e | dict(ref=refs.get(e["ref"], "unresolved")) for e in row["evidence"]])
                for row in packet["raw"]]
    stages = trial["stages"]
    check(stages["raw"] == original and len(stages["reasons"]) == len(original),
          "recorded candidates or reason count changed")
    return source


def journal(trial: dict, batch: Path, model: bool) -> dict:
    directory = Path(trial["trace_dir"]).resolve()
    check(directory.parent.parent == batch and directory.name == "trace", "misplaced trace")
    check(load(directory.parent / "trial.json") == trial, "wrong local trial")
    check(load(directory.parent / "stages.json") == trial["stages"], "wrong stages")
    check(not (directory.parent / "proposal.json").exists(), "unexpected second copy of model input")
    events = trace.events(directory)
    by_name = {}
    for span in events:
        by_name.setdefault(span["name"], []).append(span)
        check(span["end_ns"] and span["attrs"].get("calls", 0) == 0, "unfinished or unexpected external call")
    root, = by_name["investigation.execute"]
    publish, = by_name["publish"]
    first, second = by_name["authorized_readback"]
    report = trial["readback"]
    key = (directory / "aliases.key").read_bytes()
    check(root["attrs"]["execution"] == trial["execution"] and root["trace_id"] == publish["trace_id"]
          and root["attrs"]["investigation"] == trace.alias(key, "investigation", report["investigation_id"]),
          "trace not bound to investigation")
    version = trace.alias(key, "report_version", report["report_id"])
    check(all(e["attrs"]["report_version"] == version for e in (publish, first, second))
          and all(e["attrs"]["projection"] == trace.alias(key, "projection", report) for e in (first, second)),
          "report binding changed")
    check(len(by_name.get("propose", [])) == int(model), "unexpected proposal count")
    if model:
        attrs = by_name["propose"][0]["attrs"]
        check(attrs["model_mode"] == "recorded" and attrs["calls"] == 0
              and attrs["count"] == len(trial["stages"]["raw"]), "wrong recorded mode")
    else:
        check(trial["model_mode"] == "off" and "proposal_sha256" not in trial, "unexpected model recording")
    checks = load(directory.parent / "verification.json")
    check(checks["used"] == len(checks["observations"]) and checks["generation"] == 1
          and checks["audit"].count(dict(operation="report", outcome="ok")) == 2
          and all(v["outcome"] == "ok" for v in checks["views"])
          and sum(v["operation"] == "logs" for v in checks["views"]) >= 2, "wrong execution or permissions")
    return dict(worker_gets=checks["used"], view_gets=len(checks["views"]), spans=len(events))


def summarize(path: Path, receipts: list[dict]) -> dict:
    return dict(trials_sha256=sha256(path.read_bytes()).hexdigest(), count=len(receipts),
                **{k: sum(row[k] for row in receipts) for k in receipts[0]})


def verify_dev(root: Path, candidate: str) -> dict:
    groups, workers, executions, examples = {}, set(), set(), set()
    for mode, (prior, checksum) in DEV.items():
        archive = root.parent / "proof" / prior / "trials.json"
        check(sha256(archive.read_bytes()).hexdigest() == checksum, "changed development archive")
        original = {t["example"]: t for t in load(archive) if t["arm"] == "B"}
        directory = root / "harness/dev" / mode
        binding = load(directory / "binding.json")
        check(binding["prior_sha256"] == checksum and binding["candidate"] == candidate
              and (binding["arm"], binding["rep"]) == ("C", 1) and binding["model_requests"] == 0,
              "wrong pinned development run")
        workers.add(binding["worker_sha256"])
        path = directory / "trials.json"
        trials = load(path)
        check(len(trials) == 2, "wrong development count")
        receipts = []
        for t in trials:
            old = original[t["example"]]
            check((t["arm"], t["rep"], t["mode"]) == ("C", 1, mode + "_service")
                  and t["visible"] == old["visible"] and t["seen_items"] == old["seen_items"]
                  and t["published"] == t["readback"] and t["execution"] != old["execution"]
                  and t["report_version"] == t["published"]["report_id"] != old["report_version"]
                  and all(t["readback"][k] == old["readback"][k] for k in ("launch_id", "failed_item_id", "cutoff")),
                  "wrong development binding")
            recording(root / "provider/dev", t)
            receipts.append(journal(t, directory, True))
            executions.add(t["execution"])
            examples.add(t["example"])
        groups[mode] = summarize(path, receipts)
    check(workers == {WORKER} and len(executions) == len(examples) == 4, "development worker or sample changed")
    return dict(candidate=candidate, groups=groups, service_model_calls=0,
                new_executions=len(executions), worker_sha256=workers.pop())


def verify(root: Path, candidate: str, controls_only: bool) -> dict:
    previous = root.parent / "proof/confirmation/trials.json"
    check(sha256(previous.read_bytes()).hexdigest() == BASELINE, "changed A/B archive")
    rows = load(previous)
    original = {t["example"]: t for t in rows if t["arm"] == "B"}
    check(len(rows) == 48 and len(original) == 24, "missing original")
    executions = {t["execution"] for t in rows}
    publications = {t["report_version"] for t in rows}
    groups = {}
    blind = {}
    workers = set()
    for arm, rep in CONTROLS if controls_only else CONTROLS + REPEATS:
        directory = root / "harness" / arm / str(rep)
        binding = load(directory / "binding.json")
        check(binding["prior_sha256"] == BASELINE and binding["candidate"] == candidate
              and (binding["arm"], binding["rep"]) == (arm, rep) and binding["model_requests"] == 0,
              "wrong pinned run")
        workers.add(binding["worker_sha256"])
        path = directory / "trials.json"
        trials = load(path)
        check(len(trials) == 24 and {t["example"] for t in trials} == set(original), "missing trial")
        receipts = []
        for t in trials:
            archived = original[t["example"]]
            report = t["readback"]
            check((t["arm"], t["rep"], t["mode"]) == (arm, rep, "replay_service")
                  and t["visible"] == archived["visible"]
                  and t["seen_items"] == archived["seen_items"] and report == t["published"]
                  and report["report_id"] == t["report_version"]
                  and all(report[k] == archived["readback"][k] for k in ("launch_id", "failed_item_id", "cutoff")),
                  "authorized report drift")
            check(t["execution"] not in executions and t["report_version"] not in publications,
                  "reused service result")
            executions.add(t["execution"])
            publications.add(t["report_version"])
            if arm in MODEL:
                source = recording(root / "provider", t)
                if arm in {"C0", "Cblind"}:
                    pair = rep, t["example"]
                    stamp = source, digest(t["stages"]["raw"])
                    check(blind.setdefault(pair, stamp) == stamp, "blind arm used a different raw response")
            receipts.append(journal(t, directory, arm in MODEL))
        groups[f"{arm}/{rep}"] = summarize(path, receipts)
    check(workers == {WORKER}, "worker drift")
    return dict(snapshot=BASELINE, candidate=candidate, groups=groups, service_model_calls=0,
                blind_pairs=len(blind), new_executions=len(executions)-len(rows), worker_sha256=workers.pop())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--candidate", required=True)
    sample = parser.add_mutually_exclusive_group()
    sample.add_argument("--controls-only", action="store_true")
    sample.add_argument("--dev", action="store_true")
    args = parser.parse_args()
    result = (verify_dev(args.root.resolve(), args.candidate) if args.dev
              else verify(args.root.resolve(), args.candidate, args.controls_only))
    print(json.dumps(result, indent=2))
