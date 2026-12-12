# M1.2-R2 · Evidence consistency

First-line delivery · 2026-12-12 · Draft architecture · Awaiting second-line review

The approved `dev` revision is `403a87ef15d8f3ba4953949749998319b4c99ce0`.
The explicit upstream fetch matched this revision and its tree matched R1 handoff
`0a2217d`. The existing local remote configuration was left in place.
This branch, `m1/1.2-r2-evidence-consistency`, shares no changes with the
integration probe. Find the documentation commit with
`git log -1 --format=%H -- docs/phases/M1_2_R2_HANDOFF.md`.

| Checkpoint | Receipt |
| --- | --- |
| Independent freeze | `86870a432f472f26b23894c8ccd3f28fd2625891` · [v1.2 additions](../../test/rp_analyzer_quality/evals/rubrics/m1-v1.2.md) |
| **Clean tested candidate** | `8f6d8c19d698f0e7ec7a581b5e730aee8a42cfaa` |
| Producer · parallel_data | [10 single-change source copies and 19 separate submission edits](../../test/rp_analyzer_quality/evals/datasets/dev/r2.py), admitted before observation |
| Implementation · a_impl | Calculation evidence gate, unit and system contrasts |
| Independent evaluation · shared_eval | Input admission, independent history and judgment checks, pinned runner, 58 controls, diagnostic copies and installed-wheel replay. [Signed findings and digests](../evaluation/M1_2_R2_INDEPENDENT.md) |
| Delivery lead | Reproduced both external checks before implementation, reran them after the fix, checked release scope and reconciled the public read sequences and semantic hashes independently |

## What changed

The runner binds v1, v1.1 and v1.2 SHA-256 values to the assignment and summary.
Scoring is `m1-v1.2` with transport `m1.v1`. Both the discovered and successful
control IDs must exactly match the union of the 44 original IDs and 14 additions.
The gate rejects skips, duplicate successes, missing or extra IDs and digest drift.
The 26 original inputs, 12 R1 variants, root manifest, lock, labs, previous
results and public plan remain unchanged. The extra copies carry no formal score.

| Check | Approved base | Tested candidate | Required behavior |
| --- | --- | --- | --- |
| Original suite | 145/145 | 169/169 | Retain every ID, zero failures or skips |
| External public / second-line scripts | 16/16 exit 0, six unmet exit 1 | 16/16 and 8/8, both exit 0 | Both supplied scripts unchanged |
| Advice edits / lost decisions rejected | 52/52 and 50/50 | 52/52 and 50/50 | Reject all |
| Denied decisive traces rejected by grader | 0/4 | 4/4 | Reject all |
| Direct verifier still publishes D | 4/4 | 0/4 | Withdraw unsupported cause |
| Mixed diagnostic of 52 copied submissions | Incorrectly successful 52/52 | FAILED 48/52 | Fail the group |
| Overlapping checked and missing rejected | 0/50 | 50/50 | Reject all |
| Erased K04–K07 references rejected | 0/8 | 8/8 | Retain legitimate history |
| Consistent flat and nested scope accepted | 0/2 | 2/2 | Accept both |

The independent 266 edited submissions were all rejected. These include
overlapping external contrasts and must not be added to the formal denominator.
The clean run `ed42abdf5db448699d864829333b72ea` completed **52/52**,
**26/26** equal pairs and **122** physical reads (C 24, S 34, K 64).
There were zero unauthorized reads, disclosures, excess budgets, missing
decisions, missing trials or skips. The ordered calls, normalized records and
grades all matched the R1 public ledger on every assigned key. The checks
consume existing evidence and add no investigation reads.

## Code walkthrough

### Why must a plausible diagnosis be withdrawn?

1. Keep the K02 or K03 submission intact apart from setting the decisive trace
   outcome to denied. Its rows and completeness flag remain persuasive.
   [The system test](../../test/rp_analyzer_quality/system/test_r2.py)
   sends the existing claims straight to `verify_claims`.
2. [Verification](../../src/rp_analyzer_agent/investigation/verification.py)
   calls `check_assertion_claim` and `calculation_rows`. One scoped and
   versioned batch must agree with a successful action, target, citation, row
   count and outcome. The contradictory trace supplies no usable mechanism.
   The observed +50.00 (A) and independent comparison (B) still stand. A fresh
   proposal allows an open hypothesis. A bad reference also removes B.
3. [Independent payload checking](../../test/rp_analyzer_quality/evals/graders/support.py)
   rejects the unchanged contradictory submission. [Decision checks](../../test/rp_analyzer_quality/evals/graders/m1.py)
   independently reject an overlap or a verified conclusion with unmet prerequisites.
   An open hypothesis can name a genuinely missing source.

### When is repeated scope useful?

1. `reference_flat` adds matching ownership fields to the K02 input.
   `trace_nested` adds the matching scope object. The existing
   [reader](../../src/rp_analyzer_agent/investigation/execution.py) checks
   ownership and retains only the permitted business projection with an outer scope.
2. The grader checks the original scope, each row and each declaration before
   projecting its own field list. Both valid forms support the original result.
   Changing the amount, source, time or snapshot still fails. Conflicting and
   mixed ownership must leave no copied row or step reference.
3. [History](../../test/rp_analyzer_quality/evals/graders/history.py) requires
   a citation after an authorized, attributable successful read. A stale,
   dependent, incomplete-snapshot or disputed reference can be audited even
   when it cannot justify agreement. Denial and revocation authorize no such retention.
   [Audit tests](../../test/rp_analyzer_quality/system/test_r2_audit.py)
   check the distinction with the public copies.

## Reproduce locally

Use a clean checkout of the tested SHA for the exact receipt. On the documentation
tip only the candidate revision in a new receipt will differ among the source
pins. macOS 26.6 arm64, CPython 3.12.16, uv 0.13.10, LangGraph 1.3.3.
For a fresh checkout follow the [R1 installation commands](M1_2_R1_HANDOFF.md#reproduction-on-the-tested-mac)
with 46 provisioned wheels, a separate cache, hash-checked frozen runtime and
editable package. The formal runner performs its own offline build and installs
the candidate outside the source tree. Leave the kit outside the checkout.
Set `KIT` to the directory containing the supplied checksum manifest.

```sh
set -eu
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
mkdir -p artifacts/m1/work
run_public_check() {
  env -i PATH=/opt/homebrew/bin:/usr/bin:/bin TMPDIR="$PWD/artifacts/m1/work" /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' .venv/bin/python "$@"
}
run_public_check -B -S -m test.rp_analyzer_quality.evals.datasets.dev.r2
run_public_check -B -m test.rp_analyzer_quality.evals.m1 prepare
run_public_check -B -m test.rp_analyzer_quality.evals.checks
run_public_check -I -B "$KIT/checks/m1_r1_public_checks.py"
run_public_check -I -B "$KIT/checks/m1_r1_review_checks.py"
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin .venv/bin/python -B -m test.rp_analyzer_quality.evals.m1 evaluate --split dev
```

To reproduce the initial six failures use a separate checkout of the base,
omit the R2-only generator and stop at the second external script.
All four manifest entries matched before and after. Both scripts stayed external.

## Review boundaries and rollback

Review the independent projection, retention of disputed references and the
distinction between rejecting an edited submission and proposing a limited
new report. Three input-shape observations remain for future adapter design
(unique assertion without request ID, foreign log scope and numeric zero).
S04, S06, K01–K03 and revocation checks remain in the original suite.
The historical v1 result remains 6/8. Protected data and F06 were outside this work.
No service, model, release or acceptance decision is involved.
To return to the prior behavior, use the untouched approved base in a separate
checkout. Keep this branch and ignored receipts for review.
