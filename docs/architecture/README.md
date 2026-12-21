# Architecture map · v0.4

**Status · Draft** · [Review guide](../README.md) · [Principles](principles.md) · [Decision records](../adr/README.md)

This map describes the target design. The [M1 workflow](../../src/rp_analyzer_agent/investigation/__init__.py) uses deterministic LangGraph routing, [scoped reads](../../src/rp_analyzer_agent/investigation/execution.py) and [claim verification](../../src/rp_analyzer_agent/investigation/verification.py) on synthetic inputs. The [delivery evidence](../phases/README.md#delivery-evidence) identifies the tested revisions and the limits of the [revised M2 scope](../phases/M2_TASKS.md).

The [M1.3 probes](../../test/rp_analyzer_quality/evals/experiments/m13/README.md) tested Phoenix export and a separate Gemini request. The offline workflow runs independently of both. [M2.1](../phases/M2_1_HANDOFF.md) demonstrated read-only RP access on local synthetic records and a Phoenix experiment comparison. The [FIX-03 candidate](../phases/M2_2_FIX_03_HANDOFF.md) exercised PostgreSQL recovery against simulated RP. The [M3.0 local exercise](../phases/M3_0_HANDOFF.md) combines live S1 with recovery under an administrator exception. Ordinary readers, site deployment and model use remain unverified.

The [M1 design](../phases/M1.md) defines the offline baseline. [M2](../phases/M2.md) adds authorized sources, recovery and [Phoenix experiments](../evaluation/M2_PHOENIX.md). [M3](../phases/M3.md) tests whether to enable bounded exploration. [M4](../phases/M4.md) tests portability. The [research track](../research/README.md) runs independently.

| Role | Start here | Review question |
| --- | --- | --- |
| Integration and domain engineers | [System context](#system-context) | Which component owns the data, permissions and domain rule? |
| Application engineers | [Investigation flow](#investigation-flow) | Who selects the next action, and what can reach the report? |
| Test and evaluation engineers | [Independent evaluation](#independent-evaluation) | What evidence could the candidate obtain, and how is it scored? |
| Architect and project owner | [Change control](#change-control) | Which revision was reviewed, which risks remain and who accepts it? |

## System context

One Python application owns an investigation. The boxes below describe responsibilities inside and around it. Solid arrows show the [target service boundary](../adr/010-analyzer-service-boundary.md) and read-only investigation path. Dashed arrows show optional integrations or later work. Integration and storage choices still need validation.

```mermaid
flowchart TD
    Trigger["External caller"] --> API["Analyzer Service · local M3.0"] --> Intake["Authorize and deduplicate"]
    Profile["Project profile and policy"] --> Intake
    Intake --> Queue["PostgreSQL admission and lease"] --> Worker["Independent worker"] --> Graph["LangGraph investigation"]
    Cap["Shared skills and domain pack"] --> Graph
    Graph --> Tools["Authorized read-only tools"]
    Tools --> RP["ReportPortal API evidence"]
    Tools -.-> BFF["Optional BFF analysis and navigation"]
    Tools --> Sources["Versioned specs and snapshots"]
    Graph -.-> Model["M3 investigation model adapter"]
    Graph --> Save["Analyzer checkpoints in PostgreSQL"]
    Graph --> Result["Verified findings and open questions"]
    Result --> Record["Investigation record and report"]
```

Each request identifies the goal, subject, evidence cutoff and permitted scope. Pin the capability versions at admission. Recheck current permissions when reading evidence, resuming a run or displaying a report. Keep the acceptance of a request and the published result in application records so a retry can recover even if the first checkpoint was never saved.

The pilot reuses the RP PostgreSQL instance with a separate Analyzer database and role, subject to [isolation and recovery checks](../phases/M2_TASKS.md#m20-runtime-and-access). No investigation reads RP business tables directly. The offline baseline uses synthetic evidence. Local Gemini is opt-in for synthetic or explicitly approved inputs. The internal profile must never fall back to an external provider. Model failure leaves the deterministic checks available.

| Application area | Responsibility |
| --- | --- |
| [Contracts](../../src/rp_analyzer_agent/contracts/) | Investigation scope, typed tool outcomes, evidence, claims and reports |
| [Investigation](../../src/rp_analyzer_agent/investigation/) | Graph state, routing, context assembly, verification and reporting |
| [Shared skills](../../src/rp_analyzer_agent/shared/skills/) | Reusable procedures such as [regression comparison](../../src/rp_analyzer_agent/shared/skills/regression/) |
| [Clearing pack](../../src/rp_analyzer_agent/domains/clearing/) | Domain-specific checks, applicable rules and [settlement validation](../../src/rp_analyzer_agent/domains/clearing/skills/settlement/) |
| [Model adapters](../../src/rp_analyzer_agent/adapters/models/) | Local Gemini and approved internal providers |
| [ReportPortal adapter](../../src/rp_analyzer_agent/adapters/reportportal/) | Read-only evidence retrieval and normalization |
| [Persistence](../../src/rp_analyzer_agent/adapters/persistence/) | Graph checkpoints, investigation records and published results |

## Investigation flow

The deterministic workflow is the M1 baseline. A single bounded agent using multiple skills is an M3 candidate. Enable that path only if independent evaluation shows added value. Both paths share investigation state, tool permissions, evidence contracts and one total budget. A separate experiment determines whether maintaining explicit hypotheses across steps improves results.

```mermaid
flowchart TD
    Pre["Scope the attempt and inspect evidence"] --> Resolve["Capability Resolver"]
    Resolve --> Route{"Strategy Router"}
    Route -->|Known check| Flow["Conditional workflow"]
    Route -->|Eligible exploration| Context["Context Builder"]
    Context --> Agent["Bounded agent"]
    Flow --> Check["Check permissions and budget"]
    Agent --> Check
    Check --> Evidence["Record tool results and gaps"]
    Evidence --> Verify["Claim-level verification"]
    Verify --> Next{"Continue?"}
    Next -->|Yes| Resolve
    Next -->|No| Report["Report verified facts and limits"]
    Route -->|No feasible plan| Report
```

- **Resolver and router.** The resolver filters skills by applicability and permission using the project profile, domain pack and available evidence. The router is a deterministic function. Given the eligible plans, evidence gaps and remaining budget, it selects the simplest sufficient plan or stops with a reason. A stop preserves previously verified claims and cannot publish new unverified claims as facts.
- **Context and tools.** The builder supplies relevant observations, contrary evidence and gaps. Tool routing maps an allowed operation to its adapter. Each external call passes through the same authorization and budget checks. A denied, timed-out or partial read cannot establish absence.
- **Verification and stopping.** The core checks identity, scope and provenance. Domain validators check rule applicability and calculations. Continue only while a permitted, untried check could change a judgment. Record the stop reason separately from the root cause.

### Worked example · settlement mismatch

Assume a synthetic assertion with expected 125450.00 and actual 125400.00. The independent calculation also returns 125400.00. The attempt, input bindings and independence of the calculation have been verified.

| Item | Permitted conclusion or action |
| --- | --- |
| A · Observation | Expected minus actual is +50.00. |
| B · Verified comparison | The observed amount matches this independent calculation. |
| C · Open hypothesis | The test may have used an incorrect expected value. Other explanations remain possible. |
| D · Unverified cause | Do not confirm an automation defect without evidence of the mechanism. |
| E · Conditional action | Check the expected value's source if permitted and within budget. If access is denied and no equivalent source exists, stop with B retained and C open. |

## Independent evaluation

Use the same application entry point for the baseline and candidate. Give each trial a fresh state and the same permitted evidence. Keep the reference answers outside the candidate environment.

```mermaid
flowchart TD
    Data["Test Data Producer Agent"] --> Check{"Inputs admitted?"}
    Plan["Independent case inventory"] --> Check
    Check -->|No| Repair["Block affected suite and repair"]
    Check -->|Yes| Task["Scoped task and evidence"]
    Task --> Base["Baseline run"]
    Task --> Candidate["Candidate run"]
    Base --> Score["Grade report and decision history"]
    Candidate --> Score
    Truth["Independent references"] --> Score
    Score --> Compare["Paired results and regressions"]
    Compare --> Review["Architect review"]
    Compare -.-> Quality["Optional quality reporting"]
    Base -.-> Trace["Redacted workflow traces"]
    Candidate -.-> Trace
    Review --> Owner{"Owner decision"}
    Owner -->|Accept| Accepted["Record accepted revision"]
    Owner -->|Revise| Changes["Revise and retest"]
    Owner -->|Reject| Decline["Document rejection"]
```

The [Test Data Producer Agent](../evaluation/TEST_DATA_PRODUCER.md) works outside the product at development time. The evaluator owns admission, the protected references and grading. Inventory readiness alone gives no agent score.

Both runs provide a report and a redacted history of the decisions behind it. A reviewer can [follow one trial](../evaluation/README.md#following-one-trial) offline. The [M1 grader](../../test/rp_analyzer_quality/evals/graders/m1.py) grades proposals, verification decisions and final reports separately. An unsupported guess still fails when it matches the hidden cause. Optional quality launches use a separate identity and are excluded from business metrics and investigation triggers.

### M2 observation and review

The dotted paths above lead to [Phoenix during M2 development](../evaluation/M2_PHOENIX.md). The quality job runs after the investigation produces its submission. Application code never consumes judge scores or reviewer annotations.

```mermaid
flowchart TD
    Run["Deterministic investigation"] --> Result["Report and decision history"]
    Run -.-> Trace["Redacted Phoenix trace"]
    Result --> Code["Independent code evaluation"]
    Result --> View["Permitted report and evidence view"]
    View --> Judge["Configured shadow judge"]
    Data["Admitted synthetic dataset"] --> Experiment["Phoenix experiment comparison"]
    Code --> Grade["Authoritative quality result"]
    Grade -.-> Experiment
    Judge -.-> Experiment
    Trace -.-> Review["Inspect a disagreement"]
    Experiment --> Review
    Review --> Annotation["Human annotation"]
    Annotation --> Example["Proposed regression for independent admission"]
```

[ADR-009](../adr/009-phoenix-shadow-evaluation.md) keeps the shadow judge in the quality environment. Use a separate explicit profile for local synthetic Gemini runs or an approved internal endpoint. A lost trace or missing model opinion stays visible to reviewers without affecting publication or the independent code grade. The [evaluation guide](../evaluation/README.md) defines the evidence boundary.

## Change control

1. **Delivery agents** implement the scoped task and provide test evidence. A dedicated producer prepares test inputs. Independent testers derive checks from the task contract.
2. **The lead architect** writes phase briefs, reviews the actual revision and evidence, and records risks and a recommendation.
3. **The project owner** accepts the phase, requests changes or rejects it. Acceptance alone does not deploy a release.

Keep thread checkpoints, evidence snapshots and reviewed experience separate. See the [experience contract](../phases/M1.md#experience-capture) and [research admission process](../research/README.md#production-admission). Capture minimal evidence references and change history from the first baseline. Cross-investigation recall and automated improvement are research candidates. A proposed change to a skill or rule requires independent replay, documented scope and owner approval before a later investigation can use it. Historical hints cannot replace current evidence.

Maintain these diagrams in this file alongside the [working agreement](../../AGENTS.md). When a change affects an architecture boundary, update the relevant diagram and link the [decision record](../adr/README.md) from the phase handoff.
