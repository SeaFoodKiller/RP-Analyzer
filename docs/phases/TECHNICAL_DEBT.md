# RP Analyzer · Technical debt and site checks

[Roadmap](README.md) · [M2 work orders](M2_TASKS.md) · [Integrated baseline](https://github.com/SeaFoodKiller/RP-Analyzer/pull/4) · 2026-12-13

At the start of a work order, check the trigger for each open item. In the handoff, update affected entries with the tested revision, a regression test and independent evidence. Mark a fix **In review** until reviewed. Keep closed IDs for traceability. Unrelated work can proceed.

## Open engineering items

| ID and status | Owner and trigger | Observed failure | Evidence required to close |
| --- | --- | --- | --- |
| **REC-01** · In review | Investigation and recovery owner · M2.2, before enabling resume | With old evidence and decisions, an invalidated inventory read still permits claims such as C02's empty logs. The fresh workflow rejects denied inventory. See the [reproduction](M1_REVIEW.md#recovery-boundary). | Tested `54a26eec66a6750f4cc30222f4e127ed0dad0be8`. [Executed inventory and selective withdrawal](../../test/rp_analyzer_quality/evals/test_m22_rec01.py), [native restart](../../test/rp_analyzer_quality/integration/m22_storage.py), [original checks 22/38 to 38/38](M2_2_HANDOFF.md#before-and-after) and [independent evidence](../evaluation/M2_2_INDEPENDENT.md). Pending Architecture Review and Owner decision. |
| **M21-R4** · Deferred | RP adapter owner · before enabling BFF navigation | An optional navigation timeout can consume time needed for the final access check. The workflow withholds direct RP findings with `budget_exhausted`. A simulated 503 does not cause this loss. | Compare off, 503 and full timeout under equal budgets with enough time for direct RP. Preserve facts, claims and decisions while still performing the final access check. A genuine revocation or exhausted mandatory budget must still prevent disclosure. |
| **M21-R5** · Deferred | RP binding owner · before expanding the live sample | An unrelated retry in the same launch can turn a directly bound original into `invalid_binding`. This can suppress a valid investigation. | Compare the direct original with and without the unrelated retry. With complete inventory, read only the original's logs. Missing launch linkage still requires corroboration. Ambiguity and crossed scope must not grant access. |

[M2.1-FIX-01](M2_1_FIX_01_HANDOFF.md#open-risks-and-rollback) records the two deferred faults. The offline follow-up controls passed 3/5 at `6b32496`, separate from the 23/23 core checks. The older **M1 R4** concerned reading a second child and [passed in M2.1](M2_1_FIX_01_HANDOFF.md#before-and-after). Keep that regression in place.

## Site checks and limits

| Area | Current evidence | Next owner and decision |
| --- | --- | --- |
| Reader and sample | [Local synthetic records](M2_1_HANDOFF.md#limits-and-rollback) used an administrator with project membership. Depth, list sizes and retry history are bounded. No atomic RP snapshot has been demonstrated. | Site and adapter owners · verify ordinary scoped access before the company trial. Keep wider hierarchies and concurrent changes outside measured coverage until tested. If a pinned view cannot be established on recovery, report the gap. |
| PostgreSQL | [M2.0-S1](M2_0_HANDOFF.md#shared-instance-and-permission-boundary) proved native checkpoint setup in the dedicated Analyzer database. Existing cluster-wide grants were left unchanged by owner decision. | Storage operator · confirm capacity, retention, backup and removal for the pilot. Use disposable storage for failure injection. Cross-database access tests remain out of scope. |
| Build and CI | Local macOS and Linux checks do not establish company readiness. | CI owner · verify the internal package source, target GitLab Runner and isolation for [M2.3](M2_TASKS.md#m23-gitlab-and-pilot-exit). Keep the ordinary regression job independent of Phoenix and models. |

Keep planned [shadow evaluation](M2_TASKS.md#m2-eval-observe-and-evaluate) and [historical research limits](M1_REVIEW.md#evidence-limits) in their own records. Neither blocks the M2.2 recovery work.
