# ADR-005 · Deterministic strategy routing

**Status · Draft** · [Decision index](README.md) · [Routing contract](../phases/M1.md#routing-contract)

## Context and proposal

A failure signature can match several checks and still leave the cause unknown. A resolver filters descriptors, a deterministic function selects one feasible plan or stops, a context builder prepares the observations, and the executor validates and performs permitted operations. The verifier decides each claim. Return structured reason codes and retain the policy revision.

## Alternatives and consequences

A fixed pipeline can waste calls once the question is answered. A learned router needs representative labels, monitoring and a safe fallback. Routing inside prompts makes the decision harder to reproduce. A small function is testable but its ordering can create systematic blind spots.

## Validation and reconsideration

Test ties, conflicts, missing evidence, repeated unchanged inputs, revocation and exhausted limits. Measure the end result and cost against the same application with a fixed policy. If only one plan is viable, use a direct branch. Reconsider a more complex selector only after a measurable, recurring error class remains.
