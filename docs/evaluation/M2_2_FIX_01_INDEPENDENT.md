# M2.2-FIX-01 · Independent evaluation

**First line · 2026-12-13 UTC · Pending architecture review and owner decision**

[Handoff](../phases/M2_2_FIX_01_HANDOFF.md) · [Original evaluation](M2_2_INDEPENDENT.md) · [Independent evaluation protocol](README.md)

The Independent Evaluation Agent froze and admitted the cases, examined the public input changes and ran the additional trials. The Test Data Producer Agent supplied the [new inputs](../../test/rp_analyzer_quality/evals/datasets/dev/m22/fix01.py). The delivery lead supplied the installed packages, disposable databases and the original matrix run. I checked the saved worker replies against the simulated server and SQL. The [grader](../../test/rp_analyzer_quality/evals/m22/fix01_grades.py) uses the public records and contract to check the answers. The application never provides the expected decision.

## Revisions and admission

| Record | Identifier |
| --- | --- |
| Baseline and installed wheel SHA-256 | `cd81aac4b6c08bb70239b072cd4e57e9206c4e2f` · `3f27a5b85901608338bd8ccfd9f4b60ac5d4883ae8eab0481b95545afe885395` |
| Tested commit and installed wheel SHA-256 | `7fd66c94fb72fde7c65a5ef0ed86366cb069d378` · `02d3475568f67e4fce2702ca246a9013ff7dbd2bd1025f7aace6ff29a1e6bf2e` |
| Local inventory frozen at 14:12 UTC before candidate output | `855fccf745de7f515f3e40d51e8a1c9089a359ad66485233cce2dae45fb79851` |
| Original scripts, unchanged | `d68bd0caa88fb0bc7a039f7b01f7e02eb7cfc42c0728f0bd61e4e086ee4fea79` |
| Additional inputs, m22-fix01-v1 | `d9cc29390ce5763a25ab1aaf251a20957d9650f5df7219a734e2b9a310899682` |

The [independent admission check](../../test/rp_analyzer_quality/evals/m22/fix01_admission.py) rebuilt each inventory twice in empty directories with site packages disabled. It compared the original complete, peer and distinct records, all eight Suite variants and the one-page boundary controls. The additional bundle has 19 sources, five mutations, 11 semantic restart scripts, eight Suite scripts, three legacy schedules and eight clocks. One missing input blocks the lane. Each formal assignment ran once. The 24 direct checks and 32 worker trials have separate keys from the original 45.

## Baseline and grader development

A development rehearsal using the old build for both sides started all 56 assignments, with zero skipped or blocked. It saved 55 complete observations. The initial checker marked 26 pass and 30 fail, including one incomplete execution. These are development diagnostics with the proposed stricter storage and clock contract.

- Seven semantic restarts retained a complete report despite the contradiction. The two mid-investigation mutations still reached both children's logs. In the sibling control A's assertion was valid, but B's contradiction went unreported.
- Objects, arrays and floats produced six unsafe complete reports across uninterrupted and resumed paths. Eight further failures concerned storage representation. Explicit null lacked proof of its original type and integer, boolean and empty-string parents were saved as successful reads even though the graph stopped correctly. Both old ambiguous projections resumed on the old build.
- Five timed launch cases used excessive time or dispatched too late. One additional synthetic takeover raised the test ledger's late-save error before a full observation could be saved. The real SQL takeover stopped the prior owner correctly. Database expiration also prevented a send, but left the reservation unresolved.

The early preview started and completed 56 observations, with zero skipped or blocked. The first checker accepted 53. It rejected the three child-invalid cases because it knew only the older generic advice. The reports retained the independently supported claims and provided specific child guidance. I added strict checks for `invalid_child`, its advice and the retained A citation. Rechecking those three original records confirmed the expected behavior. Before the formal run I also required `invalid_time` and checked the distinct advice for a withdrawn assertion. The [seven offline grader tests](../../test/rp_analyzer_quality/evals/test_m22_fix01_grades.py) include missing inputs, crossed support, stale decisions, lost independent facts, omitted limitations, wrong advice, ambiguous root evidence, stale timeouts and double charges. Both rehearsals exited 1. No assignment was removed or replaced.

## Formal worker and direct checks

| Separate lane | Assigned | Started | Completed | Passed | Failed | Skipped | Blocked |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original worker matrix | 45 | 45 | 45 | 45 | 0 | 0 | 0 |
| Additional worker trials | 32 | 32 | 32 | 32 | 0 | 0 | 0 |
| Ordinary graph reads | 16 | 16 | 16 | 16 | 0 | 0 | 0 |
| Controlled clock and transport | 8 | 8 | 8 | 8 | 0 | 0 | 0 |
| Offline grader controls | 7 | 7 | 7 | 7 | 0 | 0 | 0 |

All three formal commands for the original matrix, additional inventory and grader controls exited 0. The [process supervisor](../../test/rp_analyzer_quality/integration/m22_fix01.py) sets pipe barriers and serves only the selected synthetic GET. The [accounting checks](../../test/rp_analyzer_quality/evals/m22/fix01_audit.py) join each observed send to the job, revision, execution, generation, request path and sequence. A temporary SQL audit trigger counts every committed insert, update and delete. Trials ran on macOS with PostgreSQL 18.6 in local disposable containers. Each additional worker trial had its own job and revision, 24 physical slots, three actions, three reads, a 120-second SQL deadline and a 30-second reader window.

| Additional group | Cases | Workers | SIGKILL | Business GETs | Membership | Occupied | Inserts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| R1 native checkpoints | 11 | 22 | 11 | 91 | 121 | 212 | 10 |
| R2 uninterrupted | 8 | 8 | 0 | 36 | 44 | 80 | 8 |
| R2 restart after Suite save | 8 | 16 | 8 | 36 | 52 | 88 | 8 |
| R2 baseline to candidate | 3 | 6 | 3 | 15 | 16 | 31 | 1 |
| R3 deadline and ownership barriers | 2 | 3 | 1 | 0 | 2 | 4 | 0 |
| Total | 32 | 55 | 23 | 178 | 235 | 415 | 27 |

There were 61 logical reads and 353 unused physical slots. The 27 reports comprised nine complete and 18 limited results, including one existing baseline commit. The five withheld revisions were the mid-investigation UUID mismatch, both ambiguous legacy projections and both reserved launch barriers. One separate view check returned the unchanged baseline commit. The local result index SHA-256 is `6f211907100a2e1c5f9f45eb53b2173f576a12a5e46f891a6f5c0e96716b902b`. A separate pass over the saved records rejected all ten altered copies, including an invented success on a blocked send, missing view, reset counter, wrong report, crossed citation and rewritten publication history.

**Suite 51.** Missing and explicit null both allowed the investigation. Integer 999, object, array, float, boolean and empty string caused an invalid binding before the child listing, with no facts. For all eight variants the simulator recorded exactly one Suite GET per trial. Every resumed case authorized before reusing sequence 6. The candidate preserved explicit null with a validation marker. Each invalid response retained a controlled failure with no body. Old null and object inputs produced identical null fields under the old wheel. Both were isolated with six occupied slots, zero further requests and unchanged SQL. The historical report from the missing-parent input remained accessible after a new authorization.

**Reservation timing.** The [controlled ledger](../../test/rp_analyzer_quality/integration/m22_fix01_direct.py) advanced both clocks while keeping an independent transport record. With no delay the business GET had a 30-second timeout. After a 29-second delay the timeout fell to one second. At 30 and 31 seconds there was no business GET. When the database allowed two seconds, a one-second wait left one second. A two-second wait blocked delivery. Transferring ownership blocked the stale sender. A final identity request consumed its single slot and succeeded. In PostgreSQL the expired owner recorded `not_sent`. The stale owner could no longer write and its second slot stayed `unknown`. Only the identity request reached the simulator in either case.

## Follow log 910 through recovery

1. [`m22_fix01.py::change_checkpoint`](../../test/rp_analyzer_quality/integration/m22_fix01.py) reads the initial complete result after a SIGKILL at the pre-commit barrier. The supervisor changes the evidence in one native channel, advances that channel's version, persists it through the PostgreSQL saver and independently checks the digest after reload. Each trial uses its own job. For the original S3-lost_ref control, the inconsistent digest caused quarantine before publication.
2. In the early case the saved event moves to 14:05:05 UTC. B starts at 14:05:09. The original failure still has item 62 as support. The new worker reauthorizes, issues no new business GET and withdraws B's unsupported query, citation and claim. The decision, advice and stop also change. The independent [`verify_findings`](../../test/rp_analyzer_quality/evals/m22/fix01_grades.py) compares each surviving citation with the selected source.
3. The one-page alternative removes any descending-order ambiguity. Events exactly at 14:05:09 and 14:05:43 pass. At 14:05:44 the event still falls inside the launch but loses support from B. Reversing inventory references on the full two-page input preserves the complete result.
4. The crossed UUID during the inventory checkpoint stopped the successor after membership. The same change just before commit produced an empty `invalid_binding` report. A stale `hasStats` on B leaves A eligible. With the assertion on A, log 7441 and its verified comparison survive. This depends on a previously validated inventory. [A conflicting initial listing and detail](../../test/rp_analyzer_quality/evals/test_m21_rp.py) cannot establish that inventory. A supplementary first-read probe changing only the detail of 79 stopped before logs with no facts.

## Original 45 and observation

An independent repeatable-read query compared all 48 revisions with saved job rows, actions, attempts, views and reports. I matched the independent simulator journals with the attempt sequence, the client responses with committed records and the audit entries with each publication. The original 45 used 88 processes and 28 hard kills, 47 jobs, 129 logical reads, 35 unique commits and 13 withheld revisions. The 389 business GETs and 449 membership GETs account for 838 sends. There were 839 occupied slots, with 830 successes, seven known failures and two unknowns. S3-reserved and S3-unknown each retained the second slot, but only the latter sent the first launch request. There were ten separately metered view checks. The original index SHA-256 is `954ea3b34f80f560ca4da53826f1b560a087efda21f26778389a14ec758adb1c`.

The complete and B2-timeout continuous runs matched their restarted partners on semantic digests, respectively `ec605e7a…3adae3` and `f4f285ef…30d893`. Each restart added one authorization. The complete pair reached 21 of 21 and retained the mismatch. The timeout pair remained at 20 of 21 with only the original failure.

**Local observation records.** A separate standard-library check compared the event files, GET journals, SQL snapshots and replies without contacting a service. The four main assignments supplied six execution windows and 310 local events. There were 69 events per uninterrupted run and 56 plus 30 per restart. The complete page-one restart recorded the same 20 ordered sends, report, claims, decisions, coverage, one insert and grade 1 for local capture, disabled capture and the failed-delivery control. Capture off produced no event file. The other two produced the same 86 events after excluding timestamps and process identifiers.

**Independent Phoenix readback.** After owner authorization and local registration I used a separate standard-library client with GET only. The [continuous and resumed experiments](http://127.0.0.1:16006/datasets/RGF0YXNldDoz/compare?experimentId=RXhwZXJpbWVudDo1&experimentId=RXhwZXJpbWVudDo2) matched this candidate, the frozen input digest and the same two examples. Both arms returned two results with a CODE score of 1 each, zero failed and zero missing. I checked the [verification annotation](http://127.0.0.1:16006/redirects/spans/0eeb19814b9eb6cd) against the recovered complete report.

All six execution windows appeared as separate traces. Their six roots and 310 ordered event markers accounted for 316 spans, 70 for each continuous assignment and 88 for each resumed one. The execution aliases, event order and recorded charges matched local observations. Selected raw identifiers, assertion values and request paths were absent from the received attributes. Disabled export recorded zero spans. The forced failure recorded 88 lost spans and neither failed trace was present on the server. These two extra mode checks remain outside the original 45.

## Replay and constraints

Follow the [handoff](../phases/M2_2_FIX_01_HANDOFF.md) for the two CPython 3.12.16 installations, LangGraph 1.3.3, PostgreSQL saver 3.3.0, independent empty databases, frozen 45 and cleanup. Use the absolute paths of the installed candidate and baseline interpreters as `PY` and `OLD`. From the tested checkout, start the additional lane with its own new scratch path under `D`.

```sh
set -eu
umask 077
q=test.rp_analyzer_quality.evals
i=test.rp_analyzer_quality.integration
"$PY" -B -m unittest -v "$q.test_m22_fix01_grades"
sh test/rp_analyzer_quality/evals/m22_postgres.sh "$D/fixdb"
. "$D/fixdb/pg.env"
"$PY" -B -m unittest -v "$i.m22_storage.Storage.test_wrong_schema_and_incompatible_migrations_are_not_repaired"
"$PY" -B -m "$i.m22_fix01" --directory "$D/eval-fix" --baseline-python "$OLD"
```

All RP requests were simulated. Recovery used disposable loopback storage. SQL probes verify committed writes. A crash around dispatch can leave delivery unknown. The evidence covers the assigned interleavings, a trusted synthetic snapshot and a trusted local store. It provides no assurance about a privileged database writer, production snapshot stability, failover, sustained contention, ordinary site permissions or clock skew. No live RP, BFF, model, protected sample or deployment was involved.
