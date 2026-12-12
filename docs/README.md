# Architecture Documentation Baseline v0.4

**Status · Draft** · Prepared for project owner review on 2026-12-12. [Implementation snapshot before this documentation change](https://github.com/SeaFoodKiller/RP-Analyzer/tree/a2e1bcd585a6c318c7e49c6c0ee577136afe673a).

RP Analyzer investigates a failed ReportPortal (RP) test. Its report should let a reviewer find the evidence for each statement, see what remains uncertain and decide whether another check is worth running. The production goal is less manual triage without more unsupported diagnoses.

The baseline describes proposed delivery boundaries. The [M0 second-line review](phases/M0_REVIEW.md) records evidence for a separate candidate and its outstanding limitations. Final acceptance remains with the owner. Public [test data checks](evaluation/TEST_DATA_PRODUCER.md#public-starter-pack) can run independently of that branch.

## Owner review

| Read in order | Decision to review |
| --- | --- |
| [Architecture map](architecture/README.md) and [principles](architecture/principles.md) | Can a reader distinguish an observed mismatch, a verified comparison and a proven mechanism? Who controls publication? |
| [Delivery roadmap](phases/README.md) | Can the offline path progress with explicit site gaps? Which gaps block a live pilot or model use? |
| [M0 feasibility](phases/M0.md) and [M1 foundation](phases/M1.md) | Is the proposed synthetic slice small enough to reproduce and strong enough to catch false attribution? |
| [M2 pilot](phases/M2.md), [M3 agent](phases/M3.md) and [M4 expansion](phases/M4.md) | Can we recover a run, decline an unsafe rollout and extend to another project without weakening evidence requirements? |
| [Evaluation](evaluation/README.md) and [research](research/README.md) | Can the experiment detect both a false diagnosis and an unnecessarily weak answer? Can a negative result close a study? |
| [Decision records](adr/README.md) | Which proposals should be approved, revised or deferred? What evidence could reverse each choice? |

Review the **design** against a specific commit. Record the reviewer, date, scope, disposition, exceptions and follow-up owners in the review or handoff. The project owner's decision about delivery is separate. See [status definitions](phases/README.md#status-and-authority).

## Decisions to keep open

| Decision | Evidence needed before commitment |
| --- | --- |
| Direct RP reads, existing BFF or a combination | M0 must demonstrate a permitted source for each fact and preserve attempt identity. |
| PostgreSQL recovery and the deployment shape | M2 must demonstrate offline operation, crash recovery and compatible rollback. |
| Internal model, benefit threshold and rollout population | Define the threshold and population before M3 trials. Use the observed comparison to decide enablement. |
| Additional memory, retrieval or evolution infrastructure | Require a measured improvement over the simplest working alternative and a scoped rollback. |

## Working from this baseline

- **Implementation agents** read the [working agreement](../AGENTS.md), the map and their assigned high-level design (HLD). Take scope and commands from the current task brief. Future milestones describe compatibility needs, never implicit work orders.
- **The [Test Data Producer Agent](evaluation/TEST_DATA_PRODUCER.md)** provisions the inputs before each evaluation. A different agent qualifies them and holds the references.
- **Independent testers** derive cases from the HLD's contracts and exit criteria before comparing the implementation. Keep protected references outside the candidate environment.
- **The lead architect** prepares the brief and reviews the actual diff, evidence, failure modes and rollback. Identify the smallest experiment that could resolve an open decision.
- **The owner** has final acceptance authority. Record outstanding risks even when recommending acceptance.

Maintain one source per question. The map owns the target topology, principles own shared constraints, the roadmap owns delivery status, each HLD owns its milestone boundary, and ADRs retain the reasoning. Update affected links and diagrams together. Keep results tied to a revision in a separate handoff.
