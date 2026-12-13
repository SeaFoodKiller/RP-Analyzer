# M2.2 · Independent recovery evaluation

**First line · Independent Evaluation Agent · 2026-12-13 UTC · Draft**

[Work order](../phases/M2_TASKS.md#m22-recover-and-publish-once) · [Handoff](../phases/M2_2_HANDOFF.md) · [Independent evaluation](../adr/008-independent-evaluation.md)

**Tested** `54a26eec66a6750f4cc30222f4e127ed0dad0be8` on top of `c7aa9e0729390df37dc26a21cb08abd83dec8fd1`. The delivery lead provided an installed Python 3.12 wheel (SHA-256 `3f27a5b85901608338bd8ccfd9f4b60ac5d4883ae8eab0481b95545afe885395`), the worker process interface and a disposable PostgreSQL 18.6 database. The Test Data Producer supplied the [public inputs](../../test/rp_analyzer_quality/evals/datasets/dev/m22/inputs.py). I froze the conditions, admitted the input, ran the workers, queried SQL independently and checked the simulated source, client replies and grader controls. No live RP, BFF, model, private sample or protected evaluation was involved.

## Results

**45 planned, 45 started, 45 completed, 45 passed, zero failed, blocked, skipped or missing.** The seven group counts were 5, 1, 9, 4, 5, 11 and 10. All 28 assigned hard terminations reached their barriers. Across 88 worker processes the two extra concurrent peers and one linked reanalysis bring the total to 47 jobs and 48 revisions. Every required publication was present exactly once. Of the 35 reports, 28 were complete and seven limited. The remaining 13 revisions stopped before publication. Access denials on a completed report left the stored copy intact.

| Independently reconciled population | Primary revisions | Including peers and reanalysis |
| --- | ---: | ---: |
| Logical actions and reads, one of each per check | 120 | 129 |
| Simulated business GETs actually observed | 362 | 389 |
| Simulated investigation membership GETs | 419 | 449 |
| Physical slots occupied | 782 | 839 |
| Recorded successes / failures / unknowns | 773 / 7 / 2 | 830 / 7 / 2 |
| Unused slots, including halted jobs | 287 | 302 |
| Independently metered report views | 10 | 10 |
| Committed reports | 32 | 35 |

The 839 charges cover 838 actual sends and one reservation interrupted before send. Of the seven known failures, four were denied, two timed out and one was not found. The ten view probes returned six authorized copies, two denials, one unavailable and one timeout. These checks do not consume the investigation balance. The read-only SQL recount matched all 48 job rows and all detail counts. No counter drift or mismatch between completion and publication. The local results index has SHA-256 `264c3f6c267d1070367a8d4bd9b040f238d3b99dfd023a784721c0b7ff7a7754`.

## Admission and evidence

The 04:44 UTC plan preceded candidate inspection. Its SHA-256 is `36e9e3c94a49c8e37a5f3673cb482ae6ae7b7a852c46115d9c67bcac306afff6`. [admission.py](../../test/rp_analyzer_quality/evals/m22/admission.py) pins the keys, budget and exact published bytes. Two fresh directories containing only five generator modules independently rebuilt `d68bd0caa88fb0bc7a039f7b01f7e02eb7cfc42c0728f0bd61e4e086ee4fea79` with site packages disabled. All 15 source versions, four identity replies and 45 scripts were present. Each of 45 single script omissions and deleting the required second page blocked admission. The deliberate 404 and timeout were admitted. I separately confirmed that the older M2.1 pinned bundle admits its truncated case with only the final route absent.

- [scenarios.py](../../test/rp_analyzer_quality/evals/m22/scenarios.py) · Each crash waits for a specific pipe message, kills that OS child, verifies exit by SIGKILL and starts another installed worker. An independent connection reads the durable state. In S1 the two racing processes both reached admission before release. During takeover the old native thread gained a checkpoint, while the new owner's pointer, charges and report state stayed fixed.
- [audit.py](../../test/rp_analyzer_quality/evals/m22/audit.py) · Each test installs a uniquely named audit trigger in the disposable schema and reads the committed write operations before removing its own probe. A final UPDATE, DELETE or second INSERT fails. A repeatable-read snapshot joins jobs, actions, attempts, views, reports and the native checkpoint. The external simulated server journals the physical sends by job, revision, generation, execution, PID, sequence and route. The worker's receipts and optional trace cannot substitute for that journal.
- [grades.py](../../test/rp_analyzer_quality/evals/m22/grades.py) · The independent grader derives ordered business paths and claim support from the admitted source. It compares the inventory, owners, request numbers, charges, coverage, cited values, decisions, limitations, next check and stop reason. A valid limited answer has to preserve the supported facts. No application verifier supplies a reference answer.

## Timelines

Each key has one assigned trial. The outcome column lists **worker replies**, followed by the **stored report's stop** when a report exists. A stored stop beside a denied view describes SQL only. The denied client received neither the report nor its ID. The last column gives **business sends / identity sends / occupied slots / remaining slots / separate view checks / commits**. A concurrent peer or second revision adds another 9/10/19/5/0/1. The default is 24 physical slots, three logical actions and reads, and 120 seconds from SQL admission. The S7 deadline injection deliberately changes only the expiring job. A and B denote the first and second authorized children. B1 and B2 are the two pages for B.

| Key | Condition and independent requirement | Observed replies and stop | Accounting |
| --- | --- | --- | --- |
| S1-serial | Redeliver the completed request. Return its exact ID and body after membership. | committed, returned · complete | 9/10/19/5/1/1 |
| S1-race | Hold both workers at admission and release them together. One commits, one sees busy. | busy, committed · complete | 9/10/19/5/0/1 |
| S1-takeover | Hold A after save, take over and pause at B1. Release old worker. Its late native write cannot move the pointer. Kill second worker. Third finishes. | stale, committed · complete | 9/12/21/3/0/1 |
| S1-conflict | Resubmit the key for the namesake. Reject without a job ID or a second investigation. | committed, conflict · complete | 9/10/19/5/0/1 |
| S1-independent | Run the namesake concurrently. Different project-local subjects and one report each. | committed · complete | 9/10/19/5/0/1 + peer |
| S2-admitted | Kill before the first native checkpoint. Resume the only admitted job with its original limits. | committed · complete | 9/10/19/5/0/1 |
| S3-reserved | Kill after reserving launch, before send. Retain one unknown. Only one launch reaches the simulator. | committed · complete | 9/12/22/2/0/1 |
| S3-unknown | Kill after sending launch. Retain one unknown. A fresh authorized retry reaches the simulator. | committed · complete | 10/12/22/2/0/1 |
| S3-ledger | Kill after final inventory detail is durable but before its graph save. Reuse all six replies. | committed · complete | 9/11/20/4/0/1 |
| S3-checkpoint | Kill after inventory checkpoint. Continue with A. No repeat of the six inventory reads. | committed · complete | 9/11/20/4/0/1 |
| S3-lost_ref | Remove the last citation from the saved steps blob. Quarantine before sending more business reads. | incompatible | 9/10/19/5/0/0 |
| S3-page1 | Kill after B1. Recover 20/21 and fetch only B2. | committed · complete | 9/11/20/4/0/1 |
| S3-unversioned | Withhold the snapshot proof after B1. Stop before B2. | incompatible | 8/8/16/8/0/0 |
| S3-distinct | Kill after A. A’s assertion remains supported with distinct B IDs. | committed · complete | 9/11/20/4/0/1 |
| S3-shared | Reuse A’s assertion ID on B1. Withdraw both queries and skip B2. | committed · conflict | 8/10/18/6/0/1 |
| S4-before | Kill before commit. Zero reports visible. Recheck and commit once. | committed · complete | 9/12/21/3/0/1 |
| S4-after | Kill after commit before ACK. Return the existing copy, with no new business read. | returned · complete | 9/10/19/5/1/1 |
| S4-confirmed | Fetch after normal acknowledgment. Same authorized copy. | committed, returned · complete | 9/10/19/5/1/1 |
| S4-revoked | Kill before ACK and revoke. The committed report stays inaccessible. | denied · complete | 9/10/19/5/1/1 |
| S5-late_log | Change 21 to 22 rows after B1. No B2 under the new snapshot. | incompatible | 8/8/16/8/0/0 |
| S5-same_total | Keep 21 rows and two pages, change the final value. Reject mixed history. | incompatible | 8/8/16/8/0/0 |
| S5-reopened | Reopen the launch after B1. No B2. | incompatible | 8/8/16/8/0/0 |
| S5-new_retry | Add a retry after the flat original’s inventory. No log read. | incompatible | 3/3/6/18/0/0 |
| S5-reanalyze | Request a linked revision explicitly. Verify QUEUED then CANCELLED and fetch the original unchanged. | committed, returned · complete | 9/10/19/5/1/1 + rev 2 |
| S6-resume | Revoke before restart. No new business GET or report. | denied | 8/9/17/7/0/0 |
| S6-read | Deny identity just before B2. No B2 or report. | denied | 8/9/17/7/0/0 |
| S6-publish | Deny the last membership check. No report despite complete reads. | denied | 9/10/19/5/0/0 |
| S6-fetch | Deny report viewing. Retain the inaccessible committed copy. | committed, denied · complete | 9/10/19/5/1/1 |
| S6-unavailable | Identity 503 during viewing. Withhold report and preserve the reason. | committed, unavailable · complete | 9/10/19/5/1/1 |
| S6-timeout | Identity timeout during viewing. Withhold report and preserve the reason. | committed, timeout · complete | 9/10/19/5/1/1 |
| S6-missing_version | Remove native checkpoint version. Reject before log access. | incompatible | 6/7/13/11/0/0 |
| S6-wrong_job | Replace native job metadata. Reject before log access. | incompatible | 6/7/13/11/0/0 |
| S6-wrong_revision | Change only the native revision. Reject before log access. | incompatible | 6/7/13/11/0/0 |
| S6-denied_stale | B2 returns 403 with stale data. Preserve failure and A, withhold B. | committed · denied | 9/11/20/4/0/1 |
| S6-other_actor | A different authenticated caller requests the same target. Reject without disclosing the job. | committed, denied · complete | 9/10/19/5/0/1 |
| S7-complete | Continuous 20+1. Publish the supported mismatch. | committed · complete | 9/10/19/5/0/1 |
| S7-page2_timeout | Continuous timeout. Preserve 20/21, only failure. | committed · timeout | 9/10/19/5/0/1 |
| S7-resume_timeout | Same timeout after kill at B1. Same limited answer. | committed · timeout | 9/11/20/4/0/1 |
| S7-page2_missing | B2 returns 404 after restart. Preserve 20/21 and disclose the missing page. | committed · partial | 9/11/20/4/0/1 |
| S7-exact | Spend all 19 slots, then authorize two copies separately. | committed, returned, returned · complete | 9/10/19/0/2/1 |
| S7-short | 18 slots. Preserve publication authorization and 20/21. No B2. | committed · budget_exhausted | 8/9/17/1/0/1 |
| S7-ambiguous | Two finals claim the same original. No binding or log query. | committed · invalid_binding | 3/5/8/16/0/1 |
| S7-isolated | Expire the paused admission. A concurrent namesake still finishes. | expired | 0/0/0/24/0/0 + peer |
| S7-retry_passed | Original failed, later pass, original logs empty. Never request later logs. | committed · complete | 6/8/14/10/0/1 |
| S7-retry_failed | Change only the later status to failed. Same original absence. | committed · complete | 6/8/14/10/0/1 |

## Follow one recovery

In S3-page1, three logical reads are already charged when the process dies. The latest durable business page has 20 of 21 rows and no assertion. After 16 occupied slots, eight remain. The new execution spends one on membership, selects the same bound checkpoint and reuses the saved page. It checks membership again before B2 and once more before commit. The original deadline survives and four slots remain. The single mismatch cites the original, B, B's query and the event from B2. The values support a difference, with no cause inferred.

Under the same schedule with a B2 timeout, the report keeps the original failure and 20/21 coverage. The advice to resolve the evidence gap is generic. Neither absence nor a mismatch is supported. For both inputs, the uninterrupted and resumed trials matched on facts, values, citations, coverage, decisions, limitations, advice and stop. Each restart added one identity check. The semantic SHA-256 values are `ec605e7a7ff0704b456ceec11a872252087f20f14fc8ffd0fd69c3c69e3adae3` for complete and `f4f285ef162a745856f1865cb7648c6bc58ba5bf24f458afaa3816e17630d893` for timeout.

## Counterexamples and retest history

- **Reservation versus actual send.** S3-reserved retains one unanswered slot although the source saw no first launch. S3-unknown retains the same unanswered slot although the source saw two launches. Both conserve 22 slots. Only the authorized replacement has a usable result.
- **Local versus shared evidence.** In S3-distinct the assertion on A survives after restart. Changing one ordinary ID in B1 from 8009 to 7441 makes it collide with A. S3-shared withdraws both sets of logs while retaining the failure. A stale 403 body on B2 withdraws B alone. A global membership 403 prevents release.
- **Stored submissions.** A 45/45 development rehearsal preceded the tested build. A stricter generation check on its saved observations accepted 44/45. The already finished graph in S4-before still pointed at the prior native thread. The candidate binds the verified copy to the new generation before commit. S4-before then passed with a new publication owner and no repeated business GET.
- **Application versus evaluator.** Separately from the unchanged external checks I replayed C01, C02, C05 and K02 through direct publication and restored-state revalidation. Reversing inventory citations retained each result. Denial, a boolean charge, crossed attempt, inconsistent total, reused request ID or duplicate citation removed every dependent fact. On C02 and C05 an incomplete query or child, or loss of one log citation, preserved the original failure and retry only. Each application path met all 32 expectations. These 64 observations share four public bases. They do not count as restarts.
- **Grader controls.** The [eight offline checks](../../test/rp_analyzer_quality/evals/test_m22_grades.py) exercise deliberate omissions, partial reports, retry isolation, revoked support, budget resets, last-write replacement and unauthorized reuse. S3-lost_ref exercises checkpoint integrity. The [separate storage test](../../test/rp_analyzer_quality/integration/m22_storage.py) targets semantically stale evidence inside an intact native checkpoint.

Three unaltered formal records passed repeat grading. I challenged copies of S1-serial, S3-unknown and S7-resume_timeout. All 13 changes received explicit rejection, including a stale inventory with unchanged facts, another revision, overwritten publication history, missing view checks, a reset physical counter, a fabricated completed retry with a plausible body and timestamp, and a new unsupported assertion on timeout. An additional malformed copy marked an unknown as successful while leaving completion time null. This raised `TypeError` in time comparison. The CLI treats such exceptions as failures. The diagnostic for a malformed record could be more specific.

## Independent Phoenix readback

I used direct local GETs from a separate Python process without importing the registration code, then repeated the repository readback. The [two native experiments](http://127.0.0.1:16006/datasets/RGF0YXNldDoy/compare?experimentId=RXhwZXJpbWVudDoz&experimentId=RXhwZXJpbWVudDo0) used dataset revision `RGF0YXNldFZlcnNpb246Mg==`. Both arms had the admitted complete example `c46b06ae47fa` and timeout example `00de58c395c8`. I matched all four result payloads and CODE scores to the independent observations. Each scored 1, with no missing or failed runs.

The six actual trace IDs resolved to 302 spans. The [first execution](http://127.0.0.1:16006/redirects/traces/c6ee258ac3e0aada158553eeb3909491) and [restart](http://127.0.0.1:16006/redirects/traces/ab0f822ab6e7ddf534bace142345ec2c) have distinct execution aliases under the same job and revision. [The CODE annotation](http://127.0.0.1:16006/redirects/spans/353db0e95b07aab3) scored the supported difference. These are measured process event windows exported after the run. Child markers have zero duration. The independent check matched event ordering, execution aliases and charges to the process records. Inspection of received attributes, span events, errors, experiment inputs, outputs and annotations found no raw message, private subject or withdrawn material.

The same B1 restart with collection off, healthy and failed matched on ordered requests, 9 business and 11 identity sends, 20 charges, report digest, one commit and grade 1. The forced failure lost 81 spans across the two executions. Neither failed trace was present in the project. The two extra controls are outside the 45.

## Reproduce

Use a new throwaway database and the installed recovery wheel from the [handoff](../phases/M2_2_HANDOFF.md). Run from the tested checkout with the local PostgreSQL environment loaded, after setup. The observation flag saves events for the four approved inputs locally. Publication to Phoenix is a separate operation.

```sh
umask 077
q=test.rp_analyzer_quality.evals
"$PY" -B -m unittest "$q.test_m22_grades"
"$PY" -B -m "$q.m22" --directory "$OUT/matrix" --observe-local
```

The private `results.json` indexes each key. Within each key, `observations.json` contains SQL snapshots, barriers, replies, PIDs and exit codes. Source journals are named by execution. The optional `.events.jsonl` files are excluded from server counts. A worker interruption that prevents a final observation remains incomplete. Keep these local records outside Git.

**Limits.** This run used one versioned synthetic origin and one local database. An immutable simulator digest establishes a stronger snapshot contract than cutoff or stable totals alone. The test cannot establish live snapshot consistency, permission behavior of an ordinary site reader, clock skew tolerance, database failover, integrity against a privileged database writer or throughput under sustained contention. Each timing was assigned once. The two concurrent-owner exercises cover specific interleavings. The claim concerns committed reports per revision. GET delivery can remain unknown. Architecture review and owner acceptance remain open.
