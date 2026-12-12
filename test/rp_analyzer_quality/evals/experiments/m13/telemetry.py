"""Manual OpenInference spans, no auto-instrumentation or process-global providers."""

from http.client import HTTPConnection, HTTPResponse
import socket

from google.protobuf.message import DecodeError
from openinference.semconv.resource import ResourceAttributes
from openinference.semconv.trace import SpanAttributes
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceResponse
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from opentelemetry.trace import set_span_in_context

from .observation import KINDS, Measurement, validate_projection

PROJECT = "m13-local-403a87e"
HOST = "127.0.0.1"
PORT = 16006
MAX_RESPONSE_BYTES = 64 * 1024


def encode(recording: Measurement) -> tuple[tuple[ReadableSpan, ...], bytes]:
    """Validate the entire projection before creating any span. Use a clean root context."""
    validate_projection(recording)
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
        if len(spans) != 1 + len(recording.children):
            raise RuntimeError("Lost spans")
        return spans, encode_spans(spans).SerializeToString()
    finally:
        provider.shutdown()


def acknowledgement(response: HTTPResponse, sent: int) -> dict:
    """Report only verified losses. Never repeat the collector's free-form message."""
    if response.status != 200:
        return dict(lost_spans=None, error="http")
    unknown = dict(lost_spans=None, error="response")
    mime = response.getheader("Content-Type", "").partition(";")[0].strip().lower()
    if mime != "application/x-protobuf":
        return unknown
    body = response.read(MAX_RESPONSE_BYTES + 1)
    length = response.getheader("Content-Length")
    if len(body) > MAX_RESPONSE_BYTES or (length is not None and length != str(len(body))):
        return unknown
    try:
        reply = ExportTraceServiceResponse.FromString(body)
    except DecodeError:
        return unknown
    partial = reply.partial_success
    if not 0 <= partial.rejected_spans <= sent:
        return unknown
    if partial.rejected_spans:
        return dict(lost_spans=partial.rejected_spans, error="rejected")
    if partial.error_message:
        return dict(lost_spans=0, warning="collector")
    return dict(lost_spans=0)


def post_local(payload: bytes, mode: str, sent: int) -> dict:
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
            try:
                connection.request("POST", "/v1/traces", payload, {"Content-Type": "application/x-protobuf"})
            except ConnectionRefusedError:
                return dict(lost_spans=sent, error="refused")
            with connection.getresponse() as response:
                return acknowledgement(response, sent)
        finally:
            connection.close()
