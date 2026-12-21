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

CI selects the target and trigger time. The Dashboard backend separately authorizes every human operation including history and spending a new budget. This simulator retains the human mapping outside the service. Analyzer authenticates a trusted caller with a bearer credential and resolves its current operation grant on a server-owned alias. Every ID operation requires X-Analyzer-Project and compares stored binding as part of the query. The same authorized project can share results across callers. Cross-project objects look absent. Neither an opaque audit reference nor a project selector grants authority. Use a dedicated ordinary RP account per project. The [local S1 exception](#repeat-the-authorized-s1-control) is restricted to one binding. Multiple keys for one administrator cannot demonstrate project isolation.

Both POSTs bind Idempotency-Key to caller, binding, operation and a canonical fingerprint including the addressed ID. An exact replay resolves the originally mapped revision even after reanalysis. New keys on submit select the latest existing revision. Only explicit reanalysis of the latest terminal parent spends a new budget. Lock order is the admission gate, request, series, then parent. The transaction includes the request mapping and budget. Reject capacity or drain before adding work. Reads never claim. Unknown commits must be resolved by retrying the same key.

QUEUED → RUNNING → COMPLETED, STOPPED, EXPIRED or FAILED. Expired leases enter RECOVERING under a new generation, with the original revision, budget and deadline. A verified prefix permits RUNNING again. COMPLETED requires a committed report. Outcome describes evidence sufficiency separately. Unready targets stop and require explicit reanalysis. An old or unknown layout stays untouched.

## Bound before measurements

For a direct original with one suite, one log page and no retry, budget eight observation GETs (membership before launch, original, suite and logs), one graph authorization, eight independent publication checks and one final membership check. A single takeover costs a fresh membership plus two GETs per saved readable path, up to nine extra on this shape. Unknown dispatches remain charged. Cap all physical reservations at 96 across generations by default, three graph reads and actions, 120 seconds from admission. Historical access is metered separately. The two observations prove agreement on the selected projections only. There is no atomic RP snapshot or exactly-once network delivery.

For the nested M2.1 S1 drill, each pass reads launch, original, suite, child list, two child details and three log pages. Membership before each business read gives 18 GETs per pass. The graph check and final check bring an uninterrupted run to 38. An interruption after binding adds 13 (one identity plus six pairs) for 51. A complete prefix adds at most 19 for a single takeover on this sample, plus any uncertain reservations. One report view independently uses 19. Multiple interruptions cannot exceed the original cap.

The Owner separately authorized the administrator token for this one local S1 run with the identity noted. This exception uses a single personal project, loopback host, environment, numeric IDs, marker-derived UUIDs, DEBUG launch and the two M2 roles. The default project policy still requires USER and MEMBER. No administrator result establishes ordinary-reader isolation.

## Run a local sandbox

Use the [tested checkout](M3_0_HANDOFF.md), Python 3.12, the locked uv cache, local Docker with the preloaded PostgreSQL 18.6 image, Ruby and curl. Build the non-editable service wheel from a clean tree. The core and recovery installations remain available independently. Do not source an RP token into the synthetic sandbox.

```sh
uv --offline lock --check
uv --offline build --wheel
uv --offline sync --frozen --no-dev --no-install-project --no-build --extra service
uv --offline pip install --no-index --no-deps dist/*.whl
uv --offline pip check
.venv/bin/python -B -m test.rp_analyzer_quality.m30.demo --out "$(mktemp -d)/run"
```

The last command starts the synthetic source, isolated database, API and independent Worker. It submits with the CI client, restarts the API, reads the report as the Dashboard backend, checks curl and Ruby, requests a new revision, terminates a Worker after the item checkpoint, checks the successor and compares both reports. It also exercises drain, pause and compatible restart. All temporary processes and the test database are retired after the drill. Output directories must be new. For interactive use, keep this command open instead.

```sh
.venv/bin/python -B -m test.rp_analyzer_quality.m30.demo --serve --out "$(mktemp -d)/server"
```

In another shell, source the temporary client file shown at startup. It contains only disposable consumer credentials and the simulated authorization file path. The backend simulator uses the local grant file for one human. In a real backend each operation needs a current decision about that human and that exact subject. Keep service credentials out of browsers. Developer Swagger is at `$ANALYZER_URL/docs` and JSON at `$ANALYZER_URL/openapi.json`. Swagger's UI assets may require network access. The service and replay do not require those assets. Stop the interactive sandbox with Ctrl-C.

```sh
.venv/bin/python -m examples.m30.ci --key first
ruby examples/m30/lookup.rb
printf 'Authorization: Bearer %s\n' "$ANALYZER_CI_CALLER" |
  curl -qsS --noproxy '*' -H @- "$ANALYZER_URL/api/v1/investigations?project=clearing-lab&launch_id=10562&failed_item_id=89731"
# Once COMPLETED
.venv/bin/python -m examples.m30.dashboard
.venv/bin/python -m examples.m30.dashboard --revise-key next
.venv/bin/python -m examples.m30.dashboard --revision 1
```

See [CI](../../examples/m30/ci.py), [backend](../../examples/m30/dashboard.py), [Ruby](../../examples/m30/lookup.rb), [sample messages](../../examples/m30/messages.json) and [actual OpenAPI](m30-openapi.json). The [schema comparison](../../test/rp_analyzer_quality/m30/evaluation/contract.py) uses both documents and the checked-in messages. The schema names and generated summaries can vary. Both mutation responses must include a queued snapshot on 202.

## Operator controls

For a manually managed isolated lab, use one approved registry as `ANALYZER_CONFIG`. Start from [the reference-only example](../../examples/m30/bindings.json). Remove `example_only`, add an exact loopback `origin` to each project and inject the referenced distinct credentials in the API and worker environments. Use `http://rp-2607.localhost:18080` for the real Host profile, which connects directly to 127.0.0.1 on port 18080. The synthetic origin uses a dedicated numeric loopback port. Keep ambient model, tracing and proxy configuration out of these processes. The server reloads settings per operation. An alias and its immutable scope must match the database. Provision a fresh binding and alias when changing reader or target. Credential rotation under an existing identity requires revalidation and updating both processes.

```sh
private=$(mktemp -d)
sh test/rp_analyzer_quality/m30/postgres.sh "$private/store"
. "$private/store/pg.env"
analyzer_service() { .venv/bin/python -IB -m rp_analyzer_agent.service "$@"; }
analyzer_service init
analyzer_service api --port 8081 & api_pid=$!
analyzer_service worker & worker_pid=$!
analyzer_service status
```

| HTTP operation | Selector or action |
| --- | --- |
| POST /api/v1/investigations | project, launch_id, failed_item_id and Idempotency-Key |
| GET /api/v1/investigations | The same exact tuple in query parameters. Zero or one latest status. |
| GET /api/v1/investigations/{investigation_id} | Current status or exact revision. |
| GET /api/v1/investigations/{investigation_id}/revisions | Exclusive after, default 0. Ascending limit 1–100, default 20. |
| POST /api/v1/investigations/{investigation_id}/revisions | Idempotency-Key, parent_revision and NEW_EVIDENCE, MANUAL_REVIEW or RETRY_AFTER_STOP. |
| GET /api/v1/investigations/{investigation_id}/revisions/{revision}/report | Only the requested publication after fresh source authorization. |
| GET /health/live and GET /health/ready | Process liveness and admission readiness. Neither calls RP. |

All six business operations require a service bearer token. All four ID operations also require the project header. The common error body contains only code and request_id. Missing or disabled identity returns 401. Forbidden actions return 403. Invisible objects return 404. Invalid fields return 422. Key or parent conflicts and pending or absent reports carry distinct 409 codes. New work beyond capacity returns 429. An unavailable dependency or draining service returns 503 for affected operations. An unexpected failure returns a controlled 500.

Default concurrency is one active revision per Worker process, with 16 active revisions admitted globally and eight per binding. The registry sets limits through `capacity`, `project_capacity`, `seconds`, `http_limit`, `lease_seconds` and `heartbeat_seconds`. Defaults include a ten-second execution lease renewed every third of its duration and a five-second readiness grace. A service health probe confirms storage layout, enabled intake and a recent heartbeat. A heartbeat alone cannot prove forward progress. The drill uses a two-second lease and ten-second readiness grace. Inspect `analyzer_service status` for aggregate counts. Examine only scoped receipts in private evidence. Credential values, raw log text and client bodies have no place in logs.

## Recovery, disclosure and rollback

[Storage](../../src/rp_analyzer_agent/service/storage.py) checks the service database, role, schema, version and recorded catalog. Initialization on an empty schema runs native migrations followed by the service DDL. An unexpected schema is refused. [Admission](../../src/rp_analyzer_agent/service/operations.py) uses a transaction-scoped advisory lock to serialize the two capacity tests even when a target does not yet exist. Key text is stored as a digest. One series fixes the first verified launch and item UUIDs. Each revision pins its own target times and scope. The launch end is the event cutoff.

[Execution](../../src/rp_analyzer_agent/service/worker.py) selects a queue row under SKIP LOCKED. The [ledger](../../src/rp_analyzer_agent/service/worker_ledger.py) checks the database clock after locking. It fences dispatch, renewal, settlement, native writes, checkpoint pointers and publication by execution, generation and lease. A regressing event stops the job. An unconfirmed dispatch remains charged. A proved non-send cannot settle before the effective deadline. The M2 dispatch and expiry controls remain unchanged.

[Evidence](../../src/rp_analyzer_agent/service/evidence.py) separates observation, recovery comparison, publication comparison and final authority. Identity and readable page projections are rechecked with new GETs outside SQL transactions. Before restoring, verify every saved prefix, including a page ahead of the checkpoint. Complete queries retain ordering and structured assertions. A scope change, incompatible checkpoint or evidence change prevents mixing observations. A local log refusal removes that owner's evidence. Failed project authority stops the investigation. The [public projection](../../src/rp_analyzer_agent/service/projection.py) checks report ownership and checksum and emits verified claim references, deterministic descriptions, limits and the next check. Only the service projection uppercases the core stop reason. Disclosures require fresh access to the included ranges, bounded to the original configured physical limit plus one and a separate 30-second window.

Run `analyzer_service drain` first. Readiness turns unavailable. Previously mapped keys and authorized reads remain usable. Workers finish the backlog. Check `analyzer_service status` until no ready, recovering or running jobs remain. For interruption use `analyzer_service pause`, preserve the database and terminate only the processes started above. Restore the same tested wheel and matching settings, run `analyzer_service init` to validate the layout and restart the API. Verify exact old report IDs before resuming work with `analyzer_service resume` and `analyzer_service worker`. A compatible restart does not establish downgrade, backup restore or mixed-version safety. On a mismatch isolate the database. Never reset a lease, delete the ledger, migrate an M2 store or top up the budget to force progress. Only after the temporary drill is over and processes have exited, remove that lab with `sh test/rp_analyzer_quality/m30/postgres.sh --cleanup "$private/store"`.

## Repeat the authorized S1 control

Use the [handoff evidence](M3_0_HANDOFF.md) and a current locally authorized file reference. The private sample locator contains the approved project, reader name, environment, numeric IDs and the two expected UUIDs. It contains no token. Use the retained record only under the same approval. Keep the file path out of application diagnostics. The first GET verifies the identity. Do not create a new account, add grants, provision a launch or select a wider sample to make this test run.

```sh
: "${E:?Absolute path of the retained T evidence}"
: "${M30_READER_FILE:?Path to the approved local token file}"
export M30_READER_FILE
. "$E/sample.env"
.venv/bin/python -B -m test.rp_analyzer_quality.m30.demo \
    --local-admin-s1 --out "$(mktemp -d)/authorized"
```

For the outstanding ordinary-reader check, export the authorized account's `M30_READER` and `M30_READER_FILE` after loading the locator, and use `--live` in place of `--local-admin-s1`. The same target must be accessible. The role pair changes to USER and MEMBER. An unsuccessful account check cannot be counted as a successful investigation. The administrator exercise cannot qualify an ordinary account, project isolation on real RP, a wider launch set or site rollout.
