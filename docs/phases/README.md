# Delivery roadmap · v0.4

**Status · Draft** · [Review guide](../README.md) · [Map](../architecture/README.md) · [Working agreement](../../AGENTS.md)

Five delivery milestones share one evidence contract. The research track runs independently. The sequence below is proposed. A planned milestone has no implied start or acceptance date.

| Milestone and HLD | Delivery status | Outcome to demonstrate | Next decision |
| --- | --- | --- | --- |
| [M0 · Technical Feasibility](M0.md) | [Offline subset accepted](M1_HANDOFF.md#scope-and-revisions) | [Second-line review of 1170b2c](M0_REVIEW.md) | Live and provider gaps remain open. |
| [M1 · Investigation Foundation](M1.md) | In Progress | [M1-FIX-01 handoff](M1_FIX_01_HANDOFF.md) and [independent evaluation](../evaluation/M1_FIX_01_INDEPENDENT.md) | Core awaits second-line review. Public 52/52, same-group P.2-R1 8/8. Paired research remains inconclusive. |
| [M2 · Read-only Pilot](M2.md) | Planned | Authorized RP evidence, recoverable processing, CI and a rollback drill | Can a bounded model be compared safely? |
| [M3 · Production Agent](M3.md) | Planned | A measured comparison, an operating decision and a reversible rollout plan | Enable for a defined scope, revise, or keep the workflow |
| [M4 · Domain Expansion](M4.md) | Planned | Versioned knowledge and isolated project and domain extensions | Which bindings and rules may be reused? |
| [Research Track](../research/README.md) | Parallel, unscheduled | Independent hypothesis, memory and evolution experiments | Reject, revise or propose a scoped change |

## M2 work orders

Use the [detailed pilot brief](M2_TASKS.md) for M2.0, M2-DATA, M2.1, M2.2, M2-EVAL and M2.3. Each work order includes a [Phoenix walkthrough](../evaluation/M2_PHOENIX.md#walkthrough-format). The pilot investigates failures deterministically. A separate quality job evaluates the resulting reports.

## Dependencies

```mermaid
flowchart TD
    M0["M0 feasibility"] -->|Offline subset ready| M1["M1 offline baseline"]
    M0 --> Site["Authorized source and internal runtime verified"]
    M1 --> M2["M2 read-only pilot"]
    Site --> M2
    M2 --> M3["M3 agent comparison"]
    M3 --> Choice{"Owner rollout decision"}
    Choice -->|Scoped enablement| Agent["Bounded agent with fallback"]
    Choice -->|Keep baseline| Base["Deterministic workflow"]
    Agent --> M4["M4 domain expansion"]
    Base --> M4
    M1 -.-> Research["Independent research"]
    M2 -.-> Research
    Research --> Proposal["Evidence for a separate decision"]
```

The [M1 sequence](M1.md#delivery-sequence) requires M1.0–M1.2. The optional M1.3–M1.4 experiments test local tracing and the incremental value of a Gemini proposal on synthetic inputs. They do not gate M2 or replace M3.

M2 uses the RP API for evidence. BFF navigation and summaries are optional. The [M2 shadow judge](../evaluation/M2_PHOENIX.md) is a development experiment. A company model can remain unverified and disabled through M2. A successful judge call does not qualify an investigation provider for M3. A synthetic dry run never satisfies the live evidence requirement. An M3 decision to retain the baseline can allow M4 after explicit owner acceptance of that disposition. If evidence for M3 is missing, record the gap and seek a scope decision. Never mark a skipped trial successful.

## Status and authority

| Record | Lifecycle | Authority |
| --- | --- | --- |
| Design, including ADRs | Draft → Reviewed → Approved → Superseded | Lead architect records review. The project owner approves a specific revision. A replacement links the superseded record. |
| Delivery | Planned → Ready → In Progress → In Review → Awaiting Acceptance → Accepted | Lead architect records readiness and recommendation. Only the project owner accepts. |
| Experiment | Proposed → Running → Evaluated → Closed | Record positive, negative and inconclusive results. Production adoption requires a separate decision. |

Keep drafts editable. Return a design for revision after material changes. A phase sent back for fixes returns to In Progress and needs evidence for the new revision. A block, rejection or exception belongs in the phase handoff with its owner and impact. Acceptance never implicitly merges or deploys a change.

## Phase brief

Before work starts, the architect identifies the approved design scope, base revision, first-line roles, deliverables, explicit exclusions, interfaces, test data boundary, pass criteria, unresolved dependencies and rollback. Set numeric targets and trial counts before inspecting results whenever they determine promotion. Future HLDs describe design constraints only.

## Test data before execution

Start an independent [Test Data Producer Agent](../evaluation/TEST_DATA_PRODUCER.md) in parallel with implementation for every phase and research study. Assign the evaluator separately. Include the data brief, output revision, independent check and repair owner in the task plan. A missing protected or live asset blocks that claim while public regressions continue.

| Work order | Producer delivers | Independent tester verifies |
| --- | --- | --- |
| [M1-DATA](M1.md#data-readiness) | Neutral attempt cases, separate clearing examples, novel protected inputs | Cold replay, mechanism pairs, intentional gaps, no answer access |
| [M2-DATA](M2_TASKS.md#m2-data-independent-inputs) | Recovery sequences, restricted RP sample and public judge calibration inputs | Retry, child and page coverage, failure inputs and independent human labels |
| [M3-DATA](M3.md#data-readiness) | Frozen workload, paired eligible subset and provider failure controls | Identical evidence, assigned arms and repetition counts |
| [M4-DATA](M4.md#data-readiness) | Project collision pairs, knowledge revisions and second pack | Isolation, rule dates and original regression retention |
| [R1–R3-DATA](../research/README.md#data-readiness) | Independent study splits and harmful counterexamples | Leakage checks, replay parity and fresh holdouts |

## Handoff and review

| Record | Required content |
| --- | --- |
| First-line implementation | Task IDs, candidate commit, diff scope, commands, environment, results, rollback and limitations |
| First-line test data | Producer identity, plan and generator revisions, input digest, family counts, regeneration command, provenance and blocked lanes |
| First-line independent testing | Contract-derived cases, negative controls, evidence references, failures, skips and counts |
| Second-line review | Reproduced checks, architecture deviations, [ADRs](../adr/README.md), unresolved risks and recommendation on that commit |
| Third-line decision | Owner, date, revision, accepted scope or requested changes, residual risks and follow-up owners |

Keep private evidence in the authorized environment. Reference it by opaque ID. Link each handoff from the applicable HLD when available. The M0 handoff remains pinned to its candidate revision in the second-line review.
