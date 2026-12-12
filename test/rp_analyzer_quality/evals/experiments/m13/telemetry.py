"""Manual OpenInference spans, no auto-instrumentation or process-global providers."""

from http.client import HTTPConnection
import re
import socket

from openinference.semconv.resource import ResourceAttributes
from openinference.semconv.trace import SpanAttributes
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from opentelemetry.trace import set_span_in_context

from .observation import Measurement

PROJECT = "m13-local-403a87e"
HOST = "127.0.0.1"
PORT = 16006
KINDS = {"investigate": "CHAIN", "read": "TOOL", "model_call": "CHAIN", "generate_content": "LLM"}
EVENTS = {"perform_check", "verify_claims", "publish_report"}
COUNTS = {"step", "returned", "total", "checked", "attempt", "prompt_tokens", "candidate_tokens",
          "total_tokens", "thought_tokens"}
ENUMS = {
    "origin": {"record"},
    "operation": {"items", "logs"},
    "skill": {"bind_failed_attempt", "read_attempt_logs"},
    "outcome": {"complete", "empty", "denied", "OK", "TIMEOUT", "DENIED", "FAILED", "INCOMPLETE", "INVALID"},
    "reason": {"obtain_attempt", "obtain_assertion", "bound_attempt", "unique_retry",
               "complete_empty", "denied", "complete"},
    "claim": {"attempt_failed", "retry_status", "logs_empty"},
    "disposition": {"verified", "rejected", "open"},
    "model": {"gemini-2.5-flash"},
    "prompt_version": {"status-v1"},
}


def allowed(name: str, value: object) -> bool:
    if name in {"investigation_id", "call_id"}:
        return type(value) is str and bool(re.fullmatch("[a-f0-9]{32}", value))
    if name in COUNTS:
        return type(value) is int and 0 <= value < 2**31
    return type(value) is str and value in ENUMS.get(name, ())


def encode(recording: Measurement) -> tuple[tuple[ReadableSpan, ...], bytes]:
    """Validate the entire projection before creating any span. Use a clean root context."""
    records = [recording, *recording.children]
    for row in records:
        if (row.name not in KINDS or any(name not in EVENTS for name, _ in row.events)
                or any(not allowed(key, value) for fields in [row.fields, *(f for _, f in row.events)]
                       for key, value in fields.items())):
            raise ValueError("Unsafe observation")
    resource = Resource({ResourceAttributes.PROJECT_NAME: PROJECT})
    provider = TracerProvider(resource=resource, sampler=ALWAYS_ON, shutdown_on_exit=False)
    memory = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(memory))
    tracer = provider.get_tracer("m13", "1")

    def start(row: Measurement, context: Context):
        attributes = row.fields | {SpanAttributes.OPENINFERENCE_SPAN_KIND: KINDS[row.name]}
        return tracer.start_span(row.name, context=context, attributes=attributes, start_time=row.start_ns)

    try:
        root = start(recording, Context())
        for child in recording.children:
            span = start(child, set_span_in_context(root, Context()))
            span.end(end_time=child.end_ns)
        for name, event in recording.events:
            # Only the wrapper and actual reads have measured start and end times.
            root.add_event(name, event, timestamp=recording.end_ns)
        root.end(end_time=recording.end_ns)
        spans = memory.get_finished_spans()
        if len(spans) != len(records):
            raise RuntimeError("Lost spans")
        return spans, encode_spans(spans).SerializeToString()
    finally:
        provider.shutdown()


def post_local(payload: bytes, mode: str) -> None:
    """Send one OTLP batch directly, with no redirects, environment proxy or retry."""
    with socket.socket() as reserved:
        if mode == "failed":
            # Reserve without listening. No collector is interrupted by the failure control.
            reserved.bind((HOST, 0))
            port = reserved.getsockname()[1]
        elif mode == "local":
            port = PORT
        else:
            raise ValueError("Unknown destination")
        connection = HTTPConnection(HOST, port, timeout=0.2 if mode == "failed" else 1)
        try:
            connection.request("POST", "/v1/traces", payload, {"Content-Type": "application/x-protobuf"})
            with connection.getresponse() as response:
                if response.status != 200:
                    raise OSError("Collector declined export")
        finally:
            connection.close()
