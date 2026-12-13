# M1-FIX-02 · Restored evidence

First line · 2026-12-13 · Architecture v0.4 Draft · Public regression only · Awaiting second-line review.

[SeaFoodKiller/RP-Analyzer](https://github.com/SeaFoodKiller/RP-Analyzer) · Local `m1/fix-01` at `3129ec953a7815e79f1778413952063d7d5bd8a6` matched the previously verified remote tip. Its changes after `9866312` were documentation only. The runner identifies that earlier code revision for the baseline. No remote operations.

- Tested `m1/fix-02` at **`f6eb40155557248ddb9ad3cdc87b3c3327592d4d`**. Resolve the separate documentation commit with `git log -1 --format=%H -- docs/phases/M1_FIX_02_HANDOFF.md`.
- macOS 26.6 arm64, CPython 3.12.16, uv 0.13.10. Same 46 offline wheels and unchanged lock. Wheel SHA-256 before `ef1df7f029087cf62d3f358a915fc8d1df7df21d7cddc82d7acb1b9a1997c78a`, after `4233f74ddf0984101db8668ad8504ce668c8ae9742b8a2546d421d6806b38b3f`.

## Results

| Finding | Baseline | Installed candidate |
| --- | --- | --- |
| R1 · C01/C02 | Eight damaged log steps still supported mismatch or absence. | All eight withdraw the affected claim and retain independent facts. C03 remains denied with unknown total. A partial page may support an observed event only. |
| R2 · K02/K03 | Both graders accepted old diagnoses with an incomplete child. | Both reject stale reports for false, missing or integer 1 completeness. All 12 checks return false for verification and report, true for unsupported. Complete and empty-sibling controls pass. |
| R3 · K02/K03 | Two early traces still proved a cause. | Both lose the diagnosis without inventing a hypothesis. Amount and comparison remain. Properly ordered cases retain the correct side. |

**Original external scripts.** The lead ran both unchanged kit scripts in process on separately installed wheels. The three kit hashes matched throughout. CLOSE-02 exit 0 → 0, no findings. FIX-01 exit 1 → 0, findings 12 (8/2/2) → 0. Both F05 controls and 276 in-memory stop checks passed.

**Isolated replay.** Public runs `2f92a4370ae3405bab03fe78ab9f623a` and `4c1fece8fb3b46ffb90316766506f055` each passed 52/52, 26/26 equal pairs and 122 reads. The ordered (key, physical reads, semantic hash) digest was identical, `b855bfdee15112e1a3cf210a1fde4b4703275bc594c4e0d027079ccb5b1a6e24`. Both rejected 266/266 report mutations. The six registered suites retained all 235 IDs plus 7 unit and 2 evaluation tests, **244/244**, zero skipped. IDs were collected from the registered suites to avoid double-counting nested checks.

## Ownership and walkthrough

- `fix02_impl` · [verification.py](../../src/rp_analyzer_agent/investigation/verification.py) and [test_restored_reads.py](../../test/rp_analyzer_quality/unit/test_restored_reads.py). Can C02 still prove absence? `publish_report` rechecks `logs_empty` through `check_proposition`. `verified_log_read` binds the charged step to the attempt, query, coverage and citations. `verify_log_absence` requires an explicit empty page one. Delete the step after serialization and only failure and retry remain with `evidence_gap`. No new reads or state repair. For R3, `calculation_rows` checks the actual execution prefix before accepting trace evidence.
- `fix02_data` · [fix_02_inputs.py](../../test/rp_analyzer_quality/evals/datasets/dev/closure/fix_02_inputs.py). Two cold builds reproduced 8 log edits, 6 child flags and 2 order swaps, digest `2a6fd2f7eb1c3b641f63602c6654964fc11896912cf2c4c7df4bcd9137a3147d`. All 16 are unscored copies of existing public cases. The two new test modules regenerate them.
- `fix02_evaluation` · [support.py](../../test/rp_analyzer_quality/evals/graders/support.py) and [test_fix_02.py](../../test/rp_analyzer_quality/evals/test_fix_02.py). Froze expectations before changes and independently admitted all 16 copies. `checked_evidence` requires boolean true for an item in the full source snapshot. Both grading entries received public expectations, original reads and unmodified old reports. Signed first-line opinion from `fix02_evaluation` on `f6eb401` · ready for second-line public review. Each entry rejected 16/16 stale submissions and accepted the original and valid sibling controls. All 16 republications preserved only supported facts. All 52 trial scores matched.

## Reproduce offline

Use separate clean checkouts for each revision. Set `KIT` to the external FIX-02 directory. Use a dedicated Python 3.12 environment and the locked wheelhouse under `artifacts/m1/wheels`. All gates exited 0 except the expected baseline FIX-01 diagnostic. Keep its exit code and continue the baseline replay.

```sh
PY="$PWD/.venv/bin/python"
q=test.rp_analyzer_quality.evals
clean() { env -i PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin "$@"; }
off() { clean TMPDIR=/private/tmp /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' "$@"; }
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
work=$(mktemp -d /private/tmp/fix02.XXXXXXXX)
off "$PY" -I -B -S test/rp_analyzer_quality/evals/offline.py _build "$work"
off uv --offline --no-cache --no-config --no-python-downloads pip install --reinstall-package rp-analyzer-agent --python "$PY" --no-index --find-links artifacts/m1/wheels --only-binary=:all: --require-hashes -r "$work/runtime.txt" -r "$work/candidate.txt"
off "$PY" -B -m "$q.m1" prepare
off "$PY" -I -B -c 'import sys,rp_analyzer_agent as a; from pathlib import Path; assert Path(a.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())'
off "$PY" -I -B "$KIT/m1_close_02_review_checks.py"
off "$PY" -I -B "$KIT/m1_fix_01_review_checks.py"
off "$PY" -B -m "$q.checks"
# Candidate only, to focus on the nine new tests
off "$PY" -B -m unittest test.rp_analyzer_quality.unit.test_restored_reads "$q.test_fix_02"
clean "$PY" -B -m "$q.m1" evaluate --split dev
# Set PUBLIC_RUN to the emitted public run ID.
off "$PY" -B -m "$q.closure_core_checks" --ledger "artifacts/m1/$PUBLIC_RUN"
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
```

**Limits and rollback.** R4 ordinary multi-child authorization remains deferred to M2.1. Protected P.2-R1 8/8 belongs solely to `9866312`. No protected run, credentials, live ledgers or provider calls. B92 remains historical and the overall model study remains INCONCLUSIVE. Use the retained baseline checkout and wheel to roll back. No phase acceptance or M2 start.
