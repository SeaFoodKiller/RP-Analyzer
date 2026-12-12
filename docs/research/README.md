# Research Track · v0.4

**Status · Draft** · [Roadmap](../phases/README.md) · [Independent evaluation](../evaluation/README.md) · [Change governance](../adr/003-governed-evolution.md)

## Purpose and prerequisites

Measure whether an advanced mechanism improves investigation quality or reduces human effort enough to justify maintenance and operational risk. Each study is optional. A negative or inconclusive result is publishable and never blocks M0–M4.

[M1](../phases/M1.md) supplies a deterministic baseline and controlled fixtures. [M2](../phases/M2.md) can supply approved, minimized experience references. Model experiments need a reproducible bounded comparator with the proposed [M3 controls](../phases/M3.md). It may be an isolated prototype. No production rollout is required.

## Data readiness

Assign an independent [Test Data Producer Agent](../evaluation/TEST_DATA_PRODUCER.md) to each study. The evaluator owns disjoint splits, target family counts and admission. Preserve the same frozen evidence and permissions within each pair. Do not admit a study when a required control or protected family is missing.

| Study | Producer supplies | Evaluator checks before running |
| --- | --- | --- |
| R1-DATA | Matched symptom pairs with different mechanisms, counterevidence, an unreachable check and a multi-cause case | Equal evidence and budgets in each arm, no hypothesis hints in task text |
| R2-DATA | Time-ordered history with recurring and novel families, stale or revoked records and cross-project collisions | Recall never sees a future event or a protected answer. Test both useful and misleading history. |
| R3-DATA | Development feedback, unchanged regression cases, fresh holdout families and an intentionally harmful change | Holdouts excluded from optimization. Reject a contaminated split and generate a fresh revision. |

A blocked study stays inconclusive. It never blocks an unrelated delivery milestone.

## Experiment design

```mermaid
flowchart TD
    Dev["Development fixtures or reviewed feedback"] --> Candidate["One versioned change"]
    Holdout["Independent frozen tasks"] --> Pair["Matched trials"]
    Baseline["Pinned control"] --> Pair
    Candidate --> Pair
    Pair --> Grade["Blind grading and cost comparison"]
    Grade --> Decision{"Evidence sufficient?"}
    Decision -->|No| Archive["Record negative or inconclusive result"]
    Decision -->|Yes| Proposal["Propose scoped change and rollback"]
    Proposal --> Review["Architect review and owner decision"]
```

Before each study record the question, change, comparator, eligible population, split, versions, budget, primary metric, safety checks, trial count and decision rule. Apply the [comparison protocol](../evaluation/README.md#comparison-protocol). A failed control, contaminated split or underpowered sample requires a new study or an inconclusive result.

## R1 Explicit hypothesis state

**Question.** Does maintaining competing explanations across steps prevent premature diagnosis beyond a conditional workflow and a bounded [ReAct](https://arxiv.org/abs/2210.03629) loop?

- Use the workflow as a practical reference. Compare the same bounded agent **without and with** a structured list of candidate mechanisms, required evidence, supporting and contradicting references and open checks. Hold model, evidence access, tools, budget and grading fixed. Charge the extra context and calls.
- Include identical signatures with opposing causes, misleading early evidence, an unavailable decisive check and a case with two contributing faults. A report may contain an open hypothesis in every arm.
- Measure correct supported mechanisms, missed counterevidence, false confirmations, needless abstentions, latency and reviewer effort. Adopt explicit state only if the paired change adds value over the simpler agent. Remove it by switching to the pinned control.

## R2 Scoped memory

**Question.** Can reviewed experience prioritize useful checks for recurring failures without biasing new cases?

- Compare no recall with permission-filtered retrieval of a small, fixed set of reviewed hints. Start with exact metadata. Evaluate a native LangGraph store if it satisfies isolation and retention needs. Keep single-run checkpoints separate from cross-run experience.
- Each hint requires origin, review status, authorized project and environment, applicable versions, validity interval, source references and revocation state. Recheck authorization at retrieval. Expired, conflicting or inaccessible hints cannot enter context. Recall cannot verify a current fact.
- Split by time and failure family. Include a recurring issue, a fixed issue that reappears with another cause, a misleading near-match and a cross-project collision. Compare time to decisive evidence, wrong attribution on novel cases and denied recall attempts. Any leakage blocks promotion. Disable retrieval and invalidate affected entries on rollback.

## R3 Governed self-evolution

**Question.** Can independently reviewed outcomes improve a specific skill or rule-selection procedure without harming established cases?

- Develop one candidate change from reviewed successes and failures in the development partition. Keep a diff, scope, source references, rationale and rollback version. Compare the frozen application with and without the change. Disable unrelated recall or hold it constant.
- Test the established regression suite and fresh failure families. Check gains, losses, coverage, reviewer time, cost and new permissions. Test a deliberately harmful candidate to prove the admission process can reject it.
- A candidate cannot rewrite authoritative business specifications, alter its own grader, approve itself or modify a live run. Any change to a domain rule needs domain authority review. Revert by withdrawing the candidate version and restoring the previous approved binding.

## Production admission

Keep development, protected evaluation and runtime data separate. An independent evaluator records paired outcomes, uncertainty, regressions and limitations. Do not tune on a failed protected case and then count that same case as fresh evidence.

Submit a scoped [ADR](../adr/README.md) only when the preregistered benefit holds and safety, operational cost, isolation and rollback checks pass. The architect reviews the evidence and the owner decides whether to admit a version into a future delivery scope. A separate authorized release is needed to activate it. Unapproved candidates remain isolated.

## Open questions

How much reviewer effort is saved per correctly resolved case? Which families justify extra state? Are available historical labels reliable enough for recall or improvement? Reassess when new evidence changes the answer. No production component depends on a positive result.
