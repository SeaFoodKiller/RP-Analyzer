# M3.0 public source · m30-rp-v1

The Test Data Producer owns the [generator](inputs.py), [loopback source](source.py)
and [delivery tests](test_inputs.py). The generator uses fixed synthetic dates,
IDs and UUID namespaces. It needs no service wheel, access to RP, secret or
random seed. SHA-256 of the entire 243596-byte `bundle.json` file is
`bbf490159243fc97a0a146641eff880513071d7a9f79f33533e19c179bed1727`.
The bundle covers two projects, 31 source views each, eight interruption points,
a forward and backward clock offset, and three historical references.
Independent admission and grades belong to the evaluator.

Run from a clean candidate checkout with Python 3.12. Keep each source in a
fresh, restricted directory outside the application. Supply disposable test
keys to the loopback clients. Never use real reader keys.

```sh
umask 077
d=$(mktemp -d)
m=test.rp_analyzer_quality.m30.data
python -BS -m "$m" prepare "$d"
python -BS -m "$m" verify "$d"
python -BS -m unittest "$m.test_inputs" -v
export RP_CLEARING_KEY=$(python -BS -c 'import secrets; print(secrets.token_hex(24))')
export RP_TRADING_KEY=$(python -BS -c 'import secrets; print(secrets.token_hex(24))')
python -BS -m "$m" serve "$d" --port 0
```

A successful bind creates `ready.json` with the actual port and bundle digest.
Stop the foreground process after the trial. A second source needs a new
directory. `prepare` refuses to replace existing inputs. `verify` rejects
missing or changed bytes. A deliberate missing page belongs to an intact
bundle. The service sees only requested HTTP responses.

## Input map

Use `bundle.projects[rp_project][scenario][path]`. Project aliases
`clearing-lab` and `trading-lab` select `demo_clearing` and `demo_trading`.
Each has its own ordinary reader, UUIDs, log IDs and status value. Both use
environment `lab`, launch 10562, suite 89730, original 89731, same-name
peer 89732 and a passed item 89734.

| Family | Views and input differences |
| --- | --- |
| Single-page | `stable` has one assertion. `zero` has no rows. `invalid_assertion` changes the value type. `changed_assertion` preserves the log ID and changes the value. |
| Attempt | `pending` and `reopened` show the same unfinished launch at different injection times. `pending_item` leaves the item open. `wrong_owner`, `wrong_environment`, `changed_uuid`, `changed_launch_uuid`, `changed_cutoff` each vary one binding field. |
| Retry | `retry` and `changed_retry` omit the prior detail's launch ID. The former links a passing final 89733, the latter a failing final 89735. |
| Pages | `pages` has 21 rows in descending event order. Only the last is structured. `truncated`, `denied`, `timeout` change page two to 404, 403 and an unanswered GET. `denied_first` refuses the single page. |
| Mutation | `late`, `replaced`, `reordered`, `duplicate_log`, `wrong_log_owner` vary the paged source. `late_single` and `replaced_single` vary the single-page source. |
| Reader | `revoked` denies all requests. `identity_timeout` withholds identity. `alternate_reader`, `wrong_project` and `administrator` change the identity document. |

The source reads `control.json` at request arrival. Replace it atomically
from the test driver. Keep controls and the worker interruption schedule in
the trial evidence. Example for an identity change after three checks and a
delayed response on the first log page follows.

```json
{"scenario":"pages","rules":[
  {"project":"demo_clearing","operation":"identity","from_ordinal":4,"scenario":"revoked"},
  {"operation":"logs","target":89731,"page":1,"delay_ms":900}
]}
```

Rules may constrain any combination of `project`, `operation`, `target`,
`page`, `seq`, `ordinal` or inclusive `from_ordinal`. Matching rules update
the scenario and delay in order. Both counters start at one. Sequence is
global. Ordinals count by credential project and operation over the whole
source process. Operations are identity, launch, item, suite, retries and logs.
Delay is 0–30000 ms. An unanswered GET holds the socket for 31 seconds,
longer than the adapter's timeout.

The independent `journal.jsonl` records each GET before any delay. It binds
the above selectors, configured reader, known path, source time, control
digest, scenario, delay, planned status and SHA-256 of exact response bytes.
Body digests are null when no body is planned. Status is null on a timeout
injection. A journal receipt proves arrival, never client confirmation.
A missing source or a malformed control is a test infrastructure failure.

## Real source boundary

The [M2.1 record](../../../../docs/phases/M2_1_HANDOFF.md) lists S1 and two
retry pairs from local RP 26.0.7 under an administrator. S1 is nested. No
public target ID or ordinary credential is inferred from those historical
records. The bundle indexes them by reference only. Use the separate approved
local mapping and a freshly verified project reader for any live trial.
Neither the generator nor the fixture server connects to RP.
