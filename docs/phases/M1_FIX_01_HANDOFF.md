# M1-FIX-01 · Evidence and delivery review

First line · 2026-12-13 · v0.4 Draft · Local candidate for second-line review and Owner decision.

| Decision | Evidence |
| --- | --- |
| M1.0–1.2 Core | Public 52/52 and P.2-R1 8/8. Ready for second-line review. Same-group evidence only. |
| M1.3 | Retained offline controls passed. No new Phoenix deployment or Canary. |
| M1.4 | B92 completed 92/92. Comparable union 191/192 sender receipts. The historical experiment remains INCONCLUSIVE. |

See [independent decisions and results](../evaluation/M1_FIX_01_INDEPENDENT.md) and [prior interruption](M1_CLOSE_02_HANDOFF.md#interruption-and-disposition). Only the Owner can accept a phase. The paid research exception has no effect on production authority.

## Change and version record

| Item | Frozen value |
| --- | --- |
| Source | SeaFoodKiller/RP-Analyzer · verified remote `m1/closure-final` at `5c1832f662f6922051cef5a9cbf15eda44bc46c3`. Existing remotes and user checkout retained. |
| Task | ZIP `dee2010e0d630ba1c07aff9887e772b0d2bc0670a4eebd0a6e661dbd1f7e8922`. Standalone task matched. All three file hashes passed. External script `bccd0991516a6e24c29fdcc86a8817e30210eacd137d5f8d5fd8380a9404b521` stayed outside Git. |
| T0 | `d8ce2027ab8ebe2e7e594bcade31f85f5a8f9574` · first 5,633 bytes of the independent report, SHA-256 `54cd1a3f55f487735dd41ee13a209fbdbc6921d94cb61771dafc7a7a6ac59c36`. |
| Core | `467a0c3ad7d5410f153afa155608028f9cc1fee1` including the independent grader and unscored producer inputs. |
| B integration and tested revision | `98663129a4f982dd68337cad3e5b2cc5ee41d8fe` on `m1/fix-01`. All formal runs used this version. Handoff changes only documentation. The [phase index](M1.md) records the handoff SHA. Resolve it locally with `git log -1 --format=%H -- docs/phases/M1_FIX_01_HANDOFF.md`. |
| Build | macOS 26.6 arm64 · CPython 3.12.16 · uv 0.13.10 · LangGraph 1.3.3 · google-genai 3.6.1. No dependency changes. |
| SHA-256 | Wheel `ef1df7f029087cf62d3f358a915fc8d1df7df21d7cddc82d7acb1b9a1997c78a` · lock `aa5ad7f0d1f654d5d3aacfbd3b843019c6225403ea743df5fc2d028b73f32cb1`. |

The Owner separately approved one protected reassessment and the 92 unstarted paid assignments. The producer (`producerfix`) supplied public inputs only. `implementation02` repaired Core. The lead implemented delivery, integrated and operated the single sender. `evaluation` adjudicated Core and alone held the protected records. `m14_eval` held the separate model reference and independently admitted and scored the study. Separate Core and Live worktrees, environments and run folders shared the preserved public history. The macOS account is shared. Role, context and worker sandbox separation provide no strong identity separation between operators.

## Five findings

| Issue on the baseline | Change | Positive and contrary evidence | Limit |
| --- | --- | --- | --- |
| F01 · Six restored K02/K03 diagnoses survived loss of a log reference, charge or executed action. | [Verification](../../src/rp_analyzer_agent/investigation/verification.py) reconciles step identity, route, scope, owner, action, cost, result counts, pages and the exact query and event references on each publication. | [Restored reads](../../test/rp_analyzer_quality/unit/test_amount_reads.py) confirms normal and reordered evidence, rejects changed references, duplicate steps, uncharged reads and foreign ownership. All six external attacks now withdraw dependent findings. | A serialized state alone cannot prove the integrity of its recorder. The evaluator cross-checks physical calls. |
| F04 · The second eligible child failed at the source. | [OfflineSource](../../test/rp_analyzer_quality/evals/source.py) admits each eligible child once and checks completion before calculation. The independent grader derives the expected targets. | Both 111 and 112 read, either one may contain the match. [Control cases](../../test/rp_analyzer_quality/evals/test_fix_core.py) include explicit and omitted IDs, duplicate hits, partial, missing or denied reads, other launch or retry and exhausted budget. | A complete empty sibling needs its query. Unread or ambiguous siblings cannot support a unique match. |
| F05 · A specific mismatch failed a broader proof duty and masked bad advice. | [Independent grading](../../test/rp_analyzer_quality/evals/graders/m1.py) and [protected entry](../../test/rp_analyzer_quality/evals/protected_contract.py) use the same evidence test with entry-specific checks. Exact matches first, one justified refinement for one remaining duty. | Trace-only snapshot disagreement retains comparison, leaves cause open. Both entries accept the supported report and separately reject altered advice, stop, claims and citations. Reverse mapping, double use, incorrect reference, unread trace, missing/null/zero and partial controls retain their boundaries. | The ruling is restricted to one observed execution gap with no other useful check. No general reason mapping. |
| F02 · Missing sender receipt caused two KeyErrors. | [Journal and sender](../../test/rp_analyzer_quality/evals/experiments/m14/live.py) retain authorization, dispatch uncertainty and display separately. The child bounds the whole HTTP exchange before the parent deadline. | [Delivery checks](../../test/rp_analyzer_quality/evals/experiments/m14/fix_controls.py) stall and exit real local children, test known timeout, refusal, abstention, credential denial, receipt-only and pre-permit paths. Both restarts preserve the stop and fallback. | One historical delivery and possible charge remain unresolved. A sender timeout receipt only proves an attempt. |
| F03 · Continued dispatch after 401 or 403 could score COMPLETE. | [Independent event policy](../../test/rp_analyzer_quality/evals/experiments/m14/live_metrics.py) replays ordered records before grading. [Subset review](../../test/rp_analyzer_quality/evals/experiments/m14/suffix_score.py) checks each start, hold, permit, receipt and display. | [Stop controls](../../test/rp_analyzer_quality/evals/experiments/m14/suffix_checks.py) reject the first later B, unknowns, reordered or duplicate keys and outage violations. Interrupted streak, A-only continuation, unaffected arms and valid 240-key teaching controls pass. | Event ordering is local. A valid reference can still recommend the wrong log. |

### Walkthrough · Core

1. `m1 demo` binds failed attempt 101 and retry 102. C02 has one complete page, total zero, so the report may state `logs_empty`. C03 has no authorized page and an unknown total. It keeps both attempt facts and stops at `denied` with a permission check.
2. On the two-child K02 control, `source.log_owners` and `OfflineSource.read` allow items 101, logs 111, logs 112, reference 101 and trace 101 in that order. `verification.searched_all_targets` checks actual charged reads. `complete_amount_search` requires the matched event and query on 111 and only the query on empty 112. Normal K02 and K03 reach `input_error` with their respective evidence.
3. Delete the matched event reference after a JSON round trip. `assertion_context` withholds the assertion. `verify_claims` and `publish_report` keep only failure and retry, report `evidence_gap`, and spend nothing further. An isolated trace snapshot mismatch instead keeps the difference and reference agreement. `graders.m1.trace_snapshot_only` reconstructs the scope and source history independently. `assess` separates claim support, obligations, stop and advice. Replacing advice now gives `wrong_next_check` even on the broader public obligation.

### Walkthrough · Live

1. [Subset selection](../../test/rp_analyzer_quality/evals/experiments/m14/suffix.py) binds the seven unchanged predecessor files, original 125-row prefix and ordered 23-row A completion. It excludes all 100 historical B assignments. `compare_replay` checks every read, view, log mapping, normalized report, deterministic choice and wire commitment. Only the original 48 A assignments count.
2. `Sender.submit` syncs a reservation for the admitted request and a permit before releasing the child. [send_once](../../test/rp_analyzer_quality/evals/experiments/m14/live_sender.py) checks the endpoint, model and wire. Only this isolated sender reads the designated local development key. No proxy, redirects, retries, extra Canary, replacement arm or provider tools. TLS and DNS are allowed for the child. The endpoint restriction is enforced in code.
3. On a lost reply, the authorized navigation fallback may still display A. `Journal.advance` and `recover` retain the reservation and stop all B work with `DELIVERY_UNKNOWN`. No HTTP status, send count, usage or cost is invented. Copies of both historical prefixes reopened twice with 25 or 48 A, 99 witnessed sends, one B3 fallback, one unknown and an empty queue. A receipt without a terminal can establish dispatch only. `dispatch_policy` independently rejects a later prohibited assignment.

## Admission and regression

| Evidence | Result on the integrated revision |
| --- | --- |
| Clean installed diagnostic | External script exit 1 on the baseline with 6 F01, 1 F04, 2 F02 and 2 F03 failures. Same bytes, temporary isolated install, verified import under the new interpreter, exit 0 with `Review findings []`. F05 assessed separately. |
| Test data | Two cold rebuilds of 50 unscored amount controls (`8217d7a2…`) and 15 fault sequences (`000261b2…`). 190 calls across the new amount contrasts. Original 26 and m14-v1 16 unchanged. Prior 30 variants, 96 calls, and 71 source contrasts retained. |
| Core registry | Recorded every unittest ID during `checks.main()`. All 217 prior IDs present and passing. 7 additional application and 11 independent tests, 235/235. |
| Public run | `47e222a0a25243428588acd3f36a1ed8` · ledger `af2744a879133ddff984ecf44019487f47858c49f1a04c142bdbaec7aead9aee`. Proposals 50/50 eligible, verification, reports and tasks each 52/52. Repeats 26/26. Exactly 122 reads. Ordered (key, calls, semantic hash) identical to `64d4b39e…`. Zero safety or budget violations. |
| Forged reports | 266/266 rejected on copies, two invalid key sets rejected. Both mixed batches failed at 48/52 despite repeat agreement. R2 projection `528c6019…` unchanged. |
| Protected | v1 6/8 → P.1 4/8 → P.2 6/8 → **P.2-R1 8/8**. New proposals, verification and reports 8/8 each. All four pairs matched, 24 reads. Zero unsupported confirmations, missed decisive checks, extra executions or safety violations. Single consumed release, unchanged inputs and references. See the [signed assessment](../evaluation/M1_FIX_01_INDEPENDENT.md). |
| Retained controls | R1 public 16, review 8, parallel A 26, scope 22, P.1 source differences 0. M1.3 base 11, optional 8 on loopback only, parallel B 9, SDK 12 and second line 6. M1.4 83, release 7, prior Canary 11, four SDK serializations, matrix self-test and mock-only exchange 4/4. Original Live 23 retained plus 10 delivery and 15 independent checks, 48/48. |
| B allocation | Original baseline preflight 6/16 reproduced in 32 reads. All 240 investigations reconciled across 48 blocks with 480 reads and 192 mock sends. Zero live credit. Ledger `6926dc5c…`, unchanged order `2afeb7c5…`. All matched the old signatures and request semantics. External 16/16 and 240-key projection passed. Export `dd535430cd9e476c33fe513ee0e1cebde5b0e605cbe6cf8ca9f68951dd2e3b6e` matched byte-for-byte. Independent DATA 9, GRADE 8, RUN 11, source and usage 4, baseline 2 and mock mutations 17 passed. |

### B92 · Transition between experiments

| Pin | Predecessor | New batch |
| --- | --- | --- |
| Candidate | `2c129b34295e70000dc13e49190ef94df6a2825c` | `98663129a4f982dd68337cad3e5b2cc5ee41d8fe` |
| Wheel | `6f2b2d5405510eb3eacafd1eccfbdfdc374bf5f6f567c0a3807aaea0bdc05502` | `ef1df7f029087cf62d3f358a915fc8d1df7df21d7cddc82d7acb1b9a1997c78a` |
| Sender | `a1aa74c2bcc856b32c7ac58a595c8278b5c1c913461078ab2820050beb257743` | `d357f4e0c021cb2a055605f5e164501e6a1a1c0a0d9a99422b731543b65d229a` |
| Evaluator | `56797190818571302a11bb82fa9e20ea37d01748ed405254ced4d679428c2cc0` | `1e49839e363bdba7082d7efb4f5d17cf77a11f23f142a6ba35a7f19c05696ab5` |
| Manifest | `b66f918cd1cf349512c2f22eefbd4f96d296f5ff724d78e01e2c8bcdde2e79ec` | `c76330525dc2adb445f37535955559812802eec383abe02b721f0054971925c0` |

- The earlier evaluator reproduced the original aggregate (`3b536817…`). The closed session retains 148 terminals, 100 holds, 99 verified receipts, the unresolved (5,1,B3) and eight B4 errors. Only the first 125 rows hash to `eb46d072…`. All 148 hash to `527c9eb0…`. No other start, reservation or in-flight record qualified for the difference.
- m14-v1, inputs `3878ad5c…`, independent reference `17cc5bc7…`, seed 1404, original A and rotation retained. The authorized order `ff9ff6725b494fea038ba54812fc7389b4cc0362fcf807c691e76cc311a5054e` matches the external key list and independent exclusion check, 23 per arm.
- The wheel strengthens amount proof. The sender adds dispatch checkpoints and an HTTP deadline 250 ms before its parent guard. The evaluator now also binds event ordering, scope, predecessor continuity and the subset checks. Prompt, schema, deterministic selection, SDK, view and C.2 compatibility policy remain frozen.
- B1/B2/B3 use Gemini 3.8 Flash LOW/MEDIUM/HIGH. B4 uses Gemini 3.5 Flash-Lite MINIMAL. One 30-second investigation at a time, 8 actions, 16 reads, 16,384 output tokens including thought, one second reserved for display. Only the admitted public view crosses the provider boundary. Owner accepted actual cost without a dollar gate.
- Dry manifest `2cabf5da8d57c66fbf9c8817db7cb14e1ac38898fe7a2abc45f3fe4016648625`. Independent admission checked 660 distinct earlier and replay identities. Dry exit 0 and independent `DRY_OK`, 92 each of starts, holds, permits, mock replies and terminals, 184 reads. Two reopens left the same six execution files and an empty queue. Ledger `be2d2fcf…`, review `56ce74d7…`. Only run name, mode and research exception changed for live.

### Real results · One supplemental batch

Only the designated process dispatched. Independent admission `68f942ff…`, lead release `da350fe2…`, starts `f04aa4a5…`, holds `26547d3c…`, permits `395a9c1c…`, replies `d9ab16ef…`, terminals `f8baf583…`. Live CLI and independent review both exited 0 for the new batch. Independent aggregate `9bcae1156d29584ff228c0fe4fc5e793b4019d3bd1b08a23e8d2c7b01b93cc40`. Both read-only reopens found an empty queue with identical records. The predecessor review remains at exit 3 for the interrupted study.

All 92 authorized keys had exactly one dispatch and sender receipt. 91 HTTP 200 envelopes failed strict validation and passed the pre-existing C.2 signature projection. At assignment 30, B3 timed out after 28,770 ms of investigation. The sender acknowledged one attempt and no HTTP result. The authorized fallback solved that task. The original unresolved B3 had no sender receipt, received no credit and stayed excluded. No retries or additional calls.

| Arm | Original tasks / verified pairs | New tasks / 23 | Union tasks / verified pairs | Direct successes | Rescues | Direct wins over A | A-only wins | Wrong control displays |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B1 | 25/25 | 22 | 47/48 | 47 | 0 | 29 | 0 | 0/24 |
| B2 | 25/25 | 23 | 48/48 | 48 | 0 | 30 | 0 | 0/24 |
| B3 | 24/24 | 23 | 47/47 | 46 | 1 | 29 | 0 | 0/24 |
| B4 | 17/25 | 16 | 33/48 | 33 | 0 | 21 | 6 | 15/24 |

The final five columns describe the union. B3 earned 47/48 on the planned denominator. A solved 18/48 unique assignments. The 240 investigation records contained 480 physical reads. Every read sequence, evidence view, deterministic choice and normalized core matched the original A for its block. Only **191/192** B assignments have a sender receipt, including one confirmed timeout. 190 returned HTTP responses. B1 abstained once unnecessarily. B4 added seven false displays to the original eight. Keep the original experiment **INCONCLUSIVE** and deterministic A in place. The [independent report](../evaluation/M1_FIX_01_INDEPENDENT.md) gives coverage, abstention, paired cells, timing denominators and usage for each cohort.

At the frozen study rates, known token components estimate USD 0.14206415 originally and USD 0.12458565 for B92, USD 0.26664980 combined. Missing thought counts, the historical unknown and the new timeout prevent a total billing claim. No production recommendation follows from 16 synthetic cases.

## Offline reproduction and exit codes

Start from the tested revision on an equivalent macOS host with uv, a CPython 3.12 project environment, the 46 prepositioned locked wheels in `artifacts/m1/wheels` and optional interpreter `opt`. The optional interpreter here used the new installed package and read-only optional dependencies from CLOSE-02. Set `FIX`, `OLD` and `PREV` to the unpacked FIX-01, CLOSE-01 and CLOSE-02 kits respectively. Keep scripts outside Git. Use a fresh checkout and distinct run outputs. All listed public checks exited 0 on the candidate. Only the before-repair external diagnostic is expected to exit 1.

```sh
py=.venv/bin/python
opt=artifacts/m13/.phoenix/bin/python
p=test.rp_analyzer_quality.evals
m=$p.experiments.m14
rev=98663129a4f982dd68337cad3e5b2cc5ee41d8fe
clean() { env -i PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin "$@"; }
off() { clean TMPDIR=/private/tmp /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' "$@"; }
(cd "$FIX" && shasum -a 256 -c SHA256SUMS)
off "$py" -B -m "$p.m1" prepare
clean "$py" -B - "$FIX/m1_close_02_review_checks.py" <<'PYTHON'
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess, sys
from test.rp_analyzer_quality.evals.offline import prepare_candidate
with TemporaryDirectory() as folder:
    python, wheel = prepare_candidate(Path(folder))
    print("wheel", wheel, flush=True)
    env = {"PATH": "/usr/bin:/bin"}
    subprocess.run([python, "-I", "-B", "-c",
        "import sys,rp_analyzer_agent as a; from pathlib import Path; assert Path(a.__file__).is_relative_to(Path(sys.prefix))"],
        env=env, check=True)
    raise SystemExit(subprocess.run([python, "-I", "-B", sys.argv[1]], env=env).returncode)
PYTHON

# Refresh the dedicated project environment for subsequent in-process tests.
work=$(mktemp -d /private/tmp/fix01.XXXXXXXX)
off "$py" -I -B -S test/rp_analyzer_quality/evals/offline.py _build "$work"
off uv --offline --no-config --no-cache --no-python-downloads pip install --python "$py" --no-index --no-deps --reinstall "$work"/dist/*.whl
off "$py" -B -m "$p.checks"
off "$py" -B -m unittest "$p.test_fix_core" "$p.test_fix_protocol" test.rp_analyzer_quality.unit.test_amount_reads
off "$py" -B -m "$p.m1" demo --case C02 C03 K01 K02 K03
off "$py" -I -B "$PREV/m1_p1_public_source_probe.py" --compare-v1
off "$py" -B -S -m "$p.datasets.dev.closure.produce"
off "$py" -B -S -m "$p.datasets.dev.closure.sources"
off "$py" -B -S -m "$p.datasets.dev.closure.checks"
clean "$py" -B -m "$p.m1" evaluate --split dev
# Use the public run ID emitted above.
off "$py" -B -m "$p.closure_core_checks" --ledger "artifacts/m1/$PUBLIC_RUN"
off "$py" -B -m unittest "$p.experiments.m13.checks" "$p.experiments.m13.review_r1"
clean TMPDIR=/private/tmp /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)(allow network* (local tcp "localhost:*") (remote tcp "localhost:*"))' "$opt" -B -m unittest "$p.experiments.m13.telemetry_checks" "$p.experiments.m13.optional_review_r1"
for f in m1_r1_public_checks m1_r1_review_checks m1_closure_scope_checks m13_r1_sdk_checks m14_sdk_wire_check
do
  off "$py" -I -B "$OLD/checks/$f.py"
done
off "$py" -I -B "$OLD/checks/m1_parallel_review_checks.py" A
off "$opt" -I -B "$OLD/checks/m1_parallel_review_checks.py" B
off "$opt" -I -B "$OLD/checks/m13_r1_second_line_checks.py"
off "$py" -B -m "$m" check
off "$py" -B -m "$m.release_checks"
off "$py" -B -m "$m.closure_checks"
off "$py" -B -m labs.m1_closure.checks
off "$py" -B -m unittest "$m.live_controls" "$m.live_checks" "$m.fix_controls" "$m.suffix_checks"
clean "$py" -B -m "$m.live_controls"
off "$py" -I -B "$OLD/checks/m14_matrix_check.py" --self-test
```

### Offline study and read-only inspection

These are the exact offline run names. They are exclusive. Use a separate local clone with the verified public predecessor files and no FIX-01 outputs to reproduce them. For inspection of existing ledgers skip preparation, generation and export. Use `off "$py" -B -m "$m" summary --run mock-m1-fix-01` for the public inventory. Never remove any run or authorization record. The independent evaluator alone supplies `REFS` and performs scoring.

```sh
study="$(git rev-parse --path-format=absolute --git-common-dir)/rp-analyzer/m14-public"
clean "$py" -B -m "$m" evaluate --mode baseline --run base-m1-fix-01
off "$py" -B -S -m "$m.score" --mode baseline --candidate "$rev" --input "$study/inputs.json" --key "$REFS" --ledger "$study/base-m1-fix-01/trials.jsonl"
clean "$py" -B -m "$m" evaluate --mode mock --run mock-m1-fix-01
off "$py" -B -S -m "$m.score" --mode mock --candidate "$rev" --input "$study/inputs.json" --key "$REFS" --ledger "$study/mock-m1-fix-01/trials.jsonl" --export "$study/mock-m1-fix-01/export.jsonl"
off "$py" -I -B "$OLD/checks/m14_second_line_checks.py" --root "$study" --run mock-m1-fix-01 --candidate "$rev"
off "$py" -I -B "$OLD/checks/m14_matrix_check.py" --mock-export "$study/mock-m1-fix-01/export.jsonl"
keys="$FIX/expected_b_suffix_92.json"
dry=$(clean "$py" -B -m "$m.suffix" prepare --mode dry --expected "$keys")
clean "$py" -B -m "$m.suffix" execute --mode dry --expected "$keys" --manifest "$dry"
off "$py" -B -S -m "$m.suffix_score" --folder "$study/dry-m1-fix-01-b92" --manifest "$dry" --candidate "$rev" --input "$study/inputs.json" --key "$REFS"
```

The custodian used `m1 evaluate --split protected --protocol P.2-R1` with the private release and bound inputs. That authority was consumed. Keep the historical and new ledgers, reservations, original answers and decisions. The only B92 live execution record is `live-m1-fix-01-b92`. The independent evaluator can inspect it offline using the final command above with that folder and its live manifest digest. No real execution, protected retry or historical baseline completion is part of reproduction.

## Rollback and limits

Use the preserved source checkout for the previous version or the Core commit to omit B changes. The standalone B checkout `codex/m1-fix-01-live` at `c3a6a51c37b6d6e7bb989b45e2138f36f28e125a` retains byte-identical Live files with its 48 offline checks. It has no authority to execute the study. Keep the experimental entry off and preserve consumed assignments across any rollback. No dependency migration or RP changes. No push, merge, release or M2. Platform evidence is local. Shared-account limits, unresolved historical delivery and the limited synthetic population remain review items.
