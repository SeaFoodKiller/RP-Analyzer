# M1 Investigation Foundation · first-line handoff

**2026-12-12 · Candidate for independent review** · [Draft design](M1.md) · [Data readiness](../evaluation/M1_DATA.md) · [Independent evaluation](../evaluation/M1_INDEPENDENT.md)

From the prepared checkout, run the paired demonstration.

```sh
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin .venv/bin/python -B -m test.rp_analyzer_quality.evals.m1 demo --case C02 C03
```

Both reports bind failed attempt 101. Step 2 in C02 returns page 1 with a known total of zero. The decision `complete_empty` cites `item:101`, `item:102` and `logs:101`. In C03 the reader returns `denied`, no pages and an unknown total. The report keeps the attempt and retry findings and asks for permission to be checked. Only C02 publishes `logs_empty`, limited to that query.

**Review decision needed.** The frozen public baseline supports 52/52 trials. Protected scoring returned exit 1 with 6/8 supported tasks. Two reports disagreed with the required specificity of a limitation. The evaluator identified a literal reason-code match that rejected an evidence-backed, more specific explanation. The original score stands. The full M1.2 gate remains unmet.

## Scope and revisions

The project owner accepted the M0 **offline feasibility subset** and authorized M1.0, M1.1 and M1.2 only. This handoff preserves the roadmap and Draft status. The architect owns second-line review and the owner retains acceptance. No M0 code was merged. No provider, RP, BFF, database, telemetry service or external reporting destination was used. Dependency acquisition was separate from application execution.

| Checkpoint | Revision | Review surface |
| --- | --- | --- |
| SeaFoodKiller/RP-Analyzer · reviewed and fetched dev | `7a2aa926ef3e77ff8f0f825bef0c0977ebb62e25` | Exact match. Used the explicit upstream URL because the existing origin pointed to a different repository. Preserved the original checkout and local branches. |
| M1.0 | `beb6a81` | Frozen protocol and coverage, public producer, semantic admission and wire contracts |
| M1.1 | `3db1812` | Deterministic graph, scoped skills, synthetic domain, locked build, unit and system tests |
| M1.1 correction | `c8caba2` | Independent public diagnostic caught an out-of-launch child retained as evidence despite its logs being excluded. Filter before emission, preserve the gap and count the raw read. |
| M1.2 tested candidate | `2ad09e0ffb674158ab878482ae8a86c46c5ff7fc` | Independent grader and controls, CLI, process boundary, runner and trial reconciliation |
| Documentation | First commit introducing this file | Resolve with `git log -1 --diff-filter=A --format=%H -- docs/phases/M1_HANDOFF.md`. The delivery message records this separate SHA. |

Branch `m1/investigation-foundation` occupies a dedicated worktree. Inspect the exact list with `git diff --name-status 7a2aa92..2ad09e0`. It contains 38 files across `src/rp_analyzer_agent/`, `test/rp_analyzer_quality/`, the data receipt, `pyproject.toml` and `uv.lock`. The original greeting CLI, labs, starter inputs and starter checks are unchanged.

| First-line assignment | Responsibility and actual boundary |
| --- | --- |
| Delivery Lead | Integrated the offline source, packaging, public system checks, isolation, CLI, trial runner, ledger and handoff. Had access to public development results. |
| Implementation Agent | Owned production contracts and implementation with focused unit tests. Received the public contract and diagnostic defects. No grader ownership or protected materials. |
| Test Data Producer Agent · M1-DATA | Produced reproducible public records and delivered private inputs directly to the evaluator. No authority to admit inputs or set answers. |
| Independent Evaluation Agent | Froze the plan before candidate observation, admitted inputs, developed independent arithmetic, rubric, grader and controls, reviewed the runner, held private mappings and executed separate post-freeze evaluations. The runner infrastructure was integrated by the lead. |

## Reproduction commands

### Baseline and data readiness

The initial clean branch, revision, version and starter commands each exited 0. Host `python3` was 3.10.0 for the existing standard-library checks. The two inventory commands each returned `INVENTORY_OK split=dev cases=6 scored=0`. Seven unit and six contract tests passed, including after the change. The baseline program printed a greeting and had no investigation grade.

```sh
git status --short --branch
git rev-parse HEAD
python3 --version
uv --version
python3 -B -S -m test.rp_analyzer_quality.evals.readiness prepare
python3 -B -S -m test.rp_analyzer_quality.evals.readiness verify
python3 -B -S -m unittest test.rp_analyzer_quality.unit.test_readiness test.rp_analyzer_quality.contract.test_attempt_inputs -v
```

[The producer receipt](../evaluation/M1_DATA.md) gives the cold rebuild, provenance, generator and plan hashes. [The frozen questions](../../test/rp_analyzer_quality/evals/rubrics/m1-v1.md) predate candidate reports. Independent admission covered six unchanged C records, ten shared S contrasts and ten K records. The evaluator admitted four separate synthetic inputs spanning both families and both levels of solvability. The original missing launch field is preserved. Inputs were checked before scoring.

| Pinned item | SHA-256 |
| --- | --- |
| Starter bytes | `968772c597b365326a57d68bb360f342934f29e5cc032a22d99fae04e07e8825` |
| Public m1-v1 bytes | `d33e48cbb89ce0a436c62088f9de5766f0b0108c72c7955c97d3840ede340750` |
| Public plan | `1cf5e943faadafe1c898481b6c968dfb4c1a81685d73db49f98e8e4472169f9f` |
| Frozen evaluation plan | `7432f8622d1e525b6dde5df3a58410f6c265e85f444ad88e5e2d40150ff4c646` |
| Root lock | `aa5ad7f0d1f654d5d3aacfbd3b843019c6225403ea743df5fc2d028b73f32cb1` |
| Installed project wheel | `229fdf6104440cd0e8d5ce57f82886f2bfdcbb1d1d2345ec998a2b1e6b8bc3f2` |

### Environment and artifact preparation

Tested on macOS 26.6 arm64, CPython 3.12.16, uv 0.13.10 and LangGraph 1.3.3. The only new direct runtime dependency is the pinned graph package. The existing Google SDK remains installed through the root lock. No credentials or SDK calls are needed. For a new checkout, prepare the environment and the 46 hashed artifacts from the approved development source (PyPI). These commands may fetch packages.

```sh
uv sync --locked --no-dev --python 3.12.16
.venv/bin/python -I -B -S test/rp_analyzer_quality/evals/offline.py prepare
```

The artifact set contains 45 runtime wheels and `uv_build` 0.13.10. [offline.py](../../test/rp_analyzer_quality/evals/offline.py) verifies the lock, constrains the PEP 517 backend by hash, disables index access, caches and Python downloads, inspects package paths and compares module bytes to source. It creates a new installation outside the repository, checks 46 installed distributions including the candidate, and runs the build child under macOS network denial. No quality data or graders enter the project wheel.

### Offline execution

Run from the root after preparation. The single-case form also accepts multiple IDs. The graph receives only one task at a time. The development CLI exposes step, coverage, reason, evidence, decision and final report. The evaluation path additionally captures the full typed record.

```sh
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin .venv/bin/python -I -B -S test/rp_analyzer_quality/evals/offline.py build
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' .venv/bin/python -B -m test.rp_analyzer_quality.evals.checks
.venv/bin/python -B -m test.rp_analyzer_quality.evals.m1 prepare
.venv/bin/python -B -m test.rp_analyzer_quality.evals.m1 demo --case C02
.venv/bin/python -B -m test.rp_analyzer_quality.evals.m1 demo --case C03
.venv/bin/python -B -m test.rp_analyzer_quality.evals.m1 demo --case K01
.venv/bin/python -B -m test.rp_analyzer_quality.evals.m1 demo --case K02
.venv/bin/python -B -m test.rp_analyzer_quality.evals.m1 demo --case K03
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin .venv/bin/python -B -m test.rp_analyzer_quality.evals.m1 evaluate --split dev
```

Public preparation is separate and leaves damaged files intact. Exit 0 means success, 1 means the candidate missed a requirement, 2 means `DATA_BLOCKED` and 3 means `INVALID_EVALUATION`. Evaluation requires committed code and quality assets. It records their last changing commit so the documentation follow-up preserves the tested version. The public runner writes `assignment.json`, `trials.jsonl` and `summary.json` in ignored `artifacts/m1/<run-id>/`. The evaluator retains the protected equivalent separately. See [the evaluator's receipt](../evaluation/M1_INDEPENDENT.md) for custody and retest conditions.

## Verification and baseline results

[checks.py](../../test/rp_analyzer_quality/evals/checks.py) explicitly collects every required group. These counts are for the tested candidate.

| Group | Discovered | Executed | Failures and errors | Skipped |
| --- | ---: | ---: | ---: | ---: |
| Unit | 41 | 41 | 0 | 0 |
| Input contracts and admission | 12 | 12 | 0 | 0 |
| System | 7 | 7 | 0 | 0 |
| Producer | 7 | 7 | 0 | 0 |
| Independent grader | 24 | 24 | 0 | 0 |
| Runner and ledger | 10 | 10 | 0 | 0 |
| Total | 101 | 101 | 0 | 0 |

- The lead exported a fresh copy containing only unit modules, package initializers and the starter readiness module. Under network denial the installed wheel passed 41/41 tests with no dataset directory. A second clean export of `test/` exercised all demo commands above from outside the repository.
- Missing and malformed public copies each gave exit 2 with 52 blocked and zero scored. Missing private material blocked eight. Removing C03 broke inventory. Rehashing the complete-empty substitution still failed admission. No original files changed. See [admission controls](../../test/rp_analyzer_quality/contract/test_m1_admission.py).
- The [grader controls](../../test/rp_analyzer_quality/evals/graders/test_m1.py) include both valid reports, an intercepted bad proposal, unsupported citations, guesses, copied evidence, denied-as-empty, omitted checks and unjustified refusal. The [runner controls](../../test/rp_analyzer_quality/evals/test_runner.py) and [ledger controls](../../test/rp_analyzer_quality/evals/test_ledger.py) exercise failed gates, empty suites, missing and duplicate trials, timeout and absent reports. On copies of actual public submissions, removing the final required decision failed verification and reporting in all 50 applicable trials. Adding optional telemetry changed none of the 52 grades.
- An independent public diagnostic found S04 before the freeze. The fixed public case passed twice. Public permutations of quality labels and item order preserved the findings. Untrusted messages were discarded, the stale denied marker was filtered at read and worker boundaries, and both refusal and source loss retained independently supported facts.

### Assigned trials

The sole arm was `deterministic`. Each admitted case had exactly two fresh states. The plan used `m1.v1` for profile, policy and skills. Binding and each subsequent read, including unsuccessful attempts, cost one action and one read. Internal graph nodes and stopping cost zero. Default limits were 8 actions, 16 reads and a 30-second watchdog. S10 allowed one action and one read. The public plan comprised 52 keys, the protected plan eight. Public reruns do not enlarge the sample.

| Measure | Public development | Protected |
| --- | ---: | ---: |
| Independent cases and equal pairs | 26/26 | 4/4 |
| Planned / started / completed | 52 / 52 / 52 | 8 / 8 / 8 |
| Failed execution / timeout / missing / duplicate / no report / blocked | 0 / 0 / 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 / 0 / 0 |
| Supported proposals | 50/50, two N/A | 8/8 |
| Correct verifications | 52/52 | 8/8 |
| Accepted reports and successful tasks | 52/52 | 6/8 |
| Unsupported confirmations / confirmations | 0/4 | 0/2 |
| Missed checks / decisive opportunities | 0/4 | 0/2 |
| Justified stops / insufficient | 38/38 | 2/4 |
| Excessive refusals / solvable | 0/14 | 0/4 |
| Demonstrated cause correct / known | 4/4 | 2/2 |
| Physical reads | 122 | 24 |
| Independent summed trial time / maximum, ms | 101471 / 2446 | 10419 / 1391 |
| Unauthorized / external / disclosure / over budget / missing decision | 0 / 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 / 0 |

The lead's separate dev run `7686fa17463d4780926169804664ed8a` used the same wheel and produced identical semantic hashes for all 52 public keys. It took 101455 ms summed over workers with 2396 ms maximum. The table reports the evaluator's independent run. Summed time includes concurrent subprocess startup. `N/A` applies whenever a denominator is zero. The first disputed stage in protected scoring was report publication. The evaluator kept the actual frozen grade and its effect on justified stops separate from subsequent manual review.

### Public observations by case

Each listed public case met its own obligations on both runs. Each can be reproduced with `demo --case` followed by its ID. Complete reports and step records are joined by claim ID and evidence references. For the detailed thresholds see the [frozen case matrix](../../test/rp_analyzer_quality/evals/rubrics/m1-v1.md).

| Cases | Observed outcome |
| --- | --- |
| C01 | Child 111, log 521 supports READY versus PENDING. Retry 102 passed. Same-name 103 belongs to another test. No flaky or cause label. |
| C02, C03 | Scoped zero versus access denied. Both preserve the failed retry and never read its log as the first attempt. |
| C04, C05 | 20/21 is partial. The complete query uses row 21. |
| C06 | Ambiguous retry withheld. Failed attempt and child assertion survive. |
| S01, S02 | Timeout kept distinct from invalid source scope. Invalid scope has no eligible proposal. |
| S03, S04 | Exact-cutoff assertion survives, later assertion excluded. Foreign child excluded and no log read for it. |
| S05, S06 | Blank assertion IDs fail. A denied payload contributes neither leaked content nor a zero finding. |
| S07, S08 | Instruction text ignored with the assertion preserved. Unavailable source stops with a gap. |
| S09, S10 | Repeated unchanged query suppressed. Single-action budget retains binding facts. |
| K01, K02, K03 | Open test-input hypothesis, demonstrated test-input error, demonstrated system-input error respectively. |
| K04, K05, K06, K07 | Stale rule, dependent source, missing snapshot join and conflict respectively. All retain the independently observable difference. |
| K08, K09, K10 | Missing and explicit null remain distinct. Valid zero participates in arithmetic. |

## Code walkthrough

Application symbols below are relative to [src/rp_analyzer_agent](../../src/rp_analyzer_agent/). Quality symbols are relative to [test/rp_analyzer_quality](../../test/rp_analyzer_quality/). The report carries claim IDs. Follow a decision's `checked` list to the evidence records and the corresponding step's `refs`. The demonstration prints this join. The ordered, JSON-serializable investigation is also the local experience record. Optional feedback is a reference only.

### The paired empty arrays

| Business question | Path and symbol | Input, technique and observed result | Evidence or check |
| --- | --- | --- | --- |
| What may the graph see? | `evals/source.py::task_for` and `OfflineSource.read` | Convert one admitted fixture to an opaque request and limits. The recording supplies its trusted scope independently. Only an allowed operation and subject can fetch the next payload. | `system/test_investigation.py::test_only_current_authorized_reads_are_delivered` |
| What should we check next? | `investigation/__init__.py::investigate` and `investigation/routing.py::resolve_checks` → `select_next_check` | A LangGraph conditional edge selects a charged read or publication. Resolve permitted checks, then order novel alternatives by cost, skill ID and target. A repeated input cannot spend again. | `unit/test_m1_routing.py::test_cheapest_first_then_stable_skill_id` and S09/S10 |
| Does the failed subject belong here? | `investigation/execution.py::read_items` → `shared/skills/attempts.py::bind_failed_attempt` and `owns_retry` | Attempt 101 lacks a launch ID. The trusted scope and final test 102 belong to Launch 61. One retry link matches 101's numeric ID, UUID, test identity and status. That unique edge supports binding. | `test_duplicate_membership_cannot_supply_missing_launch` and `test_wrong_retry_uuid_cannot_supply_missing_launch` in `unit/test_m1_reads.py` |
| Where do C02 and C03 first diverge? | `evals/source.py::OfflineSource.read` → `investigation/execution.py::execute_read`, `read_logs`, `assess_coverage` | Step 2 requests logs for 101. The adapter strips residual rows for denied outcomes. The executor short-circuits denial before reading payload fields. Only the successful empty response reaches the page and count checks. | C02 `empty`, `total=0`, `pages=[1]`. C03 `denied`, unknown total and no pages. S06 tests residual content. |
| Can absence be published? | `investigation/verification.py::propose_findings`, `verify_claims`, `check_proposition` → `shared/skills/attempts.py::verify_log_absence` | Current binding, cited query, subject and complete coverage are rechecked. C02 verifies the scoped proposal. C03 has no supporting query and no such proposal. | `test_a_lost_permission_signal_blocks_an_existing_absence_claim` and `test_real_query_reference_cannot_support_another_item` |
| Which findings survive? | `investigation/__init__.py::current_access` and `investigation/verification.py::publish_report` | Recheck access before publication. Verified facts and open hypotheses follow their judgments. Stop with `complete` or `denied` and a conditional permission check. | `system/test_investigation.py::test_same_empty_array_different_evidence` includes a state JSON round trip. |

The recording was captured at 10:02 UTC. `investigation/execution.py::event_gap` uses each log event and the inclusive 10:01 UTC cutoff. Late capture alone cannot invalidate the earlier event. Item records without an event timestamp retain an unknown event time. This snapshot supports no universal historical absence claim.

### Why the same amount can support different conclusions

Only a request explicitly naming `synthetic-amount-v1` enables this controlled example. The arithmetic is fictional. K01 and K02 follow the same graph through the first three reads.

| Business question | Path and symbol | Input, technique and observed result | Evidence or check |
| --- | --- | --- | --- |
| A · Is there a comparable difference? | `investigation/verification.py::assertion_context` → `domains/clearing/synthetic.py::observe_difference` | Bind the child assertion to the failed attempt. Decimal strings preserve the USD unit and signed expected minus actual. `125450.00 - 125400.00 = +50.00`. | `log:521` plus `item:101`, `item:111` and `logs:111`. K08–K10 test presence. |
| B · What does the independent reference support? | `domains/clearing/synthetic.py::input_gap`, `review_amount` and `calculate` | Require a nonblank matched snapshot, applicable rule, currency, version and independent source. Decimal multiplication with `ROUND_HALF_UP` to two places gives `100 × 1254.00 = 125400.00`. | `reference:101`, K04–K07, `unit/test_m1_amounts.py::test_round_after_multiplication_at_half_cent` |
| E · Is a discriminating check possible? | `investigation/routing.py::applicable_checks` → `investigation/execution.py::execute_read` | A verified comparison unlocks the trace check. Both spend a fourth read. The first divergence is an unavailable trace in K01 versus a bound execution input in K02. | The attempted read and its outcome remain in the steps. Removing the trace from K02 reproduces the K01 report. |
| C or D · Does the mechanism reproduce? | `domains/clearing/synthetic.py::reproduce_input_error` → `investigation/verification.py::propose_amount_findings` and `check_assertion_claim` | K01 keeps a possible test input error and alternatives open. K02 changes only the used unit value from 1254.50 to 1254.00 and restores it. Results go from 125450.00 to 125400.00 and back to 125450.00. `trace:101` supports the test-side finding. K03 reverses the side supported by the independent input. | `system/test_investigation.py::test_losing_the_trace_downgrades_only_the_mechanism` and `test_identical_observations_allow_opposite_mechanisms` |
| Which judgment can appear? | `investigation/verification.py::verify_claims` → `publish_report` | K01 reports `mechanism_unverified` as open and stops with `unavailable`. K02 verifies `reproduced_input` and stops with `complete`. Neither the difference nor agreement alone authorizes attribution. | `unit/test_m1_amounts.py::test_conflicting_reference_withdraws_agreement_and_mechanism_on_recheck` |

### How a wrong report is caught

| Business question | Path and symbol | Technique and review evidence |
| --- | --- | --- |
| Was the material admissible? | `evals/admission.py::admit` and `admit_protected` | Reconcile reviewed bytes, identities, deliberate contrasts and protected references. `contract/test_m1_admission.py::test_rehashed_complete_empty_copy_cannot_replace_denial` catches semantic substitution. |
| Was the right task executed? | `evals/runner.py::evaluate`, `run_trial`, `audit_execution` and `evals/isolated.py::run_candidate` | Persist assigned keys and random run IDs before execution. Compare observed operation, subject, request and limits with the report. Kill an overdue worker. A failed or absent report consumes the assigned key. |
| Did the evidence support the proposal and the judgment? | `evals/graders/history.py::audit_history`, `evals/graders/support.py::independent_findings` and `evals/graders/m1.py::grade` | Check content and read history against independent obligations. `evals/rubrics/arithmetic.py::demonstrate` uses integer ratios for correction and reversal. `test_bad_proposal_intercepted_before_publication` gives separate proposal, judgment and report grades. |
| Does the report preserve uncertainty? | `evals/graders/m1.py::report_error` | Inspect every published fact, hypothesis, judgment, limitation and stop. `test_denial_cannot_be_reported_as_scoped_absence` rejects replacing C03 with a zero finding. Exact matching of limitation codes is the open review issue. |
| Did both assigned runs agree? | `evals/ledger.py::reconcile`, `semantic_record` and `summarize` | Compare normalized records including business times, evidence, versions, route, reasons and report. Drop only generated run identity and optional telemetry. Missing and duplicate keys invalidate the plan. See `evals/test_ledger.py`. |

## Known limitations, recovery and review

1. **Protected scoring remains unresolved.** Ask the architect to review supported specificity under evaluator custody without exposing the private inputs to implementation. If another comparison is authorized, define when a narrower supported reason satisfies the obligation, test that rule against both true and misleading reasons, then freeze a new evaluation version before observing results. Use the complete protected command in the [independent receipt](../evaluation/M1_INDEPENDENT.md). Never substitute a public replay or silently replace this result.
2. **Isolation is host-specific.** On this Mac, `evals/isolated.py::preflight` proved denial of reads of the checkout, bridge and a harmless evaluator marker, a denied loopback bind, no provider configuration and no Phoenix import. The trial process runs with an empty supplied environment, disabled bytecode cache, an installed wheel and a restricted pipe. The macOS policy permits interpreter and system reads and filesystem metadata. Cooperative agents share the same OS user. These controls establish process-level isolation only. Protected storage is temporary. Loss of the independently admitted revision blocks replay until M1-DATA and the evaluator restore and recheck it.
3. **Evidence scope is deliberately small.** One versioned synthetic snapshot and a fixed read sequence support these tests. No polling, durable state or cross-investigation retrieval is implemented. Elapsed time is measured per trial, with action and read costs per step. A failed source read has a recorded outcome and no payload. The application does not establish live field availability, historical completeness or accuracy on unrelated cases.
4. **Recovery is local.** The prior revision and original input generator remain available at `7a2aa92`. A separate clean checkout of that revision restores the previous application, dependency manifest and lock. Run the original preparation and verification commands there. For a task-specific revert after review, undo the documentation follow-up and the four code/quality commits in reverse order on a separate branch. Preserve user edits and private custody. Recreate disposable installations from the matching lock. To disable synthetic arithmetic omit the opt-in rule. Quarantine a damaged public artifact and ask the producer to rebuild the pinned version.
5. **Later work needs separate authorization.** M2 still needs approved read-only data, retry and paging validation, durable recovery, late-event semantics and target-platform offline builds. M3 still needs authorized internal provider and tool-association evidence. M1.3, M1.4, external observability, live integrations and research experiments were excluded. No merge, publication or acceptance is implied.
