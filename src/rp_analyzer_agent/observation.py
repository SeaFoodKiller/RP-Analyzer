"""Optional, execution-local timing at business boundaries. Nothing leaves this process."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from time import time_ns


@dataclass
class Measurement:
    operation: str
    fields: dict
    started: int = field(default_factory=time_ns)
    ended: int = 0
    children: list["Measurement"] = field(default_factory=list)
    events: list[tuple[int, dict]] = field(default_factory=list)


_active: ContextVar[Measurement | None] = ContextVar("rp_investigation", default=None)


@contextmanager
def measure_investigation():
    """Opt in to one local measurement. The caller owns projection after completion."""
    root = Measurement("investigate", {})
    token = _active.set(root)
    try:
        yield root
    finally:
        root.ended = time_ns()
        _active.reset(token)


@contextmanager
def span(name: str, **fields):
    parent = _active.get()
    if parent is None:
        yield fields
        return
    row = Measurement(name, fields)
    parent.children.append(row)
    token = _active.set(row)
    try:
        yield fields
    except Exception:
        fields["failed"] = True
        raise
    finally:
        row.ended = time_ns()
        _active.reset(token)


def record_decision(decision: dict) -> None:
    current = _active.get()
    if current is not None:
        current.events.append((time_ns(), {
            "claim": decision["claimId"], "disposition": decision["disposition"],
            "reason": decision["reason"], "published": decision["published"],
            "refs": decision["checked"],
        }))
