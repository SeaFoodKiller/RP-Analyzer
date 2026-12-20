# M2 shadow calibration

The [quality protocol](../../../../../docs/evaluation/M2_PHOENIX.md) gives the judge a single public synthetic report, its task, authorized summaries and rubric. This job imports no investigation code and sends nothing to Phoenix. Turning it off leaves telemetry independently configurable. No Gemini response history is needed by regression or the company substitute.

## Offline controls

Use the locked Python 3.12 environment from the repository root. Set `PY` to that environment's interpreter. The default command works with site packages disabled. Preflight uses the installed Google SDK with an in-memory transport and a dummy key. It emits the exact runtime object for the private authorization file. The last command separately opens a temporary loopback listener.

```sh
q=test.rp_analyzer_quality
j="$q.evals.experiments.m2judge"
"$PY" -B -S -m "$j"
"$PY" -B -m "$j" preflight
"$PY" -B -m unittest -v "$q.evals.test_m2judge" "$q.evals.test_m2judge_ledger"
"$PY" -B -m "$q.integration.m2judge_company" -v
```

- `regression` defaults to `off`. It never reads a scoring credential or creates a client.
- `local_development` pins `google_genai`, `gemini-4-hydrogen`, the public Gemini v1beta endpoint, one 90-second synchronous generation and no tools. SDK 3.6.1 serializes `generationConfig.thinkingConfig.thinking_level` as `MEDIUM` and `maxOutputTokens` as 16384. The guard compares the entire request, including types, before dispatch. Preflight establishes serialization only. Actual availability, accepted settings and reported identity require the first assigned development sample.
- The integration command exercises `company_quality` with `openai_compatible`, `Qwen` and `GLM`. A thin HTTPX adapter sends a synthetic bearer header, two messages and a JSON schema to the local substitute on literal IPv4 loopback. It supplies no Gemini controls or real credentials. The harness checks success, redirects, model identity, timeout and refusal. No company service is authorized or verified.

**Worked check.** In [test_m2judge.py](../../test_m2judge.py), `test_real_sdk_serialization_keeps_instruction_in_untrusted_data_only` follows a report claiming zero after a denied read. [material](contract.py) puts the untrusted instruction in user data, outside the rubric. [OneRequest](transport.py) checks the destination and payload, then a scripted response distinguishes a failed explanation from uncertain handling and inapplicable advice. [validate_ratings](contract.py) rejects a fabricated reference. The paired C02/C03 test retains the independent grade and report with both sinks failing. These are protocol and isolation checks. They do not measure a model's resistance to instructions.

## Single-executor procedure

Only the designated executor may use the live commands under this study's authorization. Keep the private files, environment, process and SQLite directory separate from the application and CI. The approval file contains no secrets or decisions. For this study only, the Owner authorized two stages. The independent evaluator first admits the public inputs, both plans and the rubric. Stage 1 may then run before human review. Withhold all model opinions from reviewers. Keep model outputs inaccessible to anyone preparing the blind judgments. After independent human review the evaluator checks the complete original decisions, chronology and custody. Only the final admission receipt can release Stage 2. A digest alone cannot prove human authorship.

Use one private directory with mode 0700 on a local POSIX filesystem. Keep the same directory across all checkouts and restarts. The executor verifies the exact candidate commit and lock, independently checks the receipt digest, and supplies a JSON object with the following fields.

| Field | Value |
| --- | --- |
| `candidate` | Full tested Git SHA, 40 lowercase hex digits |
| `runtime` | Complete JSON object from `preflight` at that revision |
| `ledger` | Absolute canonical path to `judge.sqlite` next to this authorization |
| `admission`, `admission_sha256` | Absolute path and independently verified raw file SHA-256 of the evaluator's Stage 1 input receipt |
| `materials`, `manifest`, `second_manifest`, `rules` | Absolute paths to the original blind-v1 JSON, Stage 1 array of 64 keys, Stage 2 array of 48 keys and UTF-8 public rubric |

[admit](study.py) checks the fixed public digests and the receipt's `kind=blind-input-admitted-v1`, `count=40`, `public_synthetic=true`, UTC `admitted_at` and `input_sha256`, `manifest_sha256`, `second_manifest_sha256`, `rules_sha256`. The second array must be exactly the first array's confirmation rows in the same order with only `study` changed from `m22-shadow-v1` to `m22-shadow-v2`. Each key binds the compact, sorted, unescaped UTF-8 item digest with no trailing newline. No human response file is an input. Keep this authorization and all referenced bytes unchanged. The same prompt and runtime are fixed from development onward.

The examples below are separate operations. Set `AUTH` to the authorization file's absolute path. Initialize once, only after checking that no ledger, marker or running executor exists. The initialization command runs offline preflight and exclusively creates both `judge.initialized` and `judge.sqlite`. Subsequent commands only open an existing ledger. Never remove or replace either file to resume.

```sh
"$PY" -B -m "$j" init --authorization "$AUTH"
"$PY" -B -m "$j" summary --authorization "$AUTH"
```

Check the counts and `stop` before every change. Use the latest summary's `after` digest as `AFTER`. Select one assigned development ID as `CASE`. Provide `GEMINI_API_KEY` privately to that quality process only. Disable instrumentation, proxying and scheduler retries. Never place a key on the command line.

```sh
"$PY" -B -m "$j" send-one --authorization "$AUTH" --after "$AFTER" --study m22-shadow-v1 --split dev --case "$CASE" --repeat 1
```

Check the first sample's identity, structured result and usage before further work. The runner stops on a failed first sample, missing first input/output usage, identity mismatch, redirect, provider error or two consecutive non-valid attempts. Investigate any failure before considering another assigned key. Never send a probe, replace a failure or retry the same key. A stale summary cannot reserve a slot.

After 16 development assignments, recheck the frozen files and call `freeze` with a fresh summary digest. Before each confirmation key, read a new summary, inspect the ledger and set `AFTER` again. Use the 24 assigned confirmation IDs, once each for repeat 1 and once for repeat 2. Each invocation creates a fresh client. Keep repeat 1 for primary comparison even when repeat 2 looks better.

```sh
"$PY" -B -m "$j" freeze --authorization "$AUTH" --after "$AFTER"
"$PY" -B -m "$j" summary --authorization "$AUTH"
# Use the new summary digest, one assigned CASE and one scheduled REPEAT.
"$PY" -B -m "$j" send-one --authorization "$AUTH" --after "$AFTER" --study m22-shadow-v1 --split confirm --case "$CASE" --repeat "$REPEAT"
```

Stop Stage 1 after its 64 assignments. Leave the existing ledger intact. Stage 2 remains blocked pending the evaluator's independent final receipt. Verify the receipt SHA-256 separately and provide the absolute receipt path as `FINAL_RECEIPT`. Its `kind` must be `blind-final-admitted-v1`. It carries a later UTC admission time, the original four public digests and the additional `final_sha256`. Do not give the executor the human answers. Keep the original authorization unchanged. The release is a one-time offline operation tied to the current summary. Review a fresh summary before every subsequent send.

```sh
"$PY" -B -m "$j" release --authorization "$AUTH" --after "$AFTER" \
  --admission "$FINAL_RECEIPT" --admission-sha256 "$FINAL_RECEIPT_SHA"
"$PY" -B -m "$j" summary --authorization "$AUTH"
# Use the new summary digest and a Stage 2 key.
"$PY" -B -m "$j" send-one --authorization "$AUTH" --after "$AFTER" --study m22-shadow-v2 --split confirm --case "$CASE" --repeat "$REPEAT"
"$PY" -B -m "$j" export --authorization "$AUTH" --private-output "$NEW_PRIVATE_JSONL"
```

Stage 2 uses the same 24 confirmation reports twice, with no new development assignments or parameter changes. Keep stage-specific results separate. Both stages share 24 independent confirmation reports. Preserve the scheduled repeat order within each stage. No report can substitute for a failed or absent result.

[Ledger.reserve](ledger.py) takes an immediate transaction under the local owner lock. All reservations permanently consume a slot, including failures. The three disjoint limits are 16 for development, 48 for first confirmation and 48 for second confirmation. The overall limit is 112. Summary counts appear under `dev`, `confirm`, `second_confirm` and `total`. No capacity transfers across groups. The transport stamps dispatch before handing off. On restart inspect `summary` and export a fresh, private JSONL file. `reserved` means interruption before a dispatch stamp. `unknown` includes interruption after the stamp. A timeout stays distinct. A null `sent` conservatively consumes capacity. A response establishes a confirmed request. Unknown usage and cost stay null.

The export contains all 112 keys in plan order, with private normalized verdicts, reasons, references and accounting. Keep it with the evaluator. Never upload notes, model text, prompts, human answers, credentials, receipt files or the ledger. Exit 1 means an unsuccessful or stopped send. Exit 2 requires checking prerequisites and the existing ledger. To disable the judge, stop scheduling `send-one` and retain the ledger. A trusted executor and intact local storage are required. These controls cannot prevent deliberate replacement of the authorization and all trusted state.
