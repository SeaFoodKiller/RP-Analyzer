# M2 closeout · Independent evaluation

**First line, evaluator F · 19 December 2026 · Public synthetic data**

[Joint handoff](../phases/M2_CLOSEOUT_HANDOFF.md) · [Acceptance criteria](../phases/M2_TASKS.md#fix-04-recovery-and-evaluation) · [Outstanding conditions](../phases/TECHNICAL_DEBT.md#m2-carryover)

**The local FIX-04 comparison improved from 10/14 to 14/14.** The candidate retained a refusal in three reports and withheld a fourth report when a failed query lost its recorded owner. Local A and B evidence is ready for review. Both GitLab Runner executions remain **BLOCKED**. Architecture Review and the Owner decision are outstanding.

## Independence and admission

E produced the [four public reply maps and fourteen schedules](../../test/rp_analyzer_quality/evals/datasets/dev/m22/fix04.py). F derived the publication, recovery and evaluation controls from the work order, independently checked the inputs, wrote the [receipt audit](../../test/rp_analyzer_quality/evals/m22/fix04_audit.py) and [adjacent graph tests](../../test/rp_analyzer_quality/evals/test_m22_fix04_independent.py), and reviewed the evidence offline. The recovery implementer and lead owned the adapter and verification changes. The lead owned the dispatch, item-time and teaching repairs. CI-A and CI-B owned the two jobs. F made no changes to the application, the R3–R5 implementations, CI jobs or producer fixtures. The lead operated the installed processes, temporary database and local Phoenix. F checked saved database snapshots, worker events, simulated origin journals, caller replies and registration evidence. The observed database state is the supervisor's record.

| Identity | Verified value |
|---|---|
| Starting commit | `f13ed823e9f5a4c734b3fb8e9b3c8f739f59fdd0`. Its application matches `98467f67b4e2d86495fb7759714f409774a2f43f`. The seven intervening changes are documentation. |
| Tested T | `505c1ae33198110a7dd2519090b820982a57341b` |
| Runtime and wheel integrity | macOS 26.6 arm64, Python 3.12.16, LangGraph 1.3.3, PostgreSQL saver 3.3.0. All 30 application modules matched checkout, wheel and installed package on both arms. |
| FIX-03 and T wheel SHA-256 | `96ef44e745917c15bea2bb12b008f300b438ebc1453b93c8215750af86306b5b` and `3a371ccb1ca573190f7878c92a0dbc8b4d73291f2d17f2868e78a141d216ea79` |
| Lock | `c6c5b26ef64d6a148e33483d5014170100db13e092ca5d8e37fd9f588f4bf735` |
| Plan and admission | F froze `plan.txt` at 03:20:44 UTC, SHA-256 `9f8d97243d6cf77cc2a4be89ce2c85dd9cc17c9a78bec4edc1dd64768a794cfb`. Original admission at 03:21:43 UTC. Fresh checks at 04:24:55 UTC after the interrupted run. See `frozen`, `freeze`, `admission-new`. |
| Inputs | FIX-04 `4cbc36cfbe565095bce9509331f86772b5e89836829d415c121a53450840113f`. Dispatch and C03 `d449fb21de661db357110e1b75db7f54af3a72649f888a88a22d2ff459e3a215`. Item times `d685a6fe45a53318da27f6f2b7b49fd132c215e0f57e3f05e62783dbc4f3d94a`. H7X4 `8008ae89dd4e7e2848ff5a3bb0863917f946a6d308a2c08cecde593e415db5a7`. |
| FIX-04 native driver | `ef90dabf97a93f1689e1d4a59527e9e74cb8cbed826b1a68cb21b64324d20040` on both matched arms |
| Comparison driver and grader at T | `966dd07ebc135208120df74e08f7bf90d4f0865b03e86ff6f700b520bae5300b` and `64cc8efd7da740a722c076a3b045141b9da0ea25cc382c043e6a6d21490f08ea` |
| Evidence | The independent folder is `Fnotes` in the retained joint evidence workspace. Paths below are relative to it. See `README.md` and `SHA256SUMS` there. |

F rebuilt FIX-04 without site packages. The bytes matched E's handoff. All unaffected responses matched the original public source. Each pair changes only the first ID on A. Launch 43, attempt 62, children 75 and 79, grants and cutoff 2026-01-02T14:05:46Z remain fixed. Each execution gets three actions, three logical reads, 24 physical requests including authorization, and 120 seconds. An explicit page-two 403 belongs to a complete fixture. Removing an assignment blocked admission with exit 2.

## Original probes

From each checkout F invoked the unmodified second-line kit with the matching installed interpreter. The original group exited 1 at the baseline. R1, R2, R3, R4 and the C03 substitution each exited 1 with the reported business fault. H7X4 and the domain control exited 0. The two receipt probes against retained native examples also reproduced.

At T, R1–R4, the domain control and both original native receipt probes exited 0. The unchanged group still exited 1. Both teaching fixtures omit the experiment folder and complete plan. H7X4 exits 1 and C03 exits 0 for the same `missing teaching assignment` error. That fixture is **BLOCKED** for assessing R5. F preserved the original diagnostics and used complete original and new executions below. See `before/exits`, `candidate/probes/exits` and each adjacent diagnostic log.

## Recovery and publication

F expected one run of every assigned key in each arm. [verify_findings](../../test/rp_analyzer_quality/evals/m22/fix04_audit.py) derives permissible evidence from the input and compares the final step, claims, citations, limitations and advice. `verify_interruption` checks the paid prefix and injected change. `verify_reads` rebuilds the required physical sequence under the current worker. The external `events.py` independently joins reserve, send and save markers to source GETs and SQL charges. The three schedules run uninterrupted, restart after A or restart just before publication.

| Assignment | Expected | FIX-03 | T | Status |
|---|---|---:|---:|---|
| R1 denied, distinct ID, three schedules | Keep B's valid mismatch and give permission advice | 3/3 | 3/3 | PASS |
| R1 denied, shared 910, three schedules | Keep `denied / invalid / conflict` and only the attempt failure | 0/3 | 3/3 | PASS |
| R2 tied times, distinct ID, three schedules | A is invalid, retain B's supported mismatch | 3/3 | 3/3 | PASS |
| R2 tied times, shared 910, three schedules | Withdraw the mismatch and retain conflict | 3/3 | 3/3 | PASS |
| R2 remove only `[910,75]`, refresh digest | Refuse incompatible progress or recover the conflict | 0/1 | 1/1 | PASS |
| R2 same removal, stale digest | Refuse before publication | 1/1 | 1/1 | PASS |

Each arm used 24 processes and ten real interruptions. The original 13 inserts included one unwarranted finding. T produced twelve authorized inserts and two explicit incompatibility refusals. The second refusal removed one logical read, two business GETs and three identity GETs. Totals moved from 41 to 40 logical actions, 130 to 128 business GETs and 157 to 154 membership checks. Six page-two refusals were each charged once per arm. No resumed worker accessed the denied owner's cached pages.

The first baseline used an earlier driver, `e28667e9cf1cdfb3303649fb823b727700cc9e66f9c9f8007a79764d2a58b909`. F detected the changed driver, and the lead repeated the baseline under the final driver. Every outcome and counter matched the earlier run. Only the matched run enters the table. See `matched/events.jsonl` and `candidate/events.jsonl`. F also challenged the T receipts with seven valid and 43 invalid copies, covering caller and marker identity, charge conservation, preserved 403, conflicting advice and publication timing. All behaved as required. See `candidate/native-challenges.log`.

### What survives a sibling conflict?

On `denied_shared_review_a_intact`, A's first page at slot 14 contains 910. Slot 16 records a 403. The first worker has paid for inventory and A. Its successor checks membership at 17, then pays for B once and reads its two pages at 19 and 21 under separate authorizations. B's last ID is also 910. Slot 22 authorizes a single publication. Both arms consumed the same budget. [reviewed_read_limits](../../src/rp_analyzer_agent/investigation/verification.py) now consults the reader's denial set before returning the conflict limitation. The old terminal reason was `conflict`. At T the final step and report say `denied`, keep all three limitations and ask the reader to check permission. Only `attempt_failed` survives.

Changing A's first ID to 7441 preserves the refusal and restores B's `DONE` versus `QUEUED` finding. With tied timestamps on A, the intact shared-ID query stops at conflict. The version with the missing owner and a refreshed digest tests semantics after integrity verification. The stale-digest version tests storage integrity itself.

The first development draft still authorized a false sibling assertion if the denied reader lost its first ownership row or all rows. In the [three additional test methods](../../test/rp_analyzer_quality/evals/test_m22_fix04_independent.py), each public source is replayed intact, from publication, with a cleared or stale summary, and with the first, last or all ownership rows removed or an extra owner inserted. The original wheel met 22/32, the early draft 30/32 and T 32/32. The two failures prompted [a scoped consistency check](../../src/rp_analyzer_agent/adapters/reportportal/__init__.py) in `RPSource._withdrawn_ownership`. The [replay path](../../src/rp_analyzer_agent/adapters/reportportal/__init__.py) now compares replayable owners after processing failed queries. It uses the consistency value for denied owners without reopening either page. In eight additional migration checks, removing that value made four previous 403 saves incompatible immediately after authorization. All four older tied-time saves remained usable. The value checks consistency within trusted storage. It cannot authenticate a coordinated replacement of all related records. See `candidate/neighbor.log`, `prior/neighbor.log` and `candidate/legacy.log`. No crash was shown to create an inconsistent save on its own.

## Grading and teaching

For R3 and R4, F held the original native observations fixed while changing graders. F repeated the same challenges on fresh T receipts with identical decisions under the T grader. See `candidate/fresh-receipts.log` and `candidate/fresh-edges.log`. The unmodified probes on these new native receipts also exited 0. R5 uses fresh bound observations for each application. A positive should pass and a contradiction should fail. The T counts below record **correct decisions**, including warranted rejections. See `before` and `candidate` files `receipt-checks.log`, `dispatch_edges.log` and `teaching.log`. The matched changes appear in `candidate/deltas.jsonl`.

| Question | Required | FIX-03 | T | Status |
|---|---|---:|---:|---|
| R3 · [dispatch_checks](../../test/rp_analyzer_quality/evals/m22/fix02_audit.py) on short, expired and takeover | Retain 8 valid, reject 52 contradictory | 8 and 16 | 8 and 52 | PASS |
| R3 · additional SQL and ownership checks | Retain 3 equivalent-zone controls, reject 18 contradictory | 3 and 3 | 3 and 18 | PASS |
| R4 · [verify_evidence](../../test/rp_analyzer_quality/evals/m22/fix03_audit.py) and prior log boundaries | Retain 16 valid, reject 18 contradictory | 16 and 8 | 16 and 18 | PASS |
| R5 · teaching with receiving endpoint mocked | 1 valid, 20 refused | 1 and 2 | 1 and 20 | PASS |

R3 rejects a reservation before identity settlement, a send after a shortened deadline, a wrong-generation expiry reply, a non-send settled before reservation and an unclaimed generation using a slot. R3 checks same-process order separately from concatenation of whole worker journals. SQL admission, authorization, reservation, settlement and the remaining SQL interval share one clock. A shifted worker clock is legitimate. A delayed local wire entry, a caller from another generation or a false claim of takeover fails the audit. The unsent slot stays charged after deadline.

R4 changes both returned and stored evidence and recomputes the report checksum. F applied equality and one microsecond early in UTC and UTC+08:00 to 62, 75 and 79, then to the two retained owners after B's withdrawal. Returned events still require a capture at or after the latest uncited timestamp for a complete query and for a prefix followed by timeout.

[teach](../../test/rp_analyzer_quality/evals/experiments/m2eval/annotations.py) now passes the exact objects returned by [verified_teaching](../../test/rp_analyzer_quality/evals/m22/fix03_regrade.py) to the projection. F used complete ten-key plans and the actual installed worker receipts. The teaching arm now pins the H7X4 inventory separately. Both H7X4 and C03 genuinely stop with denial and score 1 on their own tasks. C03 independently scores 0 on H7X4. The old entry accepted 18 of 20 invalid substitutions. At T, H7X4 reached the mock upload once. The unchanged C03 pair failed with `wrong execution assignment`. Reassigning it and updating the observation digest failed with `wrong teaching grade`. All 20 invalid cases made zero mock writes and created zero teaching receipt files. No review record was real. Neither arm called Phoenix for this control.

## Historical integrity

The `90d614e` archive compares `b993983` to `2012b80`. The original grade-only commands ran on a copy at the matching source with grader `eb8eb18c05c9e37d5560f0e3ef2ecfe41b39b1a854dfdaf673456e78fc21e76a`. The `98467f6` comparison uses the same baseline and grader `586dee611aea21a2026f88df579befa6d5fa8e4e7eeb6575822079b9e799a7bf`. Both retain six of ten baseline successes, ten of ten candidate successes and fifteen of fifteen additional native successes. Each set of 35 includes the four expected historical failures. Six other native trials already belong to the ten pairs.

F verified the relevant public files in the original manifests and the matching FIX-03 replay before grading copies. The three original arm digests were checked explicitly. The newer records retained per-task bindings. `crossgrade.py` matches every observation and grade to the original verification output and saves an independent row per assignment, including version, wheel, driver, grader and dimensions. T reproduced each of the 35 original verdicts and dimensions in each archive, with no changes. See `candidate/scores.jsonl` and `candidate/historical-bindings.log`. The old three digests are unchanged. The three FIX-03 arm digests independently matched the separate `BOUND_ARCHIVE` in [verified_arm](../../test/rp_analyzer_quality/evals/m22/fix03_regrade.py). Changing an observation or grade by one nanosecond in each arm rejected 12/12 altered archives. Each original and restored arm passed. The existing challenge suite also retained five valid variations and rejected 29 altered observations and seven projection substitutions in each study.

## CI and scope

| Verification | Expected | Actual | Status |
|---|---|---|---|
| A and B configuration | One MR job and a separate blocking manual web job | F parsed the local YAML, verified the include, triggers and seven-day success-only artifact allowlists, and checked both shell entry points. See `candidate/ci-config.json`. | PASS |
| A · macOS arm64 | Keep all 539 method IDs in their original six groups | 553/553, including 14 additions, no omissions, errors, failures or skips | PASS |
| A · Linux arm64 | Same build, groups and method IDs | 553/553, identical method digest and wheel | PASS |
| A · failure propagation | Reject missing groups, partial runs and genuine test failure | Both isolated control builds exited 1. Removing contract left 498/498 passes. A genuine failure yielded 552/553. Neither created storage or a success summary. See `candidate/a-controls.json`. | PASS |
| A · native storage | Reconcile actual worker restarts and duplicate publication controls | On each OS F verified 14/14 via recorded PostgreSQL and worker evidence. Both interrupted duplicate controls retained one report and the same deadline. See `candidate/events.jsonl` and `candidate/linux-events.jsonl`. | PASS |
| Retention | Preserve 45, 32, 21, 12, 72+8 and original M1 cohorts | 45/45 across 48 revisions, 32/32, 21/21 and 12/12. The adjacent controls report 72/72 and 8/8. Both OS runs preserved 52 public reports and 122 ordered reads, with 266 rejected mutations each. | PASS |
| B · offline | Reconcile 10 matched pairs and compare every task with one grading contract | 6/10 to 10/10, four improvements, six unchanged, no regressions | PASS |
| B · failure handling | Disabled, unavailable, successful, ambiguous and interrupted writes | Eight job tests and four additional mid-batch checks matched the contract | PASS |
| B · local Phoenix | New synthetic experiments, verified links, constrained fields and matching counts | Dataset `RGF0YXNldDo3`, experiments `RXhwZXJpbWVudDoxMw==` and `RXhwZXJpbWVudDoxNA==`. All 20 tasks, 220 CODE scores, 20 notes, 36 application traces and 20 audit traces reconciled. No missing tasks. | PASS |
| A · GitLab | Authorized isolated MR pipeline and job IDs | No eligible Runner evidence. Use an authorized isolated MR at T with the `rp-analyzer-isolated` tag and `sh ci/regression.sh all`. | BLOCKED |
| B · GitLab | Separate explicit quality pipeline and job ID | No eligible Runner evidence. Start an authorized web pipeline at T with `M2_PHOENIX=1` and the pre-admitted transfer, then manually select `phoenix-evaluation`. | BLOCKED |
| Operational boundaries | No live model calls, business writes or private study access | Zero in F's evaluation. Quality used separate offline inputs. | PASS |

F checked the complete ID arrays for unit 78, contract 55, system 17, producer 11, grader 58 and runner 334. Runner gained three independent controls, five producer checks, two receipt checks and four recovery checks. No IDs changed groups, were renamed or were removed. The platform inventories are in `candidate/*-methods.json`. A draft control initially supplied integer error counts to the final list-based schema. The corrected control used actual method lists and all 48 negative group variants failed as intended. See `candidate/groups.log`. The earlier format error is excluded. F reconciled the native counts in `candidate/cohorts.log` and the 12-trial recheck in `candidate/rev03-new.log`. The lead supplied the adjacent and M1 mutation counts. F compared both new M1 runs with the archived FIX-03 public records. See `candidate/adjacent.log`, `candidate/m1-compare.log` and `candidate/m1.log`.

The ten pairs use `b993983a97413c9b52465d533f34c27d3f26d130` versus T. For `87b9e058c249`, the first observable difference occurs in execution 2 at `choose_check`. After six business reads the baseline stops with `complete`. The candidate requests assertion evidence, finishes with nine business reads, verifies 21/21 on B and reports the mismatch. The grade moves from 0 to 1. `db9ab593db8d` remains a successful intact control. [first_difference](../../test/rp_analyzer_quality/evals/experiments/m2eval/readback.py) walks ordered measurements. `8c5b45a8f9d4` has a verified empty query. `3ff8c094df6d` has a refusal with no count. These comparisons are separate from the FIX-03 versus FIX-04 application changes above.

For local Phoenix, F reconciled the lead's saved [readback for the new comparison](http://127.0.0.1:16006/datasets/RGF0YXNldDo3/compare?experimentId=RXhwZXJpbWVudDoxMw%3D%3D&experimentId=RXhwZXJpbWVudDoxNA%3D%3D) against 715 registration files. The submitted digests for all 263 REST requests and 56 trace projections matched. The readback accounted for 2,479 spans in this fresh batch. Inspect [the resumed execution of 87b9e058c249](http://127.0.0.1:16006/redirects/traces/00385a13431b8442a722655c3e888d00). The new IDs distinguish this batch from earlier comparisons with similar counts. The approved fields, pairs and scores agreed across Linux preparation, native preparation, publication and independent GET-only readback. See `candidate/readback.json`, `candidate/summary-live.log` and `b/private-links.json` under the joint root.

F reconciled 16 native executions of paired tasks and four offline tasks against the full run, including 32 worker histories. F recomputed the SHA-256 of the 108-file transfer as `0192b4d6e17a1ef86faddd67dd2850c05892ca73bd1bc209b1f12da6dab64030` before publication. Removing a grade, exchanging equal-score grades and adding a file each failed admission. The negative-control copy initially inherited the input's read-only mode. F reran the mutations with writable directories only in a disposable copy. The original remained read-only.

[CI-B](../../ci/phoenix.py) snapshots the selected files, verifies the checkout and binds the summary and projected trials before preparing an export. F reproduced the task inputs, outputs and code scores from the earlier FIX-03 comparison for all 20 tasks. Both arms retained the same semantic records across the two studies. F checked the submitted field sets, aliases, grade provenance and trace counts. See `candidate/seal.json`, `candidate/summary-check.log` and `candidate/summary.json`.

F simulated lost acknowledgments after the third trace, first score and final annotation. Each unresolved attempt stayed pending on both retries. The intact batch reconciled successfully. All four retained the identical offline result and issued zero additional writes. The [eight CI-B checks](../../ci/phoenix_checks.py) separately cover unavailable service, missing or misbound grades, stale experiments, ambiguous dataset creation, interrupted readback and disallowed fields. See `candidate/quality-faults.log` and `candidate/faults-extra.log`.

F made zero live model requests, zero business writes and zero Phoenix connections. Only public synthetic records and a simulated teaching receiver were used. No private study materials were accessed. No model judge was enabled. No independent root-cause labels exist for these tasks. The integrated pilot and operational rollout are **DEFERRED**. [M2-CO-01 through M2-CO-09](../phases/TECHNICAL_DEBT.md#m2-carryover) preserve their owners and triggers. M21-R4 and M21-R5 keep the original BFF and sample-expansion triggers. REC-01 and M22-R1 through R3 remain in review.

## Reproduction

Use a clean checkout of T and an absolute Python 3.12 interpreter path in `PY` with the matching wheel installed. Set `N` to a private writable copy of the evaluator evidence folder, `KIT` to the external kit, `PUB` to the retained public FIX-03 directory `98467f6` and `H` to the public FIX-02 directory `90d614e`. Here `H` denotes only that historical archive. Keep the original artifacts read-only. Set `NATIVE` to the new fourteen-trial folder, `TWELVE` to the new twelve-trial folder and `RUN` to the complete new comparison with teaching and origin journals. Use the separately frozen `BUNDLE` for quality replay. The lead's [handoff](../phases/M2_CLOSEOUT_HANDOFF.md) gives the build and fresh process commands.

```sh
set -eu
umask 077
export N KIT PUB H PY T NATIVE TWELVE RUN BUNDLE
export WHEEL="$( "$PY" -IB "$N/verify_build.py" "$T" | "$PY" -IBS -c 'import json,sys; print(json.load(sys.stdin)["wheel"])' )"
export INVENTORY="$BUNDLE/fix02.json"
export O="$(mktemp -d)"
sh "$N/verify-t.sh"
sh "$N/verify-native.sh"
sh "$N/verify-b.sh"
"$PY" -IBS "$N/faults.py" "$BUNDLE" "$O/transfer.json"
"$PY" -IBS "$N/summary.py" "$BUNDLE" "$O"
```

The wrappers record the seven individual probe exits, perform no real export and check the tested revision. Inspect the records for the two expected incomplete-fixture outcomes. For the original verification, run `sh "$N/original.sh" "$O" "$PWD"` with the old interpreter in `PY`, then `sh "$N/verify.sh" "$O/old"` from the clean FIX-03 checkout. Check both original arm summaries. From T rerun `"$PY" -IBS "$N/crossgrade.py" "$O/old"` using the T interpreter. Keep the measurements and reconciliation receipts through review. Remove only new disposable copies after retention approval. Preserve unresolved write intents for the operator.
