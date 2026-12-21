"""Join sealed service traces to an independent public CODE receipt before any I/O to Phoenix."""

from collections import Counter
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re

from rp_analyzer_agent.service import trace
from rp_analyzer_quality.m31.telemetry.publish import digest, exact, require, unique


DIMENSIONS = {
    "scope": "TARGET_OR_TIME", "evidence": "MISSING_OR_UNSUPPORTED", "bounds": "EXCEEDS_EVIDENCE",
    "gaps": "GAP_OR_CONFLICT", "next_check": "WRONG_OR_MISSING_CHECK",
}
REASONS = {
    "NO_REPORT": "执行已停止，没有可供核对的报告",
    "SUPPORTED": "在授权证据范围内通过", "NOT_APPLICABLE": "不适用，不计分",
    "TARGET_OR_TIME": "目标或时点不符", "MISSING_OR_UNSUPPORTED": "缺少必要事实或证据不支持",
    "EXCEEDS_EVIDENCE": "断言超过证据上限", "GAP_OR_CONFLICT": "缺口或冲突未正确保留",
    "WRONG_OR_MISSING_CHECK": "下一项检查不符或缺失", "FAILED": "至少一个适用维度未通过",
}
STEPS = ("read_authorized", "bind_report", "match_evidence", "check_bounds")


def read(path: Path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def report_hash(report: dict) -> str:
    payload = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return sha256(payload.encode()).hexdigest()


def stamp(ns: int) -> str:
    require(type(ns) is int and ns > 0, "missing timestamp")
    return (datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=ns // 1000)).isoformat()


def service_spans(directory: Path, trial: dict) -> tuple[list[dict], list[dict], dict]:
    """Bind the final worker and its publish to GET. Keep every earlier execution separately."""
    secret = (directory / "aliases.key").read_bytes()
    report = trial["readback"]
    events = trace.events(directory)
    if report is None:
        first = next(event["attrs"] for event in events if event["name"] == "investigation.execute")
        binding = {key: first[key] for key in ("investigation", "revision")}
    else:
        binding = {key: trace.alias(secret, key, report[field]) for key, field in (
            ("investigation", "investigation_id"), ("revision", "revision"),
        )}
    by_span = {e["span_id"]: e for e in events}
    workers, published, reads = [], [], []
    for event in events:
        attrs = event["attrs"]
        require(event["name"] in trace.OPERATIONS and all(trace.allowed(k, v) for k, v in attrs.items()),
                "unreviewed span")
        require(re.fullmatch("[0-9a-f]{16}", event["span_id"]) and re.fullmatch("[0-9a-f]{32}", event["trace_id"]),
                "invalid context")
        if event["end_ns"] is not None:
            require(event["end_ns"] >= event["start_ns"] and "elapsed_ns" in attrs, "invalid span duration")
        if event["parent_id"] is not None:
            parent = by_span[event["parent_id"]]
            require(parent["trace_id"] == event["trace_id"] and parent["start_ns"] <= event["start_ns"]
                    and (not parent["end_ns"] or event["end_ns"] and event["end_ns"] <= parent["end_ns"]),
                    "cross-execution parent")
        if event["name"] == "investigation.execute":
            require(not event["parent_id"] and binding.items() <= attrs.items(), "worker identity")
            require(attrs["mode"] == trial["mode"] and "model_mode" in attrs, "worker mode")
            if workers:
                require(attrs.get("previous_execution") == workers[-1]["attrs"]["execution"],
                        "missing or wrong recovery link")
            workers.append(event)
        if event["name"] in {"publish", "authorized_readback"} and "report_version" in attrs:
            require(report is not None and
                    attrs["report_version"] == trace.alias(secret, "report_version", report["report_id"]),
                    "foreign report")
            if "projection" in attrs:
                require(attrs["projection"] == trace.alias(secret, "projection", report), "foreign projection")
            if event["name"] == "publish":
                published.append(event)
            elif attrs["outcome"] == "finished":
                reads.append(event)
    require(workers and len({w["attrs"]["execution"] for w in workers}) == len(workers),
            "missing or repeated execution")
    final = workers[-1]
    if report is None:
        require(final["attrs"]["execution"] == trial["execution"] and final["end_ns"] is not None
                and final["attrs"].get("decision") == "STOP" and final["attrs"].get("reason"),
                "unverified stop")
        return events, workers, final
    require(reads and len(published) == 1, "missing publish or GET")
    require(final["attrs"]["execution"] == trial["execution"] and final["attrs"]["outcome"] == "finished"
            and final["trace_id"] == published[0]["trace_id"] and published[0]["attrs"]["outcome"] == "finished",
            "final execution mismatch")
    for event in reads:
        require("projection" in event["attrs"], "missing GET binding")
        require(event["attrs"]["execution"] == trial["execution"] and binding.items() <= event["attrs"].items(),
                "wrong GET execution")
    return events, workers, reads[-1]


def code_results(score: dict) -> dict:
    require(DIMENSIONS.keys() == score["dimensions"].keys() == score["reasons"].keys(), "missing dimension")
    expected = int(all(v != 0 for v in score["dimensions"].values()))
    exact(score["strict"], expected, "inconsistent strict score")
    results = {}
    for key, value in {"strict": score["strict"], **score["dimensions"]}.items():
        require(value is None or type(value) is int and value in (0, 1), "invalid CODE score")
        reason = "NOT_APPLICABLE" if value is None else "SUPPORTED" if value else DIMENSIONS.get(key, "FAILED")
        if key != "strict":
            exact(score["reasons"][key], reason, "inconsistent reason")
        results[key] = dict(score=value, label=reason, explanation=REASONS[reason])
    return results


def measurement(name: str, tid: str, sid: str, parent: str | None, attrs: dict, start: int,
                end: int | None, kind: str = "CHAIN") -> dict:
    # Phoenix requires end_time. For a killed span emit an explicitly marked start point.
    return dict(name=name, span_kind=kind, context=dict(trace_id=tid, span_id=sid), parent_id=parent,
                start_time=stamp(start), end_time=stamp(end if end is not None else start),
                status_code="UNSET", status_message="", attributes=attrs, events=[])


def evaluation_spans(score: dict, output: dict, results: dict) -> list[dict]:
    tid = digest(["evaluation.score", output])[:32]
    root_id = digest([tid, "root"])[:16]
    require(type(score["critical"]) is int and 0 <= score["critical"] < 2**31, "critical count")
    attrs = dict(output, grader=score["grader_sha256"], critical=score["critical"], strict=score["strict"])
    attrs.pop("roles")
    attrs.pop("observations")
    spans = [measurement("evaluation.score", tid, root_id, None, attrs, score["start_ns"],
                         score["end_ns"], "EVALUATOR")]
    previous = score["start_ns"]
    steps = () if "terminal_status" in output else STEPS
    for name, step in zip(steps, score["steps"], strict=True):
        require(step["name"] == name and previous <= step["start_ns"] <= step["end_ns"] <= score["end_ns"],
                "invalid evaluation step")
        previous = step["end_ns"]
        labels = {key: value["label"] for key, value in results.items()} if name == "check_bounds" else {}
        spans.append(measurement(name, tid, digest([tid, name])[:16], root_id, labels, step["start_ns"],
                                 step["end_ns"], "EVALUATOR"))
    return spans


def visible_observations(directory: Path, report: dict) -> list:
    """Only display approved semantic categories from the authorized view. No summary text."""
    secret = (directory / "aliases.key").read_bytes()
    observations = []
    for claim in report["facts"]:
        fields = [s.strip() for s in claim.get("summary", "").split("|")]
        if len(fields) != 5 or fields[1] != claim["kind"] or not trace.allowed("role", fields[1]):
            continue
        subject, role, state, _, phase = fields
        item = dict(subject=trace.alias(secret, "subject", subject), role=role)
        if trace.allowed("state", state):
            item["state"] = state
        if phase:
            item["round"] = trace.alias(secret, "round", phase)
        for ref in claim["evidence_refs"]:
            if ref.startswith("rule:") and trace.allowed("rule", ref.split(":")[1]):
                item["rule"] = ref.split(":")[1]
        observations.append(item)
    return observations


def prepare(trial: dict, score: dict) -> dict:
    for key in ("example", "arm", "rep", "execution", "report_version"):
        exact(score[key], trial[key], "score binding")
    report = trial["readback"]
    exact(report, trial["published"], "publication drift")
    if report is not None:
        require(report["report_id"] == trial["report_version"] and report_hash(report) == score["projection_sha256"],
                "projection binding")
    require(trial["arm"] in {"A", "B", "C"} and type(trial["rep"]) is int and trial["rep"] in (1, 2),
            "invalid strategy")
    events, workers, readback = service_spans(Path(trial["trace_dir"]), trial)
    spans = [measurement(e["name"], e["trace_id"], e["span_id"], e["parent_id"], e["attrs"],
                         e["start_ns"], e["end_ns"]) for e in events]
    final = workers[-1]
    if report is None:
        status = trial["terminal_status"]
        require(status in {"FAILED", "STOPPED", "TIMEOUT"} and trial["report_version"] is None
                and score["projection_sha256"] is None, "invalid stop receipt")
        exact(score["strict"], 0, "stopped trial scored as valid")
        exact(score["dimensions"], dict.fromkeys(DIMENSIONS), "unsupported stopped dimension")
        exact(score["reasons"], dict.fromkeys(DIMENSIONS, "NO_REPORT"), "unsupported stopped reason")
        output = dict(execution=trial["execution"], terminal_status=status, stop=final["attrs"]["reason"],
                      mode=trial["mode"], model_mode=final["attrs"]["model_mode"], observations=[], roles={})
        results = {key: dict(score=value, label="NO_REPORT", explanation=REASONS["NO_REPORT"])
                   for key, value in {"strict": 0, **score["dimensions"]}.items()}
    else:
        output = dict(execution=trial["execution"], report=readback["attrs"]["report_version"],
                      projection=score["projection_sha256"], mode=trial["mode"], model_mode=final["attrs"]["model_mode"],
                      observations=visible_observations(Path(trial["trace_dir"]), report),
                      facts=len(report["facts"]), roles=dict(Counter(
                          claim["kind"] for claim in report["facts"] if claim["kind"] in trace.CODES["role"])))
        results = code_results(score)
    grading = evaluation_spans(score, output, results)
    return dict(example=digest(["example", trial["example"]]), arm=trial["arm"], rep=trial["rep"],
                workers=[w["trace_id"] for w in workers], readback=readback["span_id"],
                output=output, results=results, spans=spans + grading, evaluation=grading[0],
                start=stamp(workers[0]["start_ns"]), end=stamp(readback["end_ns"]))


def study(trials: list[dict], scores: list[dict], lane: str, candidate: str, pack: str) -> dict:
    require(lane in {"probe", "control", "development", "live", "confirmation"}, "study lane")
    require(re.fullmatch("[0-9a-f]{40}", candidate) and re.fullmatch("[0-9a-f]{64}", pack), "version format")
    grader, = {s["grader_sha256"] for s in scores}
    require(re.fullmatch("[0-9a-f]{64}", grader), "grader format")
    scores_by_execution = {score["execution"]: score for score in scores}
    require(len(scores_by_execution) == len(scores) == len(trials), "repeated or missing score")
    require(set(scores_by_execution) == {t["execution"] for t in trials}, "wrong score assignment")

    rows = [prepare(t, scores_by_execution[t["execution"]]) for t in trials]
    inputs = {}
    for trial, row in zip(trials, rows, strict=True):
        if lane != "probe":
            if trial["readback"] is not None:
                visible = trial["visible"]
                fingerprint = digest([visible["coverage"], [f["text"] for f in visible["fragments"]]])
                require(inputs.setdefault(row["example"], fingerprint) == fingerprint, "input changed across arms")
            for span in row["spans"]:
                if "pack_digest" in span["attributes"]:
                    require(span["attributes"]["pack_digest"] == pack, "pack binding")
            require(row["output"]["model_mode"] == trial["model_mode"], "wrong model mode")
    ids = [s["context"]["span_id"] for row in rows for s in row["spans"]]
    require(len(ids) == len(set(ids)), "span reused")
    groups = {(r["arm"], r["rep"]) for r in rows}
    keys = {(r["arm"], r["rep"], r["example"]) for r in rows}
    examples = sorted({r["example"] for r in rows})
    require(len(keys) == len(groups) * len(examples) == len(rows), "unpaired study")
    if lane == "confirmation":
        require(groups == {("A", 1), ("B", 1)} and len(examples) == 24, "frozen A/B plan")
    return dict(lane=lane, candidate=candidate, pack=pack, grader=grader, examples=examples, rows=rows)
