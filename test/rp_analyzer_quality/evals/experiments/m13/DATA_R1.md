# M1.3-R1 public input receipt

Producer `m13r1_data` · 2026-12-12 · base `538709e082e07e0555c64bb7c705e607dea177f9`.
[Generator](samples_r1.py) SHA-256 `746da71db8cb9ed86d8f7629f4401d4ec179d8bc963ef0334f723f94e4e3f339`.
All inputs are deterministic, public and synthetic. No seed, investigation, network,
credentials or stored run required. The evaluator owns admission and expectations.

## Two cold builds

Run from the worktree root with the prepared CPython 3.12.16 environments.
Both runs gave the same three digests. The last command builds the full public
collection in memory and uses the optional OTLP package for the R1 bundle.

```sh
set -eu
probe=test.rp_analyzer_quality.evals.experiments.m13
for run in 1 2; do
  env -i PATH=/opt/homebrew/bin:/usr/bin:/bin .venv/bin/python -B -S -m "$probe.samples"
  env -i PATH=/opt/homebrew/bin:/usr/bin:/bin artifacts/m13/.phoenix/bin/python -B -m "$probe.samples_r1"
done
```

| Collection | Bytes | SHA-256 |
| --- | ---: | --- |
| Public M1, 26 IDs checked against the original inventory | 72,889 | `d33e48cbb89ce0a436c62088f9de5766f0b0108c72c7955c97d3840ede340750` |
| [Original B](samples.py), two cases, 11 markers, eight scripts | 7,753 | `9e6db4d08ca6232452ce07cffb351a97bc9591bb4a1687058b7bb3d882b9548e` |
| R1, 9 projection changes, 11 collector replies, 20 SDK replies | 150,543 | `5c6f13e8fc5f4e8f30104a2ff0761047be4fe5c7149d2e99d6a3b7bebde95549` |

## Input checks and provenance

- The two original requests and item lists match. Only outcome, total and pages
  differ in the first read. Both log lists are empty. C03 deliberately omits
  the total and pages. All 11 distinct markers are absent from the provider input.
- Each `PROJECTIONS` key gives a single path and replacement. I checked that
  undoing that one edit on a sample record restored the original and that the
  source stayed unchanged. Only `free_text` adds an optional measurement.
- `otlp_replies` varies the rejection count against `warning`, with the same
  marker message. I decoded the five counts independently using Protobuf.
  Other variants remove the body, truncate one byte, pad the message past
  the wire limit, change MIME type or change HTTP status.
- `SDK_REPLIES` derives from the original scripted success with a common R1
  model version. Each 200 variant changes text, finish reason, candidate
  count, usage or response ID. `max_partial` varies finish against `truncated`
  and text against `max_full`. Missing usage, explicit zeros, absent ID and
  absent candidates are intentional. Three HTTP errors share a message.
  All reply tuples within each family were distinct.
- Dictionary keys are the input IDs. Only the field changes and transport
  payloads enter the respective mocks. Transport faults without a reply
  belong to the test harness. The digests cover sorted, indented UTF-8 JSON
  with one final newline and hex-encoded Protobuf bodies.
