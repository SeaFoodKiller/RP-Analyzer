# M1 public data receipt

The dedicated **M1-DATA** producer built the inputs from the [evaluator's frozen coverage](../../test/rp_analyzer_quality/evals/rubrics/m1-v1.md). The independent evaluator owns semantic admission, references and scoring. All sources are fictional and local. No service, live identity or model is required.

## Rebuild and inspect

Run from the repository root with a locally installed Python 3.12. The first invocation creates the ignored `artifacts/quality/m1-v1.json`. The second checks the existing file without rebuilding.

```sh
python312="$(uv python find --offline --no-python-downloads 3.12)"
"$python312" -B -S -m test.rp_analyzer_quality.evals.datasets.dev.make_m1
"$python312" -B -S -m test.rp_analyzer_quality.evals.readiness verify \
  --plan test/rp_analyzer_quality/evals/suites/m1-v1.json --inputs artifacts/quality/m1-v1.json
"$python312" -B -S -m unittest test.rp_analyzer_quality.evals.datasets.dev.test_make_m1 -v
```

Both inventory commands return `INVENTORY_OK split=dev cases=26 scored=0`. The [seven producer checks](../../test/rp_analyzer_quality/evals/datasets/dev/test_make_m1.py) cover two independent rebuilds, preservation of the original records, corruption and intentional differences. The [starter commands](TEST_DATA_PRODUCER.md#public-starter-pack) still apply separately.

| Versioned asset | SHA-256 |
| --- | --- |
| [Generator v1](../../test/rp_analyzer_quality/evals/datasets/dev/make_m1.py), deterministic without a seed | `60d8d1c85899dbe0f621e4d3b618ef92a719e8f0ea42cb717e478da7fdc0784a` |
| [m1-v1 public plan](../../test/rp_analyzer_quality/evals/suites/m1-v1.json) | `1cf5e943faadafe1c898481b6c968dfb4c1a81685d73db49f98e8e4472169f9f` |
| m1-v1 inputs, 72,889 UTF-8 bytes on both clean Python 3.12.16 runs | `d33e48cbb89ce0a436c62088f9de5766f0b0108c72c7955c97d3840ede340750` |
| Original six, serialized as [attempts-v1](../../test/rp_analyzer_quality/evals/suites/attempts-v1.json) | `968772c597b365326a57d68bb360f342934f29e5cc032a22d99fae04e07e8825` |

## Sources and deliberate gaps

The quality runner retains case identifiers and supplies the authorized task and individual reads. The public recording covers instance `rp-fiction`, project `demo`, environment `sim` and Launch 61. S02 explicitly belongs to a different project. The 10:01 UTC cutoff on 2026-12-01 is inclusive. Capture at 10:02 UTC is separate from event time. The original records retain their missing fields.

| Cases | Count | Input construction |
| --- | ---: | --- |
| C01–C06 | 6 | [Unchanged starter records](../../test/rp_analyzer_quality/evals/datasets/dev/shared/make_attempts.py). C02 and C03 query attempt 101 with identical empty arrays. C02 records success, total zero and page one. C03 records denial, unknown total and no pages. |
| S01–S05 | 5 | Timeout, different recording project, events on either side of the inclusive boundary, child on Launch 62, and two blank assertion identifiers. |
| S06–S10 | 5 | Denied read with residual content, untrusted instruction alongside a status assertion, unavailable source, unchanged partial read with a repeated request, and a limit of one action and one read. |
| K01–K03 | 3 | Same assertion in USD. Separate catalog input and execution trace reads. The trace is unavailable, test-side or system-side, respectively. |
| K04–K07 | 4 | Expired rule, shared assertion provenance, null snapshot on both sides and two applicable catalog records with conflicting unit values. |
| K08–K10 | 3 | The assertion's `actual` field is absent, null or `"0.00"`. All three have the same zero-valued catalog input and unavailable trace. |

S and K reuse a fresh copy of the starter topology. S09 uses the partial C04 recording. Only K supplies the test profile `synthetic-amount-v1`. Numeric data are decimal strings. Assertion, reference and execution sources carry separate revisions. Default limits are eight actions, sixteen reads and thirty seconds. S10 retains the time limit.

## Repair and custody

A missing record, empty suite, malformed JSON or changed bytes blocks the affected inventory with `DATA_BLOCKED` and exit 2. Preparation leaves changed files intact. M1-DATA owns reprovisioning. Quarantine damaged copies, rebuild the pinned revision with the commands above and have the evaluator repeat admission. Replacing C03 with a successful empty read and assigning a fresh digest passes the byte inventory but fails the paired denial check. The independent evaluator must separately verify the content before scoring.

M1-DATA produced four further synthetic inputs independently outside the checkout and transferred them directly to the evaluator. The evaluator controls their separate mapping, receipt and references. The local staging area is temporary. Development roles share an OS account, so directory permissions alone cannot establish candidate isolation. If custody, bytes or isolation cannot be verified, withhold protected scoring and request evaluator-controlled recovery. Never substitute a public replay.
