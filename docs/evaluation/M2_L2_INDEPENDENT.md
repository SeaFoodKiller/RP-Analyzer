# M2 second-line findings · Independent evaluation

**First line · 20 December 2026 · Public synthetic checks · Python 3.12.16**

The Independent Evaluation Agent compared `f6645b9`, interim `096c5ea` and final `c4c16d4d9acba86a34d4b43a2e736aaa562c0854`. I rebuilt the Test Data Producer’s four files byte for byte, verified 22 engine selectors, three original receipts and 12 single-field variants, and blocked four missing or truncated inputs. The admitted `m2-l2-public-v1` inventory SHA-256 is `033974a3ec7d877459c0396091983155f6d28daba2530a44d21abd2ea0e57a4d`.

| Correct decisions | Baseline | Interim | Final |
|---|---:|---:|---:|
| M2-L2-01 · Endpoint and operation order | 69/128 | 128/128 | 128/128 |
| M2-L2-02 · Dispatch receipts | 46/56 | 56/56 | 56/56 |
| M2-L2-02 · FIX-01 workers | 44/55 | 55/55 | 55/55 |
| M2-L2-02 · Additional caller checks | 1/8 | 6/8 | 8/8 |

## M2-L2-01 · PASS

E09 pairs a local host with a remote context. Baseline Linux inspected the image and started a simulated remote worker. [pin_local_docker](../../ci/local_docker.sh) now resolves the context before [linux_job](../../ci/regression.sh) or [cleanup_store](../../test/rp_analyzer_quality/evals/m22_postgres.sh) contacts an engine. E09 stops after inspection. E11 reverses the selectors and retains its local socket through cleanup.

Each selector ran through normal and loopback setup, cleanup, Linux and native entry. Another 18 checks changed contexts, inspection results or daemon and container identity. Of 73 required refusals, 49 reached an engine substitute before the fix and zero afterward. Three baseline E11 refusals were safe but missed the selected local socket. Simulated workers exit 73 to exercise cleanup. These checks establish no real engine or Runner result.

## M2-L2-02 · PASS

D10 settles one microsecond before the shortened SQL deadline. [dispatch_checks](../../test/rp_analyzer_quality/evals/m22/fix02_audit.py) now fails only the budget dimension. Equality passes in UTC and UTC+08. Both charges remain and only identity reaches the source. All 19 valid controls survived, including shifted clocks, short dispatch and takeover. All 37 contradictions failed.

[reconcile_worker](../../test/rp_analyzer_quality/evals/m22/fix01_audit.py) retained 32 original workers and eight valid variants and refused 15 contradictions. Interim FIX-01 accepted `true` and `1.0` as generation `1`. Final accepted only integer `1` and rejected all four caller variants on early settlement.

[verified_arm](../../test/rp_analyzer_quality/evals/m22/fix03_regrade.py) preserved 35 prior verdicts and dimensions from `505c1ae`, including four expected failures. All three independently fingerprinted arms passed. Nine one-nanosecond alterations failed, including three with refreshed bindings.

The fresh offline B comparison reproduced all 20 grades, moving from 6/10 to 10/10. I checked 108 files and rechecked five fresh receipts plus 12 boundary variants using saved observations only. All 17 decisions matched. I made no database or service calls.

See `independent-notes/verified/` for `f6645b9/`, `096c5ea/`, final ledgers, `admit.log`, `reconcile.log`, `transfer.json`, `transfer.log` and `recheck.log`. Initial helper runs timed out. Replacing the CLI substitute allowed each complete arm to finish all assigned keys once under the same 15-second limit with no skips.

## Separate Linux attempt · FAIL

The first Linux FIX-04 run reported 13/14. In `denied_distinct_review_a_intact`, recorded SQL reservation 21 preceded settlement 20 by 664,854 microseconds. The worker journal listed the expected events in order with decreasing timestamps. The cause remains unverified. See `verified/linux-first.log`.
