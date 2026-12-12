# Delivery roadmap · v0.4

**Status · Draft** · [Review guide](../README.md) · [Map](../architecture/README.md) · [Working agreement](../../AGENTS.md)

Five delivery milestones share one evidence contract. The research track runs independently. The status column tracks delivery. The Draft label applies to the design. Only a recorded owner decision establishes acceptance.

| Milestone and HLD | Delivery status | Outcome to demonstrate | Next decision |
| --- | --- | --- | --- |
| [M0 · Technical Feasibility](M0.md) | Awaiting Acceptance | [Second-line review of 1170b2c](M0_REVIEW.md) | Record the offline scope decision. The site identity, source coverage and internal provider require separate evidence. |
| [M1 · Investigation Foundation](M1.md) | In Progress | [Merged offline baseline and optional integration probe](#delivery-evidence) | Resolve the remaining evidence and protected evaluation scope before full M1 acceptance. |
| [M2 · Read-only Pilot](M2.md) | Planned | Authorized RP evidence, recoverable processing, CI and a rollback drill | Can a bounded model be compared safely? |
| [M3 · Production Agent](M3.md) | Planned | A measured comparison, an operating decision and a reversible rollout plan | Enable for a defined scope, revise, or keep the workflow |
| [M4 · Domain Expansion](M4.md) | Planned | Versioned knowledge and isolated project and domain extensions | Which bindings and rules may be reused? |
| [Research Track](../research/README.md) | Parallel, unscheduled | Independent hypothesis, memory and evolution experiments | Reject, revise or propose a scoped change |

## Delivery evidence

Reconciled against [dev at e74f08c](https://github.com/SeaFoodKiller/RP-Analyzer/commit/e74f08c58247bd4a419b4a53e800756a0cf10d87) on 2026-12-12. Handoffs retain the status observed at delivery.

| Scope | Evidence on this revision | Decision still open |
| --- | --- | --- |
| M0 | [Second-line review](M0_REVIEW.md) supported offline development. A deployed BFF can assist navigation and analysis. | No owner acceptance record was located in that review. Verify authorized RP reads and actual child, retry and page coverage before M2. |
| M1.0–M1.2 and public R1 | [PR #1](https://github.com/SeaFoodKiller/RP-Analyzer/pull/1) includes the [public replay](M1_2_R1_HANDOFF.md) with 52/52 trials across 26 cases. | The [protected v1 result](M1_HANDOFF.md) remains 6/8 with no new R1 protected score. The separate R2 evidence-consistency work is outside this revision. |
| M1.3 and R1 | [PR #2](https://github.com/SeaFoodKiller/RP-Analyzer/pull/2) preserves the [output-limit failure](M1_3_HANDOFF.md) and [one successful R1 structured response](M1_3_R1_HANDOFF.md). [Independent checks](../evaluation/M1_3_R1_INDEPENDENT.md) include local Phoenix readback. | Semantic benefit, model stability and production integration remain unproven. |
| M1.4 | [Optional paired comparison](M1.md#optional-development-experiments) scoped for public synthetic logs. | Prepare the offline comparison separately. A live study requires its own frozen plan and authorization. No provider score is recorded here. |

## Dependencies

```mermaid
flowchart TD
    M0["M0 feasibility"] -->|Offline subset ready| M1["M1 offline baseline"]
    M0 --> Site["Authorized source and offline runtime verified"]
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

An untested internal model can remain disabled through M2. An untested BFF can stay disabled when an authorized RP API path meets the pilot contract. A synthetic dry run never satisfies the live evidence requirement. An M3 decision to retain the baseline can allow M4 after explicit owner acceptance of that disposition. If evidence for M3 is missing, record the gap and seek a scope decision. Never mark a skipped trial successful.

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
| [M2-DATA](M2.md#data-readiness) | Replay snapshots and a restricted, identifiable RP sample | Real attempt and child coverage, read scope, recovery inputs |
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
