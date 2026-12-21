# M3.0 · Independent Analyzer Service review

**21 December 2026 · Approved scope · local service integration into `dev`**

The Owner authorized a separate M3.0 closeout after architecture review. The second line recommends integrating the local service within that scope. Ordinary-reader verification, a company pilot, rollout, production capacity and later experiments remain outside this decision. No provider, judge or deployment is enabled.

## Reviewed revisions

| Record | Commit |
| --- | --- |
| M2 base before the timing follow-up | `9c130079d2661026e5631d4e66f7c3e5d6ed3b06` |
| Tested service | `884077e83a7069f7e2440e31a3f4c98bbe00707f` |
| [First-line handoff](M3_0_HANDOFF.md) | `4363d693048ac64f10bc609a92e6c518f1a2991d` |
| Incoming dev after [PR 5](https://github.com/SeaFoodKiller/RP-Analyzer/pull/5) | `dd3a5e766e57423b39db66a735310469dfefa9d2` |

The handoff adds seven documentation changes to the tested build. The dev side adds the M2-CO-10 record. The integration keeps the tested service, fixtures and lock unchanged. No M3.1 or M3.2 changes belong in this merge.

## Evidence and limits

The [independent evaluation](../evaluation/M3_0_INDEPENDENT.md#decision-by-scope) records 24 groups met locally after replay. H01 and H02 remain **BLOCKED** for the ordinary project reader. A narrowly authorized S1 administrator run exercised local RP continuity. It cannot establish ordinary reader access or multi-project behavior on a live installation.

Preserve the initial 36/43 result, the isolated 7/7 reruns and the separate serialized 43/43 result. The first demonstration failures have incomplete diagnostic records. Repeated lease loss under concurrent load is an open operating risk. Same-build restart leaves downgrade and backup restore unproved.

Second-line checks used the handoff source and synthetic data. The 78 existing unit checks, two producer checks, nine service contract checks and eight worker boundary checks passed. The generated OpenAPI matched the [checked-in contract](m30-openapi.json) across eight operations. The service and worker checks used import-only substitutes that fail on database access. No native PostgreSQL, live RP, Runner or model run was repeated in this review.

## Decision walkthrough

- Repeating the same authorized submission should return the existing revision. A new reanalysis needs its own request and a valid parent. See [operations.py](../../src/rp_analyzer_agent/service/operations.py) and C01–C04 in the evaluation.
- Report readback rechecks the caller, project binding and current source access. A withdrawn grant must stop disclosure. See [api.py](../../src/rp_analyzer_agent/service/api.py), [evidence.py](../../src/rp_analyzer_agent/service/evidence.py) and the [service tests](../../test/rp_analyzer_quality/m30/test_service.py).
- A replacement worker must respect generation, lease and original budget. D04 rejected a controlled reversal of 664,854 microseconds. The cause of the earlier Linux incident remains unknown. See [worker ledger](../../src/rp_analyzer_agent/service/worker_ledger.py), [boundary tests](../../test/rp_analyzer_quality/m30/worker/test_boundaries.py) and [technical debt](TECHNICAL_DEBT.md#m2-carryover).

## Follow-up

The RP integration owner must verify ordinary-reader normal and resumed runs before claiming that coverage. The runtime owner should retain diagnostic records under load and check clock behavior on the target Runner. Use the existing [service operating instructions](M3_0_SERVICE.md) and [service boundary](../adr/010-analyzer-service-boundary.md). Keep the integrated pilot and rollback drill as separate site decisions.
