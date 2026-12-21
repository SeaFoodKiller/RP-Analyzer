"""Combine frozen CODE receipts and new service clocks. Never execute an investigation here."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
import re

from rp_analyzer_agent.service import trace
from rp_analyzer_quality.m31.telemetry.publish import digest, exact, require
from ..telemetry.project import (
    code_results, evaluation_spans, measurement, prepare, read, report_hash,
    service_spans, stamp, visible_observations,
)


BASE = "046046eeab3efa826482a2976312c598cd64c5c1"
PACK = "bc20ab469f90252ce3b9a481e13dd8cf9161f60d4a16f279573d6d340a46ec2b"
GRADER = "ec1fcc725ed5373d829b16802bc2be51328bec71b4c154040e7d1b0cb2b19677"
ORIGINALS = {
    "confirmation/trials.json": "98bad709b86c722e8927113152da30e9f16e2e80aa428ff8075ba7a69a1b32de",
    "confirmation/evaluation/scores.json": "cc1a3ec51b707530adf2a4420ce4fac32faca4f12e6b838016d06f2bd5efaae7",
    "phoenix/confirmation/index.json": "b71ee43ad8b30c486be82f44a2f62b7a9a0b3edbcdd92534bc2268d18a48f37d",
}
STRATEGIES = {"A": 1, "B0": 1, "B": 1, "C0": 3, "C": 3, "Cblind": 3, "Drop": 1, "Swap": 1}
OUTCOMES = {"OK", "PARTIAL", "INVALID", "ERROR", "REFUSED", "UNSENT", "UNKNOWN", "TIMEOUT"}
REASONS = {"", "blocked", "truncated", "refused", "unsupported_output", "empty", "invalid_reference",
           "model_identity", "dispatch_blocked", "delivery_unknown", "http_error", "missing_identity",
           "usage", "sdk", "schema"}
STAGES = ("raw", "verified", "added", "combined", "final")
COUNTS = ("count", "tp", "fp", "fn", "supported", "critical")


def baseline(proof: Path) -> tuple[list, dict, dict]:
    for path, checksum in ORIGINALS.items():
        require(sha256((proof / path).read_bytes()).hexdigest() == checksum, "changed frozen material")
    trials = read(proof / "confirmation/trials.json")
    scores = read(proof / "confirmation/evaluation/scores.json")
    archive = read(proof / "phoenix/confirmation/index.json")
    return (trials, {s["execution"]: s for s in scores},
            {r["output"]["execution"]: r for r in archive["runs"]})


def copy_archived(row: dict, original: dict, version: str) -> None:
    """Phoenix span IDs are global. Preserve source IDs and times in a separate recorded namespace."""
    checks = {k: original[k] for k in row}
    checks["spans"] = [{k: v for k, v in body.items() if k != "node"} for body in checks["spans"]]
    exact(checks, row, "original trace or CODE drift")
    ids = {s["context"]["span_id"]: digest([version, "copy", s["context"]["span_id"]])[:16]
           for s in row["spans"]}
    tids = {s["context"]["trace_id"]: digest([version, "copy", s["context"]["trace_id"]])[:32]
            for s in row["spans"]}
    row["source"] = {k: original[k] for k in ("project", "run", "experiment", "workers", "readback")}
    row["workers"] = [tids[t] for t in row["workers"]]
    row["readback"] = ids[row["readback"]]
    for span in row["spans"]:
        old = span["context"]
        span["attributes"].update(source_trace=old["trace_id"], source_span=old["span_id"], origin="recorded")
        span["context"] = dict(trace_id=tids[old["trace_id"]], span_id=ids[old["span_id"]])
        if span["parent_id"]:
            span["parent_id"] = ids[span["parent_id"]]


def service_run(trial: dict, score: dict) -> dict:
    require(trial["mode"] in {"replay_service", "live_service"}, "unreviewed execution mode")
    report = trial["readback"]
    exact(report, trial["published"], "unmatched GET")
    require(report and report["report_id"] == trial["report_version"]
            and report_hash(report) == score["projection_sha256"], "report identity")
    directory = Path(trial["trace_dir"])
    events, workers, end = service_spans(directory, trial)
    require(workers[-1]["attrs"]["model_mode"] == "off", "unexpected service-side inference")
    proposals = [e["attrs"] for e in events if e["name"] == "propose"]
    if trial["arm"] in {"C", "C0", "Cblind"}:
        require(trial["model_mode"] == "recorded" and len(proposals) == 1
                and proposals[0]["model_mode"] == "recorded" and proposals[0]["calls"] == 0,
                "missing or repeated recorded proposal")
    else:
        require(trial["model_mode"] == "off" and not proposals, "unexpected model proposal")
    spans = [measurement(e["name"], e["trace_id"], e["span_id"], e["parent_id"],
                         e["attrs"], e["start_ns"], e["end_ns"]) for e in events]
    output = dict(execution=trial["execution"], report=end["attrs"]["report_version"],
                  projection=score["projection_sha256"], mode=trial["mode"], model_mode=trial["model_mode"],
                  facts=len(report["facts"]), observations=visible_observations(directory, report),
                  roles=dict(Counter(c["kind"] for c in report["facts"] if c["kind"] in trace.CODES["role"])))
    results = code_results(score)
    grading = evaluation_spans(score, output, results)
    return dict(example=digest(["example", trial["example"]]), arm=trial["arm"], rep=trial["rep"],
                workers=[w["trace_id"] for w in workers], readback=end["span_id"], output=output,
                results=results, spans=spans + grading, evaluation=grading[0],
                start=stamp(workers[0]["start_ns"]), end=stamp(end["end_ns"]))


def stage_results(row: dict, stage: dict) -> None:
    """Only independent aggregate counts. Never include a proposal, quote or hidden reference."""
    totals = {}
    attrs = row["evaluation"]["attributes"]
    for name in STAGES:
        source = stage[name]
        if source is None:
            continue
        metrics = {k: source[k] for k in COUNTS}
        require(all(type(v) is int and 0 <= v < 2**31 for v in metrics.values()), "invalid stage counts")
        f1 = source["f1"]
        if f1 is not None:
            require(type(f1) in (float, int) and 0 <= f1 <= 1, "invalid F1")
            metrics["f1"] = f1
        totals[name] = metrics
        attrs.update({f"{name}_{key}": value for key, value in metrics.items()})
    row["output"]["stages"] = totals


def provider_attributes(meter: dict) -> dict:
    require(meter["outcome"] in OUTCOMES and meter["reason"] in REASONS, "unreviewed model status")
    require(meter["model_revision"] in ("gemini-3.8-flash", "UNOBSERVED"), "model revision")
    require(type(meter["calls"]) is int and meter["calls"] == 1, "missing or repeated request")
    require(type(meter["start_ns"]) is int and type(meter["end_ns"]) is int
            and 0 < meter["start_ns"] <= meter["end_ns"], "provider timestamps")
    safe = {k: meter[k] for k in ("calls", "outcome", "reason", "model_revision")}
    for key in ("input_tokens", "output_tokens", "thinking_tokens", "total_tokens"):
        value = meter.get(key)
        if value is not None:
            require(type(value) is int and 0 <= value < 2**31, "usage type")
            safe[key] = value
    for key in ("template_digest", "request_digest"):
        require(re.fullmatch(r"[a-f0-9]{64}", meter[key]), "invalid digest")
        safe[key] = meter[key]
    return safe


def provider_run(row: dict, trial: dict, source: Path, lane: str) -> None:
    """A provider call and its later authorized replay are independent roots, linked by a receipt ID."""
    arm = trial["arm"]
    origin = "C0" if arm == "Cblind" else arm
    example = trial["example"]
    require(re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", example), "unsafe example name")
    path = source / origin / str(row["rep"]) / (example + ".json")
    require(sha256(path.read_bytes()).hexdigest() == trial["proposal_sha256"], "wrong model receipt")
    record = read(path)
    require(record.get("arm", origin) == origin and record.get("rep", row["rep"]) == row["rep"]
            and record.get("example", example) == example, "foreign model receipt")
    meter = record["meter"]
    attrs = provider_attributes(meter)
    call_id = digest([lane, origin, row["rep"], row["example"], attrs["request_digest"]])
    tid, sid = call_id[:32], call_id[32:48]
    shared = arm == "Cblind"
    row["output"].update(provider_trace=tid, provider_origin=origin, physical_calls=0 if shared else 1,
                         model_outcome=attrs["outcome"], shared_response=shared)
    for span in row["spans"]:
        if span["name"] == "propose":
            require(span["attributes"]["template_digest"] == attrs["template_digest"],
                    "recorded template changed")
        if span["name"] in ("investigation.execute", "propose"):
            span["attributes"].update(provider_trace=tid, shared_response=shared)
    if not shared:
        attrs.update(execution=trial["execution"], model_mode="live")
        row["spans"].append(measurement("model.propose", tid, sid, None, attrs,
                                        meter["start_ns"], meter["end_ns"], "LLM"))


def load_trials(root: Path, candidate: str, original: list[dict]) -> list[dict]:
    trials = list(original)
    expected = {t["example"]: t["visible"] for t in original if t["arm"] == "A"}
    require(len(expected) == 24, "not 24 original inputs")
    for arm, repeats in STRATEGIES.items():
        if arm in {"A", "B"}:
            continue
        for rep in range(1, repeats + 1):
            directory = root / "harness" / arm / str(rep)
            binding = read(directory / "binding.json")
            require(binding["arm"] == arm and binding["rep"] == rep and binding["candidate"] == candidate
                    and binding["model_requests"] == 0
                    and binding["prior_sha256"] == ORIGINALS["confirmation/trials.json"], "candidate mismatch")
            group = read(directory / "trials.json")
            require(len(group) == 24 and {t["example"] for t in group} == expected.keys(), "missing input")
            for t in group:
                require(t["arm"] == arm and t["rep"] == rep and type(t["rep"]) is int, "experiment assignment")
                exact(t["visible"], expected[t["example"]], "changed visible input")
                require(Path(t["trace_dir"]).resolve().is_relative_to(directory.resolve()), "foreign journal")
            trials.extend(group)
    return trials


def joined_trials(trials: list[dict], grades: list[dict], stages: list[dict]) -> list[tuple]:
    scores = {s["execution"]: s for s in grades}
    details = {s["execution"]: s for s in stages}
    executions = {t["execution"] for t in trials}
    require(len(trials) == len(executions) == len(grades) == len(stages) and
            scores.keys() == details.keys() == executions, "execution inventory")
    require(len({t["report_version"] for t in trials}) == len(trials), "repeated publication")
    result = []
    for trial in trials:
        score, stage = scores[trial["execution"]], details[trial["execution"]]
        for field in ("example", "arm", "rep", "execution", "report_version"):
            exact(trial[field], score[field], "CODE assignment")
            exact(trial[field], stage[field], "stage assignment")
        require(score["projection_sha256"] == stage["projection_sha256"] and score["grader_sha256"] == GRADER,
                "CODE or stage digest")
        result.append((trial, score, stage))
    return result


def build(root: Path, candidate: str, grades: list[dict], stages: list[dict]) -> dict:
    require(re.fullmatch(r"[a-f0-9]{40}", candidate), "candidate revision")
    originals, prior, archive = baseline(root.parent / "proof")
    trials = load_trials(root, candidate, originals)
    failures = read(root / "harness/failures.json")
    prior_attempts = {(t["arm"], t["rep"], t["example"]): t for t in failures}
    require(len(prior_attempts) == len(failures), "repeated first failure")
    rows, responses = [], {}
    for trial, score, stage in joined_trials(trials, grades, stages):
        arm, rep, execution = trial["arm"], trial["rep"], trial["execution"]
        if arm in {"A", "B"}:
            exact(score, prior[execution], "changed original CODE receipt")
            row = prepare(trial, score)
            copy_archived(row, archive[execution], candidate)
            version = BASE
        else:
            row = service_run(trial, score)
            version = candidate
        row["output"].update(candidate=version, reuse=arm in {"A", "B"})
        stage_results(row, stage)
        if arm in {"C", "C0", "Cblind"}:
            require(trial["model_mode"] == "recorded", "expected metered response replay")
            previous = prior_attempts.pop((arm, rep, trial["example"]), None)
            if previous:
                require(previous["execution"] != execution and previous["report_version"] is None
                        and re.fullmatch(r"[a-f0-9]{32}", previous["execution"])
                        and previous["proposal_sha256"] == trial["proposal_sha256"], "recovery assignment")
                row["output"].update(previous_failure=previous["execution"])
            key = row["example"], rep
            if arm == "C0":
                responses[key] = trial["proposal_sha256"], digest(trial["stages"]["raw"])
            if arm == "Cblind":
                require(responses[key] == (trial["proposal_sha256"], digest(trial["stages"]["raw"])),
                        "blind group used different proposals")
            provider_run(row, trial, root / "provider", "supplement")
        rows.append(row)
    examples = sorted({row["example"] for row in rows})
    require(not prior_attempts, "unmatched first failure")
    groups = {(row["arm"], row["rep"], row["example"]) for row in rows}
    require(len(rows) == len(groups) == 336 and len(examples) == 24, "incomplete comparison")
    span_ids = [s["context"]["span_id"] for r in rows for s in r["spans"]]
    require(len(set(span_ids)) == len(span_ids), "span identity collision")
    require(sum(s["name"] == "model.propose" for r in rows for s in r["spans"]) == 144,
            "wrong provider count")
    return dict(lane="supplement", candidate=candidate, pack=PACK, grader=GRADER, examples=examples, rows=rows)


def development(root: Path, candidate: str, grades: list[dict], stages: list[dict]) -> dict:
    require(re.fullmatch(r"[a-f0-9]{40}", candidate), "candidate revision")
    trials = []
    for mode in ("live", "replay"):
        directory = root / "harness/dev" / mode
        binding = read(directory / "binding.json")
        require(binding["candidate"] == candidate and binding["model_requests"] == 0, "pilot revision")
        group = read(directory / "trials.json")
        require(len(group) == 2 and all(r["arm"] == "C" and r["rep"] == 1
                and r["mode"] == mode + "_service" for r in group), "development assignment")
        trials.extend(group)
    rows = []
    for trial, score, stage in joined_trials(trials, grades, stages):
        row = service_run(trial, score)
        row["output"].update(candidate=candidate, reuse=False)
        stage_results(row, stage)
        provider_run(row, trial, root / "provider/dev", "development")
        rows.append(row)
    examples = sorted({row["example"] for row in rows})
    require(len(examples) == 4, "repeated pilot")
    return dict(lane="supplement-development", candidate=candidate, pack=PACK, grader=GRADER,
                examples=examples, rows=rows)
