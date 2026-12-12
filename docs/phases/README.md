# Delivery plan and acceptance

Use the [v0.4 architecture map](../architecture/README.md) to identify affected components and decisions. The [three lines of responsibility](../../AGENTS.md) apply to each phase. The repository scaffold does not establish completion of M0.

| Phase | Intended outcome | Status |
| --- | --- | --- |
| [M0](M0.md) | Verify integration assumptions and define the evidence boundary | Proposed |
| M1 | Deliver a deterministic investigation and independent synthetic evaluation | Planned |
| M2 | Run a read-only pilot with durable recovery and operational checks | Planned |
| M3 | Compare bounded agent behavior against the baseline before enabling it | Planned |
| M4 | Test a second project or domain and expand entry points where needed | Planned |

## Phase brief

Before delivery, the architect records the objective, base revision, in-scope and excluded changes, owners by role, acceptance criteria, experiments, operational risks and rollback path.

For handoff, record the candidate commit, changed paths, reproducible checks, independent test findings, unresolved items and evidence locations. Keep private evidence outside Git.

The lead reviewer records a recommendation and its basis for the candidate revision. Record the project owner's decision separately. A pending decision remains pending.
