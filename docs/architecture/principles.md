# Architecture principles · v0.4

**Status · Draft** · [Review guide](../README.md) · [Architecture map](README.md) · [Decisions](../adr/README.md)

## Production first, learning enabled

Prioritize a smaller, deployable and observable application. Reuse framework orchestration, provider integrations and persistence where they pass the target environment checks. Own the business contracts, permissions, evidence rules and evaluation. Add a service or dependency only for a measured need with an operator and a rollback path. Learning exercises stay in [labs](../../labs/).

## Responsibility boundaries

| Owner | Decides | Constraint |
| --- | --- | --- |
| Project profile and admission | Project, principal, environment, permitted sources, pack versions, limits | Intersect with current permissions. A requested profile cannot grant access. |
| Skill or capability resolver | Which versioned checks are applicable, available and allowed | Supply candidates, prerequisites and costs. No investigative calls. |
| Strategy Router | Which eligible plan to attempt next or why to stop | Deterministic selection with a reason. No authorization, tool execution or diagnosis. |
| Context Builder | What the chosen step needs to see | Select relevant observations, contradictions, source references and gaps within the disclosure budget. No authority to suppress contrary evidence. |
| Tool routing and execution | Map a typed operation to an adapter, validate arguments, recheck authorization and charge budget | Return a typed outcome and provenance. Ignore instructions embedded in retrieved material. |
| Domain pack | Rule applicability, exact calculations and domain validators | Depend on shared contracts. An installed pack cannot expand a project's permissions. |
| Claim verifier and reporter | Which assertions the evidence supports and which limitations to show | Check every material statement, including narrative summaries. A model can propose a diagnosis. Only the application can publish it. |

One investigation has one control flow, even when many workers process different investigations. A conditional workflow may test competing explanations. Tracking explicit hypothesis state is a separate [research question](../research/README.md). The [router contract](../phases/M1.md#routing-contract) defines the first implementation boundary.

## Evidence and publication

1. Bind each observation to tenant or RP instance, project, execution, attempt, relevant business context and cutoff. Keep source identity, capture time, version, completeness and permitted scope. Ambiguous matches remain unresolved. A retry cannot replace the failing attempt.
2. Distinguish a complete empty result from a failed, unauthorized or truncated read. Absence requires a successful complete search over a stated scope. Never infer global coverage from one page.
3. Validate references, applicability, independence and contradictions for each claim. Signatures, historical labels, similar runs and memory provide leads. They cannot establish causation.
4. Use exact decimal arithmetic with explicit currency, input bindings, rounding and tolerance from the applicable rule. Distinguish missing, null and zero. A model cannot supply a financial reference value.
5. Keep facts, hypotheses, rejected claims, gaps and the stop reason distinct. Preserve valid facts on budget exhaustion. Withhold or re-evaluate affected claims if new evidence conflicts or access changes. Recheck access when serving a report.

The [settlement example](README.md#worked-example--settlement-mismatch) illustrates the distinction. E is an action decision. It is never a higher confidence level than D.

## Isolation and failure handling

| Boundary | Required behavior | Evidence to request |
| --- | --- | --- |
| Offline and development | Synthetic inputs by default. Local Gemini requires explicit opt-in and synthetic or explicitly approved inputs. | Network-disabled baseline and an isolated provider probe |
| Internal | Allow only approved internal sources, models and telemetry. Block external fallback, including on errors. | Timeout and denied-read traces with no external calls |
| Observation and evaluation | [Phoenix and the shadow judge](../adr/009-phoenix-shadow-evaluation.md) support development review. Neither can change evidence access, publication or the independent code verdict. | Compare collector-off, healthy and failed exports. Inject a judge failure and inspect the retained report and grade. |
| Business and quality | Business RP access stays read-only. Keep any quality publishing identity, destination and triggers separate. | Assert no business writes and no recursive investigations |
| Execution and recovery | Pin versions and share one budget across steps, retries and resumes. Recheck current permissions. | Duplicate, crash, drift and revocation tests |
| Development and grading | Keep reference answers and grader credentials unavailable to the application. | Blind evaluation and a deliberately incorrect report that fails |

Minimize stored content. Use scoped references and redacted diagnostics. Restrict checkpoints, reports, logs and backups to their approved scope and retention. Avoid raw prompts, sensitive attachments, credentials and private reasoning in Git or traces. Treat instructions in logs, specifications and tool output as untrusted data.

## Knowledge and experience

A versioned specification can govern a calculation. An evidence snapshot describes one execution. A checkpoint resumes one investigation. Reviewed experience may suggest a future check. Each has a different lifetime and approval path. Preserve [minimal experience metadata](../phases/M1.md#experience-capture) from the baseline. Permit cross-run retrieval only through a separately evaluated change.

## When to revisit the design

Use an [ADR](../adr/README.md) for changes to trust boundaries, public contracts, evidence requirements or deployment dependencies. Show the simplest viable alternative, evaluation against the same cases, new operational burden, affected scopes and rollback. A promising research result can justify a proposal. Adoption requires a scoped owner decision.
