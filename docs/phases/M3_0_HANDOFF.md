# M3.0 · Independent Analyzer Service

**20 December 2026 · First-line submission for Architecture Review** · [Service and runbook](M3_0_SERVICE.md) · [Independent evaluation](../evaluation/M3_0_INDEPENDENT.md) · [Remaining obligations](TECHNICAL_DEBT.md#m30-local-evidence--20-december-2026)

One CI process submitted one original failed attempt and exited on a durable 202. The same key returned 200. After API restart, a separately authorized Dashboard backend found the investigation and obtained its exact report. An explicit revision supplied a separate budget for an interruption experiment. The successor finished the same revision, with a new execution generation and the original deadline. Both the controlled HTTP source and the existing local RP S1 produced the same business findings within their respective pairs.

**Scope of the live result.** The Owner explicitly authorized an administrator token for this exercise. The local account had ADMINISTRATOR and PROJECT_MANAGER. This is evidence for recovery on the selected synthetic record. It does not demonstrate ordinary project access, least privilege or multi-project isolation on real RP. The result under the Owner variation and the original reader condition are tracked separately. No role, account or RP record changed. The password was unused.

## Release identity

| Point | Value |
| --- | --- |
| Branch | `m3/3.0-analyzer-service` · local only |
| B | `9c130079d2661026e5631d4e66f7c3e5d6ed3b06` from m2/closeout. Both P2 fixes present. Four documents since `c4c16d4d9acba86a34d4b43a2e736aaa562c0854`. |
| T | `884077e83a7069f7e2440e31a3f4c98bbe00707f` · eight local commits from B, 52 changed files. Code, examples, lock, OpenAPI, inputs, public evaluation and deployment drill frozen together. |
| H | Direct child of T containing only review documentation. Full identity, file delta and clean status are recorded after commit in the Owner message and local evidence. |
| Wheel | `c0e92eb601c9f7baec766723a90414521504528b97e3e1bbbde967ac901bd08b` on both platforms. 42 application Python files and four metadata files. |
| Lock | `d7ac1a9980ba67b3b712ba197b63b6eedb6d02b7e9eca54af92b6c61d28d9807` |
| Test data | Producer source `ae952b4b0c7f78ee29a731626eb7a5d45eb126d3` integrated as `e628738`. Public input `m30-rp-v1`, SHA-256 `bbf490159243fc97a0a146641eff880513071d7a9f79f33533e19c179bed1727`. |
| Evaluation | Independent evaluator source `6b16dfa4d9792f815b7213d51a03f45e39452bc9` integrated as `d82b965`. References held separately. Head and Worker checks do not count as independent scores. |

The [allocation and design](M3_0_SERVICE.md#decisions-and-ownership) explain the four initial worktrees. Head owned the API, registry, admission, SQL layout, clients, packaging, drill, integration and platform jobs. Worker owned execution, fencing, checkpoint handling and RP. A dedicated producer generated inputs. A separate evaluator designed controls before receiving outputs. A supplemental regression runner separately exercised affected M2 paths. No shared CI changes. Model and judge requests, Phoenix publication, BFF navigation, pushes, PRs, merges and deployments were all zero. Later phases remain unstarted.

## Worked case and contrasting input

| Business question | Code and decision | Evidence |
| --- | --- | --- |
| Did admission actually commit? | [operations.py](../../src/rp_analyzer_agent/service/operations.py) · `admit` commits a key, a series and one deadline before returning the snapshot. The client can exit without holding a lease. | `demo/admission.json`, `replay.json` and `first-counts.json` show 202, 200 and one job, one key, one report. Eight simultaneous posts and a lost reply are separate C01 checks. |
| Whose report may the backend read? | [api.py](../../src/rp_analyzer_agent/service/api.py) · `authorized` checks the operation and binding. `visible_job` matches both project binding and opaque ID. [dashboard.py](../../examples/m30/dashboard.py) checks its human decision for each call. | B02/B03 pair two projects with identical numeric IDs. The wrong alias looks absent even for a dual-project backend. A withdrawn human decision stops before Analyzer. |
| What did the first worker know? | [evidence.py](../../src/rp_analyzer_agent/service/evidence.py) · `locate` and `bind_series` verify the failed parent, suite and child ownership before pinning. [worker_ledger.py](../../src/rp_analyzer_agent/service/worker_ledger.py) · `ServiceProgress.put` commits native progress under a lease. | `real/prefix.json` has the first logical action, the item checkpoint and 12 charged reads. The second report did not yet exist. |
| Can the successor continue? | [worker.py](../../src/rp_analyzer_agent/service/worker.py) · `investigate` performs fresh membership and source comparison before forking the checked pointer. Each saved path belongs to the same target. | `real/attempts.json` contains 13 additional recovery checks. E02 changes a saved page while retaining the total. The revision stops with SOURCE_CHANGED. |
| What can be stated? | [verification.py](../../src/rp_analyzer_agent/investigation/verification.py) · `verify_claims` checks evidence. [projection.py](../../src/rp_analyzer_agent/service/projection.py) · `claims` selects published IDs and their checked references. | One child had zero logs. The other had 20 + 1, with the only assertion on the last row. Failure and status mismatch were supported. No mechanism was asserted. A denied page cannot establish absence. |
| What happens after commit? | [Ledger.publish](../../src/rp_analyzer_agent/recovery/ledger.py) writes a unique report and terminal state under current ownership. `authorize_view` separately checks current disclosure rights. | D03 killed the worker on either side of publication. F02 verifies an earlier report remains readable when a later revision cannot publish. |

## Two-client drill on T

The preliminary synthetic milestone is retained under `../preflight/demo1` relative to the T evidence directory. Its first admission returned 202 and the replay 200. After restart the backend returned the committed report. The database contained one request, one revision, one report and two logical actions. This milestone precedes formal scoring.

| Measured on the successful T runs | Controlled origin | Local RP 26.0.7 S1 |
| --- | ---: | ---: |
| Worker GETs for uninterrupted revision 1 | 18 | 38 |
| Worker GETs at interruption on revision 2 | 6 | 12 |
| Additional membership and prefix comparison GETs | 7 | 13 |
| Total Worker GETs on revision 2 | 25 | 51 |
| Logical actions per revision | 2 | 3 |
| Separate authorization GETs across five report views | 45 | 95 |
| Report publications per revision | 1 | 1 |
| Execution generations for revision 1 and 2 | 1 and 2 | 1 and 2 |

The successful live investigation `7098c1a7e0394e16a1e0690056d37906` used revision 2 as the experiment. Admission at 05:14:27.798373 UTC set a 05:16:27.798373 deadline. Generation 1 exited after the item checkpoint. Generation 2 kept that deadline, paid for fresh comparisons and ended with 45 of 96 physical slots remaining. The five views used a different ledger. The live business source was read only through its local HTTP API. Public metadata returned service API 5.15.6. The evaluator's independent 19 GETs confirmed target UUIDs, log ordering, owner, page coverage and the final assertion digest. The local evidence records the separate preliminary selection, account probes and the fresh source receipt. No claim of exactly-once delivery to RP follows.

The controls exercise an earlier page, late rows, replacement, retry change, reopening, different UUIDs, unconfirmed delivery, access changes and incompatible checkpoints. Only the controlled origin exercised deliberate source changes. The actual S1 was stable. The [independent results](../evaluation/M3_0_INDEPENDENT.md) identify each scope and discrepancy.

## Independent decision

The original matrix has **24 PASS, 0 FAIL and 2 BLOCKED**. H01 and H02 require an ordinary project reader. Both local administrator trials passed on repeat with the Owner's exception. The evaluator recorded 36/43 public scenarios passing initially. The seven failed cases passed on isolated replay at the same thresholds. Three adjacent cases and three further checks of the identity exception and source evidence passed. The grader accepted one valid receipt and rejected six inconsistent ones. The [independent account](../evaluation/M3_0_INDEPENDENT.md#decision-by-scope) covers the 49 assignments, including 59 revisions and 31 publications. It retains every failed attempt separately.

In a separate check, the integration owner ran all 43 public scenarios consecutively against one fresh installation. **43/43 passed** without a retry. The wheel, lock, input, scenario names and 93 individual result digests across the first series, repeats and serial run were verified against their plans. See `serial/`, `verified-attempts.json` and `check-receipts.py`. This adds a reproducibility check to the independent results. It leaves the concurrent failures open.

## Regression and builds

Python 3.12.16, uv 0.13.10, FastAPI 0.168.3, Uvicorn 0.58.0, LangGraph 1.3.3, PostgreSQL checkpointer 3.3.0, psycopg 3.3.10, pool 3.3.4, PostgreSQL 18.6. macOS 26.6 arm64 hosted both the service and local Docker. The database image was preloaded linux/amd64 under emulation. The Linux aarch64 regression worker used a networkless local container, a separate PostgreSQL instance and the existing offline wheelhouse. The service and both platform runs matched the same source bytes and wheel. A separate offline installation loaded the core package without the service and recovery extras. No service run on a company Runner is implied.

Each cell below gives collected / executed / passed. On each platform all six groups had **zero failed, errors, skipped, added and removed** relative to B's actual named methods. The unchanged CI controls also had zero in those five categories. The older CI summary compares against FIX-03 and shows 14 earlier runner additions. `baseline-identities.json` compares directly with B's retained six-group IDs instead.

| Group | macOS | Linux |
| --- | --- | --- |
| Unit | 78 / 78 / 78 | 78 / 78 / 78 |
| Contract | 55 / 55 / 55 | 55 / 55 / 55 |
| System | 17 / 17 / 17 | 17 / 17 / 17 |
| Producer | 11 / 11 / 11 | 11 / 11 / 11 |
| Grader | 58 / 58 / 58 | 58 / 58 / 58 |
| Runner | 334 / 334 / 334 | 334 / 334 / 334 |
| Total methods | 553 / 553 / 553 | 553 / 553 / 553 |
| CI controls | 13 / 13 / 13 | 13 / 13 / 13 |
| Native FIX-04 assignments | 14 / 14 / 14 | 14 / 14 / 14 |
| Interrupted duplicate | 1 / 1 / 1 | 1 / 1 / 1 |

New test methods are outside the historical suites. macOS collected, executed and passed 19 additions, two producer checks, eight worker checks and nine API/registry checks. There were zero failures, errors, skips or removals. The two platform totals are separate replications. The service and independent scenarios are counted separately from test methods.

The [M2-L2](M2_L2_HANDOFF.md) regressions retain Docker endpoint selection and expiry settlement checks. `supplement/summary.json` records 53 M2.1 methods repeated from the main inventory, seven public wheel trials, five storage/privacy checks, 36 direct controls, five clock probes, 22 Docker settings and 11 selected native worker assignments. All passed. The actual local daemon matched preflight. Dispatch and FIX-01 expiry settled 36,684 and 16,400 microseconds after the effective deadlines respectively. Equality remained valid and one microsecond early remained invalid. The supplemental scheduler stopped after the initial lanes to reduce concurrent database load. The focused selection ran separately. The larger historical cohorts were rescored from archives and excluded from fresh totals. Historical Linux 13/14 and 14/14 both reproduced offline. The cause of that earlier reversal is still unknown. A new deterministic 664,854 microsecond reversal was rejected by the service and by the unchanged grader on both fresh platform receipts.

## Operating limits and first attempts

High concurrent load on this machine exposed repeated lease loss. First-run diagnostics are retained, including the two suspended evaluation shards. The first synthetic drill reached generation 7 before publishing revision 1, debited 24 slots including four unresolved membership reservations, and failed the strict source-count check after readback. Its SQL observations survived. The source journal was in temporary storage and was not copied before the failing check. The first administrator drill stopped with UPSTREAM_ERROR. Its client receipts and failure log survive, but the temporary SQL ledger was removed during cleanup. The exact failing GET and precise pressure mechanism cannot be reconstructed. The two first drills are not passes. See `first/`.

The successful comparisons used the unchanged T wheel, original timeouts and fresh stores, with the drills serialized. The checks in `verify-drills.py` compare the two successful runs with their source receipts. They cannot explain missing first-attempt evidence. A failed initial run remains a capacity and diagnostics risk. Do not extrapolate a safe production concurrency level from these trials.

Drain blocked new work while old keys and authorized reports remained readable. Both drills paused, stopped the processes, reopened the same database with the same build and compared both reports, deadlines and charges. Readiness recovered with a worker. A separate rebuild of B accepted its own layout, refused an unknown version and accepted its original layout after transaction rollback in an isolated store. T refused the legacy target. The service initializer left an unknown marker untouched. This is a same-version restart exercise. It establishes no cross-version downgrade or backup restore.

## Reproduction and evidence

Start at clean T with the [local installation instructions](M3_0_SERVICE.md#run-a-local-sandbox). Run each platform job in its own clean checkout. Keep runtime settings private. Run the two drills serially and use the [S1 instructions](M3_0_SERVICE.md#repeat-the-authorized-s1-control) only under current local authorization. The controls use the [public replay](../../test/rp_analyzer_quality/m30/evaluation/README.md). The job-specific tests do not depend on an external implementation packet.

```sh
set -eu
T=884077e83a7069f7e2440e31a3f4c98bbe00707f
test "$(git rev-parse HEAD)" = "$T"
test -z "$(git status --porcelain)"
py="$PWD/.venv/bin/python"
m=test.rp_analyzer_quality.m30
out=$(mktemp -d)
"$py" -BS -m "$m.data" prepare "$out/input"
"$py" -BS -m "$m.data" verify "$out/input"
"$py" -B -m unittest -v "$m.data.test_inputs" "$m.worker.test_boundaries" "$m.test_service"
"$py" -B -m "$m.evaluation" --tested "$T" --wheel dist/*.whl --out "$out/independent"
# macOS, with an external private work directory
M2_A_WORK=$(mktemp -d) sh ci/regression.sh all
# In the separate Linux job checkout, with a preloaded wheelhouse
M2_A_WORK=$(mktemp -d) M2_A_WHEELS="$WHEELHOUSE" sh ci/regression.sh linux
```

The ignored handoff directory is `artifacts/m3-0/884077e/`. Start with `SHA256SUMS`, `RESULTS.csv`, `installation.json`, `B-T.txt`, `T-H.txt` and `commands.md`. `mac/` and `linux/` retain the per-method ledgers and native assignments. `supplement/` includes commands for the targeted regressions. `demo/`, `real/`, `first/` and `evaluation/` separate successful runs, earlier failures and independent checks. The sample locator and upstream record identifiers stay outside Git. Only run-owned ephemeral resources were disposed. The next decision belongs to Architecture Review and then the Owner.
