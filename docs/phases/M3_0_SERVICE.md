# M3.0 · One durable investigation per original failure

**Local design for review · 20 December 2026** · [ADR-010](../adr/010-analyzer-service-boundary.md) · [Carryover](TECHNICAL_DEBT.md#m2-carryover) · [Wire contract](../../test/rp_analyzer_quality/m30/contract.json)

## Decisions and ownership

| Decision | Owner and paths | Cases |
| --- | --- | --- |
| Accept only one positive launch and original failed item per alias. Persist the receipt before the response. | Head · service API and examples | A01–02, F01–03 |
| Authorize each service, operation and binding again. Keep human decisions in the backend. | Head · config, admission and audit | B01–03, C01–04 |
| Use a new local PostgreSQL layout. Serialize short admissions against a single capacity gate. Independent workers compete for leased revisions. | Head · storage, runtime, bootstrap and lock. Worker specialist · leases and fencing | D01–04, G01–02 |
| Pin one scoped reader and two UUIDs. Reobserve the prior evidence before continuing and again before publication. | Worker specialist · source, evidence and graph integration | E01–04 |
| Supply public inputs, a controllable origin and independent source receipts. | Test Data Producer · m30/data | H01–04 inputs and adverse cases |
| Freeze expectations separately. Compare HTTP, actual source reads, SQL and reports. | Independent Evaluation Agent · m30/evaluation and private review. Head runs baseline and drill. | All 26 groups |

The six workstreams share four isolated checkouts. The Head owns integration. The evaluation role alone holds references and decides group outcomes. A fresh service install contains no test harness or examples.

~~~mermaid
sequenceDiagram
    participant CI
    participant API
    participant PG as Service database
    participant W as Worker
    participant RP as Project reader
    participant D as Dashboard backend
    CI->>API: Submit with service identity and key
    API->>PG: Commit series, queued revision and key
    API-->>CI: 202, client exits
    W->>PG: Claim generation under lease
    W->>RP: Verify subject and evidence under reservation
    W->>PG: Save responses, charges and native checkpoints
    W->>RP: Recheck scope, observations and final authority
    W->>PG: Publish and complete atomically
    D->>D: Validate current human for each operation
    D->>API: Look up target, read exact revision
    API->>RP: Check reader and required evidence access afresh
    API-->>D: Verified public projection
~~~

## Request and execution identity

CI selects the target and trigger time. The Dashboard backend separately authorizes every human operation including history and spending a new budget. This simulator retains the human mapping outside the service. Analyzer authenticates a trusted caller with a bearer credential and resolves its current operation grant on a server-owned alias. Every ID operation requires X-Analyzer-Project and compares stored binding as part of the query. The same authorized project can share results across callers. Cross-project objects look absent. Neither an opaque audit reference nor a project selector grants authority. One dedicated ordinary RP account per project is required. Never reuse an administrator's keys.

Both POSTs bind Idempotency-Key to caller, binding, operation and a canonical fingerprint including the addressed ID. An exact replay resolves the originally mapped revision even after reanalysis. New keys on submit select the latest existing revision. Only explicit reanalysis of the latest terminal parent spends a new budget. Lock order is the admission gate, request, series, then parent. The transaction includes the request mapping and budget. Reject capacity or drain before adding work. Reads never claim. Unknown commits must be resolved by retrying the same key.

QUEUED → RUNNING → COMPLETED, STOPPED, EXPIRED or FAILED. Expired leases enter RECOVERING under a new generation, with the original revision, budget and deadline. A verified prefix permits RUNNING again. COMPLETED requires a committed report. Outcome describes evidence sufficiency separately. Unready targets stop and require explicit reanalysis. An old or unknown layout stays untouched.

## Bound before measurements

For a direct original with one suite, one log page and no retry, budget eight observation GETs (membership before launch, original, suite and logs), one graph authorization, eight independent publication checks and one final membership check. A single takeover costs a fresh membership plus two GETs per saved readable path, up to nine extra on this shape. Unknown dispatches remain charged. Cap all physical reservations at 96 across generations by default, three graph reads and actions, 120 seconds from admission. Historical access is metered separately. The two observations prove agreement on the selected projections only. There is no atomic RP snapshot or exactly-once network delivery.

For the nested M2.1 S1 drill, each pass reads launch, original, suite, child list, two child details and three log pages. Membership before each business read gives 18 GETs per pass. The graph check and final check bring an uninterrupted run to 38. An interruption after binding adds 13 (one identity plus six pairs) for 51. A complete prefix adds at most 19 for a single takeover on this sample, plus any uncertain reservations. One report view independently uses 19. Multiple interruptions cannot exceed the original cap.

The Owner separately authorized the administrator token for this one local S1 run with the identity noted. This exception uses a single personal project, loopback host, environment, numeric IDs, marker-derived UUIDs, DEBUG launch and the two M2 roles. The default project policy still requires USER and MEMBER. No administrator result establishes ordinary-reader isolation.
