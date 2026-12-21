"""M3.2-R log-based business investigation package.

Explicit opt-in LAB workflow for Give-Up investigation and controlled model
ablation (R-S, R-B, R-C, R-D0, R-D, R-E). Default M3.0 service behavior is
unaffected unless explicitly configured for environment ``m32r``.
"""

from .contracts import (
    CONTRACT_VERSION,
    ContextFragment,
    Discrepancy,
    ExplanationProposal,
    FieldObservation,
    GapItem,
    HypothesisItem,
    InvestigationContext,
    InvestigationResult,
    ProposalBundle,
    ProposedEvent,
    ProposedLink,
    SpanRef,
    StudyArm,
    VerifiedFact,
    VerifiedLink,
    canonical_bytes,
    canonical_digest,
    normalize_newlines,
)

__all__ = [
    "CONTRACT_VERSION",
    "ContextFragment",
    "Discrepancy",
    "ExplanationProposal",
    "FieldObservation",
    "GapItem",
    "HypothesisItem",
    "InvestigationContext",
    "InvestigationResult",
    "ProposalBundle",
    "ProposedEvent",
    "ProposedLink",
    "SpanRef",
    "StudyArm",
    "VerifiedFact",
    "VerifiedLink",
    "canonical_bytes",
    "canonical_digest",
    "normalize_newlines",
]
