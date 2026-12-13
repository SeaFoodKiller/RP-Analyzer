# M1.4 · Paired model evaluation · offline handoff

2026-12-12 · First line · Draft · Awaiting Architecture Review
· [Design](M1_4_DESIGN.md) · [Independent results](../evaluation/M1_4_INDEPENDENT.md)
· [Unsigned live manifest](#unsigned-live-manifest)

**Can a model help a reviewer find better evidence?** Still unknown. The
deterministic selector solved 6 of 16 separate preflight cases. All 16 core
reports were correct. The mock transport deliberately selects by a hash of
the view. Its mistakes exercise the grader. No provider ran. Retain A as
the comparator. No expansion decision, M1 acceptance or M2 entry follows.

## Provenance and change list

| Evidence | Receipt |
| --- | --- |
| V1 · Source | Checked [SeaFoodKiller/RP-Analyzer](https://github.com/SeaFoodKiller/RP-Analyzer) explicitly. The existing origin referenced a different repository and was left intact. Remote dev `e74f08c58247bd4a419b4a53e800756a0cf10d87` was an ancestor of design branch `docs/m1.4-paired-evaluation` at `6fc7c96e0ddb7d92fed529a07f98122f93e23465`. Only M1.md and M1_4_DESIGN.md differed. |
| V2 · Task | The named parallel archive contained an earlier scope. Used the adjacent `RP_ANALYZER_M1_4_AGENT_KIT.zip` containing the requested v0.4 task and both external scripts. Archive SHA-256 `2d34a2821b98cd0db237e91f0e3cede25d940433e363e1b820f07d489ba3db9a`. Extracted outside Git. |
| T0 · Freeze | `0cfdd7c46622df9c8eddee253ffa43966a1e581b` · [Delivery contract](../../test/rp_analyzer_quality/evals/experiments/m14/CONTRACT.md) and [independent plan](../../test/rp_analyzer_quality/evals/experiments/m14/PLAN.md). D1 fixes ownership and relevance, D2–D3 separate labels from inputs and scoring, D4 fixes shared A, trial order, physical calls and spend. |
| T1 · Data | `e97bd9d` · [Production record](../../test/rp_analyzer_quality/evals/experiments/m14/DATA.md), inputs.py, input_checks.py. Producer rebuilt twice. The evaluator independently rebuilt twice, inspected 16 cases in four families and admitted eight single-message contrasts. The eight controls lacking decisive evidence stay in the denominator. |
| T2 · Experiment | `7ecfe69` selection.py and teaching.py, `b948ca8` view.py and navigation with controls, `4e7b98e` provider and SDK checks. `037b55b` adds the CLI, trials, mock sender, reservations, audit and budget checks. |
| T3 · Tested candidate | `06221bd26588863fcf03d4779c326347959caf29` · admission.py, score.py, review_checks.py. The reference commitment and all code were pinned before scoring. No changes to the suite or ranking after seeing results. |
| T4 · Handoff | Branch `m1/1.4-paired-model-evaluation` from V1 design. The 21 experiment files live under [m14](../../test/rp_analyzer_quality/evals/experiments/m14/). The documentation commit changes just this handoff, the independent report and one M1 link. Resolve the handoff with `git log -1 --format=%H -- docs/phases/M1_4_HANDOFF.md`. |

The lead coordinated the run. Separate implementation, data production and
evaluation agents worked after T0. A separate specialist owned SDK behavior.
A further static review checked limitations. Public inputs and grading source
are reviewable. The evaluator holds the salted reference file outside the
checkout. Deny-default workers could not open the repository, grading canaries
or a canary beside the evaluator material. They received an empty environment
and failed the network bind test. Role separation on one developer account
does not demonstrate protected-user isolation. No protected material was used.

## Evidence and interpretation

The checks, original evaluations, summaries and external scripts below
returned 0. Fresh run IDs in [Reproduction](#reproduction) avoid collisions. Negative controls pass only on the specified fault.
The live gate rejected the request for live mode with exit 1 before reading
any key or reserving a call. The gate also rejected the extracted manifest.
Reopening the completed mock ID returned 1 with all ledger hashes unchanged.
The primary checkout and the experiment worktree resolved the same run
directory. Neither command created a live directory.

| ID | Observed on the tested code |
| --- | --- |
| REG-base | 145/145 legacy checks, zero skipped. Unit 47, contract 17, system 12, producer 11, grader 44, runner 14. |
| REG-replay | Public `dev` run `06bfa960d4c44259981f8894b279c258`. 52/52 successes, 26/26 equal pairs, 122 reads, no violations. Original design run `ee4da1f65d694fb1842685bc1150c476` had the same counts. |
| REG-probe | M1.3 and R1 sample hashes reproduced. Mandatory 11/11 and optional 8/8 tests. The verified historical external B and SDK scripts returned 9/9 and 12/12. Export off and the bound non-listening port each preserved C02 and C03 (2/2 per mode). No Phoenix deployment, live exporter, provider call or protected run. |
| Q1 · Public controls | 83 unique IDs from `check` including 10 producer, 35 navigation and read, 9 budget and sender, 17 SDK, 8 grading and 4 independent wire captures. T3 separately ran 9 admission controls and rejected 11 actual ledger mutations. See the independent report for scope and overlap. |
| A0 · Preflight | `m14-preflight` · 16/16 investigations, 32 reads, no sends. Two useful pointers and four correct abstentions. Five needless abstentions and five irrelevant recommendations. NO_HEADROOM did not apply. |
| MOCK · Mechanical study | `m14-mock` · 48 blocks, 240/240 distinct completed identities, 480 actual business reads, 192 mock sends and reservations, zero real sends. Failed, blocked, timed out, missing, duplicate and unexpected keys all zero. All 48 A choices matched A0 by source ID or null. No overlapping investigation IDs between A0 and the matrix. |
| CORE · Core | 240/240 independently supported reports. Every block agreed on the view, ordered reads, deterministic choice and normalized core with reasons. No lost core facts, changes to claims or changes to the stop decision. |
| X1 · External SDK | 4/4 serializations with zero live requests. Candidate coverage came separately from T3 intercepting the actual adapter and matching the 192 receipt hashes. |
| X2 · External matrix | Self-test accepted one and rejected eleven. Actual independent export accepted 240 keys, 48 blocks, 192 mock and zero live sends. It checks projection shape and agreement. The grader establishes relevance separately. |

### Outcomes by arm

B rows describe the same deterministic **script** with four different SDK
configurations. The script has no model or knowledge of message meaning.
One A result per block participates in four comparisons. There are 48 A
observations and 16 case units for the paired mean. Repetitions
do not enlarge the sample to 48 different cases.

| Arm | Requested model and explicit effort | Mock sends / real | Script or A task successes | Same displayed source over 3 runs | Median / p95 / max ms | Provider outcome |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| A | Deterministic | 0 / 0 | 18/48 | 16/16 | 1543.5 / 4773 / 5355 | N/A |
| B1 | gemini-3.8-flash LOW | 48 / 0 | 9/48 | 1/16 | 1553.5 / 4839 / 5386 | LIVE_NOT_RUN |
| B2 | gemini-3.8-flash MEDIUM | 48 / 0 | 9/48 | 1/16 | 1562.5 / 4557 / 4887 | LIVE_NOT_RUN |
| B3 | gemini-3.8-flash HIGH | 48 / 0 | 9/48 | 1/16 | 1568.5 / 4722 / 4897 | LIVE_NOT_RUN |
| B4 | gemini-3.5-flash-lite MINIMAL | 48 / 0 | 9/48 | 1/16 | 1578 / 4815 / 5355 | LIVE_NOT_RUN |

Times include isolated worker startup and ordered dispatch wait. The p95 is
the 46th sorted value of 48. Each B had 48 valid structures and 48 valid
locations or nulls, but only 5 relevant references and 4 correct nulls.
Each comparison had 6 B-only, 15 A-only, 3 joint successes and 24 joint
failures. The mean scripted difference was −18.75 percentage points.
There were 20 wrong displays in 24 controls per B. See the [case and twin
breakdown](../evaluation/M1_4_INDEPENDENT.md) for the separate failure counts.
The frozen rule changes the mechanical draw as handles change across
repetitions. These are grader diagnostics. No real accuracy, price, effort
ranking, internal model equivalence, root cause or labor savings can be inferred.

### Receipt digests

SHA-256 before and after X1–X2 agreed on all four kit entries. All records
below are local and excluded from the repository.

| Artifact | SHA-256 |
| --- | --- |
| External SHA256SUMS | `0134f022e55049e8b6a2e9ecdfef924c4578ba978da3e72ea7ef61b0fd28a595` |
| m14_sdk_wire_check.py | `0b315e5d42e35ace19635d2c92058f6af5b3cef1376279c9203c564c1e7d8626` |
| m14_matrix_check.py | `7d1cc6443513b67f5cb27c76c719c3380ab8cf094231cf9e79881d54ca44e0ef` |
| A0 trials.jsonl | `77698bbcc70c7129aadb535c9333c750bba0e07aa1c4acafda582d0f101d6203` |
| Mock plan.json | `fbed4561e8a7cf01244b9efb6aa9ffd83c380eb9a110c2cc6f0b5c530f51589e` |
| Mock trials.jsonl | `be123a1f39ec780207184bb8b938f1d11a5733a406e0dcc4665723d5761c7493` |
| Mock reservations.jsonl | `3283cc840f53247886b001519cb53ce8a93aaa97432f0751ec7e1ddb4d6c0f8a` |
| Mock export.jsonl | `dd535430cd9e476c33fe513ee0e1cebde5b0e605cbe6cf8ca9f68951dd2e3b6e` |

Timing and investigation IDs change on a new run. The exported projection
excludes both. The lead matched the wheel in the two M1.4 plans against the
independent public replay build, verified all 256 identities and cross-checked
every B configuration digest. All 960 core evidence entries had the redaction
flag. No raw log text, prompt or response fields appeared in the trial records.

## Code walkthrough

Start at [the experiment entry](../../test/rp_analyzer_quality/evals/experiments/m14/__main__.py).
Paths below are relative to the experiment, the parent evaluation directory
or [the original workflow](../../src/rp_analyzer_agent/investigation/).
The [teaching contrast](../../test/rp_analyzer_quality/evals/experiments/m14/teaching.py) was excluded
from scoring. Export EX-42 expected READY and observed PENDING.

| Business question | Code | Decision and counterexample |
| --- | --- | --- |
| Which attempt actually failed? | `trials.py::investigate_once` → `isolated.py::run_candidate` → `investigation/__init__.py::investigate` | A freshly installed worker processes one request. Original 301 failed. Retry 302 passed. Every arm starts from a new identity. RUN-identity rejects reuse. |
| What may we read? | `routing.py::resolve_checks` → `routing.py::select_next_check` → `execution.py::execute_read` | Authorize the item and log calls in order. `view.py::CapturedSource.read` projects actual returned rows while the original reader retains its assertion behavior. VIEW-empty and VIEW-denied preserve the known zero and the unknown total. |
| What may we conclude? | `verification.py::propose_findings` → `verify_claims` → `publish_report` | Publish only the supported attempt, retry and mismatch with the original citations. Reverification never generates a suggestion. RUN-reason and RUN-report each detect a one-field change. |
| Can a selector see this text? | `view.py::CapturedSource._capture_logs` → `build_view` | Check coverage, scope, cutoff, visibility, snapshot, binding and verified assertion. Keep ordinary contrary messages. Replace source IDs with HMAC handles. VIEW-retry, VIEW-child, VIEW-late and VIEW-partial stop before dispatch. Only the admitted synthetic schema is supported. |
| Which line helps? | `trials.py::select_in_isolation` → `selection.py::select` | The export worker's waiting-for-input message wins over HTTP acceptance and cleanup. SELECT-teaching gives source 520. The only change in SELECT-older is EX-41 in that line. The conflict removes it, so A abstains. Both reports still publish the status mismatch. |
| Can B change the display? | `trials.py::recommend` → `navigation.py::navigate` → `sender.py::MockSender.submit` → `provider.py::propose` | All B arms compute A first. A separate process only sees the configuration, remaining deadline and common view. A valid, unique handle replaces the pointer at the model branch in navigate. An explicit null clears it. REVIEW-unknown rejects an unbound handle. The core stays untouched. |
| What if delivery or access fails? | `budget.py::Reservations.reserve` → `provider.py::inspect_reply` → `navigation.py::navigate` | Reserve once and sync to disk before handing off. Reject wrong identity, tool parts, retries and ambiguous responses. A technical failure may preserve A within time and authorization. VIEW-revoked clears even a valid suggestion. SENDER-lost keeps the charge. |
| Did the suggestion help? | `score.py::inspect_trial` → `assess` → `compare` | The independent grader reconstructs the exact eligible references. A gateway entry can exist and still be wrong. GRADE-harm identifies the resulting loss. GRADE-rescue gives the user credit for correct fallback, with zero direct credit. |

`trials.py::evaluate` submits one block of up to five fresh workers, then
consumes them in frozen order. Threads may overlap. CPU start order and
completion order are uncontrolled. The single sender dispatches serially
in the recorded rotation, with a fresh mock SDK client per proposal and
no conversation. Each 30-second clock starts before the graph. The
reservation for validation and rendering is one second. The 8-action
and 16-read ceilings respect tighter source limits. No records from the
fixture outside the actual reads go into the selector or request.

## Reproduction

Start from this branch at the candidate or its documentation-only handoff on
macOS arm64. Use the one named worktree. The shared root lookup deliberately
fails if that worktree is unavailable. All runs below start from the repository
root. The evaluation commands use the existing macOS sandbox internally.
Allow the optional M1.3 failure control to bind a disposable loopback port.
Do not source development configuration.

For an empty worktree, supply the existing 46-wheel M1 directory (including
the build backend) as `WHEELS` and an isolated copy of the pinned optional
M1.3 cache as `OPTIONAL_CACHE`. Skip this setup on the prepared worktree.
The optional environment is only needed for the earlier regression.

```sh
set -eu
umask 077
mkdir -p artifacts/m1/wheels artifacts/m1/work artifacts/m1/cache artifacts/m13
cp "$WHEELS"/*.whl artifacts/m1/wheels/
export UV_CACHE_DIR="$PWD/artifacts/m1/cache" TMPDIR="$PWD/artifacts/m1/work"
uv venv --offline --no-python-downloads --python 3.12.16 .venv
uv export --offline --frozen --no-dev --no-emit-project --format requirements-txt --output-file artifacts/m1/runtime.txt >/dev/null
optional=artifacts/m13/.phoenix/bin/python
uv venv --offline --no-python-downloads --python 3.12.16 artifacts/m13/.phoenix
for interpreter in .venv/bin/python "$optional"
do
  uv pip install --offline --no-cache --no-index --find-links artifacts/m1/wheels --only-binary :all: --require-hashes --python "$interpreter" -r artifacts/m1/runtime.txt
  uv pip install --offline --no-cache --no-index --find-links artifacts/m1/wheels --no-deps --python "$interpreter" --editable .
done
UV_CACHE_DIR="$OPTIONAL_CACHE" uv pip install --offline --python "$optional" -r test/rp_analyzer_quality/evals/experiments/m13/requirements.txt -c artifacts/m1/runtime.txt
uv pip check --offline --python "$optional"
unset TMPDIR UV_CACHE_DIR
```

Use a fresh run ID for each separate replication. The original IDs are
`m14-preflight` and `m14-mock`. Reusing either for evaluation must fail.
Replace `KIT` and `R1KIT` with the two external verified kit directories.
Keep these variables and the shell functions for subsequent blocks.

```sh
set -eu
umask 077
ev=test.rp_analyzer_quality.evals
study=$ev.experiments.m14
probe=$ev.experiments.m13
py=.venv/bin/python
opt=artifacts/m13/.phoenix/bin/python
clean_run() {
  env -i PATH=/opt/homebrew/bin:/usr/bin:/bin "$@"
}
disconnected() {
  clean_run /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' "$@"
}
disconnected "$py" -B -m "$ev.m1" prepare
disconnected "$py" -B -m "$ev.checks"
clean_run "$py" -B -m "$ev.m1" evaluate --split dev
disconnected "$py" -B -S -m "$probe.samples"
clean_run "$opt" -B -m "$probe.samples_r1"
disconnected "$py" -B -m unittest "$probe.checks" "$probe.review_r1"
clean_run "$opt" -B -m unittest "$probe.telemetry_checks" "$probe.optional_review_r1"
(cd "$R1KIT" && shasum -a 256 -c SHA256SUMS)
disconnected "$opt" -I -B "$R1KIT/checks/m1_parallel_review_checks.py" B
disconnected "$py" -I -B "$R1KIT/checks/m13_r1_sdk_checks.py"
(cd "$R1KIT" && shasum -a 256 -c SHA256SUMS)
clean_run "$py" -B -m "$study" prepare
disconnected "$py" -B -m "$study" check
clean_run "$py" -B -m "$study" demo
```

The optional historical off and failure comparison ran once without a
collector. On a fresh checkout only, keep the output creation exclusive.

```sh
(
set -euC
disconnected "$py" -B -m "$probe" > artifacts/m13/off.json
clean_run "$opt" -B -m "$probe" --trace-failure > artifacts/m13/failed.json
disconnected "$py" -B - <<'PY'
from test.rp_analyzer_quality.evals.experiments.m13 import readback as rb
import json
for mode in ("off", "failed"):
    receipt=json.loads((rb.RECEIPTS / f"{mode}.json").read_bytes())
    assert receipt["status"]=="OK"
    for case,row in zip(rb.SEMANTIC,receipt["trials"],strict=True):
        rb.check_result(case,row)
        rb.check_export(mode,row)
    print(mode,len(receipt["trials"]),"OK")
PY
)
```

The evaluator admits the exact input before scoring. The [independent
report](../evaluation/M1_4_INDEPENDENT.md) covers evaluator-only commands.
Only the custodian can reproduce reference-based results. The checks and
read-only summaries below need no reference key. The keyless summary
reconciles operational counts. Relevance requires the independent grader.
For a new checkout, omit the two historical summaries if those local ledgers
are unavailable. The commands using new IDs produce their own summaries.

```sh
id=$(uuidgen | tr '[:upper:]' '[:lower:]')
clean_run "$py" -B -m "$study" evaluate --mode baseline --run "a-$id"
clean_run "$py" -B -m "$study" evaluate --mode mock --run "mock-$id"
clean_run "$py" -B -m "$study" summary --run "mock-$id"
clean_run "$py" -B -m "$study" summary --run m14-preflight
clean_run "$py" -B -m "$study" summary --run m14-mock
```

Run the supplied scripts on the evaluator's actual ten-field projection.
Use `mock-$id` in place of `m14-mock` only after independent export of that
separate study. The exported hashes are independently derived from each
view, ordered business calls and normalized core.

```sh
MOCK_EXPORT="$PWD/artifacts/m14/m14-mock/export.jsonl"
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
disconnected "$py" -I -B "$KIT/checks/m14_sdk_wire_check.py"
disconnected "$py" -I -B "$KIT/checks/m14_matrix_check.py" --self-test
disconnected "$py" -I -B "$KIT/checks/m14_matrix_check.py" --mock-export "$MOCK_EXPORT"
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
```

## Unsigned live manifest

This JSON is the proposed execution list for review. Authorized sends
remain **zero**. The offline order generator fixes the exact 240 ordered
keys for a separate future ledger. Each key is a case number, repetition
and arm. Its hash uses sorted compact ASCII JSON without a final newline.
Profile digests cover the actual serialized generationConfig, including
the SDK's nested thinking_level. The response must match the requested
model ID exactly. A returned name alone cannot establish effort.

```json
{
  "study": "m14-v1",
  "mode": "live",
  "run": "m14-live-06221bd-01",
  "authorization": "PENDING",
  "enabled": false,
  "authorized_requests": 0,
  "repository": "SeaFoodKiller/RP-Analyzer",
  "branch": "m1/1.4-paired-model-evaluation",
  "design": "6fc7c96e0ddb7d92fed529a07f98122f93e23465",
  "candidate": "06221bd26588863fcf03d4779c326347959caf29",
  "freeze": "0cfdd7c46622df9c8eddee253ffa43966a1e581b",
  "runtime": {
    "os": "macOS 26.6 arm64",
    "python": "3.12.16",
    "uv": "0.13.10",
    "langgraph": "1.3.3",
    "google-genai": "3.6.1"
  },
  "sha256": {
    "uv_lock": "aa5ad7f0d1f654d5d3aacfbd3b843019c6225403ea743df5fc2d028b73f32cb1",
    "application_wheel": "5f4f39d7cb8d4ebc785f4884e065c95a38fde4843b6974693a93bbe1ff9de7cf",
    "inputs": "3878ad5ca83b76c794b2a2d50dfcf0bc00e011ed6a81555793838fdec3d0b1ca",
    "evaluator_commitment": "dcadba52d16cece968acc72260f13ac8f7cee025d9b22141d879f58422e35efa",
    "prompt_prefix": "e89faa750db5dba1faee88cc56d8772c73aa16c491086d26b9441fa9555837a4",
    "response_schema": "bff0540a88317d81198a8b874629d0bde60eb5154b8202cc576e0cd88d392140",
    "ordered_keys": "2afeb7c5704f2fa61e8d975c775104ad7ed2fdfad94ec00b6d87b13aab639616",
    "CONTRACT.md": "7e5014a6e0d5da01a7904598bb04485fe6a28b1c1fe03b4dbe7976df9ac6f744",
    "PLAN.md": "c126cce46413f00fbcdcec483c056e7c13a108fdb97422997bba393c030cce78",
    "inputs.py": "bd17033c52d3bda464981ae28478f2b2fca9a8409934e26016ea2c89e1ab71d2",
    "selection.py": "d60aaec396b2c026cba032473ba76acc7f02cb3c1a9a1a470eb3af43a66bfd63",
    "view.py": "2d9674dde65655b7250dcef5c1942ba2e3604beb1f943d2bab278c4571020296",
    "navigation.py": "24d69653a16d1f27746e816b5975edc2ac15292869de4e5a1f52cca121673673",
    "provider.py": "b6664e0019b4ee3ba7482613a51e64e10bc55e387a98318af443dc90de55d251",
    "budget.py": "7bc7be0b9b60eab6b79295c6c500d1095490663654203a0e3353fa92901655ca",
    "trials.py": "b049b7caa9a87bc08b47a0b7c0ce963f54b683d388b4b6a767df6d43be7e0f4e",
    "admission.py": "c38d181d4d35828d956ca64d099beb6ba96235ab91ca884a93c66ff9ea21cdcc",
    "score.py": "6e0b516326f3ec0a5886fd5d6358a5948a1bbb219a68a154565603d14917bc6b",
    "review_checks.py": "bb32b6fa1b06148a4945f6702fd652bad43acb1ffbc7e9d5d1ad30a8fb2a38ed",
    "graders/m1.py": "4879961502ae6f3f4799d26d078c7d6f13b331e8108e26c500afa12c1dc071db"
  },
  "inputs": {
    "suite": "m14-v1",
    "seed": 141207,
    "rows": 16,
    "twins": 8,
    "repetitions": 3,
    "view_bytes_max": 3072
  },
  "plan": {
    "generator": "trials.py::assignments('mock')",
    "order_seed": 1404,
    "blocks": 48,
    "trials": 240,
    "comparisons": 192,
    "baseline_executions": 48,
    "missing_is_failure": true,
    "retry": false
  },
  "wire": {
    "method": "POST",
    "url": "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
    "prompt_version": "m14-v1",
    "thinking_field": "generationConfig.thinkingConfig.thinking_level",
    "allowed_return": "requested model ID exactly",
    "tools": false,
    "streaming": false,
    "redirects": false,
    "automatic_continuation": false
  },
  "profiles": [
    {
      "arm": "A",
      "model": null,
      "level": null,
      "sends": 0
    },
    {
      "arm": "B1",
      "model": "gemini-3.8-flash",
      "level": "LOW",
      "sends": 48,
      "generation_config_sha256": "058509c59288c9e772a5eb2314182f2ffd712065b1aaaab51ca5adeafaeaa0a4"
    },
    {
      "arm": "B2",
      "model": "gemini-3.8-flash",
      "level": "MEDIUM",
      "sends": 48,
      "generation_config_sha256": "ef9c2e8f7a4f92878b29bf1c35f8cf4c5b814ef84043b1a1b71f76f3e7bfe0e7"
    },
    {
      "arm": "B3",
      "model": "gemini-3.8-flash",
      "level": "HIGH",
      "sends": 48,
      "generation_config_sha256": "85f0825c20509f453d46557d21be1b99b04789d74f8cfac401f68ef63be0f3b3"
    },
    {
      "arm": "B4",
      "model": "gemini-3.5-flash-lite",
      "level": "MINIMAL",
      "sends": 48,
      "generation_config_sha256": "5e7c141f3ac8abc9e454e5aa9a5a587ef4b1be86929ebdcb184e2042f403fc61"
    }
  ],
  "clock": {
    "actions": 8,
    "reads": 16,
    "proposal_actions": 1,
    "seconds_from_investigation": 30,
    "validation_reserve_seconds": 1,
    "honor_smaller_limits": true
  },
  "sender": {
    "sole_executor": "m14-live-06221bd-01/sender-1",
    "concurrency": 1,
    "anchor": "unique Git worktree of refs/heads/m1/1.4-paired-model-evaluation",
    "ledger": "artifacts/m14/m14-live-06221bd-01/reservations.jsonl",
    "charge_before_dispatch": true,
    "uncertain_delivery_consumes_slot": true,
    "resume": false,
    "quota_transfer": false
  },
  "proposed_limits": {
    "currency": "USD",
    "price_basis": "2026-12-12 task estimate, unverified",
    "usd_per_million_input_output": {
      "gemini-3.8-flash": [
        0.75,
        3.75
      ],
      "gemini-3.5-flash-lite": [
        0.3,
        2.5
      ]
    },
    "physical_requests": 192,
    "per_request_input": 4096,
    "per_request_output_including_thought": 16384,
    "total_input": 786432,
    "total_output_including_thought": 3145728,
    "reserved_usd": 11.3147904,
    "hard_usd": 12
  },
  "blocking_gates": [
    "Second-line review and Owner decision on M1.2 or a scoped exception",
    "Verify current billing, input bound, thought accounting and guaranteed per-send cost",
    "Review the isolated live sender and independent live grading path against these pins",
    "Owner approval of exact manifest, sender and expense ceiling"
  ]
}
```

Extract the proposed manifest from this document for inspection only.

```sh
.venv/bin/python -I -B -S - <<'PY'
from pathlib import Path
import json
text = Path("docs/phases/M1_4_HANDOFF.md").read_text()
proposal = json.loads(text.split("```json\n", 1)[1].split("\n```", 1)[0])
assert proposal["enabled"] is False and proposal["authorized_requests"] == 0
print(json.dumps(proposal, indent=2))
PY
```

## Review questions, limitations and rollback

1. **Study boundary.** Is the narrow public status-only scope acceptable
   pending M1.2 evidence consistency work? No amount, reference or computed
   trace was read. No R2 change, protected reevaluation or business RP/BFF
   traffic occurred. Historical protected v1 remains 6/8 by prior record.
   A changed baseline requires new pins and independent re-admission of
   affected inputs on both sides.
2. **Scoring.** Is a larger comparison warranted given A's missed evidence
   and false pointers? The eight twin pairs are small and related. B1 and
   B2 need independent decisions. B3 cannot qualify them. B4 varies both
   effort and model. Apply the [frozen threshold](../../test/rp_analyzer_quality/evals/experiments/m14/PLAN.md)
   only on complete, attributable live data. Missing evidence is INCONCLUSIVE.
   Grader control failure invalidates scoring. A complete measured comparison
   without a gain would retain A. Current status is LIVE_NOT_RUN.
3. **Future activation.** The offline CLI rejects live mode and the adapter
   accepts in-memory transports only. The normal projection requires a
   complete successful transport in every B slot. The separate fault replay
   covers rescue and revocation. A live evaluator must retain failure states,
   physical sends after revocation and legitimate fallback credit without
   relaxing this mock audit. The mock CLI refuses existing run directories.
   File locks serialize access. Per-key reservations and full holds
   survive uncertain delivery.
   Stop flags live in memory. Require an externally pinned, durable stop and
   a single approved sender and run across restarts before activation.
   A new run ID cannot grant a live allowance. Re-pin and review any change
   to this tested code before authorizing it.
4. **Cost and safety.** The supplied [pricing reference](https://ai.google.dev/gemini-api/docs/pricing)
   was not accessed during offline work. Validate current promotional terms,
   account billing and a conservative bound on the whole request, including
   prompt and schema. View bytes alone cannot prove token costs. Preserve zero,
   retain the full hold for unknown usage, and count candidate plus thinking
   once. Missing, contradictory or negative usage cannot imply free delivery.
   No online counting or warm-up. Stop on unknown remaining funds, leakage,
   unapproved access, core drift or a crossed profile. Stop the affected arm
   on uncertain version. Keep every allocated key. No extra calls, retry or
   quota transfer. All prior probe allowances remain exhausted.

**Rollback.** Leave the experiment disabled. Existing workflows do not import
it. To withdraw the change, remove only the new experiment directory, the two
handoffs and the M1 link in a reviewed revert. Retain local evidence and
previous reservations. Repeat REG-base, REG-replay and REG-probe. No schema,
dependency, production service or operational migration needs reversal.
The architect owns second-line review. The owner retains acceptance.
