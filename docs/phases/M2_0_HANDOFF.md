# M2.0 · Runtime and access

**First line · 2026-12-13 · Ready for second-line review · v0.4 Draft.**
[Independent evaluation](../evaluation/M2_0_INDEPENDENT.md) · [Scope](M2_TASKS.md#m20-runtime-and-access) · [Runtime](../adr/006-runtime.md) · [Observation](../adr/009-phoenix-shadow-evaluation.md)

The owner authorized local administrator reads and deferred ordinary access, the company Runner and the internal index. The results below describe local development. No production workflow or scoring rule changed.

- Verified `SeaFoodKiller/RP-Analyzer` remote dev and local dev at `e82c9643e392ce1997da489d43e4e758c9fd5bf0`. The existing origin points to another owner and was left unchanged. Accepted M1 `f6eb40155557248ddb9ad3cdc87b3c3327592d4d` is an ancestor. Its `src/`, manifest and lock match both dev and the candidate.
- Tested `m2/2.0-runtime-access` at **`ba95b04f290222e84ca9bababbf8be3fe88b37de`**. Resolve the documentation-only handoff SHA with `git log -1 --format=%H -- docs/phases/M2_0_HANDOFF.md`. The Implementation Agent owned Linux, the delivery lead owned the access probes, integration and reruns. The Test Data Producer and Independent Evaluation Agent worked separately. Only public cases were scored.
- CPython 3.12.16, LangGraph 1.3.3, uv and uv-build 0.13.10. Lock SHA-256 `aa5ad7f0d1f654d5d3aacfbd3b843019c6225403ea743df5fc2d028b73f32cb1`. Application wheel SHA-256 `ace9b3dd150ae45831408072e8a6159cb553f4f5951e500b6461bc1f87cec9b4`. All 19 installed Python modules matched the wheel and source. The baseline path revision was `62f89cd54f85909361defd206dab220522ffb290`. Both revision fields in the candidate ledgers equal the tested SHA.

## A · Installation and formal replay

| Status | Environment and owner | Evidence |
| --- | --- | --- |
| PASS | Baseline macOS 26.6 arm64 · lead | `2a2835beb30747a4b832637b67ad1163`, 282 checks, 52/52, 26 equal pairs, 122 reads, 266 altered reports rejected. |
| FAIL | Baseline Debian 12 arm64 · implementation | An arbitrary UID without a passwd entry failed one existing test. With the image's registered UID 65534, all 282 checks, demo, smoke and export-off passed. Formal evaluation exited 3, FileNotFoundError, zero scored and 52 blocked. The build tried `/usr/bin/sandbox-exec`. |
| PASS | Candidate Linux 6.12.76-linuxkit aarch64 · lead | `c8e3b4b982004e1da518dd22bbbd921b`, network disabled, all capabilities dropped, no new privileges. 46 development wheels. Landlock ABI 6 restricted worker reads, libseccomp2 2.5.4 denied sockets for the build and worker. Optional environment separately passed dependency checks (57 distributions), saver import and 8 observation checks. |
| PASS | Candidate macOS 26.6 arm64 · lead | `14e4f86dc5154ddc96d02b951dceb842`, existing sandbox-exec, offline build and installed worker outside Git. |
| PASS | Both candidates · lead and evaluator | Each collected 78/55/17/11/58/79 checks, all 282 original IDs plus 16, zero skips. C02/C03/C04 demo, smoke 3/3, export off and ledger 6/6 passed. Each had 52 assigned, started, completed and successful, 26/26 equal pairs, 122 reads, no timeout, missing key or violation, 266/266 mutations rejected. All three successful ledgers matched key by key on reads, semantic hashes and scores. |
| BLOCKED | Company Runner and internal mirror · site operator | No internal job. Recheck OS, architecture, trusted runtime roots, kernel policy, mirror egress and linked artifacts there. x86_64 and protected isolation remain unverified. |

The [launcher](../../test/rp_analyzer_quality/evals/linux_isolation.py) applies restrictions before site initialization. The parent alone serves authorized reads. Missing isolation exits 5. Build or grading failure exits 3. A failed candidate exits 1. [Independent controls](../evaluation/M2_0_INDEPENDENT.md) include reachable non-loopback and readable file controls, interrupted workers and partial grading.

### Reproduce the public run

Use a clean clone of the tested SHA in each environment. Local Linux used `python:3.12-slim-bookworm` with git, libseccomp2 and uv (local image `local/rp-m20:py312-arm`). Use a fresh platform-specific wheel directory. Only acquisition needs network for the public replay. Set `RP_PIP_INDEX_URL` to a single approved HTTPS index for `python -I -B test/rp_analyzer_quality/evals/offline.py prepare`. This run used the development index and lock-checked cache. The internal operator must constrain redirects and package hosts. There is no default index in the probe.

For Linux mount only the clean clone, wheels and unpacked kit read-only. Use `docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges --user 65534:65534` with a writable copy in /tmp and no host socket. Copy the wheels into `artifacts/m1/wheels` in that copy. On Mac use a separate clean checkout and its own wheels. Run with no secrets, git and uv on PATH, KIT pointing at the unpacked task directory and SYSTEM set to Linux or Darwin. Both kit checksums matched before and after.

```sh
set -eu
q=test.rp_analyzer_quality.evals
PY=$(python3.12 -B -c 'from pathlib import Path
from tempfile import mkdtemp
from test.rp_analyzer_quality.evals.offline import prepare_candidate
print(prepare_candidate(Path(mkdtemp()).resolve(), public_dev=True)[0])')
"$PY" -B -m "$q.m1" prepare
"$PY" -B -m "$q.checks"
"$PY" -B -m "$q.m1" demo --case C02 C03 C04
"$PY" -I -B "$KIT/m2_0_public_checks.py"
"$PY" -B -m "$q.experiments.m13"
OUT=$(mktemp -d)
"$PY" -B -m "$q.m1" evaluate --split dev > "$OUT/result.json" || { rc=$?; cat "$OUT/result.json"; exit "$rc"; }
RUN=$("$PY" -I -c 'import json,sys; print(json.load(sys.stdin)["run"])' < "$OUT/result.json")
"$PY" -B -m "$q.closure_core_checks" --ledger "artifacts/m1/$RUN"
"$PY" -I -B "$KIT/m2_0_public_checks.py" --run "artifacts/m1/$RUN" --system "$SYSTEM"
"$PY" -B -S -m "$q.datasets.dev.make_m1" --output "$OUT/m1-v1.json"
"$PY" -B -S -m "$q.datasets.dev.m20.inputs" > "$OUT/m20.json"
```

## B · Source access and first M2-DATA inputs

| Status | Environment and owner | Evidence |
| --- | --- | --- |
| PASS | Public cold builds · producer and evaluator | M1 C6/S10/K10, plan `1cf5e943faadafe1c898481b6c968dfb4c1a81685d73db49f98e8e4472169f9f`, inputs `d33e48cbb89ce0a436c62088f9de5766f0b0108c72c7955c97d3840ede340750`. [Producer revision](../../test/rp_analyzer_quality/evals/datasets/dev/m20/inputs.py) at tested SHA, two cold builds, SHA-256 `15aec6b1402e92e535dfee8cd7edf3819b04e27c4e611b649eaa67c4f2bee370`. Three R4 copies of C01 include only the second child's assertion, reversed siblings and denial. Seven C05-derived page sequences. All ten admitted, individually missing cases rejected. |
| PASS | Simulated API · lead | Complete first page with zero, stale rows on 403, 404, timeout, 20/21, 20+1, page-two timeout. Only the complete zero search returns empty. Tied timestamps, crossed owners and contradictory totals fail closed. No R4 business fix. |
| PASS | Local deployment · lead | Local 26.0.7 installation, service API 5.15.6 on host and container. Host `rp-2607.localhost:18080`, container `host.docker.internal:18080` with RP Host header. Container checked public metadata only. No sandbox access or seeding. |
| PASS | Synthetic launch · producer | Dashboard `3d0184a` `seeder/seed_executive_demo.rb::find_existing_marker_launch` supplied the GET filter. Complete marker 4/4, unique environment, stream, step and launch pin. Inventory 26/26, suite plus 25 leaves, 21 passed and 4 failed. Overlay 2/2. Both prior details omitted launchId. The launch-scoped retry ID, UUID, test, suite, times and final detail agreed. |
| PASS | Same launch · producer and evaluator | 27 attempts, zero nested, 23 zero totals and 4 singletons, no structured assertion. 40 successful GETs including permission, marker, launch, inventory, overlay, four details, 27 log pages and four repeats. 466 ms aggregate. Seven separate discovery GETs. Both matched SHA-256 of ordered attempt IDs, totals and log (ID, owner, time) triples `0ae9c0758d32fbfeb2c210c34f16e36d1b4b137bd945d817d467cc40e0281412`. |
| PASS | Local administrator with project membership · lead | 02:51:47–02:52:05 UTC. Failed → passed had 0→0 logs. Failed → failed had 0→1, the final attempt owned the text. Repeated both pairs, 8 logical log reads across 32 GETs including 4 identity checks, no page turns, failures or retries. Each pass took 1.90–8.50 s under concurrent load. Separate CLI checks took 115/77 ms, 8 GETs per pair. Three additional self GETs prepared the locator for the pair batch and two CLI invocations. |
| BLOCKED | Site operator and producer | Ordinary reader, retention, multi-row ordering, real second page and nested assertion remain open. Find another authorized launch. If absent, request separate writer approval for one marked suite with two children, first empty, second with 21 ordered logs and sole assertion on row 21. Agree expiry and cleanup first. |

For [the GET probe](../../test/rp_analyzer_quality/evals/m20_rp.py), use the approved `pf.seed_run` filter across all pages. Pin the exact launch, pair, UUIDs and cutoff in the restricted store. Use `"$PY" -B -m "$q.m20_rp" --local-scope "$SCOPE"` with the approved key injected as `RP_API_KEY`. Keep credentials out of the JSON. Supply `project, reader, environment, seed_run, launch, launch_uuid, cutoff, original, original_uuid, final, final_uuid` and the explicit local exception `local_admin=true`. Use integer `request_limit=10, seconds=15, page_limit=2` to reproduce the local caps. No HTTP retries. The first CLI wrapper omitted two limits and stopped before project reads. Readiness required a finished failed launch with an end time, retry marker and fully reconciled pair. Pages start at 1, size 20, `logTime,DESC`. Repeats agreed, but zero or one row cannot establish sort stability. The rehearsal used elapsed checks and socket timeouts. Pilot budgets remain open.

## C · Native PostgreSQL

| Status | Environment and owner | Evidence |
| --- | --- | --- |
| PASS | Disposable Docker PostgreSQL 18.6 amd64 · lead and evaluator | LangGraph 1.3.3, checkpoint 4.3.2, checkpoint-postgres 3.3.0, psycopg and binary 3.3.10, pool 3.3.4. Wrong effective path rejected before setup, still zero tables. Fresh setup created only `checkpoint_migrations`, `checkpoints`, `checkpoint_blobs`, `checkpoint_writes` under `analyzer`. Thread `ce1f29ef237e485c9a38bcaec743b3ac` recovered `synthetic-saved` after closing and rebuilding. Other thread absent. Repeat setup preserved state. Independent read-only SQL and saver agreed. |
| BLOCKED | Shared instance · database operator | The active docker-desktop context had no RP workload. Local kind-rp2607, namespace reportportal, ran the PostgreSQL 18.6 StatefulSet and Service on 5432 with an 8 GiB PVC. API, jobs and UAT all referenced the initialization Secret key. API used the same bootstrap superuser and database. No dedicated Analyzer role or namespace found. No use of that login, RP SQL, grants or migrations. Confirm dedicated database, isolation, usable capacity, retention, backup and deletion owner on site. |

Use a fresh loopback-only disposable database for [the probe](../../test/rp_analyzer_quality/evals/m20_postgres.py). Install `uv --offline pip install --python "$PG_PY" --no-index --find-links "$OPTIONAL_WHEELS" -r test/rp_analyzer_quality/evals/m20-postgres.txt` into a separate installed environment using the matching optional wheel cache. Provision `rp_analyzer_probe` and a non-admin login `analyzer_probe` with a generated ephemeral password. Revoke PUBLIC database and public-schema privileges there, grant the login CONNECT only on the database, create schema `analyzer` owned by it and set its search path to `analyzer`. Inject only PGPORT and PGPASSWORD. Run `PGOPTIONS='-c search_path=public' "$PG_PY" -B -m "$q.m20_postgres"` expecting exit 1 and no tables, then omit PGOPTIONS expecting exit 0 and `fresh=true`. The lead stopped both disposable database containers and discarded their 256 MiB memory volumes. No backups or persistent jobs.

## D · Phoenix walkthrough

| Status | Local Phoenix 23.0.0 · lead and evaluator | Evidence |
| --- | --- | --- |
| PASS | Off | C02 and C03 issued two reads each, no exporter or spans. |
| PASS | Received | API returned exactly two roots and four children for this run. Export took 941/512 ms. No source rows, answer labels or grade in the batch. |
| PASS | Export fault | Non-listening ports timed out in 533/206 ms, three spans lost each and none received. All six receipts matched their case's read order, charges, decisions, references, report, stop and independent grade. |

Open [local Phoenix](http://127.0.0.1:16006/) → project `m13-local-403a87e` → Traces. Match the IDs below or follow the scoped API links. Expand `investigate`, then the two `read` children (items, logs). Those spans time real operations. The root's `origin=record` events use the end timestamp. They show order only.

1. [C02 · 82be8b646ac505fa1b3909bf4ce68fa4](http://127.0.0.1:16006/v1/projects/m13-local-403a87e/spans?trace_id=82be8b646ac505fa1b3909bf4ce68fa4) · In `perform_check` step 2, empty with total and returned 0 came from complete page 1. Follow `verify_claims` to `logs_empty`, then `publish_report` to complete.
2. [C03 · 25a6b4c54ee2f775128091ca630e35ec](http://127.0.0.1:16006/v1/projects/m13-local-403a87e/spans?trace_id=25a6b4c54ee2f775128091ca630e35ec) · Denied, no rows disclosed, total unknown and both count fields omitted. Only attempt failure and retry status survive. Stop denied.

**Code walkthrough.** Can the original failure support absence? [probe.py](../../test/rp_analyzer_quality/evals/experiments/m13/probe.py) `run_trial` invokes the existing investigation. `MeasuredSource.read` times each actual read. [grade](../../test/rp_analyzer_quality/evals/graders/m1.py) checks physical calls in the quality process. `recorded_events` calls `check_coverage` before [allowlisting and delivery](../../test/rp_analyzer_quality/evals/experiments/m13/observation.py). Change C03's unknown total to a stale 0 or remove C02's page and [the regression](../../test/rp_analyzer_quality/evals/test_m20_access.py) `test_contradictory_log_coverage_withholds_trace_without_repairing_grade` requires no send and retains the grading error.

Reuse [M1.3-R1](../../test/rp_analyzer_quality/evals/experiments/m13/README.md) in a **fresh checkout** after public preparation. In a separate installed environment add `opentelemetry-sdk`, `opentelemetry-exporter-otlp-proto-common` (both 1.46.1) and `openinference-semantic-conventions` (0.1.48) with `-c test/rp_analyzer_quality/evals/experiments/m13/requirements.txt`. Use the existing local collector, no model flags. After shutdown omit `--phoenix` to verify saved receipts offline.

```sh
m=$q.experiments.m13
"$OTEL_PY" -B -m unittest "$m.telemetry_checks" "$m.optional_review_r1"
mkdir artifacts/m13
"$PY" -B -m "$m" > artifacts/m13/off.json
"$OTEL_PY" -B -m "$m" --trace-local > artifacts/m13/local.json
"$OTEL_PY" -B -m "$m" --trace-failure > artifacts/m13/failed.json
"$PY" -I -B -S test/rp_analyzer_quality/evals/experiments/m13/readback.py --phoenix
```

## Limits and rollback

- **M2.1** has admitted public inputs and two limited local admin examples. Ordinary access, nested evidence and actual paging remain open. R4 is input-only.
- **M2.2** has disposable storage evidence. Shared isolation and the investigation contract are open. Resolve [stale inventory after restore](M1_REVIEW.md#recovery-boundary) before enabling recovery.
- **M2-EVAL** has reviewable local traces. Datasets, experiments and judge work remain unstarted. No protected evaluation, model calls, GitLab job or deployment.
- Stop the optional probes and return to the preserved dev checkout for rollback. The existing RP and Phoenix processes remain running. Public ledgers are in ignored `artifacts/m1/<run>`, Phoenix receipts in `artifacts/m13`, wheel and sanitized local checks in `artifacts/m20`. Keep restricted locators outside Git. Await architect review and a separate owner decision.
