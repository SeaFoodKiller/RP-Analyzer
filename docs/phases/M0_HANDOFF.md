# M0 technical feasibility · First-line handoff

12 December 2026 · Draft architecture v0.4 · Pending architect review and owner decision

The synthetic failure is reproducible. The public controls and the clean Mac graph support review of a strictly offline M1 subset. One live synthetic retry pair is identifiable in RP. Its final error lacks the assertion amounts. The [compatibility matrix](M0_COMPATIBILITY.md) scopes each result and its retest. See [M0 criteria](M0.md) and [independent controls](../../test/rp_analyzer_quality/contract/M0_CASES.md).

## Revision and boundaries

- **V1** · `git ls-remote https://github.com/SeaFoodKiller/RP-Analyzer.git refs/heads/dev` returned `cbdb5cd9b5aacf040d1fec5fb1ca7889c1290f53` twice. Local origin has a different owner. Local dev and the new worktree for `m0/technical-feasibility` started at that exact object. Identify the candidate with `git rev-parse HEAD` and inspect `git diff --stat cbdb5cd HEAD`. The candidate SHA is supplied with the handoff.
- **V2** · macOS 26.6 arm64, CPython 3.12.16 via uv 0.13.10. Default python3 was 3.10.0. Project 0.1.0 requests Python ≥3.12, google-genai ≥3.6.1, uv_build ≥0.13.10 and <0.14, pytest ≥9.2.0 in dev. Tests use the standard library. The [build record](../../labs/m0/packaging/BUILD.md) pins the selected runtime and incremental artifacts.
- **V3** · Main initially had modified dependency files, untracked labs, experiments, local settings and ignored environment/history. Concurrent activity moved main from `4c8b4c0` to `20e398e`. The separate dev checkout gained local settings in a tracked example and local history. The M0 checkout started clean with the empty template, no private environment or venv. `GEMINI_API_KEY` and `GEMINI_MODEL` were absent in the execution process and available in local configuration. `RP_API_KEY` became available in the owner-designated dev template. The read probe extracts that key in memory without executing the file. Credentials and private settings stay outside the candidate.
- **V4** · Changes comprise removable probes in [labs/m0](../../labs/m0/), a [public fixture](../../test/rp_analyzer_quality/evals/datasets/dev/clearing/evidence/m0-v1.json), [contract checks](../../test/rp_analyzer_quality/contract/), this handoff, the matrix and an HLD link. The root lock, original labs, package and Dashboard are outside the change.

## Replay from the M0 checkout

Use a locally installed Python 3.12. Commands below use the Mac host. Set `DASHBOARD` to the owner-designated Dashboard checkout with its existing TypeScript installation. Set `RP_CONFIG` to the designated local configuration path only for the optional single-sample check. Supply paths without passing any secret values. No command creates RP data.

```sh
PY="$(uv python find --offline --no-cache 3.12)"
git check-ignore -v artifacts/m0/replay-r2/tests.txt .env
# E1, E2, F1, Q1
"$PY" -B -S labs/m0/evidence.py
"$PY" -B -S labs/m0/fake_model.py
"$PY" -B -S -m unittest discover -s test/rp_analyzer_quality/contract -p 'test_m0_*.py' -v
# B1–B3, isolated Dashboard method
NODE="$(node -p process.execPath)"
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' "$NODE" labs/m0/bff.cjs "$DASHBOARD"
# P1, P2, G1–G5. Run prepare once with the approved PyPI source on a fresh machine.
"$PY" -I -S labs/m0/packaging/probe.py prepare
"$PY" -I -S labs/m0/packaging/probe.py
# L1, L3–L5. Only on the designated Mac when authorized.
"$PY" -I -B -S labs/m0/mac_public.py
"$PY" -I -B -S labs/m0/mac_public.py --sample-config "$RP_CONFIG"
```

The integrated rerun used macOS network denial for synthetic checks, the BFF control and the separate build acceptance. Ignored summaries are in `replay-r2/`, `test-r2/` and `fake-r1/` beneath `artifacts/m0/`. Recreate from pinned inputs if absent. The fixture SHA-256 is `71d3b4722c5e7505d70eb66fe69e7b79cf932fe8998b072bed8e831cc25d7df3`. The replay code SHA-256 is `68bf145efedb1021d5c8fa1203ec251c008caf54b909d42c3035100658e80e63`.

## M0-01 · What identifies the failure

**E1** · Fixture m0-v1 selects launch 61 and final statistical leaf 102. Its only retry record points to failed attempt 101. Non-statistical step 111 owns log 521 and assertion settle-1. Another case 103 has the same display name. Event time 10:00:29Z precedes cutoff 10:01Z and capture 10:02Z on 1 December 2026. The explicit synthetic binding and structured assertion are trial inputs. Their live representation needs confirmation.

**E2** · A is USD 125450.00 − 125400.00 = +50.00. B matches a separately stipulated inventory snapshot, 2,508 units × USD 50.00, rounded once to cents, half even, tolerance 0.00. The toy rule applies from 1 November 2026 inclusive through 1 January 2027 exclusive. Its origin, independence, validity, attempt, batch and currency are checked within the fixture. Live provenance is unresolved. C remains a hypothesis about the expected input. D requires tracing the bad input and reproducing the discrepancy by changing it alone. E proposes the unused source check for one remaining unit. A denied, exhausted or unaffordable check retains existing facts. The probe makes no causal decision.

**L1** · The restricted process initially could not connect. Direct Mac loopback with the fixed host `rp-2607.localhost:18080` returned UI HTML, API build 5.15.6, healthy BFF and plugin manifest 0.6.0-rc4 at 03:47:29 UTC. BFF binary identity is unobserved.

**L2** · The owner separately authorized provisioning one new sandbox. After a 404 precheck, a single POST created `rp_analyzer_m0_sandbox` at 03:40:39 UTC (201). GET confirmed the exact internal project, explicit membership and a default launch page with zero total and zero entries at 03:41:44 UTC. The owner then switched scope to existing projects. The empty project is retired from this experiment and excluded from all subsequent reads. No seeded launches, assignments, classifications, comments or cleanup. Creation is excluded from replay. [RP 5.15 project endpoint](https://developers.reportportal.io/api-docs/service-api/versions/5.15/create-project/)

**L3** · The owner authorized existing demo projects. The probe selects only RISK, where the supplied account has explicit PROJECT_MANAGER membership and a global administrator role. It checks membership without an admin override and uses the same credential for both GET paths. Service-account and least-privilege compatibility remain open. The executive demo seeder identifies the target stream, seed markers and retry-exhausted case. From the ten-entry bounded window for that name and seed step, three launches originally matched. The probe pins one by a SHA-256 prefix of its UUID, checks the seed metadata and follows one case only. A missing pin stops replay.

**L4** · On RP 5.15.6 one page returned 26 items including 25 statistical leaves (21 passed, 4 failed), consistent with launch counters. One retry page contained two retried leaves. The selected leaf had one prior failure and one final failure. Numeric IDs and UUIDs agreed across the retry member and detail reads. The original detail lacked launchId. The launch-scoped leaf's retry reference, exact case ID, shared suite parent and ordered times together bound that attempt. Both STEP records indicated no children or nested steps. The original item's scoped log request returned zero rows with explicit zero total. The final request returned one of one, with matching itemId and an event inside that attempt. The generic synthetic failure has no recoverable expected/actual pair. This is insufficient for A on the live record.

**L5** · The BFF final inspector returned 200 and matched project, launch, item ID, UUID, case, failed retry ID, two attempts, exhausted status and log ID, time and message. The prior inspector returned 404. History depth requested was 30. The event occurred at 2026-11-28T03:58:03.792Z before the launch-end cutoff 04:00:59.792Z. Capture was 2026-12-12T03:47:29–30Z, with BFF collectedAt 03:47:30.021Z. This is a later read of current state, with no historical immutability guarantee. Local redacted receipt `artifacts/m0/replay-r2/reader.txt` has SHA-256 `5ce26defa686fb40256af350be1e38e37cb4ff5410addd1c189a99864d5e16cc`.

**S1** · Dashboard local HEAD `3d0184addc92fa56bc91e011de625169a3769bad`, branch `v1.1-product-craft`, two ahead with four pre-existing untracked entries. `CURRENT_RELEASE.md` and `RELEASE_MANIFEST.json` name 0.6.0-rc4, frozen source `808b1e85d7fb2155b16bb751587dc47d54a1209b`, chart 0.3.0-rc.4. `git diff --stat 808b1e8 HEAD -- bff prototype deploy` was empty there. Rollback 0.5.7 is [the specified comparison](https://github.com/SeaFoodKiller/rp-portfolio-dashboard/tree/bfdc56bf98742b8db0dc898397c8cdbb9f0c4c69). Read its local Git object. `git diff bfdc56b HEAD -- bff/src/project/service.ts` shows the inspector method is unchanged. Authentication, routes, client and leaf selector have other differences.

**S2** · Static sources in that checkout are `02_API_DISCOVERY.md`, `output/project-dashboard-implementation/IMPLEMENTATION_CONTRACT.md`, `bff/src/{auth,rpClient,server}.ts` and `bff/src/project/{service,leafSelector,reconcile,analytics}.ts`. The server requires a Bearer session and checks current membership via `/api/users`. A full inspector needs positive numeric IDs. `baselineId=none` disables automatic baseline choice. The viewer-scoped cache and bounded history still apply. Verify a service identity independently.

**S3** · Static `output/project-dashboard-discovery/validation/seed_engineering_validation.mjs` and `EXPECTED_ANALYTICS.json` describe L08 with 12 retried statistical cases, 8 recovered, 4 exhausted, 16 prior attempts. The writer links retries using UUIDs. It can write the manifest during dry-run. `seeder/seed_pilot_stream.rb` supplies launch totals and reporting retries. `seeder/seed_executive_demo.rb` includes recovered/exhausted examples. These are discovery leads only. No seeder was run.

### Field map and source decision

Candidate GET paths relative to `/api/v1/{project}` are `/launch/{launchId}`, `/item?filter.eq.launchId={launchId}`, `/item/{itemId}` and `/log?filter.eq.item={itemId}`. BFF full evidence uses `/portfolio/api/projects/{project}/items/{itemId}/evidence?launchId={launchId}&baselineId=none`. S1–S3 are static. B1–B3 exercise pinned code offline. E1–E2 are synthetic. L1–L5 cover live observations.

| Fact | RP source or candidate field | BFF full evidence or related field | Recommendation and missing/conflict rule | Evidence |
| --- | --- | --- | --- | --- |
| Instance, project, authority | Approved origin, path, current user assignedProjects and projectRole | project, viewer check, no principal proof in DTO | Combine with external authorization and environment profile. Stop on mismatch. | S2, L3 |
| Launch identity and time | id, uuid, startTime, endTime, status | launchId, overview summary | RP detail. Bind numeric ID and UUID separately. Require a known environment. | S2, E1, L4 |
| Denominator | statistics.executions, item hasStats, hasChildren, statistics.executions.total | item, analysis retrySummary, reconciliation | Combine. Select true, false, 1. Reconcile all leaf IDs and statuses before rates. Unknown if scan incomplete. | S2, B1, L4 |
| Scenario | testCaseId, testCaseHash, codeRef, parameters, name | item.testCaseId, ambiguousLaunchRecords | Combine. Unique exact ID across full launch for comparison. Preserve duplicates. Name or hash alone cannot bind. | S2, B1, L4 |
| Final execution | id, uuid, launchId, status | item.itemId, uuid, status | RP detail. BFF may substitute a stringified ID for absent UUID. Reject that substitute. | S2, E1, L5 |
| Prior attempt | hasRetries, retries[].id/status/startTime/endTime, item detail | item.retries, firstAttemptStatus, attemptCount, retryRecovered | RP detail plus BFF lead. Resolve original UUID separately. Reject synthetic defaults, ambiguous order or absent members. | S2, B1, L4 |
| Step or hook | type, pathNames, parent, hasNestedSteps, hasStats | suitePath, pathItemIds on leaf | RP traversal candidate. Require verified ancestry to the attempt. Suite linkage observed. Child and hook log reachability remains open. | S2, B2, L4 |
| Log | item filter, content[].id/itemId/time/level/message | logs[].id/time/level/message | RP by each relevant ID. Bind actual owner, retain event time, reject missing IDs or invalid times. Treat message as data. | S2, B2, L4–L5 |
| Assertion and amounts | Scoped log or attachment, representation unknown | Message excerpt only | Unsupported live until a unique assertion, currency, units and both amounts are readable. Preserve null, missing and zero. | E2, B2, L4 |
| Coverage | page.number/size/totalElements/totalPages, response outcome | logs has no page envelope, overview scanIncomplete | RP plus collector ledger. Require every page, stable totals, distinct members, authorized scope and an uncapped search before absence. | E1, B3, L4 |
| Observation and cutoff | Event time, retrieval clock and external cutoff | logs.time, collectedAt, historyMeta | Combine with caller clock. Reject late evidence. Collection time cannot fix mutable historical state. | E1, S2, L5 |
| History and issue | issue, native history, launch scope | history, baselineRecords, historyMeta | BFF navigation only. Ambiguous, stale and hash-only associations stay unresolved. | S2, L5 |

**B1–B3** · Node 22.14.0 and TypeScript 5.9.3 compiled selected pinned modules in an ignored temporary directory. Synthetic authorization, cached leaves and upstream log responses isolate the real selector, retry summary and inspector. Two statistical leaves yielded 0/2 first passes, 1/2 final passes and one recovered case. The prior ID returned 404 in the inspector. Only leaf 102 was queried, so the child log was invisible. Moving the 21 rows to the leaf isolated a second failure. The newest 20 omitted decisive log 521. True empty, missing page, network error, log-level forbidden and timeout all yielded `logs=[]`. Unauthorized and aborted errors propagated. No live fault injection.

The default overview scans four pages of 100 plus bounded in-progress and debug queries. Leaf retrieval defaults to 50 pages of 300, retry overlay to at most 20 pages of 300. Inspector history depth is at most 30, with conditional exact reconstruction for cohorts up to 20. Analysis history defaults to 30 pages of 100. Reuse the filter and reconciliation checks. Treat excerpts, fallback values, cache contents and historical summaries as leads. The oldest log, complete retry membership and child coverage require separate proof.

## M0-02 and M0-03 · Controls and limitations

**F1** · Fake v1 returned fake-v1.0. The 12 scripted trials had two single-read successes including the injected instruction. Seven stopped before reading (unknown tool, invalid arguments, wrong attempt, caller or call ID, refusal and simulated timeout). A mismatched result ID stopped before feedback. Extra output fields and a wrong assertion failed separate checks. Finish codes were TOOL_CALL, STOP or REFUSED, with no response metadata on timeout. Zero generated tokens. Local elapsed range in replay-r2 was 0.00225–0.029042 ms. The Lab metadata pattern was reused without its live entry point.

**P1–P2** · Native google-genai 3.6.1 constructed the schema and round-tripped explicit IDs locally. LangChain Core 1.9.4 and langchain-google-genai 4.5.4 converted the declaration, paired the matching result and omitted a mismatched result. The adapter's private history converter dropped both explicit IDs in outgoing objects. Keep a caller-controlled correlation check. Wire behavior, provider acceptance and multi-call ordering remain open. Zero Gemini requests, no requested or returned live model ID, finish, latency or usage. Internal authorization and revision remain open.

**Q1** · Independent test-r1 controls froze before implementation inspection, SHA-256 `33f2bd2ad2426b05eda07029d2be509142f3c4f8e00bb5c68adce6dfdeebefec`. The independent test-r2 rerun passed 23 reconstruction checks and two worked arithmetic controls with zero skips. The separate audit saw zero Python socket or process launches. D01 and D02 change only the test or system input respectively using stipulated traces. Manual review rejected R01 and R03–R07. R01 infers a bad test input from an amount match without a source trace or controlled replay. R02 preserves the facts, open alternatives and permission stop. Post-comparison D04, D05 and D14 are manual. Their initial log outcomes are executable. The integrated run passed 38 checks including five extra evidence and eight Fake checks. A shared host offers no protected grader boundary. These public controls establish no blind performance or executable report grading.

## M0-04 and review decisions

**G1–G5** · The [build record](../../labs/m0/packaging/BUILD.md) covers the 48 hashes, clean wheel build, separate installs, network denial, two graph invocations and expected missing-package failure. The Mac experiment meets the local smoke criterion for this exact target.

- **Offline M1** · The architect can review E1/E2, Q1 and G1–G5 together. Decide whether public independent controls suffice for entry, how to isolate protected cases and how to retain caller correlation. [ADR-006](../adr/006-runtime.md), [ADR-007](../adr/007-claim-verification.md) and [ADR-008](../adr/008-independent-evaluation.md) remain Draft.
- **M2** · Obtain an explicitly scoped non-admin reader. Repeat with an existing assertion-bearing demo or separately authorize a writer for one synthetic launch in an owner-selected test project, one failed case, one non-statistical step with a single mismatch log and one linked passing retry. Finish only those new records. Keep the 21-log test offline. Classification, cleanup and other project changes require separate authority. Compare the same actor, IDs, step logs, coverage and cutoff via both paths. Decide whether direct RP can satisfy all facts while BFF remains optional. Repeat the isolated build on the actual site OS, CPU, Python ABI, network policy, certificates and approved mirror.
- **M3** · Require an approved internal endpoint, pinned model and adapter, schema and correlated round trip, rejection and timeout behavior, bounded calls and a zero-external-fallback test. Decide how to handle IDs before enabling any model path.
- **Rollback** · Return to the original checkout or revert only the candidate commit. Discard the ignored M0 trial outputs when no longer needed. No package migration or service deployment is involved. The separately authorized sandbox persists until the owner requests its removal.
