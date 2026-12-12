# M1.3 · Independent integration receipt

2026-12-12 · First line · Public development inputs only · [Handoff](../phases/M1_3_HANDOFF.md)

The independent comparison found the same investigation result for each input in all
three modes. The loopback collector returned both local traces. Both deliberately
failed batches were lost and both investigations finished. The sole Gemini attempt reached the output limit. Structured compatibility remains unverified.

## Revisions and custody

- Base `403a87ef15d8f3ba4953949749998319b4c99ce0`. The [plan](../../test/rp_analyzer_quality/evals/experiments/m13/PLAN.md)
  was frozen by independent evaluator `shared_eval` at `0e2c1b80d342f91cbe7d99c4bfb3040956da7b2e` before observing results.
- Tested B revision `eed684613fdb87674cfd8d7461926f09351fd9eb`. Producer `parallel_data` supplied
  [samples.py](../../test/rp_analyzer_quality/evals/experiments/m13/samples.py).
  Implementation agent `b_impl` supplied the probe and separate test entry points.
  The lead ran the checks and six investigations. The evaluators made zero model requests and ran no additional investigations.
- Independent admission signed by `shared_eval`. The 26 public cases retained SHA-256
  `d33e48cbb89ce0a436c62088f9de5766f0b0108c72c7955c97d3840ede340750`.
  Two cold regenerations with `.venv/bin/python -B -S -m test.rp_analyzer_quality.evals.experiments.m13.samples`
  each produced 7,753 bytes at SHA-256 `9e6db4d08ca6232452ce07cffb351a97bc9591bb4a1687058b7bb3d882b9548e`.
  Requests, items and target 101 matched. Both log lists were empty. Only C02 had a successful page 1 and total 0.
  C03 had denied access, unknown total and no pages. All eleven markers were distinct and absent from the synthetic provider input.
  Eight scripts covered missing and zero usage, absent provider ID, a two-attempt retry and a one-transport layered call.
- Independent review signed by `b_eval`. I reviewed the tested code and lead's test results,
  reconciled the ignored receipts and independently queried the dedicated collector. The
  [readback checker](../../test/rp_analyzer_quality/evals/experiments/m13/readback.py)
  uses only the standard library. It is a separate audit addition after the tested revision.
  The frozen protocol and candidate are unchanged.

## Execution against the plan

| ID | Observation | Disposition |
| --- | --- | --- |
| B0 | Original suite 145/145 with zero skips. Two off trials completed under macOS network denial with an empty environment, no optional collector packages and no external calls. | Pass |
| B1 | Two export boundary tests passed. The memory spans and decoded OTLP were checked with eleven synthetic markers, including sensitive contents and exception paths. The stored investigation fields also matched independent expectations. | Pass for covered paths |
| B2 | One filtered GET returned exactly six spans across the two expected local traces and no failed-export spans. | Pass |
| B3 | Six planned, six completed, zero missing, duplicate, additional, blocked, timed-out or failed investigations. Twelve source reads. Two export timeouts and six spans lost as planned. | Pass |
| B4 | One parity test covered all eight scripts in both modes. Four SDK and budget tests passed. Zero skips across these and B1. | Pass in simulation |
| B5 | One reserved send, `MAX_TOKENS` after 3,792 ms, no validated pair. Budget spent. | INCOMPLETE · criterion failed |

B0 and B2 reuse the off and local arms of B3. No score was added to the R1 public
ledger or the formal R2 run. The input and grade contracts remain `m1.v1` and public
`m1-v1.1`. The application still owns the findings and stop reason.

### What the collector showed

The lead used CPython 3.12.16 and the [isolated dependencies](../../test/rp_analyzer_quality/evals/experiments/m13/requirements.txt)
including Phoenix 23.0.0, OpenTelemetry SDK 1.46.1 and OpenInference semantic conventions 0.1.48.
After the six trials I queried `127.0.0.1:16006` using only
`GET /v1/projects/m13-local-403a87e/spans`, filtered by all four generated trace IDs.
There was no next page, proxy or redirect. The following IDs and SHA-256 values
are prefixes. The test compared full values.

| Evaluator case | Trial | Investigation | Local trace | Measured spans | Recorded events | Local / failed export ms |
| --- | --- | --- | --- | ---: | ---: | ---: |
| C02 | `f45b5a56cf` | `2b8ab6b457` | `e4bf603d8f` | 3 | 6 | 143 / 275 |
| C03 | `f035337b53` | `a7d6b4aa1d` | `276530275c` | 3 | 5 | 3 / 203 |

For investigation `a7d6b4aa1d`, the `investigate` root carried only the opaque
investigation ID and its span kind. Both `read` children pointed to that root.
Their intervals were ordered within the root. The first read obtained two items.
The second read asked for logs. The recorded outcome was denied with no count.
Verification retained the failed attempt and unique retry with two checked references
each. The stop was denied. On the evaluator side, trial `f035337b53` tied that trace
to C03, its permission gap and passing proposal, verification and report checks.

Investigation `2b8ab6b457` followed the same read order. C02's complete search
returned zero of zero. A third verified finding with three checked references
supported scoped absence. The stop was complete. Neither investigation diagnosed a cause.
All decision events carried `origin=record` and the root end time. Only the wrapper
and reads had measured intervals. The trial, case, subject, evidence IDs, report,
independent grade and hash comparisons stayed outside Phoenix.

### Parity and failure evidence

The checker matched the full normalized record digests to both repetitions of the
[public R1 run](../phases/M1_2_R1_HANDOFF.md#formal-evaluation) `ed998227d40044918764de34e1844e75`.
For each case all three modes agreed on the full grade, report, references and ordered
physical calls. I also matched the R1 physical and grade digests to the independently
specified values. Each trial read items for 101 followed by logs for 101 under the
original 8-action, 16-read, 30-second limits.

| Case | Normalized record | Report | References | Ordered reads | Grade |
| --- | --- | --- | --- | --- | --- |
| C02 | `2d7e77e9feb527bb` | `b124106343c3916e` | `80382e8bc024ad7f` | `2c4be3c9e897906b` | `027fe710c2276fa8` |
| C03 | `34a7991843bc8a95` | `898adb9cf125ba59` | `986c07895204578d` | `2c4be3c9e897906b` | `27aaa01bb209df42` |

The failed exporter reserved a non-listening local socket and allowed 200 ms
for socket I/O. Each batch was attempted once. Total export time includes encoding
and initialization. Both timeouts fell below the two-second test bound and each
lost three spans. Off emitted no spans and allocated no trace IDs.

As an additional audit I rejected 14 in-memory mutations of receipt copies, including
missing and duplicate trials, a substituted retry target, changed grade or digest,
denied access misreported as zero, unaccounted loss and an excessive export delay.
A hand-built trace passed and ten altered copies failed, including an orphaned read,
a missing decision, forbidden metadata, an exception and an invented event time.
These checks required no new investigations or exports.

### Redaction and transport boundaries

I reviewed [telemetry_checks.py](../../test/rp_analyzer_quality/evals/experiments/m13/telemetry_checks.py)
and the encoder against the frozen allowlist. The lead's tests inspected the in-memory
resource, scope, attributes, events, links, status descriptions, serialized OTLP,
captured application logging and standard streams. Forbidden keys and unsafe values
were rejected before posting. The provider error and exporter failure paths retained
only bounded metadata. My separate readback checked exact root, child and event
attributes, status, timing and trace relationships. Resource and instrumentation
scope checks rely on the pre-export tests because the REST projection omits them.

The scripted transports covered success, timeout, denial, missing usage, explicit zero,
missing provider ID, retry and layered spans. Each mode exercised nine mock sends
for eight logical calls. The retry had two numbered attempts under one call ID.
The layered example had two spans for one send. Missing usage stayed unknown,
zero stayed zero and no provider ID was needed for correlation. The parity check
compared attempt results after removing timings. It exercised simulated failure
without provider traffic.

### Single real request

The lead was the sole authorized executor. The lead reported that a wrapper
preflight stopped on an extra format filter before any reservation or send.
After that filter was removed the executor used the same tested probe. I checked
only the sanitized provider receipt and its matching reservation. No credentials,
provider output or configuration were needed for review.

The [adapter](../../test/rp_analyzer_quality/evals/experiments/m13/gemini.py)
and mocked transport checks pin the target, body, non-streaming generation,
`HttpRetryOptions(attempts=1)`, 30,000 ms timeout and 256 output tokens.
The transport rejects a second entry, a redirect destination and any different
request body. Automatic continuation and tools are disabled. Local validation
requires exactly two short, nonblank strings named `expected` and `actual`.

The sanitized receipt matched the exclusive reservation. It recorded one physical
request at attempt 1 with google-genai 3.6.1, requested and returned model
`gemini-3.8-flash`, prompt `status-v1` and a provider ID present. Usage was
26 prompt, 8 candidate, 244 thought and 278 total tokens. Status was
`INCOMPLETE`, finish reason `MAX_TOKENS` and `schema_valid=false`.
The adapter validates only completed responses. This stop therefore left the
schema criterion unmet. No retry was allowed. Phoenix was off for this request.
No cost or correctness estimate follows.

## Recheck without new trials

From the B worktree with the original ignored receipts, run the first command
offline. The second also needs the original local project available. Both commands
are read-only. The [runbook](../../test/rp_analyzer_quality/evals/experiments/m13/README.md)
records the separate software checks and investigation controls.

```sh
check=test/rp_analyzer_quality/evals/experiments/m13/readback.py
env -i .venv/bin/python -I -B -S "$check"
env -i .venv/bin/python -I -B -S "$check" --phoenix
```

Keep both integrations off by omitting the flags. Never repeat the live attempt.
This experiment leaves the R1 evidence issues, historical results and architecture
status unchanged. It provides no blind evaluation, attribution accuracy, production
qualification or release authority. The next decision belongs to second-line review.
