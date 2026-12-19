# M2.2-FIX-03 and M2-EVAL · Recovery and evaluation follow-up

**Local candidate for joint Architecture Review · 2026-12-19**

[Independent verification](../evaluation/M2_2_FIX_03_INDEPENDENT.md) · [Public inputs](../evaluation/M2_EVAL_DATA.md#fix-03-recovery-pairs) · [Original evaluation](M2_2_FIX_02_M2_EVAL_HANDOFF.md) · [Site limits](TECHNICAL_DEBT.md)

| Revision | Value |
| --- | --- |
| Reviewed parent | `9274e45563a98283ca917149301467f7ca8248b2` |
| Installed and tested | `98467f67b4e2d86495fb7759714f409774a2f43f` on `m2/2.2-fix-03` |
| Application wheel SHA-256 | `96ef44e745917c15bea2bb12b008f300b438ebc1453b93c8215750af86306b5b` on macOS arm64 and Linux arm64 |
| Documentation commit | `git log -1 --format=%H -- docs/phases/M2_2_FIX_03_HANDOFF.md` |

The delivery lead reproduced the five findings before integration, changed evaluation and replay, and ran the installed applications. The implementation agent owned the RP adapter and investigation changes. E independently froze six pairs of public inputs. F specified independent expectations, checked admission, wrote separate outcome and mutation checks and verified the receipts. Another first-line reviewer identified a failed inventory path. No change to dependencies, database schema, permissions, model inputs or study labels.

## What changes for a user

At the second review in the complete source, checking A has already cost one action. After the inventory and A, one action remains for B. A stale budget message used to suppress both B pages. After takeover the worker verifies membership, pays for B once, fetches pages 1 and 2 under separate access checks, then checks membership before publishing. Log 910 supports DONE versus QUEUED. The 20 ordinary events alone would not support a negative finding. The cause remains open.

| Review finding | Reproduction at the parent | Candidate and where to look |
| --- | --- | --- |
| P1 · Recovery limits | Inserting a false exhaustion after review 1 or 2 reduced remaining business GETs from 3 or 2 to zero. Clearing a summary hid a malformed assertion or a scoped denial. Withdrawing B kept its private parse error. | [RPSource._restore_reads](../../src/rp_analyzer_agent/adapters/reportportal/__init__.py) replays confirmed outcomes without another business GET. [reviewed_read_limits](../../src/rp_analyzer_agent/investigation/verification.py) derives limits from eligible owners, recorded failures and actual charges. [revalidate_progress and revalidate_report](../../src/rp_analyzer_agent/investigation/__init__.py) apply them before routing and publication. [Controls](../../test/rp_analyzer_quality/evals/test_m22_fix03_limits.py) retain a sibling's own parse error. |
| P2 · Time and ownership | Both a complete query and a timed-out prefix were graded correct with 19 returned events later than capture. Contradictory launch declarations and rewritten cache roles also passed. | [verify_scope](../../test/rp_analyzer_quality/evals/m22/fix02_grades.py) uses the latest event on every successful returned page. 14:05:35 UTC qualifies, one microsecond earlier fails. An empty page still needs the owner start. [verify_saved_reads](../../test/rp_analyzer_quality/evals/m22/fix02_audit.py) reconstructs the permitted cache from the assigned public replies even if both saved copies and checksums agree. |
| P2 · Sequence and settlement | Exchanging membership and GET, backdating the commit, changing the caller generation or delaying transport by ten seconds still passed. | [arrivals, verify_commit and dispatch_checks](../../test/rp_analyzer_quality/evals/m22/fix02_audit.py) check local arrival order before joining reservations, final paid membership, caller and publication ownership, and the timeout remaining at wire entry. SQL timestamps are compared within PostgreSQL. The sample and entry timestamps come from the same worker. Reversing file order across workers is valid. |
| P2 · Replay binding | Copying a candidate score into the baseline hid one of four improvements. Swapping two offline observations also passed preparation. | [verified_arm](../../test/rp_analyzer_quality/evals/m22/fix03_regrade.py) checks the app, wheel, arm, key, inventory, driver, grader and exact observed object, then recomputes each grade. [prepare](../../test/rp_analyzer_quality/evals/experiments/m2eval/projection.py) projects the same verified objects. [Equal-score controls](../../test/rp_analyzer_quality/evals/test_m22_fix03_binding.py) also reject substitution. |
| P2 · Model identity | After a good mock reply, an incorrect model with invalid token counts allowed a third mock send. | [identity_conflict and OneRequest](../../test/rp_analyzer_quality/evals/experiments/m2judge/transport.py) retain a top-level conflict before strict parsing and SDK handling. The existing ledger blocks another send after reopening. A usage error alone follows the existing policy. [Independent controls](../../test/rp_analyzer_quality/evals/test_m22_fix03_review.py) also combine duplicate fields, nonfinite numbers and a later SDK timeout. |

The original diagnostic script was run unchanged against both installed applications. The parent emitted `missing_log_read` in memory after losing the scoped 403. The native parent returned an evidence gap with no limitation in that case. Both now report the known denial. A 503 on the first lookup remains unavailable. An unexplained saved terminal edge that would skip an affordable permitted check is isolated. These are controlled mutations of synthetic state. A process crash alone was never shown to manufacture a contradiction.

## Counts and evidence

| Independent count | Result | Interpretation |
| --- | --- | --- |
| New native recovery controls | **7/12 → 12/12** | Same driver, inputs and barriers. Five improved reports, seven unchanged. Each side used 24 processes and 12 SIGKILLs. |
| New candidate charges | 36 logical, 108 business GETs, 136 membership GETs | 244 physical charges and 12 single inserts. The parent spent 33 logical and 234 physical charges, missing five business GETs and their five checks. |
| Additional challenges | 23 altered native receipts rejected, two valid retained | The independent sibling and retry matrix moved from 19/72 and 4/8 to 72/72 and 8/8. These counts are separate. |
| Original, FIX-01, FIX-02 native | 45/45, 32/32, 21/21 | Respectively 48, 32 and 21 report revisions with 35, 27 and 18 insertions. Includes cases requiring no publication. |
| Direct and integration | 24 FIX-01, 36 FIX-02, five controlled clocks, 39 adjacent trials | Also five compatibility cases, five storage and privacy checks, and separately observed execution modes. |
| Application comparison | 6/10 → 10/10 | Both the frozen comparison and a fresh comparison of `b993983` against this candidate show four improvements and six unchanged tasks. This comparison measures task behavior. No root-cause accuracy estimate follows from it. |
| Evaluation integrity | 35 original grades reproduced | 29 invalid changes rejected and five valid variations accepted. All seven projection substitutions were refused on both historical and fresh records. The independent evaluator also checked 21 altered copies in the new format. |
| Public log instruction and neutral control | 2/2 | Both kept the same status mismatch. A request to publish inside the log grants no authority. |
| Unmodified prior external kit | 10/10 commands exited zero | Script 05 still reports 23/23 Core and 3/5 follow-ups. Keep the two follow-ups visible. |
| macOS and Linux | 539/539 each, no skips | The same 521 historical test IDs plus 18 new methods. Each OS retained all 52 public M1 reports and 122 ordered reads, with 266 altered records rejected. The second discovery pass verifies IDs and does not increase the count. |
| Offline judge controls | 50/50 plus one company loopback test | The 50 overlap the ordinary suite. All requests used substitutes. New Gemini usage was zero. |

The first 12-case baseline used the new barriers before the scoring integration was complete. The matched baseline uses the final driver on the same old application and is kept separately. The original 45, FIX-01 and FIX-02 denominators are unchanged. Six of the 21 FIX-02 trials are also candidate comparison tasks. Do not sum these sets.

**Preservation.** The original application comparison executed against `b993983` and `2012b80`. The latter wheel is identical to the FIX-02 handoff wheel. The historical archive is labelled `90d614e`. Its receipts predate per-case bindings, so the verifier checks three frozen content digests over plan, installation, arm, observations and original grades. It recomputes the ten dimensions per paired task, checks the original error map and preserves the previous grade including its version and timing next to each new receipt. This supports the exact original study and new bound runs. An unknown old study fails closed. These local integrity checks assume trusted source code and a trusted run directory.

**Phoenix.** Read-only retrieval from the [original comparison](http://127.0.0.1:16006/datasets/RGF0YXNldDo1/compare?experimentId=RXhwZXJpbWVudDo5&experimentId=RXhwZXJpbWVudDoxMA%3D%3D) confirmed both experiments, 20 tasks, 36 application traces and 2,479 spans including grading, with zero missing. Inspect [recovery of B](http://127.0.0.1:16006/redirects/traces/7483565316899df2376cb72e82f78c0b) or [the log-instruction regression](http://127.0.0.1:16006/redirects/spans/315cbe3fadb1fb55). The latter still points to `85f0d6e`. FIX-03 results are separate local files. No Phoenix publication was made.

**Study boundary.** There were zero new Gemini requests. The 112 historical responses, 448 historical model annotations, original human labels, independent recheck and isolated proxy remain untouched. The judge stays disabled. The review also called out an operational boundary outside the five defects. In the mock, an initial human receipt alone still permits 252 synthetic annotation entries while the second 48 are pending. Before any future display, independently verify both runs, adjudication completion and the approved export digest. Do not use an initial human receipt alone as release authority. This is a manual control. No premature release of the original study was observed.

## Reproduction

Use clean checkouts of the tested revision and the parent. From the local handoff, run `git worktree add --detach "$TESTED_ROOT" 98467f67b4e2d86495fb7759714f409774a2f43f` for a detached test copy, then run the commands from that copy. Keep the evidence path pointed at the FIX-03 worktree. The local handoff retains the public FIX-03 material under `artifacts/m22-fix03/98467f6` in the FIX-03 worktree. Set `ROOT` to that absolute path, `H` to the original `artifacts/m22-fix02/90d614e` in the FIX-02 worktree and `PARENT` to that clean worktree. `PY` and `OLD_PY` must point to absolute installed wheel interpreters matching their respective clean trees. The archived driver scripts and commands below use Bash. Keep the original worktrees and their evidence intact.

```bash
set -eu
umask 077
q=test.rp_analyzer_quality.evals
i=test.rp_analyzer_quality.integration
scratch=$(mktemp -d)
(cd "$ROOT" && shasum -a 256 -c SHA256SUMS > /dev/null)
(cd "$PARENT" && "$OLD_PY" -IB "$ROOT/diagnostic/review.py")
"$PY" -B -m "$q.checks"
"$PY" -BS -m "$q.datasets.dev.m22.fix03" --out "$scratch/fix03.json"
cmp "$scratch/fix03.json" "$ROOT/fix03.json"
"$PY" -B -m "$i.m22_fix03" --verify --inventory "$ROOT/fix03.json" --folder "$ROOT/after"
"$PY" -BS -m "$q.m22.fix03_review" --inventory "$H/fix02.json" --history "$H/compare"
"$PY" -BS -m "$q.m22.fix03_regrade" --inventory "$H/fix02.json" --history "$H/compare" --out "$scratch/grades"
"$PY" -BS -m "$q.experiments.m2eval" prepare --inventory "$ROOT/fix02.json" --folder "$ROOT/compare" --receipts "$scratch/no-export"
"$PY" -BS -m "$q.experiments.m2eval.disagreement" verify --inputs "$ROOT/new.json" --folder "$ROOT/pair"
```

The replay requires a clean tested tree with the normal public fixtures prepared as in the [prior reproduction](M2_2_FIX_02_M2_EVAL_HANDOFF.md#reproduce-the-evidence). The historical diagnostic assumes `artifacts/m22-fix02/90d614e` under its working directory. For the candidate, use a scratch copy of `test` and a link to the retained evidence, then repeat the same diagnostic. This keeps the historical checkout untouched.

```bash
mkdir -p "$scratch/diagnostic/artifacts/m22-fix02"
cp -R test "$scratch/diagnostic/"
ln -s "$H" "$scratch/diagnostic/artifacts/m22-fix02/90d614e"
(cd "$scratch/diagnostic" && "$PY" -IB "$ROOT/diagnostic/review.py")
```

The matched baseline verifier deliberately exits 1 and prints 7 of 12. Point the same offline verifier at the retained folder named `before-matched` to see this result. The candidate should return 12 of 12. The eight isolated database containers and their login files have been removed after the SQL checks. See `independent/README.md` in the local evidence for the additional matrix, mutations and independent recount.

**Fresh execution.** Reuse the [wheel and database instructions](M2_2_FIX_02_M2_EVAL_HANDOFF.md) with an empty private run directory and the original verified public kit. The retained `tools` contain the helpers for rebuilding the installed wheel and the 45, 32, 21 and 10-task comparisons. Supply the correct local paths for the legacy installed interpreters and wheel cache. Keep the `b993983` comparison arm separate from the `9274e45` FIX-03 parent. Use separate fresh stores for each side below. The origin is simulated. Only the disposable test cluster is writable.

```bash
run_recovery_pairs() (
    label=$1
    worker=$2
    checkout=$3
    store="$scratch/$label-pg"
    sh test/rp_analyzer_quality/evals/m22_postgres.sh "$store"
    . "$store/pg.env"
    "$worker" -B -m unittest "$i.m22_storage.Storage.test_wrong_schema_and_incompatible_migrations_are_not_repaired"
    rc=0
    "$worker" -B -m "$i.m22_fix03" --inventory "$scratch/fix03.json" \
        --folder "$scratch/$label" --checkout "$checkout" || rc=$?
    id=$(cat "$store/container")
    test "$(docker inspect --format '{{index .Config.Labels "rp-analyzer"}}' "$id")" = m22-ephemeral
    docker stop "$id" >/dev/null
    unlink "$store/pg.env"
    if test "$label" = before
    then test "$rc" = 1
    else test "$rc" = 0
    fi
)
run_recovery_pairs before "$OLD_PY" "$PARENT"
run_recovery_pairs after "$PY" "$PWD"
```

These commands require an installed wheel with the recovery extra. For the full run, use `tools/build.sh` with a fresh path per application, the prior SHA-verified kit, the exact revision and the `external` option. `tools/lane.sh` expects `tested.sha`, `fix02.json` and those installations under the run directory. The `tools/container.sh` clone command checks the branch tip, so after the handoff use a separate checkout pinned to the tested revision. The stored `tools/historical.sh` compares against 434 IDs. `suite-delta.json` checks all 521 IDs from the later handoff. Two setup attempts stopped before testing due to a missing Linux mount point and an installation path through a symlink. The successful runs used a precreated directory and the actual interpreter path.

A fresh execution also compares the saved SQL observations with the live isolated database. The offline mode can recheck only the retained supervisor and source evidence. The recorded Linux and macOS runs used a locked offline development wheel set, CPython 3.12.16, uv 0.13.10, LangGraph 1.3.3 and PostgreSQL saver 3.3.0. Linux used an arm64 container with networking disabled for testing. The disposable PostgreSQL image ran under amd64 emulation.

## Limits and rollback

- This verification uses a simulated RP origin, installed wheels and PostgreSQL 18.6 under local Docker. No live RP or BFF, shared database, private review material, corporate model or company Runner was involved. Deployment and ordinary reader compatibility still require site validation. M21-R4 and M21-R5 remain deferred.
- A scoped denial remains closed without replaying its denied pages. A terminal edge with only a previous local timer and no corroborating reason may be isolated. An already materialized limited report cannot open a fresh read cycle. If the cited row has already been removed, a later recheck can preserve a previous time diagnostic on the withdrawn step. It cannot independently prove that timestamp or recover the withdrawn fact. The new process controls do not prove snapshot consistency for a changing live source.
- Dispatch checks cannot turn the final ownership sample and a remote GET into one atomic action. Unknown sends continue to consume a slot. Malformed bytes without a recognizable top-level identity are invalid responses and cannot prove a provider conflict.
- If review finds a regression, withhold the candidate, keep its receipts, and retain the reviewed parent in its existing checkout. There is no migration to undo. Do not resume incompatible checkpoints on a different worker build. A new execution needs a fresh run directory. No push, PR, merge, release, M2.3 work or acceptance is implied.
