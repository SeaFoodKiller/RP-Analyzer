"""Measurements have no dependency on a telemetry installation or a global tracer."""

from dataclasses import dataclass, field
from time import monotonic


@dataclass
class Measurement:
    name: str
    start_ns: int
    end_ns: int
    fields: dict
    children: list["Measurement"] = field(default_factory=list)
    events: list[tuple[str, dict]] = field(default_factory=list)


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
        if mode != "memory":
            telemetry.post_local(payload, mode)
        receipt.update(export="ok", lost_spans=0)
    except TimeoutError:
        receipt["error"] = "timeout"
    except ConnectionRefusedError:
        receipt["error"] = "refused"
    except ImportError:
        receipt["error"] = "dependency"
    except Exception:
        # Never use exception strings, stack traces or a remote fallback.
        receipt["error"] = "export"
    receipt["export_ms"] = round(1000 * (monotonic() - start))
    return receipt
