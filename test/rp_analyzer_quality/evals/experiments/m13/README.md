# M1.3-R1 · Integration probe

Run from the worktree root on the prepared macOS CPython 3.12 installation.
Use the [R1 protocol](PLAN_R1.md) and the [base and optional setup](../../../../../docs/phases/M1_3_HANDOFF.md#reproduction).
Keep the [original protocol](PLAN.md) and its 256-token run as historical evidence.
Use a separate worktree with fresh storage for R1.
Keep evaluator receipts in the ignored `artifacts/m13/` directory. For a fresh
optional environment, install the same root runtime and application in
`artifacts/m13/.phoenix`, then add the [extra pins](requirements.txt).
The default investigation requires none of those extra distributions.

```sh
probe=test.rp_analyzer_quality.evals.experiments.m13
base=.venv/bin/python
optional=artifacts/m13/.phoenix/bin/python
clean_run() {
  env -i PATH=/opt/homebrew/bin:/usr/bin:/bin "$@"
}
mkdir -p artifacts/m13
clean_run "$base" -B -m test.rp_analyzer_quality.evals.m1 prepare
clean_run "$base" -B -m test.rp_analyzer_quality.evals.checks
clean_run "$base" -B -S -m "$probe.samples"
clean_run "$optional" -B -m "$probe.samples_r1"
clean_run "$base" -B -m unittest -v "$probe.checks" "$probe.review_r1"
clean_run "$optional" -B -m unittest -v "$probe.telemetry_checks" "$probe.optional_review_r1"
```

These suites use mocked model transports. The optional checks inspect in-memory OpenTelemetry
spans and OTLP bytes, then exercise a bound, non-listening ephemeral loopback
port. Allow loopback for that control. Withhold local export and live execution on
any leakage, unexpected endpoint or budget-control failure. For independent
review, point KIT at the external directory containing SHA256SUMS. Check each
exit code separately and require zero on both R1 scripts.

```sh
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
clean_run "$optional" -I -B "$KIT/checks/m1_parallel_review_checks.py" B
clean_run "$base" -I -B "$KIT/checks/m13_r1_sdk_checks.py"
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
```

## Investigation comparison

Run each line once for a new admitted comparison. The local line requires
the dedicated Phoenix instance on `127.0.0.1:16006`. If unavailable, omit it
and the GET. Record the missing comparison. Reuse the off and local pairs for B0 and B2.

```sh
(
  set -euC
  umask 077
  clean_run "$base" -B -m "$probe" > artifacts/m13/off.json
  clean_run "$optional" -B -m "$probe" --trace-local > artifacts/m13/local.json
  clean_run "$optional" -B -m "$probe" --trace-failure > artifacts/m13/failed.json
  clean_run "$base" -I -B -S test/rp_analyzer_quality/evals/experiments/m13/readback.py --phoenix
)
```

Each evaluator receipt orders C02 then C03. Compare normalized investigation,
references, report, physical reads and independent grade using the recorded
hashes and score. Only the evaluator receives the trial join. In Phoenix project
`m13-local-403a87e`, match each returned trace ID to its investigation, the two
measured `read` children and the root events. The final check, verification and
stop events carry `origin=record` and the wrapper end time. Their order comes
from the submitted record. The probe measures no individual verification latencies.
Confirm collection by readback. A successful POST alone cannot establish B2.

A rejected projection withholds the events and published claim IDs, returns a
fixed error and sends no batch. The evaluator keeps the original grade and hashes.
Each local batch gets one POST. A zero-rejection warning keeps the warning category
only. Positive rejection counts fail delivery. An unreadable or ambiguous reply
leaves `lost_spans` null. The failure control uses a reserved, non-listening port
and expects all three spans lost. Stop only the dedicated Phoenix process.

## Provider boundary

Keep all integrations off by omitting the flags. Never include a provider
command in a demo, replay or routine check. Only the designated executor may
use `--gemini-live-r1`, with explicit R1 authorization and after independent
offline sign-off on the clean candidate. The legacy flag is rejected. Shut down
Phoenix before the provider attempt. Check the project-wide budget across
sessions and worktrees. Supply only `GEMINI_MODEL` and `GEMINI_API_KEY` to the
isolated process. Preserve the exclusive `artifacts/m13/gemini-r1.attempt`
reservation after any outcome, including timeout or crash. Keep the old
`gemini.attempt` untouched.

Only the original synthetic status text, fixed instruction and minimal schema
may enter one non-streaming generation. Use `gemini-3.8-flash`, SDK 3.6.1,
`status-v1`, default Thinking and a 30-second deadline. Only the output limit
changes to 16,384. No tools, redirects, continuation, retries or fallback.
A unique STOP candidate triggers validation. A skipped check records
`schema_checked=false` and `schema_valid=null`. A checked pair records true
or false for validity. Require one send, STOP, OK and both flags true for
compatibility. Keep only the redacted receipt. The model has no investigation role.
