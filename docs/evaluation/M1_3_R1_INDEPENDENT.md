# M1.3-R1 · Independent assessment

Signed by Independent Evaluation Agent `m13r1_eval` · 2026-12-12 · Public B only · [Handoff](../phases/M1_3_R1_HANDOFF.md)

## Scope and admission

I froze [the inventory](../../test/rp_analyzer_quality/evals/experiments/m13/PLAN_R1.md)
at `0231a0e0908687848cd9b4939fc0e68de55eda08` on
`538709e082e07e0555c64bb7c705e607dea177f9`. I checked clean candidate
`465dbe6ef9e2e340139a9a8cdcae4c30a2bfc8f3` before signing off on
the offline controls. Its changes were confined to m13. Original plan, input generator, optional
pins, root lock, readback, application, grading and runner were unchanged.
I ran software tests with public copies and synthetic transports. The lead owned
all six assigned investigations, services, configuration and sole live budget.

I repeated both [cold-build commands](../../test/rp_analyzer_quality/evals/experiments/m13/DATA_R1.md)
twice in fresh processes and admitted the producer’s three bundles. All full
SHA-256 values matched the freeze, including on the clean candidate.

| Bundle | Bytes | SHA-256 prefix | Independent admission |
| --- | ---: | --- | --- |
| Public M1 | 72,889 | `d33e48cbb89ce0a4` | 26 distinct IDs. C02/C03 share subject 101, request, items and retry. Only outcome, total and pages change in the original read. |
| Original B | 7,753 | `9e6db4d08ca62324` | 11 distinct markers outside SAMPLE, eight scripts and nine fake sends. |
| R1 | 150,543 | `5c6f13e8fc5f4e8f` | Nine detached projection edits, 11 HTTP/Protobuf replies, 20 SDK fixtures. I checked changed paths, rejection counts, malformed and oversize messages, omitted usage and ID, explicit zero and missing candidates. |

## Offline reconciliation

I used the [runbook](../../test/rp_analyzer_quality/evals/experiments/m13/README.md)
with an empty environment plus PATH. Both Python environments used CPython
3.12.16 and google-genai 3.6.1. Only the optional environment contained
Phoenix 23.0.0, OpenTelemetry SDK 1.46.1 and OpenInference conventions 0.1.48.
I compared full discovered, started and successful unittest IDs, verified the
three frozen SHA-256 inventories after separating the named additions, and
checked successful subtest IDs against their planned sets.

| Suite | Required | Found | Ran | Passed |
| --- | ---: | ---: | ---: | ---: |
| Original groups in order (47, 17, 12, 11, 44, 14) | 145 | 145 | 145 | 145 |
| SDK implementation (4 existing + 4 new) | 8 | 8 | 8 | 8 |
| Telemetry implementation (3 existing + 3 new) | 6 | 6 | 6 | 6 |
| [Independent SDK](../../test/rp_analyzer_quality/evals/experiments/m13/review_r1.py) | 3 | 3 | 3 | 3 |
| [Independent CLI and collector](../../test/rp_analyzer_quality/evals/experiments/m13/optional_review_r1.py) | 2 | 2 | 2 | 2 |

In the first restricted invocation all eight script subcases failed the
fault-port assertion. I confirmed a loopback bind returned EPERM. With permission
to bind the non-listening port, both optional suites passed twice at the same SHA.
The accepted runs had zero missing, extra, duplicate, skipped, failed or errored IDs.

| Unmodified external check | Lead baseline | Independent candidate |
| --- | --- | --- |
| B | 6/9, exit 1. Two marker copies per CLI mode, two one-span refusals reported as zero loss. | 9/9, exit 0. Both CLI modes rejected the projection, zero copies and connections. Two POSTs, losses [1, 1], delivery failed. |
| R1 SDK | 2/12, exit 1. Only the 16,385 rejection and no-connect checks passed. | 12/12, exit 0. Locked body, budget limits, validation states and no-connect checks passed. |

I verified the external manifest before and after. The [runbook](../../test/rp_analyzer_quality/evals/experiments/m13/README.md)
gives the separate invocations. These control counts overlap in behavior and
carry no model-quality score.

- **CLI.** 27/27 projection and mode combinations, each on both cases. The
  three free-text controls kept the expected events and findings. All 24
  unsafe combinations returned nonzero with a fixed projection error, no
  events or published IDs, no encoding and no POST. No marker surfaced in
  redirected JSON, standard error, logs, in-memory spans, resource or wire.
  I checked decoded attributes and events against independent readback expectations.
- **OTLP.** 13/13 paired controls. Empty and warning lost zero. Only warning
  carried a safe category. Partial and full rejection lost one and three
  respectively. Negative, excess, malformed, oversize, wrong MIME, redirect,
  HTTP 503 and post-send timeout reported unknown. Pre-send refusal lost
  three. Each batch had one attempted POST. Report, references, semantic
  record, physical reads and independent grade remained identical to off.
- **SDK.** 22/22 response and fault states. I inspected serialized requests
  against an independent body, endpoint and 30,000 ms timeout. R1 retained
  the synthetic input, instruction, schema and default Thinking, changing
  only the output limit to 16,384. The 30 s alarm bounds generation.
  Five valid and six invalid STOP controls each called validation once.
  The remaining 11, including both MAX_TOKENS inputs, returned unchecked/null
  with zero validations. I also checked redirect rejection, exclusive
  reservation before mock dispatch, blocked reuse, old flag and mutual exclusion.
  The concurrency test admitted one of two contenders.
- **Legacy scripts.** All eight ran in off and failed modes. Nine sends per
  mode, one extra attempt for retry and one send for layered spans. The original
  `gemini-2.5-flash` target remains restricted to MockTransport. I separately
  tested its rejection before dispatch with a plain fake transport and a
  dispatch-blocked HTTPTransport. R1 preflight accepts only `gemini-3.8-flash`.

## Local comparison

I ran the standard-library checker once against the lead’s six new receipts
and the dedicated service while the candidate was clean.

```sh
check=test/rp_analyzer_quality/evals/experiments/m13/readback.py
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin .venv/bin/python -I -B -S "$check" --phoenix
```

One filtered GET to the loopback project matched both local traces. The result
contained six measured spans and no failed-export spans or further page.
All 11 events had `origin=record` and the root end time. Only the investigation
and two ordered reads per trace had measured intervals. The API omits some
resource and scope metadata, checked separately before export.

| Case | Local trial | Investigation | Trace | Spans / events | Local / failed ms |
| --- | --- | --- | --- | ---: | ---: |
| C02 | `a61004ae73` | `24dda9b661` | `7a8aa83322` | 3 / 6 | 484 / 268 |
| C03 | `18931f1e19` | `5efb9784fa` | `e351d7ec87` | 3 / 5 | 3 / 202 |

All six assigned keys completed with distinct opaque identities. Zero missing,
extra, duplicate, blocked, timed-out or failed investigations. Each read items
then logs for 101, 12 reads in total. Both deliberate export timeouts lost
three spans apiece in less than two seconds. Off recorded zero spans.

C03 retained the failed attempt and retry findings, each with two checked
references. Denied access left the log total unknown and the stop denied.
C02’s complete zero-row query supported scoped absence with three checked
references and a complete stop. All applicable grade stages passed. No case
diagnosed a cause. Full hashes matched across modes. Prefixes below also
match the [original comparison](M1_3_INDEPENDENT.md#parity-and-failure-evidence).

| Case | Normalized record | Report | References | Ordered reads | Grade |
| --- | --- | --- | --- | --- | --- |
| C02 | `2d7e77e9feb527bb` | `b124106343c3916e` | `80382e8bc024ad7f` | `2c4be3c9e897906b` | `027fe710c2276fa8` |
| C03 | `34a7991843bc8a95` | `898adb9cf125ba59` | `986c07895204578d` | `2c4be3c9e897906b` | `27aaa01bb209df42` |

## Provider receipt

The [historical attempt](M1_3_INDEPENDENT.md#single-real-request) used a 256-token
cap and spent 1/1 with MAX_TOKENS. Validation never ran. Its old false field
does not demonstrate a schema failure.

I matched the sanitized R1 receipt to the clean candidate above and the
complete call ID in its exclusive `gemini-r1.attempt` reservation. The receipt
contained only the expected metadata. It identified M1.3-R1, call prefix
`252660b4e3`, attempt 1, one physical request, requested and returned model
`gemini-3.8-flash`, prompt `status-v1`, SDK 3.6.1, cap 16,384 and elapsed
time 4,396 ms. The provider ID was present. Reported usage was 26 prompt,
10 candidate, 202 thought and 238 total tokens.

**R1 passed the single-response criterion.** Finish was STOP, status OK,
`schema_checked=true` and `schema_valid=true`. The lead reports the R1
budget spent, 1/1. No replay. I checked the receipt and reservation without
access to credentials, provider content, live transport or billing records.
The result supports one completed, structurally valid response at this setting.

This is first-line integration evidence only. No inference about causal accuracy,
model stability, optimal cap, protected evaluation, real RP/BFF, production
suitability or later phases. The owner decides acceptance after second-line review.
