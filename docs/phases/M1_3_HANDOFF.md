# M1.3 · Integration probe

First-line delivery · 2026-12-12 · Draft architecture · Awaiting second-line review

**Local tracing preserved both investigation outcomes. The authorized model
attempt ended at the output limit and did not establish structured compatibility.**
The two integrations have separate switches. They are off by default.

| Checkpoint | Record |
| --- | --- |
| Approved dev base | `403a87ef15d8f3ba4953949749998319b4c99ce0`, tree identical to R1 handoff `0a2217d` |
| Branch | `m1/1.3-integration-probe` |
| [Plan](../../test/rp_analyzer_quality/evals/experiments/m13/PLAN.md) | `0e2c1b80d342f91cbe7d99c4bfb3040956da7b2e` before results, public v1.1, transport `m1.v1` |
| **Clean tested candidate** | `eed684613fdb87674cfd8d7461926f09351fd9eb` |
| Producer · parallel_data | Generated the public pair, short synthetic provider input, eleven sentinel categories and eight scripted responses |
| Implementation · b_impl | Optional CLI, measured source, safe encoder, transport guard, mocks, tests and [runbook](../../test/rp_analyzer_quality/evals/experiments/m13/README.md) |
| Independent evaluation · shared_eval and b_eval | Freeze and double cold admission followed by separate review of receipts, negative controls and stored traces. [Signed assessment](../evaluation/M1_3_INDEPENDENT.md) |
| Delivery lead | Provisioned the side environment, ran the original and separate tests, owned the six investigations, loopback service and sole model request |

The final handoff commit adds the independent readback checker and both reports.
Resolve it with `git log -1 --format=%H -- docs/phases/M1_3_HANDOFF.md`.
All probe files live under [m13](../../test/rp_analyzer_quality/evals/experiments/m13/).
Application sources, wheel inputs, root dependencies, lock, graders, runner and
existing tests stayed at the approved base. No R2 code entered this comparison.

## Results and evidence

| Gate | Expected | Observed | Result |
| --- | --- | --- | --- |
| B0 | Original suite, two offline cases, no outbound calls | 145/145 plus off pair, network denied, no optional installation in default environment | Pass |
| B1 | No unsafe fields in memory, wire bytes or application logs | 2/2 boundary tests, 11 marker categories, success and exceptional paths | Pass within tested projections |
| B2 | Collect and retrieve both traces from local Phoenix | Scoped GET reconciled 2/2 roots, four measured reads and eleven recorded events | Pass |
| B3 | Same investigations across three modes | 6/6 completed, identical normalized state, references, reports, grading and ordered physical reads per case. Both intentional timeouts reported three lost spans each | Pass |
| B4 | Bound the SDK and account for simulated sends | 4/4 SDK checks and one parity test across 8/8 scripts in both modes. Nine mock sends per mode. Unknown usage differs from zero | Pass in simulation |
| B5 | One real generation with a validated two-field response | 1/1 physical request, 0 validated pairs, `INCOMPLETE` with `MAX_TOKENS` | **Failed** |

The original suite and seven standalone tests had zero failures and skips.
The off and local trials are counted once in B3 and reused for B0 and B2.
All six used the same public contract, with 12 physical offline reads total.
The failed exporter used a separate non-listening socket for each batch. It
timed out in 275 and 203 ms including setup. No user service was interrupted.
The independent assessment contains the redacted joins, comparison digests,
boundaries of the readback and separate synthetic negative checks.

### Walkthrough from a denied log read

1. [The probe](../../test/rp_analyzer_quality/evals/experiments/m13/probe.py) wraps the actual `investigate`
   call. For investigation prefix `a7d6b4aa1d`, the evaluator located trace
   `276530275c`. The root and two children measure the investigation and
   `items` then `logs` reads. The requested subject stayed on the failed attempt.
2. The `perform_check` event for the second step says denied. An absent total
   means unknown. The recorded `verify_claims` events confirm only the failed
   attempt and unique retry. The `publish_report` event records a denied stop.
   All these events use `origin=record` and the root end time. They describe
   recorded decisions. Only the wrapper and the two reads have measured durations.
3. The evaluator alone joins the trial to C03 and checks the permission gap,
   physical targets, references, normalized record and grade. All applicable
   stages passed. The exporter receives no labels, raw evidence, report or grade.
4. The C02 contrast, investigation `2b8ab6b457`, has a complete first page,
   total zero and zero rows. It earns a third verified finding for scoped absence
   and stops complete. Neither trial supports diagnosis. The
   [readback checker](../../test/rp_analyzer_quality/evals/experiments/m13/readback.py) confirms these
   distinctions against the stored traces and the public R1 semantic digests.

### Provider receipt and limits

Only the designated executor used the existing local development configuration.
A preliminary wrapper rejected the credential format before reserving or sending
anything. Removing that unnecessary restriction left the tested probe unchanged.
A single exclusive reservation preceded dispatch to the pinned Gemini API.
The [SDK boundary](../../test/rp_analyzer_quality/evals/experiments/m13/gemini.py) checks the target
and exact synthetic payload before sending. Non-streaming, one SDK attempt,
zero transport retries, no redirects, tools, automatic continuation or fallback.
The wall deadline was 30 seconds with a 30,000 ms SDK timeout and 256 output tokens.

Requested and reported model `gemini-3.8-flash`, google-genai 3.6.1, prompt
version `status-v1`, attempt 1, 3,792 ms, provider ID present. Reported usage
was 26 prompt, 8 candidate, 244 thought and 278 total tokens. The SDK returned
`MAX_TOKENS`. Validation requires a completed response, so the receipt carries
`schema_valid=false`. No response content was retained. The model had no
access to an investigation or its scoring and tracing was off for this request.
The one-request allowance is exhausted. No inference about accuracy, cost or
a different token budget follows.

## Reproduction

Use the separate B checkout on macOS 26.6 arm64 with CPython 3.12.16 and
uv 0.13.10. The tested local `.venv` uses the [offline R1 runtime procedure](M1_2_R1_HANDOFF.md#reproduction-on-the-tested-mac)
and its 46 approved wheels. The optional environment uses the same 46 installed
distributions including the project plus 113 [extra pins](../../test/rp_analyzer_quality/evals/experiments/m13/requirements.txt)
from PyPI. Both environments passed dependency checks. The side environment
contains Phoenix 23.0.0, OpenTelemetry SDK and OTLP protobuf encoder 1.46.1,
OpenInference semantic conventions 0.1.48. The extra list records versions for
this platform. Its SHA-256 is `f2b2153ce1b92c5933f27374427baf654f9bf71d3af85e1aec7393543fe50a04`.
It has no air-gapped installation guarantee.

For a fresh side installation after base preparation use the following commands.
Only optional dependency preparation requires an approved package source.

```sh
set -eu
umask 077
mkdir -p artifacts/m13/home artifacts/m13/work artifacts/m1/work
export UV_CACHE_DIR="$PWD/artifacts/m13/cache"
optional=artifacts/m13/.phoenix/bin/python
dir=test/rp_analyzer_quality/evals/experiments/m13
uv venv --offline --python 3.12.16 artifacts/m13/.phoenix
uv pip install --python "$optional" --offline --no-index --find-links artifacts/m1/wheels --require-hashes -r artifacts/m1/runtime.txt
uv pip install --python "$optional" --offline --no-index --find-links artifacts/m1/wheels --no-deps --editable .
uv pip install --python "$optional" -r "$dir/requirements.txt" -c artifacts/m1/runtime.txt
uv pip check --python "$optional"
```

Run the software checks independently. These use synthetic transports. The last
suite needs loopback for the intentional failure port. Withhold real exports
if the redaction controls fail.

```sh
set -eu
probe=test.rp_analyzer_quality.evals.experiments.m13
optional=artifacts/m13/.phoenix/bin/python
run_offline_check() {
  env -i PATH=/opt/homebrew/bin:/usr/bin:/bin TMPDIR="$PWD/artifacts/m1/work" /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' .venv/bin/python -B "$@"
}
run_offline_check -m test.rp_analyzer_quality.evals.m1 prepare
run_offline_check -m test.rp_analyzer_quality.evals.checks
run_offline_check -S -m "$probe.samples"
run_offline_check -m unittest -v "$probe.checks"
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin "$optional" -B -m unittest -v "$probe.telemetry_checks"
```

The task-owned server was stopped after successful readback. The ignored local
store remains available. For a read-only recheck of the saved receipts, run
`env -i .venv/bin/python -I -B -S test/rp_analyzer_quality/evals/experiments/m13/readback.py`.
To also retrieve the existing traces, start the dedicated instance below from
the same B tree in a separate terminal. Check that both ports are free first.
Then add `--phoenix` to the readback command. Stop only that foreground process
with Ctrl-C. No replay is needed for either audit.

```sh
umask 077
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin HOME="$PWD/artifacts/m13/home" TMPDIR="$PWD/artifacts/m13/work" PHOENIX_WORKING_DIR="$PWD/artifacts/m13/home/phoenix" \
  PHOENIX_HOST=127.0.0.1 PHOENIX_PORT=16006 PHOENIX_GRPC_PORT=14319 PHOENIX_ENABLE_AUTH=false PHOENIX_TELEMETRY_ENABLED=false \
  DO_NOT_TRACK=1 PHOENIX_DISABLE_MODEL_COST_AUTO_UPDATE=true PHOENIX_DISABLE_AGENT_ASSISTANT=true \
  PHOENIX_ENABLE_MCP_SERVER=false PHOENIX_AGENTS_DISABLE_WEB_ACCESS=true PHOENIX_AGENTS_DISABLE_BASH=true PHOENIX_AGENTS_DISABLE_GITHUB=true \
  /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network-outbound (remote ip "*:*"))' \
  "$PWD/artifacts/m13/.phoenix/bin/python" -B -I -m phoenix.server.main serve --no-internet --no-ui >artifacts/m13/work/recheck-$$.log 2>&1
```

For a **fresh** comparison use an empty, separately prepared checkout with
the same code and audit files, after the checks above. Start its local server,
wait for loopback readiness, and run each line once. Use exclusive output files
to protect previous receipts.

```sh
set -euC
umask 077
run_offline_check -m "$probe" > artifacts/m13/off.json
env -i "$optional" -B -m "$probe" --trace-local > artifacts/m13/local.json
env -i "$optional" -B -m "$probe" --trace-failure > artifacts/m13/failed.json
env -i .venv/bin/python -I -B -S test/rp_analyzer_quality/evals/experiments/m13/readback.py --phoenix
```

The separate command used once was `.venv/bin/python -B -m test.rp_analyzer_quality.evals.experiments.m13 --gemini-live`
with only the two designated variables supplied to its process. **Exclude it
from all rechecks.** Keep the ignored reservation. Never replay it in a
different checkout under this authorization.

## Rollback and review

Omit the integration switches and use the default runtime. Leave the optional
environment and local store isolated. Returning to the original base in a
separate checkout removes the experiment without changing the application.
Review the manual projection, recorded-event timing, failure accounting and
whether to authorize a future provider test under a separately agreed budget.
This work changes no R1 evidence behavior and supplies no protected, production
or model-quality evaluation. Further phases require an owner decision.
