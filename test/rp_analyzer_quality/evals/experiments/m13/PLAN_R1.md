# M1.3-R1 · Independent protocol

2026-12-12 · Independent Evaluation Agent `m13r1_eval` · Public B only · v0.4 Draft

## Custody and admission

Start at `538709e082e07e0555c64bb7c705e607dea177f9`. Preserve [PLAN.md](PLAN.md)
and the 256-token MAX_TOKENS record (unvalidated, 1/1 spent). No protected data,
A work, RP, BFF, new dependencies, production changes or later phases.
Delivery Lead owns commits, clean candidate, six actual trials, isolated Phoenix
and the entire R1 cloud budget. Implementation owns probe, exporter, SDK and
their unit checks. Producer `m13r1_data` owns the synthetic variants.
I own independent admission, expectations, failure controls, per-ID reconciliation,
collector GET and redacted reservation/receipt review. No other executor may send.

Pin CPython 3.12, `google-genai==3.6.1`, `m1.v1`, public rubric v1.1,
`uv.lock` SHA-256 `aa5ad7f0d1f654d5d3aacfbd3b843019c6225403ea743df5fc2d028b73f32cb1`.
Use a separate Phoenix 23.0.0 environment with OTel 1.46.1, OpenInference
0.1.48 and [requirements.txt](requirements.txt) SHA-256
`f2b2153ce1b92c5933f27374427baf654f9bf71d3af85e1aec7393543fe50a04`.

Regenerate twice in independent clean processes. Verify full ID sets, deliberate
omissions, one change per variant, unmodified originals and distinct markers.
The same request and items target failed attempt 101. Both log lists are empty.
Only C02 has page 1 and total zero. C03 withholds the total and pages.
Keep all marker content outside the generation request.

| Input | Required SHA-256 |
| --- | --- |
| 26 public cases | `d33e48cbb89ce0a436c62088f9de5766f0b0108c72c7955c97d3840ede340750` |
| Original B pair, 11 markers, eight scripts and SAMPLE | `9e6db4d08ca6232452ce07cffb351a97bc9591bb4a1687058b7bb3d882b9548e` |
| R1 synthetic inputs | `5c6f13e8fc5f4e8f30104a2ff0761047be4fe5c7149d2e99d6a3b7bebde95549` |

## Mandatory controls

Require exact original unittest inventories. Hash sorted full `TestCase.id()` strings,
each followed by LF, UTF-8 SHA-256. Verify original IDs separately from additions.

| Inventory | Size | Digest |
| --- | ---: | --- |
| Repository | 145 | `5c1ab555eb65372443718435d92a8330215aba67387693ad9f7ff1a82f8395cb` |
| checks | 4 | `255ef34843d08b872d0d0d22f59b2dd1149eb866243a082f484646d7d9ad2f3e` |
| telemetry_checks | 3 | `ac82642f5e4b8b96b3a68786b202f9a0b51d9c1d27f6ee103de4b3de829d81bd` |

Require these new method IDs below the m13 package. Run the first two suites in
base and the other two in optional. Run every parameter ID below exactly once in
its group. Count the groups separately from their subcases.

- `checks.GeminiBudget` · `test_r1_rejects_other_limits_and_changed_requests`,
  `test_r1_distinguishes_unchecked_invalid_and_valid`,
  `test_r1_reservation_allows_only_one_concurrent_sender`,
  `test_r1_preflight_rejects_unapproved_model_and_missing_configuration`.
- `review_r1.ProviderContract` · `test_serialized_request_and_response_states`,
  `test_redirect_cannot_resend`, `test_only_r1_can_reserve_before_dispatch`.
- `telemetry_checks.ExportBoundary` · `test_rejected_projection_keeps_investigation_and_score`,
  `test_bounded_acknowledgement_distinguishes_unknown_from_refusal`,
  `test_cli_errors_do_not_echo_arguments_or_exceptions`.
- `optional_review_r1.CollectorContract` · `test_cli_projection_in_all_modes`,
  `test_acknowledgement_preserves_both_business_results`.

Validate the external kit manifest before and after. Keep both scripts external,
unmodified, isolated and offline. Expect baseline exit 1 on each and require exit 0
on the candidate. B must move from 6/9 to 9/9 (zero/one rejected, CLI off/local,
STOP/MAX_TOKENS × complete/broken, no connect). SDK must move from 2/12 to 12/12
(three caps, exact payload, both STOP and MAX_TOKENS pairs, continuation, denial,
timeout, no connect). Any missing, duplicate, unexpected, skipped, failed, blocked
or wrong-environment check must be reported separately. Never shrink a denominator.
Any leak, unexpected endpoint or broken budget stops both real integrations.
After fixes require clean candidate SHA and independent offline rerun before use.

## Independent expectations

1. **CLI** · Cross off, local and failed with `free_text`, `step_reason`,
   `decision_reason`, `claim_id`, `stop_reason`, `total`, `returned`,
   `negative_total`, `bool_step`. Inject the original eleven markers as text.
   Only free text outside the projection may pass. Preserve the original result.
   Inspect actual CLI stdout redirected to JSON, stderr, logs, derived fields,
   in-memory spans, resources and decoded OTLP bytes. Require intact safe events
   and findings for valid input. Reject unsafe values before export, nonzero exit,
   fixed error and safe metadata only, zero contaminated batches, no raw errors.
2. **Collector** · Use synthetic HTTP with independent Protobuf bodies, one POST
   per three spans to the assigned loopback path, bounded read, no redirects or
   retries. Check C02 and C03 per reply. `empty` and `warning` lose zero, only
   the latter carries a safe warning. `one` and `all` fail delivery with 1 and 3
   lost respectively. `negative`, `excess`, `malformed`, `oversize`, `mime`,
   `redirect`, `unavailable` and timeout after sending fail with unknown loss.
   Pre-send refusal loses three. No server text. Require unchanged business
   hashes, grade and physical reads regardless of delivery.
3. **SDK** · Read serialized HTTP independently. Pin POST to the sole Gemini
   v1beta generateContent endpoint for `gemini-3.8-flash`, original synthetic
   input, instruction, schema, `status-v1`, default Thinking, no streaming.
   Only cap changes to 16,384. Require 30,000 ms SDK timeout, 30 s deadline.
   Reject 256, 16,385, altered body, wrong destination, second entry and redirects.
   No proxies, tools, continuation, retries, fallback or extra APIs. One fake send
   per dispatched attempt. Test temporary exclusive reservation before dispatch,
   contention, preflight, legacy switch and mutual exclusion.
   - `stop`, `limit`, `missing_usage`, `zero_usage`, `missing_id` require
     OK/true/true. Keep usage unknown distinct from zero, correlate locally.
   - `truncated`, `duplicate`, `extra`, `non_string`, `blank`, `overlong`
     require INVALID/true/false. Exactly one validation for each unique STOP.
   - `max_full`, `max_partial`, `continuation`, `safety`, `no_candidates`,
     `multiple` require INCOMPLETE. `denied` gives DENIED, `timeout` TIMEOUT,
     `rate_limit`, `unavailable` and wire error FAILED, preflight BLOCKED.
     All unchecked cases require false/null with zero validations.
   - Original off and failed scripts each require eight logical IDs, nine sends,
     two attempts only on retry, one on layered. Preserve parity.

## Real integrations

Freeze all code and tests before sign-off. Count only (C02, C03) × (off, local,
failed) × repetition 1. Reuse off and local. Keep labels and opaque joins on
the evaluator side. Require unique IDs, original 8-action/16-read/30-second limits,
items then logs for 101 per key, 12 reads, identical normalized state, report,
references, passing scores and order per case. C02 earns scoped absence and
complete stop. C03 stops denied with no absence finding. Neither diagnoses.
Off needs no collector packages or external I/O. At the owned non-listening port
require three lost per batch and each under 2 s. Independently run [readback.py](readback.py)
with one filtered GET on 127.0.0.1 port 16006. Require two local traces, six
measured spans, 11 root events at root end with `origin=record`, no failed traces.
If unavailable, retain off/failed contrast and mark GET and full parity unverified.

Gemini live = 1 for Delivery Lead only, independent of Phoenix availability.
Require all offline controls, tracing off, verified configuration in that process,
cross-worktree budget check and exclusive persistent `gemini-r1.attempt` before
dispatch via the R1 switch only. One trial (R1, status-v1, attempt 1). Preserve
reservation even on failure or uncertainty. No retries. Check redacted call ID
against reservation, candidate, model versions, prompt revision, SDK, cap, elapsed
time, finish, validation, provider ID presence, available token counts and physical
sends. Only one send with STOP/OK/true/true establishes one structured response.
Record preflight blocks and unstarted work separately. No inference about semantic
quality, stability, optimal budget or authorization for rollout.
