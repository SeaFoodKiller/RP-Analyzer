"""Opt-in LAB timing journal. No collector, evaluator, user text or exception capture."""

from collections.abc import Iterator
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from dataclasses import dataclass
import hmac
import json
import os
from pathlib import Path
import re
import secrets
from time import monotonic_ns, time_ns


OPERATIONS = {
    "investigation.execute", "admit", "resume", "resolve_attempt", "read_pages", "select_context",
    "resolve_domain", "extract", "propose", "bind_event", "verify_claim", "verify_link",
    "compare_fields", "check_conflict", "identify_gap", "explain", "verify_explanation",
    "reauthorize", "project", "publish", "authorized_readback",
}
ALIASES = {
    "investigation", "revision", "execution", "previous_execution", "subject", "target", "round",
    "snapshot", "report_version", "projection", "evidence", "counterevidence",
}
COUNTS = {
    "count", "pages", "remaining", "total", "visible", "before", "after", "calls", "tokens",
    "elapsed_ns", "clipped",
}
CODES = {
    "mode": {"live_service", "replay_service", "recorded"},
    "arm": {"R-A", "R-S", "R-B", "R-C", "R-D0", "R-D", "R-E"},
    "model_mode": {"off", "fixture", "recorded", "live"},
    "coverage": {"complete", "empty", "partial", "denied", "unread", "unknown", "timeout"},
    "topic": {"GIVE_REQUEST", "GIVE_RECEIPT", "GIVE_EXPIRED", "POSITION",
              "REQUEST_STATUS", "CCD_STATUS", "CCD_BLOCKERS"},
    "decision": {
        "ACCEPT", "REJECT", "UNKNOWN", "CONFLICT", "SKIP", "WITHDRAW", "KEEP", "STOP",
        "DUPLICATE", "LOCAL_ONLY", "UNSUPPORTED",
    },
    "reason": {
        "SELECTED", "DISABLED", "OUT_OF_SCOPE", "PACK_MISMATCH", "REVIEW_REQUIRED", "ACCESS_DENIED",
        "AMBIGUOUS_SCOPE", "UNBOUND_RECEIPT", "EXPLICIT_OBSERVATION", "SAME_TARGET_AND_ROUND",
        "NO_POSITION_READBACK", "NO_RECEIPT", "TERMINAL_CONFLICT", "NO_STATUS", "NO_DECISION",
        "EARLIER_ROUND", "NOT_OBSERVED", "DISPLAY_LIMITS", "OTHER_REQUEST", "SAME_REQUEST",
        "OTHER_TARGET_OR_ROUND", "BLOCKERS_UNKNOWN", "RUN_UNPROVEN", "OTHER_LAB_REVISION",
        "BUSINESS_DAY_UNPROVEN", "DUPLICATE_RULE", "SOURCE_MISSING", "NO_APPLICABLE_RULE",
        "OTHER_PROJECT", "PACK_INVALID", "DISPUTED", "WITHDRAWN", "CLOCK_UNCERTAIN",
        "DEADLINE_EXCEEDED", "STORAGE_ERROR", "NOT_READY", "INVALID_TARGET", "SOURCE_CHANGED",
        "ACCESS_REVOKED", "BUDGET_EXHAUSTED", "INCOMPATIBLE", "INTERNAL_ERROR", "UPSTREAM_ERROR",
        "VERIFIED", "VERIFIED_HYPOTHESIS", "INVALID_SPAN", "PLAN_OR_NEGATION_NOT_COMPLETED",
        "UNGROUNDED_VALUE", "SUBJECT_MISMATCH", "RECEIVER_MISMATCH", "SENDER_MISMATCH",
        "LEG_MISMATCH", "REVISION_MISMATCH", "COLUMN_MISMATCH", "VALUE_CONFLICT",
        "DUPLICATE_OBSERVATION", "CHRONOLOGICAL_INVERSION", "MISSING_MAPPING", "AMBIGUOUS_TARGET",
        "AMBIGUOUS_REQUEST", "UNBOUND_RESULT_ROW", "NO_RESULT_ROWS", "ASSERTION_ONLY_NO_READBACK",
        "INCOMPATIBLE_UNIT", "EXPECTATION_MISMATCH", "INVALID_FACT_ID", "INVALID_CONTRARY_FACT_ID",
        "UNVERIFIED_ROOT_CAUSE", "ALTERED_FACT_VALUE", "MISSING_ASSUMPTION_OR_CHECK",
        "MODEL_FALLBACK",
    },
    "state": {
        "CHECKING_FAILED", "PROCESSING", "COMPLETED", "SCHEDULED", "ACCEPTED", "PENDING", "EXPIRED",
        "REJECTED", "WAIT", "WAITING", "FAILED", "PASS", "TIME", "SUSPENDED", "CANCELLED",
        "accepted for processing", "request accepted", "registered", "FO:CHECKING_FAILED", "FO:FAILED",
        "FO:WAITING", "FO:SUSPENDED", "FO:CANCELLED", "FO:PROCESSING", "FO:SCHEDULED", "FO:COMPLETED",
        "receiving_confirmation", "blockers", "position_readback", "STATUS_CONFLICT", "LIST_CONFLICT",
        "EMPTY_WHILE_WAITING", "none",
        "COMPLETE", "PARTIAL", "UNKNOWN", "running", "recovering", "published",
    },
    "role": {
        "observed", "request", "accepted", "expected", "actual", "confirmed", "submitted", "blocked_by",
        "gap", "conflict", "status",
        "amount", "difference", "assertion", "observation",
        "expected_origin", "readback", "rule_derived", "discrepancy", "expectation_mismatch",
        "assertion_only", "ambiguous_target", "missing_result", "incompatible_unit",
        "verified_link", "hypothesis", "local_only",
    },
    "kind": {"request", "check", "transfer", "batch", "confirmation", "logs", "items", "membership"},
    "rule": {"GU-01", "GU-02", "GU-03", "GU-04", "CCD-01", "CCD-02", "CCD-03", "CCD-04"},
    "outcome": {"finished", "interrupted", "missing_end"},
}


def allowed(key: str, value: object) -> bool:
    if key in COUNTS:
        return type(value) is int and 0 <= value < 2**63
    if key in {"evidence", "counterevidence"} and isinstance(value, list):
        return 0 < len(value) <= 64 and all(allowed("subject", item) for item in value)
    if key == "rules" and isinstance(value, list):
        return 0 < len(value) <= 8 and all(allowed("rule", item) for item in value)
    if type(value) is not str:
        return False
    if key in ALIASES:
        return bool(re.fullmatch("[0-9a-f]{32}", value))
    if key in {"pack_digest", "template_digest"}:
        return bool(re.fullmatch("[0-9a-f]{64}", value))
    if key == "version":
        return bool(re.fullmatch(r"[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}", value))
    return value in CODES.get(key, ())


def alias(secret: bytes, field: str, raw: object) -> str:
    """One local secret per trial across worker retries and authorized reads."""
    namespace = {"previous_execution": "execution", "counterevidence": "evidence", "target": "subject"}
    payload = json.dumps([namespace.get(field, field), raw], sort_keys=True, default=str).encode()
    return hmac.digest(secret, payload, "sha256").hex()[:32]


@dataclass
class Window:
    directory: Path
    secret: bytes
    event: dict

    def append(self) -> None:
        path = self.directory / (self.event["trace_id"] + ".ndjson")
        with path.open("ab", buffering=0) as stream:
            stream.write(json.dumps(self.event, separators=(",", ":")).encode() + b"\n")


_current: ContextVar[Window | None] = ContextVar("business_span", default=None)


def annotate(**fields: object) -> None:
    window = _current.get()
    if not window:
        return
    for key, value in fields.items():
        if value is None:
            continue
        with suppress(Exception):
            if key in ALIASES:
                if key in {"evidence", "counterevidence"} and isinstance(value, (list, tuple)):
                    value = [alias(window.secret, key, item) for item in value]
                else:
                    value = alias(window.secret, key, value)
            if allowed(key, value):
                window.event["attrs"][key] = value


def begin(name: str) -> Window | None:
    parent = _current.get()
    if name not in OPERATIONS:
        return None
    if parent:
        directory, secret = parent.directory, parent.secret
    else:
        directory = Path(os.environ["RPA_TRACE_DIR"])
        if not directory.is_absolute() or directory.stat().st_mode & 0o077:
            return None
        key = directory / "aliases.key"
        with suppress(FileExistsError):
            with key.open("xb") as file:
                file.write(secrets.token_bytes(32))
        secret = key.read_bytes()
        if len(secret) != 32:
            return None
    return Window(directory, secret, dict(
        name=name, trace_id=parent.event["trace_id"] if parent else secrets.token_hex(16),
        span_id=secrets.token_hex(8), parent_id=parent.event["span_id"] if parent else None,
        start_ns=time_ns(), end_ns=None, attrs={},
    ))


@contextmanager
def span(name: str, **fields: object) -> Iterator[str | None]:
    """Record both edges. Failure to observe must never swallow a business exception."""
    window = None
    if _current.get() or os.environ.get("RPA_TRACE_DIR"):
        with suppress(Exception):
            window = begin(name)
    if window is None:
        yield None
        return
    token = _current.set(window)
    started = monotonic_ns()
    finished = False
    try:
        if name == "investigation.execute" and fields.get("execution") is None:
            window.event["attrs"]["execution"] = window.event["trace_id"]
        annotate(**fields)
        with suppress(OSError):
            window.append()
        yield window.event["trace_id"]
        finished = True
    finally:
        window.event["end_ns"] = time_ns()
        annotate(elapsed_ns=monotonic_ns() - started, outcome="finished" if finished else "interrupted")
        _current.reset(token)
        with suppress(OSError):
            window.append()


def events(directory: Path) -> list[dict]:
    """Read only a sealed trial. A killed worker has no fabricated end or duration."""
    by_span = {}
    for journal in directory.glob("*.ndjson"):
        for line in journal.read_bytes().splitlines():
            item = json.loads(line)
            key = item["span_id"]
            start = by_span.get(key)
            if journal.stem != item["trace_id"] or bool(start) != (item["end_ns"] is not None):
                raise ValueError("unpaired trace edge")
            if start and (start["end_ns"] or any(start[k] != item[k] for k in (
                "name", "trace_id", "parent_id", "start_ns",
            ))):
                raise ValueError("changed span identity")
            by_span[key] = item
    for item in by_span.values():
        if item["end_ns"] is None:
            item["attrs"]["outcome"] = "missing_end"
    return sorted(by_span.values(), key=lambda event: event["start_ns"])
