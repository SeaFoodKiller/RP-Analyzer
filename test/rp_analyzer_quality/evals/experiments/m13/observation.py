"""Measurements have no dependency on a telemetry installation or a global tracer."""

from dataclasses import dataclass, field
import re
from time import monotonic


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
    "model": {"gemini-2.5-flash"},  # Historical offline scripts only. Live tracing is disabled.
    "prompt_version": {"status-v1"},
}


def allowed(name: str, value: object) -> bool:
    if name in {"investigation_id", "call_id"}:
        return type(value) is str and bool(re.fullmatch("[a-f0-9]{32}", value))
    if name in COUNTS:
        return type(value) is int and 0 <= value < 2**31
    return type(value) is str and value in ENUMS.get(name, ())


@dataclass
class Measurement:
    name: str
    start_ns: int
    end_ns: int
    fields: dict
    children: list["Measurement"] = field(default_factory=list)
    events: list[tuple[str, dict]] = field(default_factory=list)


def validate_projection(recording: Measurement) -> None:
    """Apply the same allowlist to CLI receipts and the final OTLP batch."""
    for row in (recording, *recording.children):
        if (row.name not in KINDS or any(name not in EVENTS for name, _ in row.events)
                or any(not allowed(key, value) for fields in [row.fields, *(f for _, f in row.events)]
                       for key, value in fields.items())):
            raise ValueError("Unsafe observation")


def deliver(mode: str, recording: Measurement) -> dict:
    """Keep export outside the business path and account for dropped telemetry."""
    receipt = dict(export="off", trace_id=None, spans=0, lost_spans=0)
    if mode == "off":
        return receipt
    start = monotonic()
    receipt.update(export="failed", lost_spans=1 + len(recording.children))
    try:
        from . import telemetry

        spans, payload = telemetry.encode(recording)
        receipt.update(trace_id=f"{spans[0].context.trace_id:032x}", spans=len(spans))
        if mode == "memory":
            receipt["lost_spans"] = 0
        else:
            # An interrupted send may have reached the collector. Only the
            # deliberately non-listening failure endpoint guarantees a loss.
            if mode == "local":
                receipt["lost_spans"] = None
            receipt.update(telemetry.post_local(payload, mode, len(spans)))
        if receipt["lost_spans"] == 0:
            receipt["export"] = "ok"
    except TimeoutError:
        receipt["error"] = "timeout"
    except ImportError:
        receipt["error"] = "dependency"
    except Exception:
        # Never use exception strings, stack traces or a remote fallback.
        receipt["error"] = "export"
    receipt["export_ms"] = round(1000 * (monotonic() - start))
    return receipt
