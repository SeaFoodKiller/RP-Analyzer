# M1 Core review and owner decision

**Accepted for offline investigation · 2026-12-13.** The second line recommends closing R1–R3. The project owner accepted the deterministic offline scope and authorized integration into `dev`. Architecture v0.4 remains Draft. M2 is planned.

The reviewed application and grader are at [f6eb401](https://github.com/SeaFoodKiller/RP-Analyzer/commit/f6eb40155557248ddb9ad3cdc87b3c3327592d4d). [5be0bd9](https://github.com/SeaFoodKiller/RP-Analyzer/commit/5be0bd99c6040fcaae19e4d30efc7da906b104d0) adds only the [handoff](M1_FIX_02_HANDOFF.md). The integration preserves the application source, manifest and dependency lock. Start M2 planning from the integrated revision and retain the reviewed SHA for comparison.

## Independent checks

The second line built the candidate wheel offline on Linux x86_64 with CPython 3.12.16, reused the installed locked dependencies in a separate environment and checked the installed package against source. The two unchanged external diagnostics ran outside the checkout with public inputs. The first line documents the separate macOS isolated replay. No private cases, live services or model requests were used for this review.

| Check | Result |
| --- | --- |
| Original diagnostics | Reproduced 8 R1, 2 R2 and 2 R3 failures on the FIX-01 code. All 12 cleared on FIX-02. The earlier CLOSE-02 diagnostic stayed clear. |
| Registered suites | 244/244 on FIX-02. All 235 original test IDs retained, 7 new unit tests and 2 new evaluation tests. |
| In-process public replay | 52/52 successful, 26/26 repeat pairs equal, 122 reads. Normalized reports and read order matched the baseline across all 26 cases. Rejected 266/266 altered reports. |
| Scoring boundaries | Each of the two grading entry points rejected 16/16 stale submissions. Both used public inputs and public expectations. |
| Integration | 282/282 including 38 historical M0 contract checks. The public replay and both diagnostics retained their results. The added tests do not change the evaluation population. |

The [FIX-02 commands](M1_FIX_02_HANDOFF.md#reproduce-offline) describe the candidate run. Use the [local checks](../../README.md#local-checks) on the integrated tree. Updating the package README changed only the wheel's `METADATA` and `RECORD` entries.

| Wheel | SHA-256 |
| --- | --- |
| FIX-02 candidate | `4233f74ddf0984101db8668ad8504ce668c8ae9742b8a2546d421d6806b38b3f` |
| Integrated build | `ace9b3dd150ae45831408072e8a6159cb553f4f5951e500b6461bc1f87cec9b4` |

## What the fixes establish

- **R1.** [Log verification](../../src/rp_analyzer_agent/investigation/verification.py) reconciles the executed read with its query, events, coverage and charge. Twelve step changes across C01, C02, C05, C06, S03 and S07 withdrew only the affected log claim in all 72 checks. A valid partial observation can still support a mismatch. Only an explicit complete empty query can prove absence.
- **R2.** The [independent grader](../../test/rp_analyzer_quality/evals/graders/support.py) requires an actual boolean true for the retained full item. Across K02 and K03 with one or two children, 36 incomplete, missing or mistyped child flags invalidated the stale diagnosis. Both grading entries rejected those submissions and accepted the four intact controls.
- **R3.** In four single- and two-child controls, moving the trace ahead of the reference withdrew the mechanism while retaining the valid comparison. Sixteen changes to the reference read itself also withdrew the comparison. Reordering evidence and citations preserved all four normal reports.

These are targeted controls, separate from the scored population. The [test design principle](../../AGENTS.md#independent-test-design) also led to the following follow-up.

## Recovery boundary

**M2.2 must close this gap before enabling resume.** In a fresh C02 investigation, a denied inventory read with stale rows stops after one call with no evidence or facts. With an already restored state, changing the first `items` step to denied while leaving the old records in place still permits `logs_empty` and a `complete` stop. The grader rejects the stale submission. The same discrepancy affects the C01 mismatch. On K02 and K03 the amount conclusions disappear but the attempt and retry remain. This behavior was also present before FIX-02.

To reproduce from the repository root with the application installed, run the following in Python. The output describes the gap in the reviewed revision.

```python
from test.rp_analyzer_quality.evals.datasets.dev.make_m1 import build
from test.rp_analyzer_quality.evals.test_fix_core import investigate
from test.rp_analyzer_quality.evals.graders.m1 import grade
from rp_analyzer_agent.investigation.verification import publish_report

row = next(r for r in build() if r["case_id"] == "C02")
calls, state = investigate(row)
assert state["steps"][0]["operation"] == "items"
state["steps"][0]["outcome"] = "denied"
print(publish_report(state, [], "complete"))
print(grade(row, state, physical=calls)["first_error"])  # read_semantics
```

The current [entry point](../../src/rp_analyzer_agent/investigation/__init__.py) starts a fresh graph. It has no durable resume path. The M2 application owner must reconcile inventory reads before trusting restored item bindings. The evaluator must check both the published result and stale submissions against [M2.2](M2_TASKS.md#m22-recover-and-publish-once). The ordinary second-child read limitation R4 stays with the reader owner in [M2.1](M2_TASKS.md#m21-follow-a-real-failure).

## Evidence limits

The owner accepted the public delta for this offline scope. The [protected P.2-R1 score](../evaluation/M1_FIX_01_INDEPENDENT.md) of 8/8 belongs only to `9866312` and covers four cases twice. There is no protected result for FIX-02 or for the integration build. The original scores and [M1 exit criteria](M1.md#evaluation-and-exit-criteria) remain intact.

The optional paired study stays **INCONCLUSIVE** with 191/192 verified sender receipts. No promotion, new provider run, durable recovery, site access or release is authorized by this decision.
