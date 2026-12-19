# M2 closeout · Investigation Core & Evaluation Readiness

**First-line candidate · 2026-12-19 · Joint Architecture Review requested**

The investigation can preserve a scoped refusal through a sibling conflict and restart. The grading path checks who actually reserved a request, when an item was captured and which execution produced a teaching receipt. The local regression and evaluation jobs run independently. [Independent evaluation](../evaluation/M2_CLOSEOUT_INDEPENDENT.md) and the [carryover register](TECHNICAL_DEBT.md#m2-carryover) delimit the decision. Both GitLab Runner executions remain **BLOCKED**. Integrated read-only pilot and deployment remain **DEFERRED**. The Owner has made no acceptance decision on this submission.

## What was tested

| Identity | Frozen value or evidence |
|---|---|
| Repository and branch | SeaFoodKiller/RP-Analyzer · local `m2/closeout`. The available tracking ref for FIX-03 matched the start. No remote operations. |
| Starting point | `f13ed823e9f5a4c734b3fb8e9b3c8f739f59fdd0`. Seven documents since `98467f67b4e2d86495fb7759714f409774a2f43f`. |
| Scope | `d6a291c6b33afc38475688f4604aff7fc852f94f` contains the previously applied scope patch and [draft ADR-010](../adr/010-analyzer-service-boundary.md). Confirmed ancestry and reverse applicability before resuming. Both kit manifests verified. |
| Tested T | `505c1ae33198110a7dd2519090b820982a57341b`. Use this revision for every code, CI, data and grade check. H changes documentation only. The delivery message records H and the T-to-H check. |
| Local evidence | In the handoff checkout, `E=artifacts/m2-closeout/505c1ae`. Paths below are relative to E unless linked. See `SHA256SUMS`, `identity.json`, `run/compare/plan.json`, `run/{before,candidate/native}/application.json`, `Anotes/T-config.json`. A detached checkout is retained under `~/.codex/worktrees/m2-closeout-tested/rp-analyzer-agent`. |
| Executions | Head integrated recovery and receipt changes from separate implementation copies. CI-A and CI-B owners worked in separate clones. Producer E rebuilt inputs only. Independent evaluator F froze the conditions, independently admitted the sources, wrote the separate native audit and challenged the implementation and grader. See `Enotes/PRODUCER.md` and `Fnotes/plan.txt`. |
| Installed identity | Python 3.12.16, uv 0.13.10, LangGraph 1.3.3, checkpoint-postgres 3.3.0, psycopg 3.3.10. T wheel SHA-256 `3a371ccb1ca573190f7878c92a0dbc8b4d73291f2d17f2868e78a141d216ea79`, lock `c6c5b26ef64d6a148e33483d5014170100db13e092ca5d8e37fd9f588f4bf735`. Actual platform and dependency versions are in the two A summaries. |
| FIX-04 pair | FIX-03 wheel `96ef44e745917c15bea2bb12b008f300b438ebc1453b93c8215750af86306b5b`. Same T driver `ef90dabf97a93f1689e1d4a59527e9e74cb8cbed826b1a68cb21b64324d20040` and independent T audit on both sides. The earlier pilot used a different driver and is excluded from this comparison. |
| Frozen assignment | Four public sibling sources and 14 assignments. SHA-256 `4cbc36cfbe565095bce9509331f86772b5e89836829d415c121a53450840113f`. Same original attempt, actor, membership checks and cutoff at 2026-01-02 14:05:46 UTC. Three actions, three reads, 24 HTTP slots and 120 seconds per job. |
| Version experiment | `b993983a97413c9b52465d533f34c27d3f26d130` wheel `02d3475568f67e4fce2702ca246a9013ff7dbd2bd1025f7aace6ff29a1e6bf2e` versus T. Shared driver `966dd07ebc135208120df74e08f7bf90d4f0865b03e86ff6f700b520bae5300b`, grader `64cc8efd7da740a722c076a3b045141b9da0ea25cc382c043e6a6d21490f08ea`, input `d449fb21de661db357110e1b75db7f54af3a72649f888a88a22d2ff459e3a215`. |

## Five decisions and their nearest controls

Read paths under [the application](../../src/rp_analyzer_agent/) and [the quality package](../../test/rp_analyzer_quality/evals/). Each row names what would falsify the decision. See `base/exits.tsv`, `after-probes/exits.tsv` and the corresponding named logs for the unmodified external checks.

| ID and expected decision | Actual change and contrasting result | Status and evidence |
|---|---|---|
| R1 · Does a collision erase a refusal? | A=75 page 1 reserves 910. Page 2 returns 403. B=79 returns 910 last. The baseline lost the permission stop in all three paths. [verification.py::reviewed_read_limits](../../src/rp_analyzer_agent/investigation/verification.py) retains denied, invalid and conflict after withdrawal. Only attempt_failed remains, the terminal reason is denied and the next step asks for permission. A distinct ID preserves the valid B mismatch and the denial. | PASS · ordinary graph, resume after A and pre-commit restart. [LogOwnership](../../test/rp_analyzer_quality/evals/test_m22_fix04_recovery.py), `run/candidate/native/denied_*`. |
| R2 · Can a tied timestamp free an observed ID? | The original rejected A query reserved 910 before the timestamp check. Dropping only that reservation with a recomputed checkpoint hash previously published B's mismatch. [RPSource::_restore_reads](../../src/rp_analyzer_agent/adapters/reportportal/__init__.py) replays only permitted recorded pages and reconciles the exact owner set. An intact shared ID yields conflict. A distinct one preserves B. An altered set or a stale digest is incompatible, with no insert. | PASS · `run/{before,candidate/native}/tied_*`, [FailedQueryOwnership](../../test/rp_analyzer_quality/evals/test_m22_fix04_independent.py) and `Fnotes/candidate/legacy.log`. |
| R3 · Was the sender entitled to the reservation? | [fix02_audit.py::dispatch_checks](../../test/rp_analyzer_quality/evals/m22/fix02_audit.py) joins SQL ownership to worker PID, generation, wire, reply and barrier. All five previously accepted contradictions now fail. Identity must settle before reservation, the SQL window must cover it, the expired caller must match, settlement cannot predate reservation and an unclaimed generation cannot reserve. Legitimate short sends, expiry, takeover, cross-worker file reversal and a late not_sent remain valid. | PASS · `dispatch_checks.log`, `dispatch_receipts.log`, `run/challenge-bound.log` and F receipt controls. SQL clocks bound the SQL sample. Elapsed time and actual send stay on the worker clock. |
| R4 · Could the retained item already have ended? | [fix03_audit.py::verify_evidence](../../test/rp_analyzer_quality/evals/m22/fix03_audit.py) now compares each retained parent and child capture to its source end. Equality and a matching offset pass. One microsecond early used to pass and now fails even after updating the caller copy and checksum. The latest uncited returned log still bounds a complete query or prefix. Removed evidence stays out. | PASS · `item_time.log`, `item_receipts.log`, [ReceiptControls](../../test/rp_analyzer_quality/evals/test_m22_fix04_receipts.py) and F's retained and withdrawn controls. |
| R5 · Does a denied result belong to this exact teaching task? | [annotations.py::teach](../../test/rp_analyzer_quality/evals/experiments/m2eval/annotations.py) calls [verified_teaching](../../test/rp_analyzer_quality/evals/m22/fix03_regrade.py) before opening a review or writing. It checks teaching/H7X4, the lesson digest, candidate installation and wheel, plan, driver, reader, assignment, observations and fresh grade. A passing C03 denial previously passed this gate. Now only H7X4 reaches the mocked receiver. | PASS · `run/direct.log`, `Fnotes/candidate/teaching.log`. Synthetic consent only. No teaching upload or private review read. |

**External scripts.** Before T the five negative probes returned 1 and the domain and teaching controls returned 0. On T, R1–R4, the domain check, the negative teaching check and both archived receipt modes return 0. The unchanged positive `teach.py --control` returns 1 with `missing teaching assignment` and leaves both aggregate modes at 1. That fixture has no run folder, assigned slot, installed candidate record or complete plan. The negative probe also stops at the missing assignment, so it alone proves no substitution check. The [separate positive and negative test](../../test/rp_analyzer_quality/evals/test_m22_fix04_receipts.py) and independent full-plan mock use the actual candidate protocol. The old positive fixture is **BLOCKED** under this contract. All original outputs and exit codes are retained.

**Compatibility limit.** Previously issued reader snapshots with a log denial have no consistency value for withdrawn ID reservations. Four such legacy variants fail closed after one renewed identity check. No denied page or sibling is read. Four legacy tied-time variants remain replayable. Newly issued denied snapshots retain a scoped digest. It detects a changed ownership summary without reopening denied pages. It does not establish integrity against a writer able to replace every copy and recompute every digest. Quarantine incompatible work for explicit reanalysis under a new authorized revision. Never reset the old balance or silently regenerate the job.

## Evidence matrix

| Check | Expected | Actual and environment | Status | Evidence |
|---|---|---|---|---|
| Producer | Cold rebuild and detect missing inputs | Two byte-identical builds of FIX-02/03/04 and H7X4, 19 tests, 23 malformed or missing inputs rejected. A deliberately incomplete response is still a complete fixture. | PASS | `Enotes/`, `Fnotes/candidate/admission` |
| CI configuration | One MR job plus explicit independent quality selection | Parsed YAML, checked local include, triggers, shell syntax, version and successful artifact allowlist with seven-day expiry. | PASS | `Anotes/T-config.json` |
| A · macOS arm64 | Locked build, 539 retained, 6 groups, 14 native | 553/553. 14/14 native, migration check and one duplicate/interruption scenario. | PASS | `run/candidate/`, `run/a.log` |
| A · Linux aarch64 | Same identities and own isolated database | 553/553. 14/14 native plus the same migration and duplicate controls. Guest loopback only. Identical application wheel. | PASS | `linuxA/linux/`, `linuxA/runtime-image` |
| A · Failure handling | No false green or orphaned store | Missing group and bad assertion returned 1. Two early TERM controls returned 143. Daemon-loss simulation failed cleanup visibly. | PASS | `Anotes/T-controls.json`, `Anotes/preflight.json`, `cleanup.log` |
| Original matrix | 45 assigned scenarios, preserve previous denominator | 45/45 across 48 revisions with 35 inserts. Five additional storage/privacy tests. | PASS | `run/db.log`, `run/check-db.log`, `run/eval-formal/` |
| FIX-01 | 32 native, separate direct and compatibility controls | 32/32 native, 24 direct, ten altered receipts rejected and five old/new snapshot controls. | PASS | `run/{fixdb,check-fixdb,check-compatdb}.log` |
| FIX-02 | 21 native, six reused in ten pairs | 21/21 including three dispatch outcomes. 40 workers, 20 kills, 18 inserts. 36 direct and five scripted windows separately checked. | PASS | `run/{native,check-native,direct}.log`, `run/numbers.json` |
| FIX-03 | 12 fresh trials, then archive check | 12/12 fresh and 12/12 replay. | PASS | `run/{devdb,devdb-verify}.log`, `run/after/` |
| Adjacent controls | 72 sibling and 8 retry variants | 72/72 and 8/8. FIX-04 separately adds 32 direct restart conditions and 50 native receipt challenges. | PASS | `run/adjacent.log`, `Fnotes/candidate/` |
| FIX-04 same protocol | 14 assignments, no illicit publication | 10/14 on f13ed82 and 14/14 on T. Each ran 24 processes with ten forced terminations. Logical charges 41 → 40, business reads 130 → 128, identity 157 → 154, inserts 13 → 12. The refused semantic edit accounts for the reduction. | PASS | `run/matched.log`, `run/candidate/native.log`, `Fnotes/candidate/deltas.jsonl` |
| M1 public regression | Preserve 26 pairs and 122 ordered reads on each OS | 52/52 reports identical by business content and grade on each OS. 266/266 mutations rejected on each. | PASS | `run/m1-compare.log`, `run/mac/run.json`, `run/linux-result/` |
| Historical integrity | Original verification plus separate rescoring | Two archives with 35 assignments each. Each retained four failures and had no changed scores. | PASS | `run/rescore-{early,bound}/`, `Fnotes/candidate/scores.jsonl` |
| B · Offline | 108 file pin and ten aligned pairs | Four offline and sixteen native tasks. Identical summaries in macOS and networkless Linux. Four improvements, six unchanged. | PASS | `b/{prepare,linux}.json`, `Fnotes/candidate/seal.json` |
| B · Failure handling | Disabled, unavailable, corrupt and ambiguous outcomes must preserve grading and prevent repeat writes | 8/8 checks on each OS, simulated refusal with one connection attempt over two export attempts, 4 independent acknowledgment cases with zero retry writes. | PASS | `b/{checks,linux-checks,unreachable}.log`, `Fnotes/candidate/faults-extra.log` |
| B · Local Phoenix | New synthetic experiments only, verify scores and trace linkage | 20/20 tasks, 220 CODE results, 20 annotations, 36 investigation and 20 audit traces, 2,479 spans, zero missing. Publish and separate readback summaries identical. | PASS | `b/{publish,readback,private-links}.json`, `b/ledger/` |
| A · GitLab | Isolated MR on T, approved dependencies and disposable DB | No authorized target Runner, remote lint, installation or pipeline ID available. Reproduce with `sh ci/regression.sh all` in the approved MR job. | BLOCKED | [M2-CO-05](TECHNICAL_DEBT.md#m2-carryover) |
| B · GitLab | Independently selected quality Runner | No authorized web pipeline, approved mount or Runner-local collector. Select `M2_PHOENIX=1` on T, start `phoenix-evaluation` manually with the admitted batch and verify artifacts. | BLOCKED | [Quality job](../../.gitlab/ci/phoenix.yml) |
| Boundaries | No real model traffic, business writes or private study access | Zero Gemini or other model calls. No RP, BFF, shared DB, private labels, proxy or judge ledgers used. Judge off. | PASS | Local public input and job manifests |

The six group sizes are unit 78, contract 55, system 17, producer 11, grader 58 and runner 334. For each group on both OSes, collected = executed = passed. Failures, errors, skips, removals and renames are all zero. The 14 runner additions cover input checks (5), reader behavior (4), independent recovery (3) and receipt controls (2). See `methods-delta.json` for every method. The platform repeats, native arms and regraded copies overlap. They do not form a larger independent sample.

## Comparisons a reviewer can reproduce

**Recovery.** Three cases changed for A's 403 plus B's collision. Without interruption, after A review and just before publication, the incorrect conflict-only disposition becomes a denial with conflict retained. The fourth change is the tied-time case with a valid outer digest and a missing ID. A previously published sibling assertion becomes an explicit refusal. The other ten cases agree, including the stale outer digest. [fix04_audit.py::audit](../../test/rp_analyzer_quality/evals/m22/fix04_audit.py) joins actual slots and SQL to the admitted schedule. It checks every worker, renewed identity, final budget and published fact or withheld report.

**Grader.** F first used the original verifier on the public 90d614e observations and the matching FIX-03 verifier for 98467f6. T rescored copies into separate directories. [verified_arm](../../test/rp_analyzer_quality/evals/m22/fix03_regrade.py) retains the three original digest pins and separately pins the exact later bound receipts, preserving execution bindings for the latter. Unknown archives fail. Each archive retains baseline 6/10, contemporary candidate 10/10 and 15/15 other native grades. There is no per-case score delta. The contradictions in R3 and R4 are injected into copies, never into the original 35. In the fresh application experiment both arms use the **same** T grader. Four different results there reflect different application observations.

### Phoenix walkthrough

Open the [local comparison](http://127.0.0.1:16006/datasets/RGF0YXNldDo3/compare?experimentId=RXhwZXJpbWVudDoxMw%3D%3D&experimentId=RXhwZXJpbWVudDoxNA%3D%3D) and locate [example 87b9e058c249](http://127.0.0.1:16006/datasets/RGF0YXNldDo3/examples/RGF0YXNldEV4YW1wbGU6NDE%3D). These links require the authorized local Phoenix instance. The jobs project completed observations. The replay does not contact the original source.

| Anonymous pair | What changes between b993983 and T | Result |
|---|---|---|
| 87b9e058c249 | Compare [old execution 2](http://127.0.0.1:16006/redirects/traces/d55a65e3f3440e13b7da61f62d00aab7) to [new execution 2](http://127.0.0.1:16006/redirects/traces/00385a13431b8442a722655c3e888d00). At choose_check the old path stopped complete with six business reads. T requests the assertion, confirms A has zero logs and reads B through 21/21. Nine business reads support status_mismatch. Both commit once. | [CODE audit](http://127.0.0.1:16006/redirects/spans/e5346cd8f04be93b) changes 0 → 1. Both reports say complete, so the final status alone would hide the omission. |
| e08b4c2a045b | After the later review the next choice also moves from stopping to collecting evidence for the missing assertion. | 0 → 1 |
| f414ad5f65de | An earlier-than-allowed capture no longer licenses logs_empty. Attempt and retry facts remain. | 0 → 1 |
| bb961b4a9ddf | After withdrawal of a malformed child, partial changes to evidence_gap. The attempt is still the only fact. | 0 → 1 |
| Six others | Stable controls include db9ab593db8d, 8c5b45a8f9d4 with confirmed empty logs, and 3ff8c094df6d with access denied and no total. | 1 → 1 each |

Independent transfer SHA-256 `0192b4d6e17a1ef86faddd67dd2850c05892ca73bd1bc209b1f12da6dab64030`. The records bind 32 recovery workers, task inputs, observations, grades and ordered source events. The publication ledger contains 263 acknowledged REST operations and 56 trace exports. Only use GET reconciliation on that ledger. The four application improvements measure compliance with synthetic tasks. Business root-cause accuracy remains unmeasured.

## Reproduction

### A · Can a change preserve investigation contracts without RP or Phoenix?

[GitLab](../../.gitlab-ci.yml) schedules `analyzer-regression` for merge requests on an isolated runner, with a 30 minute timeout. The separate web pipeline requires `M2_PHOENIX=1` and a manual start for B. A runs independently with synthetic RP and the model judge disabled. No business pipeline, shared store or site credential is needed.

Start at the root of a clean checkout of T. Use a new private directory for each run and retain the summary before another run. The [same entry](../../ci/regression.sh) supports these two environments.

~~~sh
set -eu
umask 077
export CI_COMMIT_SHA="$(git rev-parse HEAD)"
export M2_A_WORK="$(mktemp -d)"
sh ci/regression.sh all
PY="$M2_A_WORK/replay/bin/python"
~~~

* **Host** requires CPython 3.12, uv 0.13.10, approved cached dependencies, Git, OpenSSL and a local isolated Docker engine with `postgres:18.6` preloaded. Use `sandbox-exec` on macOS or libseccomp2 on Linux. On one checkout and fresh work directory the equivalent phases are `build`, `offline` and `native`, in order. Only a complete run produces the GitLab summary.
* **Linux rehearsal** uses `M2_A_WHEELS=/absolute/path/to/linux-wheels sh ci/regression.sh linux` in place of `all`, as an unprivileged host user. The preloaded `M2_A_IMAGE` defaults to `local/rp-m20:py312-arm`. The worker shares the network namespace of a networkless PostgreSQL container. Only loopback is available. The worker receives a synthetic account, read-only source and wheels, its private output directory and the temporary store login. It has no Docker socket. The image ID is in `$M2_A_WORK/runtime-image`, and Linux outputs are under `$M2_A_WORK/linux`. Never grant extra Runner permissions to run these checks.
* **Dependencies** are staged beforehand. Use locked binary wheels from `uv export --frozen --no-dev --no-emit-project --extra recovery` or the host uv cache. Both paths require an offline lock check, an installed application wheel, frozen dependencies and `uv pip check`. The wheel directory path also enforces the exported hashes. Version verification and the public offline checks deny network access. Keep external access disabled and business, model and Phoenix credentials absent from the environment.

| Review question | Decision and evidence |
| --- | --- |
| Which revision ran? | [installed_version](../../ci/regression.py) checks the Git revision, lock, source and test trees, wheel origin, actual import, module bytes, application-only payload and runtime versions. [applications](../../test/rp_analyzer_quality/integration/m22_fix02.py) verifies the isolated worker import too. |
| Can equal counts hide a missing method? | After M1 public preparation, [Execution](../../test/rp_analyzer_quality/evals/checks.py) records method IDs during the actual six runs. `count_groups` requires a single start and pass per collected method and compares membership against [all 539 FIX-03 IDs](../../ci/fix03-methods.json). The six ordered arrays from the original macOS `suite.ids` have canonical SHA-256 `d376ea1392e3d1daa745f8c35628631fe9f1bdf871c339ae5e15ed27115c4392`. An addition passes. Replacing a historical method, skipping one, omitting a group or repeating execution fails. The [nine gate controls](../../ci/regression_checks.py) count separately. |
| Can retry duplicate publication? | After a fresh migration control, [demo](../../test/rp_analyzer_quality/evals/m22_process.py) kills the worker after saving B page one. The takeover preserves the deadline and the 16 occupied slots, finishes at 20, and returns the same report ID and content on resubmission and view. SQL must show one report. [FIX-04](../../test/rp_analyzer_quality/integration/m22_fix04.py) separately runs 14 native R1/R2 trials and checks stored observations against SQL. |

GitLab keeps only `artifacts/m2-a.json` on success, with seven day expiry configured. Confirm actual retention with the Runner owner. It contains version identifiers and counts. Method IDs, source journals, snapshots, logs, paths and login files remain outside the artifact. Local evidence includes `build.json`, `methods.json`, `native/` and phase logs. Only explicitly supplied work directories are retained after successful cleanup.

On failure or HUP, INT or TERM, the entry cleans up the run's labelled containers and login. A cleanup error fails the job. After a hard kill or daemon outage, reconcile the private run owner, labels and engine ID, then use `sh test/rp_analyzer_quality/evals/m22_postgres.sh --cleanup "$M2_A_WORK/pg"` on the same local engine. For jobs without a retained work directory use a disposable runner with lifecycle cleanup. To withdraw A, cancel it, reconcile the disposable store, retain approved evidence, and revert the CI change in review.

### A · Controls from the tested revision

Set `E` to the retained evidence directory, `NOTES="$E/Anotes"` and `TESTED="$PWD"`. Run the controls with the private harness outside the checkout.

CI-A operated two disposable macOS arm64 clones, each with one test-only change relative to `505c1ae33198110a7dd2519090b820982a57341b`. Both installed the same non-editable wheel `3a371ccb1ca573190f7878c92a0dbc8b4d73291f2d17f2868e78a141d216ea79` with CPython 3.12.16 and uv 0.13.10. The application, CI scripts and `uv.lock` remained unchanged. The [public fixture](../../test/rp_analyzer_quality/evals/m1.py) preparation and all nine gate controls passed first.

| Control and local revision | Deliberate change | Observed outcome |
| --- | --- | --- |
| Missing group · `13446166c8932b4ac101958974b54eb647b65866` | Delete `contract` from the discovery tuple in `evals/checks.py::required_groups` | PASS. All 498 remaining methods ran and passed, 55 contract methods were absent and the job returned 1. |
| Failed assertion · `902102a78405588cd6137e6c9c39a6ba00372504` | In `unit/test_amount_binding.py::AmountBinding.test_repeated_owners_preserve_a_unique_event_from_an_alternate_producer`, change the expected stop from `complete` to `denied` | PASS. All 553 methods ran. Only this assertion failed, 552 passed, zero errors or skips. The job returned 1. |

The controls are separate from the T pass count. Both stopped at checks before PostgreSQL startup with clean clones, no login and no success artifact. See `Anotes/T-controls.json` for SHA-256 values and `T-missing/`, `T-failure/` for the exact patches, control SHA, build metadata, method arrays, exit status and cleanup checks. The static harness also needs the historic FIX-03 suite IDs available on this evidence host.

~~~sh
fresh="$(mktemp -d)"
sh "$NOTES/probe-T.sh" "$TESTED" "$fresh" missing
sh "$NOTES/probe-T.sh" "$TESTED" "$fresh" failure
"$PY" -IB "$NOTES/validate-config.py" "$TESTED"
~~~

The harness expects both job exit codes to equal 1. The static check compares both YAML files and launcher scripts with T, rejects duplicate keys, checks job rules, artifact settings and shell syntax, and compares the roster with the original FIX-03 macOS `suite.ids` on this evidence host. `Anotes/T-config.json` records PASS with PyYAML 6.0.4. GitLab lint and Runner execution remain BLOCKED pending an authorized target.

Pre-integration Linux failure and cancellation controls used the same launcher bytes as T. A deliberately failed assertion plus a runtime error produced distinct counts and exit 1. TERM at worker startup and during build each returned 143. No matching containers or login remained in any of the three runs. See `Anotes/{failed2,cancel2,cancel3}/rc` and `remaining`. A simulated daemon loss following a synthetic guest success returned 1 at cleanup, removed the login and withheld the summary (`Anotes/cleanup-job`). The earlier launcher smoke found an unmapped guest UID and a cancelled bind recreating an empty path. A synthetic guest account and a strict read-only bind addressed them before the successful controls.

### Retained run and independent verification

Use the tested checkout and the absolute `PY` set by A. Start a new shell for review. Point `E` to the private evidence folder in the handoff checkout. Export `PUB` for the historical 98467f6 public directory, `OLD_STUDY` for the 90d614e public directory and `KIT` for the external kit. The CI jobs require none of those three locations. The manifest has 2,667 entries and SHA-256 `be0456a0c609ae62aac9fc97c85c6b8ab723ffeca15b5f1f9ccee8ac1b31a465`. The archived wheel copies and detailed journals are local review evidence only.

```bash
set -eu
umask 077
T=505c1ae33198110a7dd2519090b820982a57341b
test "$(git rev-parse HEAD)" = "$T"
test -z "$(git status --porcelain)"
q=test.rp_analyzer_quality.evals
i=test.rp_analyzer_quality.integration
OUT=$(mktemp -d)
(cd "$E" && shasum -a 256 -c SHA256SUMS > "$OUT/files.log")
export PUB
"$PY" -IBS "$E/Fnotes/methods.py" "$E/run/candidate" "$E/linuxA/linux"
"$PY" -IBS "$E/Fnotes/counts.py" "$E/run"
"$PY" -B -m "$i.m22_fix04" --verify --inventory "$E/run/fix04.json" --folder "$E/run/candidate/native"
"$PY" -B -m "$i.m22_fix03" --verify --inventory "$E/run/fix03.json" --folder "$E/run/after"
"$PY" -IB "$PUB/independent/matrix.py" "$E/run/fix03.json"
for archive in "$OLD_STUDY" "$PUB"
do
    "$PY" -BS -m "$q.m22.fix03_regrade" --inventory "$archive/fix02.json" \
        --history "$archive/compare" --out "$OUT/$(basename "$archive")"
    "$PY" -BS -m "$q.m22.fix03_review" --inventory "$archive/fix02.json" --history "$archive/compare"
done
sh "$E/probes.sh" "$PY" "$KIT/RP_ANALYZER_FIX03_L2" "$OUT/external" "$E/run/compare" "$E/run/after"
```

Repeat the last command at f13ed82 with its own installed interpreter and `"$PUB/compare" "$PUB/after"` as the final arguments. The wrapper gathers individual exits even when the aggregate fails. For fresh native receipts on T the two original receipt checks are also in `fresh/`. See the [independent replay commands](../evaluation/M2_CLOSEOUT_INDEPENDENT.md#reproduction) for baseline verification, full teaching controls and the signed-off input transfer. Set `NOTES="$E/Anotes"` and `TESTED="$PWD"` for the A controls above. Keep production source, evaluation scripts and archives in separate directories.

### Fresh processes and new comparison inputs

Use an empty private working directory and clean wheel installations for each revision. The current T driver runs from T. For older applications use the [previous wheel instructions](M2_2_FIX_02_M2_EVAL_HANDOFF.md) or the same offline lock, wheel build and recovery extra installation in each checkout. `OLD_PY` matches f13ed82 at `OLD_ROOT`, `PRE_PY` matches b993983 at `PRE_ROOT`, and `FIRST_PY` matches cd81aac for the FIX-01 compatibility arm. Use absolute paths. This procedure starts only disposable stores. Never supply a shared database configuration.

```bash
set -eu
umask 077
D=$(mktemp -d)
q=test.rp_analyzer_quality.evals
i=test.rp_analyzer_quality.integration
pg=test/rp_analyzer_quality/evals/m22_postgres.sh
for suite in fix02 fix03 fix04
do
    "$PY" -BS -m "$q.datasets.dev.m22.$suite" --out "$D/$suite.json"
done
"$PY" -BS -m "$q.datasets.dev.m2eval.regression" --out "$D/regression.json"
run_with_store() (
    set -eu
    store="$D/$1-db"
    shift
    sh "$pg" "$store"
    trap 'sh "$pg" --cleanup "$store" || exit 2' EXIT
    trap 'exit 143' HUP TERM INT
    . "$store/pg.env"
    "$PY" -B -m unittest "$i.m22_storage.Storage.test_wrong_schema_and_incompatible_migrations_are_not_repaired"
    "$@"
)
run_with_store original "$PY" -B -m "$q.m22" --directory "$D/eval-formal" --observe-local
run_with_store fix01 "$PY" -B -m "$i.m22_fix01" --directory "$D/eval-fix" --baseline-python "$FIRST_PY"
run_with_store fix03 "$PY" -B -m "$i.m22_fix03" --inventory "$D/fix03.json" --folder "$D/after"
old_rc=0
run_with_store before "$OLD_PY" -B -m "$i.m22_fix04" --checkout "$OLD_ROOT" \
    --inventory "$D/fix04.json" --folder "$D/before" > "$D/before.log" 2>&1 || old_rc=$?
test "$old_rc" = 1
grep -x 'Verified 10 of 14' "$D/before.log"
run_with_store current "$PY" -B -m "$i.m22_fix04" --inventory "$D/fix04.json" --folder "$D/current"
INVENTORY="$D/fix02.json"
RUN="$D/compare"
run_arm() {
    arm=$1
    shift
    "$PY" -B -m "$i.m22_fix02" "$arm" --inventory "$INVENTORY" --folder "$RUN" "$@"
}
run_with_store baseline run_arm baseline --checkout "$PRE_ROOT" --python "$PRE_PY"
run_with_store candidate run_arm candidate
run_arm baseline --grade-only
run_arm candidate --grade-only
run_with_store native run_arm native
run_arm native --grade-only
run_arm teaching --teaching "$D/regression.json"
run_arm teaching --teaching "$D/regression.json" --grade-only
"$PY" -IB test/rp_analyzer_quality/integration/m22_fix02_direct.py --inputs "$INVENTORY" --out "$D/direct.jsonl"
run_arm clocks
"$PY" -BS -m "$q.m22.fix02_admission" --inventory "$INVENTORY" --direct "$D/direct.jsonl" --clocks "$RUN/clocks.jsonl"
"$PY" -BS -m "$q.m22.fix03_review" --inventory "$INVENTORY" --history "$RUN"
```

The archived `run/orchestrate.sh`, `run/lane.sh` and `run/check-lanes.sh` document the additional SQL recounts before disposal, including the public FIX-02 QA helpers. They record this host's prior installation paths. Use the explicit revision variables above for another host. The [M1 public evaluation](M2_2_FIX_03_HANDOFF.md#reproduction) used the cached M1 wheelhouse and the retained `run/mac.sh`, `run/container.sh`, `run/ids.py` and `run/reconcile.py`. Those local evidence scripts rely on separate platform wheelhouses and scratch directories. M1 dev evaluation and mutation checks after public preparation can also be run as follows.

```bash
"$PY" -B -m "$q.m1" evaluate --split dev > "$OUT/m1.json"
trial_id=$("$PY" -IB -c 'import json,sys; print(json.load(open(sys.argv[1]))["run"])' "$OUT/m1.json")
"$PY" -B -m "$q.closure_core_checks" --ledger "artifacts/m1/$trial_id"
```

### B · Can a reviewer locate the first change?

`phoenix-evaluation` is a blocking manual job in a web pipeline with `M2_PHOENIX=1`. Its Runner tag is `rp-analyzer-quality`. It has no dependency on A. With no mode selected it runs `prepare` offline. An unknown mode fails. The optional `publish` and `readback` modes require a separately authorized quality environment. All modes operate on completed investigations. There is no Analyzer, RP client, site job, judge, teaching or model invocation.

From a clean checkout of T, the evaluator checks the public FIX-02 inventory, arm manifests, installed wheels, grading and source receipts before freezing a transfer. For a new run, use the inventory and comparison from the preceding block and set `BUNDLE="$D/transfer"` to a new private output path. The transfer comprises only 108 files. These are the fixed inventory, plan, two installation records, 20 observation and 20 grade records, 32 event files and 32 timing files. Treat even this synthetic material as private to the quality environment.

```sh
set -eu
umask 077
"$PY" -BS -m ci.phoenix fingerprint --inventory "$INVENTORY" --folder "$RUN" --out "$BUNDLE"
```

An independent evaluator communicates the printed digest separately. It is SHA-256 over the compact sorted JSON map of relative paths to raw file SHA-256 values. Generating a digest does not establish admission. Mount the frozen directory read-only as `M2_BUNDLE`. Set `M2_BUNDLE_SHA256` to the independently approved digest. Set `M2_RECEIPTS` to an existing private durable directory outside the checkout, shared across retries of this job. Reserve one new subdirectory per submitted batch. Never use an old experiment as the output. B requires Git and a Python 3.12 executable named `python3.12` on the Runner. The same local procedure uses absolute interpreter paths. Use a fresh private `OUTPUT` directory for summaries.

```sh
# For offline reproduction of this specific approved run
M2_BUNDLE="$E/bundle"
M2_BUNDLE_SHA256=0192b4d6e17a1ef86faddd67dd2850c05892ca73bd1bc209b1f12da6dab64030
M2_RECEIPTS=$(mktemp -d)
OUTPUT=$(mktemp -d)
export M2_BUNDLE M2_BUNDLE_SHA256
RECEIPTS="$M2_RECEIPTS/$M2_BUNDLE_SHA256"
set -- --inventory "$M2_BUNDLE/fix02.json" --folder "$M2_BUNDLE/compare" \
    --sha256 "$M2_BUNDLE_SHA256" --receipts "$RECEIPTS"
"$PY" -BS -m ci.phoenix prepare "$@" --summary "$OUTPUT/prepare.json"
"$PY" -BS -m ci.phoenix_checks
```

The wrapper calls `experiments/m2eval/projection.py::prepare` on a private snapshot and checks the current Git, driver and grader versions. The ten pairs compare `b993983` and T. The summary includes each application's wheel, stop, limitations, scoped facts, counts, CODE result, changed dimensions, changed report fields and first observable difference. It makes no claim about root cause accuracy. GitLab retains only the selected job's summary for seven days on success. Keep the batch ledger and raw measurements out of GitLab artifacts.

For an approved local export, the quality interpreter requires `opentelemetry-sdk` and `opentelemetry-exporter-otlp-proto-common` 1.46.1 plus `openinference-semantic-conventions` 0.1.48, constrained by `test/rp_analyzer_quality/evals/experiments/m13/requirements.txt`. The destination is fixed at `127.0.0.1:16006` in that environment's network namespace. Only select `M2_PHOENIX_MODE=publish` or `readback` there, with `M2_QUALITY_PY` pointing to that interpreter. The former creates a dataset and two experiments with the first 20 hex digits of the admitted transfer hash in their names. It checks that each experiment belongs to the new dataset and has no completed or failed runs before sending traces. The former includes readback. The latter performs a separate GET-only check. Use the original receipt ledger for the registered run. The last command retains trace locators privately. The only publication for this batch was the following operation, recorded here for review. Do not run it with a fresh ledger for this batch.

```sh
# First publication only, for a separately authorized new batch and its own prepared ledger
# "$M2_QUALITY_PY" -B -m ci.phoenix publish "$@" --summary "$OUTPUT/publish.json"
```

Review this delivery with the following read-only commands. The verified quality environment on this host is the project M1.3 Phoenix interpreter under `artifacts/m13/.phoenix/bin/python` in the M1.3 checkout. The local job ran with a clean environment and Python 3.12.16. The isolated application interpreter does not need the exporter.

```sh
RECEIPTS="$E/b/ledger/$M2_BUNDLE_SHA256"
set -- --inventory "$M2_BUNDLE/fix02.json" --folder "$M2_BUNDLE/compare" \
    --sha256 "$M2_BUNDLE_SHA256" --receipts "$RECEIPTS"
"$M2_QUALITY_PY" -B -m ci.phoenix readback "$@" --summary "$OUTPUT/readback.json"
"$M2_QUALITY_PY" -B -m test.rp_analyzer_quality.evals.experiments.m2eval readback \
    --inventory "$M2_BUNDLE/fix02.json" --folder "$M2_BUNDLE/compare" \
    --receipts "$RECEIPTS/phoenix" > "$OUTPUT/private-links.json"
```

| Review question | Implementation and contrasting control |
| --- | --- |
| Does the experiment belong to T? | `ci/phoenix.py::snapshot` and `admit` bind the file set and checkout. `verified_arm` in `m22/fix03_regrade.py` independently checks the assignment and recomputes each score. `ci/phoenix_checks.py::test_missing_grade_or_substituted_same_score_stops_before_registration` removes a grade and substitutes an equally scored receipt. Neither permits a POST. |
| Which observation changed? | `experiments/m2eval/readback.py::first_difference` compares ordered decisions without timestamps or execution IDs. For `87b9e058c249`, inspect execution 2 at `choose_check` after the first review. The historical baseline stops with `complete`, six business reads and no log result. The corrected path requests assertion evidence, uses nine business reads, sees 21/21 on B and reports the mismatch. The audit moves from 0 to 1. The intact control `db9ab593db8d` retains the same successful result on both sides. |
| Can empty and denied look identical? | `ci/phoenix.py::comparison` copies allowed evidence fields from the same verified submissions. `test_offline_preserves_verified_zero_and_denial_without_revealing_the_attempt` checks zero for `8c5b45a8f9d4` and an absent total for `3ff8c094df6d`. `readback.py::check_result` rejects a changed trace, extra output and a Boolean masquerading as a numeric score. |
| What happens on a lost ACK? | `ci/phoenix.py::evaluate` saves an exclusive intent before the first write. `registration.py::register` checks the individual request digest. `test_ambiguous_dataset_write_stays_pending_without_redispatch_or_score_change` records one simulated POST across two attempts. `test_lost_readback_ack_retries_only_gets_and_preserves_every_projection_and_grade` compares all 20 projections and scores through recovery with a receiver substitute. |

The eight offline checks use a local receiver substitute. A complete simulation receives 263 REST writes and 56 projected traces, comprising 36 executions and 20 audits. The receiver tests reject a pre-existing experiment, a modified score intent, unexpected span data and an ambiguous dataset write. They do not exercise a real collector.

The REST timeout is ten seconds per request, the OTLP timeout one second, and trace indexing polls against a ten-second deadline. GitLab bounds the job to ten minutes. A failed or cancelled write may leave a partial batch. Preserve the same ledger and retry only against it. After intent, retries verify the batch binding, then check the saved digest of each intent, receipt and trace acknowledgment before GET-only reconciliation. An incomplete publication without a full ledger stays pending and blocks automatic recovery. An unresolved outcome fails the job and stays pending for the quality operator. Do not clear the intent, change destination, regenerate results or start another publication. To withdraw B, disable its web selection, stop new writers and keep the receipts until reconciliation and the approved retention period end. Remove only the disposable copies and summaries for this run. Do not delete prior experiments.

## Disposition and cleanup

The ten temporary store runs in the final verification, including both job platforms and the matched baseline, have no remaining containers or login files. Two prior interrupted pilot stores were also identified and removed. Keep the private synthetic evidence and original Phoenix ledger for review. The recorded digest checks cover the submitted artifacts after copying. Future scratch runs should clean up only their own stores. If the collector is unavailable, use the saved offline summary and leave any ambiguous receipt pending. Preserve the current checkpoint and report history on withdrawal. Do not automatically resume pre-change denied snapshots with missing ownership proof.

**In review.** REC-01, M22-R1 through M22-R3 and the five FIX-04 findings await independent architectural disposition. [Technical debt](TECHNICAL_DEBT.md#m2-carryover) is the single source for owner, trigger, risk and closing evidence for each of the following.

| IDs | Disposition outside this local candidate |
|---|---|
| M2-CO-01, 02 | DEFERRED · service, identity boundaries, live RP plus durable recovery and snapshot changes |
| M2-CO-03 | DEFERRED · external automation and presentation owners control business triggers and selection |
| M2-CO-04, 06 | DEFERRED · site evidence, ordinary readers, storage operations and live rollback. M21-R4 and M21-R5 retain their existing triggers. |
| M2-CO-05 | BLOCKED · actual GitLab A and B, internal package installation and target Runner evidence |
| M2-CO-07 | DEFERRED · before any further model annotation display, verify two-stage settlement, adjudication, version and approved digest. R5 covers synthetic teaching only. |
| M2-CO-08, 09 | DEFERRED · withdrawn evidence diagnostics, remote dispatch interval, causal attribution and company provider validation |

No remote branch, PR, MR, merge, release, consumer job or phase transition was initiated. The second line reviews T and its evidence. Only the Owner determines acceptance or any exception.
