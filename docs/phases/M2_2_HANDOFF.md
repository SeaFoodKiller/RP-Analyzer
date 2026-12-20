# M2.2 · Recover and publish once

First line · 2026-12-13 · Draft · Awaiting Architecture Review and the Owner's decision

**Can we finish the search without charging twice for page one?** Yes on the pinned public simulation. In the [restart demonstration](#run-the-demonstration), Child B had 20 of 21 rows on disk at termination. The successor reused those rows, requested only page two, verified the evidence and committed one report. Both authorized copies were identical. A changed snapshot stopped recovery. These results do not establish a stable snapshot at a live RP installation.

| Provenance | Value |
| --- | --- |
| [SeaFoodKiller/RP-Analyzer · dev](https://github.com/SeaFoodKiller/RP-Analyzer/tree/c7aa9e0729390df37dc26a21cb08abd83dec8fd1) | Remote matched `c7aa9e0729390df37dc26a21cb08abd83dec8fd1`. Parent `370436b93e54ff404ff08df03234808d99fa1848` integrated PR #4. Application, tests and dependency files matched `6b32496c5b915efbf1e5ef9305c2d53c364e5c41`. Existing origin preserved. |
| Tested on `m2/2.2-recovery` | `54a26eec66a6750f4cc30222f4e127ed0dad0be8`. Resolve the documentation commit with `git log -1 --format=%H --diff-filter=A -- docs/phases/M2_2_HANDOFF.md`. |
| CPython 3.12.16 · uv 0.13.10 | Installed non-editable wheel SHA-256 `3f27a5b85901608338bd8ccfd9f4b60ac5d4883ae8eab0481b95545afe885395`. All 30 Python modules matched source on both platforms. Baseline 24 modules, wheel `79e72ec05a6e014ea0c55a96afe0cea0a2c79e69ff2db6dae71d86138fcfcbfc`. |
| Optional [recovery extra](../../pyproject.toml) | LangGraph 1.3.3, checkpoint 4.3.2, checkpoint-postgres 3.3.0, psycopg and binary 3.3.10, pool 3.3.4. Only the four PostgreSQL packages and transitive tzdata added to [uv.lock](../../uv.lock) · `c6c5b26ef64d6a148e33483d5014170100db13e092ca5d8e37fd9f588f4bf735`. |
| Public inputs | [Generator](../../test/rp_analyzer_quality/evals/datasets/dev/m22/inputs.py) SHA-256 `acc06de79e58a8e55b024f950f90e11507c62921022652cc85fb057ed5f8f30d`, output `d68bd0caa88fb0bc7a039f7b01f7e02eb7cfc42c0728f0bd61e4e086ee4fea79`. M1 retry and ambiguity cases, M2.0 pages, M2.1 hierarchy, ownership and access responses. |

The Implementation Agent owned REC-01, graph extraction, adapter state and privacy tests. The delivery lead implemented the storage, ownership, worker and process harness, built one candidate and coordinated the runs. The Test Data Producer Agent froze 15 public sources, 4 identity replies and 45 scripts without candidate outputs. The Independent Evaluation Agent froze the conditions, independently admitted the data, ran the processes and reconciled the [observations and counterexamples](../evaluation/M2_2_INDEPENDENT.md). The Phoenix specialist projected saved results and verified the local registration. No grading code is installed in the application.

## Before and after

The five entries in the supplied `RP_ANALYZER_M2_2.zip` manifest verified before and after the run. The archive SHA-256 was `8fd9fad74f482fa016336db59eac4edead9a31adc30ff2c03e07ed245a3105a1`. External scripts stayed outside both installations.

| Original macOS checks | Baseline | Candidate |
| --- | ---: | ---: |
| M2.0-S1 | 8/8 · exit 0 | 8/8 · exit 0 |
| Historical M1 R4 | 5/5 · exit 0 | 5/5 · exit 0 |
| M2.1-FIX-01 default Core | 23/23 · exit 0 | 23/23 · exit 0 |
| M21-R4 and M21-R5 follow-ups | 3/5 | 3/5 |
| REC-01 intact / stale rejected / recomputed | 4/4 · 17/17 · 1/17 | 4/4 · 17/17 · 17/17 |
| **REC-01 total** | **22/38 · exit 1** | **38/38 · exit 0** |

The baseline accepted stale dependent facts on republishing. An intact inventory with a missing log read was its one correct recomputation. [Publication checks](../../test/rp_analyzer_quality/evals/test_m22_rec01.py) now cover direct execution and serialization. The [database test](../../test/rp_analyzer_quality/integration/m22_storage.py) also restarted from a structurally intact native checkpoint with old decisions and a withdrawn inventory. Even with a matching storage checksum the new publication had no dependent facts, claims, decisions or evidence. The independent missing-reference trial damaged a stored citation without updating the checksum and was quarantined. These checks exercise different failure modes. The 38 external checks are excluded from the process count.

| Historical regression | Six groups | Investigations | Closure |
| --- | ---: | ---: | ---: |
| macOS 26.6 arm64 · sandbox-exec · `1b3da829524e4097ad12e61c64437461` | 403/403 | 52/52 | 266/266 rejected |
| Linux Docker 6.12.76 arm64 · network disabled, Landlock and seccomp · `3667e19f0a00469386f58fad03e9613f` | 403/403 | 52/52 | 266/266 rejected |

Both group inventories were 78, 55, 17, 11, 58, 184 with zero skips. The original 367 IDs were retained in their groups. The 36 additions comprised 9 input, 12 implementation, 8 independent and 7 Phoenix checks. All 26 pairs agreed. Each run matched the [previous platform ledger](M2_1_FIX_01_HANDOFF.md#reproduce-offline) on 52 normalized reports, scores and 122 ordered reads. The process matrix ran on macOS against loopback-only disposable PostgreSQL 18.6 in Docker (Linux amd64). The Linux historical regression did not exercise database recovery.

## Recovery results

The [independent matrix](../evaluation/M2_2_INDEPENDENT.md) planned, started, completed and passed 45/45 scripts with zero failed or blocked. The [seven groups](../evaluation/M2_2_INDEPENDENT.md#timelines) covered duplicates and ownership (5), admission (1), reads and checkpoints (9), publication (4), source changes (5), access and version (11), and incomplete evidence or isolation (10). The first rehearsal passed its original checks. Tightening generation checks on those saved observations exposed one old S4-before pointer (44/45). The candidate persists the verified copy in the successor thread before committing. The formal matrix ran again in full on a clean database.

- The 45 assignments included two parallel controls and one additional revision. They used 88 worker processes, 28 SIGKILL exits, 47 jobs and 48 revisions. There were 35 committed reports (28 complete and 7 limited) and 13 revisions with no publication. Independent SQL history, the final rows and the saved observations agreed. No report was replaced.
- There were 129 logical reads. Physical charges totalled 839, comprising 830 successes, 7 known failures and 2 unresolved reservations. The external simulator observed 389 business GETs and 449 identity GETs. One of the two unresolved attempts never reached the source. A further 10 view checks were metered separately. The 122 historical reads above use a different denominator.
- Outside the assigned matrix the lead let an old worker finish after a takeover immediately before commit. The old reply was `stale` and only the successor submitted. Three failed view checks followed by a successful copy preserved the result and its 21 charges. In a second run the deadline expired after verification and prevented insertion.
- Local evidence under ignored `artifacts/m22/54a26ee` includes the candidate wheel, installed replay environment, before and after external outputs, test IDs, historical Linux records, input and plan digests, per-trial SQL snapshots, client replies, simulator journals and Phoenix locators. The formal `results.json` SHA-256 is `264c3f6c267d1070367a8d4bd9b040f238d3b99dfd023a784721c0b7ff7a7754`. Historical macOS results remain under `artifacts/m1`. Keep these local files out of Git.

## Follow Child B through a crash

| Question | Implementation and observed control |
| --- | --- |
| Is this the same request? | [ledger.py::Ledger.admit](../../src/rp_analyzer_agent/recovery/ledger.py) scopes the key by actor and revision and freezes target, original attempt, cutoff, policy, snapshot and budget. Same-key changed target is a conflict. Explicit reanalysis links a new revision to the previous one. A committed result stays pinned when later rows arrive. |
| Who may proceed? | [ledger.py::claim and owned](../../src/rp_analyzer_agent/recovery/ledger.py) lock the revision in short transactions. An operator supplies the observed generation for takeover. A late old worker wrote native data in its own thread and could neither move the pointer nor spend or commit. No transaction spans a GET. |
| What survived? | [progress.py::Progress.put and resume](../../src/rp_analyzer_agent/recovery/progress.py) use the native saver synchronously. Only a fenced pointer selects a checkpoint. The worker verifies version, job, revision, generation, policy, snapshot and digest, then forks that checkpoint into a new generation without pending writes. With just admission it starts the same job. A missing pointer after a business read cannot silently restart it. |
| Which page can be reused? | [durable.py::DurableReader.get](../../src/rp_analyzer_agent/adapters/reportportal/durable.py) replays a verified, restricted result after current authorization. Completed page one can be ahead of the graph. An unresolved reservation stays charged and may require another authorized GET. The [adapter snapshot](../../src/rp_analyzer_agent/adapters/reportportal/__init__.py) restores pending children, digests, ownership and denials. A repeated log ID across owners still withdraws both searches. |
| What can the report say? | [investigation::build_graph and revalidate_report](../../src/rp_analyzer_agent/investigation/__init__.py) use the original graph and recheck the pending report. [verification.py::verified_binding and verified_log_read](../../src/rp_analyzer_agent/investigation/verification.py) check execution, order, scope, charges, coverage and citations. A complete inventory still supports the original failure when B2 times out. A missing log query alone leaves the C02 failure and later retry. The stricter amount search remains specific to that skill. |
| Was anything delivered twice? | [recovery::worker](../../src/rp_analyzer_agent/recovery/__init__.py) checks for a prior commit before proceeding. [Ledger.publish and view](../../src/rp_analyzer_agent/recovery/ledger.py) guard the final identity result, owner and charges, atomically insert the report and mark completion. A lost ACK leads to a fresh separately metered authorization and the same report ID. No new business query. |

Each of three logical actions accounts for one read. A physical attempt occupies capacity before sending. The database fixes the 120-second deadline at admission. A worker invocation also retains the adapter's 30-second ceiling. The complete uninterrupted case costs 9 business GETs and 10 membership checks including publication. After B1 the ledger shows 16/24. Resume authorization is 17, B2 authorization 18, B2 itself 19 and publication authorization 20. Four slots remain. With only 18 initial slots, the uninterrupted worker reserves its final check and stops at 17 with incomplete coverage. After a crash before commit the prior publication check cannot authorize a new worker. It checks twice more, for 21 total. Views cost one membership request apiece even with zero job balance.

Snapshot equality comes from a trusted synthetic origin hashing the entire business response map. Membership is excluded and always checked anew. Identity, transport and version provenance are supplied by the trusted local caller. The JSON-lines CLI is an internal worker interface. A cutoff and an unchanged count cannot prove equality. No proof at a real site was assumed. The comparison protects against accidental mismatch in a trusted local store. A malicious writer with control of both records and hashes, a malicious origin, or credential forgery is outside this demonstration.

## Run the demonstration

Use the tested checkout, CPython 3.12 and a local `postgres:18.6` image. The [bootstrap script](../../test/rp_analyzer_quality/evals/m22_postgres.sh) generates credentials inside a private scratch directory. Keep shell tracing off. A prebuilt local replay environment is also available in the ignored `artifacts/m22/54a26ee/replay` on the delivery host.

```sh
set -eu
umask 077
D=$(mktemp -d)
export UV_PROJECT_ENVIRONMENT="$D/replay"
uv sync --frozen --no-dev --no-editable --extra recovery --python 3.12
PY="$UV_PROJECT_ENVIRONMENT/bin/python"
q=test.rp_analyzer_quality.evals
r=rp_analyzer_agent.recovery
sh test/rp_analyzer_quality/evals/m22_postgres.sh "$D/db"
. "$D/db/pg.env"
"$PY" -IB -m "$r" setup
"$PY" -B -m "$q.m22_process" "$D/demo"
```

[The process harness](../../test/rp_analyzer_quality/evals/m22_process.py) starts `python -IB -m rp_analyzer_agent.recovery run` outside the checkout. Its parent owns the simulated GET origin and records each call before replying. JSON lines carry the current request, event barriers and individual authorized responses only. On the measured run the SQL and client observations were as follows, with opaque IDs abbreviated.

```text
job 010557a5…  killed 67192  exit -9  used 16  page 1  returned 20  total 21
resumed 67222  status committed
reports 1  used 20  same_deadline True  copies 2  report_id 4abeae75…  stop complete
```

For the separate matrix, use a fresh disposable database. If following the demo above, first stop its container as described under [rollback](#storage-rollback-and-limitations). Retain the absolute PY from the demonstration. The targeted test below checks a wrong effective schema before initializing the empty database. Run these commands sequentially. The integration tests intentionally pause this database and inject incompatible metadata. The recovery results remain available in the output directory after the container stops.

```sh
D=$(mktemp -d)
sh test/rp_analyzer_quality/evals/m22_postgres.sh "$D/db"
. "$D/db/pg.env"
i=test.rp_analyzer_quality.integration
"$PY" -B -m unittest -v "$i.m22_storage.Storage.test_wrong_schema_and_incompatible_migrations_are_not_repaired"
"$PY" -BS -m "$q.datasets.dev.m22.inputs" > "$D/data-m22.json"
"$PY" -BS -m "$q.datasets.dev.m22.inputs" --verify "$D/data-m22.json"
"$PY" -B -m "$q.m22" --directory "$D/eval-formal" --observe-local
"$PY" -B -m unittest -v "$i.m22_storage" "$i.m22_privacy"
```

## Storage, rollback and limitations

Five separately collected [storage](../../test/rp_analyzer_quality/integration/m22_storage.py) and [privacy](../../test/rp_analyzer_quality/integration/m22_privacy.py) tests passed. The [migration](../../src/rp_analyzer_agent/recovery/database.py) verifies the effective database, login, server, role restrictions and schema before writing. Native migrations run under a session advisory lock. Existing layout, owners, indexes, application version and migration history must match. A wrong search path, added column, future application version and extra native migration were rejected. Repeated setup retained results. In development an attempted multi-statement prepared migration failed. The corrected migration uses unprepared DDL inside a transaction. The partial disposable instance was retired and initialization repeated from empty. Unknown layouts require isolation.

The privacy scan checked 13 native checkpoints, 47 blob rows, 62 write rows, all relevant business records, local event and GET files and both replies. It found the structured assertion as a positive control and no injected raw assertion encoding, free text, attachment, identity details, credential or database password. The process receives access through the caller and libpq environment. No session, connection or client is serialized.

Use `"$PY" -IB -m "$r" drain` to stop new admissions. Use `pause` to stop in-flight progress at the next ownership check and disable takeover while retaining authorized views. In the exercise a worker paused after the inventory checkpoint, a new request was refused and the prior report remained identical. Returning to `drain` allowed explicit transfer on the compatible version. `enable` restored admission. The CLI and the tests call the same configuration function. The tests also exercised two successive crashes before the first graph save, including a paid identity check. Unknown versions stay isolated. The original non-persistent `investigate` remains available separately. No automatic reanalysis, deletion or rewriting of existing reports is required for rollback.

When finished with each disposable instance, stop only the container recorded by its own bootstrap. Keep the output files private.

```sh
docker stop "$(cat "$D/db/container")"
unset PGPASSWORD PGUSER PGHOST PGPORT PGDATABASE
unlink "$D/db/pg.env"
```

This is explicit takeover with a generation fence. There is no background lease recovery. An in-flight GET and SQL cannot be committed atomically. Identity outages and timeouts produce distinct withheld results. An impossible saved success lacking a completion time is rejected by the independent runner with a generic TypeError in the copied-record control. The diagnostic could be more specific. A log-only 403 can preserve independent authorized facts. Status codes were simulated. No live RP, BFF, model, shared database, protected evaluation or company service was contacted. [M21-R4 and M21-R5](TECHNICAL_DEBT.md) retain their triggers before BFF navigation and wider sampling. Site identity, snapshot semantics, restart under infrastructure faults, capacity and internal CI remain open. No merge, push, rollout or subsequent phase.

## Local Phoenix walkthrough

The [dataset](http://127.0.0.1:16006/datasets/RGF0YXNldDoy/examples) uses version `RGF0YXNldFZlcnNpb246Mg==`. Open [continuous and resumed side by side](http://127.0.0.1:16006/datasets/RGF0YXNldDoy/compare?experimentId=RXhwZXJpbWVudDoz&experimentId=RXhwZXJpbWVudDo0). Each experiment contains the same two public examples on the same wheel. Only the interruption differs between arms. Example `c46b06ae47fa` supplies the final row and `00de58c395c8` times out. Four submissions received four independent Python CODE grades of 1, with no missing results. These scores describe correct behavior under both complete and unavailable evidence.

1. Open [the first execution](http://127.0.0.1:16006/redirects/traces/c6ee258ac3e0aada158553eeb3909491). Follow admission and reservations to **Save result · logs · Child B · page 1**. It returned 20/21. The parent observed the worker exit by SIGKILL. No inference of absence, uniqueness or a cause is supported at this point.
2. Open [the successor](http://127.0.0.1:16006/redirects/traces/ab0f822ab6e7ddf534bace142345ec2c). Match the opaque job, revision and previous execution. After authorization the selected checkpoint has 7 physical slots left. The saved B1 result is reused. Only the business GET for page 2 remains. The single last row supports DONE versus QUEUED. See [verification and its CODE annotation](http://127.0.0.1:16006/redirects/spans/353db0e95b07aab3) (`U3BhbkFubm90YXRpb246Mg==`) and the commit. Phoenix links the final trace to the experiment run and lists both IDs in the output.
3. Compare [resumption with B2 timeout](http://127.0.0.1:16006/redirects/traces/3cbbb943bc6bba4f08ca35d483436709) against [continuous timeout](http://127.0.0.1:16006/redirects/traces/41f04eb6a3c14696a88368eb02f3c233). Both retain only the failure and stop at `timeout` with partial coverage. Missing B2 cannot prove that the assertion was absent. The separate S4 trials verify authorized retrieval.

Phoenix 23.0.0 · OpenTelemetry 1.46.1 · OpenInference conventions 0.1.48. The [projection](../../test/rp_analyzer_quality/evals/experiments/m22/trace.py) reused the M2.1 allowlist. These are recorded event windows. Marker timestamps came from the worker and the supervising process. Markers have zero duration. No gaps were filled with guessed timings. The [readback](../../test/rp_analyzer_quality/evals/experiments/m22/readback.py) checked 302 spans over six traces, parents, timestamps, outputs, exceptions, examples, scores and annotation against the saved projections. No raw messages, subjects, credentials, graph snapshots, withdrawn evidence or hidden labels were exported.

The same page-one restart with observation disabled, delivered and forced to a non-listening local port gave identical GET order, 9 business reads, 11 identity checks, 20 charges, one report, semantic digest `ec605e7a7ff0704b456ceec11a872252087f20f14fc8ffd0fd69c3c69e3adae3` and grade 1. Disabled export sent nothing. The fault lost 81 spans, none indexed. The [registrar](../../test/rp_analyzer_quality/evals/experiments/m22/comparison.py) consumes saved results and has no investigation step.

To verify the existing registration from this worktree, use the ignored records and the standard library. The local service and retained dataset must still exist.

```sh
q=test.rp_analyzer_quality.evals
D="$PWD/artifacts/m22/54a26ee"
PY="$D/replay/bin/python"
TESTED=54a26eec66a6750f4cc30222f4e127ed0dad0be8
"$PY" -BS -m "$q.experiments.m22" readback --candidate "$TESTED" \
  --inventory "$D/data-m22.json" --local "$D/eval-formal" \
  --off "$D/off" --failed "$D/failed" --receipts "$D/phoenix"
```

For a **new** registration only, use the fresh `D` and `PY` from the matrix while its temporary database is still running. Generate the two extra controls below. Use `publish` once in place of `readback` with the [optional telemetry interpreter](../../test/rp_analyzer_quality/evals/experiments/m13/requirements.txt) and an unused receipts directory. Omit database credentials from the export environment. Existing results can be inspected without publishing again.

```sh
"$PY" -B - "$D" <<'PY'
from pathlib import Path
import json, sys
from test.rp_analyzer_quality.evals.m22 import run_trial

for mode in ("off", "failed"):
    folder = Path(sys.argv[1]) / mode
    key = "S3-page1"
    result = run_trial(key, directory=folder, observer=mode)
    (folder / "results.json").write_text(json.dumps({key: result}))
PY
```

The independent supplemental controls can also be replayed against the delivered local records. They require no database. The last command uses only GET on the local Phoenix service.

```sh
D="$PWD/artifacts/m22/54a26ee"
PY="$D/replay/bin/python"
"$PY" -IB "$D/eval-extra.py"
"$PY" -IB "$D/eval-mutate.py" "$D/eval-formal" "$D/data-m22.json"
"$PY" -IB "$D/eval-phoenix.py" "$D" 54a26eec66a6750f4cc30222f4e127ed0dad0be8
```

## Regression commands

Use the [existing installation and platform isolation](M2_0_HANDOFF.md#reproduce-the-public-run) with cached wheels and a clean checkout of each SHA. Set `PY` to its absolute installed Python path. Use `KIT` for the absolute extracted M2.2 directory. Run the external commands individually on macOS for both SHAs. The last exits 1 only on baseline. Run the historical commands on both platforms for the tested SHA. `RUN` is the run ID returned by evaluation.

```sh
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
"$PY" -IB "$KIT/m20_s1_review.py"
"$PY" -IB "$KIT/m21_r4_public_checks.py"
"$PY" -IB "$KIT/m21_l2_review.py"
"$PY" -IB "$KIT/m22_recovery_public_checks.py"
q=test.rp_analyzer_quality.evals
"$PY" -B -m "$q.m1" prepare
"$PY" -B -m "$q.checks"
"$PY" -B -m "$q.m1" evaluate --split dev
"$PY" -B -m "$q.closure_core_checks" --ledger "artifacts/m1/$RUN"
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
```
