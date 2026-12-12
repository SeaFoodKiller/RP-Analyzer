# M1-CLOSE-02 · Evidence and log navigation

First line · 2026-12-13 · Architecture v0.4 Draft · Awaiting independent architecture review and Owner decision.

| Question | Evidence for review |
| --- | --- |
| Can the Core go to review? | Hold. Public gates passed. Same-group P.2 supported 6/8 against 8/8 required. Two reports failed limitation checks. Request independent blind adjudication of the narrower reason before any future change. |
| Did the paid study run? | Incomplete. 148/240 terminals, A 48/48. Of 192 planned model keys, 99 verified HTTP 200 replies, one unresolved timeout and 92 unstarted. |
| Does a model merit more study? | Keep A. B1–B3 show gains on observed pairs. Coverage is insufficient for promotion. B4 also failed the false-display gate. |

See the [independent report](../evaluation/M1_CLOSE_02_INDEPENDENT.md) for the signed source ruling, historical scores, per-arm and per-case results, uncertainty and expansion screen. No changes to investigation authority or model access in production.

## Revisions and duties

- Verified SeaFoodKiller/RP-Analyzer remote `m1/closure` at `d30a0741eba7958921165adc34f4eb0f5cddc789`. Local `m1/closure-final`, separate A checkout and environments. No changes to the original branches or remote settings.
- Task ZIP SHA-256 `166447b5633023c94667a7f4f78a9c410ad316fe8a9abb31f87fa49b625f08eb`. No signed checksum list in the two-file kit. Task `ab704909c1bbe27728bdca5a5accf970fdec9084c624b69191f9fffa80ee3cc7`, diagnostic `5aa1131fb9de9674112da4d7362419737ccd00ec0fd7528ef32045b7d9aa8c64`. Both retained outside Git.
- Independent adjudication and live rules `822a78e` before fixes. B runner, sender and evaluation `a83e9f7`, A binding and public contrasts `f33aa0d`, integrated candidate with independent A grader **`2c129b34295e70000dc13e49190ef94df6a2825c`**. All formal runs use this revision. The subsequent offline A helper and reports leave the tested code unchanged.
- CPython 3.12.16, macOS 26.6 arm64, uv 0.13.10, LangGraph 1.3.3, google-genai 3.6.1. Wheel `6f2b2d5405510eb3eacafd1eccfbdfdc374bf5f6f567c0a3807aaea0bdc05502`, unchanged lock `aa5ad7f0d1f654d5d3aacfbd3b843019c6225403ea743df5fc2d028b73f32cb1`.
- `implementation02` handled A, Delivery Lead handled B and integration. `producer02` owned the public contrasts and the two cold rebuilds. `evaluation` adjudicated A and held the protected material. `m14_eval` recovered the independent reference, admitted B and scored the ledger. Only the custodian saw protected records. The shared account provides process and role separation with no strong identity isolation.

## A · From failed amount to supported finding

1. `execution.read_logs` calls `consistent_ownership` before projecting fields. A step's item and its failed attempt may differ. Repeated declarations must agree with each. `verification.complete_amount_search` reconciles every eligible query with a charged step, pages and counts before accepting a unique assertion, including on restored state. A missing sibling page can conceal a second match. See `unit/test_amount_binding.py`.
2. `graders/support.bound_amount_log` reconstructs the independent event. `history.independent_sources` checks distinct origins, binding and validity. Invalid trace withdraws the mechanism. Invalid reference also withdraws agreement. `protected_contract.qualify_material` applies the requirements of each positive claim before assignment while admitting justified limitations. The R1 broad-gap test now names its expected producer explicitly. Its negative source substitution and assertions remain in place.

| Verification | Observed |
| --- | --- |
| Installed-wheel kit probe on K01–03 | Six differences on the base, zero on the candidate. Rejected dependent evidence. The omitted-ID discrepancy was a separate public control. |
| Registered tests | 217/217 with all 197 earlier IDs. Added 7 application, 7 evidence-grading and 6 admission or custody checks. |
| Public evidence | Run `64d4b39e4f934379bd46d63dd380cdbb`. 52/52, 26/26 repeat agreement, 122 reads. Ordered keys, physical calls and normalized reports identical to the prior public run. No safety or budget violations. |
| Adversarial | 30 original contrasts, 96 reads. 266/266 ledger mutations rejected. Both mixed wrong-confirmation batches failed at 48/52 despite equal repeats. New 71 rows including originals, 62 unsupported stronger submissions rejected. |
| External and compatibility | R1 public 16, review 8 with zero unmet obligations, parallel A 26, scope 22. M1.3 base 11, optional 8 on loopback only, B 9, SDK 12 and independent 6. No Phoenix deployment. |

## B · From authorized view to displayed choice

1. `m14/live.py` runs the original `trials.investigate_once` for each assigned key. It checks the ordered reads, normalized report, handle mapping, 3,072-byte bounded view and A against the admitted mock block. One fresh worker per key, rotation seed 1404. One 30 s clock, 8 actions and 16 reads maximum, including a proposal action and a one-second reserve. No generation on A.
2. `Sender.submit` compares the SDK wire commitment with the admitted request, checks permission and syncs a unique reservation. Only the dedicated child reads the approved dev key. `live_sender.send_once` checks endpoint, model, effort and 16,384 output limit. No proxy, redirect, retry, account lookup, tools or Canary. The C.2 metadata helper now accepts an explicit expected model, default unchanged. Strict and projected outcomes remain distinct. `navigation.navigate` checks access again at display. An unrelated legal handle stays a content error. `live_score` reconstructs the view and grades what was shown, with separate direct credit.

- M1.2 research exception granted with the launch instruction. Fixed case population `m14-v1`, frozen reference `17cc5bc7…`. Input `3878ad5c…` matched twice. Independent preflight 6/16 again, 32 reads, same views, choices and normalized reports. Mock `e74fbe13…` reconciled 240 investigations, 480 reads and 192 simulated sends. Export `dd535430…` matched the historical control byte for byte. No live credit from these controls.
- Retained 83 tests, DATA 9, GRADE 8, RUN 11, closure source and usage 4, baseline 2, matrix 17, releases 7, previous Canary controls 11, four SDK wires, 9 new delivery and 14 independent live checks. Isolated dry exchange 4/4. External checks 16/16, matrix self-test and 240-key projection passed.
- One `live-m1-close-02` plan, SHA-256 `b66f918cd1cf349512c2f22eefbd4f96d296f5ff724d78e01e2c8bcdde2e79ec`. Order `2afeb7c5…`, sender `a1aa74c2…`, evaluator `56797190…`. B1–B3 Gemini 3.8 Flash LOW, MEDIUM and HIGH. B4 Gemini 3.5 Flash-Lite MINIMAL. One lead executor and one isolated sender process. No dollar gate, quota transfers or retries. Historical reservations remain spent. Technical failures can preserve a displayed A result but never earn direct credit.

### Interruption and disposition

At terminal 125 the B3 proposal clock expired. The 29,010 ms investigation recorded a fallback within the 30 s limit. No transport receipt established whether the request arrived. The parent timer in `MockSender.exchange` can end a wait before the child sends back an exception. The navigation layer then returns only a timeout status. `Journal.advance` expected a full receipt and raised `KeyError` on `live_sends` after the trial was synced. This is a runner defect. The network cause and possible charge remain unknown. I reproduced the missing counter and the blocked restart on an offline copy. Frozen sender bytes are retained for audit. Before a future study, handle a missing receipt explicitly as uncertain delivery at both advance and recovery, test that path with a stalled child and keep the global stop.

The original `sender.MockSender.submit` and `budget.Reservations` hold all arms on a lost sender receipt. The retained `budget_checks.dispatch_checks` tests this behavior. I kept that rule, the unmatched reservation and every result. No new sender, substitution, retry or replacement run. Each B arm retains 23 unstarted assignments. The independent evaluator verified the 125-terminal prefix `eb46d072…` before I completed only the 23 remaining A keys in order. The offline helper in `3159f2b` uses a lock, original plan and exact interrupted file digests. It cannot open a sender or run again on the completed suffix. Four altered copies were rejected. Reservations `48310ff0…` and receipts `10aa9a03…` are byte-identical to the stop. Final terminals `527c9eb0…` and the independent local aggregate `review.json` (`3b536817…`) reconcile 296 of 480 planned reads. The missing 92 investigations account for 184 reads. An additional unscored offline replay matched the 16 preflight views, choices, ordered reads and normalized cores after the helper landed.

On the 99 verifiable model results, strict validation rejected the envelopes. The C.2 signature-only projection passed all 99. B1 and B2 each succeeded on 25/25 comparable trials versus 7/25 for A. B3 succeeded on 24/24 versus 7/24. B4 succeeded on 17/25 versus 7/25 but made eight incorrect displays on controls. This interrupted prefix is a descriptive comparison. Missing and unverified keys still earn zero in the planned denominators. Known token components cost an estimated USD 0.14206415 at study rates. Missing thought counts and unresolved delivery preclude total and incremental cost claims.

## Reproduction and closure

Use the handoff checkout for the A suffix helper. Start in the tested checkout with the installed wheel, a fresh CPython 3.12 environment, the original locked wheelhouse in `artifacts/m1/wheels`, uv, and the unchanged unpacked kits. `KIT` is CLOSE-02 and `OLD` is CLOSE-01. Set `opt` to the isolated M1.3 interpreter. Preserve the original receipts. Use fresh offline run names if reproducing offline elsewhere.

```sh
py=.venv/bin/python
p=test.rp_analyzer_quality.evals
m=$p.experiments.m14
study="$(git rev-parse --path-format=absolute --git-common-dir)/rp-analyzer/m14-public"
rev=2c129b34295e70000dc13e49190ef94df6a2825c
clean() { env -i PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin "$@"; }
off() { clean TMPDIR=/private/tmp /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' "$@"; }
clean "$py" -B -m "$p.offline" build
off "$py" -B -m "$p.m1" prepare
off "$py" -B -m "$p.checks"
off "$py" -I -B "$KIT/m1_p1_public_source_probe.py" --compare-v1
off "$py" -B -S -m "$p.datasets.dev.closure.sources"
off "$py" -B -m "$p.datasets.dev.closure.checks"
clean "$py" -B -m "$p.m1" evaluate --split dev
# Set PUBLIC_RUN to the run ID emitted by the preceding command.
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
off "$py" -B -m unittest "$m.live_controls" "$m.live_checks"
clean "$py" -B -m "$m.live_controls"
off "$py" -I -B "$OLD/checks/m14_matrix_check.py" --self-test
```

The public checks ran with scratch outside Git. For a fresh public study root only, `clean "$py" -B -m "$m" prepare` writes the fixed synthetic inputs. For each offline ledger the evaluator alone ran `off "$py" -B -m "$m.score" --mode "$mode" --candidate "$rev" --input "$study/inputs.json" --key "$REFS" --ledger "$study/$run/trials.jsonl"` with `--export "$study/$run/export.jsonl"` for mock only. The following is an execution record. Existing run directories are exclusive.

```sh
clean "$py" -B -m "$m" evaluate --mode baseline --run base-m1-close-02
clean "$py" -B -m "$m" evaluate --mode mock --run mock-m1-close-02
off "$py" -I -B "$OLD/checks/m14_second_line_checks.py" --root "$study" --run mock-m1-close-02 --candidate "$rev"
off "$py" -I -B "$OLD/checks/m14_matrix_check.py" --mock-export "$study/mock-m1-close-02/export.jsonl"
clean "$py" -B -m "$m.live" prepare
pin=b66f918cd1cf349512c2f22eefbd4f96d296f5ff724d78e01e2c8bcdde2e79ec
clean "$py" -B -m "$m.live" execute --manifest "$pin"
# One interrupted prefix only. This offline step is now consumed.
clean "$py" -B -m labs.m1_closure.finish_baseline
```

The protected custodian alone used `m1 evaluate --split protected --protocol P.2` with the private plan, inputs, references, canary and output. Keep the consumed markers. Read-only independent B verification uses `off "$py" -B -S -m "$m.live_score" --candidate "$rev" --manifest "$pin" --folder "$study/live-m1-close-02" --input "$study/inputs.json" --key "$REFS"` in the evaluator context. No replay of protected assignments or paid calls.

Leave the experiment off. Standard CLI still refuses live mode. The new entry requires both exact-plan decisions. Withdraw the local release to close the gate without erasing reservations. The OS permits sender TLS on 443 and local DNS. Endpoint pinning lives in code. No hostname firewall, hardware identity or provider billing audit is claimed. To roll back locally, use the preserved baseline checkout. Do not reset user work, clear historical records or start another run. No RP/BFF, deployment, release, push, merge or M2.
