"""Export measured business operations after a run. Never serialize graph state or raw inputs."""

import json
import re
from time import monotonic
from uuid import uuid4

from ..m13.observation import Measurement


PROJECT = "rp-analyzer-m21"
NAMES = {
    "investigate": "Investigate original failure",
    "choose_check": "Choose next check", "bind_failed_attempt": "Bind failed attempt",
    "read_attempt_logs": "Search logs", "extract_assertion": "Check assertion evidence",
    "read_page": "Validate log page", "rp_request": "Source request",
    "budget_stop": "Stop before request", "verify_claims": "Verify claims after read",
    "review_before_report": "Recheck findings", "recheck_access": "Recheck publication access",
    "publish_report": "Publish scoped report", "verify_publication": "Verify final citations",
    "parse_message": "Parse structured assertion",
}
CLAIMS = {"attempt_failed", "retry_status", "logs_empty", "status_mismatch", "other_case"}
ENUMS = {
    "operation": {"identity", "launch", "items", "item", "children", "suite", "retries", "logs", "bff"},
    "transport": {"simulation", "http"}, "action": {"run", "stop"},
    "outcome": {"complete", "partial", "empty", "denied", "ok", "timeout", "invalid",
                "unavailable", "not_found", "invalid_binding", "budget_exhausted"},
    "reason": {"obtain_attempt", "obtain_assertion", "bound_attempt", "unique_retry", "complete_empty",
               "bound_assertion", "distinct_test_case", "denied", "partial", "budget_exhausted",
               "timeout", "invalid_scope", "invalid_binding", "conflict", "complete", "invalid",
               "evidence_gap", "unavailable", "unsupported_claim", "invalid_decision"},
    "claim": CLAIMS, "disposition": {"verified", "rejected", "open"},
}
COUNTS = {"actions", "reads", "assertions", "claims", "page", "pages", "status", "total", "returned", "http_left"}


def project_fields(fields: dict, aliases: dict) -> dict:
    """Build a new flat object, including only known scalar values and local aliases."""
    safe = {}
    for key, value in fields.items():
        if key in COUNTS and type(value) is int and 0 <= value < 2**31:
            safe[key] = value
        elif key in ("failed", "published") and type(value) is bool:
            safe[key] = value
        elif key in ENUMS and type(value) is str and value in ENUMS[key]:
            safe[key] = value
        elif key == "target" and type(value) is int and f"item:{value}" in aliases:
            safe[key] = aliases[f"item:{value}"]
        elif key == "refs" and type(value) is list:
            safe[key] = [aliases[ref] for ref in value if type(ref) is str and ref in aliases]
        elif key == "facts" and type(value) is list:
            safe[key] = [v for v in value if type(v) is str and v in CLAIMS]
    if safe.get("outcome") in ("denied", "timeout", "unavailable", "not_found", "invalid"):
        for key in ("refs", "returned", "total", "pages"):
            safe.pop(key, None)
    return safe


def projection(measured, result: dict, *, execution: str, example: str, arm: str) -> Measurement:
    """One alias per observed owner, reused by HTTP, coverage and verification."""
    if (not re.fullmatch("[a-f0-9]{32}", execution) or not re.fullmatch("[a-f0-9]{12}", example)
            or arm not in {"candidate", "live", "replay", "control"}):
        raise ValueError("Invalid trace linkage")
    original = result["request"]["attemptId"]
    owners = [s["itemId"] for s in result["steps"] if s.get("operation") == "logs" and s["itemId"] != original]
    aliases = {f"item:{original}": "Original"}
    aliases.update({f"item:{item}": f"Child {chr(65+i)}" for i, item in enumerate(owners)})
    for i, row in enumerate(result["evidence"]):
        ref = row["id"]
        if row["source"] == "items":
            aliases.setdefault(ref, f"Related {i+1}")
        elif row["source"] == "logs":
            owner = aliases[f"item:{row['itemId']}"]
            aliases[ref] = f"{owner} assertion" if "assertion" in row else f"{owner} query"

    # Do not export earlier material after a final authorization failure.
    if result["request"]["authority"] == "rp-reader" and (
        "attempt_failed" not in result["report"]["facts"]
        or result["report"]["stopReason"] in ("denied", "conflict")
    ):
        raise ValueError("No releasable RP trace")

    def visit(row):
        attrs = project_fields(row.fields, aliases)
        label = NAMES[row.operation]
        if row.operation == "rp_request":
            label = ("GET " if attrs["transport"] == "http" else "Simulate ") + attrs["operation"]
        if "target" in attrs:
            label += " · " + attrs["target"]
        if "page" in attrs:
            label += f" · page {attrs['page']}"
        if attrs.get("outcome") == "partial" and row.operation == "read_page":
            attrs["next"] = "More rows remain. Check budget before next page."
        if row.operation == "budget_stop":
            attrs["next"] = "Page not sent. Reserve the publication access check."
        if row.operation == "investigate":
            attrs.update(execution=execution, example=example, arm=arm, trial=1, data_version="m21-v1")
            attrs.update(project_fields(dict(facts=result["report"]["facts"], reason=result["report"]["stopReason"]), aliases))
        events = [(stamp, project_fields(fields, aliases)) for stamp, fields in row.events]
        return Measurement(label, row.started, row.ended, attrs, [visit(c) for c in row.children], events)

    return visit(measured)


def encode(root: Measurement, project: str):
    """Emit only already projected values to a private, non-global OpenInference tracer."""
    from openinference.semconv.resource import ResourceAttributes
    from opentelemetry.context import Context
    from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    from opentelemetry.sdk.trace.sampling import ALWAYS_ON
    from opentelemetry.trace import set_span_in_context

    if project != PROJECT and not re.fullmatch(r"Experiment-[a-f0-9]{24}", project):
        raise ValueError("Not a local M2 project")
    provider = TracerProvider(resource=Resource({ResourceAttributes.PROJECT_NAME: project}),
                              sampler=ALWAYS_ON, shutdown_on_exit=False)
    memory = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(memory))
    tracer = provider.get_tracer("rp-analyzer.m21")

    def emit(row, context):
        fields = row.fields
        attrs = fields | {"openinference.span.kind": "TOOL" if "transport" in fields else "CHAIN",
                          "output.value": json.dumps(fields, ensure_ascii=False), "output.mime_type": "application/json"}
        active = tracer.start_span(row.name, context=context, attributes=attrs, start_time=row.start_ns)
        for child in row.children:
            emit(child, set_span_in_context(active, Context()))
        for stamp, decision in row.events:
            active.add_event("Claim decision", decision, timestamp=stamp)
        active.end(end_time=row.end_ns)
        return f"{active.get_span_context().trace_id:032x}"

    try:
        trace_id = emit(root, Context())
        spans = memory.get_finished_spans()
        return trace_id, len(spans), encode_spans(spans).SerializeToString()
    finally:
        provider.shutdown()


def deliver(measured, result: dict, *, mode: str, example: str, arm: str, project: str = PROJECT) -> dict:
    """One bounded local attempt. An ambiguous response never triggers a new investigation."""
    receipt = dict(execution=uuid4().hex, export="off", trace_id=None, spans=0, lost_spans=0)
    if mode == "off":
        return receipt
    start = monotonic()
    receipt.update(export="failed", lost_spans=None)
    try:
        from ..m13.telemetry import post_local

        if mode not in ("local", "failed"):
            raise ValueError("Unknown export mode")
        root = projection(measured, result, execution=receipt["execution"], example=example, arm=arm)
        trace, count, payload = encode(root, project)
        receipt.update(trace_id=trace, spans=count)
        receipt.update(post_local(payload, mode, count))
        if receipt.get("lost_spans") == 0:
            receipt["export"] = "ok"
    except TimeoutError:
        receipt.update(error="timeout", lost_spans=receipt["spans"] if mode == "failed" else None)
    except Exception:
        receipt.update(error="export")
    receipt["export_ms"] = round(1000 * (monotonic() - start))
    return receipt
