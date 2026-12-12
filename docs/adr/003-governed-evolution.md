# ADR-003 · Governed evolution

**Status · Draft** · [Decision index](README.md) · [Research track](../research/README.md)

## Context and proposal

An investigation can produce useful experience and incorrect guesses in the same report. Capture [minimal per-run records](../phases/M1.md#experience-capture). Keep checkpoints for recovery, approved knowledge for rules, and reviewed hints for potential future recall. Derive candidate changes offline. Pin a version only after independent assessment, domain review where applicable and explicit owner approval for its scope.

## Alternatives and consequences

Discarding all outcomes makes later evaluation hard to reproduce. Automatic learning from every run risks reinforcing mistakes and leaking information. A review process slows adoption and requires retention limits, provenance and a way to revoke experience. No online memory service is needed for M1.

## Validation and reconsideration

Study recall and skill changes separately. Test stale hints, revoked access, misleading similarities and harmful updates. Require rollback and evidence of improvement on new cases. If consent, reliability or operational benefit is insufficient, keep recall disabled and retain only authorized audit records.

Engineering references — [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence) and [long-term memory](https://docs.langchain.com/oss/python/langchain/long-term-memory).
