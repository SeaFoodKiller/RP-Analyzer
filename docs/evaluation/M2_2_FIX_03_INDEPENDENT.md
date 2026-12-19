# M2.2-FIX-03 and M2-EVAL · Independent evaluation

**First line · Public synthetic data · December 19, 2026**

[Evaluation guide](README.md) · [Previous independent record](M2_2_FIX_02_M2_EVAL_INDEPENDENT.md) · [Independent tests](../../test/rp_analyzer_quality/evals/test_m22_fix03_review.py)

**The candidate met all 12 recovery assignments, up from 7/12.** The evaluator reproduced all five review findings on the baseline before inspecting changes. All 35 historical grades survived independent replay. Architecture review and Owner decision remain pending.

| Tested build | Revision | Installed wheel SHA-256 |
| --- | --- | --- |
| Baseline | `9274e45563a98283ca917149301467f7ca8248b2` | `d5cac9cf08eb72432470cdb97834629a359a86a3b1107e79f66d6fca8ad9c524` |
| Candidate | `98467f67b4e2d86495fb7759714f409774a2f43f` | `96ef44e745917c15bea2bb12b008f300b438ebc1453b93c8215750af86306b5b` |

## Scope and admission

The Test Data Producer (E) supplied [four sources and twelve assignments](../../test/rp_analyzer_quality/evals/datasets/dev/m22/fix03.py). The independent evaluator (F) froze expectations at 02:07:29 UTC, digest `6681995ce4ae03f0341560b95266280d4d1f7bccbe2437d8985c83552e0e87c4`. The delivery lead operated the installed applications, synthetic origin and disposable PostgreSQL. F checked the saved SQL snapshots, caller replies, injected changes and per-process source files offline. All 30 candidate Python modules matched the checkout, wheel and installation.

F admitted the keys and budget at 02:08:31 UTC. A clean build with site packages disabled matched the producer's SHA-256 `d685a6fe45a53318da27f6f2b7b49fd132c215e0f57e3f05e62783dbc4f3d94a`. Three sources matched M2.1 and M2.2 fixtures. The fourth changes sibling A in both item views and adds A's malformed event 7441 at 14:05:06 UTC, leaving B unchanged.

## What happens after a contradictory save?

The [independent audit](../../test/rp_analyzer_quality/evals/m22/fix03_audit.py) reconstructs each required GET from the admitted case, including both pages of B. It compares allowed cached fields, the charged prefix at interruption, expected successors and caller and SQL generations. Time order is checked within each clock domain. A single failed obligation rejects the assignment.

| Public assignments | Baseline met | Candidate met | Required result |
| --- | ---: | ---: | --- |
| Reviews 1 and 2, intact and stale budget | 2/4 | 4/4 | Read the remaining pages and report the mismatch |
| Review 3, parser failure and 403, intact and cleared limitations | 2/4 | 4/4 | Keep the failure-specific stop and advice |
| Pending publication, malformed B or both siblings, intact and B withdrawn | 3/4 | 4/4 | Preserve the active sibling's limitation exactly once |
| Total | 7/12 | 12/12 | One execution per arm per assignment |

| Execution | Processes / kills | Logical actions | Business / identity GETs | Occupied slots | Report inserts |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline | 24 / 12 | 33 | 103 / 131 | 234 | 12 |
| Candidate | 24 / 12 | 36 | 108 / 136 | 244 | 12 |

The matched comparison uses the same driver, `d9ec79725756b6338a79ba4b447345269efe311809a6246243687c1d62328f4a`. Five reports improved and seven were unchanged. Both arms completed all twelve assignments with no missing or duplicate results. A separate baseline pilot used an earlier driver before the grade binding change. Its twelve reports, request paths, outcomes and generations matched the repeated baseline exactly. The tables exclude that pilot.

The interrupted baseline missed three reads after inventory or two after A. Removing the last review's parser limitation produced a false completion. Removing the 403 produced `evidence_gap` with empty limitations in PostgreSQL. The in-memory diagnostic showed `missing_log_read` in that case. Withdrawing B left its exclusive parser limitation in the baseline report. The active A control correctly kept the same warning.

### Worked case · Does a saved budget message override a remaining read?

| Business question | Independent check | Observable result for `review2_stale_budget` |
| --- | --- | --- |
| Which work was already paid for? | `fix03_audit.py::verify_restart` | The first process stopped after A at checkpoint step 6, before `choose_check`. Fourteen physical GETs and two logical actions were already charged. The injected field was `gaps`. |
| What can the new owner still do? | `fix03_audit.py::verify_reads` | Generation 2 rechecked membership at slot 15, authorized and read B1 at 16–17, then B2 at 18–19. Neither inventory nor A was fetched again. |
| Can a report be committed? | `fix03_audit.py::audit` and `verify_findings` | Slot 20 authorized publication. The caller and sole SQL insert agreed on the original failure and the `DONE` versus `QUEUED` mismatch. No cause was asserted. |
| When must B remain unread? | `test_m22_fix03_review.py::test_two_stale_summaries_cannot_block_an_affordable_check_or_refund_a_paid_one` | With a real two-action limit, the resume and publication checks run. B gets no business GET and the stop remains `budget_exhausted`. |

For each version the audit accepted two valid changes to an intact first review. The worker files could arrive in reverse order and a commit timestamp could equal the final authorization time. The audit rejected all 23 inconsistent copies per version, including stale ownership, a second insertion, an inverted GET order and incorrect findings with matching copies and recalculated checksums.

## Additional in-memory checks

F fixed a supplemental matrix at 02:14:54 UTC after development smoke tests, digest `f3f294e4e55e100b10ce1c98ce4b54a70fa212b8dc43bf60d632137f0aa343e3`. Each check required exact recovery reads, consistent terminal limitations and stable revalidation.

| In-memory comparison | Baseline | Candidate |
| --- | ---: | ---: |
| A empty, malformed, 403, 404, 503 or timeout × malformed B retained or withdrawn × review 3 or publication × original, cleared or stale budget limitations | 19/72 | 72/72 |
| Retry passes or fails × first or second review × intact or contradictory summary | 4/8 | 8/8 |

Candidate-only probes forced 404 and 503 separately at six inventory endpoints, after review and at publication. All 24 retained the correct unavailable result, including the extra not-found reason for 404. Both unexplained terminal stops with a remaining read were refused after fresh membership. Both genuine budget stops allowed publication after a second authorization.

## Grading, projection and identity

The [offline replay](../../test/rp_analyzer_quality/evals/m22/fix03_review.py) reproduced all [historical grades](M2_2_FIX_02_M2_EVAL_INDEPENDENT.md#application-comparison) and dimensions. The earlier baseline passed 6/10, FIX-02 passed 10/10 and the additional native group passed 15/15. The six shared candidate records count once. All 283 relevant files matched the original manifest. F reconciled 538 source entries and 28 insertions.

The separate output binds each case to its arm, wheel, revision and observation digest. It preserves the previous grade and version. The historical grader was `eb8eb18c05c9e37d5560f0e3ef2ecfe41b39b1a854dfdaf673456e78fc21e76a`. The new grader was `586dee611aea21a2026f88df579befa6d5fa8e4e7eeb6575822079b9e799a7bf`.

- A query observed at 14:05:35 UTC covers the latest event, including its equivalent UTC+08:00 representation. One microsecond earlier fails for both a complete second page and a timeout after the prefix. The review's 14:05:16 timestamp precedes 19 returned events.
- The evaluator rejected 29 inconsistent observations and accepted five valid boundary controls. An intermediate version still accepted altered launch and cached log ownership. These are now negative controls. The controls change launch identity, child role, parent, repeated log ownership and parser markers. Coordinated copies have recomputed checksums. Swapping one worker's membership GET with its business read fails. Reordering whole worker files remains valid. SQL commit equality with final authorization is valid. Earlier commit, wrong caller generation or an expired transport window fails.
- The original four improvements and six unchanged results survived. Copying a grade used to reduce the apparent gains to three. All seven inconsistent projection copies were refused, including a copied grade, exchanged C02 observations and a coordinated same-score C03 substitution. A separate temporary exercise wrapped historical responses in the current receipt format. The unchanged example passed and all 21 changes failed, including false facts with a matching updated observation digest. These copies test receipt validation only.
- [JudgeIdentity](../../test/rp_analyzer_quality/evals/test_m22_fix03_review.py) uses a synthetic ledger and mock transport after one valid development reply. A single malformed usage with a correct model permits a subsequent trial. A conflicting model or provider stops new reservations even with invalid usage, duplicate or nonfinite nested data or a later SDK exception. A third mock request that previously went through was blocked even after reopening the ledger.

Five independent test methods exposed 23 subtest failures on the old code. These five methods and eight additional [recovery tests](../../test/rp_analyzer_quality/evals/test_m22_fix03_limits.py) passed on the installed candidate.

## Offline reproduction

Run from the tested tree with `HISTORY` pointing to the retained public `90d614e` directory, `NATIVE` to the FIX-03 receipts, `INPUTS` to the frozen FIX-03 inventory and `NEW` to a fresh output path. Use the installed candidate interpreter for the last two commands.

```sh
python -BS -m test.rp_analyzer_quality.evals.m22.fix03_review --inventory "$HISTORY/fix02.json" --history "$HISTORY/compare"
python -BS -m test.rp_analyzer_quality.evals.m22.fix03_regrade --inventory "$HISTORY/fix02.json" --history "$HISTORY/compare" --out "$NEW"
python -B -m test.rp_analyzer_quality.integration.m22_fix03 --inventory "$INPUTS" --folder "$NATIVE" --verify
python -B -m unittest -v test.rp_analyzer_quality.evals.test_m22_fix03_review test.rp_analyzer_quality.evals.test_m22_fix03_limits
```

## Limits

If a worker runs through report preparation with a deliberately corrupted gap, the result identifies an unread owner. Revalidating that already prepared report preserves `evidence_gap` and `missing_log_read` without reopening the investigation. This differs from the pre-publication terminal edge tested above.

These deliberate contradictions provide no evidence of historical misuse or spontaneous corruption during a crash. F relied on the supervisor's saved SQL and trigger history. A simulated deletion of the denied page's cache entry still leaves the independently recorded step and reader denial in force. [The denial rule](../../test/rp_analyzer_quality/evals/test_m22_fix01_binding.py) forbids even replaying that page. This test establishes continued refusal and leaves physical record loss outside the integrity claim.

F made no model calls or Phoenix registrations and opened no private ledger, reviewer answers, proxy result or raw model reply. This assessment covers offline failure handling only. It makes no new claim about historical human agreement, provider billing, real permissions, internal compatibility or deployment readiness. Keep the judge disabled.
