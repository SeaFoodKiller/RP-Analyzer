# M0 compatibility matrix

12 December 2026 · First-line evidence against `cbdb5cd9b5aacf040d1fec5fb1ca7889c1290f53`. Probe IDs map to [commands and observations](M0_HANDOFF.md#replay-from-the-m0-checkout). A passing negative control validates detection. A capability that lost required evidence is marked Failed even when its regression test passed.

Mac denotes macOS 26.6 arm64 with CPython 3.12.16 unless Node is listed. Inspector denotes offline Dashboard `bfdc56b` on Node 22.14.0 and TypeScript 5.9.3. Mac live results refer to the designated loopback service. Site denotes the separate company target.

## Synthetic evidence and independent checks

| Capability · environment · version | Expected | Observed | Status | Probe / evidence | Limit and phase | Owner and retest |
| --- | --- | --- | --- | --- | --- | --- |
| Attempt binding · Mac m0-v1 | Bind the failed step through retry | 101 → 111 → 521, distinct from 102 and 103 | Verified | evidence.py / E1 | Fixed normalized shape, M1 | Integration · repeat on schema change |
| Comparison · Mac toy-1 | Signed USD difference and independent value | +50.00 and 125400.00, no source diagnosis | Verified | evidence.py / E2 | Stipulated inventory, M1 | Domain · change rule, inputs or time |
| Incomplete evidence · Mac m0-v1 | Withhold unsupported facts | Empty, partial, timeout, denial, invalid and unavailable distinguished | Verified | test_m0_evidence + independent / E1, Q1 | Synthetic pagination, M1 | Integration · vary coverage and cutoff |
| Independent public cases · Mac test-r1 | Reconstruct one failure, separate opposite causes | 23 replay + 2 arithmetic controls passed | Verified | test_m0_independent / Q1 | Public traces, M1 | Test · rerun frozen cases on candidate changes |
| Report review · test-r1 | Reject overclaim and retry substitution | Six rejected, R02 retained | Verified | M0_CASES R01–R07 / Q1 | Manual exercise, M1 | Test · repeat against executable verifier |
| Protected evaluation · shared Mac, no protected revision | Isolate holdouts | No separate grading environment | Unavailable | isolation inventory / Q1 | Blind performance unknown, M1 | Test lead · separate principals and prove isolation |

## RP API

| Capability · environment · version | Expected | Observed | Status | Probe / evidence | Limit and phase | Owner and retest |
| --- | --- | --- | --- | --- | --- | --- |
| UI · Mac live, UI build unknown | Renderable HTML response | 200 text/html | Verified | mac_public / L1 | HTTP reachability only, M2 | Integration · repeat on origin change |
| RP metadata · Mac live 5.15.6 | Parse API build | /api/info build.version 5.15.6 | Verified | mac_public / L1 | Public resource, M2 | Integration · repeat on upgrade |
| Sandbox provisioning · Mac live 5.15.6 | New project and scoped readback | 404 → 201 → 200, exact project, membership, default page total 0 | Verified | one-time provisioning / L2 | Retired by owner, M2 | Owner · excluded from replay |
| Current viewer · Mac live 5.15.6 | Explicit project assignment | PROJECT_MANAGER confirmed, mixed global role | Verified | mac_public / L3 | One approved project, M2 | Integration · recheck each run |
| Restricted investigator · Mac live 5.15.6 | Dedicated ordinary reader | No such identity supplied | Unavailable | membership / L3 | Privilege boundary open, M2 | Owner · supply restricted role |
| Launch denominator · Mac live 5.15.6 | Reconcile final leaves | 25/25, 21 passed, 4 failed, 2 with retries | Verified | mac_public / L4 | Single launch, M2 | Integration · repeat on schema change |
| Direct retry binding · Mac live 5.15.6 | Locate exact failed pair | Two distinct failed STEP attempts, UUIDs and parent reconciled | Verified | mac_public / L4 | Prior detail omits launchId, M2 | Integration · repeat with passing retry |
| Scoped logs · Mac live 5.15.6 | Check item ownership, page totals and cutoff | Prior 0/0, final 1/1 in window | Verified | mac_public / L4 | Later snapshot, M2 | Integration · recheck retention and pagination |
| Assertion amounts · Mac live 5.15.6 | Unique expected and actual | Generic failure only | Unavailable | mac_public / L4 | Cannot compute A, M2 | Domain · provide assertion-bearing demo |
| Child and hook coverage · Mac live 5.15.6 | Verify step traversal | Neither attempt had nested steps | Untested | mac_public / L4 | No child sample, M2 | Integration · repeat with child-owned assertion |

## Dashboard BFF

| Capability · environment · version | Expected | Observed | Status | Probe / evidence | Limit and phase | Owner and retest |
| --- | --- | --- | --- | --- | --- | --- |
| Public status · Mac live plugin 0.6.0-rc4 | Healthy route and manifest | ok, version matches release candidate | Verified | mac_public / L1, S1 | Binary SHA unknown, M2 | Operations · repeat with image attestation |
| Service access · Mac live, BFF build unknown | Scoped read-only identity | Explicit viewer worked, no dedicated service identity | Untested | auth review / L1, L3, S2 | No inference from viewer session, M2 | Site admin · prove membership and denial handling |
| Live inspector · Mac plugin 0.6.0-rc4 | Match final attempt and log | Same scoped IDs, two failed attempts, final log matched | Verified | mac_public / L5 | Viewer only, coverage unknown, M2 | Integration · repeat with restricted reader |
| Prior inspector · Mac plugin 0.6.0-rc4 | Retrieve prior item | 404 for ID readable via RP | Failed | mac_public / L4–L5 | Member details need direct RP, M2 | Dashboard · expose prior or retain RP path |
| Leaf denominator · Inspector | Count final leaves once | First pass 0/2, final 1/2, one recovered | Verified | bff.cjs / B1 | Synthetic leaves, M2 | Integration · reconcile with actual launch counts |
| Prior attempt · Inspector | Address the failed member | Prior ID returned 404 | Failed | bff.cjs / B1 | Leaf-only selection, M2 | Dashboard · expose prior member or verify direct RP |
| Child logs · Inspector | Reach child assertion | Only the final leaf was queried | Failed | bff.cjs / B2 | Stub transport, M2 | Dashboard · traverse scoped descendants |
| Log completeness · Inspector | Retain decisive row and page coverage | Returned 20 of 21, omitted 521 | Failed | bff.cjs / B2 | Excerpt only, M2 | Dashboard · supply complete page ledger |
| Read outcome · Inspector | Distinguish empty from failed or incomplete | Empty, missing page, forbidden, timeout and network collapsed to [] | Failed | bff.cjs / B3 | Log-level errors, M2 | Dashboard · expose typed errors and totals |
| Abort and unauthorized · Inspector | Propagate both | Both raised original error | Verified | bff.cjs / B3 | Method boundary only, M2 | Integration · recheck full route on rollout |

## Fake and local Gemini

| Capability · environment · version | Expected | Observed | Status | Probe / evidence | Limit and phase | Owner and retest |
| --- | --- | --- | --- | --- | --- | --- |
| Structured reply · Mac fake-v1 → fake-v1.0 | Exact schema and matching claim | Valid mismatch, rejected extra field and wrong assertion | Verified | fake_model / F1 | Scripted output, M1 | Model integration · rerun on schema change |
| Tool policy · Mac fake-v1.0 | Only one correlated read | Call, caller, arguments and result checked, log directive inert | Verified | test_m0_fake / F1 | Synthetic IDs, M1 | Model integration · rerun on tool change |
| Refusal and timeout · Mac fake-v1.0 | Stop before read | REFUSED and injected timeout, zero reads | Verified | fake_model / F1 | No real latency guarantee, M1 | Model integration · repeat on timeout policy change |
| Native SDK types · Mac google-genai 3.6.1 | Build schema and preserve local IDs | Config and call/response round trips succeeded | Verified | provider_shapes / P1 | Local serialization only, M3 | Model integration · repeat on SDK change |
| Adapter types · Mac langchain-google-genai 4.5.4, Core 1.9.4 | Convert declaration and pair by ID | Matched response included, wrong ID omitted | Verified | provider_shapes / P2 | Private conversion functions, M3 | Model integration · repeat on adapter change |
| Adapter explicit IDs · Mac 4.5.4, Core 1.9.4 | Preserve both outgoing IDs | Neither outgoing object retained its explicit ID | Failed | provider_shapes / P2 | No wire observation, M3 | Architect · choose correlation contract and retest |
| Native Gemini schema · Mac SDK 3.6.1, model unknown | Valid live structured output | Zero requests | Untested | opt-in gate / V3, P1 | Disabled this run, M3 | Owner · explicitly authorize and inject configuration |
| Native Gemini tool · Mac SDK 3.6.1, model unknown | Correlated live request and return | Zero requests | Untested | opt-in gate / V3, P1 | No finish, latency or usage, M3 | Model integration · authorized bounded synthetic round trip |
| Adapter Gemini schema · Mac 4.5.4, model unknown | Valid live adapter output | Zero requests | Untested | opt-in gate / V3, P2 | Import and conversion only, M3 | Model integration · authorize separate schema trial |
| Adapter Gemini tool · Mac 4.5.4, model unknown | Live result binding | Zero requests | Untested | opt-in gate / V3, P2 | Explicit ID gap, M3 | Model integration · verify IDs and enforce a total budget |

## Internal model

| Capability · environment · version | Expected | Observed | Status | Probe / evidence | Limit and phase | Owner and retest |
| --- | --- | --- | --- | --- | --- | --- |
| Structured output · site model and SDK unknown | Approved schema | No authorized endpoint trial | Untested | internal gate / P2 | No internal traffic, M3 | Site model owner · pin and authorize internal deployment |
| Tool use · site model and SDK unknown | Bounded correlation and safe failures | No request, refusal or timeout trial | Untested | internal gate / P2 | External fallback protection unproven, M3 | Site integration · test correlation, denial, timeout and isolation |

## Local offline build

See the [artifact manifests and commands](../../labs/m0/packaging/BUILD.md). All G rows use the same Mac and uv 0.13.10.

| Capability · environment · version | Expected | Observed | Status | Probe / evidence | Limit and phase | Owner and retest |
| --- | --- | --- | --- | --- | --- | --- |
| Root lock · Mac project 0.1.0 | Frozen lock and original runtime | Check passed, 26 selected wheel pins | Verified | LOCK / G1 | Runtime only, M1 | Build · rerun on lock change |
| Artifacts · Mac uv-build 0.13.10 | Hash-locked backend and runtime | 48/48 matched, isolated wheel built | Verified | ARTIFACTS, WHEEL / G2 | Mac artifact set, M1 | Build · refresh on ABI or source change |
| Network isolation · Mac 26.6 | Block connections, exclude caches | deny network*, loopback EPERM, no-cache and no-index | Verified | NET / G2 | Host sandbox policy, M1 | Operations · repeat on OS change |
| Baseline · Mac project 0.1.0 | Fresh install outside checkout | Project and google-genai 3.6.1 imported | Verified | BASE / G3 | No generation, M1 | Build · repeat with new base |
| Candidate · Mac LangGraph 1.3.3, adapter 4.5.4 | Install 21 additions, compile graph | Dependency check and imports succeeded, 2/2 returned 50.00 | Verified | GRAPH / G4 | Single deterministic node, M1 | Build · repeat on manifest change |
| Missing artifact · Mac LangGraph 1.3.3 | Fail a fresh install | Missing wheel copy stopped resolution with exit 1 | Verified | NEG / G5 | One omitted package, M1 | Build · repeat with replacement dependency |

## Site offline build

| Capability · environment · version | Expected | Observed | Status | Probe / evidence | Limit and phase | Owner and retest |
| --- | --- | --- | --- | --- | --- | --- |
| OS, CPU and ABI · site target unknown | Compatible interpreter and wheels | No target environment supplied | Untested | site inventory / V2, G1 | Mac pins only, M2 | Site operations · record OS, architecture, libc and Python |
| Artifact source · site mirror unknown | Approved backend and complete wheel set | No site fetch or hash audit | Untested | site inventory / G2 | Trust roots and mirror policy open, M2 | Site build · resolve, hash and transfer approved artifacts |
| Network and graph · site policy unknown | Clean denied-network build, graph and missing-wheel control | No site run | Untested | site replay / G2–G5 | Deployment feasibility open, M2 | Site operations · enforce isolation and repeat full smoke |
