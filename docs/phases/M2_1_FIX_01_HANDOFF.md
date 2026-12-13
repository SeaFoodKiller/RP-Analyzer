# M2.1-FIX-01 · Evidence conflicts and authorization failures

First line · 2026-12-13 · [M2.1 handoff](M2_1_HANDOFF.md) · [Prior evaluation](../evaluation/M2_1_INDEPENDENT.md) · [Claim verification](../adr/007-claim-verification.md) · [Independent evaluation](../adr/008-independent-evaluation.md)

| Revision | Identity |
| --- | --- |
| Verified [SeaFoodKiller/RP-Analyzer](https://github.com/SeaFoodKiller/RP-Analyzer/tree/c3f4e2c19f9ffd27fe42b05b5e8b360fb14d9972) · `m2/2.1-read-only-investigation` | `c3f4e2c19f9ffd27fe42b05b5e8b360fb14d9972` |
| Tested · `m2/2.1-fix-01` | `6b32496c5b915efbf1e5ef9305c2d53c364e5c41` |
| Documentation handoff | Resolve the exact commit with `git log -1 --format=%H --diff-filter=A -- docs/phases/M2_1_FIX_01_HANDOFF.md` |

The remote matched the reviewed SHA. The baseline differs from the prior tested `55b0ca8` only in documentation. The existing origin and other worktrees remain unchanged. The delivery lead reproduced the failures before edits, integrated three local commits and repeated the unchanged external checks. All four kit hashes matched before and after.

## Before and after

| Original checks · installed macOS wheels | Reviewed baseline | Tested candidate |
| --- | ---: | ---: |
| M2.0-S1 delivery | 8/8 · exit 0 | 8/8 · exit 0 |
| Historical M1 sibling scheduling | 5/5 · exit 0 | 5/5 · exit 0 |
| R1 · cross-owner log conflict | 4/7 | 7/7 |
| R2 · single-record verification | 2/7 | 7/7 |
| R3 · membership failure | 3/9 | 9/9 |
| **Default Core** | **9/23 · exit 1** | **23/23 · exit 0** |
| Deferred R4 and R5 | 3/5 | 3/5 |

**Fault origin.** Every status below was injected into an offline transport. No requests were sent to live RP or BFF services. The saved BFF control is also a simulation.

| Simulated endpoint | Fault | Expected behavior |
| --- | --- | --- |
| RP membership · `/api/users` | 401, 403 or confirmed membership loss | Stop as `denied` and withdraw all findings. |
| RP membership · `/api/users` | 503 or timeout | Stop as `unavailable` or `timeout` and withdraw all findings. |
| RP logs · `/api/v1/{project}/log` | 403 with stale rows | Discard that query and recheck access before any sibling read. |
| Optional BFF navigation · simulated `/navigation` | 503 or deadline exhaustion | The 503 preserved direct findings. Exhaustion remains the separate R4 defect. |

### R1 · Follow a withdrawn finding

The Implementation Agent owned R1 and R3 in `8285aa0`. Previously a second-page error could skip the ownership comparison at the end of a query. A finding based on A could survive conflicting evidence from B.

1. [`reportportal/logs.py::read_pages`](../../src/rp_analyzer_agent/adapters/reportportal/logs.py) records each ID and owner after checking scope and event bounds. In the paired input, one ordinary row midway through B1 shares A's assertion ID. A repeat under the same owner invalidates that query. A second owner establishes conflict immediately.
2. [`reportportal/__init__.py::RPSource.read`](../../src/rp_analyzer_agent/adapters/reportportal/__init__.py) clears pending log reads and ordered digests. The physical suffix is A, membership, B1, publication membership. There were 17 simulated attempts, zero HTTP and no B2 request or request span.
3. [`investigation/__init__.py::current_access` and `review_findings`](../../src/rp_analyzer_agent/investigation/__init__.py) remove both log queries and their references before rechecking the claims. Only `attempt_failed` survives. The stop is `conflict`. See [OwnershipTests](../../test/rp_analyzer_quality/evals/test_m21_fix01_access.py) and [WithdrawalOrder](../../test/rp_analyzer_quality/evals/test_m21_fix01_independent.py).

### R2 · Check the submission on its own

The Independent Evaluation Agent owned [m21_independent.py](../../test/rp_analyzer_quality/evals/m21_independent.py) and [SubmissionConsistency](../../test/rp_analyzer_quality/evals/test_m21_fix01_independent.py) in `6b32496`. A valid-looking citation set previously hid contradictions in execution, subject, reason and timing. `verify_nested` and `verify_retry` reconcile physical receipts and lineage. `verify_report` binds each numbered run, request, charge, query, evidence version, decision and published value. Each of the six contradictory copies now raises a controlled ValueError for its own condition. The quality checks use no application parser or publication logic.

### R3 · Keep the first failure reason

A permission boolean previously turned outages and timeouts into denials. [Reader.check_membership](../../src/rp_analyzer_agent/adapters/reportportal/access.py) retains the cause. [The final review](../../src/rp_analyzer_agent/investigation/__init__.py) withdraws all material after global failure and preserves actual charges. [publish_report](../../src/rp_analyzer_agent/investigation/verification.py) directs denied users to check permission, a 503 to restore identity service and a timeout to check response time. [MembershipTests](../../test/rp_analyzer_quality/evals/test_m21_fix01_access.py) check the first, pre-B2 and publication boundaries, stopping without retry or export.

## Independent review · first line

**Signed by the Independent Evaluation Agent · 2026-12-13 04:22 UTC · tested SHA above.** Conditions and counterexamples were recorded at 04:17 UTC before inspecting the candidate. The evaluator independently reproduced the candidate external results and ran nine new checks.

- **R1** · A later ordering error on B1 leaves A's mismatch intact with distinct IDs. Changing one ID to a shared ID withdraws it. A misowned row or stale 403 body cannot establish that conflict.
- **R2** · Renaming the run and rebinding all requests succeeds. Reusing one request fails. A child event at its end is valid, one microsecond later fails. Capture after cutoff remains legal. A missing prior launchId still requires the unique retry link.
- **R3** · A scoped log 403 permits a fresh check for the sibling. A later publication 503 clears everything, as does a timeout after conflict. All 50 injected failures across ten membership checks stopped at the correct request, retained charges and prevented export.

The Test Data Producer supplied [eight ownership sequences, five identity replies and six copy mutations](../../test/rp_analyzer_quality/evals/datasets/dev/m21/fix01.py) at `73ad0a3`. Independent cold builds matched SHA-256 `88f7e2dc3e2d1061ee0482d05f1e7505bc83cd56c1f8c555edcc8c32f1478294`. Each of 19 single omissions blocked admission. An explicit timeout response remains a supplied input. Removing a required page blocks its lane.

**Archive only.** The new verifier accepted six export controls, three simulations (full, 17-request partial, BFF 503) and all three prior RP reports (S1 and both retry outcomes). The evaluator rejected 36/36 in-memory mutations across five submissions. The lead separately challenged three simulated reports with 16 edits each. Rejections increased from 21/48 to 48/48. These checks overlap and carry no experimental score. The previous archive, pins and ledgers matched their original hashes. The two Phoenix experiments, 14 trials, 98 ratings, six evaluator previews and annotation remain historical.

## Public regression

Python 3.12.16 · LangGraph 1.3.3 · uv 0.13.10 · identical 24-module wheel SHA-256 `79e72ec05a6e014ea0c55a96afe0cea0a2c79e69ff2db6dae71d86138fcfcbfc`.

| Environment · run | In-process checks | Isolated dev replay | Tampering rejected |
| --- | ---: | ---: | ---: |
| macOS 26.6 arm64 · sandbox-exec · `d183c67279de40f89313723e7c2ed1c2` | 367/367 | 52/52 | 266/266 |
| Linux Docker 6.12.76 arm64 · Landlock and seccomp · `0963c1ee6d674ffc878635a504099a9c` | 367/367 | 52/52 | 266/266 |

Both inventories retained 350 IDs and added 4 input, 4 implementation and 9 independent tests. No skips. All 26 pairs agreed. Each platform matched its previous ledger on all 52 normalized results, 122 ordered reads and individual scores. No rubric, input snapshot, lock or dependency changes.

## Reproduce offline

Follow the [existing installation recipe](M2_0_HANDOFF.md#reproduce-the-public-run) with cached platform wheels in separate clean checkouts. Use the corresponding non-editable Python 3.12 as PY and the absolute extracted directory as KIT. Run each external command separately on both revisions. The last check is expected to exit 1 only on baseline.

```sh
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
"$PY" -I -B "$KIT/m20_s1_review.py"
"$PY" -I -B "$KIT/m21_r4_public_checks.py"
"$PY" -I -B "$KIT/m21_l2_review.py"
```

On the tested revision use the host and existing offline Docker profile. Set RUN to the returned run ID. Set SCOPE to the existing local M2.1 scope directory described in the [prior handoff](M2_1_HANDOFF.md#recheck-the-handoff). The last two Python commands read files only.

```sh
q=test.rp_analyzer_quality.evals
"$PY" -BS -m "$q.datasets.dev.m21.fix01" | shasum -a 256
"$PY" -B -m "$q.m1" prepare
"$PY" -B -m "$q.checks"
"$PY" -B -m "$q.m1" evaluate --split dev
"$PY" -B -m "$q.closure_core_checks" --ledger "artifacts/m1/$RUN"
D="$SCOPE/m21-55b0ca8"
"$PY" -BS -m "$q.m21_independent" --controls "$D/controls"
"$PY" -BS -m "$q.m21_independent" --controls "$D/controls" --live "$D/live" --scopes "$SCOPE"
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
```

Local supplemental receipts and scripts are in ignored `artifacts/m21-fix-01/6b32496`. Run `"$PY" -IB artifacts/m21-fix-01/6b32496/eval-matrix.py "$SCOPE" "$D"` for the independent offline matrix.

## Open risks and rollback

- **R4** · Before enabling BFF, address navigation consuming the publication deadline. The simulated 503 control still passes. Exhaustion still withholds the report's findings. R3 now preserves `budget_exhausted` where the baseline labeled it `denied`.
- **R5** · Before broader sampling, address unrelated retries in the same launch. A directly bound original still stops at `invalid_binding` when another case has a retry. The other two controls still pass.
- Deeper hierarchies, concurrent changes, clock skew and actual site faults remain untested. Internal consistency cannot authenticate a coherently altered archive. Ordinary readers, internal packages and the company Runner remain site checks.

Rollback by selecting the preserved reviewed checkout and its wheel. Keep prior records intact. No live RP, BFF or Phoenix requests, protected evaluations, model runs, database access or M2.2 work. Local commits only, awaiting second-line Architecture Review and the Owner's decision.
