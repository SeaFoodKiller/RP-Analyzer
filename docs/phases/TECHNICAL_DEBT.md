# RP Analyzer · Technical debt and site checks

[Roadmap](README.md) · [M2 work orders](M2_TASKS.md) · [Integrated baseline](https://github.com/SeaFoodKiller/RP-Analyzer/pull/4) · 2026-12-13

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
| Build and CI | Local macOS and Linux checks do not establish company readiness. | CI owner · verify the internal package source, target GitLab Runner and isolation for [M2.3](M2_TASKS.md#m23-gitlab-and-pilot-exit). Keep the ordinary regression job independent of Phoenix and models. |

Keep the completed local [shadow evaluation](M2_TASKS.md#m2-eval-observe-and-evaluate) and [historical research limits](M1_REVIEW.md#evidence-limits) in their own records. Neither blocks the M2.2 recovery work.
