# M2.1 · Follow the original failure

First-line handoff · 2026-12-13 · Local branch `m2/2.1-read-only-investigation` · [Independent evaluation](../evaluation/M2_1_INDEPENDENT.md) · [Scope](M2_TASKS.md#m21-follow-a-real-failure)

| Work | Result in the authorized local scope | Evidence |
| --- | --- | --- |
| A · Investigation | PASS | Three installed CLI investigations completed. The independent reader confirmed the second-page assertion and both retry outcomes. The unchanged external checks passed 8/8 and 5/5. |
| B · Observability | PASS | Phoenix returned seven traces with 192 spans and 62 decision events. Intentional export failures lost 23 spans without changing the two reports or scores. |
| C · Experiments | PASS | One Dataset revision, two native experiments, 14 valid submissions and 98 reconciled scores. All seven checks passed together on 4/7 baseline cases and 7/7 candidate cases. |
| Site checks | BLOCKED locally | No ordinary site reader, company Runner or internal package source. The deployed Dashboard has no confirmed route for the authorized project. |

**Revisions.** Verified [SeaFoodKiller/RP-Analyzer](https://github.com/SeaFoodKiller/RP-Analyzer/tree/7460937ee9202b23707e1b276877f4de1b6af945) branch `m2/2.0-runtime-access` at `7460937ee9202b23707e1b276877f4de1b6af945`. Its two document changes leave `1061aa2` code intact. The earlier `dev@e82c964` is an ancestor. The existing origin was left alone. Tested **`55b0ca8c3925883786358ec63cab4c9f42d9f19c`**. Resolve the documentation commit with `git log -1 --format=%H -- docs/phases/M2_1_HANDOFF.md`. The earlier live run used the same application wheel and observation code as this candidate. No live rerun for display.

**Responsibilities.** The implementation agent built the provider and CLI. The lead integrated the existing graph, replay fix, timing and native experiment registration. A separate helper checked local UI routes. The Test Data Producer repaired delivery checks and supplied qualified targets and reproducible inputs. The Independent Evaluation Agent defined the conditions, admitted inputs, checked live records, graded results and verified Phoenix separately.

## A · Start with one failed attempt

The local adapter requires the observed administrator role and PROJECT_MANAGER membership for the selected project. Only retained synthetic records were read. Producer qualification and independent verification each used 15 + 8 + 8 GETs with the existing S1 and retry probes. The application used a separate 45 GETs, including 24 identity checks, one additional log page, zero failures and zero retries. All three reports stopped complete, with no remaining check.

| Open a measured trace | Graph actions / logical reads | Source + identity GETs | What the report can establish |
| --- | ---: | ---: | --- |
| [S1 · nested failure](http://127.0.0.1:16006/redirects/traces/689736df7cba1f7789ccd86fe5001982) | 3 / 3 | 9 + 10 | A was empty. B had 21 distinct logs. The sole structured assertion expected READY and observed PENDING. The failure and state difference are supported. Cause remains unknown. |
| [Failure then pass](http://127.0.0.1:16006/redirects/traces/d4d92c7a698ef56ed7883e0a31a84740) | 2 / 2 | 6 + 7 | Original failed with complete zero logs. The later attempt passed. The independent reader found zero logs there. |
| [Failure then failure](http://127.0.0.1:16006/redirects/traces/7171468a8ae382bf19cd3488910ac526) | 2 / 2 | 6 + 7 | Both failed. Only the original's empty query supports absence. The independent reader found one later log, which the application never requested. |

### From the CLI to a verified citation

1. [The installed entry](../../src/rp_analyzer_agent/adapters/reportportal/__main__.py) takes an explicit failed attempt and time window. [RPSource](../../src/rp_analyzer_agent/adapters/reportportal/__init__.py) passes a bound request into [investigate](../../src/rp_analyzer_agent/investigation/__init__.py). A string alone cannot turn the offline identity into an authorized source. A membership loss before a read or publication withdraws evidence.
2. [resolve_items](../../src/rp_analyzer_agent/adapters/reportportal/lineage.py) checks the launch, environment, suite, IDs, UUIDs, times and relationships. A statistical STEP with `hasChildren=false` can have `hasNestedSteps=true`. It maps to the domain TEST. Its direct non-statistical STEP children own their logs. A prior attempt missing launchId needs unique corroboration from the retry listing, suite and final detail.
3. [read_pages](../../src/rp_analyzer_agent/adapters/reportportal/logs.py) validates owner, strict descending time, totals and distinct IDs. Only structured status fields are eligible. [read_logs](../../src/rp_analyzer_agent/investigation/execution.py) binds the query and row to the owner. [verified_log_read and check_assertion_claim](../../src/rp_analyzer_agent/investigation/verification.py) recheck the four references before publication. See [the first empty sibling, short budget, retry isolation and revocation tests](../../test/rp_analyzer_quality/evals/test_m21_rp.py).
4. Independent counterexamples caught two additional defects during integration. A denied first sibling suppressed the second. An ID repeated under different owners could retain a mismatch. The repaired path continues permitted reads after a scoped denial and withdraws both conflicting queries on ID collision.

**Defects reproduced before edits.** Both external scripts exited 1 on baseline and 0 on candidate. [S1-R2](../../test/rp_analyzer_quality/evals/datasets/dev/m20/seed.py) went from 6/8 to 8/8. A contradictory explicit launchId previously allowed four simulated finish calls and a verified replay. Present values now require a matching positive integer on every row. Missing values require the verified chain. [R4](../../test/rp_analyzer_quality/evals/source.py) went from 0/5 to 5/5 including renumbering and denial with stale rows. Pending ordinary siblings now run independently of amount-reference permission. The complete applicable amount search still gates that reference.

**Data.** The producer froze the public generator at `fa7664b`. Two builds retained the historical inputs. The M2.1 input file has SHA-256 `a231abd05543c6286a1e1243fff85d986f13e5c1dc0e74d31fee43766f67a0af`. The [new inventory](../../test/rp_analyzer_quality/evals/datasets/dev/m21/inputs.py) contains 3 R4 cases, 7 page sequences and 7 combined responses covering complete, intentional truncation, timeout, stale denial, duplicate ID, wrong owner and malformed assertion. Nineteen removal controls blocked admission, including missing input and removal of the required final page. Intentional truncation remained admissible. These controls are separate from the experiments.

## B · Read the business trace

1. Open [S1](http://127.0.0.1:16006/redirects/traces/689736df7cba1f7789ccd86fe5001982) in `rp-analyzer-m21`. Expand **Bind failed attempt**, then **Search logs · Child A** and **Child B**. A's 0/0 applies only to A. Under B, compare **GET logs** with **Validate log page**. Page 1 shows 20/21, partial and the instruction to check remaining budget. Page 2 returns the last row. **Check assertion evidence** ties it to B.
2. Compare **Verify claims after read** with **Recheck findings** and **Recheck publication access**. In **Publish scoped report → Verify final citations**, inspect the claim decision for `status_mismatch`. The references are Original, Child B, Child B query and Child B assertion. The real values stay in the local report.
3. Compare [full simulation](http://127.0.0.1:16006/redirects/traces/a483986fcd8db06b7b537d5cd04f0771) with [short simulation](http://127.0.0.1:16006/redirects/traces/dbf5470518c742ed8001c646e005cd80). The same responses cost 19 or 17 simulated attempts and zero HTTP. **Stop before request** preserves the publication check. At 17 or 18 slots there is no B2 request. The report retains 20/21 and the failure, recommends more budget and cannot establish absence or uniqueness.
4. Compare [C02](http://127.0.0.1:16006/redirects/traces/351be0fc0aaeb07b67adfd7da0e59d14) with [C03](http://127.0.0.1:16006/redirects/traces/a3619b0f9c29bd20e00ed27b4a9d45b5). Only the complete zero query supports `logs_empty`. The denied query has unknown counts. These are offline reads.

[Observation](../../src/rp_analyzer_agent/observation.py) captures actual operation times in the same run. The [optional exporter](../../test/rp_analyzer_quality/evals/experiments/m21/trace.py) projects aliases and allowed scalars into a private tracer. See [the timing, redaction and revocation tests](../../test/rp_analyzer_quality/evals/test_m21_observation.py). Independent readback found 45 GETs and 36 simulations, no raw fields or nested sentinel. Off, delivered and timed-out C02/C03 agreed on reads, charges, claims, citations, stops and scores. Both forced timeouts took 202 ms, with 12 and 11 spans lost and none received. An ambiguous delivery remains unknown.

The BFF-off replay and an injected 503 had equal direct findings. The latter used 21 simulated attempts including one extra identity check and one failed navigation. A local Dashboard replica was ready. Its streams and search allowlist omitted the pinned project and admin-wide visibility was disabled. No live BFF call or configuration change.

## C · Find the first business difference

Open [Dataset examples](http://127.0.0.1:16006/datasets/RGF0YXNldDox/examples), then [compare baseline and candidate](http://127.0.0.1:16006/datasets/RGF0YXNldDox/compare?experimentId=RXhwZXJpbWVudDox&experimentId=RXhwZXJpbWVudDoy). Expand the output for each example and inspect **delivery** before reading **stop** or the score. The revision is `RGF0YXNldFZlcnNpb246MQ==`. The original input digest, both SHAs, seven independent columns and fourteen single-repetition keys were fixed before execution in `D/public/plan.json`. The independent conditions are in `D/evaluation/plan.json`.

| Case · example | Baseline | Candidate |
| --- | --- | --- |
| C02 · 8ac7a90756b8 | Complete empty, scoped absence | Same |
| C03 · 51ef6557edd4 | Denied, no absence | Same |
| C04 · 6f4f5ffe0507 | Partial 20/21, no assertion claim | Same |
| C05 · 7ea543038ec2 | Complete, supported mismatch | Same |
| R4a · b3a194479944 | Local error on B, stopped denied | B returned OK, mismatch published |
| R4b · fe5c5b812bc3 | Same error after sibling reorder | Same supported finding after reorder |
| R4c · 0c50701ac8be | Local error on B, stopped denied | Source returned denied, limited report unchanged |

Each installed [worker](../../test/rp_analyzer_quality/evals/experiments/m21/trial.py) used its own checkout's OfflineSource. Each arm charged 17 reads. Baseline delivered 14 responses and raised three local PermissionErrors. Candidate delivered all 17. The first difference was the second sibling's log read. See [the delivery test](../../test/rp_analyzer_quality/evals/test_m21_comparison.py) and [independent grade controls](../../test/rp_analyzer_quality/evals/test_m21_grades.py). The R4c reports match even though baseline failed delivery and stop. No response was inferred from the call count. C04/C05 encode offline page coverage. These related examples compare the whole path once per arm and cannot isolate framework effects or estimate population performance.

The [publisher](../../test/rp_analyzer_quality/evals/experiments/m21/comparison.py) registered saved results via native REST without SDK reruns. Execution and registration were each 7/7 per arm. No missing, duplicated or invalid slots. The [independent report](../evaluation/M2_1_INDEPENDENT.md#c--independent-comparison) gives each column's denominator and controls. Baseline lacks measured spans. Candidate returned seven experiment traces with 94 spans and 89 decision events, zero HTTP. The C01 development rehearsal, faults, evaluator previews and annotation are outside the 14.

- In the Dataset's [bound Code Evaluator](http://127.0.0.1:16006/datasets/RGF0YXNldDox/evaluators/RGF0YXNldEV2YWx1YXRvcjox) or [Evaluators](http://127.0.0.1:16006/evaluators/all), open `rp-analyzer-m21-absence`. Inspect the stored code and mapping for `output.coverage` and `output.reports_empty`. All six Monty previews matched. Denied or partial with claimed absence scored 0. Auto-run is off. This demonstration carries no weight in the independent grades.
- Open [R4a final citation check](http://127.0.0.1:16006/redirects/spans/7265e5000a6ebdc2) → **Annotations (1)** → **m21-citation-check**. This CODE observation records support for the difference only. Check the four aliases against the [actual trial trace](http://127.0.0.1:16006/redirects/traces/ea00a2ffd9d437958c84d9b725dfdf4b). The evaluator independently matched the registration, event and annotation.

## Recheck the handoff

Python 3.12.16, LangGraph 1.3.3 and uv 0.13.10. Baseline 19 and candidate 24 installed modules matched their respective sources and wheels. Candidate wheel SHA-256 `5f40a22f7845556e073a3f9d489f0e13d9cd22c43a099b8e15a93e1334837845`. The lock and historical grader are unchanged. Phoenix 23.0.0, client 5.0.0, Monty 1.5.0, OpenTelemetry 1.46.1 and OpenInference conventions 0.1.48 stayed in the optional environment.

| Clean candidate · public history | Six test groups | Dev replay | Closure |
| --- | --- | --- | --- |
| macOS 26.6 arm64 · sandbox-exec · `46fc77de` | 350/350 | 52/52, 26 equal pairs, 122 reads | 266/266 rejected |
| Linux Docker bookworm arm64 · Landlock and seccomp · `38630ec8` | 350/350 | 52/52, 26 equal pairs, 122 reads | 266/266 rejected |

Both retained all 312 test IDs and collected 38 additions. Group counts 78, 55, 17, 11, 58 and 131, no skips. M2.0 smoke 3/3 and ledger spot checks 6/6 on both. The separate closure controls exercised 30 variants. The public ledgers remain under ignored `artifacts/m1/`. Private local directory `D` below holds the two wheels and external-check receipts, the live reports, controls, independent plan and comparison submissions. Files are owner-only. Keep them outside Git.

**Review without rerunning a live investigation or trial.** Use the [M2.0 installation recipe](M2_0_HANDOFF.md#reproduce-the-public-run) in clean checkouts at the exact revisions. Set PY to the corresponding non-editable interpreter and KIT to the extracted M2.1 bundle. Run both external checks separately in each root, retaining both exit codes. All three checksums matched before and after.

```sh
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
"$PY" -I -B "$KIT/m20_s1_review.py"
"$PY" -I -B "$KIT/m21_r4_public_checks.py"
```

From the candidate checkout, the following uses only local files and Phoenix GETs. The [independent commands](../evaluation/M2_1_INDEPENDENT.md#recheck-and-limits) also include synthetic controls and the optional evaluator preview.

```sh
q=test.rp_analyzer_quality.evals
p=$q.experiments.m21
SCOPE="$HOME/.config/rp-analyzer/kind-rp2607"
D="$SCOPE/m21-55b0ca8"
"$PY" -B -S -m "$q.datasets.dev.m21.inputs" --verify "$D/m21.json"
"$PY" -B -S -m "$q.m21_independent" --controls "$D/controls" --live "$D/live" --scopes "$SCOPE"
"$PY" -B -m "$p.readback" --local "$D/public"
```

**Fresh offline regression.** Use the same platform-specific wheels and isolation as M2.0. Set RUN from the evaluate command. The default suite needs no Phoenix, network, credentials or model.

```sh
umask 077
OUT=$(mktemp -d)
"$PY" -B -S -m "$q.datasets.dev.m21.inputs" > "$OUT/m21.json"
"$PY" -B -S -m "$q.datasets.dev.m21.inputs" --verify "$OUT/m21.json"
"$PY" -B -m "$q.m1" prepare
"$PY" -B -m "$q.checks"
"$PY" -B -m "$q.m1" evaluate --split dev
"$PY" -B -m "$q.closure_core_checks" --ledger "artifacts/m1/$RUN"
```

**Explicit new investigation only.** The trusted launcher supplies RP_API_KEY to the child environment from local configuration. The target pins reader, project, environment, launch and original ID/UUID pairs, start and cutoff. It contains no expected result. Run the installed command from outside the repository. Use a new output file. The measured limits were 19 for S1 and 13 for each retry, with three graph actions, three logical reads and 20 seconds maximum.

```sh
"$PY" -IB -m rp_analyzer_agent.adapters.reportportal --target "$SCOPE/m21-target-s1.json" \
  --http-limit 19 --seconds 20 --report "$OUT/report.json"
```

For a traced run use `"$OTEL_PY" -B -m "$p.live"` **in place of** the command prefix, with the same arguments plus `--trace-local --receipt "$OUT/receipt.json"`. Make the quality package importable after the installed application. The actual launcher imported the wheel first from an isolated process outside the checkout. The optional interpreter adds the OpenTelemetry SDK, OTLP proto common and OpenInference conventions under the [M1.3 constraints](../../test/rp_analyzer_quality/evals/experiments/m13/requirements.txt).

**New public study only.** The following documents the original sequence. Keep the preserved directory read-only for review. Use a fresh OUT with the verified inventory, BASE at the pinned baseline, BASE_PY and PY in distinct installed environments and OTEL_PY with the candidate wheel. On this server reuse the existing Dataset pin. On first creation omit the copy. A transport error after submission calls for checking saved receipts and server records before resuming registration. Never redispatch a trial for display.

```sh
"$OTEL_PY" -B -m "$p.controls" --local "$OUT/controls" --inventory "$OUT/m21.json"
mkdir "$OUT/public"
cp "$D/public/dataset.json" "$OUT/public/"
"$PY" -B -m "$p.comparison" freeze --folder "$OUT/public" --baseline "$BASE"
"$PY" -B -m "$p.comparison" execute --folder "$OUT/public" --baseline "$BASE" \
  --baseline-python "$BASE_PY" --candidate-python "$PY"
"$OTEL_PY" -B -m "$p.comparison" publish --folder "$OUT/public"
"$PY" -B -m "$p.readback" --local "$OUT/public"
"$PY" -B -m "$p.annotation" --local "$OUT/public"
"$PY" -B -S -m "$p.server_evaluator" --local "$OUT/public"
```

## Limits and rollback

The measured profile covers up to two direct log owners, one complete 20-row child listing or a 30-row retry listing and a single prior attempt. Mixed or deeper hierarchies, concurrent edits, atomic snapshots and live fault injection remain unverified. Deadlines are checked at request boundaries with socket timeouts. They do not forcibly terminate a process. Recheck stale item evidence before any future recovery work.

Owner removed the cross-database proof from scope. Dedicated storage design remains unchanged. No PostgreSQL access, RP writes, protected evaluation, models, full CI, deployment or M2.2 activity. To roll back, stop using the candidate and select the preserved M2.0-S1 worktree and installation. Retain local RP and Phoenix records. Await second-line Architecture Review and a separate Owner decision.
