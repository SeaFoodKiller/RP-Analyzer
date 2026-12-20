# M2.2-FIX-01 · Recheck the evidence before continuing a job

**First-line handoff · 2026-12-13 · Ready for Architecture Review** · [Independent evaluation](../evaluation/M2_2_FIX_01_INDEPENDENT.md) · [Original handoff](M2_2_HANDOFF.md) · [Work order](M2_TASKS.md#m22-recover-and-publish-once)

Recovery now checks each finding against the authorized, recorded RP reads. The verified failure remains valid when Child B's assertion loses support. A different original UUID disqualifies every finding about that attempt. A Suite whose parent cannot be trusted blocks the entire binding. Time spent reserving a request counts against both clocks.

## Candidate and evidence

| Item | Value |
| --- | --- |
| Source | [SeaFoodKiller/RP-Analyzer](https://github.com/SeaFoodKiller/RP-Analyzer) · isolated local `m2/2.2-fix-01`. Remote `m2/2.2-recovery` matched [cd81aac4b6c08bb70239b072cd4e57e9206c4e2f](https://github.com/SeaFoodKiller/RP-Analyzer/commit/cd81aac4b6c08bb70239b072cd4e57e9206c4e2f) at preflight. That commit is the sole parent. The difference from the earlier tested `54a26ee` was four documents. |
| Tested | `7fd66c94fb72fde7c65a5ef0ed86366cb069d378`. The next commit contains only the two reports, work order and debt updates. Resolve it with `git log -1 --format=%H -- docs/phases/M2_2_FIX_01_HANDOFF.md`. |
| Runtime | macOS 26.6 arm64, Python 3.12.16, uv 0.13.10, LangGraph 1.3.3, checkpoint-postgres 3.3.0, Docker PostgreSQL 18.6 linux/amd64 on arm64. Linux 6.12.76-linuxkit arm64, same Python, uv and application wheel, libseccomp2 2.5.4-1+deb12u1, network disabled for historical regression. |
| Wheel SHA-256 | Baseline `3f27a5b85901608338bd8ccfd9f4b60ac5d4883ae8eab0481b95545afe885395`. Tested `02d3475568f67e4fce2702ca246a9013ff7dbd2bd1025f7aace6ff29a1e6bf2e`. The installed modules, wheel and checkout matched byte for byte for all 30 Python files. |
| Frozen material | `uv.lock` `c6c5b26ef64d6a148e33483d5014170100db13e092ca5d8e37fd9f588f4bf735`. The [original 45](../../test/rp_analyzer_quality/evals/datasets/dev/m22/inputs.py) retained `d68bd0caa88fb0bc7a039f7b01f7e02eb7cfc42c0728f0bd61e4e086ee4fea79`. [Additional inputs](../../test/rp_analyzer_quality/evals/datasets/dev/m22/fix01.py) produced `d9cc29390ce5763a25ab1aaf251a20957d9650f5df7219a734e2b9a310899682`. |
| Local evidence | Ignored `artifacts/m22-fix01/7fd66c9` in the delivery worktree. Separate baseline and candidate outputs, source journals, observations, replay commands, local registration receipts and diagnostic controls. No database credentials. |

The Implementation Agent owned R1, the RP source, investigation and adjacent tests. The delivery lead owned R2, R3, the native resume guard, integration, external checks, frozen matrix, cross-platform tests and compatibility probes. The Test Data Producer Agent derived the public pairs, clock sequences and injection definitions independently. The Independent Evaluation Agent fixed the plan before seeing candidate outcomes, admitted both rebuilt inventories, ran the additional assignments, checked contradictory reports and reconciled independent observations with SQL. The observation specialist checked the offline encoding. The lead registered the local Phoenix data once and read it back. The independent evaluator then checked the service using a separate GET client. No dependencies, schema changes or new services were added to the product.

## Before and after

Each run started at a clean revision with a separate non-editable installation and native LangGraph. All seven kit files passed SHA256SUMS. The unchanged external checker `m22_l2_checks.py` had SHA-256 `d8318556ce960a65ae20b5b2930da830673e359d38f8accefd908348f4e9da4e`. It and the four historical scripts remained outside the repository. The table counts methods for the new checker. Planned, started and completed counts were identical on each side. No errors, skips or blocked checks.

| Check | Count | Baseline pass / fail · exit | Candidate pass / fail · exit |
| --- | ---: | --- | --- |
| Reader subset | 6 | 3 / 3 · 1 | 6 / 0 · 0 |
| Full checker including reader | 12 | 6 / 6 · 1 | 12 / 0 · 0 |
| M2.0-S1 | 8 | 8 / 0 · 0 | 8 / 0 · 0 |
| Historical R4 pagination | 5 | 5 / 0 · 0 | 5 / 0 · 0 |
| M2.1 Core | 23 | 23 / 0 · 0 | 23 / 0 · 0 |
| M21-R4 and R5 follow-ups | 5 | 3 / 2 · same Core process | 3 / 2 · same Core process |
| REC-01 | 38 | 38 / 0 · 0 | 38 / 0 · 0 |

One parent method has three failing subcases. The baseline produced five failing assertions in the reader and eight in the full checker. Both fell to zero. REC-01 retained all four intact reports, 17 rejected stale copies and 17 recomputations. The older 22/38 result predates this baseline. Both deferred faults remain reproducible. An optional simulated BFF timeout consumes the final authorization budget, while a simulated 503 leaves the result intact. An unrelated retry can invalidate a directly bound original. See [the original triggers](TECHNICAL_DEBT.md#open-engineering-items).

### Child B from intake to publication

The public launch is 43. The original failure is 62 under Suite 51. A (75) has no logs. B (79) has 21. The first 20 cannot settle the assertion. Only log 910 on page two shows the expected DONE and observed QUEUED. The following steps explain both the intact case and the point at which support disappears.

| Question | Code and rule | Evidence |
| --- | --- | --- |
| May this GET leave the worker? | [adapters/reportportal/durable.py](../../src/rp_analyzer_agent/adapters/reportportal/durable.py)`::DurableReader._attempt` and [recovery/ledger.py](../../src/rp_analyzer_agent/recovery/ledger.py)`::Ledger.left`. R3 previously kept the timeout computed before a blocking reservation. Recheck the execution after paying, sample the database clock after locking and cap the original timeout by the remaining database and monotonic windows. | A 29s wait used to allow 30s. It now allows at most 1s. At 31s the baseline sent a GET. Both 30s and 31s now prevent it. A 0s wait and the last paid authorization still succeed. [Reservation tests](../../test/rp_analyzer_quality/evals/test_m22_fix01_reader.py). |
| Is Suite 51 a root? | [lineage.py](../../src/rp_analyzer_agent/adapters/reportportal/lineage.py)`::require_root` and `durable.py::retain_response`. R2 previously coerced an object, array or float to null before validation. Check the raw type before projection. Preserve absence. Only a checked explicit null earns the internal `rootVerified` marker. | Missing and null complete. Integer, object, array, float, boolean and empty string stop before child reads. The settled `invalid_binding` carries no response body. A fresh authorized reader reuses the failure with only one Suite delivery across workers. |
| Is this still the admitted attempt? | `lineage.py::resolve_items` and [reportportal/__init__.py](../../src/rp_analyzer_agent/adapters/reportportal/__init__.py)`::RPSource._restore_reads`. R1 previously accepted any nonempty UUID and trusted old role fields. Apply the same hierarchy and page checks to checksum-verified, projected records through `RecordedReads`. It has no transport fallback. | Substituting the peer UUID while keeping ID 62 previously retained both facts. [recovery/progress.py](../../src/rp_analyzer_agent/recovery/progress.py)`::Progress.resume` checks intermediate progress before forking it. A crossed original cannot trigger more business reads. At publication it cannot retain the old facts. Reordered references remain valid. |
| Does 910 belong to a verified owner at that time? | [logs.py](../../src/rp_analyzer_agent/adapters/reportportal/logs.py)`::read_pages / within_owner` and [investigation/verification.py](../../src/rp_analyzer_agent/investigation/verification.py)`::verified_binding / verified_log_read`. Compare the RP item, owner, coverage, assertion and page to the recorded source. R1 previously checked the cutoff without the owner's interval. | B is a nested step with `hasStats=false`. A changed flag or 14:05:05 UTC previously kept the mismatch. Both now withdraw it. A separate one-row page isolates 14:05:44 from sort order. The endpoints 14:05:09 and 14:05:43 are inclusive. [Binding tests](../../test/rp_analyzer_quality/evals/test_m22_fix01_binding.py). |
| What remains publishable? | [investigation/__init__.py](../../src/rp_analyzer_agent/investigation/__init__.py)`::revalidate_report / withdraw_unverified_queries` removes affected citations and evidence and recomputes decisions, limitations, advice and stop. `Ledger.publish` fences the writer and checks the final identity and logical charges before the unique insert. | Once inventory succeeded, failure 62 has its own support. Losing only B leaves `attempt_failed`, and the distinct sibling control keeps A's 7441. A scoped simulated log 403 cannot authorize B's pages or erase the verified inventory. A contradictory listing and detail on the very first read never establish inventory and still stop before logs, as required by [the prior reader contract](../../test/rp_analyzer_quality/evals/test_m21_rp.py). |

The inventory count records what was originally read. A withdrawn child loses its citation while an unsupported search loses its coverage. Resume authorization is distinct from the publication check. RP-specific corroboration is limited to the RP authority. The offline M1 contract is unchanged.

An expired owner that still holds its generation can settle a known unsent reservation as `not_sent`. Its charge remains and it supplies no cached reply. A superseded worker cannot settle anything. A crash before dispatch and a crash after dispatch can both leave `unknown`. Only the process-external journal distinguishes the sends in these tests. A returned transport timeout is a separate settled failure. Independent viewing retains its own authorization budget.

## Recovery and regression results

Each row is a separate measurement. The independent assignments were frozen before candidate results. Delivery probes are supplementary. The independent auditor checked the results against the public records, actual sends, SQL write history and what the caller received. Individual commands exited 0 unless a negative control explicitly expected a refusal.

| Scope | Planned | Started | Completed | Passed | Failed | Skipped | Blocked |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original S1–S7, macOS | 45 | 45 | 45 | 45 | 0 | 0 | 0 |
| Original storage and privacy methods | 5 | 5 | 5 | 5 | 0 | 0 | 0 |
| Added native worker trials | 32 | 32 | 32 | 32 | 0 | 0 | 0 |
| Added direct reads and clocks | 24 | 24 | 24 | 24 | 0 | 0 | 0 |
| Additional delivery compatibility probes | 5 | 5 | 5 | 5 | 0 | 0 | 0 |
| Historical tests per platform | 403 | 403 | 403 | 403 | 0 | 0 | 0 |
| Added tests per platform | 31 | 31 | 31 | 31 | 0 | 0 | 0 |
| Public dev trials per platform | 52 | 52 | 52 | 52 | 0 | 0 | 0 |
| Historical mutations rejected per platform | 266 | 266 | 266 | 266 | 0 | 0 | 0 |

**Original 45.** 88 processes, 28 SIGKILLs, 47 jobs and 48 revisions. The 35 single inserts comprised 28 complete and seven limited reports. Thirteen revisions had no insert. The 129 logical reads led to 389 business and 449 investigation membership sends. Of 839 occupied slots, 838 reached the simulator. Both S3-reserved and S3-unknown retained an unresolved charge. Only the latter dispatched the first launch request. There were ten separately authorized views. The original index is `954ea3b34f80f560ca4da53826f1b560a087efda21f26778389a14ec758adb1c`. S3-lost_ref still rejected a damaged digest without publication.

**New worker trials.** The [supervisor](../../test/rp_analyzer_quality/integration/m22_fix01.py) ran 11 semantic restarts, eight uninterrupted Suite controls, eight Suite replays, three old-version cases and two dispatch fences. 55 processes, 23 SIGKILLs, 32 jobs and revisions, 61 logical reads, 178 business and 235 membership sends, 415 occupied and one additional view. Two reserved slots never reached the source. The database-expired owner recorded `not_sent`. The superseded process left `unknown`. There were 27 unique inserts including one prior-version insert, five without a commit. The [grader](../../test/rp_analyzer_quality/evals/m22/fix01_grades.py) used the public source and [independent accounting](../../test/rp_analyzer_quality/evals/m22/fix01_audit.py). Ten altered observations were rejected separately. The new index including 16 ordinary reads and eight clock controls is `6f211907100a2e1c5f9f45eb53b2173f576a12a5e46f891a6f5c0e96716b902b`.

The native mutation tests preserved a readable checkpoint and recomputed the storage digest. In `uuid_mid` the replacement worker stopped after membership with no insert. In `uuid` it published an empty `invalid_binding` report. In `stats_mid` it read only A's logs after recovery. The early and late events produced `evidence_gap` with `invalid_time`. No pending report required a new business GET. These cases distinguish semantic rejection from the original damaged-digest control. [Independent findings and development diagnostics](../evaluation/M2_2_FIX_01_INDEPENDENT.md) include the early grader corrections and the boundaries of those measurements.

**Additional delivery checks.** A separate five-case probe used ten workers and five kills. An old object and a legitimate old null both projected to null and could not be released after authorized view. Both existing reports and all 19 investigation charges per job remained intact. A current explicit null retained its marker and returned the committed report. Old in-flight progress after inventory lacked the new binding indication and stopped after one fresh authorization. A current pre-commit interruption after a scoped B denial resumed with only the failure and no new business GET. These probes are outside both independent inventories.

**Regression.** The six groups retained all 403 original test IDs. The 31 additions comprise ten binding, six reader, eight producer and seven grading tests. Both platforms collected the same 434 IDs, SHA-256 `836b5cd41d0e6874b67649218b4bb763348d988a344a43667f5c670e520b8078`. The public dev runs were macOS `3cb7297fb3e8453c862e28b0124b0864` and Linux `836700bd9153441cab5c6749872ff880`. Each matched the corresponding M2.2 run on all 52 semantic results, 26/26 replay pairs, all 122 ordered reads, metrics and rubric inputs. No new platform trials were counted for repeat ID collection. Linux coverage was offline regression only. The kit, live disposable storage and local observability checks ran on the macOS host.

## Phoenix walkthrough

**Local observation passed.** The first registration attempt was blocked by approval review before the process ran. The Owner explicitly authorized this candidate's local registration and readback. One registration and a separate GET-only readback exited 0 with identical receipts. The earlier offline check records the status before that authorization. Earlier M2.2 experiments were preserved.

1. Open the [two examples](http://127.0.0.1:16006/datasets/RGF0YXNldDoz/examples), version `RGF0YXNldFZlcnNpb246Mw==`, then [compare continuous and resumed](http://127.0.0.1:16006/datasets/RGF0YXNldDoz/compare?experimentId=RXhwZXJpbWVudDo1&experimentId=RXhwZXJpbWVudDo2). Both experiments use `7fd66c94` and the same two inputs. All four planned runs started and completed. All four CODE evaluations scored 1. No runs failed, were skipped, were blocked or went missing.
2. For `c46b06ae47fa` follow the [first worker](http://127.0.0.1:16006/redirects/traces/2b8241b19e5603cf5bac9a667b0a60fb) to the save of B1, 20/21, then the kill. In the [successor](http://127.0.0.1:16006/redirects/traces/546d60bcd2b2b3775d10551377a9b6b4) check fresh authorization, seven slots left, seven earlier cached reads revalidated and the saved B1 at sequence 16 reused. Only B2 is sent to the business source. Follow the [verification span and CODE annotation](http://127.0.0.1:16006/redirects/spans/0eeb19814b9eb6cd) (`U3BhbkFubm90YXRpb246Mw==`) through the single insert.
3. Compare [continuous B2 timeout](http://127.0.0.1:16006/redirects/traces/02b4363ac691058a00b873b47c84d027) and [resumed B2 timeout](http://127.0.0.1:16006/redirects/traces/2f17dd20911d0e65794a3596d75c68b1) for `00de58c395c8`. A score of 1 here means the investigator correctly reported uncertainty.

All three observation modes completed as expected. Normal export had six traces and 316 spans, comprising 310 event markers plus six roots. Rechecking seven cached responses on each of two resumptions explains the increase of 14 from the earlier 302 spans. Off emitted zero. The intentional exporter timeout lost 88 spans across two windows, outside the six normal traces. Both additional S3-page1 controls kept the same ordered 20 requests, grade, digest, charges and single insert as normal observation. No observation result determined publication.

| Pair from the original 45 | Business sends per run | Membership sends, continuous / resumed | Occupied, continuous / resumed | Report |
| --- | ---: | --- | --- | --- |
| Complete | 9 | 10 / 11 | 19 / 20 | Both retain the failure and status mismatch. |
| B2 timeout | 9 | 10 / 11 | 19 / 20 | Both retain only the failure. An incomplete search cannot establish absence. |

Each execution pair had identical semantic digests and exactly one committed report per job. The extra authorization accounts for the difference. Recorded event markers describe observed boundaries. The external source journal and SQL provide the accounting evidence. [Trace projection](../../test/rp_analyzer_quality/evals/experiments/m22/trace.py) and [readback](../../test/rp_analyzer_quality/evals/experiments/m22/readback.py) use the original protocol.

## Reproduce the checks

Set `BASE_ROOT` and `TESTED_ROOT` to clean checkouts of the two SHAs below. Keep the same shell to retain the absolute paths. Set `KIT` to the extracted directory containing SHA256SUMS. Use the approved package source and the cached [public development wheels](M2_0_HANDOFF.md#reproduce-the-public-run). Leave shell tracing off. Use the commands below from a shell where `uv` and Docker are already available. The kit stays outside both roots.

```sh
set -eu
umask 077
D=$(mktemp -d)
TESTED=7fd66c94fb72fde7c65a5ef0ed86366cb069d378
BASE=cd81aac4b6c08bb70239b072cd4e57e9206c4e2f
q=test.rp_analyzer_quality.evals
i=test.rp_analyzer_quality.integration
check_wheel() {
    dest="$D/$1"
    test "$(git rev-parse HEAD)" = "$2"
    test -z "$(git status --porcelain)"
    (cd "$KIT" && shasum -a 256 -c SHA256SUMS)
    mkdir "$dest"
    export UV_PROJECT_ENVIRONMENT="$dest/replay"
    uv sync --frozen --no-dev --no-editable --extra recovery --python 3.12
    py="$UV_PROJECT_ENVIRONMENT/bin/python"
    uv build --wheel --out-dir "$dest/dist"
    uv pip install --python "$py" --offline --no-deps --reinstall "$dest"/dist/*.whl
    uv pip check --python "$py"
    "$py" -IB - "$dest"/dist/*.whl <<'PY'
from importlib.metadata import version
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
import sys, rp_analyzer_agent
wheel = Path(sys.argv[1])
root = Path(rp_analyzer_agent.__file__).resolve().parents[1]
assert root.is_relative_to(Path(sys.prefix))
with ZipFile(wheel) as archive:
    files = {n for n in archive.namelist() if n.endswith(".py")}
    assert files == {str(p.relative_to("src")) for p in Path("src").rglob("*.py")}
    assert all((root/n).read_bytes() == (Path("src")/n).read_bytes() == archive.read(n) for n in files)
print(version("langgraph"), version("langgraph-checkpoint-postgres"), sha256(wheel.read_bytes()).hexdigest())
PY
    check_one reader "$KIT/m22_l2_checks.py" --reader-only
    check_one full "$KIT/m22_l2_checks.py"
    for x in m20_s1_review m21_r4_public_checks m21_l2_review m22_recovery_public_checks
    do
        check_one "$x" "$KIT/regression/$x.py"
    done
    cat "$dest/status"
}
check_one() {
    label=$1
    shift
    rc=0
    "$py" -IB "$@" >"$dest/$label.out" 2>"$dest/$label.err" || rc=$?
    printf '%s %s\n' "$label" "$rc" >>"$dest/status"
}
cd "$BASE_ROOT"
check_wheel baseline "$BASE"
OLD="$D/baseline/replay/bin/python"
cd "$TESTED_ROOT"
check_wheel candidate "$TESTED"
PY="$D/candidate/replay/bin/python"
```

Compare the six exits and the follow-up lines with the table before continuing. A development install reused a cached build despite the changed source. The module comparison caught the mismatch before scoring. The clean baseline already matched. The explicit wheel reinstall above makes both reruns independent of that cache.

Use two new private directories with the local PostgreSQL image already present. The first test checks the effective schema while the database is empty. Its repeat in the storage suite counts once. Preserve the database until the corresponding SQL checks finish.

```sh
start_checks_db() {
    sh test/rp_analyzer_quality/evals/m22_postgres.sh "$D/$1"
    . "$D/$1/pg.env"
    "$PY" -B -m unittest -v "$i.m22_storage.Storage.test_wrong_schema_and_incompatible_migrations_are_not_repaired"
}
start_checks_db db
"$PY" -BS -m "$q.datasets.dev.m22.inputs" > "$D/data-m22.json"
"$PY" -BS -m "$q.datasets.dev.m22.inputs" --verify "$D/data-m22.json"
"$PY" -BS -m "$q.datasets.dev.m22.fix01" > "$D/data-m22-fix01.json"
"$PY" -BS -m "$q.datasets.dev.m22.fix01" --verify "$D/data-m22-fix01.json"
"$PY" -B -m "$q.m22" --directory "$D/eval-formal" --observe-local
"$PY" -B -m unittest -v "$i.m22_storage" "$i.m22_privacy"
"$PY" -B - "$D" <<'PY'
from pathlib import Path
import json, sys
from test.rp_analyzer_quality.evals.m22 import run_trial
for mode in ("off", "failed"):
    folder = Path(sys.argv[1]) / mode
    result = run_trial("S3-page1", directory=folder, observer=mode)
    assert result["status"] == "PASS"
    (folder / "results.json").write_text(json.dumps({"S3-page1": result}))
PY
start_checks_db fixdb
"$PY" -B -m "$i.m22_fix01" --directory "$D/eval-fix" --baseline-python "$OLD"
"$PY" -B -m unittest -v "$q.test_m22_fix01_inputs" "$q.test_m22_fix01_binding" \
    "$q.test_m22_fix01_reader" "$q.test_m22_fix01_grades"
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
```

The independent runner launches installed workers outside the checkout. The public source, event barriers, injected checkpoint changes and SQL observers live in the quality package. For the five additional delivery checks on this host, create a third empty database with `start_checks_db control`, then run `"$PY" -IB "$RECEIPTS/compat.py" "$D"` using the same baseline directory. Set `RECEIPTS` to the absolute local evidence directory listed above.

For historical checks use a clean tested checkout and the isolated platform-specific public development interpreter as `DEV_PY`. Run from the root on both systems. Set `RUN` from the printed run ID. The last command validates the stored dev run. The 31 explicit test methods above are a subset of the 434. On this host, compare the retained `previous.ids` and `suite.ids` and run `"$PY" -IB "$RECEIPTS/recount-fix.py" "$RECEIPTS/eval-fix"` to regrade the saved worker records and repeat the ten negative controls.

```sh
"$DEV_PY" -B -m "$q.m1" prepare
"$DEV_PY" -B -m "$q.checks"
"$DEV_PY" -B -m "$q.m1" evaluate --split dev
"$DEV_PY" -B -m "$q.closure_core_checks" --ledger "artifacts/m1/$RUN"
```

### Local observation replay

Use the saved receipts for a read-only check. On the delivery host, run the independent client with `"$PY" -IB "$RECEIPTS/fix-phoenix.py" "$RECEIPTS" "$RECEIPTS/phoenix"`. No database is required. A new registration is optional and only for a new run with a fresh receipts directory. In that case use the existing [telemetry environment](../../test/rp_analyzer_quality/evals/experiments/m13/requirements.txt), select `publish` once with `ROOT="$D"` and use `readback` thereafter.

```sh
unset PGHOST PGPORT PGDATABASE PGUSER PGPASSWORD
ROOT="$RECEIPTS"
"$PY" -BS -m "$q.experiments.m22" readback --candidate "$TESTED" \
    --inventory "$ROOT/data-m22.json" --local "$ROOT/eval-formal" \
    --off "$ROOT/off" --failed "$ROOT/failed" --receipts "$ROOT/phoenix"
```

## Compatibility and rollback

- `Ledger.check_suite_projection` isolates ambiguous old Suite nulls before transferring ownership or releasing an already committed result. A historical projected null could mean an actual null or discarded data. The old record cannot prove which. A committed record with an absent parent and intact binding remains viewable after fresh authorization. Original reports, read charges and history stay in place.
- A prior in-flight reader snapshot without the new `bound` distinction cannot establish what to replay. Isolate it as incompatible. A save before any read still permits the normal retry path. Avoid mixing worker versions against the same active records. Older workers do not implement these checks or distinguish `not_sent`. No silent migration, reset or replacement of a historical result.
- To stop new admissions run `"$PY" -IB -m rp_analyzer_agent.recovery drain` on the compatible test instance. Use `pause` to fence further progress, retain history and use the separate non-persistent investigation path if needed. Keep affected revisions isolated. Restore only a compatible worker before explicit takeover and `enable`. The existing [storage checks](../../test/rp_analyzer_quality/integration/m22_storage.py) exercise drain, pause and transfer. Rolling back application code alone cannot restore discarded parent types.
- Only the new labeled disposable containers are cleanup targets. After review of the observations, run the following in this run's private directory context. Keep the local evidence and the old experiments.

```sh
for name in db fixdb control
do
    test -f "$D/$name/pg.env" || continue
    id=$(cat "$D/$name/container")
    test "$(docker inspect --format '{{index .Config.Labels "rp-analyzer"}}' "$id")" = m22-ephemeral
    test "$(docker inspect --format '{{.Config.Image}}' "$id")" = postgres:18.6
    docker stop "$id" >/dev/null
    unlink "$D/$name/pg.env"
done
unset PGHOST PGPORT PGDATABASE PGUSER PGPASSWORD
```

These runs use pinned public inputs and simulated GETs. They do not establish atomic snapshots on a live service, production concurrency guarantees, protection against a coordinated rewrite of all trusted records or network behavior after dispatch. A final owner and clock check cannot make an external network send atomic with a database transaction. There were no live RP, BFF, shared database or model calls. M21-R4, M21-R5, observability enhancements and later stages remain outside this change. Architecture Review and the Owner decision are pending.
