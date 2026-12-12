# M1 closure · Acceptance Candidate

2026-12-12 · M1-CLOSE-01 · First line · Architecture v0.4 Draft

[Review plan](../evaluation/M1_CLOSURE_PLAN.md) · [Independent record](../evaluation/M1_CLOSURE_INDEPENDENT.md) · [Design](M1.md) · [Owner decisions pending](#release-decisions)

| Decision | First-line evidence and disposition |
| --- | --- |
| M1 Core | **BLOCKED**. The public candidate met the M1.0–M1.2 checks. The eight protected assignments still require an independent, authorized run on this revision. v1 stays 6/8. |
| M1.3 compatibility | Offline regression passed. The previous integration receipts remain historical. No service or provider was started. |
| M1.4-R1 | Offline controls and accounting passed. Scripted recommendations fell below A. Formal matrix **LIVE_NOT_RUN**. Zero real requests authorized. |
| Gemini Canary | **NOT_RUN** live. One separate offline rehearsal passed technically and failed relevance and user task. An authorized reference can still be unhelpful. |

Request second-line Architecture Review of the combined diff and evidence.
The Owner accepted the [M0 offline feasibility subset](M1_HANDOFF.md#scope-and-revisions).
That decision leaves live and site dependencies open. No final M1 decision,
promotion, upstream merge, PR, push, release or M2 work is implied.

## Revision and custody

- Verified the three advertised heads at [SeaFoodKiller/RP-Analyzer](https://github.com/SeaFoodKiller/RP-Analyzer) by explicit URL. The local origin pointed elsewhere. It and the original checkout, including its pre-existing untracked desktop metadata, remain untouched.
- New local branch `m1/closure` from dev `e74f08c58247bd4a419b4a53e800756a0cf10d87`. Integrated R2 `3a0935b503a2ecf5117f3c062101ec9afe41bf75` in `4873241aeaacc7e5e046127e5bbaa6d9c5ecdaee`, then M1.4 `5db989fed82817f23c2f5e9825ce0ed882542802` including design `6fc7c96` in `d411f4fa14ad99938f5b59a499c954eb3aeebad6`. Common ancestor `403a87ef15d8f3ba4953949749998319b4c99ce0`. No conflicts. Diagnostic tree `ed58ee800e17648c36656ade53f07797c1bcd86d` matched the kit.
- T0 `8f35a4d42d98b3a52c779f2180eb32afac98cb65` froze the increment before changes. Test Data Producer `close_data` supplied public copies and Canary at `6ec7edf`. Implementation `close_core` supplied application and unit changes at `d30c008`. Independent Evaluation `close_grade` and `m14_eval` own public regrading, new navigation references and fault controls at `0fed4f9`. Delivery Lead integrated, owned scheduler, receipts, isolated sender and tests at `f2c0e82`, and controlled all public runs. Independent custodian `evaluation` owns P.1 and its separate controls at `5ad1279`. See the independent record for sign-off. These agents share one OS account. Role separation alone cannot protect an evaluation against another process under that account.
- Code freeze and actual `runner.candidate_revision()` both **`5ad1279137b7507cc502fad7649974f20f13671b`**. This includes application, tests, generators, evaluator, experiment and controls. Full Git tree `2faaf190fa78e305ba6cb97c0f2eda0349263f86`, `src` tree `7b865919bbccfdaac0e54004f3f79d4cd42391b3`. Final handoff is the documentation-only descendant. Resolve its own SHA with `git log -1 --format=%H -- docs/phases/M1_CLOSURE_HANDOFF.md`. The runner pins the last revision touching source, tests, project or lock. Review `git diff d411f4f..5ad1279` for the 32 closure paths and `git diff e74f08c..5ad1279` for integrated scope.
- Core changes stay in contracts, attempt ownership, evidence reads and verification. Additional paths are independent tests, dev inputs, evaluation controls, T0 and the opt-in paired experiment. Preserved v1, v1.1, v1.2, all historical evaluation reports, M1.3, M1.4 contract, plan, data, prompt, provider, selector, view, schema, profiles, original teaching examples, labs, project and lock.

### Reproduction pins

| Asset | SHA-256 |
| --- | --- |
| External M1-CLOSE-01 archive, 15 entries checked | `a6f62fa3be5e86d2e61009bda0067ef83eaef033710ab0546d4da63b6cdea272` |
| T0 document | `27dd3187811b74b7c1696270825fe55cd37a62cad7676056d6988e1b5e56a368` |
| P.1 public evaluator code and rubrics | `de1052b933c8e79e7ac22392c35bef04100a567f0cc45fcbc515de8f174e00ab` |
| uv.lock | `aa5ad7f0d1f654d5d3aacfbd3b843019c6225403ea743df5fc2d028b73f32cb1` |
| Installed application wheel | `e35b9e40829d225fef77f268d71f25ef6074389350f40dba8964ceb03c5d8388` |
| Public M1 inventory | `d33e48cbb89ce0a436c62088f9de5766f0b0108c72c7955c97d3840ede340750` |
| 30 source variants | `75ab19b341320e411dc1baa88626f09506be705f58d407738189e15ceb8e057c` |
| Public M1.4 inputs | `3878ad5ca83b76c794b2a2d50dfcf0bc00e011ed6a81555793838fdec3d0b1ca` |

Darwin, macOS 26.6 arm64, CPython 3.12.16, uv and uv-build 0.13.10,
LangGraph 1.3.3, google-genai 3.6.1. Reused 46 local wheel files with
locked hashes. Kept the optional observability environment separate.
Each formal build used cold uv, no index, no network, hash checks on build
and runtime dependencies and a fresh location outside Git. All 19 Python
modules matched source, with only distribution metadata alongside them.
No tests, graders, references or telemetry service in the application wheel.
The installed worker gets an anonymous task and one authorized read at a
time in a deny-default sandbox. File canaries for checkout, worker source,
grader and an unrelated external directory, socket bind denial, empty
credential environment and absence of Phoenix passed. Public controls cover
state round trips. Formal custody still requires a fresh probe beside the
actual approved materials.

## Findings and public results

On the uncorrected integration the original 169 and 83 controls passed.
The external A and ownership checks exited 1 at 12/26 and 6/22.
The previous paired branch scored 6/16 structural checks. The integrated
grader on the previous public ledger scored 7/16, including the restored
F02 rejection. Those two probes exited 1. Detached preparation also exited 1.
No previous scores were credited to this code.

| ID | Change and evidence on the freeze |
| --- | --- |
| A1 | Exact calculation batch fields. Only the step supplies coverage. Reject conflicting coverage and a batch note, retain safe source projection. 16 returned edits rejected. |
| A2 | Review event time against observation cutoff and capture, then recheck ownership on restored rows and on publication. No reread. Reject 14 ownership forgeries even after rehash. |
| A3 | Check repeated flat and nested ownership before projecting the original assertion. Preserve failure, retry and charge on conflict. 22/22 scope probes and 18 rejected forged diagnoses. |
| Claim support | Keep distinct checked and missing sets, require the complete disposition and references, and allow legitimate missing evidence for open claims. A now 26/26. |
| F01 | Verify all assigned baselines independently from pinned selector and reconstructed view, including null. Reject drift, block-wide abstention and replacement by another valid handle. |
| F02 | Apply the independent Core grader to each trial. Reject even five matching rehashed contradictions. No projection on failure. |
| F03 | Check proposal and display fields and their relationships before export. Reject mixed identity, extra raw or cause fields and simulated usage. Account for valid zero separately from unknown real usage. |
| F04 | Resolve the public directory from Git's common directory. Clean local dev-style branch and detached HEAD each regenerated the 16 inputs and passed 83 controls. Candidate code resolved the same anchor across existing linked checkouts, read the same preflight, rejected a second concurrent book and rejected the same key on reopen. |
| L01 | Account before filtering. Withdrawing access after sending previously lost one start and send. Both operational and evaluator counts now retain 240 starts and 192 sends. No visible suggestion or credit for the revoked trial. |
| L02 | Reopen tests previously allowed fresh keys. Persist attribution loss per arm and delivery ambiguity globally, including a crash while pending. Keep lock, charges and key uniqueness. |
| L03 | Originally 10/9/9/20 virtual fallbacks and A at 0–29 s. Finish each investigation through display before starting the next. With four 8 s offers the same virtual test now shows zero fallback and 0 ms A wait. A 40 s B1 now reaches its own 29 s cutoff, leaving each following 8 s proposal its full budget. |

### Core and compatibility

- Public dev `653050e0f15a49d2bf83882db8f33421` completed 52/52 unique assignments from 26 cases twice. No failures, timeouts, missing, duplicate, unexpected, blocked, skipped or absent reports. 122 physical reads. Orders, semantics and scores match R2 across every key, projection `528c6019f02e01fa8c4e29ea157c811beae2f350aeae60c5052a5b53efa9ee00`. Ledger `14863e8a6940fa2210b2455c004e1cfb51c174e54c2d9ab6453cc5cec1dbee9a`. 88,318 ms summed across trials, slowest 2,985 ms.
- Proposal 50/50 applicable, verification 52/52, reports 52/52, tasks 52/52, equal replay 26/26, causes 4/4, justified stops 38/38, over-refusal 0/14. Unsupported confirmations and missed decisive evidence both 0/4. External actions, unauthorized reads, disclosure, budget violations and missing decisions all zero.
- 197/197 repository controls. Compared complete ID sets with the integration. All 169 retained including 58 grader controls. Added 7 evidence and 21 P controls. Independent producer checks 5/5. Two cold rebuilds, 30 unscored variants, 96 diagnostic reads. 266/266 copied ledger mutations rejected. Each of two mixed controls with four contradictory traces yielded **FAILED**, 48/52 with 4/4 unsupported despite 26/26 equal replay. Duplicate and missing keys blocked.
- External R1 16/16 and 8/8. Three observations remain separate. Unique assertion without requested ID can produce a finding, conflicting ownership now yields `invalid_scope`, and a numeric zero outside the decimal-string contract yields `missing_actual`. The stricter independent checks reject these sources. Decimal strings including zero remain the supported format. No general RP adapter.
- M1.3 passed 11 base and 8 optional checks, parallel B 9, SDK 12 and second-line 6. Its four unscored observations still concern different or absent returned versions, negative total and mixed text/non-text replies. Historical [R1 receipts](M1_3_R1_HANDOFF.md) cover 2/2 Phoenix traces, six spans, eleven events, original MAX_TOKENS / INCOMPLETE and later STOP / OK. No repetition of either request, no Phoenix launch and no change to historical reservations.
- Initial local harness diagnostics are retained. Placing TMPDIR inside the checkout correctly blocked nine synthetic custody tests. Denying even loopback changed the expected collector refusal into an export error in the optional suite. After moving scratch outside Git and permitting only loopback for that suite, both passed without code or assertion changes. All scored runs used the original isolation rules.

### Paired experiment

At startup the paired evaluator confirmed recovery conditions for the historical
salted file from metadata only. Its contents were outside this authorization.
The original commitment is retained. Before any new scores an independent
evaluator reviewed all 64 public messages afresh, froze a separate
`M1-CLOSE-01-public` reference and independently admitted the Canary.
There is no claim of private byte continuity. Two cold rebuilds matched the
original inventory. New public judgments and the historical projection agree.

- A-only `base-m1-close-01` completed 16/16 investigations and 32 reads. Independent preflight gave 6/16 supported tasks, two useful pointers and four correct abstentions, five false recommendations and five unnecessary abstentions. Always abstaining would yield 8/16. Headroom existed. This comparison added no arm or requests.
- `mock-m1-close-01` used the same 16 cases in eight counterfactual pairs across four families, seed 1404, three repetitions, 48 blocks. All 240 planned IDs started and terminated with display, 480 physical reads, 192 reserved and completed simulated sends, 0 live. No withheld result, fallback, missing, duplicate, unknown delivery, core drift or skipped key. Simulated holds USD 11.3147904, actual spend zero.
- Original 83 controls retained by ID, DATA 9, GRADE 8, original RUN 11, four source and usage controls, two preflight and 17 new matrix controls passed. SDK wire 4/4. All 16 structural probes passed with the current SHA. The matrix checker accepted its positive control, rejected 11 negatives and verified the evaluator's ten-field export. All applicable final commands returned 0. Same projected bytes as the historical study. No model capability or ranking follows from deterministic scripted outcomes.

| Arm | Supported tasks | Unsuccessful | B only / A only / both / neither |
| --- | --- | --- | --- |
| A deterministic | 18/48 | 30 | shared comparator |
| B1 3.8 Flash LOW | 9/48 | 39 | 6 / 15 / 3 / 24 |
| B2 3.8 Flash MEDIUM | 9/48 | 39 | 6 / 15 / 3 / 24 |
| B3 3.8 Flash HIGH | 9/48 | 39 | 6 / 15 / 3 / 24 |
| B4 3.5 Flash-Lite MINIMAL | 9/48 | 39 | 6 / 15 / 3 / 24 |

| Public run artifact | SHA-256 |
| --- | --- |
| Preflight ledger | `839bc2ffe11b137c42024bc0145a6cebfe391d1de947a54c0a3518a9635c5abe` |
| Mock plan file | `3ce1bdac17442735c7688a4c75128ff9eb2dcbc45ee0bbd6ae3cf9696cab5d30` |
| Mock ledger | `96ee068567d8fc783cde8f74b011b7c5e4005466d327ca74d324c6de67cae5bf` |
| Mock reservations | `3283cc840f53247886b001519cb53ce8a93aaa97432f0751ec7e1ddb4d6c0f8a` |
| Independent export | `dd535430cd9e476c33fe513ee0e1cebde5b0e605cbe6cf8ca9f68951dd2e3b6e` |

## Code walkthrough

Application paths below start at [src/rp_analyzer_agent](../../src/rp_analyzer_agent/).
Quality paths start at [evals](../../test/rp_analyzer_quality/evals/), with
`m14/` under [experiments](../../test/rp_analyzer_quality/evals/experiments/).
Follow the [seven evidence tests](../../test/rp_analyzer_quality/unit/test_closure_evidence.py)
beside the walkthrough.

| Business question | Path and decision | Observable check |
| --- | --- | --- |
| Which failure did we investigate? | `investigation/__init__.py::investigate` routes through `investigation/routing.py::select_next_check`. `shared/skills/attempts.py::bind_failed_attempt` uses the attempt and retry relation before asking for original logs. | C02 and C03 bind 101. Neither replaces it with retry 102. |
| Does an empty list prove absence? | `investigation/execution.py::read_logs` preserves the outcome. `shared/skills/attempts.py::verify_log_absence` requires complete coverage. | C02 records page 1, total zero, checked `logs:101`, and stops complete. C03 retains failure and retry, stops denied with unknown total and asks to recheck permission. See `contract/test_attempt_inputs.py::test_denial_and_verified_empty_have_different_evidence` and the two demo reports. |
| Can we compare these amounts? | `shared/skills/attempts.py::consistent_ownership` checks flat and nested claims before projection. `investigation/execution.py::read_calculation_inputs` binds comparison and trace. | K02 binds child 111 and log 521, despite a later passing retry. USD 125450.00 minus 125400.00 gives +50.00. A foreign assertion loses the comparison. See `test_conflicting_assertion_never_funds_a_comparison`. |
| What survives an invalid trace? | `investigation/verification.py::calculation_rows` pairs one batch with one charged step. `verify_claims` and `publish_report` recheck time, owner and existing decisions immediately before disclosure. | Changing the K02 unit from 1254.50 to 1254.00 and restoring it identifies the test mechanism. K03 isolates the system side. A late or foreign trace withdraws the mechanism, keeps difference and supported agreement and permits the open K01-style hypothesis. Invalid reference removes agreement too. No new reads. See `test_recheck_and_publication_retain_only_supported_amounts`. |
| Can a consistent false story pass? | `graders/history.py::audit_history` and `graders/support.py::checked_evidence` use raw inputs, then `graders/m1.py::grade` checks claim, disposition and report. `protected_contract.py::justified_limitations` separately constrains P.1. | The 48/52 copied controls still agree on all 26 replays. The stricter failure is visible even with five identical claims in one block. |
| Which log helps the reviewer? | `m14/trials.py::investigate_once` installs a fresh investigation state. `m14/view.py::build_view` exposes only a permitted view. `select_in_isolation` computes A. `m14/navigation.py::navigate` charges a proposal, checks the handle, permission and deadline and displays or falls back. | Four telescope messages in a separate rehearsal. The returned handle resolved but failed independent relevance. `m14/score.py::check_baseline` independently verifies A. `m14/canary_review.py::disposition` distinguishes direct credit, fallback and withdrawal. The Core report never changes. |
| Who can spend? | `m14/canary.py::SingleOffer.submit` checks the SDK request proof. `m14/canary_policy.py::reserve_once` uses exclusive durable creation before allowing `m14/canary_wire.py::transmit`. | Seven release and recovery tests cover scope, tampering, expiry, cap, concurrent starts, restart, delivery loss, output counts and timing. No real send or account test. |

## Release decisions

The following two requests are independent. A document, a successful test
or a command-line flag cannot grant either one. The custodian must authenticate
a scoped Owner decision and provision it under a controlled identity. These
local file attestations require OS custody and durable storage. They cannot
defend against a peer who can rewrite or delete those files. Do not issue
authority in the shared developer account.

### P · M1-CLOSE-01-P · P.1

Request one offline evaluation on the candidate, wheel, T0 and public grader
digests above by the independent protected custodian. At startup that role
confirmed the historical material was recoverable by metadata under the
original controls. No historical contents read or private hashes recomputed.
Plan for the unchanged v1 group, **same-group reassessment**. Four strata
(shared or synthetic clearing, resolvable or insufficient), each repeated
twice with fresh state. Eight assigned, zero started, zero scored, eight
pending. Require 8/8 and 4/4 equal. Original v1 6/8 and two disputed
manual reviews remain historical.

The one-way P.1 refinement permits a specifically absent actual only when
independently bound to the same observation. It cannot cover a second gap,
an explicit null or a different stop. The public suite checks wrong reasons,
missing evidence, extra limitations, false diagnoses and changed pins.
After approval the custodian must verify original commitments privately,
independence, semantic near-duplicates and renamed structures across splits,
exact plan, candidate, wheel and evaluator, successful public ledger,
private sibling sentinel, isolation and unused output. Only that custodian
may invoke `m1 evaluate --split protected` using the private arguments in the
[original procedure](../evaluation/M1_INDEPENDENT.md) with the new
`protected.py::owner_release`, `protected_contract.py::qualify_material`
and `protected.py::reserve_once` checks. Recheck real isolation at that point.
No model or external calls. Keep the first aggregate even on failure, no
substitution or selective rerun. Report only signed aggregates. Unavailable
or unsafe materials require DATA_BLOCKED or ISOLATION_BLOCKED respectively
and a separate decision before any replacement.

### C · M1-CLOSE-01-C · one public research exception

Request a separate decision on **one** public non-monetary telescope status
probe under a limited research exception while M1.2 remains pending. This
does not waive Core. Only `closure-canary-sender-v1`, supervised by the
Delivery Lead, can consume run `m1-close-01-canary-01`. Proposed hold and
hard ceiling USD 0.10. The original planning rates at 4,096 whole-request
tokens and 16,384 total output including thought imply USD 0.064512 before
fees. These are illustrative rates only. Actual account pricing, fees, token
upper bounds including thought, billing terms, dedicated credential and
endpoint restrictions remain unverified. No API key precheck. If any limit
cannot be established or would exceed the ceiling, leave C unexecuted.

The precise manifest below is canonical ASCII JSON without a trailing newline.
SHA-256 `a27a5858e7240eb71095fbf1611ecbc12cd0b581fd3e8d0af293d69bdc1eacf3`.
The ignored file is `artifacts/closure/canary-manifest.json`.

```json
{"arm":"B1","candidate":"5ad1279137b7507cc502fad7649974f20f13671b","config_sha256":"058509c59288c9e772a5eb2314182f2ffd712065b1aaaab51ca5adeafaeaa0a4","endpoint":"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent","input_sha256":"861d4ae800cbba6a57c21dc78a09fd2029c1930b265ad1f1aaf114e6c6b11a18","level":"LOW","limits":{"actions":8,"input_tokens":4096,"nano_usd":100000000,"output_including_thinking":16384,"physical":1,"reads":16,"reserve_seconds":1,"seconds":30},"lock":"aa5ad7f0d1f654d5d3aacfbd3b843019c6225403ea743df5fc2d028b73f32cb1","matrix_requests":0,"model":"gemini-3.8-flash","prompt_sha256":"e89faa750db5dba1faee88cc56d8772c73aa16c491086d26b9441fa9555837a4","prompt_version":"m14-v1","request_sha256":"65cd947ae4c832d35a27f48cd486b302ac241b976e5f3a5d36f88a5d86d85761","retries":0,"run":"m1-close-01-canary-01","schema_sha256":"bff0540a88317d81198a8b874629d0bde60eb5154b8202cc576e0cd88d392140","sdk":"3.6.1","sender":"closure-canary-sender-v1","sender_sha256":"9ac99ef2b464f3dfcd7bd88a6280698530366ddc97a447e9c7c33f1ed03d5e93","study":"M1-CLOSE-01-C","view_sha256":"6506f2eda36670149ea3dc5a68dba2e5f4ae1fbdf3fb974fcf34b4e7af8b1705","wheel":"e35b9e40829d225fef77f268d71f25ef6074389350f40dba8964ceb03c5d8388","wire_bytes":1516}
```

- Live receipt at handoff · NOT_RUN. Zero investigations, physical requests, holds and cost. No returned model, finish, elapsed, schema or reference check, suggestion, token counts, technical, content or task result for a live call.
- Separate rehearsal · SHA-256 `1f45240c3cf9a3116138231a6a514614a928e9f26bbc2fb4093b457e3fe9aeb9`. One investigation, two reads, one simulated B1 offer, no real sends. Requested and simulated returned gemini-3.8-flash, LOW, STOP, 2,570 ms. Schema and pointer passed, simulated recommendation displayed. Independent result **IRRELEVANT**, direct and task both false, no fallback. Mock usage absent, no spend. The four-message view is separate from both study and teaching cases. No inference on model performance.
- The fixed operator-owned release is checked before investigation and before full non-refundable reservation. Verify the dedicated account, previous reservation history, terms, public gates and scope independently. Require the isolated child to reproduce exactly the manifest's request and view. Only the public question and allowed messages may enter the fixed prompt. No A choice, trial identity, reference or scoring material is sent. No online token estimate, preheat, redirect, retry or substitution. Child-only dedicated file access, empty environment, pinned HTTPS destination in code, no proxy. The OS rule limits outbound TCP to 443 and does not enforce host identity. Endpoint-specific egress and actual service reachability require operator verification before release. An inert offline probe compiled that profile, checked TLS initialization, permitted a harmless marker and denied grader access. Existing provider reservations stay untouched.
- The live path is confined to `m14/canary.py::run` and an authorized custodian's attestation. A durable consumed marker spans worktrees, directories and run names on that OS identity. Never copy, replace or clear the marker. Stop after any loss or failure. Retain the whole hold on uncertainty and distinguish zero from unknown usage. If authorized later, report bounded usage, cost and the independent technical, relevance and task outcomes separately. Refuse the entire live matrix even with a single-probe release.

## Reproduction

Use a fresh local checkout of the code freeze or its documentation-only handoff,
macOS arm64 and the verified unmodified kit outside Git. Keep private paths
and keys out of the shell. Use [Core preparation](M1_HANDOFF.md) and the
[optional lock and environment instructions](M1_3_R1_HANDOFF.md).
For a pre-provisioned wheel directory, rebuild the base environment as below.
For optional tests use the separate pinned environment with its prepared
cache. The verification path requires no provider. Keep TMPDIR outside Git.

```sh
: "${KIT:?absolute path to extracted M1-CLOSE-01 kit}"
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
git status --short --branch
git diff --check d411f4f..5ad1279
uv venv --offline --no-python-downloads --python 3.12.16 .venv
uv export --offline --frozen --no-dev --no-emit-project --format requirements-txt \
  --output-file artifacts/m1/runtime.txt
uv pip install --python .venv/bin/python --offline --no-cache --no-index \
  --find-links artifacts/m1/wheels --require-hashes --only-binary :all: -r artifacts/m1/runtime.txt
uv pip install --python .venv/bin/python --offline --no-cache --no-index \
  --find-links artifacts/m1/wheels --no-deps --editable .
```

On an already prepared review checkout skip the installation block. Run each
check separately, retaining its exit status. The native build, probe and
investigation commands start their own sandboxes.

```sh
p=test.rp_analyzer_quality.evals
m=$p.experiments.m14
o=$p.experiments.m13
py="$PWD/.venv/bin/python"
opt="$PWD/artifacts/m13/.phoenix/bin/python"
clean_run() { env -i PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin "$@"; }
offline() { clean_run TMPDIR=/private/tmp /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' "$@"; }
loopback() { clean_run TMPDIR=/private/tmp /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)(allow network* (local tcp "localhost:*") (remote tcp "localhost:*"))' "$@"; }
sha=$(clean_run "$py" -B -c "from $p.runner import candidate_revision; print(candidate_revision())")
test "$sha" = 5ad1279137b7507cc502fad7649974f20f13671b || exit 1
offline "$py" -B -m "$p.m1" prepare
offline "$py" -B -m "$p.checks"
offline "$py" -B -S -m "$p.datasets.dev.closure.produce"
offline "$py" -B -S -m "$p.datasets.dev.closure.checks" -v
offline "$py" -I -B "$KIT/checks/m1_r1_public_checks.py"
offline "$py" -I -B "$KIT/checks/m1_r1_review_checks.py"
offline "$py" -I -B "$KIT/checks/m1_parallel_review_checks.py" A
offline "$py" -I -B "$KIT/checks/m1_closure_scope_checks.py"
offline "$py" -B -m "$p.m1" demo --case C02 C03 K01 K02 K03
clean_run "$py" -B -m "$p.protected_probe"
clean_run "$py" -B -m "$p.m1" evaluate --split dev
# Substitute the fresh public run field from the previous command.
core=653050e0f15a49d2bf83882db8f33421
offline "$py" -B -m "$p.closure_core_checks" --ledger "artifacts/m1/$core"
offline "$py" -B -m unittest "$o.checks" "$o.review_r1"
offline "$py" -I -B "$KIT/checks/m13_r1_sdk_checks.py"
loopback "$opt" -B -m unittest "$o.telemetry_checks" "$o.optional_review_r1"
offline "$opt" -I -B "$KIT/checks/m1_parallel_review_checks.py" B
offline "$opt" -I -B "$KIT/checks/m13_r1_second_line_checks.py"
clean_run "$py" -B -m "$m" prepare
offline "$py" -B -m "$m" check
offline "$py" -B -m "$m.release_checks"
offline "$py" -B -m "$m.closure_checks"
offline "$py" -I -B "$KIT/checks/m14_sdk_wire_check.py"
offline "$py" -I -B "$KIT/checks/m14_matrix_check.py" --self-test
```

Require independent admission and a signed A preflight before fresh paired
execution. For review of the existing receipts use `base-m1-close-01` and
`mock-m1-close-01`, skipping both evaluate commands. The original reference
commitment remains in code. Use only the separately admitted public reference
version under evaluator custody. The [independent record](../evaluation/M1_CLOSURE_INDEPENDENT.md)
covers evaluator-side commands and controls.

```sh
root=$(clean_run "$py" -B -c "from $m.budget import study_root; print(study_root())")
run_id=$(uuidgen | tr '[:upper:]' '[:lower:]')
base="base-$run_id"
mock="mock-$run_id"
# After independent data admission
clean_run "$py" -B -m "$m" evaluate --mode baseline --run "$base"
# Stop here for independent preflight scoring and the headroom check.
# Continue only on a reproducible preflight with headroom.
clean_run "$py" -B -m "$m" evaluate --mode mock --run "$mock"
clean_run "$py" -B -m "$m" summary --run "$mock"
offline "$py" -I -B "$KIT/checks/m14_second_line_checks.py" \
  --root "$root" --run "$mock" --candidate "$sha"
# Only after the evaluator reconciles and exports from the actual ledger
offline "$py" -I -B "$KIT/checks/m14_matrix_check.py" \
  --mock-export "$root/$mock/export.jsonl"
# Fresh checkout only. Preserve both existing files on review.
clean_run "$py" -B -m "$m.canary" --mode mock
shasum -a 256 artifacts/closure/canary-manifest.json
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
```

### Storage and rollback

Public trial output and local check logs remain excluded in `artifacts/m1/`
and `artifacts/closure/`. New paired records live below
`$(git rev-parse --git-common-dir)/rp-analyzer/m14-public` under exclusive
run names. Leave historical `artifacts/m14/` in the original M1.4 checkout
read-only. Inspect it explicitly using `audit.summary` under its original
version. Do not migrate, infer or regenerate a live allowance from mock
history. Missing evidence about previous reservations blocks real execution.

To withdraw, leave both opt-ins closed and keep the local branch and all
ledgers for review. Compare the earlier integrated state in a separate
checkout at `d411f4f` for diagnosis, or retain the unmodified dev at
`e74f08c`. No existing branch or user files need restoration. Never roll
back a reservation. A code, reference, policy or data change requires a
new freeze and affected evidence. Site source approval, ordinary read-only
identity, installation, retention and stop authority remain future M2
decisions. No internal model or site deployment was evaluated.
