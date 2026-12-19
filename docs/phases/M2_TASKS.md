# M2 · Read-only pilot task brief

**Design · Draft v0.4** · **Delivery · In Progress** · [Phase design](M2.md) · [Roadmap](README.md) · [Phoenix and judge protocol](../evaluation/M2_PHOENIX.md)

A reader should be able to answer three questions after a failed test. Which attempt failed? What did the reader actually see? Can the same report be recovered after a crash without losing evidence or exceeding the original limits?

## Start here

Check [technical debt and site checks](TECHNICAL_DEBT.md) for the triggers that apply to the assigned work order. This brief defines the work for Codex or Antigravity. It does not start a run. Read [AGENTS.md](../../AGENTS.md), [the architecture map](../architecture/README.md), [M0 findings](M0_REVIEW.md#findings-that-change-the-next-phases) and the [M2 design](M2.md) first.

- **Implementation base.** Use the exact owner-accepted M1 Core revision with these planning documents available. Record both SHAs. Confirm the checkout contains the accepted fixes, tests and lock before branching. A planning commit on dev cannot establish M1 acceptance. M1.3 or M1.4 research outcomes do not gate entry.
- **Pilot scope.** Record one RP instance, project, environment, allowed launch and attempt selection, ordinary read-only identity, storage boundary, retention, target Runner and stop operator. Keep identifiers and credentials in approved site configuration. Start with the existing local RP 26.0.7 test deployment if authorized. Describe local and company results separately.
- **Decisions before the measured pilot.** Use the M2.0 probe to determine launch readiness, stable page ordering, scan and retry limits, elapsed-time limit, retention and compatible recovery versions. Pin those values and the test inventory before evaluating the candidate. Record the authorized data and provider scope for each enabled job. Do not import M1's synthetic limits as site targets.
- **Scope exclusions.** No business RP writes, direct reads of RP tables, production model routing, defect updates, financial example requirement or cross-investigation recall. Keep the existing Python application and quality package. A CLI and a CI job suffice.

### Workbench assignment

> When assigned an M2 work order, act as first-line delivery lead. Verify the accepted base and the named work order. Assign implementation, a dedicated Test Data Producer Agent and a separate Independent Evaluation Agent. Start data preparation alongside development. Use further specialists only where useful. Give each role its own work area, inputs and outputs. Demonstrate the smallest end-to-end case before extending it. Return the tested revision, reproducible commands, independent results, a Phoenix walkthrough and unresolved scope. Do not declare acceptance or start a later milestone.

| Responsibility | Owns | Must keep independent |
| --- | --- | --- |
| Delivery lead and implementers | Application, adapters, migration, CI jobs, unit and integration tests, assembly and rollback | No hidden answers or self-issued scores |
| [M2-DATA producer](../evaluation/TEST_DATA_PRODUCER.md) | Rebuildable inputs, source lineage, event sequences and authorized live sample | No candidate-derived labels or live writes under the Analyzer identity |
| [Independent evaluator](../../AGENTS.md#independent-test-design) | Freeze cases, define controls, admit data, independently reconcile reads, score results and run judge calibration | Keep human labels, answer keys and grading credentials outside the candidate |
| Architect and owner | Second-line review of the actual diff and evidence, then the owner's final decision | A green job or model verdict cannot accept a phase |

## Delivery order

| Work order | Can start when | Delivers |
| --- | --- | --- |
| [M2.0](#m20-runtime-and-access) | M1 Core accepted and target scope identified | Install and isolation probe, source contract, database and Phoenix smoke tests |
| [M2-DATA](#m2-data-independent-inputs) | Alongside M2.0 | Admitted replay, live sample and judge calibration inputs |
| [M2.1](#m21-follow-a-real-failure) | Reader and first admitted examples available | One deterministic manual investigation with real RP evidence |
| [M2.2](#m22-recover-and-publish-once) | Storage probe and investigation contract ready | Durable recovery and one publication per revision |
| [M2-EVAL](#m2-eval-observe-and-evaluate) | Alongside M2.1 and M2.2 after Phoenix smoke and first admitted data | Native experiments, independent code scores, configurable shadow judge and calibration |
| [M2.3](#m23-gitlab-and-pilot-exit) | CI scaffolding can start in M2.0. Final trial uses the integrated revision | GitLab Runner evidence, replay, pilot result and rollback |

A missing live sample blocks that coverage claim. Continue other eligible work. Record a missing dependency separately from an unsuccessful attempt. The [exit decision](#handoff-and-exit-decision) lists what is needed for the full phase.

## M2.0 Runtime and access

1. **Install on the target.** Record OS, CPU, Python, lock and relevant package versions. Start with a clean Linux Runner environment using the approved internal pip index and no public package fallback. Verify build dependencies, the installed wheel, LangGraph, PostgreSQL driver, native checkpointer and the separate quality dependencies. A local wheelhouse is optional.
2. **Exercise the actual evaluation command.** Preserve the existing [explicit test groups](../../test/rp_analyzer_quality/evals/checks.py). Check [build isolation](../../test/rp_analyzer_quality/evals/offline.py) and [candidate isolation](../../test/rp_analyzer_quality/evals/isolated.py) separately. Replace the macOS-only assumption on Linux with verified Runner isolation. Run an installed candidate with a scoped input, no answer files, network or secrets, and verify denial with harmless sentinels. Keep the evaluator outside that sandbox. Prove the normal public replay works there. Do not claim protected isolation from a container name.
3. **Check the site.** Independently read a known failure via RP API with an ordinary scoped user. Verify launch, retry linkage, child ownership, log page semantics and failure mapping. Reconcile with an authorized independent reader. Record missing capabilities before M2.1. Do not depend on BFF availability.
4. **Check storage.** Reuse the PostgreSQL instance serving RP. Prefer a dedicated Analyzer database and role. If only a separate schema is available, first prove isolated privileges, migration targets and checkpointer table placement. Exercise setup, save, close, reopen and load in the approved Analyzer namespace. Confirm capacity, backup and deletion ownership with the operator.
5. **Check observation.** Start from the [M1.3-R1 evidence](M1_3_R1_HANDOFF.md) and run the [Phoenix controls](../evaluation/M2_PHOENIX.md#trace-one-investigation). Inspect the actual exported attributes. Record a clean baseline with export disabled.

**Show in Phoenix** how C02 and C03 differ despite an empty list in each response. Provide a compatibility table with tested versions, outcomes and a smoke command per environment. A failure in the Linux evaluation launcher does not invalidate a separately verified unit suite.

## M2-DATA Independent inputs

Produce three inventories. Record the generator or locator, revision, expected family counts, clean rebuild or readback command, admission result and repair owner. The evaluator verifies meaning and coverage before seeing candidate results.

| Inventory | Minimum coverage | Admission test |
| --- | --- | --- |
| Recovery replay | Failure followed by success, exhausted retry, colliding names, two eligible children, child-owned assertion, second log page, complete empty, denied with stale rows, duplicate trigger, late revision and the [seven recovery scenarios](M2.md#recovery-and-independent-evaluation) | Rebuild from a clean checkout and compare the event sequence and cutoff. Remove a required case to prove the suite blocks. Admit a deliberately partial case alongside its complete control. |
| Restricted RP sample | Stable authorized records for both retry outcomes, child evidence and a real second page. Several records may cover the set. | Validate IDs, scope, expected counts, page boundaries, retention and readback digest independently. A generic failure proves binding only. Record how to find the sample after rotation. |
| Judge calibration | Public synthetic evidence and report variants for the [eight families](../evaluation/M2_PHOENIX.md#judge-calibration) | Keep humans blind to all outputs. Follow the [two-stage study](../evaluation/M2_PHOENIX.md#two-stage-study) for this run. Keep related variants together when splitting data. Verify no answers or case names enter the model input. |

Inspect existing Dashboard provisioning scripts for reuse. If records are missing, follow [live provisioning](../evaluation/TEST_DATA_PRODUCER.md#live-data-provisioning) with a separate authorized writer in a designated test project. Do not rely on the latest launches or inject faults into business RP.

**Show in Phoenix** the public dataset revision, one deliberately incomplete example and its complete control. Keep private source mappings, sensitive evidence and hidden labels outside Phoenix.

## M2.1 Follow a real failure

For this local delivery the implementation agent owns RP reads and the manual entry. The delivery lead integrates the graph, measured business steps and native Phoenix experiment registration. The producer owns inputs and the independent evaluator freezes, admits and scores them. Compare two versions on seven public cases each. Use the owner-approved local administrator for existing synthetic records only. Ordinary access and the company Runner remain site checks. The owner removed cross-database access proof from scope. Keep the dedicated Analyzer database, role and schema and access RP evidence only through its API.

**Input** is an explicit launch and an allowed attempt selector or a uniquely resolvable failure. **Output** is a scoped report with cited observations, any supported hypotheses, coverage, limitations, next action and stop reason.

1. Reuse the M1 investigation entry and contracts. Resolve the actor's effective permission scope at the boundary. Keep the offline reader for replay. A real actor must never acquire access by setting an offline profile string.
2. Bind the failed attempt through stable identifiers and corroborated retry relationships. Retain a later pass separately. For a missing launch field, accept only a verified linkage. Reject ambiguous names, crossed projects or a different retry. Resolve child log ownership before admitting a citation.
3. Read via RP API. Count each physical request including pagination and failed attempts separately from logical skills. Declare how permission checks count. Preserve stable ordering, page sizes, totals, raw event time, observation time and evidence revision within the authorized record. Demonstrate sufficient budget and a run one page short.
4. Distinguish zero logs, an inaccessible total, partial history, text without a supported assertion and an identified assertion. Never infer an assertion or a financial cause from free text. Only complete reads support a scoped absence. A missing sibling page prevents a uniqueness claim.
5. Compare BFF disabled and unavailable, plus enabled where deployed, on the same input. It may provide navigation or deterministic summaries. Direct RP facts, denied scope and coverage must remain unchanged. Exercise an offline BFF fault when no site BFF exists.

**M1 follow-up R4.** On the ordinary non-amount replay, place the only assertion in the second of two authorized children. Verify that an empty first child permits the second read on both replay and RP paths. Reverse input ordering. Then deny the second read and check that no assertion or absence is inferred from that child.

**Show in Phoenix** how a reviewer follows a failed attempt through a child-owned log on page two to a claim decision. Contrast the same replay with page two withheld. The independent reader verifies source IDs, page counts, physical calls, claims and the exact limitation.

## M2.2 Recover and publish once

Use the native LangGraph PostgreSQL checkpointer for graph progress after the M2.0 probe. The application owns job identity, budgets and publication. Keep the minimum state needed to reproduce the decision.

| Durable record | Required behavior |
| --- | --- |
| Admission | Pin scope, request key, cutoff, selection, revision, policy versions and budget once. A transport retry resolves the existing request. A deliberate reanalysis creates a linked revision. |
| Evidence and reads | Associate each read with its target, authorized references, coverage, time, status and charge. An unresolved attempt conservatively occupies capacity. Keep actual delivery unknown where unproven. |
| Checkpoint | Bind thread and checkpoint to job, revision, active worker and compatible code. Check permissions, remaining limits and evidence again on resume. |
| Publication | Use a database guard for one committed report per job and revision. A worker that lost ownership cannot publish. Recheck access on duplicate requests and every report read. |

Run every [recovery scenario](M2.md#recovery-and-independent-evaluation) with a fixed event sequence against disposable Analyzer storage. For process crashes, terminate and restart a real worker. Test both sides of checkpoint persistence and report commit. Include a stale worker finishing late, a lost log citation on restore and an unrelated job that must continue after another job times out. A new read requires permission, a reproducible snapshot and remaining budget.

**Before enabling resume**, close [REC-01](TECHNICAL_DEBT.md#open-engineering-items), the [M1 item-read gap](M1_REVIEW.md#recovery-boundary). Keep the old evidence and decisions while changing the inventory read to denied, unlinked or uncharged. Also try an incomplete bound child and a log read that precedes binding. Prevent publication of every dependent claim until its prerequisites are verified. Contrast an intact inventory with a missing log read, where the verified attempt and retry survive. Check the report and the independent grade separately.

**Show in Phoenix** two executions linked to the same job after a forced restart. Reconcile the span sequence against actual reads, remaining budget and committed report count in the database. A missing span cannot prove a read never happened.

**M2.2-FIX-01 · Changes requested.** [First-line handoff](M2_2_FIX_01_HANDOFF.md) and [independent evaluation](../evaluation/M2_2_FIX_01_INDEPENDENT.md) cover `7fd66c94fb72fde7c65a5ef0ed86366cb069d378`. Verify the admitted RP subject, nested owner and log window again on recovery. Validate Suite roots before projection and recheck ownership and time after reservation. Keep the 45 original assignments separate from 32 added worker trials and 24 direct checks. [M22-R1 through R3](TECHNICAL_DEBT.md#open-engineering-items) remain subject to joint review and the Owner decision.

**FIX-02 · Local candidate.** The [new run](M2_2_FIX_02_M2_EVAL_HANDOFF.md) adds post-review restarts, capture-time checks, independent withdrawal of failed reads, post-sampling delay and a separate scorer audit. Keep the 21 new native assignments separate. Six also serve the ten-pair version comparison. The joint review identified one application and four evaluation findings.

**FIX-03 · In review.** The [local candidate](M2_2_FIX_03_HANDOFF.md) rebuilds limits from saved read outcomes and remaining charges. The [independent results](../evaluation/M2_2_FIX_03_INDEPENDENT.md) keep twelve PostgreSQL trials separate from the original sets. Replay checks time, ownership, authorization, dispatch, commit order and per-case grades. Offline substitutes verify that a provider or model conflict persists across a ledger restart. All historical evaluations remain intact.

## M2-EVAL Observe and evaluate

Follow the [M2 evaluation protocol](../evaluation/M2_PHOENIX.md). Keep the approved quality runner and use Phoenix's native dataset, experiment, annotation and comparison features. Run the following alongside implementation.

1. Compare a frozen public baseline with the candidate on the same dataset. Preserve one investigation per trial. Apply independent code evaluators and save the authoritative result outside telemetry.
2. Demonstrate the configurable judge in disabled, local Gemini and internal endpoint profiles. Test the internal contract with a local substitute. Record a separate real internal result when an approved endpoint is available. Only an actual target run supports a compatibility claim.
3. Run the scoped Gemini 4 Hydrogen calibration on public synthetic data when enabled. Report failures, uncertainty and human disagreement. Never change the investigation, authoritative grade or CI quality gate in response to this shadow score.
4. Test unavailable Phoenix, judge timeout, malformed response, wrong provider identity and external fallback denial. Preserve the deterministic submission and independent score.

**Show in Phoenix** one disagreement between a code rule, model or human. If none occurred, use a labeled teaching control, separate from measured results. Trace it back to the observation, annotate it and demonstrate a reviewed regression case in a new dataset revision.

The Owner amended [this study](../evaluation/M2_PHOENIX.md#two-stage-study) on 2026-12-16. Keep the two confirmation runs separate. The exploratory proxy stays outside both runs. The independent human reference and both runs are frozen. Independent blind adjudication and the [public disagreement regression](M2_2_FIX_02_M2_EVAL_HANDOFF.md#2-can-a-log-entry-authorize-an-action) are complete. The independent reader verified 448 model annotations. Keep the judge disabled.

## M2.3 GitLab and pilot exit

Implement separate jobs with the same application entry point and pinned candidate. Deliver actual commands and invocation examples in the handoff. Use existing Runner facilities.

| Job | Trigger and allowed dependencies | Acceptance evidence |
| --- | --- | --- |
| Build and regression | Merge request. Internal package source during installation, isolated tests, temporary Analyzer PostgreSQL for recovery. No site, Phoenix or model dependency | Expected test groups collected, no empty or missing groups, exit codes enforced, admitted replay and fault results |
| Phoenix evaluation | Explicit development or quality job. Approved Phoenix destination and optional explicitly selected judge | Versioned experiment comparison and redacted results. Missing telemetry or judge execution is visible in this job. No second business investigation |
| Site investigation | Explicit authorized launch, ordinary scoped reader, approved Analyzer storage and internal telemetry only | Same request via manual and CI paths, matching authorized evidence and a single committed result. Independent source reconciliation |

Exercise duplicate delivery, CI retry, unavailable telemetry and a quality report that must not trigger another investigation. Verify no private traces, credentials, raw logs or hidden answers in artifacts. The internal environment must never contact Gemini, including on configuration errors.

**Show in Phoenix** how to locate a CI trial by an opaque run ID, compare two experiment revisions, inspect the first divergent step and verify a retry did not republish. Rehearse stopping admission, draining work, restoring the last compatible build and quarantining incompatible checkpoints.

## Handoff and exit decision

Deliver one phase handoff and a linked independent report using the [review format](README.md#handoff-and-review). Include producer admission, tested and handoff SHAs, environments, commands, expected and actual counts, failures, skipped or blocked evidence, rollback and one [Phoenix walkthrough](../evaluation/M2_PHOENIX.md#walkthrough-format) per work order. Provide the actual result of each decision below.

| Decision | Evidence required |
| --- | --- |
| Pilot | Authorized real sample, independent reconciliation, target installation, GitLab execution, all recovery scenarios and rollback. Meet the frozen site limits. Zero unauthorized disclosure, business writes, unsupported confirmations, duplicate publications or budget resets. |
| Observability | Real Phoenix readback, experiment comparison, annotations, six walkthroughs, redaction checks and fault parity. A successful application run alone cannot close this work. |
| Judge | Configuration and failure controls plus the local public calibration result. A poor judge can be rejected with the study complete. An unexecuted study stays open. Report internal endpoint readiness separately. |
| Decision for M3 | Identify the accepted deterministic control, outstanding environment gaps and judge restrictions. Model-led investigation and production adoption require a separate decision. |

Mark each requirement as passed, failed or blocked with its reason. Keep partial results and the original denominators. A blocked deliverable cannot silently become a pass. Second-line review recommends a disposition. Only the owner accepts a scope or records an exception.
