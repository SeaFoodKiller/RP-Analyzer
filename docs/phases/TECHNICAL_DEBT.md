# RP Analyzer · Technical debt and site checks

[Roadmap](README.md) · [M2 work orders](M2_TASKS.md) · [Integrated baseline](https://github.com/SeaFoodKiller/RP-Analyzer/pull/4) · Updated 2026-12-21 · [M2 carryover](#m2-carryover)

At the start of a work order, check the trigger for each open item. In the handoff, update affected entries with the tested revision, a regression test and independent evidence. Mark a fix **In review** until reviewed. Keep closed IDs for traceability. Unrelated work can proceed.

## Open engineering items

| ID and status | Owner and trigger | Observed failure | Evidence required to close |
| --- | --- | --- | --- |
| **REC-01** · In review | Investigation and recovery owner · M2.2, before enabling resume | With old evidence and decisions, an invalidated inventory read still permits claims such as C02's empty logs. The fresh workflow rejects denied inventory. See the [reproduction](M1_REVIEW.md#recovery-boundary). | Tested `54a26eec66a6750f4cc30222f4e127ed0dad0be8`. [Executed inventory and selective withdrawal](../../test/rp_analyzer_quality/evals/test_m22_rec01.py), [native restart](../../test/rp_analyzer_quality/integration/m22_storage.py), [original checks 22/38 to 38/38](M2_2_HANDOFF.md#before-and-after) and [independent evidence](../evaluation/M2_2_INDEPENDENT.md). Pending Architecture Review and Owner decision. |
| **M22-R1** · In review | Investigation and recovery owner · before resume | A matching checkpoint digest could hide a changed UUID, invalid nested role or log outside its owner's time window. | Tested `7fd66c94fb72fde7c65a5ef0ed86366cb069d378`. [Binding and withdrawal](../../test/rp_analyzer_quality/evals/test_m22_fix01_binding.py), [native restart pairs](../evaluation/M2_2_FIX_01_INDEPENDENT.md#follow-log-910-through-recovery) and [handoff](M2_2_FIX_01_HANDOFF.md#child-b-from-intake-to-publication). |
| **M22-R2** · In review | RP adapter and recovery owner · before replaying Suite reads | A lossy projection could turn an invalid parent into a root. Old nulls have ambiguous provenance. | Tested `7fd66c94fb72fde7c65a5ef0ed86366cb069d378`. [Projection tests](../../test/rp_analyzer_quality/evals/test_m22_fix01_reader.py), [Suite replay and legacy results](../evaluation/M2_2_FIX_01_INDEPENDENT.md#formal-worker-and-direct-checks) and [compatibility](M2_2_FIX_01_HANDOFF.md#compatibility-and-rollback). |
| **M22-R3** · In review | Recovery owner · before dispatch under a fixed deadline | A slow reservation left an obsolete transport timeout and could permit a late GET. | Tested `7fd66c94fb72fde7c65a5ef0ed86366cb069d378`. [Controlled clocks](../../test/rp_analyzer_quality/integration/m22_fix01_direct.py), [real reservation barriers](../../test/rp_analyzer_quality/integration/m22_fix01.py) and [independent accounting](../evaluation/M2_2_FIX_01_INDEPENDENT.md#formal-worker-and-direct-checks). |
| **M21-R4** · Deferred | RP adapter owner · before enabling BFF navigation | An optional navigation timeout can consume time needed for the final access check. The workflow withholds direct RP findings with `budget_exhausted`. A simulated 503 does not cause this loss. | Compare off, 503 and full timeout under equal budgets with enough time for direct RP. Preserve facts, claims and decisions while still performing the final access check. A genuine revocation or exhausted mandatory budget must still prevent disclosure. |
| **M21-R5** · Deferred | RP binding owner · before expanding the live sample | An unrelated retry in the same launch can turn a directly bound original into `invalid_binding`. This can suppress a valid investigation. | Compare the direct original with and without the unrelated retry. With complete inventory, read only the original's logs. Missing launch linkage still requires corroboration. Ambiguity and crossed scope must not grant access. |

[M2.1-FIX-01](M2_1_FIX_01_HANDOFF.md#open-risks-and-rollback) records the two deferred faults. The offline follow-up controls passed 3/5 at `6b32496`, separate from the 23/23 core checks. The older **M1 R4** concerned reading a second child and [passed in M2.1](M2_1_FIX_01_HANDOFF.md#before-and-after). Keep that regression in place.

## FIX-03 local evidence

**In review** · `98467f67b4e2d86495fb7759714f409774a2f43f` · [Handoff](M2_2_FIX_03_HANDOFF.md) · [Independent evaluation](../evaluation/M2_2_FIX_03_INDEPENDENT.md)

- REC-01 and M22-R1 now include [owner-specific recovery limits](../../test/rp_analyzer_quality/evals/test_m22_fix03_limits.py). On identical inputs and driver, 7/12 became 12/12. A missing page, scoped refusal, parser failure and spent balance still require different outcomes. A stale terminal edge with no defensible stop is isolated.
- M22-R3 and independent evaluation now include [order and ownership challenges](../../test/rp_analyzer_quality/evals/m22/fix03_review.py), final membership and transport-entry checks, and [bound grade replay](../../test/rp_analyzer_quality/evals/m22/fix03_regrade.py). A local clock comparison does not establish remote atomicity.
- [Provider identity](../../test/rp_analyzer_quality/evals/test_m22_fix03_review.py) was challenged offline. The judge remains off. Before another model display, independently confirm adjudication completion and the approved export digest. The original human release record alone cannot demonstrate either condition. The current display workflow still relies on the operator for this check.

## FIX-02 local evidence

The [joint record](M2_2_FIX_02_M2_EVAL_HANDOFF.md) at `85f0d6ec0c7607cba8752b84c3cadb07cfa94926` supersedes the prior evidence for testing. The entries above retain the earlier revisions. The fixes remain **In review** for tracking purposes. The original joint review led to FIX-03. The Owner decision is pending. [Independent results](../evaluation/M2_2_FIX_02_M2_EVAL_INDEPENDENT.md) and [original inputs](../evaluation/M2_EVAL_DATA.md) distinguish the denominators.

| Item | Local check and remaining boundary |
| --- | --- |
| REC-01 and M22-R1 | 38/38 retained. [Progress and publication](../../src/rp_analyzer_agent/investigation/__init__.py) rebuild review obligations, withdraw untrusted empty reads and retain sibling failures. [Direct checks](../../test/rp_analyzer_quality/evals/test_m22_fix02_claims.py), native checkpoints and 39 supplemental cases cover both barriers. Concurrent mutation of a real RP view is outside the study. |
| M22-R2 | All eight Suite projections retained. The legacy projection stays quarantined on ambiguous provenance. Five compatibility checks preserve reports and charges. |
| M22-R3 | [Delayed dispatch](../../src/rp_analyzer_agent/adapters/reportportal/durable.py) passed five deterministic windows plus three [database barriers](../../test/rp_analyzer_quality/integration/m22_fix02.py). The final ownership sample and a remote GET cannot be atomic. Preserve unresolved charges. |
| Independent evidence | [Scorer controls](../../test/rp_analyzer_quality/evals/test_m22_fix02_grades.py) and [recount](../../test/rp_analyzer_quality/evals/m22/fix02_recount.py) reject substituted provenance and a coordinated omission of A despite internally balanced charges. |
| M21-R4 and R5 | Deferred under the original triggers. Both follow-up failures reproduced. Keep the passing 23-item Core separate. |

The [judge study](../evaluation/M2_2_FIX_02_M2_EVAL_INDEPENDENT.md#analysis-after-human-admission) covered 40 synthetic reports and 112 valid responses. Leave the judge disabled. Seven first-answer false rejections per confirmation and one false acceptance on a repeat make automatic use unsafe. The sample contains no UNCERTAIN or NA labels. A separate read-only regression verified that log instructions supply no authority to change state. Company model endpoints remain unverified.

## Site checks and limits

| Area | Current evidence | Next owner and decision |
| --- | --- | --- |
| Reader and sample | [Local synthetic records](M2_1_HANDOFF.md#limits-and-rollback) used an administrator with project membership. Depth, list sizes and retry history are bounded. No atomic RP snapshot has been demonstrated. | Site and adapter owners · verify ordinary scoped access before the company trial. Keep wider hierarchies and concurrent changes outside measured coverage until tested. If a pinned view cannot be established on recovery, report the gap. |
| PostgreSQL | [M2.0-S1](M2_0_HANDOFF.md#shared-instance-and-permission-boundary) proved native checkpoint setup in the dedicated Analyzer database. Existing cluster-wide grants were left unchanged by owner decision. | Storage operator · confirm capacity, retention, backup and removal for the pilot. Use disposable storage for failure injection. Cross-database access tests remain out of scope. |
| Build and CI | Local macOS and Linux checks do not establish company readiness. | CI owner · verify the internal package source, target GitLab Runner and isolation for the [A/B jobs](M2_TASKS.md#m23-gitlab-and-pilot-exit) when authorized. Track the target environment under M2-CO-05. Keep the ordinary regression job independent of Phoenix and models. |

Keep the completed local [shadow evaluation](M2_TASKS.md#m2-eval-observe-and-evaluate) and [historical research limits](M1_REVIEW.md#evidence-limits) in their own records. Neither blocks the M2.2 recovery work.

## M2 carryover

**Owner scope decision · 2026-12-19** · [ADR-010](../adr/010-analyzer-service-boundary.md) · [Current exit criteria](M2_TASKS.md#handoff-and-exit-decision)

The M2 review covers **Investigation Core & Evaluation Readiness**. The integrated read-only pilot remains unverified. These entries preserve work that still matters after the scope change. They do not start M3 or close any existing defect. Record the responsible role, affected revision, independent evidence and decision before closing a row. Use the same ID in the next work order. No row authorizes access.

### Deferred integration and field work

| ID and state | Accountable role and trigger | What is missing | Evidence to retire the item |
|---|---|---|---|
| **M2-CO-01 · Deferred** | Service owner · M3.0, before offering a shared API | External callers need a stable submission, status, report and explicit reanalysis interface. Access to another actor's report is undefined. | Two clients use the same contract. Resolve actor and project on the server, validate each read, handle in-progress and duplicate requests, preserve old report revisions and reject out-of-scope access. Record the decision on cross-actor sharing. |
| **M2-CO-02 · Deferred** | RP adapter and recovery owners · M3.0, before claiming recoverable live investigation | M2.1 used local RP. M2.2 used a simulated RP origin with PostgreSQL. Live evidence may change on resume. | One authorized case traverses RP API, durable worker and report read. Exercise restart, late logs, reopen, changed retry and revoked access. Prove stable scope or stop with an explicit limitation. No duplicate publication, budget reset or use of stale evidence. |
| **M2-CO-03 · External dependency** | Automation and Dashboard owners · after the API contract is available | The caller chooses trigger timing, optional native-analysis wait, failure selection, grouping and presentation. These integrations belong to their respective projects. | Record the consumer agreement or a scoped decision to omit a consumer. Demonstrate one automatic and one manual client when integrated. Analyzer independently verifies readiness, subject, permissions, request identity and limits. |
| **M2-CO-04 · Deferred** | Site and evaluation owners · before expanding the live sample or any company trial | Ordinary reader and independent source reconciliation remain unverified. See **M21-R5** before expanding and **M21-R4** before enabling BFF navigation. | Admit stable authorized examples with both retry outcomes, a child-owned assertion and a second page. Independently reconcile source IDs, coverage and readings. Demonstrate denied and incomplete evidence. Document BFF status and unresolved limits. |
| **M2-CO-05 · Site evidence pending** | CI and platform owners · before claiming target Runner compatibility | Local A/B results do not establish target GitLab isolation, internal installation or access to an approved Phoenix destination. | Record the actual target revision, Runner, package sources, dependency isolation, job logs and sanitized artifacts. Exercise retry and optional B failure. Link any valid A/B evidence already obtained. If execution is unavailable, keep the corresponding job result blocked. |
| **M2-CO-06 · Deferred** | Service and storage operators · before live pilot exit or rollout | Capacity, retention, backup, cleanup, compatibility and operational rollback remain open. | Run the approved installation and drill. Stop admission, drain or pause, restore a compatible build and policy, reconcile in-flight work, quarantine incompatible checkpoints and verify authorized report reads. Document recovery limits, operator and disposal evidence. |
| **M2-CO-07 · Conditional** | Evaluation owner · before the next model-annotation display | A first human receipt alone can pass the current display path. The study is frozen. The model judge remains off. | Enforce both stages settled, adjudication complete, approved revision, prompt and export digest before any write. Demonstrate a valid synthetic control plus missing-stage, revision, prompt and digest negatives. Keep private labels and proxy results out. This item is separate from FIX-04 R5 teaching binding. |
| **M2-CO-08 · Residual limit** | Evidence owner · before relying on withdrawn timestamps or strengthening delivery guarantees | Removed evidence can leave a prior time diagnostic that cannot be proved again. A local ownership sample cannot make a remote GET atomic. | Distinguish historical diagnostics from verified current facts. Test withdrawal, restart, stale ownership and unknown delivery. Preserve charges for uncertain sends. Document or bound the remaining interval and obtain a scoped decision. |
| **M2-CO-09 · Future decision** | Domain and model owners · before M3 comparison or provider use | No live clearing attribution claim or approved internal model comparison follows from M2. A judge result cannot qualify an investigation model. | Agree one narrow business case and authoritative inputs. Freeze solvable and genuinely unresolved cases. Compare equal-evidence controls. Separately demonstrate approved provider compatibility, fallback and a disable switch before enabling a model route. |

### Items that remain in M2

FIX-04 covers the five [FIX-03 review follow-ups](M2_TASKS.md#fix-04-recovery-and-evaluation), A/B and independent verification. Keep the original REC-01 and M22-R1 through R3 entries in review until disposition. The two deferred M21 entries retain their existing IDs and triggers. Preserve core authorization, deduplication, revision history, recovery and budget invariants in M2. An outstanding defect or a failed A/B check cannot be reclassified as carryover to make the closeout pass.

### Local closeout evidence · 2026-12-19

At `505c1ae33198110a7dd2519090b820982a57341b`, REC-01 and M22-R1 through R3 remain **in review**, together with FIX-04 R1–R5. See [tested evidence and replay](M2_CLOSEOUT_HANDOFF.md#reproduction), [independent evaluation](../evaluation/M2_CLOSEOUT_INDEPENDENT.md) and the [MR regression entry](../../ci/regression.sh). The original 45, 32, 21 and 12 case cohorts are retained. The matching 14 new native assignments moved from 10 to 14 satisfied. The two application builds and the original archives identify separate comparisons.

- **M2-CO-05** remains blocked at the site. Both local platforms ran 553 methods and 14 native cases each. The separate [quality job](../../.gitlab/ci/phoenix.yml) prepared identical summaries on both systems. The host Phoenix experiment verified 20 tasks and 220 CODE results. Neither target Runner job has run.
- **M2-CO-06 and 08** retain operational and dispatch limits. Local stores and login files were cleaned. Pre-change denied snapshots without the withdrawn ownership check require explicit handling. Four such controls refused before a sibling GET or publication. No live migration or rollback is established.
- **M2-CO-07** stays open. Synthetic teaching receipts now bind H7X4 to the correct input, installation, assignment and replay. No human or model study was reopened. M2-CO-01 through 04 and M2-CO-09 keep the same triggers, responsibilities and closing evidence above.

### Second-line follow-up · 2026-12-20

**M2-L2-01 and M2-L2-02 · In review.** At `c4c16d4`, local Docker operations use the validated socket and both expiry probes require a settlement at or after the effective SQL deadline. See the [follow-up handoff](M2_L2_HANDOFF.md) and [independent evaluation](../evaluation/M2_L2_INDEPENDENT.md). M2-CO-05 still requires both site runs. M2-CO-08 retains its transport limits. The expiry changes affect evaluation only.

#### M2-CO-10 · Linux clock ordering · Open

The [first Linux FIX-04 run](M2_L2_HANDOFF.md#evidence) at `c4c16d4` passed 13/14. In `denied_distinct_review_a_intact`, the SQL timestamp for reservation 21 was 664,854 microseconds earlier than the settlement of request 20. Worker timestamps also moved backward. An isolated rerun at the same revision passed 14/14. The cause remains unknown. Keep both results and the strict ordering check.

The recovery owner will cover this in **M3.0-D, test D04** while other work proceeds in parallel. Reproduce the backward step in a controlled recovery test and compare it with an ordered run. Verify that the time reversal cannot extend a lease, restore budget or permit publication of an unverified report. The runtime owner will also check the target Runner during M2-CO-05. Keep this item open pending independent evidence and a documented disposition of the timing risk.

**M3.0 follow-up · 2026-12-21.** The controlled D04 reversal was rejected. The original host incident remains unexplained. Keep this item open for the target Runner check and retain both original outcomes. See the [local integration review](M3_0_REVIEW.md).

### M3.0 local evidence · 20 December 2026

**Local integration only.** Reviewed at `884077e83a7069f7e2440e31a3f4c98bbe00707f`. See the [joint handoff](M3_0_HANDOFF.md), [service design](M3_0_SERVICE.md) and [independent evaluation](../evaluation/M3_0_INDEPENDENT.md). The historical entries above retain their original scope. See the [scope decision](M3_0_REVIEW.md) for what remains open.

| Item | Observed scope and outstanding decision |
| --- | --- |
| M2-CO-01 | One persisted original, two authorized callers, exact retries, scoped status and history, explicit reanalysis and immutable prior report. Sharing requires a current operation grant and the exact stored binding. Human authorization is a simulator contract. Review before offering the endpoint. |
| M2-CO-02 | Local RP S1 with the Owner-authorized administrator exception. The resumed revision retained its original deadline, 12 charges and item checkpoint, then finished in generation 2 with one report. Mutation and revocation used a controlled source. Ordinary project access and concurrent changes on real RP remain open. |
| M2-CO-03 | Only the [caller examples](../../examples/m30/) and [wire contract](m30-openapi.json) are supplied. External owners still control selection, timing, human authorization and integration. |
| M2-CO-04 | The single historical S1 includes a child-owned assertion on page two. Independent direct reads agreed. Wider live retry coverage, ordinary account verification and company authorization remain open. M21-R4 and M21-R5 retain their original triggers. BFF stayed off. |
| M2-CO-06 | Verified disposable-store admission limits, drain, pause, same-build readback, refusal of incompatible layouts and cleanup. Heavy concurrent disposable instances produced deadline and lease pressure. Do not infer throughput, production retention, backup, downgrade or restore compatibility. |
| M2-CO-08 | Verified scoped withdrawal, unknown sends, source comparison, stale-writer fencing and clock-order stops. No guarantee of an atomic external GET, snapshot consistency between checks or independently recoverable historical timing after withdrawal. |

The Linux clock observation at `c4c16d4` remains unexplained. The first 13/14 and the later 14/14 are separately retained. A controlled reversal of 664,854 microseconds remains invalid. M2-CO-05, 07 and 09 are unchanged. No site, model, judge, deployment or later-phase work follows from this handoff.

### M3.1-FIX and M3.2 · 21 December 2026

**In review** · F `b597c01` · T `046046e` · [Joint handoff](M3_1_FIX_M3_2_HANDOFF.md) · [Independent results](../evaluation/M3_2_INDEPENDENT.md) · [Reproduction](M3_1_FIX_M3_2_RUNBOOK.md)

| Owner and trigger | Open item and required check |
| --- | --- |
| Service · before accepting F | F03 and F04 remain open. Preserve observed time and scope in the final report. Recheck same-request receipt and expiry conflicts, long fields, revocation and valid facts now rejected. [Scope regressions](../../test/rp_analyzer_quality/m31/test_scope.py) and the original 19 checks alone miss these failures. |
| Storage · before taking F independently | F had two deadlocks in 43 default cases. T passed all 43 after changing the row lock. Repeat the competing pin and renewal probes and the full default suite under independent review. The SQL change is absent from F. |
| Domain and service · before broader use | D04 and D05 remain open. Distinguish closing observations from assertion values, check the selected clause and missing receiver, retain suspension, cancellation and business day. Add the revealed regressions to [integration checks](../../test/rp_analyzer_quality/m32/domain/test_integration.py). Test cross-revision CCD and the simulator limits X03/X05 separately. Owner decisions remain pending. |
| Evaluation · before a new confirmation | Preserve all original scores. Extend [grader controls](../../test/rp_analyzer_quality/m32/evaluation/test_grade.py) for equivalent Chinese expressions, split table anchors and non-waiting checks. Use new independent events. Model quality, production transfer and time saved are unknown. |
| Operations · before portability claims | Repeat on a host with synchronized clocks and ordinary Docker port forwarding. Retain the native launcher failure and local bridge evidence. Phoenix access requires the private local store and authentication. |

### M3.1 local evidence · 20 December 2026

**In review** · Tested `cbe63eda7ed81561c43f14f83c42635ceba866ee` · [Joint handoff](M3_1_HANDOFF.md) · [Reproduction](M3_1_RUNBOOK.md)

| Owner and trigger | Evidence and remaining limit |
| --- | --- |
| RP and recovery owners · M2-CO-02 and M2-CO-04 | Four isolated Cucumber failures with separate ordinary writer and reader identities, including a native passing retry. [Archived controls](../../test/rp_analyzer_quality/m31/test_rp_semantics.py) distinguish the original report total from the component. The application issues GETs. The MEMBER role does not establish platform-enforced read-only access. M21-R4 and M21-R5 remain open outside this sample. |
| Runtime owner · M2-CO-06 and M2-CO-08 | The first candidate stopped before a forced interruption on CLOCK_UNCERTAIN. A second attempt stopped short of the intended marker after a pending retry-link read. Separate the local arm64 host and its emulated amd64 disposable database from the historic Linux result. Keep the clock and lease fences. Verify native database timing and load before any service sizing or availability claim. |
| Investigation owner · before extending the log profile | A missing owner can hide opposition. Withhold comparisons on scoped loss while retaining unrelated observations. [Fault controls](../../test/rp_analyzer_quality/m31/faults/README.md) cover a parent and direct child steps. General nesting, an atomic RP snapshot and arbitrary report dialects remain unverified. |
| Evaluation owner · before any change to the model decision | [Independent evaluation](../evaluation/M3_1_INDEPENDENT.md) uses synthetic inputs and a fixed rubric. Repeated calls and paired evidence deletions share events. Any follow-up informed by the revealed results needs new confirmation events. Separate credential provisioning, fee verification and company-data authorization remain outside this local experiment. |

### M3.2-R local evidence · 22 December 2026

**In review (engineering blocked — `E06 = FAIL`, `D04 = FAIL`)** · Candidate `T = 5f4c16d8dcb4fd6cc85cab0b0b351074a840f20d` · [Joint handoff](M3_2_R_HANDOFF.md) · [Runbook](M3_2_R_RUNBOOK.md) · [Independent evaluation](../evaluation/M3_2_R_INDEPENDENT.md)

All prior open items (`REC-01`, `M22-R1..R3`, `M21-R4/R5`, `M2-CO-01..10`, `H01/H02`) remain open under their original triggers and are NOT automatically closed by this local LAB study.

| Status and category | Owner and trigger | Observed evidence, root cause, and required `T2` check |
| --- | --- | --- |
| **F03, F04, D05 · Verified in M3.2-R path (In review)** | Service & domain owners · before closing legacy FIX items | Independently verified PASS on clean `T` through final authorized GET (`F03`: same-request `ACCEPTED vs EXPIRED` terminal conflict, explicit expiry citing `GU2R-03`, missing-receipt `receiving_confirmation` gap; `F04`: subject/timepoint/round/revision preserved; `D05`: `SUSPENDED`/`CANCELLED` query observations and assertion actuals). Non-blocking note: `F03` conflict claim itself omits `rule:GU2R-03` while its underlying expiry fact cites it. Historical `08c0b4c` checkout retained unchanged. |
| **D04 · Open (`FAIL`)** | Implementation & domain owners · before `T2` freeze | Closing-query `close_返回`/`close_结果` role separation (`observed`, `GU2R-03`) and `give_up_pack 0.2.0` unit rules PASS, **but two E2E defects remain on `T`**: (1) `m32r/simple.py` drops `actual=PENDING` on the 15:30 assertion line of `close_返回`/`close_结果`; (2) `dev-01-remove-readback` `assertion_only` discrepancy cites `GU2R-04/05/08` and omits `GU2R-06`, while `gap:missing_readback` has empty `rule_ids`. Fix both and add end-to-end assertions. |
| **M32R-E06-01 · Open (`FAIL`, Blocker)** | Implementation B owner · before `T2` freeze | `WRONG_BINDING` (4 instances on `R-D`): `m32r/domain_tools.py` emitted a second target `account` discrepancy for a `REJECTED` neighbor request (and similarly on pure `EXPIRED` sweeps). Gate discrepancy generation on `status == ACCEPTED` and target assertion isolation. |
| **M32R-E06-02 · Open (`FAIL`, Blocker)** | Implementation B owner · before `T2` freeze | `WRONG_BINDING` (6 instances on `R-D`, affects all new arms `R-S..R-E`): `m32r/simple.py` keyed result rows by receiver account instead of `request_id`/`leg_id`, causing two distinct requests sharing a receiver account to generate false `CONFLICT` claims and hide a real price discrepancy. Also add explicit result-query mapping-line parsing to `simple.py`. |
| **M32R-E06-03 · Open (`FAIL`, Blocker)** | Implementation A/B owners · before `T2` freeze | `ASSERTION_AS_READBACK` (6 instances on `R-D`, 14 on `R-D0`): on a removed-readback (assertion-only) case where `R-S` succeeded, model extraction classified an 08:00 rollover opening line (`book revision ... status ACTIVE`) as `result_readback`, and `m32r/verify.py` accepted it by substring match. Reject rollover/opening lines as independent result readbacks. |
| **M32R-UNIT-01 · Open (High impact)** | Implementation B owner · before `T2` freeze | Defaulting missing table price units to `points` collided with ISO currencies (`HKD`/`USD`/`CNH`) extracted from prose, triggering false same-value conflicts (`54.2 vs 54.2`, etc.) and false `incompatible_unit` stops across confirmation cases. |
| **M32R-RULE-NEG · Open (Experimental finding)** | Prompt & domain owners · before enabling model rules | Injecting `mcs_lab.give_up 0.2.0` rules into extraction degraded main strict accuracy by **`-14.58%`** (`R-D 31.25%` vs `R-D0 45.83%`, 95% CI `[-27.08%, -2.08%]`), increased fallback (`12.5%` vs `9.4%`), `PARTIAL` invalid refs (`9` vs `2`), link rejections (`51.7%` vs `43.7%`), and P95 latency (`75.2s` vs `64.3s`). Default to unprompted/minimal extraction until proven otherwise on fresh unseen events. |
| **M32R-REWORD-01 · Open (Generalization gap)** | Implementation & prompt owners · `T2` | All 7 arms scored **`0.00%`** on the 4 bilingual paraphrase / split-header `reword` confirmation variants (and `dev-04-reword-prose` showed model variance in live showcase). |
| **M32R-EXPLAIN-01 · Open (`R-E` kept off)** | Implementation A/B owners · before any `R-E` use | Although `R-E` kept `facts_sha256` bit-identical (`84/84`) and helped on CCD `E16` (`helpful=9`), 88.1% emitted empty hypotheses and **12/84 were `harmful`** (8 degraded `next_check`, 6 advising `"无需进一步检查"` on real failures). Keep `R-D` deterministic template; compress `R-E` context (`19k -> <4k` tokens) and hard-block no-further-check / target-dropping rewrites before reconsidering. |
| **M32R-PERF-01 · Open (`6/8` targets exceeded)** | Implementation & platform owners · before `T2` | Exceeded `FREEZE.md` local P95 targets on `R-C` extraction latency (`75.2s > 65s`), PG replay (`4.73s > 2.5s`), composite `R-D` E2E (`79.3s > 68s`), extract max tokens (`19,420 > 16,000`, 1 truncation at `16,367`), `R-E` tokens (`P95 19,045 > 16,000`), and combined `R-D+R-E` tokens (`P95 37,470 > 32,000`). |
| **M32R-EVAL-01 · Open (Grader V2 + human review + cost)** | Independent evaluation & owner · before `T2` confirmation | Track 1 verbatim frozen `grade.py` scored `0/544` due to `20,972` `UNSUPPORTED` flags on grounded extra atomic facts/links + 3 regex gaps (disclosed alongside contract-faithful Track 2 without altering frozen files). Fold Track 2 rules into Grader V2 for fresh `T2` events. Actual API USD rate (`cost_usd`), `thinking_tokens`, `cached_tokens`, and independent human blind review (4 `indeterminate` hypotheses + readability) remain `UNKNOWN` / pending. |
| **M32R-PACK-01 · Pending Owner approval** | Project owner · before any production/company use | `mcs_lab.give_up 0.2.0` (`4c71bd13...`) is `LAB_REVIEWED` only (`owner_production_approval = PENDING`), scoped to synthetic MCS `3e7fe9f` LAB. All M3.2-R paths remain default-off (`log_profile="off"`). |
