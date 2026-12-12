# M1.3 · Integration probe

Run from the worktree root on the prepared macOS CPython 3.12 installation.
Use the [frozen protocol](PLAN.md) and the [R1 runtime setup](../../../../../docs/phases/M1_2_R1_HANDOFF.md#reproduction-on-the-tested-mac).
Keep evaluator receipts in the ignored `artifacts/m13/` directory. For a fresh
optional environment, install the same root runtime and application in
`artifacts/m13/.phoenix`, then add the [extra pins](requirements.txt).
The default investigation requires none of those extra distributions.

```sh
probe=test.rp_analyzer_quality.evals.experiments.m13
base=.venv/bin/python
optional=artifacts/m13/.phoenix/bin/python
mkdir -p artifacts/m13
env -i "$base" -B -m test.rp_analyzer_quality.evals.m1 prepare
env -i "$base" -B -S -m "$probe.samples"
env -i "$base" -B -m unittest -v "$probe.checks"
env -i "$optional" -B -m unittest -v "$probe.telemetry_checks"
```

Both suites use mocked model transports. The second inspects in-memory OpenTelemetry
spans and OTLP bytes, then exercises a bound, non-listening ephemeral loopback
port. It needs loopback permission. Withhold local export and live execution on
any leakage or budget-control failure.

## Investigation comparison

Run each line once for a new admitted comparison. The local line requires
the dedicated Phoenix instance on `127.0.0.1:16006`. If unavailable, omit it
and record the missing comparison. Reuse the off and local pairs for B0 and B2.

```sh
env -i "$base" -B -m "$probe" > artifacts/m13/off.json
env -i "$optional" -B -m "$probe" --trace-local > artifacts/m13/local.json
env -i "$optional" -B -m "$probe" --trace-failure > artifacts/m13/failed.json
```

Each evaluator receipt orders C02 then C03. Compare normalized investigation,
references, report, physical reads and independent grade using the recorded
hashes and score. Only the evaluator receives the trial join. In Phoenix project
`m13-local-403a87e`, match each returned trace ID to its investigation, the two
measured `read` children and the root events. The final check, verification and
stop events carry `origin=record` and the wrapper end time. Their order comes
from the submitted record. The probe measures no individual verification latencies.
Confirm collection by readback. A successful POST alone cannot establish B2.

## Provider boundary

The separate `--gemini-live` command is reserved for the single authorized
executor after the controls pass. It reads only `GEMINI_MODEL` and
`GEMINI_API_KEY` from that process and disables tracing. Never include it in a
replay. It exclusively creates `artifacts/m13/gemini.attempt` before sending.
Keep that marker even on timeout or crash. The reservation covers this worktree,
so the executor must also enforce the project-wide budget across checkouts.

Only the synthetic status text, fixed instruction and minimal schema may enter
the single generation. The SDK and HTTP transport disable retries, continuation,
tools and redirects. Unknown usage stays null. Only status and safe metadata
survive validation. The model has no investigation role. Omit both integration
flags to disable all external I/O. Stop only the dedicated instance launched for
the comparison.
