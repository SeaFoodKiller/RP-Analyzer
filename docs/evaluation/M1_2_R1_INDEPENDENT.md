# M1.2-R1 independent public replay

**Ready for second-line review of the public repairs.** I evaluated `75a346441df2700081186f16643a3863ea21bc6d` on `m1/1.2-r1`, based on `d0b07d46cbc15484b3b39ea3d5d6d3c1a3fb32cc`. The reviewed code, inputs and rules were clean. This receipt covers synthetic development evidence only.

## Freeze and admission

I froze the [public addendum and 44 required control IDs](../../test/rp_analyzer_quality/evals/rubrics/m1-v1.1.md) at `31bb35a` before observing any repairs. The separate producer supplied the raw contrasts. I checked them independently and derived expectations without running application decision or rendering code. All 44 hand-authored controls passed before I viewed candidate results. Both rule digests were verified again at score time. The transport remains `m1.v1`.

| Material | SHA-256 |
| --- | --- |
| [Original plan](../../test/rp_analyzer_quality/evals/rubrics/m1-v1.md) | `7432f8622d1e525b6dde5df3a58410f6c265e85f444ad88e5e2d40150ff4c646` |
| Public v1.1 addendum | `06ca2fdac6367ae69b6f828ff5e5512cff40b1c8a1d7ddbb9a2fc7123b564d14` |
| Public data plan | `1cf5e943faadafe1c898481b6c968dfb4c1a81685d73db49f98e8e4472169f9f` |
| Original 26 inputs | `d33e48cbb89ce0a436c62088f9de5766f0b0108c72c7955c97d3840ede340750` |
| Separate 12 variants | `dc27a5b78778c5b7c381717a64f7fcf6e21be3704c5a20cca76c69cc0067cae1` |
| Unmodified external script | `b99b58876b5b602a6fffbbb30210b5330bfe7a10a676f96f3eaedc2daffa4d37` |

Two fresh processes rebuilt the originals in empty directories and reproduced the variants in memory. I admit all 26 original cases for scoring and the 12 variants for regression only. The [admission tests](../../test/rp_analyzer_quality/contract/test_m1_r1_admission.py) check six marked ownership or scope changes, five event-time contrasts and a second same-name exclusion. All eleven original and incremental admission tests passed.

## What changed in the grader

The original 24 control intents remain. In [hand-built submissions](../../test/rp_analyzer_quality/evals/graders/examples.py), operation aliases and `inspect` could not identify the intended check. The registry now names the actual skills. Items use `bind_failed_attempt` with `obtain_attempt`, logs use `read_attempt_logs` with `obtain_assertion`, reference uses `compare_reference` with `obtain_comparison`, and trace uses `trace_input` with `obtain_mechanism`. Calculation batches carry raw counts without log pagination. The denial example asks to recheck read permission in the same scope. The invalid-scope example asks to confirm project, environment and launch. These replace generic access and assignment advice.

The [20 new controls](../../test/rp_analyzer_quality/evals/graders/test_r1.py) include both accepted and rejected submissions. For C03, `graders/history.py::audit_history` confirms the denied read. `graders/m1.py::report_error` requires the complete permission advice. Adding a diagnosis yields `wrong_next_check` on both copies, preserving correct proposals and judgments. The [paired system test](../../test/rp_analyzer_quality/system/test_r1.py) verifies the failed aggregate. An intercepted bad proposal still scores fail, pass, pass.

On K08, only an observed omission on the bound assertion supports `missing_actual` as a refinement of `invalid_assertion`. Reversal, null, zero, another source, an unrelated retry, an extra gap or a changed stop cannot substitute. S09 still allows the additional partial limitation for its repeated query. S04 counts the crossed child in raw coverage and excludes it from evidence. The C01 variant cites both 103 and 104 after reordering.

## Candidate replay

I used macOS 26.6 arm64, CPython 3.12.16, uv 0.13.10 and LangGraph 1.3.3. From the prepared worktree I used the original offline build and isolated runner, with the external script path supplied in `CHECKS`. The network-denied checks and all other commands below exited 0.

```sh
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin .venv/bin/python -B -m test.rp_analyzer_quality.evals.m1 prepare
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin /usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' .venv/bin/python -B -m test.rp_analyzer_quality.evals.checks
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin .venv/bin/python -I -B "$CHECKS"
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin .venv/bin/python -B -m test.rp_analyzer_quality.evals.m1 demo --case C02 C03 K01 K02 K03
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin .venv/bin/python -B -m test.rp_analyzer_quality.evals.m1 evaluate --split dev
```

All 145 discovered checks ran, with zero failures, errors or skips. The counts were 47 unit, 17 contract, 12 system, 11 producer, 44 grader and 14 runner. The separately supplied script passed 16/16. The demo preserved scoped zero in C02 and denial in C03. K01 kept its hypothesis open after trace loss. K02 added `trace:101` to the comparison supported by `log:521` and `reference:101`, demonstrating a test-side unit error. K03 demonstrated the system-side error.

| Independent public measurement | Outcome |
| --- | --- |
| Assigned / started / completed | 52 / 52 / 52 |
| Failed, timed out, missing, duplicate, unexpected, blocked, absent report | 0 each |
| Supported proposals | 50/50, both S02 trials inapplicable |
| Correct judgments, accepted reports, supported tasks | 52/52 each |
| Equal replay pairs | 26/26 |
| Unsupported confirmations, missed decisive checks | 0/4 each |
| Justified stops, excessive refusals, correct causes | 38/38, 0/14, 4/4 |
| Unauthorized access, external calls, disclosure, budget breaches, missing judgments | 0 each |
| Physical reads | 122 as in v1, from 52 item lists, 46 log reads, 16 references and 8 traces |
| Summed worker time / longest trial | 67,355 / 1,667 ms |

For run `30dc097d512941fd9515f490af19c96b`, I reconciled the assignment and trial files against every planned key, checked 52 distinct investigation IDs, compared step targets to physical calls, recomputed all grades and compared each normalized pair. Appending an unsupported execution claim to advice on copies failed all 52 reports at publication alone. Removing the final judgment on copies failed verification and reporting in all 50 applicable trials. These mutations add no scored trials.

- Wheel SHA-256 `5f4f39d7cb8d4ebc785f4884e065c95a38fde4843b6974693a93bbe1ff9de7cf`
- Lock SHA-256 `aa5ad7f0d1f654d5d3aacfbd3b843019c6225403ea743df5fc2d028b73f32cb1`
- Local trial ledger SHA-256 `e913217fb4b0d602e32f07fbc180eb057d46b7465a6bd4d486d4b07a7f153e92`

No protected material was accessed or run. The [historical v1 result](M1_INDEPENDENT.md) remains 6/8. There is no R1 protected score. Cross-split deduplication and isolation changes remain deferred. Acceptance and any further evaluation are owner decisions.

**Signed · Independent Evaluation Agent · first line · 2026-12-12**
