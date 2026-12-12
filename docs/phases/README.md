# Delivery roadmap · v0.4

**Status · Draft** · [Review guide](../README.md) · [Map](../architecture/README.md) · [Working agreement](../../AGENTS.md)

Five delivery milestones share one evidence contract. The research track runs independently. The sequence below is proposed. A planned milestone has no implied start or acceptance date.

| Milestone and HLD | Delivery status | Outcome to demonstrate | Next decision |
| --- | --- | --- | --- |
| [M0 · Technical Feasibility](M0.md) | Planned | A reproducible compatibility matrix and one scoped synthetic failure | Can the offline foundation start? Which site capabilities remain blocked? |
| [M1 · Investigation Foundation](M1.md) | Planned | A deterministic LangGraph baseline with claim verification and blind grading | Is the evidence contract ready for a restricted pilot? |
| [M2 · Read-only Pilot](M2.md) | Planned | Authorized RP evidence, recoverable processing, CI and a rollback drill | Can a bounded model be compared safely? |
| [M3 · Production Agent](M3.md) | Planned | A measured comparison, an operating decision and a reversible rollout plan | Enable for a defined scope, revise, or keep the workflow |
| [M4 · Domain Expansion](M4.md) | Planned | Versioned knowledge and isolated project and domain extensions | Which bindings and rules may be reused? |
| [Research Track](../research/README.md) | Parallel, unscheduled | Independent hypothesis, memory and evolution experiments | Reject, revise or propose a scoped change |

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

## Handoff and review

| Record | Required content |
| --- | --- |
| First-line implementation | Task IDs, candidate commit, diff scope, commands, environment, results, rollback and limitations |
| First-line independent testing | Contract-derived cases, negative controls, evidence references, failures, skips and counts |
| Second-line review | Reproduced checks, architecture deviations, [ADRs](../adr/README.md), unresolved risks and recommendation on that commit |
| Third-line decision | Owner, date, revision, accepted scope or requested changes, residual risks and follow-up owners |

Keep private evidence in the authorized environment. Reference it by opaque ID. Link each handoff from the applicable HLD when available. This baseline records no completed handoffs.
