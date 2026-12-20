# M2 closeout · Second-line findings

**20 December 2026 · First-line fixes submitted for Architecture Review**

Branch `m2/closeout` started at `f6645b9cd5e9dc774f91d8bb3bc1c9083cbfeeeb`. The final tested revision is **`c4c16d4d9acba86a34d4b43a2e736aaa562c0854`**. Use it for a replay. The next commit contains only documentation. The [original handoff](M2_CLOSEOUT_HANDOFF.md) and its measured results remain historical.

The implementation agent owned Docker selection. The head agent owned the receipt checks and integration. The producer froze public inputs separately. The [independent evaluator](../evaluation/M2_L2_INDEPENDENT.md) admitted them and tested the decision boundaries, including caller types that exposed a remaining issue at interim `096c5ea`. Application code, dependencies, original evaluation inputs and existing scores are unchanged.

## Two decisions

| Business question | Before | Decision and control at the tested revision |
|---|---|---|
| M2-L2-01 · Can this job reach a different Docker engine from the one checked? | A local host could mask a remote named context. Linux image inspection and standalone cleanup also reached the engine before validating locality. | [pin_local_docker](../../ci/local_docker.sh) resolves a named context explicitly. Without one it uses the host or the active context. It requires one absolute Unix socket, clears the context and exports the selected host before [the first engine call](../../ci/regression.sh). [Setup and cleanup](../../test/rp_analyzer_quality/evals/m22_postgres.sh) apply the same check. Cleanup still verifies daemon and resource ownership. [LocalDocker](../../ci/regression_checks.py) exercises both selector orders. |
| M2-L2-02 · Does a recorded non-send prove the deadline had elapsed? | An expiry receipt saved after reservation but one microsecond before the effective deadline scored as valid. | [dispatch_checks](../../test/rp_analyzer_quality/evals/m22/fix02_audit.py) requires settlement at or after the final SQL deadline. [dispatch_controls](../../test/rp_analyzer_quality/evals/m22/fix03_review.py) moves only the save time. At minus one microsecond only budget fails. Equality and plus one microsecond pass, including an equivalent offset. Short sends and takeover still leave the reservation unresolved. |
| Does the same rule hold for the earlier expiry worker? | The earlier probe accepted any non-null settlement. | [reconcile_worker](../../test/rp_analyzer_quality/evals/m22/fix01_audit.py) binds the expiry to the reserved launch, job and typed caller. [check_expiry_receipt](../../test/rp_analyzer_quality/evals/m22/fix02_recount.py) checks equality, premature settlement and malformed caller generations. Worker elapsed times stay separate from SQL timestamps. |

## Evidence

In the handoff worktree use `E=artifacts/m2-l2/c4c16d4`. The local evidence manifest is `SHA256SUMS`. Counts below describe separate checks. Repeated runs and additional controls do not enlarge any historical denominator.

- Docker selector checks improved from 69/128 to 128/128. Of 73 configurations requiring refusal, 49 reached the simulated engine before the fix and zero afterward. A separate real local check paired the active named context with an unused socket and verified the same daemon ID. See `identity.log`.
- Both platforms ran the same 553/553 methods, 13/13 CI controls and one interrupted duplicate. macOS passed 14/14 FIX-04 cases. The first Linux run failed at 13/14. A full rerun in fresh, isolated containers at the same commit passed 14/14. See `a-mac.json`, `a-linux.json` and `platform/linux-first/`. All used the same application wheel as `505c1ae` and PostgreSQL 18.6. Docker ran the preloaded amd64 database image on arm64.
- **Open timing risk** · In `denied_distinct_review_a_intact`, reservation 21 preceded settlement 20 by 664,854 microseconds in SQL. Worker event timestamps also decreased. The first Linux receipts reproduce the rejection offline. The failing case passed on the rerun. The cause remains unverified. Both runs retain the same strict ordering rule and their own evidence.
- Fresh isolated databases supplied 32/32 FIX-01 worker results and 24 separate direct controls. The FIX-02 comparison retained 6/10 on the old application and 10/10 on the candidate. Six candidate recovery assignments plus 15 additional native cases give 21/21. The dispatch and FIX-01 probes settled 36,019 and 13,319 microseconds after their respective deadlines. The source journal and saved SQL were checked before disposal. See `live/check-*.json` and `live/compare/`.
- The original 45/45 cases were replayed offline against 48 retained observation digests. [verified_arm](../../test/rp_analyzer_quality/evals/m22/fix03_regrade.py) recognizes the three exact bound arms from `505c1ae` under the changed grader. The older archives at `90d614e` and `98467f6` also reproduced every verdict. See `original.log`, `archives/` and `independent-notes/verified/`.
- Offline M2.3-B used the independently checked 108-file transfer `1b3cc2fbcfbab333e9306a96e24eb5cc0ac2566c961bae6f8d75b7b0bda4aaa8`. macOS and Linux produced identical summaries and each passed 8/8 checks with a substitute receiver. Export and Judge stayed off. The [earlier Phoenix results](M2_CLOSEOUT_HANDOFF.md#phoenix-walkthrough) belong to the earlier revision.

## Replay

Use clean checkouts of the tested revision, Python 3.12 with the recovery wheel installed, and the retained evidence directory as an absolute path. For real local platform and database runs, the [original prerequisites](M2_CLOSEOUT_HANDOFF.md#reproduction) still apply. Use one fresh checkout per platform.

```sh
set -eu
(cd "$E" && shasum -a 256 -c SHA256SUMS >/dev/null)
python -B -m ci.regression_checks
q=test.rp_analyzer_quality.evals
python -BS -m "$q.m22.fix03_review" --inventory "$E/live/fix02.json" --history "$E/live/compare"
python -BS -m "$q.m22.fix03_regrade" --inventory "$E/live/fix02.json" \
    --history "$E/live/compare" --out "$(mktemp -d)/regrade"
export M2_BUNDLE="$E/bundle" M2_BUNDLE_SHA256=1b3cc2fbcfbab333e9306a96e24eb5cc0ac2566c961bae6f8d75b7b0bda4aaa8
python -BS -m ci.phoenix_checks
# Replay the retained failed and successful runs separately
for run in linux-first linux mac
do
    folder="$E/platform/$run"
    code=0
    python -B -m test.rp_analyzer_quality.integration.m22_fix04 --verify \
        --inventory "$folder/fix04.json" --folder "$folder/native" || code=$?
    case "$run" in
        linux-first) test "$code" = 1 ;;
        *) test "$code" = 0 ;;
    esac
done
# Full macOS job, with a preloaded uv cache and local postgres:18.6
sh ci/regression.sh all
# In a separate clean checkout with the local Linux image and preloaded wheels
M2_A_WHEELS="$WHEELHOUSE" sh ci/regression.sh linux
```

All 11 temporary PostgreSQL stores and associated workers were removed. See `cleanup.log`. The independent replay instructions are in `independent-notes/README.md`. No live RP, BFF, shared database, Phoenix publication or model request was made. The [field and pilot limits](TECHNICAL_DEBT.md#m2-carryover) remain. Both corporate Runner jobs await site verification. Final disposition remains with Architecture Review and the Owner.
