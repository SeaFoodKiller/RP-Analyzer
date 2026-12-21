"""Preserve first failures apart from the complete, diagnostic matched set."""

from pathlib import Path
import re

from rp_analyzer_quality.m31.telemetry.publish import digest, exact, require
from ..telemetry.project import DIMENSIONS, REASONS, evaluation_spans, measurement, service_spans, stamp
from .project import GRADER, PACK, STRATEGIES, read


def failed_run(trial: dict, score: dict, recovery: dict, candidate: str) -> dict:
    for key in ("example", "arm", "rep", "execution", "report_version"):
        exact(score[key], trial[key], "failed score binding")
    require(trial["arm"] in {"C", "C0", "Cblind"} and 1 <= trial["rep"] <= STRATEGIES[trial["arm"]],
            "failure group")
    require(trial["mode"] == "replay_service" and trial["model_mode"] == "recorded"
            and trial["proposal_applied"] is False, "unexpected failed path")
    require(all(trial[key] is None for key in ("published", "readback", "report_version"))
            and trial["terminal_status"] in {"STOPPED", "FAILED", "TIMEOUT"}
            and score["projection_sha256"] is None and score["grader_sha256"] == GRADER,
            "invalid stop receipt")
    exact(score["strict"], 0, "stopped trial scored as valid")
    exact(score["dimensions"], dict.fromkeys(DIMENSIONS), "unsupported stopped dimension")
    exact(score["reasons"], dict.fromkeys(DIMENSIONS, "NO_REPORT"), "unsupported stopped reason")
    for key in ("example", "arm", "rep", "proposal_sha256"):
        exact(recovery[key], trial[key], "different recovery input")
    require(recovery["execution"] != trial["execution"] and recovery["readback"] is not None
            and re.fullmatch("[a-f0-9]{32}", recovery["execution"]), "same or absent recovery")
    events, workers, final = service_spans(Path(trial["trace_dir"]), trial)
    require(not any(e["name"] in ("propose", "publish", "authorized_readback") for e in events),
            "failure occurred after proposal")
    require(final["attrs"]["model_mode"] == "off" and final["attrs"]["reason"] == trial["reason"],
            "failure reason or model mode differs")
    spans = [measurement(e["name"], e["trace_id"], e["span_id"], e["parent_id"],
                         e["attrs"], e["start_ns"], e["end_ns"]) for e in events]
    output = dict(execution=trial["execution"], terminal_status=trial["terminal_status"],
                  stop=final["attrs"]["reason"], mode=trial["mode"], model_mode="off",
                  observations=[], roles={})
    results = {key: dict(score=value, label="NO_REPORT", explanation=REASONS["NO_REPORT"])
               for key, value in {"strict": 0, **score["dimensions"]}.items()}
    grade = evaluation_spans(score, output, results)
    output.update(arm=trial["arm"], rep=trial["rep"], example=digest(["example", trial["example"]]),
                  candidate=candidate, diagnostic_execution=recovery["execution"],
                  proposal_applied=False, physical_calls=0)
    # A failure is an execution, not a missing column in a rectangular experiment.
    example = digest(["fault", trial["arm"], trial["rep"], trial["example"], trial["execution"]])
    return dict(example=example, arm="NoReport", rep=1, output=output, results=results, evaluation=grade[0],
                workers=[w["trace_id"] for w in workers], readback=final["span_id"], spans=spans + grade,
                start=stamp(workers[0]["start_ns"]), end=stamp(final["end_ns"]))


def faults(root: Path, candidate: str, grades: list[dict]) -> dict:
    require(re.fullmatch(r"[a-f0-9]{40}", candidate), "candidate revision")
    failures = read(root / "harness/failures.json")
    scores = {s["execution"]: s for s in grades}
    by_id = {t["execution"]: t for t in failures}
    require(by_id.keys() == scores.keys() and len(failures) == len(grades) == len(by_id) > 0,
            "fault inventory")
    rows = []
    for trial in failures:
        arm, rep = trial["arm"], trial["rep"]
        require(arm in {"C", "C0", "Cblind"} and type(rep) is int, "unrecognized experiment")
        folder = root / "harness" / arm / str(rep)
        require(Path(trial["trace_dir"]).resolve().is_relative_to(folder.resolve()), "foreign journal")
        binding = read(folder / "binding.json")
        require(binding["candidate"] == candidate and binding["model_requests"] == 0, "failure revision")
        recovery, = [t for t in read(folder / "trials.json") if t["example"] == trial["example"]]
        rows.append(failed_run(trial, scores[trial["execution"]], recovery, candidate))
    return dict(lane="supplement-faults", candidate=candidate, pack=PACK, grader=GRADER,
                examples=sorted(r["example"] for r in rows), rows=rows)
