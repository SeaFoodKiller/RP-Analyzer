# Delivery roadmap · v0.4

**Status · Draft** · [Review guide](../README.md) · [Map](../architecture/README.md) · [Working agreement](../../AGENTS.md)

Five delivery milestones share one evidence contract. The research track runs independently. The status column tracks delivery. The Draft label applies to the design. A planned milestone has no implied start date.

| Milestone and HLD | Delivery status | Outcome to demonstrate | Next decision |
| --- | --- | --- | --- |
| [M0 · Technical Feasibility](M0.md) | [Offline subset accepted](M1_HANDOFF.md#scope-and-revisions) | [Second-line review of 1170b2c](M0_REVIEW.md) | Live and provider gaps remain open. |
| [M1 · Investigation Foundation](M1.md) | [Accepted · offline Core](M1_REVIEW.md) | Reproduce the verified report and independent grade on public synthetic inputs. | Track the remaining [recovery gap](TECHNICAL_DEBT.md#open-engineering-items) in M2.2. The paired study remains inconclusive. |
| [M2 · Investigation Core & Evaluation Readiness](M2.md) | In Progress | Recovery, evaluation integrity and two Analyzer CI jobs | Which core and evaluation capabilities are verified? Review [carryover](TECHNICAL_DEBT.md#m2-carryover) separately. |
| [M3.0 · Local service](M3_0_SERVICE.md) | [Local integration approved](M3_0_REVIEW.md) | One durable failure investigation shared across authorized callers | Ordinary RP access and deployment readiness remain open. |
| [M3.1 · Clearing test logs](M3_1_HANDOFF.md) | In Review | Reconstruct an original failure from authorized logs and measure Gemini on paired synthetic evidence | Architecture Review and Owner decision. Model access remains off by default. |
| [M3.1-FIX and M3.2 · Clearing semantics](M3_1_FIX_M3_2_HANDOFF.md) | In Progress | Second-line review requested revisions to evidence binding and reporting | Recheck F03, F04, D04 and D05. Keep disabled pending new evidence and owner decision. |
| [M3.2 supplement · Five strategies](M3_2_SUPPLEMENT.md) | In Review | Separate Python reconstruction, rule eligibility and model-visible knowledge with paired reports | Preserve the [application boundary](../architecture/M32_SUPPLEMENT.md) and [independent scores](../evaluation/M3_2_SUPPLEMENT.md) as exploratory evidence. Owner decision pending. |
| [M3.2-R · Give-Up from logs](M3_2_R_HANDOFF.md) | In Review | Investigate one result-trade discrepancy from readable logs with a fixed workflow (`E03–E05/O01–O02/F03/F04/D05/V01–V02 PASS`; `E06/D04 FAIL`) | Second-line Architecture Review and Owner scope decision (`T2` fixes required; keep disabled by default; see [independent report](../evaluation/M3_2_R_INDEPENDENT.md)). |
| [M3.3 · Knowledge and evidence tools](M3.md#m3-delivery-sequence) | Planned | Fill a named gap with applicable rules and authorized historical evidence | Which gaps can a read resolve? |
| [M3.4 · Investigation skills](M3.md#m3-delivery-sequence) | Planned | Reuse a verified check and test business attribution | Are the inputs and causal evidence sufficient? |
| [M3.5 · Bounded agent](M3.md#architecture) | Planned | Choose an authorized next action or stop | Is the policy ready for a paired comparison? |
| [M3.6 · Production evaluation](M3.md#comparison-and-production-decision) | Planned | A measured comparison, an operating decision and a reversible rollout plan | Enable for a defined scope, revise, or keep the workflow |
| [M4 · Domain Expansion](M4.md) | Planned | Versioned knowledge and isolated project and domain extensions | Which bindings and rules may be reused? |
| [Research Track](../research/README.md) | Parallel, unscheduled | Independent hypothesis, memory and evolution experiments | Reject, revise or propose a scoped change |

## Delivery evidence

Handoffs record the status at the time of each run. Use the decisions below for current scope.

| Scope | Evidence | Limit |
| --- | --- | --- |
| M0 | [Historical probes](M0_HANDOFF.md) and [compatibility results](M0_COMPATIBILITY.md) at `1170b2c` | Retained for reference. Verify [source and access gaps](M0_REVIEW.md#limits-and-handoff) at the site. |
| M1.0–M1.2 | [Initial baseline](https://github.com/SeaFoodKiller/RP-Analyzer/pull/1) through [FIX-02](M1_FIX_02_HANDOFF.md). The owner accepted the offline scope at `f6eb401` on 2026-12-13. | [Acceptance limits](M1_REVIEW.md) include the revision of the protected regression and required checks before durable recovery. |
| M1.3 | [Integration probes](https://github.com/SeaFoodKiller/RP-Analyzer/pull/2) and [independent readback](../evaluation/M1_3_R1_INDEPENDENT.md) | The first output-limit failure and one successful structured response establish no reliability estimate. |
| M1.4 | [Interrupted paired study](M1_CLOSE_02_HANDOFF.md) and [supplemental batch](../evaluation/M1_FIX_01_INDEPENDENT.md) | 191/192 verified sender receipts. INCONCLUSIVE. No production routing decision. |
| M2.0–M2.1 | [PR #4](https://github.com/SeaFoodKiller/RP-Analyzer/pull/4) integrated local runtime probes, read-only investigations, Phoenix evaluation and [FIX-01](M2_1_FIX_01_HANDOFF.md) at `370436b`. | [Technical debt and site checks](TECHNICAL_DEBT.md) track the recovery prerequisite and deferred reader issues. |
| M2.2 and M2-EVAL | [FIX-03 follow-up](M2_2_FIX_03_HANDOFF.md), [independent checks](../evaluation/M2_2_FIX_03_INDEPENDENT.md) and [FIX-02 history](M2_2_FIX_02_M2_EVAL_HANDOFF.md) | Changes requested after FIX-03. [FIX-04](M2_TASKS.md#fix-04-recovery-and-evaluation) and M2.3-A/B now have a local candidate. Judge off. Owner acceptance pending. |
| M2 closeout | [Second-line follow-up](M2_L2_HANDOFF.md) and [independent checks](../evaluation/M2_L2_INDEPENDENT.md) at `c4c16d4`. [Original handoff](M2_CLOSEOUT_HANDOFF.md) at `505c1ae`. | Both P2 fixes await review. GitLab Runner verification is blocked. Integrated pilot deferred. |
| M3.0 | [Joint handoff](M3_0_HANDOFF.md) and [independent evaluation](../evaluation/M3_0_INDEPENDENT.md) at `884077e`. [Second-line review](M3_0_REVIEW.md). | Local service only. RP recovery used the explicitly authorized S1 administrator exception. Ordinary project reader and stress limits remain open. |

## M2 work orders

The [2026-12-19 scope decision](../adr/010-analyzer-service-boundary.md) moves the service and integrated site trial out of M2. Use the [current work orders](M2_TASKS.md) for M2.0, M2-DATA, M2.1, M2.2, M2-EVAL and M2.3. Each work order includes a [Phoenix walkthrough](../evaluation/M2_PHOENIX.md#walkthrough-format). The core investigates failures deterministically. A separate quality job evaluates the resulting reports.

## Dependencies

```mermaid
flowchart TD
    M0["M0 feasibility"] -->|Offline subset ready| M1["M1 offline baseline"]
    M0 --> Site["Authorized source and internal runtime verified"]
    M1 --> M2["M2 core and evaluation"]
    Site --> Pilot["Deferred integrated pilot"]
    M2 -->|Separate start decision| Service["M3.0 service integration"]
    Service --> Pilot
    Service --> Logs["M3.1 and M3.2 evidence"]
    Logs --> Slice["M3.2-R Give-Up from logs"]
    Slice --> Tools["M3.3 rules and evidence tools"]
    Tools --> Skills["M3.4 investigation skills"]
    Skills --> Policy["M3.5 bounded agent"]
    Policy --> M3["M3.6 policy comparison"]
    Pilot -->|Required for site rollout| Live["Site enablement"]
    Agent --> Live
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

M2 uses the RP API for evidence. BFF navigation and summaries are optional. The [M2 shadow judge](../evaluation/M2_PHOENIX.md) is a development experiment. A company model can remain unverified and disabled through M2. A successful judge call does not qualify an investigation provider for M3. A synthetic dry run never satisfies the deferred live pilot requirement. No site rollout follows solely from an offline comparison. An M3 decision to retain the baseline can allow M4 after explicit owner acceptance of that disposition. If evidence for M3 is missing, record the gap and seek a scope decision. Never mark a skipped trial successful.

## Status and authority

| Record | Lifecycle | Authority |
| --- | --- | --- |
| Design, including ADRs | Draft → Reviewed → Approved → Superseded | Lead architect records review. The project owner approves a specific revision. A replacement links the superseded record. |
| Delivery | Planned → Ready → In Progress → In Review → Awaiting Acceptance → Accepted | Lead architect records readiness and recommendation. Only the project owner accepts. |
| Experiment | Proposed → Running → Evaluated → Closed | Record positive, negative and inconclusive results. Production adoption requires a separate decision. |

Keep drafts editable. Return a design for revision after material changes. A phase sent back for fixes returns to In Progress and needs evidence for the new revision. A block, rejection or exception belongs in the phase handoff with its owner and impact. Acceptance never implicitly merges or deploys a change.

## Phase brief

Before work starts, the architect identifies the approved design scope, base revision, first-line roles, deliverables, explicit exclusions, interfaces, test data boundary, pass criteria, unresolved dependencies and rollback. Set numeric targets and trial counts before inspecting results whenever they determine promotion. Link the [independent test design principle](../../AGENTS.md#independent-test-design) in each task brief. Future HLDs describe design constraints only.

## Test data before execution

Start an independent [Test Data Producer Agent](../evaluation/TEST_DATA_PRODUCER.md) in parallel with implementation for every phase and research study. Assign the evaluator separately. Include the data brief, output revision, independent check and repair owner in the task plan. A missing protected or live asset blocks that claim while public regressions continue.

| Work order | Producer delivers | Independent tester verifies |
| --- | --- | --- |
| [M1-DATA](M1.md#data-readiness) | Neutral attempt cases, separate clearing examples, novel protected inputs | Cold replay, mechanism pairs, intentional gaps, no answer access |
| [M2-DATA](M2_TASKS.md#m2-data-independent-inputs) | Recovery sequences, restricted RP sample and public judge calibration inputs | Retry, child and page coverage, failure inputs and independent human labels |
| [M3.2-R inputs](M3_2_R.md#independent-evaluation) | Matched Give-Up attempts with natural wording, missing evidence and field changes | Replay, event-level separation, reference independence and positive and negative controls |
| [M3-DATA](M3.md#data-readiness) | Frozen workload, paired eligible subset and provider failure controls | Identical evidence, assigned arms and repetition counts |
| [M4-DATA](M4.md#data-readiness) | Project collision pairs, knowledge revisions and second pack | Isolation, rule dates and original regression retention |
| [R1–R3-DATA](../research/README.md#data-readiness) | Independent study splits and harmful counterexamples | Leakage checks, replay parity and fresh holdouts |

## Handoff and review

| Record | Required content |
| --- | --- |
| First-line implementation | Task IDs, candidate commit, diff scope, commands, environment, results, rollback and limitations |
| First-line test data | Producer identity, plan and generator revisions, input digest, family counts, regeneration command, provenance and blocked lanes |
| First-line independent testing | Contract-derived cases, negative controls, evidence references, failures, skips, counts and remaining coverage risks |
| Second-line review | Reproduced checks, architecture deviations, [ADRs](../adr/README.md), unresolved risks and recommendation on that commit |
| Third-line decision | Owner, date, revision, accepted scope or requested changes, residual risks and follow-up owners |

Keep private evidence in the authorized environment. Reference it by opaque ID. Link each handoff from the applicable HLD when available. The M0 handoff remains pinned to its candidate revision in the second-line review.
