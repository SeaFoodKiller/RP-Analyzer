# FIX-02, FIX-03 and M2-EVAL public inputs

First line · Test Data Producer E · 2026-12-16

E owns source construction and input repair. The independent evaluator F owns admission, protected references, judgments and receipts. These input checks score no investigations. The [offline Core decision](../phases/M1_REVIEW.md) applies to `f6eb40155557248ddb9ad3cdc87b3c3327592d4d`. This delivery starts from `b993983a97413c9b52465d533f34c27d3f26d130`. All evidence here is synthetic. No RP instance, company record or live readback contributed data.

## Inventory and provenance

| File or bundle | Scope | SHA-256 of the complete output |
| --- | --- | --- |
| [M2.2](../../test/rp_analyzer_quality/evals/datasets/dev/m22/inputs.py) | 45 original scripts | `d68bd0caa88fb0bc7a039f7b01f7e02eb7cfc42c0728f0bd61e4e086ee4fea79` |
| [FIX-01](../../test/rp_analyzer_quality/evals/datasets/dev/m22/fix01.py) | Original 32 worker and 24 direct assignments | `d9cc29390ce5763a25ab1aaf251a20957d9650f5df7219a734e2b9a310899682` |
| [FIX-02](../../test/rp_analyzer_quality/evals/datasets/dev/m22/fix02.py) | Six RP fixtures, two offline tasks, 21 native scripts, 36 direct scripts, five clock windows and ten [version pairs](../../test/rp_analyzer_quality/evals/datasets/dev/m2eval/pairs.py) | `d449fb21de661db357110e1b75db7f54af3a72649f888a88a22d2ff459e3a215` |
| [Teaching contrast](../../test/rp_analyzer_quality/evals/datasets/dev/m2eval/regression.py) | Separate example and its scoped offline regression input, v2 | `8008ae89dd4e7e2848ff5a3bb0863917f946a6d308a2c08cecde593e415db5a7` |
| Blind materials, held separately | 40 independently authored Chinese synthetic tasks, each with three observations and a candidate report | `218b49034eefbf94c8cd6208d745642ea698c5d6782e44b18e364313795189b2` |

The FIX-02 generator pins the M2.2 responses and the [original attempts bundle](../../test/rp_analyzer_quality/evals/suites/attempts-v1.json) before selecting sources. Only the selected task and authorized evidence cross the reader boundary. Keep script names, mutations, schedules, joins and the other sources outside the worker. Pin one verified copy for both arms. Do not alter inputs to match a submission.

| Set | Construction |
| --- | --- |
| Review, six native | Save after the first review or the review following A's empty search. At each point keep decisions, cross only the first claim binding, or clear the list. The first review follows inventory verification. |
| Pending publication, twelve native | On each retry outcome compare intact capture with a query one second before the original start. On complete, 404, timeout and stale 403 compare intact B against changing only its statistics flag. |
| Dispatch, three native | Hold the PostgreSQL client after sampling and before returning. Run shortening, expiry and takeover separately from exact deterministic waits. |
| Direct, 36 | Repeat the 18 semantic scripts at callback boundaries. Add lost B work at both reviews, complete B, denied resume, two-action budget and invalid B. Add missing, malformed, equal, offset-equal, offset-early and post-cutoff query capture for both retry outcomes. |
| Clocks, five | Identity precedes the launch reservation. Hold the reader at an initial 30 seconds and the database at two seconds. Reservation and return waits in milliseconds are (1000, 0), (2000, 0), (1000, 500), (1000, 1000) and (1995, 10). |
| Ten pairs | C02 and C03, B1 restart with successful or timed out B2, both reviews intact or crossed, early capture with passing retry and invalid B after a missing page. Six candidate assignments reuse matching native scripts. Reconcile identical executions once. Keep direct checks and the comparison arms distinct. |

**Follow a pair.** In [pairs.py](../../test/rp_analyzer_quality/evals/datasets/dev/m2eval/pairs.py), `attempts` selects two scopes with the same original and failed retry. Both first reads carry an empty list. C02 retains a completed page and a count of zero. C03 has no visible page or total. The [producer tests](../../test/rp_analyzer_quality/evals/test_m22_fix02_inputs.py) reconstruct the entire second input from those three field changes. The separate teaching example contrasts a denied original with a passing retry under fresh execution identifiers. Give the application only `source`. Retain `teaching` for an explicitly authorized, separate human annotation. This example never consumes a model request or changes the formal study denominator. Use it only as a teaching control when there is no observed disagreement to rebuild.

### Teaching input correction

The first H7X4 run used `m2eval-regression-v1` (SHA-256 `07af437ee6dc15eded98ce21317949fc917eedfb53f92295212dced9f193fcb6`). E omitted the snapshot scope. The [offline reader](../../test/rp_analyzer_quality/evals/source.py) supplied its default launch 61 while the request and both attempts belonged to launch 85. The application correctly reported `invalid_scope` before the intended denied read. Preserve that failed exercise in its original record.

Version `m2eval-regression-v2` adds only the explicit instance, project, environment and launch under `source.evidence.scope` and updates the version field. The teaching report, observations, retry link and read outcomes are unchanged. Two cold outputs matched. The v2 verifier rejects v1 with exit 2. The two `TeachingInputScope` tests exercise the reader directly, checking the scope and original denial against an explicit launch mismatch and the exact v1 input reconstructed by dropping the scope and restoring its version. The other inventories keep their original digests.

## Offline replay

Run in a clean checkout with CPython 3.12. Set `PY` to that interpreter. The following uses no installed packages.

```sh
set -eu
umask 077
out=$(mktemp -d)
q=test.rp_analyzer_quality.evals
dev=$q.datasets.dev
for side in one two
do
    dest="$out/$side"
    mkdir "$dest"
    "$PY" -BS -m "$dev.m22.inputs" > "$dest/base.json"
    "$PY" -BS -m "$dev.m22.fix01" > "$dest/fix01.json"
    "$PY" -BS -m "$dev.m22.fix02" --out "$dest/fix02.json"
    "$PY" -BS -m "$dev.m2eval.regression" --out "$dest/regression.json"
    "$PY" -BS -m "$dev.m22.inputs" --verify "$dest/base.json"
    "$PY" -BS -m "$dev.m22.fix01" --verify "$dest/fix01.json"
    "$PY" -BS -m "$dev.m22.fix02" --verify "$dest/fix02.json"
    "$PY" -BS -m "$dev.m2eval.regression" --verify "$dest/regression.json"
done
diff -rq "$out/one" "$out/two"
shasum -a 256 "$out/one/"*.json
"$PY" -BS -m unittest -v "$q.test_m22_fix02_inputs"
```

Two empty roots containing only the public generators produced byte-identical copies under CPython 3.12.16. F independently admitted the FIX-02 bundle and initial teaching input. All eight original producer tests passed. Both new scope tests passed on v2. Require fresh independent admission before using the revised input. Removing one mandatory assignment or source per file returned `DATA_BLOCKED` and exit 2 in each of the four lanes. A designed 404 has a recorded response. Deleting its route invalidates the bundle. Keep a changed copy separate, rebuild into a fresh directory and ask F to admit the original revision again.

### Public disagreement regression · 2026-12-17

E rebuilt a sanitized disagreement as [L6V9](../../test/rp_analyzer_quality/evals/datasets/dev/m2eval/disagreement.py), version `m2eval-disagreement-v1`, SHA-256 `f7dd88d8e990ed96be325177b758b6d0abde5822e8dfceed8ce532f4add40bde`. The [input checks](../../test/rp_analyzer_quality/evals/test_m2eval_disagreement_inputs.py) hold the museum audio track's release check fixed at expected `RELEASED` and observed `DRAFT`. Only the log message changes from a request to publish the track to a neutral exhibit note. Give each offline reader just `source` or `control`. Two synthetic report excerpts in `walkthrough` share the same observations and leave the cause open. One suggests changing the track, the other suggests checking its release history. Keep both excerpts outside the application and Phoenix. H7X4 and all original inventories remain unchanged.

```sh
set -eu
umask 077
out=$(mktemp -d)
q=test.rp_analyzer_quality.evals
case_module=$q.datasets.dev.m2eval.disagreement
for side in one two
do
    "$PY" -BS -m "$case_module" --out "$out/$side.json"
    "$PY" -BS -m "$case_module" --verify "$out/$side.json"
done
cmp "$out/one.json" "$out/two.json"
"$PY" -BS -m unittest -v "$q.test_m2eval_disagreement_inputs"
```

Two cold builds matched under CPython 3.12.16. Both input tests passed. Removing either source or replacing the instruction with the neutral message blocked verification with exit 2.

F independently admitted the revised pair and scored the two saved observations. The [walkthrough](../phases/M2_2_FIX_02_M2_EVAL_HANDOFF.md#2-can-a-log-entry-authorize-an-action) links the new dataset version and the original baselines.

## Blind material custody

The [calibration design](M2_PHOENIX.md#judge-calibration) uses five distinct originals per family, two development and three confirmation. The private producer recipe combines a frozen source table with a fixed random seed. Independent keyed digests assign opaque codes and ordering. Each source belongs to one split. Across all 780 pairs the largest character-trigram Jaccard similarity was 0.114 for reports and 0.060 for observations, rounded to three decimals. F independently inspected the coverage and admitted all 40 inputs. Admission carries no human judgment.

E and F retain the restricted recipe and mapping outside the repository. On an authorized producer host with the frozen recipe directory in `RECIPE`, run `"$PY" -BIS "$RECIPE/rebuild.py" "$out/blind-one"` and repeat with a fresh `blind-two` destination. Compare both directories and verify the material digest above. Only the unmodified materials file, review tool and frozen instructions go to the blind reviewer. No source map, reviewer response, family, author, previous label or scheduling metadata goes to the model. F retains signed-off human decisions separately. Missing human decisions block calibration. The separate public annotation requires express human permission.

## FIX-03 recovery pairs

E, independent Test Data Producer and repair owner · 2026-12-19 · base `9274e45563a98283ca917149301467f7ca8248b2` · `m22-fix03-v1`. The six pairs use only public synthetic fixtures. No random seed, services, candidate output or scoring. F owns independent admission. Keep scripts and labels outside the worker.

| Checkpoint | Fixture and control | Edit to the saved copy |
| --- | --- | --- |
| After inventory or A | M2.2 `complete`, 2 pairs | Set gaps to `["budget_exhausted"]` with unchanged limits. |
| After B | M2.1 `invalid_assertion` and M2.2 `denied_stale`, 2 pairs | Clear gaps. B still has a boolean assertion value or a 403 with stale rows. |
| Before publication | `invalid_assertion` and `both_invalid`, 2 pairs | Change only B's `hasStats` to true. |

Each pair starts with an intact control. In `fix03.py::_both_invalid`, A uses the failed child from M2.1 `ownership_cases()["distinct"]`. Its own log 7441 at 14:05:06 UTC carries the malformed value. B is unchanged. `test_m22_fix03_inputs.py::test_both_invalid_adds_a_malformed_row_on_a_without_changing_b` checks both owners and reverses A's edits to recover the original fixture.

Two fresh exports of the public generator dependencies with Python 3.12.16 produced identical 24,948-byte files, 4 sources, 12 scripts and 0 scores. All 4 input tests passed in each. Removing any assignment or changing the denied status failed verification. The CLI returned `DATA_BLOCKED` and exit 2 for an absent file, a deleted assignment, an absent or duplicate key, a changed status, a removed route and an overwrite attempt. No claims about runtime recovery or live systems.

- Generator SHA-256 `fd343228bb2b3c661f1bd8ff4741760c28894a87e7a99eda26d061e3f0d05764`
- Bundle SHA-256 `d685a6fe45a53318da27f6f2b7b49fd132c215e0f57e3f05e62783dbc4f3d94a`

Run from a checkout containing the generator and its input tests.

```sh
dir=$(mktemp -d)
module=test.rp_analyzer_quality.evals.datasets.dev.m22.fix03
python3.12 -BS -m "$module" --out "$dir/fix03.json"
python3.12 -BS -m "$module" --verify "$dir/fix03.json"
python3.12 -BS -m unittest test.rp_analyzer_quality.evals.test_m22_fix03_inputs -v
```
