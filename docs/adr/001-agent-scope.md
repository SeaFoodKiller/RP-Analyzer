# ADR-001 · One agent with multiple skills

**Status · Draft** · [Decision index](README.md) · [M3](../phases/M3.md)

## Context and proposal

An investigation shares a subject, evidence, permissions and budget. Start with a deterministic workflow. If exploration adds value, let one logical agent choose among multiple scoped skills inside that workflow. Independent runs can execute concurrently. The development and test agents in the [working agreement](../../AGENTS.md) operate outside the product runtime.

## Alternatives and consequences

A workflow alone remains the fallback and may suffice. A supervisor with specialist agents could separate objectives but would require coordination, shared evidence reconciliation and budget allocation. One controller simplifies tracing. Its context limit may constrain large investigations, so supply the smallest relevant evidence for each step.

## Validation and reconsideration

Compare scoped agent trials with the accepted workflow on the same tasks. Revisit multiple agents only for a measured bottleneck or independent permission boundary that simpler decomposition cannot address. Require a separate comparison including cost and conflicting conclusions.

Engineering reference — [Building effective agents](https://www.anthropic.com/research/building-effective-agents).
