"""Metered, idempotent Gemini API adapter and read-only proposal replay for M3.2-R.

Enforces pinned wire configuration through the installed ``google-genai==3.6.1``
SDK and a custom ``httpx.BaseTransport`` guard, backed by a single-writer SQLite
pre-send reservation ledger. Guarantees at-most-once physical dispatch per
``study_key``, strict model-version verification, exact ``raw_sha256`` hashing,
and secret-free audit receipts.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import threading
from time import monotonic, time
from typing import Any, Literal
from uuid import uuid4

import httpx
from pydantic import Field, ValidationError

from .context import diagnose_quote_lookup, locate_unique_quote
from .contracts import (
    CONTRACT_VERSION,
    ExplanationProposal,
    FieldObservation,
    FrozenContract,
    HypothesisItem,
    InvestigationContext,
    ProposalBundle,
    ProposedEvent,
    ProposedLink,
    SpanRef,
    canonical_bytes,
    canonical_digest,
)
from .prompts import (
    DEFAULT_MODEL,
    DEFAULT_TIMEOUT_SECONDS,
    EXPLANATION_LOCAL_BOUNDS,
    EXTRACTION_LOCAL_BOUNDS,
    build_explanation_request,
    build_extraction_request,
)

ORIGIN = "https://generativelanguage.googleapis.com"
API_VERSION = "v1beta"
EXPECTED_SDK_VERSION = "3.6.1"
OFFLINE_ENV_VAR = "M32R_OFFLINE_ONLY"

_DISPATCH_STATS_LOCK = threading.Lock()
_DISPATCH_STATS: dict[str, int] = {
    "live_network_calls": 0,
    "mock_transport_calls": 0,
    "offline_blocked_calls": 0,
    "recorded_replays": 0,
}

ParseStage = Literal[
    "transport_envelope",
    "json_decode",
    "schema_keys",
    "schema_type",
    "schema_integrity",
    "quote_grounding",
    "local_bounds",
    "contract_validation",
    "reference_integrity",
]

_ERROR_CLASS_KEYWORDS = (
    "api key",
    "quota",
    "expired",
    "invalid argument",
    "thinking",
    "schema",
    "complex",
    "too many states",
    "region",
    "location",
    "not supported",
    "billing",
    "temperature",
    "token",
    "model",
)

_EXTRACTION_TOP_KEYS = frozenset({"events", "links", "notes"})
_EXTRACTION_EVENT_KEYS = frozenset(
    {
        "event_id",
        "kind",
        "object_ids",
        "fields",
        "event_time",
        "observed_at",
        "business_date",
        "expiry_date",
        "revision",
        "check_number",
        "evidence",
    }
)
_EXTRACTION_FIELD_KEYS = frozenset({"name", "value", "unit", "role", "source_role", "evidence"})
_EXTRACTION_LINK_KEYS = frozenset(
    {"link_id", "from_event", "to_event", "relation", "evidence", "alternatives", "missing_keys"}
)
_QUOTE_KEYS = frozenset({"ref", "quote", "role_hint"})
_REQUIRED_QUOTE_KEYS = frozenset({"ref", "quote"})
_EXPLANATION_TOP_KEYS = frozenset({"summary", "first_discrepancy_note", "hypotheses", "next_check"})
_HYPOTHESIS_KEYS = frozenset(
    {
        "hypothesis_id",
        "summary",
        "supporting_fact_ids",
        "contrary_fact_ids",
        "unresolved_assumption",
        "discriminating_check",
    }
)


class DispatchError(Exception):
    """Base error for pre-send, ledger, or authorization refusal."""


class DispatchHaltedError(DispatchError):
    """Raised when dispatch is paused due to 429, identity conflict, or unknown delivery."""

    def __init__(self, reason: str, *, retry_after: int | None = None) -> None:
        self.reason = reason
        self.retry_after = retry_after
        detail = f"Provider dispatch halted: {reason}"
        if retry_after is not None:
            detail += f" (retry_after={retry_after}s)"
        super().__init__(detail)


class DispatchIneligibleError(DispatchError):
    """Raised when authorization or eligibility fails before dispatch or readback."""


class DispatchOfflineError(DispatchIneligibleError):
    """Raised when a live or uncached Gemini send is blocked by offline-only policy."""


def is_offline_only() -> bool:
    """Return True when ``M32R_OFFLINE_ONLY`` blocks all live model dispatch."""
    raw = os.environ.get(OFFLINE_ENV_VAR, "").strip().lower()
    return raw in ("1", "true", "yes", "on")


def _record_dispatch_stat(key: str) -> None:
    with _DISPATCH_STATS_LOCK:
        _DISPATCH_STATS[key] += 1


def get_provider_dispatch_stats() -> dict[str, Any]:
    """Return thread-safe runtime counters for cross-verifying zero live model calls."""
    with _DISPATCH_STATS_LOCK:
        snapshot = dict(_DISPATCH_STATS)
    snapshot["offline_only_env"] = is_offline_only()
    return snapshot


def reset_provider_dispatch_stats() -> None:
    """Reset runtime dispatch counters (intended for isolated test setup)."""
    with _DISPATCH_STATS_LOCK:
        for key in _DISPATCH_STATS:
            _DISPATCH_STATS[key] = 0


def _enforce_offline_guard(entry_point: str, *, offline_override: bool | None = None) -> None:
    """Block physical or uncached model dispatch whenever offline-only policy is active."""
    offline_active = is_offline_only() if offline_override is None else offline_override
    if offline_active:
        _record_dispatch_stat("offline_blocked_calls")
        raise DispatchOfflineError(
            f"Live Gemini dispatch blocked at {entry_point} ({OFFLINE_ENV_VAR} offline guard active)"
        )


class ParseDiagnostic(FrozenContract):
    """Locatable diagnostic emitted during wire envelope unpacking and bound verification."""

    stage: ParseStage
    path: str = Field(min_length=1)
    reason: str = Field(min_length=1, max_length=64)
    scope: str | None = None
    index: int | None = None
    limit: int | None = Field(default=None, ge=0)
    actual_count: int | None = Field(default=None, ge=0)
    omitted_range: str | None = None
    ref: str | None = None
    quote: str | None = None
    extra_keys: list[str] = Field(default_factory=list)
    missing_keys: list[str] = Field(default_factory=list)
    missing_event_ids: list[str] = Field(default_factory=list)
    detail: str | None = None

    def to_unresolved_entry(self) -> dict[str, Any]:
        """Serialize to compact dict preserving legacy ``unresolved`` keys plus ``stage``/``path``."""
        data = self.model_dump(exclude_none=True)
        for list_key in ("extra_keys", "missing_keys", "missing_event_ids"):
            if not data.get(list_key):
                data.pop(list_key, None)
        return data


class EnvelopeParseReport(FrozenContract):
    """Structured result of unpacking an extraction or explanation wire envelope."""

    operation: Literal["extract", "explain"]
    outcome: Literal["OK", "PARTIAL", "INVALID", "REFUSED"]
    reason: str = ""
    proposal: ProposalBundle | ExplanationProposal | None = None
    diagnostics: list[ParseDiagnostic] = Field(default_factory=list)
    omitted_ranges: list[str] = Field(default_factory=list)


class _EnvelopeSchemaFailure(ValueError):
    """Internal short-circuit carrying an exact locatable :class:`ParseDiagnostic`."""

    def __init__(self, diagnostic: ParseDiagnostic) -> None:
        self.diagnostic = diagnostic
        super().__init__(diagnostic.detail or f"{diagnostic.stage}:{diagnostic.path}:{diagnostic.reason}")


class DispatchIdentityError(DispatchError):
    """Raised when an existing study_key is reused with changed request or input digests."""


class DispatchIntegrityError(DispatchError):
    """Raised when a persisted ledger receipt fails checksum verification."""


class DispatchConflictError(DispatchError):
    """Raised when a study_key is already reserved or ownership changes mid-flight."""


class ProviderReceipt(FrozenContract):
    """Immutable, secret-free audit receipt for one metered provider operation."""

    call_id: str = Field(min_length=1, max_length=96)
    study_key: str = Field(min_length=1, max_length=256)
    operation: Literal["extract", "explain"]
    model_requested: str = Field(min_length=1, max_length=128)
    model_version: str = Field(min_length=1, max_length=128)
    sdk_version: str = Field(min_length=1, max_length=32)
    request_digest: str = Field(min_length=64, max_length=64)
    visible_digest: str = Field(min_length=64, max_length=64)
    rules_digest: str = Field(min_length=64, max_length=64)
    template_digest: str = Field(min_length=64, max_length=64)
    schema_digest: str = Field(min_length=64, max_length=64)
    raw_sha256: str | None = Field(default=None, min_length=64, max_length=64)
    calls: int = Field(ge=0, le=1)
    http_status: int | None = None
    outcome: Literal[
        "OK",
        "PARTIAL",
        "INVALID",
        "REFUSED",
        "ERROR",
        "TIMEOUT",
        "UNKNOWN",
        "UNSENT",
    ]
    reason: str = Field(default="", max_length=64)
    halt: bool = False
    retry_after: int | None = Field(default=None, ge=0)
    provider_error_class: str | None = Field(default=None, max_length=64)
    model_ms: int = Field(default=0, ge=0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    thinking_tokens: int | None = Field(default=None, ge=0)
    cached_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)
    cost_usd: float | None = None
    requested_settings: dict[str, Any] = Field(default_factory=dict)
    confirmed_settings: dict[str, Any] = Field(default_factory=dict)
    from_ledger: bool = False


class DispatchOutcome(FrozenContract):
    """Combined immutable result of one extraction or explanation dispatch."""

    receipt: ProviderReceipt
    proposal: ProposalBundle | ExplanationProposal | None = None
    unresolved: list[dict[str, Any]] = Field(default_factory=list)
    packet: dict[str, Any] | None = None


def load_gemini_profile(path: Path | str) -> tuple[str, str]:
    """Read ``(GEMINI_MODEL, GEMINI_API_KEY)`` from a local ``.env`` profile.

    Never echoes or embeds key material in error messages.
    """
    profile_path = Path(path)
    fields: dict[str, str] = {}
    for raw_line in profile_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, sep, value = line.partition("=")
        if not sep:
            continue
        key = key.strip()
        if key not in ("GEMINI_MODEL", "GEMINI_API_KEY"):
            continue
        if key in fields:
            raise ValueError("Ambiguous Gemini profile: duplicate setting")
        cleaned = value.strip()
        if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in ("'", '"'):
            cleaned = cleaned[1:-1]
        fields[key] = cleaned
    model = fields.get("GEMINI_MODEL", "").strip()
    api_key = fields.get("GEMINI_API_KEY", "").strip()
    if not model or not api_key:
        raise ValueError("Incomplete Gemini profile: GEMINI_MODEL and GEMINI_API_KEY are required")
    return model, api_key


def strict_json_loads(raw: bytes | str) -> Any:
    """Decode JSON strictly, rejecting duplicate object keys and NaN/Infinity."""

    def reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key!r}")
            result[key] = value
        return result

    def reject_constant(token: str) -> Any:
        raise ValueError(f"Unsupported JSON constant: {token!r}")

    text = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw
    return json.loads(
        text,
        object_pairs_hook=reject_duplicates,
        parse_constant=reject_constant,
    )


def detect_identity_conflict(
    raw: bytes,
    expected_model: str,
    *,
    allowed_model_versions: set[str] | None = None,
) -> tuple[bool, str | None]:
    """Verify ``modelVersion`` and ``provider`` before normal JSON parsing.

    Detects duplicate ``modelVersion`` fields, missing/empty identity, or
    unexpected provider drift even when the rest of the envelope is malformed.
    """
    try:
        pairs = json.loads(raw.decode("utf-8"), object_pairs_hook=tuple)
    except (UnicodeDecodeError, ValueError):
        return False, None
    if not isinstance(pairs, tuple):
        return True, None
    models = [value for key, value in pairs if key == "modelVersion"]
    providers = [value for key, value in pairs if key == "provider"]
    if any(provider != "google" for provider in providers):
        return True, None
    if len(models) != 1 or not isinstance(models[0], str) or not models[0].strip():
        return True, None
    observed = models[0]
    allowed = allowed_model_versions if allowed_model_versions is not None else {expected_model}
    if observed not in allowed:
        return True, observed
    return False, observed


def _classify_http_error(raw: bytes) -> str:
    try:
        message = strict_json_loads(raw)["error"]["message"].lower()
    except (UnicodeDecodeError, ValueError, AttributeError, TypeError, KeyError):
        return "unclassified"
    for keyword in _ERROR_CLASS_KEYWORDS:
        if keyword in message:
            return keyword
    return "other"


def _parse_retry_after(header_value: str | None) -> int | None:
    if not header_value:
        return None
    stripped = header_value.strip()
    if len(stripped) <= 10 and stripped.isascii() and stripped.isdigit():
        return int(stripped)
    return None


def extract_usage_metadata(envelope: Mapping[str, Any]) -> tuple[bool, dict[str, int | None]]:
    """Validate Gemini ``usageMetadata`` counts without inventing cost."""
    usage = envelope.get("usageMetadata")
    counts: dict[str, int | None] = {
        "input_tokens": None,
        "output_tokens": None,
        "thinking_tokens": None,
        "cached_tokens": None,
        "total_tokens": None,
    }
    if not isinstance(usage, Mapping):
        return False, counts

    mapping = (
        ("promptTokenCount", "input_tokens"),
        ("candidatesTokenCount", "output_tokens"),
        ("thoughtsTokenCount", "thinking_tokens"),
        ("cachedContentTokenCount", "cached_tokens"),
        ("totalTokenCount", "total_tokens"),
    )
    for wire_key, field_name in mapping:
        if wire_key in usage:
            raw_value = usage[wire_key]
            if type(raw_value) is not int or raw_value < 0:
                return False, counts
            counts[field_name] = raw_value

    sent = counts["input_tokens"]
    total = counts["total_tokens"]
    valid = (
        sent is not None
        and total is not None
        and sent > 0
        and sent + (counts["output_tokens"] or 0) + (counts["thinking_tokens"] or 0) <= total
        and (counts["cached_tokens"] or 0) <= sent
    )
    return valid, counts


def _check_exact_keys(
    obj: Mapping[str, Any],
    expected: frozenset[str],
    path: str,
) -> ParseDiagnostic | None:
    keys = set(obj.keys())
    if keys == expected:
        return None
    extra = sorted(keys - expected)
    missing = sorted(expected - keys)
    if extra and missing:
        reason = "key_mismatch"
    elif extra:
        reason = "unexpected_keys"
    else:
        reason = "missing_keys"
    return ParseDiagnostic(
        stage="schema_keys",
        path=path,
        reason=reason,
        extra_keys=extra,
        missing_keys=missing,
    )


def _pydantic_error_path(base_path: str, exc: ValidationError) -> str:
    errors = exc.errors()
    if not errors:
        return base_path
    loc = errors[0].get("loc", ())
    path = base_path
    for part in loc:
        if isinstance(part, int):
            path += f"[{part}]"
        else:
            path += f".{part}"
    return path


def _summarize_validation_error(exc: ValidationError) -> str:
    errors = exc.errors()
    if not errors:
        return "validation_error"
    first = errors[0]
    err_type = str(first.get("type", "validation_error"))
    msg = str(first.get("msg", "")).strip()
    return f"{err_type}: {msg}"[:240] if msg else err_type[:240]


def _extract_single_model_text_with_diagnostics(
    envelope: Any,
) -> tuple[str, str, str | None, ParseDiagnostic | None]:
    """Validate Gemini candidate envelope and return ``(outcome, reason, text, diagnostic)``."""
    if not isinstance(envelope, Mapping):
        return (
            "INVALID",
            "schema",
            None,
            ParseDiagnostic(
                stage="transport_envelope",
                path="$",
                reason="envelope_not_object",
            ),
        )
    candidates = envelope.get("candidates")
    prompt_feedback = envelope.get("promptFeedback")
    if not candidates and isinstance(prompt_feedback, Mapping) and prompt_feedback.get("blockReason"):
        return (
            "REFUSED",
            "blocked",
            None,
            ParseDiagnostic(
                stage="transport_envelope",
                path="$.promptFeedback.blockReason",
                reason="blocked",
                detail=f"blockReason={prompt_feedback.get('blockReason')!r}",
            ),
        )
    if not isinstance(candidates, list) or len(candidates) != 1 or not isinstance(candidates[0], Mapping):
        return (
            "INVALID",
            "schema",
            None,
            ParseDiagnostic(
                stage="transport_envelope",
                path="$.candidates",
                reason="invalid_candidates",
            ),
        )

    choice = candidates[0]
    finish_reason = choice.get("finishReason")
    if finish_reason == "MAX_TOKENS":
        return (
            "INVALID",
            "truncated",
            None,
            ParseDiagnostic(
                stage="transport_envelope",
                path="$.candidates[0].finishReason",
                reason="truncated",
                detail="finishReason=MAX_TOKENS",
            ),
        )
    if finish_reason != "STOP":
        return (
            "REFUSED",
            "refused",
            None,
            ParseDiagnostic(
                stage="transport_envelope",
                path="$.candidates[0].finishReason",
                reason="refused",
                detail=f"finishReason={finish_reason!r}",
            ),
        )

    content = choice.get("content")
    if not isinstance(content, Mapping) or content.get("role") != "model":
        return (
            "INVALID",
            "unsupported_output",
            None,
            ParseDiagnostic(
                stage="transport_envelope",
                path="$.candidates[0].content",
                reason="unsupported_output",
            ),
        )
    parts = content.get("parts")
    if not isinstance(parts, list) or len(parts) != 1 or not isinstance(parts[0], Mapping):
        return (
            "INVALID",
            "unsupported_output",
            None,
            ParseDiagnostic(
                stage="transport_envelope",
                path="$.candidates[0].content.parts",
                reason="unsupported_output",
            ),
        )

    part = parts[0]
    extra_part_keys = sorted(set(part.keys()) - {"text", "thought", "thoughtSignature"})
    if extra_part_keys:
        return (
            "INVALID",
            "unsupported_output",
            None,
            ParseDiagnostic(
                stage="transport_envelope",
                path="$.candidates[0].content.parts[0]",
                reason="unsupported_output",
                extra_keys=extra_part_keys,
            ),
        )
    if part.get("thought") or not isinstance(part.get("text"), str):
        return (
            "INVALID",
            "unsupported_output",
            None,
            ParseDiagnostic(
                stage="transport_envelope",
                path="$.candidates[0].content.parts[0]",
                reason="unsupported_output",
            ),
        )
    return "OK", "", part["text"], None


def _extract_single_model_text(envelope: Mapping[str, Any]) -> tuple[str, str, str | None]:
    """Validate Gemini candidate envelope and return ``(outcome, reason, text)``."""
    outcome, reason, text, _ = _extract_single_model_text_with_diagnostics(envelope)
    return outcome, reason, text


def _decode_model_json(text: str) -> tuple[Any | None, ParseDiagnostic | None]:
    try:
        return strict_json_loads(text), None
    except ValueError as exc:
        message = str(exc)
        if "Duplicate JSON key" in message:
            diag_reason = "duplicate_json_key"
        elif "Unsupported JSON constant" in message:
            diag_reason = "unsupported_json_constant"
        elif isinstance(exc, json.JSONDecodeError) and (
            exc.pos >= max(0, len(text) - 1) or "Unterminated" in exc.msg
        ):
            diag_reason = "truncated_json"
        else:
            diag_reason = "malformed_json"
        return None, ParseDiagnostic(
            stage="json_decode",
            path="$",
            reason=diag_reason,
            detail=message[:240],
        )


def _parse_object_ids(raw_object_ids: Any, *, path: str = "$.object_ids") -> dict[str, str]:
    """Convert wire ``[{key, value}]`` (or strict ``dict[str, str]``) into ``dict[str, str]``."""
    if isinstance(raw_object_ids, dict):
        result: dict[str, str] = {}
        for key, value in raw_object_ids.items():
            if not isinstance(key, str) or not isinstance(value, str) or not key:
                raise _EnvelopeSchemaFailure(
                    ParseDiagnostic(
                        stage="schema_type",
                        path=path,
                        reason="invalid_object_ids_entry",
                        detail="object_ids keys and values must be strings",
                    )
                )
            result[key] = value
        return result
    if not isinstance(raw_object_ids, list):
        raise _EnvelopeSchemaFailure(
            ParseDiagnostic(
                stage="schema_type",
                path=path,
                reason="invalid_type",
                detail="object_ids must be a list of {key, value} pairs",
            )
        )
    result = {}
    for idx, entry in enumerate(raw_object_ids):
        entry_path = f"{path}[{idx}]"
        if not isinstance(entry, dict):
            raise _EnvelopeSchemaFailure(
                ParseDiagnostic(
                    stage="schema_type",
                    path=entry_path,
                    reason="invalid_type",
                    detail="Each object_ids item must be an object",
                )
            )
        key_diag = _check_exact_keys(entry, frozenset({"key", "value"}), entry_path)
        if key_diag is not None:
            raise _EnvelopeSchemaFailure(key_diag)
        key, value = entry["key"], entry["value"]
        if not isinstance(key, str) or not isinstance(value, str) or not key:
            raise _EnvelopeSchemaFailure(
                ParseDiagnostic(
                    stage="schema_type",
                    path=entry_path,
                    reason="invalid_object_ids_entry",
                    detail="object_ids key and value must be strings",
                )
            )
        if key in result:
            raise _EnvelopeSchemaFailure(
                ParseDiagnostic(
                    stage="schema_integrity",
                    path=f"{entry_path}.key",
                    reason="duplicate_object_id_key",
                    detail=f"Duplicate object_ids key: {key!r}",
                )
            )
        result[key] = value
    return result


def _apply_list_bound(
    items: list[Any],
    limit: int,
    *,
    path: str,
    range_prefix: str,
    diagnostics: list[ParseDiagnostic],
    omitted_ranges: list[str],
    scope: str | None = None,
    index: int | None = None,
) -> tuple[list[Any], list[Any]]:
    """Enforce a local list bound explicitly without ever silently dropping overflow items."""
    actual = len(items)
    if actual <= limit:
        return list(items), []
    omitted_range = f"{range_prefix}[{limit}:{actual}]"
    omitted_ranges.append(omitted_range)
    diagnostics.append(
        ParseDiagnostic(
            stage="local_bounds",
            path=path,
            scope=scope,
            index=index,
            reason="bound_exceeded",
            limit=limit,
            actual_count=actual,
            omitted_range=omitted_range,
            detail=f"Count {actual} exceeds local contract bound {limit}; omitted {omitted_range}",
        )
    )
    return list(items[:limit]), list(items[limit:])


def _resolve_quote_list(
    raw_quotes: Any,
    context: InvestigationContext,
    *,
    scope: str,
    base_path: str,
    diagnostics: list[ParseDiagnostic],
) -> list[SpanRef]:
    if not isinstance(raw_quotes, list):
        raise _EnvelopeSchemaFailure(
            ParseDiagnostic(
                stage="schema_type",
                path=base_path,
                scope=scope,
                reason="invalid_type",
                detail="evidence must be a list of quote items",
            )
        )
    texts = context.texts()
    resolved: list[SpanRef] = []
    seen_spans: set[tuple[str, int, int]] = set()
    for q_idx, item in enumerate(raw_quotes):
        item_path = f"{base_path}[{q_idx}]"
        if not isinstance(item, dict):
            raise _EnvelopeSchemaFailure(
                ParseDiagnostic(
                    stage="schema_type",
                    path=item_path,
                    scope=scope,
                    reason="invalid_type",
                    detail="evidence item must be an object",
                )
            )
        keys = set(item.keys())
        missing = sorted(_REQUIRED_QUOTE_KEYS - keys)
        extra = sorted(keys - _QUOTE_KEYS)
        if missing or extra:
            raise _EnvelopeSchemaFailure(
                ParseDiagnostic(
                    stage="schema_keys",
                    path=item_path,
                    scope=scope,
                    reason=(
                        "key_mismatch"
                        if (missing and extra)
                        else ("unexpected_keys" if extra else "missing_keys")
                    ),
                    extra_keys=extra,
                    missing_keys=missing,
                )
            )
        ref = item["ref"]
        quote = item["quote"]
        role_hint = item.get("role_hint", "")
        if not isinstance(ref, str) or not isinstance(quote, str) or not isinstance(role_hint, str):
            raise _EnvelopeSchemaFailure(
                ParseDiagnostic(
                    stage="schema_type",
                    path=item_path,
                    scope=scope,
                    reason="invalid_type",
                    detail="evidence ref, quote, and role_hint must be strings",
                )
            )
        if not quote.strip():
            diagnostics.append(
                ParseDiagnostic(
                    stage="quote_grounding",
                    path=f"{item_path}.quote",
                    scope=scope,
                    ref=ref,
                    quote=quote,
                    reason="empty_quote",
                )
            )
            continue
        text = texts.get(ref)
        if text is None:
            diagnostics.append(
                ParseDiagnostic(
                    stage="quote_grounding",
                    path=f"{item_path}.ref",
                    scope=scope,
                    ref=ref,
                    quote=quote,
                    reason="unknown_ref",
                )
            )
            continue
        bounds = locate_unique_quote(text, quote)
        if bounds is None:
            diagnostics.append(
                ParseDiagnostic(
                    stage="quote_grounding",
                    path=f"{item_path}.quote",
                    scope=scope,
                    ref=ref,
                    quote=quote,
                    reason=diagnose_quote_lookup(text, quote),
                )
            )
            continue
        start, end = bounds
        span_key = (ref, start, end)
        if span_key in seen_spans:
            diagnostics.append(
                ParseDiagnostic(
                    stage="quote_grounding",
                    path=item_path,
                    scope=scope,
                    ref=ref,
                    quote=quote,
                    reason="duplicate_evidence_ref",
                    detail=f"Duplicate span {ref}[{start}:{end}]",
                )
            )
            continue
        seen_spans.add(span_key)
        try:
            resolved.append(SpanRef(ref=ref, start=start, end=end, role_hint=role_hint))
        except ValidationError as exc:
            diagnostics.append(
                ParseDiagnostic(
                    stage="contract_validation",
                    path=item_path,
                    scope=scope,
                    ref=ref,
                    quote=quote,
                    reason="span_dropped_validation",
                    detail=_summarize_validation_error(exc),
                )
            )
            continue
    return resolved


def diagnose_extraction_envelope(
    envelope: dict[str, Any],
    context: InvestigationContext,
) -> EnvelopeParseReport:
    """Validate a Gemini extraction envelope with exact locatable stage/path diagnostics.

    Never silently slices overflow lists (events, links, fields, notes, evidence
    spans, alternatives, or missing_keys). Legal exact bounds return ``OK``; any
    overflow is downgraded to ``PARTIAL`` with ``reason="bound_exceeded"`` and an
    explicit ``omitted_range``. When any event is dropped or omitted, surviving
    links and alternatives are re-verified so no reference dangles.
    """
    outcome, reason, text, transport_diag = _extract_single_model_text_with_diagnostics(envelope)
    if outcome != "OK" or text is None:
        return EnvelopeParseReport(
            operation="extract",
            outcome=outcome,  # type: ignore[arg-type]
            reason=reason,
            proposal=None,
            diagnostics=[transport_diag] if transport_diag is not None else [],
        )

    payload, decode_diag = _decode_model_json(text)
    if decode_diag is not None:
        return EnvelopeParseReport(
            operation="extract",
            outcome="INVALID",
            reason="schema",
            proposal=None,
            diagnostics=[decode_diag],
        )

    if not isinstance(payload, dict):
        return EnvelopeParseReport(
            operation="extract",
            outcome="INVALID",
            reason="schema",
            proposal=None,
            diagnostics=[ParseDiagnostic(stage="schema_type", path="$", reason="expected_object")],
        )

    top_key_diag = _check_exact_keys(payload, _EXTRACTION_TOP_KEYS, "$")
    if top_key_diag is not None:
        return EnvelopeParseReport(
            operation="extract",
            outcome="INVALID",
            reason="schema",
            proposal=None,
            diagnostics=[top_key_diag],
        )

    raw_events = payload["events"]
    raw_links = payload["links"]
    raw_notes = payload["notes"]
    for list_name, raw_list in (("events", raw_events), ("links", raw_links), ("notes", raw_notes)):
        if not isinstance(raw_list, list):
            return EnvelopeParseReport(
                operation="extract",
                outcome="INVALID",
                reason="schema",
                proposal=None,
                diagnostics=[
                    ParseDiagnostic(stage="schema_type", path=f"$.{list_name}", reason="invalid_type")
                ],
            )
    for n_idx, note in enumerate(raw_notes):
        if not isinstance(note, str):
            return EnvelopeParseReport(
                operation="extract",
                outcome="INVALID",
                reason="schema",
                proposal=None,
                diagnostics=[
                    ParseDiagnostic(stage="schema_type", path=f"$.notes[{n_idx}]", reason="invalid_type")
                ],
            )

    if not raw_events and not raw_links:
        return EnvelopeParseReport(
            operation="extract",
            outcome="INVALID",
            reason="empty",
            proposal=None,
            diagnostics=[ParseDiagnostic(stage="schema_integrity", path="$", reason="empty_bundle")],
        )

    diagnostics: list[ParseDiagnostic] = []
    omitted_ranges: list[str] = []
    events: list[ProposedEvent] = []
    seen_event_ids: set[str] = set()
    dropped_event_ids: set[str] = set()

    max_events = EXTRACTION_LOCAL_BOUNDS["events"]
    max_links = EXTRACTION_LOCAL_BOUNDS["links"]
    max_notes = EXTRACTION_LOCAL_BOUNDS["notes"]
    max_fields = EXTRACTION_LOCAL_BOUNDS["event_fields"]
    max_event_spans = EXTRACTION_LOCAL_BOUNDS["evidence_spans"]
    max_field_spans = EXTRACTION_LOCAL_BOUNDS["field_evidence_spans"]
    max_link_spans = EXTRACTION_LOCAL_BOUNDS["link_evidence_spans"]
    max_link_alts = EXTRACTION_LOCAL_BOUNDS["link_alternatives"]
    max_link_missing = EXTRACTION_LOCAL_BOUNDS["link_missing_keys"]

    try:
        for index, raw_event in enumerate(raw_events):
            ev_path = f"$.events[{index}]"
            if not isinstance(raw_event, dict):
                raise _EnvelopeSchemaFailure(
                    ParseDiagnostic(stage="schema_type", path=ev_path, reason="expected_object")
                )
            ev_key_diag = _check_exact_keys(raw_event, _EXTRACTION_EVENT_KEYS, ev_path)
            if ev_key_diag is not None:
                raise _EnvelopeSchemaFailure(ev_key_diag)

            event_id = raw_event["event_id"]
            if not isinstance(event_id, str) or not event_id:
                raise _EnvelopeSchemaFailure(
                    ParseDiagnostic(
                        stage="schema_type",
                        path=f"{ev_path}.event_id",
                        reason="invalid_event_id",
                    )
                )
            if event_id in seen_event_ids:
                raise _EnvelopeSchemaFailure(
                    ParseDiagnostic(
                        stage="schema_integrity",
                        path=f"{ev_path}.event_id",
                        scope=f"event:{event_id}",
                        index=index,
                        reason="duplicate_event_id",
                        detail=f"Duplicate event_id {event_id!r}",
                    )
                )
            seen_event_ids.add(event_id)

            object_ids = _parse_object_ids(raw_event["object_ids"], path=f"{ev_path}.object_ids")

            raw_fields = raw_event["fields"]
            if not isinstance(raw_fields, list):
                raise _EnvelopeSchemaFailure(
                    ParseDiagnostic(stage="schema_type", path=f"{ev_path}.fields", reason="invalid_type")
                )
            parsed_fields: list[FieldObservation] = []
            for f_index, raw_field in enumerate(raw_fields):
                fld_path = f"{ev_path}.fields[{f_index}]"
                if not isinstance(raw_field, dict):
                    raise _EnvelopeSchemaFailure(
                        ParseDiagnostic(stage="schema_type", path=fld_path, reason="expected_object")
                    )
                fld_key_diag = _check_exact_keys(raw_field, _EXTRACTION_FIELD_KEYS, fld_path)
                if fld_key_diag is not None:
                    raise _EnvelopeSchemaFailure(fld_key_diag)

                field_scope = f"event:{event_id}:field:{raw_field.get('name', f_index)}"
                field_quotes = raw_field["evidence"]
                field_spans = _resolve_quote_list(
                    field_quotes,
                    context,
                    scope=field_scope,
                    base_path=f"{fld_path}.evidence",
                    diagnostics=diagnostics,
                )
                if field_quotes and not field_spans:
                    # Drop ungrounded field whose own citations failed or were ambiguous.
                    continue

                kept_field_spans, _ = _apply_list_bound(
                    field_spans,
                    max_field_spans,
                    path=f"{fld_path}.evidence",
                    range_prefix=f"events[{index}].fields[{f_index}].evidence",
                    scope=field_scope,
                    index=f_index,
                    diagnostics=diagnostics,
                    omitted_ranges=omitted_ranges,
                )
                try:
                    parsed_fields.append(
                        FieldObservation(
                            name=raw_field["name"],
                            value=raw_field["value"],
                            unit=raw_field["unit"],
                            role=raw_field["role"],
                            source_role=raw_field["source_role"],
                            evidence=kept_field_spans,
                        )
                    )
                except ValidationError as exc:
                    diagnostics.append(
                        ParseDiagnostic(
                            stage="contract_validation",
                            path=_pydantic_error_path(fld_path, exc),
                            scope=field_scope,
                            index=f_index,
                            reason="field_dropped_validation",
                            detail=_summarize_validation_error(exc),
                        )
                    )
                    continue

            kept_fields, _ = _apply_list_bound(
                parsed_fields,
                max_fields,
                path=f"{ev_path}.fields",
                range_prefix=f"events[{index}].fields",
                scope=f"event:{event_id}",
                index=index,
                diagnostics=diagnostics,
                omitted_ranges=omitted_ranges,
            )

            event_quotes = raw_event["evidence"]
            if not isinstance(event_quotes, list) or not event_quotes:
                raise _EnvelopeSchemaFailure(
                    ParseDiagnostic(
                        stage="schema_type" if not isinstance(event_quotes, list) else "local_bounds",
                        path=f"{ev_path}.evidence",
                        scope=f"event:{event_id}",
                        reason="invalid_type" if not isinstance(event_quotes, list) else "empty_evidence_list",
                    )
                )
            event_spans = _resolve_quote_list(
                event_quotes,
                context,
                scope=f"event:{event_id}",
                base_path=f"{ev_path}.evidence",
                diagnostics=diagnostics,
            )
            if not event_spans:
                dropped_event_ids.add(event_id)
                diagnostics.append(
                    ParseDiagnostic(
                        stage="quote_grounding",
                        path=ev_path,
                        scope=f"event:{event_id}",
                        index=index,
                        reason="event_dropped_unresolved_evidence",
                    )
                )
                continue

            kept_event_spans, _ = _apply_list_bound(
                event_spans,
                max_event_spans,
                path=f"{ev_path}.evidence",
                range_prefix=f"events[{index}].evidence",
                scope=f"event:{event_id}",
                index=index,
                diagnostics=diagnostics,
                omitted_ranges=omitted_ranges,
            )

            try:
                events.append(
                    ProposedEvent(
                        event_id=event_id,
                        kind=raw_event["kind"],
                        object_ids=object_ids,
                        fields=kept_fields,
                        event_time=raw_event["event_time"],
                        observed_at=raw_event["observed_at"],
                        business_date=raw_event["business_date"],
                        expiry_date=raw_event["expiry_date"],
                        revision=raw_event["revision"],
                        check_number=raw_event["check_number"],
                        evidence=kept_event_spans,
                    )
                )
            except ValidationError as exc:
                dropped_event_ids.add(event_id)
                diagnostics.append(
                    ParseDiagnostic(
                        stage="contract_validation",
                        path=_pydantic_error_path(ev_path, exc),
                        scope=f"event:{event_id}",
                        index=index,
                        reason="event_dropped_validation",
                        detail=_summarize_validation_error(exc),
                    )
                )
                continue

        kept_events, omitted_events = _apply_list_bound(
            events,
            max_events,
            path="$.events",
            range_prefix="events",
            diagnostics=diagnostics,
            omitted_ranges=omitted_ranges,
        )
        for omitted_ev in omitted_events:
            dropped_event_ids.add(omitted_ev.event_id)

        seen_link_ids: set[str] = set()
        candidate_links: list[tuple[int, ProposedLink]] = []
        for index, raw_link in enumerate(raw_links):
            lk_path = f"$.links[{index}]"
            if not isinstance(raw_link, dict):
                raise _EnvelopeSchemaFailure(
                    ParseDiagnostic(stage="schema_type", path=lk_path, reason="expected_object")
                )
            lk_key_diag = _check_exact_keys(raw_link, _EXTRACTION_LINK_KEYS, lk_path)
            if lk_key_diag is not None:
                raise _EnvelopeSchemaFailure(lk_key_diag)

            link_id = raw_link["link_id"]
            if not isinstance(link_id, str) or not link_id:
                raise _EnvelopeSchemaFailure(
                    ParseDiagnostic(stage="schema_type", path=f"{lk_path}.link_id", reason="invalid_link_id")
                )
            if link_id in seen_link_ids:
                raise _EnvelopeSchemaFailure(
                    ParseDiagnostic(
                        stage="schema_integrity",
                        path=f"{lk_path}.link_id",
                        scope=f"link:{link_id}",
                        index=index,
                        reason="duplicate_link_id",
                        detail=f"Duplicate link_id {link_id!r}",
                    )
                )
            seen_link_ids.add(link_id)

            raw_alts = raw_link["alternatives"]
            raw_missing = raw_link["missing_keys"]
            for field_name, items_val in (("alternatives", raw_alts), ("missing_keys", raw_missing)):
                if not isinstance(items_val, list) or not all(isinstance(v, str) for v in items_val):
                    raise _EnvelopeSchemaFailure(
                        ParseDiagnostic(
                            stage="schema_type",
                            path=f"{lk_path}.{field_name}",
                            scope=f"link:{link_id}",
                            reason="invalid_type",
                        )
                    )

            link_quotes = raw_link["evidence"]
            if not isinstance(link_quotes, list) or not link_quotes:
                raise _EnvelopeSchemaFailure(
                    ParseDiagnostic(
                        stage="schema_type" if not isinstance(link_quotes, list) else "local_bounds",
                        path=f"{lk_path}.evidence",
                        scope=f"link:{link_id}",
                        reason="invalid_type" if not isinstance(link_quotes, list) else "empty_evidence_list",
                    )
                )
            link_spans = _resolve_quote_list(
                link_quotes,
                context,
                scope=f"link:{link_id}",
                base_path=f"{lk_path}.evidence",
                diagnostics=diagnostics,
            )
            if not link_spans:
                diagnostics.append(
                    ParseDiagnostic(
                        stage="quote_grounding",
                        path=lk_path,
                        scope=f"link:{link_id}",
                        index=index,
                        reason="link_dropped_unresolved_evidence",
                    )
                )
                continue

            kept_link_spans, _ = _apply_list_bound(
                link_spans,
                max_link_spans,
                path=f"{lk_path}.evidence",
                range_prefix=f"links[{index}].evidence",
                scope=f"link:{link_id}",
                index=index,
                diagnostics=diagnostics,
                omitted_ranges=omitted_ranges,
            )
            kept_alts, _ = _apply_list_bound(
                raw_alts,
                max_link_alts,
                path=f"{lk_path}.alternatives",
                range_prefix=f"links[{index}].alternatives",
                scope=f"link:{link_id}",
                index=index,
                diagnostics=diagnostics,
                omitted_ranges=omitted_ranges,
            )
            kept_missing, _ = _apply_list_bound(
                raw_missing,
                max_link_missing,
                path=f"{lk_path}.missing_keys",
                range_prefix=f"links[{index}].missing_keys",
                scope=f"link:{link_id}",
                index=index,
                diagnostics=diagnostics,
                omitted_ranges=omitted_ranges,
            )

            try:
                candidate_links.append(
                    (
                        index,
                        ProposedLink(
                            link_id=link_id,
                            from_event=raw_link["from_event"],
                            to_event=raw_link["to_event"],
                            relation=raw_link["relation"],
                            evidence=kept_link_spans,
                            alternatives=kept_alts,
                            missing_keys=kept_missing,
                        ),
                    )
                )
            except ValidationError as exc:
                diagnostics.append(
                    ParseDiagnostic(
                        stage="contract_validation",
                        path=_pydantic_error_path(lk_path, exc),
                        scope=f"link:{link_id}",
                        index=index,
                        reason="link_dropped_validation",
                        detail=_summarize_validation_error(exc),
                    )
                )
                continue

        # Re-verify every surviving link and its alternatives against dropped/omitted event IDs
        # so partial subsets NEVER contain dangling event references.
        verified_links: list[ProposedLink] = []
        for orig_index, link in candidate_links:
            dangling_endpoints = sorted(
                {eid for eid in (link.from_event, link.to_event) if eid in dropped_event_ids}
            )
            if dangling_endpoints:
                diagnostics.append(
                    ParseDiagnostic(
                        stage="reference_integrity",
                        path=f"$.links[{orig_index}]",
                        scope=f"link:{link.link_id}",
                        index=orig_index,
                        reason="dangling_event_reference",
                        missing_event_ids=dangling_endpoints,
                        detail=(
                            f"Pruned link {link.link_id!r} referencing dropped/omitted "
                            f"event_id(s): {dangling_endpoints}"
                        ),
                    )
                )
                continue
            dangling_alts = sorted({alt for alt in link.alternatives if alt in dropped_event_ids})
            if dangling_alts:
                diagnostics.append(
                    ParseDiagnostic(
                        stage="reference_integrity",
                        path=f"$.links[{orig_index}].alternatives",
                        scope=f"link:{link.link_id}",
                        index=orig_index,
                        reason="dangling_event_reference",
                        missing_event_ids=dangling_alts,
                        detail=(
                            f"Pruned dropped/omitted event_id(s) {dangling_alts} from "
                            f"link {link.link_id!r} alternatives"
                        ),
                    )
                )
                link = link.model_copy(
                    update={"alternatives": [alt for alt in link.alternatives if alt not in dropped_event_ids]}
                )
            verified_links.append(link)

        kept_links, _ = _apply_list_bound(
            verified_links,
            max_links,
            path="$.links",
            range_prefix="links",
            diagnostics=diagnostics,
            omitted_ranges=omitted_ranges,
        )
        kept_notes, _ = _apply_list_bound(
            raw_notes,
            max_notes,
            path="$.notes",
            range_prefix="notes",
            diagnostics=diagnostics,
            omitted_ranges=omitted_ranges,
        )

        bundle: ProposalBundle | None = (
            ProposalBundle(events=kept_events, links=kept_links, notes=kept_notes)
            if (kept_events or kept_links)
            else None
        )
    except _EnvelopeSchemaFailure as failure:
        return EnvelopeParseReport(
            operation="extract",
            outcome="INVALID",
            reason="schema",
            proposal=None,
            diagnostics=[failure.diagnostic],
        )
    except ValidationError as exc:
        return EnvelopeParseReport(
            operation="extract",
            outcome="INVALID",
            reason="schema",
            proposal=None,
            diagnostics=[
                ParseDiagnostic(
                    stage="contract_validation",
                    path=_pydantic_error_path("$", exc),
                    reason="validation_failed",
                    detail=_summarize_validation_error(exc),
                )
            ],
        )
    except (ValueError, TypeError, KeyError) as exc:
        return EnvelopeParseReport(
            operation="extract",
            outcome="INVALID",
            reason="schema",
            proposal=None,
            diagnostics=[
                ParseDiagnostic(
                    stage="schema_type",
                    path="$",
                    reason="schema_error",
                    detail=str(exc)[:240],
                )
            ],
        )

    if diagnostics:
        has_bound_overflow = any(d.reason == "bound_exceeded" for d in diagnostics)
        partial_reason = "bound_exceeded" if has_bound_overflow else "invalid_reference"
        return EnvelopeParseReport(
            operation="extract",
            outcome="PARTIAL",
            reason=partial_reason,
            proposal=bundle,
            diagnostics=diagnostics,
            omitted_ranges=omitted_ranges,
        )
    return EnvelopeParseReport(
        operation="extract",
        outcome="OK",
        reason="",
        proposal=bundle,
        diagnostics=[],
        omitted_ranges=[],
    )


def parse_extraction_envelope(
    envelope: dict[str, Any],
    context: InvestigationContext,
) -> tuple[str, str, ProposalBundle | None, list[dict[str, Any]]]:
    """Validate a Gemini extraction envelope and resolve unique quotes to ``SpanRef``.

    Returns ``(outcome, reason, bundle, raw_unresolved)`` preserving the stable
    4-tuple contract while populating locatable ``stage``/``path`` diagnostics in
    ``raw_unresolved`` for partial, bound-exceeded, and invalid envelopes.
    """
    report = diagnose_extraction_envelope(envelope, context)
    proposal = report.proposal if isinstance(report.proposal, ProposalBundle) else None
    return (
        report.outcome,
        report.reason,
        proposal,
        [diag.to_unresolved_entry() for diag in report.diagnostics],
    )


def diagnose_explanation_envelope(envelope: dict[str, Any]) -> EnvelopeParseReport:
    """Validate a Gemini explanation envelope with exact locatable stage/path diagnostics."""
    outcome, reason, text, transport_diag = _extract_single_model_text_with_diagnostics(envelope)
    if outcome != "OK" or text is None:
        return EnvelopeParseReport(
            operation="explain",
            outcome=outcome,  # type: ignore[arg-type]
            reason=reason,
            proposal=None,
            diagnostics=[transport_diag] if transport_diag is not None else [],
        )

    payload, decode_diag = _decode_model_json(text)
    if decode_diag is not None:
        return EnvelopeParseReport(
            operation="explain",
            outcome="INVALID",
            reason="schema",
            proposal=None,
            diagnostics=[decode_diag],
        )

    if not isinstance(payload, dict):
        return EnvelopeParseReport(
            operation="explain",
            outcome="INVALID",
            reason="schema",
            proposal=None,
            diagnostics=[ParseDiagnostic(stage="schema_type", path="$", reason="expected_object")],
        )

    top_key_diag = _check_exact_keys(payload, _EXPLANATION_TOP_KEYS, "$")
    if top_key_diag is not None:
        return EnvelopeParseReport(
            operation="explain",
            outcome="INVALID",
            reason="schema",
            proposal=None,
            diagnostics=[top_key_diag],
        )

    raw_hypotheses = payload["hypotheses"]
    if not isinstance(raw_hypotheses, list):
        return EnvelopeParseReport(
            operation="explain",
            outcome="INVALID",
            reason="schema",
            proposal=None,
            diagnostics=[ParseDiagnostic(stage="schema_type", path="$.hypotheses", reason="invalid_type")],
        )

    max_hypotheses = EXPLANATION_LOCAL_BOUNDS["hypotheses"]
    max_sup_ids = EXPLANATION_LOCAL_BOUNDS["supporting_fact_ids_max"]
    max_con_ids = EXPLANATION_LOCAL_BOUNDS["contrary_fact_ids_max"]

    if len(raw_hypotheses) > max_hypotheses:
        omitted = f"hypotheses[{max_hypotheses}:{len(raw_hypotheses)}]"
        return EnvelopeParseReport(
            operation="explain",
            outcome="INVALID",
            reason="bound_exceeded",
            proposal=None,
            diagnostics=[
                ParseDiagnostic(
                    stage="local_bounds",
                    path="$.hypotheses",
                    reason="bound_exceeded",
                    limit=max_hypotheses,
                    actual_count=len(raw_hypotheses),
                    omitted_range=omitted,
                    detail=f"Hypothesis count {len(raw_hypotheses)} exceeds local bound {max_hypotheses}",
                )
            ],
            omitted_ranges=[omitted],
        )

    hypotheses: list[HypothesisItem] = []
    seen_hyp_ids: set[str] = set()
    for h_idx, raw_hyp in enumerate(raw_hypotheses):
        h_path = f"$.hypotheses[{h_idx}]"
        if not isinstance(raw_hyp, dict):
            return EnvelopeParseReport(
                operation="explain",
                outcome="INVALID",
                reason="schema",
                proposal=None,
                diagnostics=[ParseDiagnostic(stage="schema_type", path=h_path, reason="expected_object")],
            )
        hyp_key_diag = _check_exact_keys(raw_hyp, _HYPOTHESIS_KEYS, h_path)
        if hyp_key_diag is not None:
            return EnvelopeParseReport(
                operation="explain",
                outcome="INVALID",
                reason="schema",
                proposal=None,
                diagnostics=[hyp_key_diag],
            )
        hyp_id = raw_hyp["hypothesis_id"]
        if isinstance(hyp_id, str) and hyp_id:
            if hyp_id in seen_hyp_ids:
                return EnvelopeParseReport(
                    operation="explain",
                    outcome="INVALID",
                    reason="schema",
                    proposal=None,
                    diagnostics=[
                        ParseDiagnostic(
                            stage="schema_integrity",
                            path=f"{h_path}.hypothesis_id",
                            index=h_idx,
                            reason="duplicate_hypothesis_id",
                            detail=f"Duplicate hypothesis_id {hyp_id!r}",
                        )
                    ],
                )
            seen_hyp_ids.add(hyp_id)

        for ids_field, ids_limit in (
            ("supporting_fact_ids", max_sup_ids),
            ("contrary_fact_ids", max_con_ids),
        ):
            raw_ids = raw_hyp[ids_field]
            if isinstance(raw_ids, list) and len(raw_ids) > ids_limit:
                omitted = f"hypotheses[{h_idx}].{ids_field}[{ids_limit}:{len(raw_ids)}]"
                return EnvelopeParseReport(
                    operation="explain",
                    outcome="INVALID",
                    reason="bound_exceeded",
                    proposal=None,
                    diagnostics=[
                        ParseDiagnostic(
                            stage="local_bounds",
                            path=f"{h_path}.{ids_field}",
                            index=h_idx,
                            reason="bound_exceeded",
                            limit=ids_limit,
                            actual_count=len(raw_ids),
                            omitted_range=omitted,
                        )
                    ],
                    omitted_ranges=[omitted],
                )

        try:
            hypotheses.append(
                HypothesisItem(
                    hypothesis_id=raw_hyp["hypothesis_id"],
                    summary=raw_hyp["summary"],
                    supporting_fact_ids=raw_hyp["supporting_fact_ids"],
                    contrary_fact_ids=raw_hyp["contrary_fact_ids"],
                    unresolved_assumption=raw_hyp["unresolved_assumption"],
                    discriminating_check=raw_hyp["discriminating_check"],
                )
            )
        except ValidationError as exc:
            return EnvelopeParseReport(
                operation="explain",
                outcome="INVALID",
                reason="schema",
                proposal=None,
                diagnostics=[
                    ParseDiagnostic(
                        stage="contract_validation",
                        path=_pydantic_error_path(h_path, exc),
                        index=h_idx,
                        reason="validation_failed",
                        detail=_summarize_validation_error(exc),
                    )
                ],
            )

    try:
        proposal = ExplanationProposal(
            summary=payload["summary"],
            first_discrepancy_note=payload["first_discrepancy_note"],
            hypotheses=hypotheses,
            next_check=payload["next_check"],
        )
    except ValidationError as exc:
        return EnvelopeParseReport(
            operation="explain",
            outcome="INVALID",
            reason="schema",
            proposal=None,
            diagnostics=[
                ParseDiagnostic(
                    stage="contract_validation",
                    path=_pydantic_error_path("$", exc),
                    reason="validation_failed",
                    detail=_summarize_validation_error(exc),
                )
            ],
        )

    return EnvelopeParseReport(
        operation="explain",
        outcome="OK",
        reason="",
        proposal=proposal,
        diagnostics=[],
        omitted_ranges=[],
    )


def parse_explanation_envelope(
    envelope: dict[str, Any],
) -> tuple[str, str, ExplanationProposal | None]:
    """Validate a Gemini explanation envelope into an :class:`ExplanationProposal`."""
    report = diagnose_explanation_envelope(envelope)
    proposal = report.proposal if isinstance(report.proposal, ExplanationProposal) else None
    return report.outcome, report.reason, proposal


class PinnedGeminiTransport(httpx.BaseTransport):
    """Final wire guard enforcing pinned URL, headers, body, and single send."""

    def __init__(
        self,
        wire: httpx.BaseTransport,
        *,
        model: str,
        api_key: str,
        expected_body: dict[str, Any],
        before_send: Callable[[], None],
        allowed_model_versions: set[str] | None = None,
    ) -> None:
        self.wire = wire
        self.model = model
        self.api_key = api_key
        self.expected_body = expected_body
        self.before_send = before_send
        self.allowed_model_versions = allowed_model_versions

        self.entered = False
        self.sent = False
        self.identity_conflict = False
        self.observed_model_version: str | None = None
        self.status_code: int | None = None
        self.retry_after: int | None = None
        self.error_class: str | None = None
        self.raw_bytes: bytes | None = None
        self.raw_sha256: str | None = None
        self.envelope: dict[str, Any] | None = None

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        _enforce_offline_guard("PinnedGeminiTransport.handle_request")
        endpoint = f"{ORIGIN}/{API_VERSION}/models/{self.model}:generateContent"
        try:
            body_matches = (
                canonical_bytes(strict_json_loads(request.content))
                == canonical_bytes(self.expected_body)
            )
        except (UnicodeDecodeError, ValueError):
            body_matches = False

        if (
            self.entered
            or request.method != "POST"
            or str(request.url) != endpoint
            or request.headers.get("host") != request.url.netloc.decode("ascii")
            or request.headers.get_list("x-goog-api-key") != [self.api_key]
            or not body_matches
        ):
            raise ValueError("Request outside pinned Gemini profile")

        self.entered = True
        self.before_send()
        self.sent = True

        if isinstance(self.wire, httpx.MockTransport):
            _record_dispatch_stat("mock_transport_calls")
        else:
            _record_dispatch_stat("live_network_calls")

        reply = self.wire.handle_request(request)
        reply.request = request
        self.status_code = reply.status_code
        self.retry_after = _parse_retry_after(reply.headers.get("retry-after"))

        raw = reply.read()
        self.raw_bytes = raw
        self.raw_sha256 = sha256(raw).hexdigest()

        if reply.status_code != 200:
            self.error_class = _classify_http_error(raw)
            return reply

        conflict, observed_model = detect_identity_conflict(
            raw,
            self.model,
            allowed_model_versions=self.allowed_model_versions,
        )
        self.identity_conflict = conflict
        self.observed_model_version = observed_model
        if conflict:
            raise ValueError("Model identity mismatch")
        if observed_model is not None:
            try:
                self.envelope = strict_json_loads(raw)
            except (UnicodeDecodeError, ValueError):
                self.envelope = None
        return reply

    def close(self) -> None:
        self.wire.close()


def call_gemini_sdk(
    client: httpx.Client,
    *,
    model: str,
    body: dict[str, Any],
    api_key: str,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
) -> None:
    """Execute one non-retrying SDK request with tools and continuation disabled."""
    _enforce_offline_guard("call_gemini_sdk")
    from google import genai
    from google.genai import types

    if genai.__version__ != EXPECTED_SDK_VERSION:
        raise ValueError(f"SDK version mismatch: expected {EXPECTED_SDK_VERSION}")

    gen_cfg = body["generationConfig"]
    thinking_payload = gen_cfg.get("thinkingConfig")
    thinking_config = (
        types.ThinkingConfig(**thinking_payload) if isinstance(thinking_payload, dict) else None
    )

    config_kwargs: dict[str, Any] = {
        "system_instruction": body["systemInstruction"]["parts"][0]["text"],
        "automatic_function_calling": types.AutomaticFunctionCallingConfig(disable=True),
        "automatic_continuation": False,
        "max_output_tokens": gen_cfg["maxOutputTokens"],
        "response_mime_type": gen_cfg["responseMimeType"],
        "response_json_schema": gen_cfg["responseJsonSchema"],
        "thinking_config": thinking_config,
    }
    if "temperature" in gen_cfg:
        config_kwargs["temperature"] = gen_cfg["temperature"]
    if "topP" in gen_cfg:
        config_kwargs["top_p"] = gen_cfg["topP"]
    if "topK" in gen_cfg:
        config_kwargs["top_k"] = gen_cfg["topK"]
    if "seed" in gen_cfg:
        config_kwargs["seed"] = gen_cfg["seed"]

    http_options = types.HttpOptions(
        httpx_client=client,
        async_client_args={"trust_env": False},
        base_url=ORIGIN,
        api_version=API_VERSION,
        timeout=timeout_seconds * 1000,
        retry_options=types.HttpRetryOptions(attempts=1),
    )
    config = types.GenerateContentConfig(**config_kwargs)
    with genai.Client(api_key=api_key, vertexai=False, http_options=http_options) as sdk:
        sdk.models.generate_content(
            model=model,
            contents=body["contents"][0]["parts"][0]["text"],
            config=config,
        )


def _ledger_checksum(
    *,
    study_key: str,
    call_id: str,
    operation: str,
    model: str,
    request_digest: str,
    visible_digest: str,
    rules_digest: str,
    template_digest: str,
    schema_digest: str,
    raw_sha256: str | None,
    receipt_dict: dict[str, Any],
    payload_dict: dict[str, Any],
) -> str:
    return canonical_digest(
        [
            CONTRACT_VERSION,
            study_key,
            call_id,
            operation,
            model,
            request_digest,
            visible_digest,
            rules_digest,
            template_digest,
            schema_digest,
            raw_sha256,
            receipt_dict,
            payload_dict,
        ]
    )


def _packet_checksum(packet_without_checksum: Mapping[str, Any]) -> str:
    return canonical_digest(dict(packet_without_checksum))


def _build_replay_packet(
    *,
    receipt: ProviderReceipt,
    proposal: ProposalBundle | ExplanationProposal | None,
    unresolved: list[dict[str, Any]],
) -> dict[str, Any]:
    receipt_dict = receipt.model_dump()
    receipt_dict["from_ledger"] = False
    base: dict[str, Any] = {
        "contract_version": CONTRACT_VERSION,
        "study_key": receipt.study_key,
        "call_id": receipt.call_id,
        "operation": receipt.operation,
        "visible_digest": receipt.visible_digest,
        "rules_digest": receipt.rules_digest,
        "template_digest": receipt.template_digest,
        "schema_digest": receipt.schema_digest,
        "request_digest": receipt.request_digest,
        "raw_sha256": receipt.raw_sha256,
        "receipt": receipt_dict,
        "proposal": proposal.model_dump() if proposal is not None else None,
        "unresolved": list(unresolved),
    }
    base["packet_checksum"] = _packet_checksum(base)
    return base


class GeminiDispatcher:
    """Single-writer SQLite pre-send ledger and metered Gemini API dispatcher.

    Guarantees strict at-most-once send per ``study_key`` across crashes and
    restarts: any reserved key without a completed receipt is treated as unknown
    delivery and refused for re-send.
    """

    def __init__(
        self,
        ledger_path: Path | str,
        *,
        api_key: str,
        model: str = DEFAULT_MODEL,
        wire: httpx.BaseTransport | None = None,
        timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
        allowed_model_versions: set[str] | None = None,
        scope: str = "default",
        clock: Callable[[], float] = time,
        offline_only: bool | None = None,
    ) -> None:
        self.ledger_path = Path(ledger_path)
        self._api_key = api_key
        self.model = model
        self._wire = wire
        self.timeout_seconds = timeout_seconds
        self.allowed_model_versions = allowed_model_versions
        self.scope = scope
        self._clock = clock
        self._offline_only = offline_only
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.ledger_path, timeout=30.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")
        return conn

    def _init_schema(self) -> None:
        with self._lock, closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS dispatches (
                    study_key TEXT PRIMARY KEY,
                    call_id TEXT NOT NULL UNIQUE,
                    operation TEXT NOT NULL,
                    model TEXT NOT NULL,
                    request_digest TEXT NOT NULL,
                    visible_digest TEXT NOT NULL,
                    rules_digest TEXT NOT NULL,
                    template_digest TEXT NOT NULL,
                    schema_digest TEXT NOT NULL,
                    owner TEXT NOT NULL,
                    state TEXT NOT NULL,
                    reserved_at REAL NOT NULL,
                    sent_at REAL,
                    completed_at REAL,
                    raw_sha256 TEXT,
                    receipt_json TEXT,
                    payload_json TEXT,
                    checksum TEXT
                )
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS halts (
                    scope TEXT PRIMARY KEY,
                    reason TEXT NOT NULL,
                    retry_after INTEGER,
                    halted_at REAL NOT NULL,
                    call_id TEXT
                )
                """
            )
            db.commit()

    def is_halted(self) -> dict[str, Any] | None:
        """Return active halt metadata for this dispatcher scope, or ``None``."""
        with self._lock, closing(self._connect()) as db:
            row = db.execute("SELECT * FROM halts WHERE scope=?", (self.scope,)).fetchone()
            return dict(row) if row is not None else None

    def resume_after_429(self, *, now: float | None = None) -> bool:
        """Clear a ``halt_429`` pause only after its cooldown has elapsed.

        Refuses to clear non-429 halts such as identity conflicts, auth failures,
        or unknown-delivery stops.
        """
        current = self._clock() if now is None else now
        with self._lock, closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM halts WHERE scope=?", (self.scope,)).fetchone()
            if row is None:
                db.commit()
                return False
            if row["reason"] != "halt_429":
                db.rollback()
                raise DispatchHaltedError(
                    f"Cannot auto-resume non-429 halt ({row['reason']})",
                    retry_after=row["retry_after"],
                )
            cooldown = row["retry_after"] or 0
            elapsed = current - row["halted_at"]
            if elapsed < cooldown:
                db.rollback()
                remaining = int(cooldown - elapsed)
                raise DispatchHaltedError("halt_429_cooldown_active", retry_after=max(1, remaining))
            db.execute("DELETE FROM halts WHERE scope=?", (self.scope,))
            db.commit()
            return True

    def reserve_before_send(
        self,
        *,
        study_key: str,
        operation: Literal["extract", "explain"],
        model: str,
        request_digest: str,
        visible_digest: str,
        rules_digest: str,
        template_digest: str,
        schema_digest: str,
        call_id: str | None = None,
        owner: str | None = None,
    ) -> dict[str, Any]:
        """Atomically persist a pre-send reservation before any network I/O.

        If ``study_key`` already exists in any state, refuses to reserve again.
        """
        if not study_key or not study_key.strip():
            raise ValueError("study_key must be non-empty")
        resolved_call_id = call_id or f"call-{uuid4().hex}"
        resolved_owner = owner or uuid4().hex
        now = self._clock()

        with self._lock, closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            halt_row = db.execute("SELECT * FROM halts WHERE scope=?", (self.scope,)).fetchone()
            if halt_row is not None:
                db.rollback()
                raise DispatchHaltedError(halt_row["reason"], retry_after=halt_row["retry_after"])
            prior = db.execute("SELECT * FROM dispatches WHERE study_key=?", (study_key,)).fetchone()
            if prior is not None:
                db.rollback()
                raise DispatchConflictError(
                    f"Study key {study_key!r} is already in state {prior['state']!r}"
                )
            db.execute(
                """
                INSERT INTO dispatches (
                    study_key, call_id, operation, model, request_digest, visible_digest,
                    rules_digest, template_digest, schema_digest, owner, state, reserved_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'reserved', ?)
                """,
                (
                    study_key,
                    resolved_call_id,
                    operation,
                    model,
                    request_digest,
                    visible_digest,
                    rules_digest,
                    template_digest,
                    schema_digest,
                    resolved_owner,
                    now,
                ),
            )
            db.commit()

        return {
            "call_id": resolved_call_id,
            "study_key": study_key,
            "operation": operation,
            "model": model,
            "owner": resolved_owner,
            "state": "reserved",
            "reserved_at": now,
            "request_digest": request_digest,
            "visible_digest": visible_digest,
            "rules_digest": rules_digest,
            "template_digest": template_digest,
            "schema_digest": schema_digest,
        }

    def _mark_sent(self, study_key: str, owner: str) -> None:
        now = self._clock()
        with self._lock, closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            halt_row = db.execute("SELECT * FROM halts WHERE scope=?", (self.scope,)).fetchone()
            if halt_row is not None:
                db.rollback()
                raise DispatchHaltedError(halt_row["reason"], retry_after=halt_row["retry_after"])
            changed = db.execute(
                """
                UPDATE dispatches SET state='sent', sent_at=?
                WHERE study_key=? AND owner=? AND state='reserved'
                """,
                (now, study_key, owner),
            )
            if changed.rowcount != 1:
                db.rollback()
                raise DispatchConflictError("Failed to transition reserved dispatch to sent")
            db.commit()

    def _record_halt(
        self,
        db: sqlite3.Connection,
        *,
        reason: str,
        retry_after: int | None,
        call_id: str | None,
    ) -> None:
        db.execute(
            """
            INSERT OR IGNORE INTO halts (scope, reason, retry_after, halted_at, call_id)
            VALUES (?, ?, ?, ?, ?)
            """,
            (self.scope, reason, retry_after, self._clock(), call_id),
        )

    def _rehydrate_prior_row(
        self,
        prior: sqlite3.Row,
        req: dict[str, Any],
        eligible: Callable[[], bool] | None,
    ) -> DispatchOutcome:
        expected_identity = (
            req["operation"],
            req["model"],
            req["request_digest"],
            req["visible_digest"],
            req["rules_digest"],
            req["template_digest"],
            req["schema_digest"],
        )
        prior_identity = (
            prior["operation"],
            prior["model"],
            prior["request_digest"],
            prior["visible_digest"],
            prior["rules_digest"],
            prior["template_digest"],
            prior["schema_digest"],
        )
        if prior_identity != expected_identity:
            raise DispatchIdentityError("Study key identity mismatch against persisted ledger row")

        if prior["state"] == "complete":
            receipt_dict = strict_json_loads(prior["receipt_json"])
            payload_dict = strict_json_loads(prior["payload_json"])
            expected_checksum = _ledger_checksum(
                study_key=prior["study_key"],
                call_id=prior["call_id"],
                operation=prior["operation"],
                model=prior["model"],
                request_digest=prior["request_digest"],
                visible_digest=prior["visible_digest"],
                rules_digest=prior["rules_digest"],
                template_digest=prior["template_digest"],
                schema_digest=prior["schema_digest"],
                raw_sha256=prior["raw_sha256"],
                receipt_dict=receipt_dict,
                payload_dict=payload_dict,
            )
            if expected_checksum != prior["checksum"]:
                raise DispatchIntegrityError("Persisted ledger receipt checksum mismatch")
            if eligible is not None and not eligible():
                raise DispatchIneligibleError("Caller ineligible for persisted ledger replay")

            receipt = ProviderReceipt.model_validate(receipt_dict | {"from_ledger": True})
            raw_proposal = payload_dict.get("proposal")
            proposal: ProposalBundle | ExplanationProposal | None = None
            if raw_proposal is not None:
                proposal = (
                    ProposalBundle.model_validate(raw_proposal)
                    if prior["operation"] == "extract"
                    else ExplanationProposal.model_validate(raw_proposal)
                )
            unresolved = list(payload_dict.get("unresolved", []))
            packet = _build_replay_packet(receipt=receipt, proposal=proposal, unresolved=unresolved)
            return DispatchOutcome(
                receipt=receipt,
                proposal=proposal,
                unresolved=unresolved,
                packet=packet,
            )

        # Prior row is 'reserved' or 'sent': delivery status is unknown. Refuse resend!
        with self._lock, closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            self._record_halt(
                db,
                reason="unconfirmed_dispatch",
                retry_after=None,
                call_id=prior["call_id"],
            )
            db.commit()

        unknown_receipt = ProviderReceipt(
            call_id=prior["call_id"],
            study_key=prior["study_key"],
            operation=prior["operation"],
            model_requested=prior["model"],
            model_version="UNOBSERVED",
            sdk_version=EXPECTED_SDK_VERSION,
            request_digest=prior["request_digest"],
            visible_digest=prior["visible_digest"],
            rules_digest=prior["rules_digest"],
            template_digest=prior["template_digest"],
            schema_digest=prior["schema_digest"],
            raw_sha256=None,
            calls=1,
            http_status=None,
            outcome="UNKNOWN",
            reason="unconfirmed_dispatch",
            halt=True,
            model_ms=0,
            requested_settings=req["requested_settings"],
            confirmed_settings={
                "sdk_version": EXPECTED_SDK_VERSION,
                "model_version": "UNOBSERVED",
                "response_mime_type": "UNKNOWN",
                "thinking_active": "UNKNOWN",
                "temperature": "UNCONFIRMED_BY_API",
                "retry_attempts": 1,
            },
            from_ledger=True,
        )
        return DispatchOutcome(
            receipt=unknown_receipt,
            proposal=None,
            unresolved=[],
            packet=_build_replay_packet(receipt=unknown_receipt, proposal=None, unresolved=[]),
        )

    def _dispatch_request(
        self,
        *,
        study_key: str,
        req: dict[str, Any],
        parse_envelope: Callable[[dict[str, Any]], tuple[str, str, Any, list[dict[str, Any]]]],
        eligible: Callable[[], bool] | None,
        call_id: str | None,
    ) -> DispatchOutcome:
        if not study_key or not study_key.strip():
            raise ValueError("study_key must be non-empty")

        # Step 1: Consult persisted ledger before constructing transport or SDK client.
        with self._lock, closing(self._connect()) as db:
            prior = db.execute("SELECT * FROM dispatches WHERE study_key=?", (study_key,)).fetchone()
            halt_row = db.execute("SELECT * FROM halts WHERE scope=?", (self.scope,)).fetchone()
        if prior is not None:
            return self._rehydrate_prior_row(prior, req, eligible)
        _enforce_offline_guard(
            "GeminiDispatcher._dispatch_request",
            offline_override=self._offline_only,
        )
        if halt_row is not None:
            raise DispatchHaltedError(halt_row["reason"], retry_after=halt_row["retry_after"])
        if not self._api_key:
            raise DispatchIneligibleError("Missing Gemini API key")
        if eligible is not None and not eligible():
            raise DispatchIneligibleError("Caller ineligible before send")

        resolved_call_id = call_id or f"call-{uuid4().hex}"
        owner = uuid4().hex
        pre_send_error: DispatchError | None = None

        def reserve_and_debit() -> None:
            nonlocal pre_send_error
            try:
                if eligible is not None and not eligible():
                    raise DispatchIneligibleError("Caller became ineligible before physical send")
                self.reserve_before_send(
                    study_key=study_key,
                    operation=req["operation"],
                    model=req["model"],
                    request_digest=req["request_digest"],
                    visible_digest=req["visible_digest"],
                    rules_digest=req["rules_digest"],
                    template_digest=req["template_digest"],
                    schema_digest=req["schema_digest"],
                    call_id=resolved_call_id,
                    owner=owner,
                )
                self._mark_sent(study_key, owner)
            except DispatchError as error:
                pre_send_error = error
                raise

        wire = self._wire or httpx.HTTPTransport(retries=0, trust_env=False)
        transport = PinnedGeminiTransport(
            wire,
            model=req["model"],
            api_key=self._api_key,
            expected_body=req["body"],
            before_send=reserve_and_debit,
            allowed_model_versions=self.allowed_model_versions,
        )

        started = monotonic()
        failure: str | None = None
        sdk_version_observed = EXPECTED_SDK_VERSION
        try:
            from google import genai

            sdk_version_observed = genai.__version__
            with httpx.Client(
                transport=transport,
                trust_env=False,
                follow_redirects=False,
                timeout=self.timeout_seconds,
            ) as client:
                call_gemini_sdk(
                    client,
                    model=req["model"],
                    body=req["body"],
                    api_key=self._api_key,
                    timeout_seconds=self.timeout_seconds,
                )
        except (TimeoutError, httpx.TimeoutException):
            failure = "TIMEOUT"
        except DispatchError:
            if not transport.sent:
                raise
            failure = "ERROR"
        except Exception:
            failure = "ERROR"

        if pre_send_error is not None and not transport.sent:
            raise pre_send_error

        elapsed_ms = max(0, round((monotonic() - started) * 1000))
        requested_settings = dict(req["requested_settings"]) | {
            "sdk_version": EXPECTED_SDK_VERSION,
            "timeout_seconds": self.timeout_seconds,
        }
        base_confirmed = {
            "sdk_version": sdk_version_observed,
            "model_version": "UNOBSERVED",
            "response_mime_type": "UNKNOWN",
            "thinking_active": "UNKNOWN",
            "temperature": "UNCONFIRMED_BY_API",
            "retry_attempts": 1,
        }

        receipt_fields: dict[str, Any] = {
            "call_id": resolved_call_id,
            "study_key": study_key,
            "operation": req["operation"],
            "model_requested": req["model"],
            "model_version": "UNOBSERVED",
            "sdk_version": sdk_version_observed,
            "request_digest": req["request_digest"],
            "visible_digest": req["visible_digest"],
            "rules_digest": req["rules_digest"],
            "template_digest": req["template_digest"],
            "schema_digest": req["schema_digest"],
            "raw_sha256": transport.raw_sha256,
            "calls": int(transport.sent),
            "http_status": transport.status_code,
            "model_ms": elapsed_ms,
            "cost_usd": None,
            "requested_settings": requested_settings,
            "confirmed_settings": base_confirmed,
            "from_ledger": False,
        }

        proposal: ProposalBundle | ExplanationProposal | None = None
        unresolved: list[dict[str, Any]] = []

        if transport.identity_conflict:
            receipt_fields.update(
                model_version="CONFLICT",
                outcome="INVALID",
                reason="model_identity",
                halt=True,
                confirmed_settings=base_confirmed
                | {"model_version": transport.observed_model_version or "CONFLICT"},
            )
        elif not transport.sent:
            unsent_reason = (
                "sdk_mismatch"
                if sdk_version_observed != EXPECTED_SDK_VERSION
                else "dispatch_blocked"
            )
            receipt_fields.update(
                outcome="UNSENT",
                reason=unsent_reason,
                halt=True,
                raw_sha256=None,
            )
        elif transport.status_code is None:
            receipt_fields.update(
                outcome="TIMEOUT" if failure == "TIMEOUT" else "UNKNOWN",
                reason="delivery_unknown",
                halt=True,
                raw_sha256=None,
            )
        elif transport.status_code == 429:
            receipt_fields.update(
                outcome="ERROR",
                reason="halt_429",
                halt=True,
                retry_after=transport.retry_after,
                provider_error_class=transport.error_class,
            )
        elif transport.status_code != 200:
            receipt_fields.update(
                outcome="ERROR",
                reason="http_error",
                halt=True,
                retry_after=transport.retry_after,
                provider_error_class=transport.error_class,
            )
        elif transport.observed_model_version is None:
            receipt_fields.update(
                outcome="INVALID",
                reason="missing_identity",
                halt=True,
            )
        elif transport.envelope is None:
            receipt_fields.update(
                model_version=transport.observed_model_version,
                outcome="INVALID",
                reason="invalid_envelope",
                halt=True,
                confirmed_settings=base_confirmed
                | {"model_version": transport.observed_model_version},
            )
        else:
            confirmed_model = transport.observed_model_version
            usage_valid, counts = extract_usage_metadata(transport.envelope)
            if not usage_valid:
                receipt_fields.update(
                    model_version=confirmed_model,
                    outcome="INVALID",
                    reason="usage",
                    halt=True,
                    confirmed_settings=base_confirmed | {"model_version": confirmed_model},
                )
            elif failure is not None:
                receipt_fields.update(
                    model_version=confirmed_model,
                    outcome="INVALID",
                    reason="sdk",
                    halt=False,
                    **counts,
                    confirmed_settings=base_confirmed | {"model_version": confirmed_model},
                )
            else:
                outcome, reason, proposal, unresolved = parse_envelope(transport.envelope)
                thinking_tokens = counts["thinking_tokens"]
                thinking_active: bool | str = (
                    True
                    if thinking_tokens is not None and thinking_tokens > 0
                    else (False if thinking_tokens == 0 else "UNKNOWN")
                )
                mime_confirmed = (
                    "application/json" if outcome in ("OK", "PARTIAL") else "UNKNOWN"
                )
                receipt_fields.update(
                    model_version=confirmed_model,
                    outcome=outcome,
                    reason=reason,
                    halt=False,
                    **counts,
                    confirmed_settings=base_confirmed
                    | {
                        "model_version": confirmed_model,
                        "response_mime_type": mime_confirmed,
                        "thinking_active": thinking_active,
                    },
                )

        receipt = ProviderReceipt(**receipt_fields)
        payload_dict = {
            "proposal": proposal.model_dump() if proposal is not None else None,
            "unresolved": unresolved,
        }

        if receipt.calls:
            receipt_dict = receipt.model_dump()
            checksum = _ledger_checksum(
                study_key=study_key,
                call_id=resolved_call_id,
                operation=req["operation"],
                model=req["model"],
                request_digest=req["request_digest"],
                visible_digest=req["visible_digest"],
                rules_digest=req["rules_digest"],
                template_digest=req["template_digest"],
                schema_digest=req["schema_digest"],
                raw_sha256=receipt.raw_sha256,
                receipt_dict=receipt_dict,
                payload_dict=payload_dict,
            )
            with self._lock, closing(self._connect()) as db:
                db.execute("BEGIN IMMEDIATE")
                if receipt.halt:
                    self._record_halt(
                        db,
                        reason=receipt.reason,
                        retry_after=receipt.retry_after,
                        call_id=resolved_call_id,
                    )
                changed = db.execute(
                    """
                    UPDATE dispatches
                    SET state='complete', completed_at=?, raw_sha256=?,
                        receipt_json=?, payload_json=?, checksum=?
                    WHERE study_key=? AND owner=? AND state IN ('reserved', 'sent')
                    """,
                    (
                        self._clock(),
                        receipt.raw_sha256,
                        canonical_bytes(receipt_dict).decode("utf-8"),
                        canonical_bytes(payload_dict).decode("utf-8"),
                        checksum,
                        study_key,
                        owner,
                    ),
                )
                if changed.rowcount != 1:
                    db.rollback()
                    raise DispatchConflictError("Dispatch row ownership lost before finalization")
                db.commit()

        if eligible is not None and not eligible():
            raise DispatchIneligibleError("Authorization revoked after physical send")

        packet = _build_replay_packet(receipt=receipt, proposal=proposal, unresolved=unresolved)
        return DispatchOutcome(
            receipt=receipt,
            proposal=proposal,
            unresolved=unresolved,
            packet=packet,
        )

    def dispatch_extraction(
        self,
        *,
        study_key: str,
        context: InvestigationContext,
        rules_payload: dict[str, Any] | None = None,
        config: dict[str, Any] | None = None,
        eligible: Callable[[], bool] | None = None,
        call_id: str | None = None,
    ) -> DispatchOutcome:
        """Dispatch one metered extraction call for R-B (empty rules) or R-C."""
        req = build_extraction_request(
            context,
            rules_payload=rules_payload,
            model=self.model,
            config=config,
        )
        return self._dispatch_request(
            study_key=study_key,
            req=req,
            parse_envelope=lambda env: parse_extraction_envelope(env, context),
            eligible=eligible,
            call_id=call_id,
        )

    def dispatch_explanation(
        self,
        *,
        study_key: str,
        frozen_facts_payload: dict[str, Any],
        config: dict[str, Any] | None = None,
        eligible: Callable[[], bool] | None = None,
        call_id: str | None = None,
    ) -> DispatchOutcome:
        """Dispatch one metered explanation call for R-E from frozen R-D facts."""
        req = build_explanation_request(
            frozen_facts_payload,
            model=self.model,
            config=config,
        )

        def parse_explain(env: dict[str, Any]) -> tuple[str, str, Any, list[dict[str, Any]]]:
            report = diagnose_explanation_envelope(env)
            proposal = report.proposal if isinstance(report.proposal, ExplanationProposal) else None
            return (
                report.outcome,
                report.reason,
                proposal,
                [diag.to_unresolved_entry() for diag in report.diagnostics],
            )

        return self._dispatch_request(
            study_key=study_key,
            req=req,
            parse_envelope=parse_explain,
            eligible=eligible,
            call_id=call_id,
        )


def replay_recorded_proposal(
    packet: Mapping[str, Any],
    expected_visible_digest: str,
    expected_rules_digest: str,
) -> tuple[ProposalBundle | None, dict[str, Any]]:
    """Perform read-only offline replay of a recorded extraction packet for R-D0/R-D.

    Verifies ``visible_digest``, ``rules_digest``, optional ``packet_checksum``,
    receipt eligibility, and strict ``ProposalBundle`` contract validation
    without ever making a network call.
    """
    if not isinstance(packet, Mapping):
        raise ValueError("Recorded proposal packet must be a mapping")
    if packet.get("operation", "extract") != "extract":
        raise ValueError("Recorded proposal packet is not an extraction packet")
    if packet.get("visible_digest") != expected_visible_digest:
        raise ValueError("Recorded proposal visible_digest mismatch")
    if packet.get("rules_digest") != expected_rules_digest:
        raise ValueError("Recorded proposal rules_digest mismatch")

    if "packet_checksum" in packet:
        without_checksum = {k: v for k, v in packet.items() if k != "packet_checksum"}
        if _packet_checksum(without_checksum) != packet["packet_checksum"]:
            raise ValueError("Recorded proposal packet_checksum mismatch")

    receipt = packet.get("receipt")
    if not isinstance(receipt, Mapping):
        raise ValueError("Recorded proposal packet missing receipt")
    if receipt.get("visible_digest") not in (None, expected_visible_digest):
        raise ValueError("Receipt visible_digest disagrees with packet")
    if receipt.get("rules_digest") not in (None, expected_rules_digest):
        raise ValueError("Receipt rules_digest disagrees with packet")

    unresolved = packet.get("unresolved")
    unresolved_entries = unresolved if isinstance(unresolved, list) else []
    unresolved_count = len(unresolved_entries)
    omitted_ranges = [
        str(entry["omitted_range"])
        for entry in unresolved_entries
        if isinstance(entry, Mapping) and entry.get("omitted_range")
    ]
    bound_exceeded = any(
        isinstance(entry, Mapping) and entry.get("reason") == "bound_exceeded"
        for entry in unresolved_entries
    )
    raw_proposal = packet.get("proposal")
    is_explicit_empty_control = (
        receipt.get("reason") == "empty_candidate"
        and isinstance(raw_proposal, Mapping)
        and not raw_proposal.get("events")
        and not raw_proposal.get("links")
    )
    blocking_unresolved = [
        entry
        for entry in unresolved_entries
        if not (
            is_explicit_empty_control
            and isinstance(entry, Mapping)
            and entry.get("reason") == "empty_bundle"
        )
    ]
    if receipt.get("outcome") == "OK" and blocking_unresolved:
        raise ValueError("Recorded proposal claims OK outcome with non-empty unresolved diagnostics")

    stats = get_provider_dispatch_stats()
    meta: dict[str, Any] = {
        "mode": "recorded_replay",
        "live_calls": 0,
        "offline_guard_active": stats["offline_only_env"],
        "live_network_calls_observed": stats["live_network_calls"],
        "original_call_id": receipt.get("call_id") or packet.get("call_id"),
        "original_study_key": receipt.get("study_key") or packet.get("study_key"),
        "original_model_version": receipt.get("model_version"),
        "original_outcome": receipt.get("outcome"),
        "original_reason": receipt.get("reason", ""),
        "original_raw_sha256": receipt.get("raw_sha256") or packet.get("raw_sha256"),
        "visible_digest": expected_visible_digest,
        "rules_digest": expected_rules_digest,
        "template_digest": receipt.get("template_digest") or packet.get("template_digest"),
        "schema_digest": receipt.get("schema_digest") or packet.get("schema_digest"),
        "request_digest": receipt.get("request_digest") or packet.get("request_digest"),
        "unresolved_count": unresolved_count,
        "omitted_ranges": omitted_ranges,
        "bound_exceeded": bound_exceeded,
    }

    if receipt.get("halt") is True or receipt.get("outcome") not in ("OK", "PARTIAL"):
        return None, meta | {
            "usable": False,
            "replay_reason": receipt.get("reason") or "ineligible_receipt",
        }

    raw_proposal = packet.get("proposal")
    if raw_proposal is None:
        return None, meta | {"usable": False, "replay_reason": "empty_proposal"}

    try:
        bundle = ProposalBundle.model_validate(raw_proposal)
    except ValidationError as exc:
        raise ValueError("Recorded proposal failed ProposalBundle validation") from exc

    seen_ev_ids: set[str] = set()
    for ev in bundle.events:
        if ev.event_id in seen_ev_ids:
            raise ValueError(f"Recorded proposal contains duplicate event_id {ev.event_id!r}")
        seen_ev_ids.add(ev.event_id)
    seen_lk_ids: set[str] = set()
    for lk in bundle.links:
        if lk.link_id in seen_lk_ids:
            raise ValueError(f"Recorded proposal contains duplicate link_id {lk.link_id!r}")
        seen_lk_ids.add(lk.link_id)

    _record_dispatch_stat("recorded_replays")
    replay_reason = "replayed_partial" if receipt.get("outcome") == "PARTIAL" else "replayed_ok"
    return bundle, meta | {"usable": True, "replay_reason": replay_reason}


def replay_recorded_explanation(
    packet: Mapping[str, Any],
    expected_facts_digest: str,
    *,
    expected_visible_digest: str | None = None,
) -> tuple[ExplanationProposal | None, dict[str, Any]]:
    """Perform read-only offline replay of a recorded R-E explanation packet.

    Verifies ``operation == 'explain'``, ``facts_digest``, optional
    ``visible_digest`` and ``packet_checksum``, receipt eligibility, and strict
    ``ExplanationProposal`` validation without ever making a network call.
    """
    if not isinstance(packet, Mapping):
        raise ValueError("Recorded explanation packet must be a mapping")
    if packet.get("operation") != "explain":
        raise ValueError("Recorded explanation packet is not an explanation packet")

    pkt_facts_digest = packet.get("facts_digest")
    if pkt_facts_digest is not None and pkt_facts_digest != expected_facts_digest:
        raise ValueError("Recorded explanation facts_digest mismatch")
    if expected_visible_digest is not None and packet.get("visible_digest") != expected_visible_digest:
        raise ValueError("Recorded explanation visible_digest mismatch")

    if "packet_checksum" in packet:
        without_checksum = {k: v for k, v in packet.items() if k != "packet_checksum"}
        if _packet_checksum(without_checksum) != packet["packet_checksum"]:
            raise ValueError("Recorded explanation packet_checksum mismatch")

    receipt = packet.get("receipt")
    if not isinstance(receipt, Mapping):
        raise ValueError("Recorded explanation packet missing receipt")
    if expected_visible_digest is not None and receipt.get("visible_digest") not in (None, expected_visible_digest):
        raise ValueError("Receipt visible_digest disagrees with explanation packet")

    unresolved = packet.get("unresolved")
    unresolved_entries = unresolved if isinstance(unresolved, list) else []
    if receipt.get("outcome") == "OK" and len(unresolved_entries) > 0:
        raise ValueError("Recorded explanation claims OK outcome with non-empty unresolved diagnostics")
    omitted_ranges = [
        str(entry["omitted_range"])
        for entry in unresolved_entries
        if isinstance(entry, Mapping) and entry.get("omitted_range")
    ]
    stats = get_provider_dispatch_stats()
    meta: dict[str, Any] = {
        "mode": "recorded_replay",
        "live_calls": 0,
        "offline_guard_active": stats["offline_only_env"],
        "live_network_calls_observed": stats["live_network_calls"],
        "explanation_call_id": receipt.get("call_id") or packet.get("call_id"),
        "explanation_study_key": receipt.get("study_key") or packet.get("study_key"),
        "explanation_model_version": receipt.get("model_version"),
        "explanation_outcome": receipt.get("outcome"),
        "explanation_reason": receipt.get("reason", ""),
        "explanation_raw_sha256": receipt.get("raw_sha256") or packet.get("raw_sha256"),
        "facts_digest": expected_facts_digest,
        "unresolved_count": len(unresolved_entries),
        "omitted_ranges": omitted_ranges,
    }

    if receipt.get("halt") is True or receipt.get("outcome") not in ("OK", "PARTIAL"):
        return None, meta | {
            "usable": False,
            "replay_reason": receipt.get("reason") or "ineligible_receipt",
        }

    raw_proposal = packet.get("proposal")
    if raw_proposal is None:
        return None, meta | {"usable": False, "replay_reason": "empty_proposal"}

    try:
        proposal = ExplanationProposal.model_validate(raw_proposal)
    except ValidationError as exc:
        raise ValueError("Recorded explanation failed ExplanationProposal validation") from exc

    seen_hyp_ids: set[str] = set()
    for hyp in proposal.hypotheses:
        if hyp.hypothesis_id in seen_hyp_ids:
            raise ValueError(f"Recorded explanation contains duplicate hypothesis_id {hyp.hypothesis_id!r}")
        seen_hyp_ids.add(hyp.hypothesis_id)

    _record_dispatch_stat("recorded_replays")
    return proposal, meta | {"usable": True, "replay_reason": "replayed_ok"}


def _load_replay_packet(env_file_var: str, env_dir_var: str, candidate_names: tuple[str, ...]) -> dict[str, Any] | None:
    """Load an explicitly configured read-only replay packet from disk (never network)."""
    file_path = os.environ.get(env_file_var, "").strip()
    if file_path:
        path = Path(file_path)
        if not path.is_file():
            return None
        loaded = json.loads(path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else None
    dir_path = os.environ.get(env_dir_var, "").strip()
    if dir_path:
        root = Path(dir_path)
        for name in candidate_names:
            path = root / name
            if path.is_file():
                loaded = json.loads(path.read_text(encoding="utf-8"))
                return loaded if isinstance(loaded, dict) else None
    return None


def fetch_proposals(
    context: InvestigationContext,
    *,
    arm: str,
    project: Any,
    ledger: Any = None,
    row: Mapping[str, Any] | None = None,
) -> tuple[ProposalBundle | None, dict[str, Any]]:
    """Read-only service bridge loading a verified recorded extraction packet.

    Never sends network calls from inside a service worker. Live Gemini calls
    are dispatched strictly by the controlled provider dispatcher and sealed
    into verified replay packets keyed by ``(visible_digest, rules_digest)``.
    """
    del ledger, row
    if getattr(project, "environment", None) != "m32r" or not getattr(project, "lab_mode", None):
        return None, {"mode": "disabled", "live_calls": 0, "replay_reason": "not_m32r_lab"}

    from .workflow import rules_payload_for_arm

    rules_payload = rules_payload_for_arm(
        arm,
        getattr(project, "domain_digest", None),
        context=context,
    )
    expected_visible = context.visible_digest()
    expected_rules = canonical_digest(rules_payload)

    packet = _load_replay_packet(
        "M32R_REPLAY_PACKET",
        "M32R_REPLAY_DIR",
        (
            f"{expected_visible}_{expected_rules}_{arm}.json",
            f"{expected_visible}_{expected_rules}.json",
            f"{expected_visible}_{arm}.json",
            "extract.json",
        ),
    )
    if packet is None:
        return None, {
            "mode": "none",
            "live_calls": 0,
            "visible_digest": expected_visible,
            "rules_digest": expected_rules,
            "replay_reason": "no_recorded_packet",
        }
    return replay_recorded_proposal(packet, expected_visible, expected_rules)


def fetch_explanation(
    context: InvestigationContext,
    *,
    rd_result: Any,
    project: Any,
    ledger: Any = None,
    row: Mapping[str, Any] | None = None,
) -> tuple[ExplanationProposal | None, dict[str, Any]]:
    """Read-only service bridge loading a verified recorded R-E explanation packet."""
    del ledger, row
    if getattr(project, "environment", None) != "m32r" or not getattr(project, "lab_mode", None):
        return None, {"mode": "disabled", "live_calls": 0, "replay_reason": "not_m32r_lab"}

    from .workflow import build_frozen_facts_payload

    frozen_payload = build_frozen_facts_payload(context, rd_result)
    expected_visible = canonical_digest(frozen_payload)
    expected_facts = getattr(rd_result, "facts_digest", "")

    packet = _load_replay_packet(
        "M32R_REPLAY_EXPLANATION_PACKET",
        "M32R_REPLAY_DIR",
        (
            f"{expected_facts}_R-E.json",
            f"{expected_visible}_R-E.json",
            "explain.json",
        ),
    )
    if packet is None:
        return None, {
            "mode": "none",
            "live_calls": 0,
            "facts_digest": expected_facts,
            "visible_digest": expected_visible,
            "replay_reason": "no_recorded_explanation",
        }
    return replay_recorded_explanation(
        packet,
        expected_facts,
        expected_visible_digest=expected_visible,
    )
