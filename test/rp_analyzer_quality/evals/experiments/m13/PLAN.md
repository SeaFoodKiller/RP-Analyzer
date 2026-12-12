# M1.3 · Independent protocol

Independent Evaluation Agent · 2026-12-12 · Frozen before results
Base `403a87ef15d8f3ba4953949749998319b4c99ce0` · [public v1.1](../../rubrics/m1-v1.1.md) · `m1.v1`

## Inventory and custody

Cold-rebuild the unchanged public collection (SHA-256
`d33e48cbb89ce0a436c62088f9de5766f0b0108c72c7955c97d3840ede340750`).
Select C02 then C03, once each for off, working local export and failed local export.
These six keys are the entire investigation comparison. Reuse off for B0 and local
for B2. Each invocation gets a fresh offline source, opaque identity and the
original policy (8 actions, 16 reads, 30 seconds). Never feed grade, label or
trial mapping to the investigation or exporter. Keep the join of key, trial,
investigation and trace in evaluator custody. Compare every assigned key, count
missing, duplicate and failed rows, and report blocked arms separately.

Both outcomes require the failed attempt and retry binding, then the original
attempt's log read. A successful first page with total zero earns scoped absence
and a complete stop. Denial leaves the total unknown, no absence, a permission
gap and a denied stop. Both must earn all applicable grade stages. No diagnosis.
Use producer-owned synthetic controls only. Freeze the provider input as
`samples.SAMPLE` with a fixed instruction and schema. Pin the producer bundle at
`9e6db4d08ca6232452ce07cffb351a97bc9591bb4a1687058b7bb3d882b9548e`.
Admit the sample, scripts and fake credentials by cold regeneration before use.

## Export contract

Permit only opaque random identifiers, operation/node and fixed claim kind,
span kind, step and attempt numbers, bounded outcome/reason/disposition enums,
coverage/counts, versions, duration, model and prompt revision, safe token counts
and fixed instrumentation/project metadata. Mark observations reconstructed
from steps as recorded. Use actual timing only for measured calls. Inspect
span names, attributes, events, links, errors, status and description, resource,
serialized export and application logs on success and failure. Inject synthetic
sentinels for log, prompt, response, credentials, header, URL, attachment,
restricted row, error, case label and answer. Any sentinel, forbidden field,
unfiltered exception or unintended endpoint fails the check. Keep export and
live execution disabled on leakage.

## Precommitted checks

| ID | Evidence required |
| --- | --- |
| B0 | Unmodified 145 checks pass with no skips. Both off trials pass with zero external calls, no provider configuration or Phoenix required. |
| B1 | In-memory export plus inspection of actual serialized fields and logs satisfies the contract above, including exceptional paths. |
| B2 | In a dedicated loopback Phoenix project read back two distinct trace IDs, joined to investigations, read actions and results, verification and stop. Require a redacted retrieval receipt. Sending or buffering alone earns no credit. |
| B3 | For each case compare the complete `ledger.semantic_record`, citations, report, `grade` and ordered physical operation/subject pairs across all three modes by value or canonical digest. Require equality, successful delivery in local mode and explicit bounded loss at a task-owned failing endpoint. If Phoenix is unavailable report only the off/failure contrast and mark B2 and full parity unverified. |
| B4 | Script success, timeout, denial, missing usage, explicit zero usage, missing provider ID, retry and layered spans. Compare each off and failed-export outcome. Require one physical send per attempt, two attempts under one logical ID only for retry, one for layered spans, unknown usage distinct from zero and no provider traffic. |
| B5 | Only the explicitly authorized executor may reserve one attempt before sending. Require B1, trusted endpoint, synthetic-only payload and mocked locked SDK failure showing one send, no retry, 30,000 ms timeout, non-streaming and at most 256 output tokens. No list, count, tools or fallback. Review only a sanitized receipt for one observed generation, latency, model/prompt versions, available token counts and in-memory validation of exactly two short string fields `expected` and `actual`. No answer or cost estimate. Timeout or uncertainty spends the budget. |

Record unauthorized B5 as NOT_RUN, missing prerequisites as BLOCKED and unsuccessful
or uncertain sends explicitly. Never repeat a live call. Keep transport, local
collection and simulation conclusions separate. This probe carries no M1.2
credit, model accuracy claim or release authority.
