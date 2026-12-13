# ADR-006 · Framework and runtime reuse

**Status · Draft** · [Decision index](README.md) · [M0](../phases/M0.md) · [M2](../phases/M2.md)

## Context and proposal

Production maintainability takes priority over rebuilding orchestration for learning. Use a single Python application and evaluate LangGraph as the workflow runtime, compatible LangChain integrations for model calls, and a native PostgreSQL checkpointer for the pilot. Keep durable request admission and report identity under application control. Development labs can keep their direct Gemini client. Internal profiles permit only approved internal providers.

For [M2.0](../phases/M2_TASKS.md#m20-runtime-and-access), use the existing RP PostgreSQL instance with a dedicated Analyzer database and role. Verify a separate schema only if a database cannot be provisioned. Application migrations and checkpointer tables stay inside that boundary. Obtain RP evidence through the API. The company build may use the approved internal pip index with public fallback disabled. Test isolated replay separately from package installation.

## Alternatives and consequences

A handwritten loop offers control but transfers scheduling and recovery maintenance to this project. A generic coding harness would need an additional enforcement layer for the evidence and publication contracts. The proposed dependencies introduce offline packaging, version compatibility and migration risk. The [current manifest](../../pyproject.toml) does not establish runtime readiness.

## Validation and reconsideration

Prove installation on each target, typed model behavior, deterministic replay, recovery before the first checkpoint and deduplicated publication. If a provider integration fails a needed contract, isolate a thin adapter. If a framework or persistence dependency fails offline or recovery checks, revisit that dependency before adoption. Record exact versions in the experiment manifest.

Engineering references — [LangGraph workflows](https://docs.langchain.com/oss/python/langgraph/workflows-agents), [persistence](https://docs.langchain.com/oss/python/langgraph/persistence) and [LangChain models](https://docs.langchain.com/oss/python/langchain/models).
