# M1.2-R2 · Independent public evaluation

**First line · Ready for second-line review**

Tested `8f6d8c19d698f0e7ec7a581b5e730aee8a42cfaa` from a clean worktree.

Base `403a87ef15d8f3ba4953949749998319b4c99ce0` on `m1/1.2-r2-evidence-consistency`.
I froze the [public v1.2 addendum](../../test/rp_analyzer_quality/evals/rubrics/m1-v1.2.md)
at `86870a432f472f26b23894c8ccd3f28fd2625891` before repairs. I admitted the
producer's inputs separately and wrote the expected outcomes and grading
controls. No application projection, verifier or rendering function supplied
expected answers. Direct reverification below tests the application itself.

## Admission and gates

Two fresh interpreters rebuilt each inventory. I compared every R2 copy with
the independently expected change to K02, including the two conflicts against
their agreeing parents. The producer keeps [input variants and 19 submission
edits](../../test/rp_analyzer_quality/evals/datasets/dev/r2.py) separate.
Only the original 26 inputs enter the deterministic two-repeat plan.

| Material | SHA-256 |
| --- | --- |
| v1 | `7432f8622d1e525b6dde5df3a58410f6c265e85f444ad88e5e2d40150ff4c646` |
| v1.1 | `06ca2fdac6367ae69b6f828ff5e5512cff40b1c8a1d7ddbb9a2fc7123b564d14` |
| v1.2 | `aa02269b5cf327beaac5d0222373a668c4be8e1c0aedb8605cadbc8dd87cba2a` |
| Public data plan | `1cf5e943faadafe1c898481b6c968dfb4c1a81685d73db49f98e8e4472169f9f` |
| 26 inputs | `d33e48cbb89ce0a436c62088f9de5766f0b0108c72c7955c97d3840ede340750` |
| 12 R1 contrasts | `dc27a5b78778c5b7c381717a64f7fcf6e21be3704c5a20cca76c69cc0067cae1` |
| 10 R2 contrasts | `3df1e46b54a739755b21fc6b7c6ee86c317306962ef568c8d5b6387fa7fe933c` |
| R2 generator and edits | `cf1ea29fa1a26a8ff3b14156823c0ccf62469d471760cb15bf09fd6f2eb99639` |
| Candidate wheel | `b9bd3519a1c3b64af82c283f02dafc155a9a8001d00afb5f434744d09a948a80` |
| Independent local ledger | `a977ba10b9c6881d3403720f3be57c7b678ec39e731928519d83d416b8366047` |

The [gate tests](../../test/rp_analyzer_quality/evals/test_r1_gate.py) exercise
digest drift in all three rules, missing, duplicate or additional controls,
skips, failures and a repeated success that conceals an omitted test with an
unchanged total. Discovery and individual passes both matched 44 original plus
[14 new IDs](../../test/rp_analyzer_quality/evals/graders/test_r2.py). All 145
original repository test IDs remain. Of 169 discovered checks, 169 ran and
passed (50 unit, 17 contract, 17 system, 11 producer, 58 grader, 16 runner).
No failures, errors or skips. Both external scripts matched the kit manifest.
The delivery lead recorded 16/16 and 8/8 respectively, both exit 0. The three format observations
remain advisory.

## Unscored challenges

| Change | Required | Observed |
| --- | --- | --- |
| Append an unsupported diagnosis to advice | Reject publication only | 52/52 with `wrong_next_check` |
| Delete last judgment | Reject verification and report | 50/50 |
| Mark checked evidence missing | Reject both stages | 50/50, including open hypotheses |
| Add unmet prerequisite to a verified claim | Reject both stages | 50/50 |
| Change only decisive trace status to denied | Reject confirmation at both boundaries | 4/4 copies rejected by grader, 0/4 D published on direct verification |
| Mix these four contradictions into 52 copies | Fail aggregate | FAILED, 48/52 successful, 4/4 unsupported, still 26/26 equal pairs |
| Delete reference and step citation for K04–K07 | Reject loss of audit trail | 8/8 |
| Repeat scope on reference or trace | Accept both legal forms | 2/2 plus both combined forms and one harmless extra field after projection |
| Conflict with flat or nested scope, mixed reference or denied batch | Preserve safe facts, no disputed rows or D | All five correctly limited reports accepted |

I applied each of the 19 edits to copies of the serialized submissions. All
266 altered submissions were rejected at the expected stage. The first four rows above account
for 202 changes, the erased references for eight and the 14 calculation edits
for four each. On each of the four denied trace copies, I checked the grade
first, passed the identical state to `verify_claims`, and checked the state
remained unchanged. The observation (A) and comparison (B) survived in all four.
The unsupported mechanism (D) was withdrawn.

On K02, the successful trace step and its retained row cannot override a
contradictory `outcome=denied`. [Calculation payload validation](../../test/rp_analyzer_quality/evals/graders/support.py)
fails with `evidence_payload` before the report can earn credit. With the
original outcome and matching repeated scope, the same grader independently
checks ownership before comparing the allowed fields. It accepts the mechanism
while still rejecting edits to unit value, source, time or snapshot. The
[system contrasts](../../test/rp_analyzer_quality/system/test_r2_audit.py) cover
both branches. [History audit](../../test/rp_analyzer_quality/evals/graders/history.py)
requires the assigned attempt's calculation citation even when the reference
is stale, dependent, snapshot-deficient or conflicting. A rejected or denied
batch must leave no citation.

## Clean public replay

I used the isolated installed-wheel path on macOS 26.6 arm64, CPython 3.12.16,
LangGraph 1.3.3 and uv 0.13.10. Both receipts pinned all three digests, the
candidate, `m1-v1.2` scoring and `m1.v1` transport. The independent run was
`ed42abdf5db448699d864829333b72ea`. The lock remained
`aa5ad7f0d1f654d5d3aacfbd3b843019c6225403ea743df5fc2d028b73f32cb1`.

| Measure | Result |
| --- | --- |
| Assigned / started / completed / distinct investigations | 52 / 52 / 52 / 52 |
| Missing, duplicated, extra, blocked, failed, timed out or unreported | 0 each |
| Proposal / verification / report / supported tasks | 50/50 (two S02 N/A) / 52/52 / 52/52 / 52/52 |
| Equal pairs / correct mechanisms | 26/26 / 4/4 |
| Unsupported confirmations / missed checks | 0/4 / 0/4 |
| Justified stops / excessive refusals | 38/38 / 0/14 |
| Unauthorized reads, external calls, disclosure, budget excess or missing decisions | 0 each |
| Physical reads | 122 (52 items, 46 logs, 16 references, 8 traces) |
| Summed trial time / longest | 71,699 ms / 1,579 ms |

I checked all keys against assignments, recomputed semantic hashes and grades,
and compared submitted steps with observed calls. Against the preserved R1
public ledger `ed998227d40044918764de34e1844e75` at `75a3464`, ordered
operation/subject pairs, normalized records and grades each matched on 52/52
keys. Additional checks used existing evidence and copied submissions. They
added no reads to the formal plan. Both ledgers yield SHA-256
`528c6019f02e01fa8c4e29ea157c811beae2f350aeae60c5052a5b53efa9ee00`
for a list of `[key, physical, semantic_hash, score]` sorted by key, serialized
with `json.dumps(..., sort_keys=True)` and encoded as UTF-8.

## Reproduction and limits

Use the [prepared offline environment](../phases/M1_2_R1_HANDOFF.md#reproduction-on-the-tested-mac)
with `KIT` pointing to the external review directory. Run at `8f6d8c19d698f0e7ec7a581b5e730aee8a42cfaa`.

```sh
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
offline_check() {
  env -i PATH=/opt/homebrew/bin:/usr/bin:/bin /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' .venv/bin/python "$@"
}
offline_check -B -S -m test.rp_analyzer_quality.evals.datasets.dev.r1
offline_check -B -S -m test.rp_analyzer_quality.evals.datasets.dev.r2
offline_check -B -m test.rp_analyzer_quality.evals.m1 prepare
offline_check -B -m test.rp_analyzer_quality.evals.checks
offline_check -I -B "$KIT/checks/m1_r1_public_checks.py"
offline_check -I -B "$KIT/checks/m1_r1_review_checks.py"
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin .venv/bin/python -B -m test.rp_analyzer_quality.evals.m1 evaluate --split dev
```

Reproduce the previous behavior from the unchanged base and v1.1 environment.
No protected materials were accessed or rescored. The [historical v1 result](M1_INDEPENDENT.md)
remains 6/8. F06 and isolation changes remain deferred. Public replay provides
no blind score or acceptance decision.

**Signed · shared_eval · Independent Evaluation Agent · 2026-12-12**
