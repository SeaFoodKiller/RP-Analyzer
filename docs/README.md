# Architecture Documentation Baseline v0.4

**Status · Draft** · [Original documentation baseline](https://github.com/SeaFoodKiller/RP-Analyzer/tree/cbdb5cd9b5aacf040d1fec5fb1ca7889c1290f53/docs) · [Delivery evidence and open decisions](phases/README.md#delivery-evidence)

RP Analyzer investigates a failed ReportPortal (RP) test. Its report should let a reviewer find the evidence for each statement, see what remains uncertain and decide whether another check is worth running. The production goal is less manual triage without more unsupported diagnoses.

The map describes the target architecture. For implemented behavior, start with the [M1 investigation](../src/rp_analyzer_agent/investigation/__init__.py) and [offline walkthrough](../README.md#local-checks). The roadmap links each result to its tested revision. Design approval, milestone acceptance and deployment are separate decisions.

For investigation core and evaluation readiness, start with the [M2 design](phases/M2.md), assign a [work order](phases/M2_TASKS.md) and use the [Phoenix and shadow judge protocol](evaluation/M2_PHOENIX.md) for the walkthrough. [ADR-009](adr/009-phoenix-shadow-evaluation.md) explains why quality tooling stays outside investigation decisions.

## Owner review

| Read in order | Decision to review |
| --- | --- |
| [Architecture map](architecture/README.md) and [principles](architecture/principles.md) | Can a reader distinguish an observed mismatch, a verified comparison and a proven mechanism? Who controls publication? |
| [Delivery roadmap](phases/README.md) | Can the offline path progress with explicit site gaps? Which gaps block a live pilot or model use? |
| [M0 feasibility](phases/M0.md) and [M1 foundation](phases/M1.md) | Which behaviors were reproduced and which risks carry into the pilot? |
| [M2 core](phases/M2.md), [M3 agent](phases/M3.md) and [M4 expansion](phases/M4.md) | Can we recover a run, decline an unsafe rollout and extend to another project without weakening evidence requirements? |
| [Evaluation](evaluation/README.md) and [research](research/README.md) | Can the experiment detect both a false diagnosis and an unnecessarily weak answer? Can a negative result close a study? |
| [Decision records](adr/README.md) | Which proposals should be approved, revised or deferred? What evidence could reverse each choice? |

Review the **design** against a specific commit. Record the reviewer, date, scope, disposition, exceptions and follow-up owners in the review or handoff. The project owner's decision about delivery is separate. See [status definitions](phases/README.md#status-and-authority).

## Decisions to keep open

| Decision | Evidence needed before commitment |
| --- | --- |
| Pilot source coverage | Verify direct RP reads for attempt identity, permissions and paging. Check BFF analysis and navigation independently where available. |
| PostgreSQL isolation and recovery | M2 verifies recovery on isolated test storage. Track site installation, compatible restore and the operating drill in [carryover](phases/TECHNICAL_DEBT.md#m2-carryover). |
| Internal model, benefit threshold and rollout population | Define the threshold and population before M3 trials. Use the observed comparison to decide enablement. |
| Additional memory, retrieval or evolution infrastructure | Require a measured improvement over the simplest working alternative and a scoped rollback. |

## Working from this baseline

- **Implementation agents** read the [working agreement](../AGENTS.md), the map and their assigned high-level design (HLD). Take scope and commands from the current task brief. Future milestones describe compatibility needs, never implicit work orders.
- **The [Test Data Producer Agent](evaluation/TEST_DATA_PRODUCER.md)** provisions the inputs before each evaluation. A different agent qualifies them and holds the references.
- **Independent testers** follow the [test design principle](../AGENTS.md#independent-test-design) when deriving cases from business contracts and exit criteria. Keep protected references outside the candidate environment.
- **The lead architect** prepares the brief and reviews the actual diff, evidence, failure modes and rollback. Identify the smallest experiment that could resolve an open decision.
- **The owner** has final acceptance authority. Record outstanding risks even when recommending acceptance.

Maintain one source per question. The map owns the target topology, principles own shared constraints, the roadmap owns delivery status, each HLD owns its milestone boundary, and ADRs retain the reasoning. Update affected links and diagrams together. Keep results tied to a revision in a separate handoff.
