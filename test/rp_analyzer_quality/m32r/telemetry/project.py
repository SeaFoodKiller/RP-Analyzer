"""Join sealed M3.2-R service traces, model metering, and CODE scores with strict redaction."""

from collections import Counter
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re

from rp_analyzer_agent.service import trace
from rp_analyzer_quality.m31.telemetry.publish import canonical, digest, exact, require, unique

M32R_ARMS = ("R-A", "R-S", "R-B", "R-C", "R-D0", "R-D", "R-E")
M32R_LANES = {"probe", "control", "development", "live", "confirmation", "diagnostic"}
MODEL_ARMS = {"R-B", "R-C", "R-D0", "R-D", "R-E"}
SHARED_ORIGIN = {"R-D0": "R-B", "R-D": "R-C"}

DIMENSIONS = {
    "scope": "TARGET_OR_TIME",
    "evidence": "MISSING_OR_UNSUPPORTED",
    "bounds": "EXCEEDS_EVIDENCE",
    "gaps": "GAP_OR_CONFLICT",
    "next_check": "WRONG_OR_MISSING_CHECK",
}

REASONS = {
    "NO_REPORT": "执行已停止，没有可供核对的报告",
    "SUPPORTED": "在授权证据范围内通过",
    "NOT_APPLICABLE": "不适用，不计分",
    "TARGET_OR_TIME": "目标或时点不符",
    "MISSING_OR_UNSUPPORTED": "缺少必要事实或证据不支持",
    "EXCEEDS_EVIDENCE": "断言超过证据上限",
    "GAP_OR_CONFLICT": "缺口或冲突未正确保留",
    "WRONG_OR_MISSING_CHECK": "下一项检查不符或缺失",
    "FAILED": "至少一个适用维度未通过",
}

STEPS = ("read_authorized", "bind_report", "match_evidence", "check_bounds")
PROVIDER_OUTCOMES = {"OK", "PARTIAL", "INVALID", "ERROR", "REFUSED", "UNSENT", "UNKNOWN", "TIMEOUT"}
PROVIDER_REASONS = {
    "", "blocked", "truncated", "refused", "unsupported_output", "empty", "invalid_reference",
    "model_identity", "dispatch_blocked", "delivery_unknown", "http_error", "missing_identity",
    "usage", "sdk", "schema", "dependency_failed",
}
STAGES = ("raw", "verified", "added", "combined", "final")
STAGE_COUNTS = ("count", "tp", "fp", "fn", "supported", "critical")

# Extra safe M3.2-R link attributes added onto spans during projection (no free text).
EXTRA_SPAN_ATTR_KEYS = {
    "provider_trace", "explanation_trace", "shared_response", "attempt_kind",
    "arm", "rep", "origin", "source_trace", "source_span",
}

FORBIDDEN_KEYS = {
    "raw_text", "message", "messages", "prompt", "prompts", "response_text", "raw_response",
    "reasoning", "thought", "thoughts", "thinking", "chain_of_thought", "cot",
    "api_key", "apikey", "password", "passwd", "secret", "token", "authorization", "bearer",
    "reference_answer", "hidden_reference", "hidden_references", "gold", "ground_truth",
    "private_map", "label_map", "alias_map", "http.url", "exception.stacktrace",
    "stacktrace", "traceback", "raw_log", "raw_logs", "fragments",
}

SECRET_PATTERNS = (
    re.compile(r"Bearer\s+[A-Za-z0-9._~-]{8,}", re.I),
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\bsk-[0-9A-Za-z_-]{16,}\b"),
    re.compile(r"PGPASSWORD=", re.I),
    re.compile(r"PHOENIX_ADMIN_SECRET", re.I),
    re.compile(r"RP_API_KEY", re.I),
    re.compile(r"BEGIN [A-Z ]*PRIVATE KEY"),
)

MAX_SAFE_STRING_LEN = 256


def read_json(path: Path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def report_hash(report: dict) -> str:
    payload = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return sha256(payload.encode("utf-8")).hexdigest()


def stamp(ns: int) -> str:
    require(type(ns) is int and ns > 0, "missing timestamp")
    return (datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=ns // 1000)).isoformat()


def assert_redacted_payload(value: object, path: str = "$") -> None:
    """Reject any raw text, secret, private reference, stacktrace, or model reasoning before export."""
    if isinstance(value, dict):
        for key, item in value.items():
            require(isinstance(key, str), f"non-string key at {path}")
            low = key.lower()
            require(low not in FORBIDDEN_KEYS, f"forbidden telemetry field {path}.{key}")
            if low == "events" and isinstance(item, list):
                require(len(item) == 0, f"span events/exceptions forbidden at {path}.events")
            assert_redacted_payload(item, f"{path}.{key}")
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            assert_redacted_payload(item, f"{path}[{idx}]")
    elif isinstance(value, str):
        require(len(value) <= MAX_SAFE_STRING_LEN, f"oversize telemetry string at {path}")
        for pattern in SECRET_PATTERNS:
            require(not pattern.search(value), f"secret-like pattern detected at {path}")
    elif value is not None and not isinstance(value, (bool, int, float)):
        raise ValueError(f"unsupported telemetry type at {path}: {type(value).__name__}")


def _validate_service_attr(key: str, value: object) -> bool:
    if trace.allowed(key, value):
        return True
    if key in ("provider_trace", "explanation_trace", "source_trace"):
        return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{32}", value))
    if key == "source_span":
        return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{16}", value))
    if key == "shared_response":
        return type(value) is bool
    if key == "attempt_kind":
        return value in ("first", "diagnostic")
    if key == "arm":
        return value in M32R_ARMS
    if key == "rep":
        return type(value) is int and value in (1, 2, 3)
    if key == "origin":
        return value in ("live", "recorded")
    return False


def service_spans(directory: Path, trial: dict) -> tuple[list[dict], list[dict], dict]:
    """Validate sealed service trace journal and bind final execution, publish, and authorized GET."""
    secret = (directory / "aliases.key").read_bytes()
    report = trial["readback"]
    events = trace.events(directory)
    if report is None:
        first = next(event["attrs"] for event in events if event["name"] == "investigation.execute")
        binding = {key: first[key] for key in ("investigation", "revision")}
    else:
        binding = {
            key: trace.alias(secret, key, report[field])
            for key, field in (("investigation", "investigation_id"), ("revision", "revision"))
        }

    by_span = {e["span_id"]: e for e in events}
    workers, published, reads = [], [], []
    for event in events:
        attrs = event["attrs"]
        require(
            event["name"] in trace.OPERATIONS and all(_validate_service_attr(k, v) for k, v in attrs.items()),
            f"unreviewed service span or attribute in {event['name']}",
        )
        require(
            bool(re.fullmatch(r"[0-9a-f]{16}", event["span_id"]))
            and bool(re.fullmatch(r"[0-9a-f]{32}", event["trace_id"])),
            "invalid trace/span id",
        )
        if event["end_ns"] is not None:
            require(event["end_ns"] >= event["start_ns"] and "elapsed_ns" in attrs, "invalid span duration")
        if event["parent_id"] is not None:
            parent = by_span[event["parent_id"]]
            require(
                parent["trace_id"] == event["trace_id"]
                and parent["start_ns"] <= event["start_ns"]
                and (not parent["end_ns"] or (event["end_ns"] is not None and event["end_ns"] <= parent["end_ns"])),
                "cross-execution parent span",
            )
        if event["name"] == "investigation.execute":
            require(not event["parent_id"] and binding.items() <= attrs.items(), "worker identity mismatch")
            require(attrs.get("mode") == trial["mode"] and "model_mode" in attrs, "worker mode mismatch")
            if workers:
                require(
                    attrs.get("previous_execution") == workers[-1]["attrs"]["execution"],
                    "missing or mismatched previous_execution recovery link",
                )
            workers.append(event)
        if event["name"] in {"publish", "authorized_readback"} and "report_version" in attrs:
            require(
                report is not None
                and attrs["report_version"] == trace.alias(secret, "report_version", report["report_id"]),
                "foreign report version",
            )
            if "projection" in attrs:
                require(
                    attrs["projection"] == trace.alias(secret, "projection", report),
                    "foreign projection digest",
                )
            if event["name"] == "publish":
                published.append(event)
            elif attrs.get("outcome") == "finished":
                reads.append(event)

    require(
        bool(workers) and len({w["attrs"]["execution"] for w in workers}) == len(workers),
        "missing or duplicate worker execution",
    )
    final = workers[-1]
    if report is None:
        require(
            final["attrs"]["execution"] == trial["execution"]
            and final["end_ns"] is not None
            and final["attrs"].get("decision") == "STOP"
            and bool(final["attrs"].get("reason")),
            "unverified terminal stop",
        )
        return events, workers, final

    require(bool(reads) and len(published) == 1, "missing publish or authorized_readback")
    require(
        final["attrs"]["execution"] == trial["execution"]
        and final["attrs"]["outcome"] == "finished"
        and final["trace_id"] == published[0]["trace_id"]
        and published[0]["attrs"]["outcome"] == "finished",
        "final execution mismatch",
    )
    for event in reads:
        require("projection" in event["attrs"], "missing GET projection binding")
        require(
            event["attrs"]["execution"] == trial["execution"] and binding.items() <= event["attrs"].items(),
            "wrong GET execution binding",
        )
    return events, workers, reads[-1]


def code_results(score: dict) -> dict:
    require(DIMENSIONS.keys() == score["dimensions"].keys() == score["reasons"].keys(), "missing CODE dimension")
    expected = int(all(v != 0 for v in score["dimensions"].values()))
    exact(score["strict"], expected, "inconsistent strict CODE score")
    results = {}
    for key, value in {"strict": score["strict"], **score["dimensions"]}.items():
        require(value is None or (type(value) is int and value in (0, 1)), "invalid CODE score value")
        reason = "NOT_APPLICABLE" if value is None else "SUPPORTED" if value else DIMENSIONS.get(key, "FAILED")
        if key != "strict":
            exact(score["reasons"][key], reason, "inconsistent CODE reason")
        results[key] = dict(score=value, label=reason, explanation=REASONS[reason])
    return results


def measurement(
    name: str,
    tid: str,
    sid: str,
    parent: str | None,
    attrs: dict,
    start: int,
    end: int | None,
    kind: str = "CHAIN",
) -> dict:
    return dict(
        name=name,
        span_kind=kind,
        context=dict(trace_id=tid, span_id=sid),
        parent_id=parent,
        start_time=stamp(start),
        end_time=stamp(end if end is not None else start),
        status_code="UNSET",
        status_message="",
        attributes=attrs,
        events=[],
    )


def provider_attributes(meter: dict) -> dict:
    """Extract only whitelisted metering fields. Never forward prompts, responses, or reasoning."""
    require(meter["outcome"] in PROVIDER_OUTCOMES and meter["reason"] in PROVIDER_REASONS, "unreviewed model status")
    revision = meter["model_revision"]
    require(
        isinstance(revision, str) and bool(re.fullmatch(r"[A-Za-z0-9._-]{2,80}", revision)),
        "invalid model_revision",
    )
    require(type(meter["calls"]) is int and meter["calls"] in (0, 1), "invalid physical call count")
    require(
        type(meter["start_ns"]) is int
        and type(meter["end_ns"]) is int
        and 0 < meter["start_ns"] <= meter["end_ns"],
        "invalid provider timestamps",
    )
    safe: dict[str, object] = {
        "calls": meter["calls"],
        "outcome": meter["outcome"],
        "reason": meter["reason"],
        "model_revision": revision,
    }
    for key in ("input_tokens", "output_tokens", "thinking_tokens", "total_tokens"):
        val = meter.get(key)
        if val is not None:
            require(type(val) is int and 0 <= val < 2**31, f"invalid token count for {key}")
            safe[key] = val
    for key in ("template_digest", "request_digest"):
        require(
            isinstance(meter.get(key), str) and bool(re.fullmatch(r"[a-f0-9]{64}", meter[key])),
            f"invalid {key}",
        )
        safe[key] = meter[key]
    if "cost_status" in meter:
        require(meter["cost_status"] in ("known", "unknown", "zero"), "invalid cost_status")
        safe["cost_status"] = meter["cost_status"]
    return safe


def visible_observations(directory: Path, report: dict) -> list[dict]:
    """Emit only approved semantic categories and per-trial aliases; never raw log prose."""
    secret = (directory / "aliases.key").read_bytes()
    observations = []
    for claim in report.get("facts", []):
        fields = [part.strip() for part in claim.get("summary", "").split("|")]
        if len(fields) != 5 or fields[1] != claim.get("kind") or not trace.allowed("role", fields[1]):
            continue
        subject, role, state, _, phase = fields
        item: dict[str, object] = dict(subject=trace.alias(secret, "subject", subject), role=role)
        if trace.allowed("state", state):
            item["state"] = state
        if phase:
            item["round"] = trace.alias(secret, "round", phase)
        for ref in claim.get("evidence_refs", []):
            if ref.startswith("rule:") and len(ref.split(":")) >= 2 and trace.allowed("rule", ref.split(":")[1]):
                item["rule"] = ref.split(":")[1]
        observations.append(item)
    return observations


def business_summary(events: list[dict], trial: dict) -> dict:
    """Summarize the 6 Phoenix business questions strictly from controlled codes and digests."""
    read_pages_spans = [e for e in events if e["name"] == "read_pages"]
    select_spans = [e for e in events if e["name"] == "select_context"]
    domain_spans = [e for e in events if e["name"] == "resolve_domain"]
    decision_spans = [e for e in events if e["name"] in ("bind_event", "verify_claim", "check_conflict", "identify_gap")]
    readback_spans = [e for e in events if e["name"] == "authorized_readback"]

    pages = sum(s["attrs"].get("pages", 0) for s in read_pages_spans)
    visible_count = select_spans[-1]["attrs"].get("visible", 0) if select_spans else 0
    total_count = select_spans[-1]["attrs"].get("total", 0) if select_spans else 0
    clipped_count = select_spans[-1]["attrs"].get("clipped", 0) if select_spans else 0
    coverage = select_spans[-1]["attrs"].get("coverage", "unknown") if select_spans else "unknown"
    material_digest = select_spans[-1]["attrs"].get("snapshot") if select_spans else None

    rule_ids = sorted({
        r
        for s in domain_spans
        for r in (s["attrs"].get("rules", []) if isinstance(s["attrs"].get("rules"), list) else [])
    } | {
        s["attrs"]["rule"] for s in decision_spans if "rule" in s["attrs"]
    })
    decision_reasons = sorted({s["attrs"]["reason"] for s in decision_spans if "reason" in s["attrs"]})
    evidence_aliases = sorted({
        alias
        for s in decision_spans
        for alias in (s["attrs"].get("evidence", []) if isinstance(s["attrs"].get("evidence"), list) else [])
    })

    summary: dict[str, object] = dict(
        page_count=pages,
        visible_fragments=visible_count,
        total_fragments=total_count,
        clipped_fragments=clipped_count,
        coverage=coverage,
        rule_ids=rule_ids,
        decision_reasons=decision_reasons,
        evidence_alias_count=len(evidence_aliases),
        readback_gets=len(readback_spans),
        attempt_kind=trial.get("attempt_kind", "first"),
    )
    if material_digest:
        summary["material_digest"] = material_digest
    if "context_version" in trial:
        require(
            isinstance(trial["context_version"], str)
            and bool(re.fullmatch(r"[A-Za-z0-9._-]{1,64}", trial["context_version"])),
            "invalid context_version",
        )
        summary["context_version"] = trial["context_version"]
    return summary


def evaluation_spans(score: dict, output: dict, results: dict) -> list[dict]:
    tid = digest(["m32r.evaluation.score", output])[:32]
    root_id = digest([tid, "root"])[:16]
    require(type(score["critical"]) is int and 0 <= score["critical"] < 2**31, "invalid critical count")
    attrs = {
        k: v
        for k, v in output.items()
        if k not in ("roles", "observations", "business_summary", "stages")
        and isinstance(v, (str, int, float, bool))
    }
    attrs.update(grader=score["grader_sha256"], critical=score["critical"], strict=score["strict"])
    spans = [
        measurement("evaluation.score", tid, root_id, None, attrs, score["start_ns"], score["end_ns"], "EVALUATOR")
    ]
    previous = score["start_ns"]
    steps = () if "terminal_status" in output else STEPS
    for name, step in zip(steps, score["steps"], strict=True):
        require(
            step["name"] == name and previous <= step["start_ns"] <= step["end_ns"] <= score["end_ns"],
            "invalid evaluation step timing",
        )
        previous = step["end_ns"]
        labels = {key: value["label"] for key, value in results.items()} if name == "check_bounds" else {}
        spans.append(
            measurement(name, tid, digest([tid, name])[:16], root_id, labels, step["start_ns"], step["end_ns"], "EVALUATOR")
        )
    return spans


def apply_stage_counts(row: dict, stage: dict | None) -> None:
    if stage is None:
        return
    totals = {}
    attrs = row["evaluation"]["attributes"]
    for name in STAGES:
        source = stage.get(name)
        if source is None:
            continue
        metrics = {k: source[k] for k in STAGE_COUNTS}
        require(all(type(v) is int and 0 <= v < 2**31 for v in metrics.values()), "invalid stage counts")
        f1 = source.get("f1")
        if f1 is not None:
            require(type(f1) in (float, int) and 0 <= f1 <= 1, "invalid stage F1")
            metrics["f1"] = f1
        totals[name] = metrics
        attrs.update({f"{name}_{key}": value for key, value in metrics.items()})
    row["output"]["stages"] = totals


def attach_provider_span(row: dict, trial: dict, lane: str) -> None:
    """Attach an independent LLM root span for owning calls; 0 extra calls for shared R-D0/R-D reuse."""
    arm = trial["arm"]
    meter = trial.get("provider_meter")
    if meter is None:
        row["output"].setdefault("physical_calls", 0)
        return

    attrs = provider_attributes(meter)
    origin = SHARED_ORIGIN.get(arm, arm)
    shared = arm in SHARED_ORIGIN
    span_name = "model.explain" if arm == "R-E" else "model.propose"
    call_id = digest(["m32r", lane, origin, row["rep"], row["example"], span_name, attrs["request_digest"]])
    tid, sid = call_id[:32], call_id[32:48]

    if shared:
        physical_calls = 0
        row["output"].update(
            provider_trace=tid,
            provider_origin=origin,
            physical_calls=0,
            model_outcome=attrs["outcome"],
            shared_response=True,
        )
    else:
        physical_calls = attrs["calls"]
        field_name = "explanation_trace" if arm == "R-E" else "provider_trace"
        row["output"].update(
            {
                field_name: tid,
                "provider_origin": origin,
                "physical_calls": physical_calls,
                "model_outcome": attrs["outcome"],
                "shared_response": False,
            }
        )
        if arm == "R-E" and "frozen_facts_digest" in trial:
            require(
                isinstance(trial["frozen_facts_digest"], str)
                and bool(re.fullmatch(r"[a-f0-9]{64}", trial["frozen_facts_digest"])),
                "invalid frozen_facts_digest",
            )
            row["output"]["frozen_facts_digest"] = trial["frozen_facts_digest"]

        llm_attrs = dict(attrs, execution=trial["execution"], arm=arm, rep=row["rep"], model_mode="live")
        row["spans"].append(measurement(span_name, tid, sid, None, llm_attrs, meter["start_ns"], meter["end_ns"], "LLM"))

    for span in row["spans"]:
        if span["name"] in ("investigation.execute", "propose"):
            link_key = "explanation_trace" if arm == "R-E" else "provider_trace"
            span["attributes"].update({link_key: tid, "shared_response": shared})


def prepare_trial(trial: dict, score: dict, *, lane: str, stage: dict | None = None) -> dict:
    for key in ("example", "arm", "rep", "execution", "report_version"):
        exact(score[key], trial[key], "score binding mismatch")
    require(trial["arm"] in M32R_ARMS, f"unsupported M3.2-R arm {trial['arm']}")
    require(type(trial["rep"]) is int and trial["rep"] in (1, 2, 3), "invalid repetition number")
    attempt_kind = trial.get("attempt_kind", "first")
    require(attempt_kind in ("first", "diagnostic"), "invalid attempt_kind")

    report = trial["readback"]
    exact(report, trial["published"], "publication vs readback drift")
    if report is not None:
        require(
            report["report_id"] == trial["report_version"] and report_hash(report) == score["projection_sha256"],
            "projection hash mismatch",
        )

    trace_dir = Path(trial["trace_dir"])
    events, workers, readback = service_spans(trace_dir, trial)
    spans = [
        measurement(
            e["name"],
            e["trace_id"],
            e["span_id"],
            e["parent_id"],
            dict(e["attrs"]),
            e["start_ns"],
            e["end_ns"],
        )
        for e in events
    ]
    final = workers[-1]
    summary = business_summary(events, trial)

    if report is None:
        status = trial["terminal_status"]
        require(
            status in {"FAILED", "STOPPED", "TIMEOUT"}
            and trial["report_version"] is None
            and score["projection_sha256"] is None,
            "invalid no-report stop receipt",
        )
        exact(score["strict"], 0, "stopped trial must score strict=0")
        exact(score["dimensions"], dict.fromkeys(DIMENSIONS), "stopped trial dimensions must be None")
        exact(score["reasons"], dict.fromkeys(DIMENSIONS, "NO_REPORT"), "stopped trial reasons must be NO_REPORT")
        output: dict[str, object] = dict(
            execution=trial["execution"],
            arm=trial["arm"],
            rep=trial["rep"],
            attempt_kind=attempt_kind,
            terminal_status=status,
            stop=final["attrs"]["reason"],
            mode=trial["mode"],
            model_mode=trial.get("model_mode", final["attrs"]["model_mode"]),
            observations=[],
            roles={},
            business_summary=summary,
        )
        results = {
            key: dict(score=value, label="NO_REPORT", explanation=REASONS["NO_REPORT"])
            for key, value in {"strict": 0, **score["dimensions"]}.items()
        }
    else:
        output = dict(
            execution=trial["execution"],
            arm=trial["arm"],
            rep=trial["rep"],
            attempt_kind=attempt_kind,
            report=readback["attrs"]["report_version"],
            projection=score["projection_sha256"],
            mode=trial["mode"],
            model_mode=trial.get("model_mode", final["attrs"]["model_mode"]),
            observations=visible_observations(trace_dir, report),
            facts=len(report.get("facts", [])),
            roles=dict(Counter(c["kind"] for c in report.get("facts", []) if c["kind"] in trace.CODES["role"])),
            business_summary=summary,
        )
        results = code_results(score)

    grading = evaluation_spans(score, output, results)
    row = dict(
        example=digest(["m32r-example", trial["example"]]),
        arm=trial["arm"],
        rep=trial["rep"],
        workers=[w["trace_id"] for w in workers],
        readback=readback["span_id"],
        output=output,
        results=results,
        spans=spans + grading,
        evaluation=grading[0],
        start=stamp(workers[0]["start_ns"]),
        end=stamp(readback["end_ns"]),
    )
    apply_stage_counts(row, stage)
    attach_provider_span(row, trial, lane)
    assert_redacted_payload(row)
    return row


def build_study_projection(
    trials: list[dict],
    scores: list[dict],
    lane: str,
    candidate: str,
    pack: str,
    *,
    stages: list[dict] | None = None,
) -> dict:
    """Build a sealed, fully redacted Phoenix projection plan from trials and CODE scores."""
    require(lane in M32R_LANES, f"unknown M3.2-R lane {lane}")
    require(
        bool(re.fullmatch(r"[0-9a-f]{40}", candidate)) and bool(re.fullmatch(r"[0-9a-f]{64}", pack)),
        "invalid candidate or pack digest format",
    )
    require(bool(trials) and bool(scores), "empty trials or scores")
    graders = {s["grader_sha256"] for s in scores}
    require(len(graders) == 1, "mixed grader versions in study")
    grader = next(iter(graders))
    require(bool(re.fullmatch(r"[0-9a-f]{64}", grader)), "invalid grader sha256")

    scores_by_exec = {s["execution"]: s for s in scores}
    require(len(scores_by_exec) == len(scores) == len(trials), "missing or repeated score")
    require(set(scores_by_exec) == {t["execution"] for t in trials}, "unmatched score execution")

    stages_by_exec = {s["execution"]: s for s in stages} if stages is not None else {}
    if stages is not None:
        require(set(stages_by_exec) == set(scores_by_exec), "unmatched stage execution")

    rows = [
        prepare_trial(t, scores_by_exec[t["execution"]], lane=lane, stage=stages_by_exec.get(t["execution"]))
        for t in trials
    ]

    span_ids = [s["context"]["span_id"] for row in rows for s in row["spans"]]
    require(len(span_ids) == len(set(span_ids)), "span_id collision across rows")

    keys = {(r["arm"], r["rep"], r["example"]) for r in rows}
    require(len(keys) == len(rows), "duplicate (arm, rep, example) in projection")
    examples = sorted({r["example"] for r in rows})

    plan = dict(
        study_id="m32r-20261221",
        lane=lane,
        candidate=candidate,
        pack=pack,
        grader=grader,
        examples=examples,
        rows=rows,
    )
    assert_redacted_payload(plan)
    return plan
