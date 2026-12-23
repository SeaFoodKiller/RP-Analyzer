"""Frozen shared business-readable contracts for M3.2-R investigation.

All text spans use Python Unicode code-point half-open intervals ``[start, end)``
after normalizing CRLF/CR line endings to ``\\n``. Unknown values are ``None``
rather than empty placeholders or coerced zeros.
"""

from __future__ import annotations

from hashlib import sha256
import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CONTRACT_VERSION = "m32r-v1"

StudyArm = Literal["R-A", "R-S", "R-B", "R-C", "R-D0", "R-D", "R-E"]

EventKind = Literal[
    "novation",
    "selection",
    "request",
    "acknowledgement",
    "decision",
    "readback",
    "assertion",
    "expiry",
    "batch_status",
    "batch_blockers",
    "plan",
    "counterevidence",
]

FieldRole = Literal[
    "expected",
    "expected_origin",
    "actual",
    "readback",
    "observed",
    "rule_derived",
]

LinkRelation = Literal[
    "selected_leg",
    "request_for_leg",
    "receipt_for_request",
    "result_for_request",
    "result_revision_of",
    "assertion_for_result",
    "assertion_for_request",
    "expectation_from_leg",
    "blocker_for_check",
]

EvidenceGrade = Literal[
    "accepted",
    "duplicate",
    "conflict",
    "local_only",
    "unsupported",
    "rejected",
]

SourceRole = Literal[
    "opening_rollover",
    "novation",
    "selection",
    "request_submission",
    "request_ack",
    "decision_receipt",
    "expiry_receipt",
    "independent_readback",
    "assertion_expected",
    "assertion_actual",
    "expectation_origin",
    "take_up_request",
    "plan",
]

NON_READBACK_SOURCE_ROLES: frozenset[str] = frozenset(
    {
        "opening_rollover",
        "novation",
        "selection",
        "request_submission",
        "request_ack",
        "decision_receipt",
        "expiry_receipt",
        "assertion_expected",
        "assertion_actual",
        "take_up_request",
        "plan",
    }
)


def normalize_newlines(text: str) -> str:
    """Normalize CRLF and CR to LF so Unicode half-open offsets stay consistent."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def canonical_bytes(value: Any) -> bytes:
    """Deterministic UTF-8 JSON bytes for digests and ledger receipts."""
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        allow_nan=False,
        separators=(",", ":"),
    ).encode("utf-8")


def canonical_digest(value: Any) -> str:
    return sha256(canonical_bytes(value)).hexdigest()


class FrozenContract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)


class SpanRef(FrozenContract):
    """Unicode half-open code-point interval ``[start, end)`` inside one fragment."""

    ref: str = Field(min_length=1, max_length=96)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    role_hint: str = Field(default="", max_length=32)

    @model_validator(mode="after")
    def valid_range(self) -> SpanRef:
        if self.end <= self.start:
            raise ValueError("SpanRef end must be greater than start")
        return self


class ContextFragment(FrozenContract):
    """One authorized, immutable log or step text fragment with full provenance."""

    ref: str = Field(min_length=1, max_length=96)
    kind: str = Field(min_length=1, max_length=32)
    text: str = Field(min_length=1, max_length=512_000)
    source_ref: str = Field(default="", max_length=128)
    item_id: int | None = None
    page: int | None = Field(default=None, ge=1)
    log_id: int | None = Field(default=None, ge=1)
    step_path: tuple[str, ...] = ()
    ingested_at: str | None = None
    has_table_header: bool = False


class InvestigationContext(FrozenContract):
    """Complete authorized context built for one original failed attempt."""

    scenario: str = Field(min_length=1, max_length=512)
    attempt_id: str = Field(default="original", min_length=1, max_length=96)
    cutoff: str | None = None
    coverage: Literal["complete", "partial", "denied", "empty", "timeout", "invalid", "unavailable", "changed"]
    fragments: list[ContextFragment] = Field(default_factory=list, max_length=2048)
    omissions: list[str] = Field(default_factory=list)
    pages_read: list[int] = Field(default_factory=list)
    complete_pages: bool = True

    def texts(self) -> dict[str, str]:
        return {"scenario": self.scenario, **{f.ref: f.text for f in self.fragments}}

    def ref_map(self) -> dict[str, str]:
        mapping = {"scenario": f"item:{self.attempt_id}" if self.attempt_id.isdigit() else "scenario"}
        for f in self.fragments:
            mapping[f.ref] = f.source_ref or f.ref
        return mapping

    def model_visible_payload(self) -> dict[str, Any]:
        """Anonymized public-synthetic snapshot safe to send across provider boundary."""
        return {
            "scenario": self.scenario,
            "coverage": self.coverage,
            "omissions": list(self.omissions),
            "fragments": [
                {
                    "ref": f.ref,
                    "kind": f.kind,
                    "text": f.text,
                    **({"step_path": list(f.step_path)} if f.step_path else {}),
                    **({"ingested_at": f.ingested_at} if f.ingested_at else {}),
                }
                for f in self.fragments
            ],
        }

    def visible_digest(self) -> str:
        return canonical_digest(self.model_visible_payload())


class FieldObservation(FrozenContract):
    """Typed atomic field value with unit separated from value and explicit role."""

    name: str = Field(min_length=1, max_length=64)
    value: str | None = Field(default=None, max_length=256)
    unit: str | None = Field(default=None, max_length=32)
    role: FieldRole = "observed"
    source_role: str | None = Field(default=None, max_length=96)
    evidence: list[SpanRef] = Field(default_factory=list, max_length=8)


class ProposedEvent(FrozenContract):
    """One proposed business event extracted from readable authorized logs."""

    event_id: str = Field(min_length=1, max_length=64)
    kind: EventKind
    object_ids: dict[str, str] = Field(default_factory=dict)
    fields: list[FieldObservation] = Field(default_factory=list, max_length=32)
    event_time: str | None = Field(default=None, max_length=48)
    observed_at: str | None = Field(default=None, max_length=48)
    business_date: str | None = Field(default=None, max_length=32)
    expiry_date: str | None = Field(default=None, max_length=32)
    revision: str | None = Field(default=None, max_length=32)
    check_number: int | None = Field(default=None, ge=1, le=9999)
    evidence: list[SpanRef] = Field(min_length=1, max_length=8)


class ProposedLink(FrozenContract):
    """One candidate relationship between two extracted events or object scopes."""

    link_id: str = Field(min_length=1, max_length=64)
    from_event: str = Field(min_length=1, max_length=64)
    to_event: str = Field(min_length=1, max_length=64)
    relation: LinkRelation
    evidence: list[SpanRef] = Field(min_length=1, max_length=8)
    alternatives: list[str] = Field(default_factory=list, max_length=16)
    missing_keys: list[str] = Field(default_factory=list, max_length=16)


class ProposalBundle(FrozenContract):
    """Structured proposals emitted by R-B/R-C model or fixed test controls."""

    events: list[ProposedEvent] = Field(default_factory=list, max_length=128)
    links: list[ProposedLink] = Field(default_factory=list, max_length=128)
    notes: list[str] = Field(default_factory=list, max_length=32)


class VerifiedFact(FrozenContract):
    """Auditable verified (or explicitly graded) observation fact."""

    fact_id: str = Field(min_length=1, max_length=80)
    kind: str = Field(min_length=1, max_length=64)
    subject: str = Field(min_length=1, max_length=128)
    role: str = Field(min_length=1, max_length=64)
    value: str = Field(min_length=1, max_length=160)
    unit: str | None = Field(default=None, max_length=32)
    phase: str | None = Field(default=None, max_length=64)
    event_time: str | None = Field(default=None, max_length=48)
    observed_at: str | None = Field(default=None, max_length=48)
    business_date: str | None = Field(default=None, max_length=32)
    expiry_date: str | None = Field(default=None, max_length=32)
    revision: str | None = Field(default=None, max_length=32)
    check_number: int | None = Field(default=None, ge=1, le=9999)
    status: EvidenceGrade = "accepted"
    reason: str = Field(default="VERIFIED", max_length=64)
    evidence: list[SpanRef] = Field(min_length=1, max_length=16)
    rule_ids: list[str] = Field(default_factory=list, max_length=16)
    origin: Literal["deterministic", "model", "derived"] = "deterministic"
    details: dict[str, str] = Field(default_factory=dict)


class VerifiedLink(FrozenContract):
    """Auditable relationship edge verified independently of regex extraction."""

    link_id: str = Field(min_length=1, max_length=80)
    from_id: str = Field(min_length=1, max_length=80)
    to_id: str = Field(min_length=1, max_length=80)
    relation: LinkRelation
    status: EvidenceGrade
    reason: str = Field(min_length=1, max_length=64)
    evidence: list[SpanRef] = Field(min_length=1, max_length=16)
    rule_ids: list[str] = Field(default_factory=list, max_length=16)
    origin: Literal["deterministic", "model"] = "deterministic"
    alternatives: list[str] = Field(default_factory=list)
    missing_keys: list[str] = Field(default_factory=list)


class Discrepancy(FrozenContract):
    """Field-level comparison preserving expectation origin, readback, and assertion."""

    discrepancy_id: str = Field(min_length=1, max_length=80)
    target_object: str = Field(min_length=1, max_length=128)
    field: str = Field(min_length=1, max_length=64)
    expected_value: str | None = Field(default=None, max_length=128)
    expected_origin: str | None = Field(default=None, max_length=160)
    readback_value: str | None = Field(default=None, max_length=128)
    assertion_actual: str | None = Field(default=None, max_length=128)
    unit: str | None = Field(default=None, max_length=32)
    difference: str | None = Field(default=None, max_length=64)
    first_visible_at: str | None = Field(default=None, max_length=128)
    status: Literal[
        "match",
        "mismatch",
        "expectation_mismatch",
        "assertion_only",
        "ambiguous_target",
        "missing_result",
        "incompatible_unit",
        "conflict",
    ]
    evidence: list[SpanRef] = Field(min_length=1, max_length=16)
    rule_ids: list[str] = Field(default_factory=list, max_length=16)


class GapItem(FrozenContract):
    """Explicit missing-evidence or ambiguity boundary with discriminating next check."""

    gap_id: str = Field(min_length=1, max_length=80)
    kind: str = Field(min_length=1, max_length=64)
    target: str = Field(min_length=1, max_length=128)
    detail: str = Field(min_length=1, max_length=256)
    reason: str = Field(min_length=1, max_length=64)
    next_check: str | None = Field(default=None, max_length=256)
    evidence: list[SpanRef] = Field(default_factory=list, max_length=16)
    rule_ids: list[str] = Field(default_factory=list, max_length=16)


class HypothesisItem(FrozenContract):
    """Open investigative hypothesis strictly citing verified supporting/contrary IDs."""

    hypothesis_id: str = Field(min_length=1, max_length=80)
    summary: str = Field(min_length=1, max_length=360)
    supporting_fact_ids: list[str] = Field(min_length=1, max_length=16)
    contrary_fact_ids: list[str] = Field(default_factory=list, max_length=16)
    unresolved_assumption: str = Field(min_length=1, max_length=240)
    discriminating_check: str = Field(min_length=1, max_length=240)
    evidence_refs: list[str] = Field(default_factory=list, max_length=24)
    status: EvidenceGrade = "accepted"
    reason: str = Field(default="VERIFIED_HYPOTHESIS", max_length=64)


class ExplanationProposal(FrozenContract):
    """Structured explanation proposed by R-E from frozen R-D verified facts."""

    summary: str = Field(min_length=1, max_length=400)
    first_discrepancy_note: str | None = Field(default=None, max_length=240)
    hypotheses: list[HypothesisItem] = Field(default_factory=list, max_length=6)
    next_check: str | None = Field(default=None, max_length=300)


class InvestigationResult(FrozenContract):
    """Complete structured output before projection into API Report v1."""

    arm: StudyArm
    version: str = CONTRACT_VERSION
    target_summary: str = Field(min_length=1, max_length=300)
    object_chain: list[str] = Field(default_factory=list, max_length=32)
    first_visible_discrepancy: str | None = Field(default=None, max_length=256)
    facts: list[VerifiedFact] = Field(default_factory=list)
    links: list[VerifiedLink] = Field(default_factory=list)
    discrepancies: list[Discrepancy] = Field(default_factory=list)
    conflicts: list[VerifiedFact] = Field(default_factory=list)
    gaps: list[GapItem] = Field(default_factory=list)
    hypotheses: list[HypothesisItem] = Field(default_factory=list)
    next_check: str | None = Field(default=None, max_length=512)
    limitations: list[str] = Field(default_factory=list)
    outcome: Literal[
        "COMPLETE",
        "EVIDENCE_GAP",
        "DENIED",
        "UNAVAILABLE",
        "TIMEOUT",
        "INVALID",
        "INVALID_BINDING",
        "INVALID_SCOPE",
        "BUDGET_EXHAUSTED",
        "PARTIAL",
        "CONFLICT",
        "REPEATED_CHECK",
        "NO_SKILL",
        "NOT_FOUND",
    ] = "COMPLETE"
    decisions: list[dict[str, Any]] = Field(default_factory=list)
    facts_digest: str = Field(min_length=64, max_length=64)
    fallback: bool = False
    model_meta: dict[str, Any] = Field(default_factory=dict)


def compute_facts_digest(
    facts: list[VerifiedFact],
    links: list[VerifiedLink],
    discrepancies: list[Discrepancy],
    conflicts: list[VerifiedFact],
    gaps: list[GapItem],
    ref_map: dict[str, str],
) -> str:
    """Compute canonical order-independent digest of frozen facts/discrepancies/conflicts/gaps.

    Excludes narrative explanations, display ordering, and run-specific IDs so
    R-E can be verified strictly against R-D's ``facts_sha256``.
    """
    def map_spans(spans: list[SpanRef]) -> list[str]:
        return sorted({f"{ref_map.get(s.ref, s.ref)}:cp:{s.start}-{s.end}" for s in spans})

    accepted_facts = sorted(
        (
            dict(
                kind=f.kind,
                subject=f.subject,
                role=f.role,
                value=f.value,
                unit=f.unit,
                phase=f.phase,
                event_time=f.event_time,
                observed_at=f.observed_at,
                business_date=f.business_date,
                expiry_date=f.expiry_date,
                revision=f.revision,
                check_number=f.check_number,
                status=f.status,
                evidence=map_spans(f.evidence),
                rules=sorted(set(f.rule_ids)),
            )
            for f in facts
            if f.status in ("accepted", "local_only")
        ),
        key=lambda x: canonical_bytes(x),
    )
    accepted_links = sorted(
        (
            dict(
                from_id=l.from_id,
                to_id=l.to_id,
                relation=l.relation,
                status=l.status,
                reason=l.reason,
                evidence=map_spans(l.evidence),
                rules=sorted(set(l.rule_ids)),
                alternatives=sorted(set(l.alternatives)),
                missing_keys=sorted(set(l.missing_keys)),
            )
            for l in links
            if l.status in ("accepted", "local_only", "conflict")
        ),
        key=lambda x: canonical_bytes(x),
    )
    disc_rows = sorted(
        (
            dict(
                target_object=d.target_object,
                field=d.field,
                expected_value=d.expected_value,
                expected_origin=d.expected_origin,
                readback_value=d.readback_value,
                assertion_actual=d.assertion_actual,
                unit=d.unit,
                difference=d.difference,
                first_visible_at=d.first_visible_at,
                status=d.status,
                evidence=map_spans(d.evidence),
                rules=sorted(set(d.rule_ids)),
            )
            for d in discrepancies
        ),
        key=lambda x: canonical_bytes(x),
    )
    conflict_rows = sorted(
        (
            dict(
                kind=c.kind,
                subject=c.subject,
                role=c.role,
                value=c.value,
                phase=c.phase,
                evidence=map_spans(c.evidence),
                rules=sorted(set(c.rule_ids)),
            )
            for c in conflicts
        ),
        key=lambda x: canonical_bytes(x),
    )
    gap_rows = sorted(
        (
            dict(
                kind=g.kind,
                target=g.target,
                reason=g.reason,
                evidence=map_spans(g.evidence),
                rules=sorted(set(g.rule_ids)),
            )
            for g in gaps
        ),
        key=lambda x: canonical_bytes(x),
    )
    return canonical_digest(
        dict(
            version=CONTRACT_VERSION,
            facts=accepted_facts,
            links=accepted_links,
            discrepancies=disc_rows,
            conflicts=conflict_rows,
            gaps=gap_rows,
        )
    )
