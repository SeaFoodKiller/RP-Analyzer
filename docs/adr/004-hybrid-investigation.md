# ADR-004 · Hybrid investigation

**Status · Draft** · [Decision index](README.md) · [Investigation flow](../architecture/README.md#investigation-flow)

## Context and proposal

Separate three decisions. Control flow may be a conditional workflow or a bounded agent. A skill supplies the method for the selected check. A study may track explicit competing hypotheses across steps. Every combination must pass the same evidence and publication checks.

## Alternatives and consequences

A dedicated engine for each reasoning style would duplicate policy and state. A model on every task adds cost to known checks. A workflow alone may stop too soon on novel cases. Begin with a single graph and explicit limits. This requires a clear handoff when a feasible check still exists.

## Validation and reconsideration

Establish the workflow in [M1](../phases/M1.md). Compare bounded exploration in [M3](../phases/M3.md). Run [R1](../research/README.md#r1-explicit-hypothesis-state) to isolate the effect of explicit hypothesis tracking. Keep each addition disabled unless its own comparison justifies it.

Engineering references — [Workflows and agents](https://docs.langchain.com/oss/python/langgraph/workflows-agents) and [ReAct](https://arxiv.org/abs/2210.03629).
