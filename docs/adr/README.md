# Architecture decision records · v0.4

**Status · Draft** · [Review guide](../README.md) · [Principles](../architecture/principles.md) · [Roadmap](../phases/README.md)

These records cover the original six decision topics, claim verification, independent evaluation, M2 quality tooling and the service boundary. Each is a proposal for review. No record grants permission to deploy, operate on live data or close a phase.

| ID and proposal | Status | First evidence expected |
| --- | --- | --- |
| [ADR-001 · One agent with multiple skills](001-agent-scope.md) | Draft | M1 shared control flow and M3 bounded comparison |
| [ADR-002 · Domain packs and project profiles](002-domain-boundaries.md) | Draft | M1 scoped check and M4 portability test |
| [ADR-003 · Governed evolution](003-governed-evolution.md) | Draft | M1 capture and separate R2 and R3 studies |
| [ADR-004 · Hybrid investigation](004-hybrid-investigation.md) | Draft | M1 workflow, M3 comparison and R1 ablation |
| [ADR-005 · Deterministic strategy routing](005-routing.md) | Draft | M1 routing cases and M3 policy comparison |
| [ADR-006 · Framework and runtime reuse](006-runtime.md) | Draft | M0 compatibility, M1 execution and M2 recovery |
| [ADR-007 · Claim-level verification](007-claim-verification.md) | Draft | M0 counterexamples and M1 executable controls |
| [ADR-008 · Independent evaluation](008-independent-evaluation.md) | Draft | M0 case design and M1 negative controls |
| [ADR-009 · Phoenix and shadow evaluation](009-phoenix-shadow-evaluation.md) | Draft | M2 observation, fault parity and judge calibration |
| [ADR-010 · Analyzer service boundary](010-analyzer-service-boundary.md) | Draft | Revised M2 scope, caller ownership and deferred pilot evidence |

## Maintaining decisions

Create a numbered record when a choice changes a public contract, deployment dependency, evidence threshold or trust boundary. Record context, proposal, alternatives, consequences, evidence required and conditions for reconsideration. Use the [design lifecycle](../phases/README.md#status-and-authority). On approval, link the owner decision, date, scope and reviewed revision. Supersede approved decisions with a linked successor and preserve the original reasoning.

Engineering references explain possible approaches. They provide no evidence about installed packages, internal models, site permissions or RP Analyzer results. Verify those in the relevant milestone.
