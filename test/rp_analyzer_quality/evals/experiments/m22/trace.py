"""Project saved process events onto one private OpenInference trace per execution."""

from dataclasses import dataclass
import json
from pathlib import Path
import re

from ...m22.grades import check, same
from ..m13.observation import Measurement
from ..m21.public import digest
from ..m21.trace import encode, project_fields


EVENTS = {
    "admitted": "Admit request", "claimed": "Claim execution", "authorized": "Authorize access",
    "restored": "Select recovery point", "action": "Record logical step",
    "reserved": "Reserve request", "sent": "Send simulated GET", "saved": "Save result",
    "cached": "Reuse saved result", "checkpoint": "Save checkpoint", "verified": "Verify claims",
    "before_commit": "Prepare publication", "committed": "Commit report", "viewed": "Retrieve report",
    "killed": "Worker killed", "finished": "Worker finished",
}


def marker(event: dict, position: int) -> Measurement:
    """Only page counts from successful observations may describe Child B on this frozen pair."""
    name, stamp = event["event"], event["time_ns"]
    check(name in EVENTS and type(stamp) is int and stamp > 0, "unknown recording")
    projected = project_fields({k: event[k] for k in ("operation", "page", "outcome") if k in event}, {})
    fields = dict(event=name, order=position, **projected)
    for key in ("seq", "remaining", "step", "generation"):
        if type(event.get(key)) is int and 0 <= event[key] < 2**31:
            fields[key] = event[key]
    if name == "restored":
        check(type(event.get("hit")) is bool and "remaining" in fields, "missing recovery point")
        fields["checkpoint_hit"] = event["hit"]
    label = [EVENTS[name]]
    if name == "restored":
        label.append("checkpoint selected" if fields["checkpoint_hit"] else "no checkpoint")
        label.append(f"{fields['remaining']} requests left")
    if "operation" in fields:
        label.append(fields["operation"])
    if fields.get("operation") == "logs":
        if name in {"saved", "cached"} and fields.get("outcome") in {"ok", "complete", "partial", "empty"}:
            fields.update(project_fields({k: event.get(k) for k in ("returned", "total")}, {}))
        if fields.get("page") == 2 or (fields.get("page"), fields.get("returned"), fields.get("total")) == (1, 20, 21):
            fields["owner"] = "Child B"
            label.append("Child B")
        if "page" in fields:
            label.append(f"page {fields['page']}")
        if "returned" in fields and "total" in fields:
            label.append(f"{fields['returned']}/{fields['total']}")
    if "outcome" in fields:
        label.append(fields["outcome"])
    return Measurement(" · ".join(label), stamp, stamp, fields)


@dataclass
class Trial:
    example: dict
    output: dict
    grade: int
    grade_ns: int
    traces: list[Measurement]
    report_digest: str  # Private, used only for cross-mode comparisons.
    requests: list[str]  # Fingerprints of per-process request order. No paths in telemetry.


def recorded_trial(root: Path, key: str, result: dict, example: dict, *, resumed: bool, observed: bool = True) -> Trial:
    """Reject missing, withdrawn and misbound submissions before starting any export."""
    check(result["key"] == key and type(result["revision"]) is int and result["job"], "invalid job")
    metrics = ("business", "identity", "reads", "attempts", "known", "failed", "unknown", "remaining", "commits")
    counts = {k: result[k] for k in metrics}
    check(all(type(n) is int and 0 <= n < 2**31 for n in counts.values()), "invalid accounting")
    check(type(result["grade"]) is int and result["grade"] in (0, 1)
          and type(result["grade_ns"]) is int and re.fullmatch("[0-9a-f]{64}", result["digest"]), "missing score")
    report = project_fields(dict(facts=result["facts"], reason=result["stop"]), {})
    check(report.get("reason") in {"complete", "timeout"} and "attempt_failed" in report.get("facts", [])
          and counts["commits"] == 1, "no releasable submission")

    check(set(report["facts"]) <= {"attempt_failed", "status_mismatch"}
          and (report["reason"] == "complete" or report["facts"] == ["attempt_failed"]), "stale claims")
    executions = result["executions"]
    check(len(executions) == len(set(executions)) == 1 + resumed, "wrong execution count")
    check(all(re.fullmatch("[0-9a-f]{32}", e) for e in executions), "invalid execution")
    requests = []
    for execution in executions:
        journal = (root / key / (execution + ".jsonl")).read_bytes().splitlines()
        gets = [json.loads(line) for line in journal]
        check(gets and all(e["job"] == result["job"] and e["revision"] == result["revision"]
                           and e["execution"] == execution for e in gets), "wrong request binding")
        requests.append(digest([[e["seq"], e["path"], e["status"]] for e in gets]))
    files = {p.name.removesuffix(".events.jsonl"): p for p in (root / key).glob("*.events.jsonl")}
    check(files.keys() == (set(executions) if observed else set()), "wrong event inventory")
    summary = dict(facts=report["facts"], stop=report["reason"], **counts)
    trial = Trial(example, summary, result["grade"], result["grade_ns"], [], result["digest"], requests)
    if not observed:
        return trial
    job = digest(["job", result["job"]])[:24]
    revision = digest([job, result["revision"]])[:24]
    traces = trial.traces
    first_page = None
    for execution in executions:
        events = [json.loads(line) for line in files[execution].read_bytes().splitlines()]
        check(events and all(e["job"] == result["job"] and e["revision"] == result["revision"]
                             and e["execution"] == execution for e in events), "wrong execution binding")
        check(not any(e.get("outcome") in {"denied", "conflict", "unavailable", "invalid", "incompatible"}
                      for e in events), "withdrawn evidence")
        children = [marker(e, i) for i, e in enumerate(events, 1)]
        check(children[0].fields["event"] == "admitted" and all(
            a.start_ns <= b.start_ns for a, b in zip(children, children[1:])), "missing or reordered events")
        for point in children:
            fields = point.fields
            if fields.get("owner") == "Child B" and fields["page"] == 1:
                first_page = fields["seq"]
            if first_page is not None and fields["event"] == "cached" and fields.get("seq") == first_page:
                fields["owner"] = "Child B"
                point.name += " · Child B"
        attrs = dict(source="recorded", job=job, revision=revision, **{"session.id": revision},
                     execution=digest(["execution", execution])[:24], example=example["example"])
        if traces:
            attrs["previous_execution"] = traces[-1].fields["execution"]
        # The root covers the recorded window. Every operation is an instant, including a hard exit.
        traces.append(Measurement("Recorded recovery" if len(traces) else "Recorded investigation",
                                  children[0].start_ns, children[-1].end_ns, attrs, children))
    last = traces[-1].children
    check(last[-1].fields["event"] == "finished" and first_page is not None, "incomplete trace")
    if resumed:
        check(traces[0].children[-1].fields["event"] == "killed" and traces[0].end_ns <= traces[1].start_ns,
              "missing interruption")
    traces[-1].fields.update(summary)
    return trial


def compare_controls(normal: Trial, control: Trial) -> None:
    """Only timestamps and per-process identities may differ across the three export modes."""
    for key in ("example", "output", "grade", "report_digest", "requests"):
        same(getattr(control, key), getattr(normal, key), "control result mismatch")
    if not control.traces:
        return  # The disabled observer persisted only the separate source journal.
    for left, right in zip(normal.traces, control.traces, strict=True):
        same([e.fields for e in left.children], [e.fields for e in right.children], "control sequence mismatch")


def deliver(window: Measurement | None, project: str, mode: str) -> dict:
    """Use one bounded OTLP attempt. Keep exceptions and collector details out of the receipt."""
    if mode == "off":
        return dict(export="off", trace_id=None, spans=0, lost_spans=0)
    check(window is not None and mode in {"local", "failed"}, "unsupported destination")
    from ..m13.telemetry import post_local

    trace, count, payload = encode(window, project)
    receipt = dict(export="failed", trace_id=trace, spans=count, lost_spans=None)
    try:
        receipt.update(post_local(payload, mode, count))
    except TimeoutError:
        receipt.update(error="timeout", lost_spans=count if mode == "failed" else None)
    except OSError:
        receipt.update(error="transport")
    if receipt["lost_spans"] == 0:
        receipt["export"] = "ok"
    return receipt
