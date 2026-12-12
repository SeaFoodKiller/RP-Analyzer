# M1.3-R1 · Safer receipts and a single provider experiment

2026-12-12 · First-line delivery · Architecture v0.4 Draft · Pending second-line review

| Checkpoint | Revision or responsibility |
| --- | --- |
| Base | `538709e082e07e0555c64bb7c705e607dea177f9`, fetched directly from `SeaFoodKiller/RP-Analyzer` branch `m1/1.3-integration-probe`. The local origin differs and remains unchanged. |
| Isolated working branch | `m1/1.3-r1-integration-probe` |
| [Independent freeze](../../test/rp_analyzer_quality/evals/experiments/m13/PLAN_R1.md) | `0231a0e0908687848cd9b4939fc0e68de55eda08` before repairs |
| **Clean tested candidate** | `465dbe6ef9e2e340139a9a8cdcae4c30a2bfc8f3` including all runtime, test and reproduction changes |
| Handoff | Two reports only. Resolve with `git log -1 --format=%H -- docs/phases/M1_3_R1_HANDOFF.md`. |
| Implementation | `m13r1_impl` owned the CLI, projection, delivery and runbook. `m13r1_sdk` owned SDK and budget tests. |
| Data production | `m13r1_data` built [40 synthetic inputs](../../test/rp_analyzer_quality/evals/experiments/m13/DATA_R1.md) separately from expectations. |
| Independent evaluation | `m13r1_eval` admitted inputs, froze controls, reran checks on the clean SHA and reviewed redacted receipts. See [signed evaluation](../evaluation/M1_3_R1_INDEPENDENT.md). |
| Delivery lead | Reproduced the original failures, verified revisions, provisioned environments, controlled both integrations and held the only one-request allowance. |

The linked archive was the previous parallel kit. Its manifest verified separately.
The matching `RP_ANALYZER_M1_3_R1_KIT.zip` in the same download directory
contained the requested task, independent report and two review programs.
Its archive SHA-256 was `784338d66b7e217f8b5e15440f62f97d15c03db67c051aceab29a1389d7b4623`.
All four listed files verified before review and again after execution.
Both external programs remained outside the repository. Only the B selector ran.

## Boundaries

All code and public controls are in [m13](../../test/rp_analyzer_quality/evals/experiments/m13/).
The original [plan](../../test/rp_analyzer_quality/evals/experiments/m13/PLAN.md), generator, eight scripted
model scenarios, dependency pins, readback program, previous reports and
historical execution files remain intact. The 26 public cases, public v1.1 grading,
`m1.v1` transport, 145 repository tests, application, runner, labs and root
dependencies are unchanged. No A evaluation, protected material, RP, BFF or
additional phase was involved. Historical v1 remains 6/8.

## Findings before repairs

The approved base passed 145/145 plus the original 4 SDK and 3 telemetry tests.
The B review exited 1 with 6/9. The CLI echoed two copies of the marker in each
of off and local mode even though it returned an error and made no connection.
Two batches with one rejection each reported zero lost. The SDK review exited
1 with 2/12 under the old cap and ambiguous validity flag. The old
`MAX_TOKENS` control invoked validation zero times even on complete-looking
text. These are reproduced failures on synthetic inputs, separate from any live result.

## Candidate evidence

The clean checkout passed the external B review **9/9** and SDK review **12/12**,
each with exit 0. The independent evaluator reconciled original, added,
discovered, started and successful IDs. There were no missing or skipped
controls on the completed run. An initial evaluator sandbox denied the
loopback port for eight mock parity subcases. The same SHA passed the full
optional suites twice with loopback available. No remote call was needed.

| Area | Plan and execution | Result and boundary |
| --- | --- | --- |
| Foundation | 145/145 repository tests and 19/19 explicit probe tests | All passed. The probe total comprises 8 SDK, 6 telemetry and 3 + 2 independent methods. No investigation score is inferred. |
| CLI redaction | 9 input changes × 3 modes, 27/27 | Passed across both cases. Unsafe projections emitted zero marker copies and made no contaminated POST. Tested public fields and failure paths only. |
| OTLP responses | 11 serialized or HTTP replies + 2 connection faults, 13/13 | Passed on both cases using a mock collector. Actual fault injection into Phoenix was excluded. |
| Phoenix readback | 2/2 local traces through one scoped GET | Six measured spans and eleven recorded events. This establishes collection for this instance. |
| Failure parity | 6/6 assigned keys, 12 offline reads | Identical business record, report, citations, grade and call order per case. Two expected export timeouts, six lost spans. |
| Simulated SDK | 20 producer replies + 2 wire faults, 22/22. Original 8 scripts in each of two modes | Passed. Each historical mode produced 8 logical calls and 9 mock sends. Only the retry script has two attempts. No provider traffic. |
| Real Gemini | 1 planned, 1 reserved, 1 physical send, 1 completed | STOP, OK, checked and valid. One compatible structured response, no accuracy or reliability claim. |

The controls above overlap. Counts from different levels must remain separate.

### Live comparison and budget

The previous live experiment retained its own `gemini.attempt` and failure
receipt in the original worktree. Their file-set digest with the earlier three
investigation receipts matched before and after R1. Nine worktrees were checked.
No prior R1 marker or receipt existed. After the run there was one of each.

| Measurement | Original M1.3 | M1.3-R1 |
| --- | --- | --- |
| Model requested / returned | gemini-3.8-flash / same | gemini-3.8-flash / same |
| Google Gen AI SDK and prompt revision | 3.6.1, status-v1 | 3.6.1, status-v1 |
| Max output / deadline | 256 / 30 s | 16,384 / 30 s |
| Sends / allowance | 1/1 | 1/1 |
| Finish / status | MAX_TOKENS / INCOMPLETE | STOP / OK |
| Schema | Skipped. Legacy false flag was ambiguous. | `schema_checked=true`, `schema_valid=true` |
| Elapsed | 3,792 ms | 4,396 ms |
| Prompt / candidate / thought / total tokens | 26 / 8 / 244 / 278 | 26 / 10 / 202 / 238 |

The R1 call prefix `252660b4e3` matches the exclusive reservation, attempt 1.
A provider ID was present. Only its presence is retained. The sanitized receipt
SHA-256 is `4f712e7b545e0bd84fae2fad7e5f140f185f036a1808c2b6b3107de76d0716a4`.
The original input, instruction, schema, endpoint and prompt revision were
compared against the base. Thinking stayed at the provider default. Both
the SDK timeout and the process alarm were 30 seconds. No model response,
prompt, header, private configuration or raw trace is included here.
Two single observations cannot identify an optimal cap, causal mechanism
for the original stop, semantic correctness, stability, or production suitability.
The authorized R1 allowance is exhausted.

### Local execution

The independent reviewer retrieved the two local traces by opaque ID from
the isolated project on loopback and found no trace for the deliberate failures.
Phoenix was shut down before the cloud call. The records below use ID prefixes.

| Case | Local investigation / trace | Read order | Decision and stop | Local / failed export |
| --- | --- | --- | --- | --- |
| C03 | `5efb9784fa` / `e351d7ec87` | items 101, logs 101 | Denied, total unknown. Two verified findings and no absence claim. Stop denied. | 3 / 202 ms |
| C02 | `24dda9b661` / `7a8aa83322` | items 101, logs 101 | Complete zero, third finding for scoped absence. Stop complete. | 484 / 268 ms |

Only the investigation wrapper and two reads per case have measured intervals.
Verification and stop events use `origin=record` at the root end. The failed
endpoint was reserved by this task and never listened. Both failed batches
lost three spans and finished within the two-second limit. No root cause was
published in either case.

## Review walkthrough

Paths in this table are relative to [m13](../../test/rp_analyzer_quality/evals/experiments/m13/).

| Business question | Code and choice | Observable check |
| --- | --- | --- |
| What can we say after the C03 log request is denied? | [probe.py](../../test/rp_analyzer_quality/evals/experiments/m13/probe.py) · `run_trial` calls the unchanged investigation, grades the original state and hashes the report, citations and ordered calls. `recorded_events` omits an unknown total. | C03 keeps the failed attempt and retry. The second read never supports absence. C02 has a known 0/0, earns the third finding and stops complete. The score and case join stay in the evaluator receipt. |
| Can an unsafe reason escape in a redirected receipt? | [observation.py](../../test/rp_analyzer_quality/evals/experiments/m13/observation.py) · `validate_projection` checks names, value types and enums before publication. `run_trial` derives published claim IDs only from checked events. [The CLI](../../test/rp_analyzer_quality/evals/experiments/m13/__main__.py) suppresses unsafe argument and exception text. The encoder repeats the shared check. | `CollectorContract.test_cli_projection_in_all_modes` covers nine mutations in three modes. Allowed free text is discarded. A polluted reason or claim suppresses that projection with no contaminated POST. `test_rejected_projection_keeps_investigation_and_score` checks the original remains intact. |
| How many spans did a successful HTTP response actually acknowledge? | [telemetry.py](../../test/rp_analyzer_quality/evals/experiments/m13/telemetry.py) · `post_local` makes one POST. `acknowledgement` checks MIME, length, the 64 KiB bound and the Protobuf refusal count. [observation.py](../../test/rp_analyzer_quality/evals/experiments/m13/observation.py) · `deliver` records known loss or null. | `CollectorContract.test_acknowledgement_preserves_both_business_results` pairs C02 and C03 for every reply. With one of three refused per batch, delivery fails with [1, 1]. A zero-refusal warning keeps only its category. A malformed response or timeout after sending cannot establish delivery. |
| Did validation run? | [gemini.py](../../test/rp_analyzer_quality/evals/experiments/m13/gemini.py) · `generate` checks only a unique STOP candidate. `valid_status_pair` requires exactly two distinct keys, each a nonblank string of at most 64 characters. | `ProviderContract.test_serialized_request_and_response_states` counts calls. A broken STOP is checked and invalid. A MAX_TOKENS response with even a plausible complete pair remains unchecked and its validity is null. No text repair occurs. |
| Can a second generation slip through? | `live_once` pins model and SDK and exclusively creates and flushes the R1 marker. `OneGeneration.handle_request` checks method, URL, exact JSON and entry count before handoff. The SDK and transport disable retry, continuation, tools, proxy inheritance and redirects. | `test_r1_reservation_allows_only_one_concurrent_sender` gives one send and one blocked contender. `test_only_r1_can_reserve_before_dispatch` checks the legacy flag, mutual exclusion, reservation before the fake send and persistence after timeout. |

The original eight offline scripts retain their 2.5 mock identity. Only
`httpx.MockTransport` can service it. The R1 live target and the R1 SDK
matrix use 3.8. A separate negative control checks that no real transport
can dispatch the historical model. The only requested change to the actual
generation body was `maxOutputTokens`. No Thinking configuration was added.

## Reproduction on the tested Mac

macOS 26.6 arm64, CPython 3.12.16, uv 0.13.10, google-genai 3.6.1.
The base environment contains 46 distributions including the project, no Phoenix.
The separate environment has the same 46 versions plus all 113 pins including
Phoenix 23.0.0, OpenTelemetry SDK and OTLP encoder 1.46.1, OpenInference
semantic conventions 0.1.48. Both passed `uv pip check`.
The 45 runtime wheels match `uv.lock` and the uv-build wheel matches
[the backend pin](../../test/rp_analyzer_quality/evals/offline.py).
The optional environment was built offline from a private copy of the prepared
package cache on this Mac. No new deployment environment was tested.

### Fresh checkout setup

Use a clean worktree of the tested candidate for identical source pins. Set
`WHEELS` to the provisioned directory of 46 wheels, `OPTIONAL_CACHE` to the
prepared uv cache and `KIT` to the external R1 directory containing SHA256SUMS.
Only package inputs are reused. Do not copy prior environments, receipts,
service storage, credentials or reservations. Run the following from its root.

```sh
set -eu
umask 077
base=.venv/bin/python
optional=artifacts/m13/.phoenix/bin/python
dir=test/rp_analyzer_quality/evals/experiments/m13
probe=test.rp_analyzer_quality.evals.experiments.m13
mkdir -p artifacts/m1/wheels artifacts/m1/work artifacts/m1/cache artifacts/m13/home artifacts/m13/work
cp "$WHEELS"/*.whl artifacts/m1/wheels/
cp -cR "$OPTIONAL_CACHE" artifacts/m13/cache
export UV_CACHE_DIR="$PWD/artifacts/m1/cache" TMPDIR="$PWD/artifacts/m1/work"
uv export --offline --frozen --no-dev --no-emit-project --format requirements-txt --output-file artifacts/m1/runtime.txt
for interpreter in "$base" "$optional"; do
  uv venv --offline --no-python-downloads --python 3.12.16 "${interpreter%/bin/python}"
  uv pip install --python "$interpreter" --offline --no-cache --no-index --find-links artifacts/m1/wheels --require-hashes --only-binary :all: -r artifacts/m1/runtime.txt
  uv pip install --python "$interpreter" --offline --no-cache --no-index --find-links artifacts/m1/wheels --no-deps --editable .
done
export UV_CACHE_DIR="$PWD/artifacts/m13/cache"
uv pip install --offline --python "$optional" -r "$dir/requirements.txt" -c artifacts/m1/runtime.txt
uv pip check --offline --python "$base"
uv pip check --offline --python "$optional"
```

### Offline gates

Use the shell variables above. The optional telemetry tests need a reserved,
non-listening loopback port. Provider transport, CLI injection and collector
response tests use mocks. External scripts must remain unmodified.

```sh
clean_run() {
  env -i PATH=/opt/homebrew/bin:/usr/bin:/bin "$@"
}
offline_run() {
  clean_run /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' "$@"
}
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
offline_run "$base" -B -m test.rp_analyzer_quality.evals.m1 prepare
offline_run "$base" -B -m test.rp_analyzer_quality.evals.checks
for run in 1 2; do
  offline_run "$base" -B -S -m "$probe.samples"
  offline_run "$optional" -B -m "$probe.samples_r1"
done
offline_run "$base" -B -m unittest -v "$probe.checks" "$probe.review_r1"
clean_run "$optional" -B -m unittest -v "$probe.telemetry_checks" "$probe.optional_review_r1"
obs=0
sdk=0
offline_run "$optional" -I -B "$KIT/checks/m1_parallel_review_checks.py" B || obs=$?
offline_run "$base" -I -B "$KIT/checks/m13_r1_sdk_checks.py" || sdk=$?
printf 'B exit %s, SDK exit %s\n' "$obs" "$sdk"
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
test "$obs" -eq 0 && test "$sdk" -eq 0
```

To reproduce the original failures separately, use `538709e` and omit
`samples_r1`, `review_r1` and `optional_review_r1`. Both external programs
should then exit 1. No actual provider or collector is needed for that comparison.

### Local collector and readback

To recheck the existing six receipts offline, run
`env -i .venv/bin/python -I -B -S test/rp_analyzer_quality/evals/experiments/m13/readback.py`.
For the original local GET, restart only the task instance from the same R1
worktree and add `--phoenix` to this command. No new investigations are needed.
For a fresh comparison, use the separate checkout prepared above after all
offline gates pass. In another terminal from that root verify both ports are free
and launch the isolated foreground service. Use a fresh log name.

```sh
set -euC
umask 077
.venv/bin/python -I -B - <<'PY'
import socket
for port in (16006, 14319):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", port))
PY
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin HOME="$PWD/artifacts/m13/home" TMPDIR="$PWD/artifacts/m13/work" PHOENIX_WORKING_DIR="$PWD/artifacts/m13/home/phoenix" \
    PHOENIX_HOST=127.0.0.1 PHOENIX_PORT=16006 PHOENIX_GRPC_PORT=14319 PHOENIX_ENABLE_AUTH=false PHOENIX_TELEMETRY_ENABLED=false \
    DO_NOT_TRACK=1 PHOENIX_DISABLE_MODEL_COST_AUTO_UPDATE=true PHOENIX_DISABLE_AGENT_ASSISTANT=true \
    PHOENIX_ENABLE_MCP_SERVER=false PHOENIX_AGENTS_DISABLE_WEB_ACCESS=true PHOENIX_AGENTS_DISABLE_BASH=true PHOENIX_AGENTS_DISABLE_GITHUB=true \
    /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network-outbound (remote ip "*:*"))' \
    "$PWD/artifacts/m13/.phoenix/bin/python" -B -I -m phoenix.server.main serve --no-internet --no-ui >artifacts/m13/work/collector-$$.log 2>&1
```

After loopback readiness, run this block only for a fresh comparison.
All three outputs must be absent. If the service is unavailable, run off
and failed only, and withhold the full comparison and GET result.

```sh
(
  set -euC
  umask 077
  for name in off local failed; do test ! -e "artifacts/m13/$name.json"; done
  offline_run "$base" -B -m "$probe" > artifacts/m13/off.json
  clean_run "$optional" -B -m "$probe" --trace-local > artifacts/m13/local.json
  clean_run "$optional" -B -m "$probe" --trace-failure > artifacts/m13/failed.json
  clean_run "$base" -I -B -S "$dir/readback.py" --phoenix
)
```

Stop only the foreground process started here with Ctrl-C. Retain the isolated
store and ignored audit receipts. The provider command was a separate one-time
operation, excluded from every replay. The authorized executor invoked
`.venv/bin/python -B -m test.rp_analyzer_quality.evals.experiments.m13 --gemini-live-r1`
with only the configured model and key injected into the process after checking
the clean SHA, cross-worktree budget, historical records and independent sign-off.
The launcher added the checked SHA to the allowlisted metadata in
`artifacts/m13/gemini-r1.json`. Never rerun it under this authorization.

## Disable and roll back

Omit the switches and use the base environment. The former cloud switch is
rejected. Keep the R1 reservation and the historical marker in their respective
worktrees. For source rollback, select the untouched baseline in another checkout
with both integrations disabled. Do not reuse a historical provider command.
The two review programs and the local receipt files remain outside Git.
