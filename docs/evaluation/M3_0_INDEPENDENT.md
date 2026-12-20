# M3.0 independent evaluation

**First line · 20 December 2026 · Architecture Review pending**

Candidate `884077e83a7069f7e2440e31a3f4c98bbe00707f` was compared with baseline `9c130079d2661026e5631d4e66f7c3e5d6ed3b06`. [Service contract](../phases/M3_0_SERVICE.md) · [Joint handoff](../phases/M3_0_HANDOFF.md) · [Public replay](../../test/rp_analyzer_quality/m30/evaluation/README.md)

## Admission and separation

The Test Data Producer supplied `m30-rp-v1` at `ae952b4b0c7f78ee29a731626eb7a5d45eb126d3`. I cold-built the package from an archive of that revision with Python 3.12 and `-BS`. The two producer controls passed. I checked the project and reader pair, UUID and parent coherence, same-name collision, opposing retry histories, exact page order and membership, denied or missing second page, one malformed assertion, the replacement and insertion, and the clock pair. Both projects have 31 views. The eight interruption points are schedules. The source is GET-only.

The independent evaluator froze the rubric before seeing candidate output. SHA-256 digests follow.

| Record | Value |
| --- | --- |
| Independent rubric | `4c0dd022e6ef8e177e091cca92e90bf18aec3d18c58a9ad88ce33da5b8282780` |
| Admitted bundle | `bbf490159243fc97a0a146641eff880513071d7a9f79f33533e19c179bed1727` |
| Adjacent controls | `db379e4b0dc482dd41c37dbeb51f2d53bcd339c2fe2ec455909e9f088b76bb92` |
| Supplement after local identity exception | `fe6419f87010d0fa416f95c2e05d9a66df010136eef0e2912d9eae22c80436de` |
| Service wheel | `c0e92eb601c9f7baec766723a90414521504528b97e3e1bbbde967ac901bd08b` |
| Dependency lock | `d7ac1a9980ba67b3b712ba197b63b6eedb6d02b7e9eca54af92b6c61d28d9807` |

Producer, evaluator and developers worked in separate checkouts. The evaluator held the reference and additional checks in a restricted directory. The [runner](../../test/rp_analyzer_quality/m30/evaluation/__main__.py) compared 42 installed Python files with clean Git sources and wheel entries. API and Worker child processes use the installed package in isolated mode from temporary directories. The source receives only its synthetic reader tokens and neutral data. The fault launcher receives an event selector and output path. No answers, suite labels or grader credentials are passed to the service. The roles share the host OS account, so file permissions and process separation alone cannot defend against a hostile host operator. No live model, external judge or telemetry export was used.

For each assignment one terminal observation was required. A missing prerequisite blocks that lane. A mismatch fails the relevant check. Runs use a 45-second transition bound, 200-second story bound, usually a 120-second total job deadline and a 96-GET limit. The depletion and expiry controls use 12 GETs and one second respectively. The evaluator holds admission with a test heartbeat in the disposable database until deterministic dispatch. Operational controls and both demonstrations use actual daemon heartbeats. There is one API process per test installation, and competing Workers run as independent processes. The application never receives control of the expected result.

A preliminary pass at `304210c` exercised the 43 public scenarios and three adjacent controls successfully. The three additional checks used `88b03b5` before the administrator exception was integrated. Those development counts remain separate. The first baseline inventory attempt omitted the M0 labs in the temporary archive, yielding three import errors. Restoring the baseline labs produced the full 553 method IDs before comparison. No skipped check was treated as a pass.

## Independent challenges

- The largest signed 64-bit identifier is a legal queued request. Adding one must fail without any source call or orphan key. This separates syntactic admission from RP resolution.
- A single caller reused key text on submit and revise while changing only the opaque requester. The operation change permits a fresh mapping. Two eligible same-project parent IDs with the same revise key must conflict. A fresh key can still revise the second parent.
- A project remained visible while the only decisive log page became forbidden. The issued report must be withheld and become readable again with its original identity on restoration. An in-flight withdrawal instead leaves the independently established failure and a limitation. The log read refusal never proves absence.
- A changed assertion with unchanged log ID, total and page tests content stability. An administrator response on the ordinary reader path must stop before any business GET.
- The evaluator recomputed correspondence between exact revisions, report identities, SQL generation and source pages. A valid receipt must pass. A mismatched build, changed report ID, fabricated pass with absent publication, wrong revision, missing page denial and stale generation must all fail.

## How to follow an interrupted page

Use the `page-one` assignment from [the replay](../../test/rp_analyzer_quality/m30/evaluation/recovery.py) and compare the `late` and `replaced` cases. The [source](../../test/rp_analyzer_quality/m30/data/source.py) records the request before releasing the reply. The [fault launcher](../../test/rp_analyzer_quality/m30/evaluation/fault.py) exits after the first logs page is saved. Verify the initial attempt prefix, native pointer and logical actions in SQL. On takeover [compare_sources](../../src/rp_analyzer_agent/service/evidence.py) must make a fresh read even though the page leads the persisted graph. [Reconciliation](../../test/rp_analyzer_quality/m30/evaluation/reconcile.py) checks the source body digest, metering, graph steps and report owner. With an unchanged prefix the last page supports the mismatch. A new row or same-size replacement stops the old revision before any statement can combine the views.

## Local RP under the Owner's exception

The original ordinary-project-reader clauses of H01 and H02 remain **BLOCKED**. The Owner explicitly permitted an administrator token for this local exercise. The account had the administrator and project manager roles. It cannot demonstrate isolation between independent ordinary upstream accounts. The two approved administrator subtrials were evaluated separately. A successful result on that path does not authorize a site rollout or wider access.

I independently checked the single previously approved S1 sample through the installed loopback GET transport. Every business GET had a fresh membership GET before it, followed by one final membership check. There were 19 GETs in the preflight and 19 at the tested revision. The reader, completed failed launch, simulation marker, no-retry history, suite, original and two direct nested children matched the narrow scope. The first child had zero records. The other had 21 distinct records in strictly decreasing event time, with the sole structured status assertion in the last row. No record was selected by name alone.

| Tested administrator subtrial | Independent comparison against the direct sample and retained SQL |
| --- | --- |
| H01 uninterrupted · PASS on lower-concurrency repeat | One CI receipt, one original report, three graph actions and 38 physical GET reservations. The Dashboard projection identified the original and the nested child's assertion. UUID fingerprints, ordered event digest and assertion digest matched the directly observed sample. |
| H02 recovery · PASS on lower-concurrency repeat | Explicit revision 2 was interrupted after the inventory checkpoint and twelve GETs. Its replacement took generation 2, retained the exact SQL action and request prefix, and completed on 51 GETs. Six prior paths were checked again with a fresh membership and six identity/data pairs. Both reports agree on all business content and have different IDs. |
| Separate views and restore | Five authorized views each performed 19 fresh GETs. All 95 checks were separate from the two job budgets. The service refused new admission during drain and returned the original report after same-version restart. Legacy setup refused the service database. Cross-version downgrade was not tested. |

The direct readback and ledger describe the inspected fields at those instants. There was no independent capture inside the RP server. A matching observation cannot prove an atomic snapshot or exactly-once transport. The read-only rehearsal did not modify users, projects or RP records.

## Baseline checks

The 553 baseline method IDs were rediscovered independently. The count breakdown is 78 unit, 55 contract, 17 system, 11 producer, 58 grader and 334 runner. The additional 14 runner entries shown by the older FIX-03 comparison already belong to B. The 13 CI controls are separate. The [historical handoff](../phases/M2_L2_HANDOFF.md) remains authoritative for its first Linux 13/14 and subsequent 14/14. The cause of the earlier time reversal remains open.

For D04, I ran the unchanged [FIX-04 audit](../../test/rp_analyzer_quality/evals/m22/fix04_audit.py) on the fresh candidate's `denied_distinct_review_a_intact` receipts. The control changed only reservation 21 relative to settlement 20 on the same SQL clock. Equality survived. A lead of 664,854 microseconds failed the strict settlement order predicate. The service test separately altered reservation 2 before takeover. It must terminate without a report.

Each platform passed all 553 methods with identical discovery, execution and pass lists and no additions, removals, errors, failures or skips against B. Both ran 13 CI controls, one interrupted duplicate and 14 native FIX-04 assignments. I compared the CI test names against the verbose control log, checked the group method lists separately, reconciled the synthetic journals, and replayed all 14 native receipts per platform. The Linux and macOS counts are two executions of the same inventory. The 19 new service and input checks are separate. The macOS supplement passed 11 focused Worker assignments, 36 direct and five clock checks, seven public M2.1 replay cases and five storage checks. Its 53 M2.1 methods belong to the 553 above. The supplemental scheduler was stopped after the initial lanes and the narrower Worker selection ran separately. The archived historical cohorts were rescored offline. See `supplement/summary.json`. The legacy-layout demonstration used a rebuilt B package. T refused initialization against the recovery role and database.

## First attempts and repeat scope

The formal launch ran three independent PostgreSQL installations concurrently with the demonstration and baseline lanes on an arm64 host running emulated amd64 PostgreSQL. The one-second test lease left little margin. The evidence shows delayed progress and repeated ownership changes. Host resource contention is plausible but its mechanism was not isolated. The following failed observations remain in the assignment record.

| Initial evidence | What happened |
| --- | --- |
| projects, history, total | The 45-second transition limit elapsed. The snapshots showed generations 11, 9 and 16 respectively. No report was published. |
| capacity, competition | I suspended two overloaded test controllers and their workers to remove simultaneous activity. Both lost the scheduled timing window. They require fresh runs. |
| changed_uuid | A third generation stopped with SOURCE_CHANGED. The expected exactly-one takeover predicate rejected the extra generation. |
| reordered | The process had only saved two requests at the deadline. The scheduled page interrupt was never reached. |
| First synthetic demonstration | Revision 1 reached generation 7 and committed once with 24 charges, including four unresolved reservations. The demonstration's strict equality between reservation and source counts failed. The journal was unavailable after disposal. |
| First administrator demonstration | UPSTREAM_ERROR before publication. The temporary database was disposed before its request details could be exported. No source-count or root-cause assertion is possible for this run. |

The public checks did not relax the deadlines or alter ownership assertions on replay. The standalone controls in `demo-checked.json` and `real-checked.json` cover the subsequent lower-load demonstrations only. The first observations remain an open reliability limit. In particular the repeated claims under load do not justify a throughput claim or a site lease setting.

## Decision by scope

**24 groups met in the local scope after replay. Two ordinary-reader groups remain blocked.** The first public series recorded 36 passes and seven failures out of 43. All seven passed on a fresh isolated database with the same tested SHA, input bytes, Python environment and limits. The other six assigned stories passed separately. One positive and six contradictory grader checks made their expected decisions. The final 49 assigned stories include 59 revisions and 31 publications. They recorded 816 Worker reservations and 328 view reservations against 1143 journaled requests. A deliberately interrupted reservation had no corresponding send. Each unresolved slot retained its original debit. The counts describe these assignments only.

The controlled end-to-end repeat outside the evaluator stories had 18 original and 25 recovery GETs plus 45 separate report checks. The revision 2 interruption preserved six requests. The independent recount matched the full source journal, both exact reports and the retained checkpoint. The local service is ready for second-line review under the stated limits. No field, ordinary-reader, provider or root-cause accuracy conclusion follows.

| Group | Result | Decisive observation |
| --- | --- | --- |
| A01 | PASS | Eight operations and nine examples match both schemas. Independent CI exited with 202 and a queued SQL revision visible after API restart. |
| A02 | PASS | Invalid, duplicate, excessive and forged body or header fields yield 422 with no allocation. Maximum int64 passes syntax, the adjacent integer is rejected. |
| B01 | PASS | Unknown and disabled callers cannot replay. CI can submit but cannot report or revise, including with a requested-by declaration. |
| B02 | PASS | Same numeric target on two bindings gets two IDs, reports, readers and log references. The two-project backend read each report in the selected scope after restart. |
| B03 | PASS | Backend stopped locally after user grant withdrawal. Four ID routes reject a crossed object exactly as an absent object, then reject a revoked project. |
| C01 | PASS | Eight concurrent sends gave one 202 and seven 200 replies. An independently discarded response left one recoverable original request. |
| C02 | PASS | Cross-caller race converged. Changed target conflicts, changed operation separates keys and the same revise key on a second ID conflicts. |
| C03 | PASS | Queued pending and mismatched subjects stopped for distinct reasons. Explicit retry after readiness completed. Same-name peer and retry references retained the chosen original. |
| C04 | PASS | Both global and per-project capacity one admitted exactly one contender. Replay and lookup remained available. The refused key became usable upon release. |
| D01 | PASS | Two polling workers claimed once. A late sender resumed after takeover without changing generation, checkpoint rows, evidence or publication. |
| D02 | PASS | Interrupted before graph, at reservation, after dispatch and after page one. Original deadlines and charges persisted, including unresolved slots. Revalidated page prefix completed with two logical steps. |
| D03 | PASS | After terminal checkpoint, successor published once. After durable commit no new generation, report or source reads occurred before viewing. |
| D04 | PASS | Queue expiry issued no GET. Depletion stopped without publication. A SQL reservation 664,854 microseconds early stopped for clock uncertainty. Ordered case completed. Original replay scorer retained its strict order. |
| E01 | PASS | Last row on page two supported the mismatch. Only complete zero proved empty. Truncated, forbidden, timed out and invalid observations preserved distinct limitations. |
| E02 | PASS | Late, replaced, reordered and edited logs plus reopened, changed UUID and changed retry controls stopped the affected revision after fresh reads. Explicit later revision remained separate. |
| E03 | PASS | Membership loss during recovery or publication prevented a report. View refused on reader or decisive range loss. Timeout yielded 503. Narrower publication retained only the independently supported failure. |
| E04 | PASS | Stable takeover preserved earlier actions and physically rechecked the prefix. Altered checkpoint binding stopped incompatible without a new revision. |
| F01 | PASS | Active and stale parents conflicted. Two competing keys produced one child and a single recoverable successful key. |
| F02 | PASS | Old key and report stayed bound while newest was pending then stopped. Exclusive history cursor returned revisions one and two in order. |
| F03 | PASS | Exact report ID, claim disposition, supporting evidence and scope match committed state. Invalid assertion returned a completed evidence gap. Pending and absent reports stayed distinct. |
| G01 | PASS | Live remained available during worker and DB outages, readiness and new work failed closed, then a real daemon restarted and completed the original path. |
| G02 | PASS | Stopped admission, replayed an old key and drained. Same-build restart preserved the report and charges. Unknown marker and legacy setup refused the incompatible layout. |
| H01 | BLOCKED | Owner-approved administrator S1 comparison completed with one publication and independently matched source identity, order and assertions. Ordinary project account remains unverified. |
| H02 | BLOCKED | Owner-approved administrator S1 recovered the same revision in generation two with unchanged deadline and logical prefix. Ordinary project account remains unverified. |
| H03 | PASS | Cold installation and baseline methods checked by identity. CI controls, native FIX-04 and affected historical paths checked separately by platform. |
| H04 | PASS | Clean reconstruction matched the wheel, lock, input digest, two demos and exact projection. One valid control accepted and six altered receipts rejected. No model invocation. |

## Evidence map

Use the local handoff checkout under `artifacts/m3-0/884077e/evaluation/`. The source and report records are synthetic. Credentials and raw RP responses are absent. The independent grader and detailed references remain in the restricted evaluator directory outside the wheel.

| Question | Local evidence |
| --- | --- |
| Which assignments were frozen and executed? | `assignments.json`, `commands.txt`, `reconciled.json`, `RESULTS.csv`, `preflight/` |
| What happened before the second attempt? | `first-attempts.json`, `public-1/`, `public-2/`, `public-3/`, `repeat/`, `../first/` |
| Are neighboring cases distinguishable? | `adjacent/`, `adjacent/tamper-checks.json`, `exception/` |
| What did the independently read upstream sample support? | `direct/facts.json`, `direct/requests.jsonl`, `real-checked.json`, `../real/prefix.json`, `../real/observations.json` |
| Was a report or revision substituted during restore? | `demo-checked.json`, `../demo/rollback.json`, `../real/rollback.json`, `../legacy.log` |
| Which old controls still apply? | `baseline.json`, `ci-ids.json`, `methods-{mac,linux}.json`, `clock-{mac,linux}.json`, `../supplement/summary.json` |

To repeat the public suite from a clean checkout of T, install the service wheel outside the source directory and follow the [public runner](../../test/rp_analyzer_quality/m30/evaluation/README.md). Use one active installation first. The checks do not require this task's ZIP. The per-shard commands record the original partition and all repeats. Review the original failures alongside later successes. For the next decision, verify an ordinary account and repeat the two live checks, then measure lease behavior under the intended workload before selecting an operating limit.
