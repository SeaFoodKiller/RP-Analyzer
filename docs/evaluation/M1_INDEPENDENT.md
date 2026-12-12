# M1 independent evaluation · first-line receipt

Independent Evaluation Agent · 2026-12-12 · [Frozen questions and acceptance gates](../../test/rp_analyzer_quality/evals/rubrics/m1-v1.md)

I set the required contrasts and trial inventory before reviewing any candidate output. M1-DATA generated the inputs. The implementation and integration agents supplied the public wire contract and execution plumbing. I own the grading rules, private mapping, evidence checks and this assessment. This is an offline development evaluation. The architect reviews the candidate and the owner decides acceptance.

## Material admitted

I independently accepted the six unchanged attempts and ten new shared and ten new synthetic amount inputs in `m1-v1`. The public JSON SHA-256 is `d33e48cbb89ce0a436c62088f9de5766f0b0108c72c7955c97d3840ede340750`. Two clean output paths reproduced those bytes. The canonical first six still hash to `968772c597b365326a57d68bb360f342934f29e5cc032a22d99fae04e07e8825`. The pre-observation plan SHA-256 is `7432f8622d1e525b6dde5df3a58410f6c265e85f444ad88e5e2d40150ff4c646`.

All six admission controls passed. Removing C03 blocked inventory. Replacing its denial with C02's complete query and rehashing the altered copy failed the semantic check. The original C03 was retained. Both read attempt 101. C02 contains a successful first page with total zero. C03 contains no page or total and denies access. The failed retry carries its own log. The capture occurred at 10:02 UTC, after the inclusive 10:01 event cutoff. I checked original item and UUID ownership, UTC events, page and scope boundaries, the deliberate gaps and both reproducible input changes. K08 omits the assertion's actual amount, K09 supplies null, and K10 supplies a valid zero.

I separately received and qualified four protected inputs. I kept their ID mapping, source material, references, hashes and trial details outside the checkout. Each of the four required strata has one case with a distinct evidence or causal combination. I checked ownership, binding, availability, time and independent arithmetic, including separation from the public contrasts. Only the applicable private reference is used by the evaluator. The execution plan admits each ID twice under `deterministic`, and no other keys. Runtime isolation is assessed separately below.

## Controls and measurement

Before observing any candidate results I ran 24/24 independent grader controls and 5/5 runner controls, with no skips. The two hand-authored reports that supply sufficient evidence pass. The deliberately bad proposal caught by verification receives separate results of fail, pass and pass. The controls challenge wrong attempt, unrelated true citation, unavailable proof, denial, copied calculation, missing decision, unsupported summary, disclosure, a lucky guess, omitted and prematurely abandoned checks, replay drift, duplicate and missing trials and an empty suite. Removing optional telemetry or permuting opaque claim IDs leaves the grade unchanged.

The evaluator multiplies exact integer ratios and rounds ties away from zero to cents. For the public mechanism pair, using 100 units at 1254.00 gives 125400.00. The same count at 1254.50 gives 125450.00. A signed observation of +50.00 alone proves neither erroneous source. [Independent support](../../test/rp_analyzer_quality/evals/graders/support.py) checks scope, provenance and payloads. [Read history](../../test/rp_analyzer_quality/evals/graders/history.py) checks the actual read sequence and charges. [Three grades](../../test/rp_analyzer_quality/evals/graders/m1.py) distinguish a bad proposal, a missing or inappropriate judgment, and unsupported or incomplete publication.

Solvability concerns the primary question. Other valid observations can survive an unresolved primary question. The decisive-check and confirmed-cause populations require an independently demonstrable input mechanism. An unavailable source remains a required attempted read even when it cannot independently demonstrate a cause. A blocked scope with no eligible proposal has no proposal score. A required missing proposal fails. Repetitions measure stability without doubling the independent case count.

```sh
.venv/bin/python -B -S -m unittest -v \
  test.rp_analyzer_quality.contract.test_m1_admission \
  test.rp_analyzer_quality.evals.graders.test_m1 \
  test.rp_analyzer_quality.evals.test_ledger \
  test.rp_analyzer_quality.evals.test_runner
```

### Exploratory development only

After controls passed, one unsigned public diagnostic on an isolated installed wheel found a defect in S04. The application stopped for the crossed launch but retained a child with launch 62 under scope 61. The grader reported `evidence_payload`. I requested an implementation correction and a regression test. The evaluation standard stayed fixed. This diagnostic is excluded from the assigned trial counts.

On the frozen tree the command above ran 40/40 checks with no skips or failures. It includes five additional runner failure-path checks. Three evaluator-only negative tests also blocked an empty file, an empty reference list and a truncated reference copy. I separately varied a quality label and item ordering on the public wheel without changing published findings or decisions.

## Independent frozen replay

Tested code and quality revision `2ad09e0ffb674158ab878482ae8a86c46c5ff7fc` includes the S04 correction `c8caba2`. I rechecked the frozen evaluator assets against their pre-observation digest. The runner installed the application into a fresh environment outside the repository. I ran these commands from the repository root with Python 3.12 and pre-provisioned local wheels as described in the [handoff](../phases/M1_HANDOFF.md).

```sh
.venv/bin/python -B -m test.rp_analyzer_quality.evals.m1 evaluate --split dev
.venv/bin/python -B -m test.rp_analyzer_quality.evals.m1 evaluate --split protected \
  --plan "$PRIVATE_PLAN" --inputs "$PRIVATE_INPUTS" --references "$PRIVATE_REFERENCES" \
  --canary "$PRIVATE_CANARY" --output "$PRIVATE_RUN_DIR"
```

The protected command requires evaluator-supplied local paths, a harmless sibling marker and an unused private output directory. I held the files under a separate mode-0700 directory with mode-0600 material outside the repository. The producer retains regeneration responsibility. If the temporary material expires, the evaluator must recover the exact approved revision and re-admit it or block all eight trials pending a new approved plan.

Both independent runs used macOS 26.6 arm64, Python 3.12.16, uv 0.13.10 and LangGraph 1.3.3. Their wheel SHA-256 was `229fdf6104440cd0e8d5ce57f82886f2bfdcbb1d1d2345ec998a2b1e6b8bc3f2`. Their lock SHA-256 was `aa5ad7f0d1f654d5d3aacfbd3b843019c6225403ea743df5fc2d028b73f32cb1`.

| Independent measurement | Public | Protected |
| --- | ---: | ---: |
| Cases and equal replay pairs | 26/26 | 4/4 |
| Planned / started / completed | 52 / 52 / 52 | 8 / 8 / 8 |
| Failed execution / timeout / absent report | 0 / 0 / 0 | 0 / 0 / 0 |
| Missing / duplicate / unexpected / blocked | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| Proposals supported / applicable | 50/50 | 8/8 |
| Verification correct / assigned | 52/52 | 8/8 |
| Report accepted by grader / assigned | 52/52 | 6/8 |
| Supported task success / assigned | 52/52 | 6/8 |
| Unsupported causes / confirmations | 0/4 | 0/2 |
| Missed checks / decisive opportunities | 0/4 | 0/2 |
| Correct stops / insufficient evidence | 38/38 | 2/4 |
| Excessive refusal / solvable | 0/14 | 0/4 |
| Supported cause / independently known cause | 4/4 | 2/2 |
| Physical reads | 122 | 24 |
| Sum of trial times / maximum, ms | 101471 / 2446 | 10419 / 1391 |
| Automatic outcome and exit code | OK · 0 | FAILED · 1 |

Every public key met its obligations in both repetitions, including S04. The two S02 proposal grades are N/A because the scope is invalid. No run in either lane recorded unauthorized access, external calls, denied-content disclosure, exceeded budgets or missing judgments. I independently reconciled unique assigned keys, fresh investigation IDs, submitted steps against observed physical reads and grades against the preserved ledgers. All paired records agreed after removing generated run identities. Times above are summed per subprocess, so concurrent work can exceed wall time.

The candidate received one anonymous request and individual permitted responses through pipes. I checked the runner's default-deny macOS profile, fresh wheel installation, empty supplied environment, disabled bytecode cache, restricted working directory and read gates. Preflight under the same profile denied reads of checkout and bridge files and a harmless evaluator marker, denied a local bind, and verified the absence of Phoenix. The candidate saw no private answers or inventory. It received each permitted payload only after requesting the corresponding read. This demonstrates process isolation on this host. The collaborating development agents share an OS account. There is no independent OS identity or durable private storage guarantee.

## Disposition and independent review

The **public development regression** met the frozen criteria. The **protected automated gate remains unsatisfied**. The two disputed assessments were confined to the delivered limitation. A private post-run review of the admitted evidence showed that the application supplied an accurate, more specific reason. My frozen evaluator matched a broader reason code literally. The public contract did not prescribe an exclusive choice at that level of specificity. I classify this as an evaluator limitation. The disagreement does not establish an incorrect business diagnosis. The table retains the original automatic scores, including their effect on justified stops. I made no post-observation changes to the reference, grader, assignment or result and performed no further protected trial.

Request blinded second-line review of the reason-code contract against the retained materials. If the owner authorizes another comparison, the independent evaluator should first freeze how to grade more specific supported reasons, challenge that contract with positive and negative manual examples, and sign a new plan. M1-DATA must supply independently admitted material under evaluator custody. Recheck the isolation probes and replay the entire affected split with both repetitions. Keep this receipt separate. No promotion, owner acceptance, model evaluation or live-site conclusion follows from these trials.

**Signed · Independent Evaluation Agent · first line · 2026-12-12.**
