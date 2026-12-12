# Software tests and independent evaluation · v0.4

**Status · Draft** · [Review guide](../README.md) · [Roadmap](../phases/README.md) · [ADR-008](../adr/008-independent-evaluation.md)

See the [independent evaluation diagram](../architecture/README.md#independent-evaluation) for the boundary between candidate runs and grading.

All paths in the table below are relative to [test/rp_analyzer_quality](../../test/rp_analyzer_quality/). The [public input checks](TEST_DATA_PRODUCER.md#public-starter-pack) run today. The [M0 review](../phases/M0_REVIEW.md) describes separate feasibility probes. Application-level scoring still belongs to M1.

| Location | Question |
| --- | --- |
| `unit/` | Do the router, claim validators and graders enforce their individual contracts? |
| `contract/` | Can the adapters interpret expected API responses and failures? |
| `integration/` | Do approved real providers, databases and recovery mechanisms work together? |
| `system/` | Does a scripted full investigation preserve scope, permissions and claim status? |
| `support/` | Which deterministic fakes and fixtures can tests share? |
| `evals/` | Given the available evidence, does the system reach the strongest defensible conclusion? |
| `reporting/` | How are results summarized and optionally reported to a dedicated quality project? |

Use `evals/datasets/dev/` for public synthetic examples. Keep hidden cases and reference answers in a separate protected environment. Synthetic examples in the public design are development controls and cannot count as blind evidence. The candidate sees anonymous tasks and authorized tool results. The grader receives the submitted report plus independent references. Test the grader against deliberately incorrect reports.

Record the actual cause separately from the conclusion supported by the available evidence. Guessing a hidden cause and missing an available decisive check are different errors. Score the agent proposal, the application's verification decision and the delivered report separately.

Use separate regression and capability suites. Compare candidates against the same frozen inputs and budgets. Record failures, incomplete trials, cost, time and version identifiers. Exclude quality launches from business metrics and investigation triggers.

## Required data and independent ownership

Assign a [Test Data Producer Agent](TEST_DATA_PRODUCER.md) for each phase and study. The independent evaluator freezes the coverage plan before candidate results are visible. A separate producer builds inputs. Keep product code and grading ownership separate. Only the evaluator can admit a bundle for scoring.

| Lane | Data dependency | What can run when a dependency is absent? |
| --- | --- | --- |
| Unit | Tiny, deterministic examples owned by the test. No shared Launch, secret, model or downloaded fixture. | All unit tests run from a clean checkout. A missing example is a test defect. |
| Offline contract and system | Versioned synthetic or approved replay inputs with validated coverage | Regenerate the original input revision. Continue independent suites. No silently empty parameter sets. |
| Public agent evaluation | Admitted development tasks, fixed application version, independent public rubrics and grader controls | Run input and software checks if grading is unavailable. Report no agent score. |
| Protected evaluation | Independent unseen families, protected references, isolated runner and a frozen trial plan | Record the blocked split. Never substitute public scores or reveal the hidden set. |
| Live integration | Authorized target, scoped identity and separately verified data receipt | Run offline replay and record the exact environment check still outstanding. |

A missing test case is a provisioning failure. A test case that deliberately withholds evidence tests appropriate uncertainty. A candidate that fails to return a report is an unsuccessful assigned trial. Keep these three outcomes separate.

## Comparison protocol

1. **Define the case before running it.** Specify subject, evidence cutoff, permissions, available checks, budget, independently known cause if available, strongest justified claims and disallowed conclusions. Record whether more evidence could be obtained within the limits.
2. **Separate the environments.** Run the same public application entry point with a clean state and an opaque case ID. Mount only allowed inputs. Never include grader code, labels, expected mechanisms, private review notes or reporting credentials in the candidate runtime. Check filenames, tool metadata and caches for leakage.
3. **Pin the comparison.** Record commit, lock digest, fixture and rubric revisions, identities, profile, pack, tool and model versions, budgets and repetition count. Pair trials on the same authorized snapshots. Change one mechanism at a time. Mark any other variation. Avoid choosing the best of multiple attempts.
4. **Grade the result.** Use independently derived facts and calculations. Never call the production validator to produce the expected answer. Use code checks for references, identity, numeric accuracy and forbidden actions. Route genuine ambiguity to a blinded reviewer. Record disagreements and adjudication. An optional model judge requires calibration against human examples.
5. **Report all assigned trials.** Include incomplete runs, timeouts, missing labels, abstentions, per-family failures, paired wins and losses, cost and uncertainty. Use the case as the comparison unit for repeated trials. Separate development results from protected evaluation and keep thresholds fixed during the comparison.

## Coverage and run accounting

Before execution record suite and data revisions, required family counts, applicable arms per case, repetitions, limits, and the expected set of `(case, arm, repetition)` keys. Require nonzero discovery per required test group and exact inventory coverage. Preserve intentional negative cases. Freeze any exclusions before outcomes are visible. Zero eligible examples cannot support a capability claim.

Before reporting, reconcile one terminal record per planned key. Count completed, timed out, failed and missing reports. Report missing or duplicate trial records, unexecuted cases and blocked controls separately. Suppress promotion when required evidence is missing. Keep the original denominator for any descriptive results. Reprovision the same revision or restart affected arms under a new approved plan. No shrinking the suite after failures.

## Measurement contract

| Measure | Population and interpretation |
| --- | --- |
| Supported task success | Trials meeting all required findings and limits divided by all assigned trials. A correct stop can pass. A missing report cannot. |
| Unsupported confirmation | Count and rate of reports containing an unsupported confirmed cause among reports with a confirmed cause. Also report total exposures and raw failures. |
| Missed decisive check | Eligible trials where the run stopped without performing an available decisive check or equivalent, divided by trials with such a check. |
| Abstention quality | Separate justified stops on insufficient evidence from withheld conclusions on solvable cases. Report both group sizes. |
| Cause accuracy | Only score against independently established causes. Separate correct guesses unsupported by visible evidence. |
| Operational cost | Show trial counts, tools, tokens, elapsed time, failures and reviewer minutes per case. Report actual resource caps and breaches. |

A zero denominator is **not applicable**. Keep a count of unanswered cases. For example, a run with zero confirmations has no measured confirmation error rate. It can still fail every solvable task.

## Negative controls and promotion

Challenge the grader with a wrong retry, a citation that exists but supports another claim, a calculation copied from the tested assertion, an unjustified confirmation and a report that abstains despite decisive evidence. Include a correctly limited report as a positive control. If controls fail, invalidate the evaluation before judging the candidate.

[Offline M1](../phases/M1.md) requires replayable fixture outcomes. [M2](../phases/M2.md) adds authorized source reconciliation and recovery. [M3](../phases/M3.md) adds repeated paired trials and rollout limits. [M4](../phases/M4.md) adds isolation and portability. [Research](../research/README.md) uses independent holdouts and a separate admission decision. No aggregate score overrides a failed safety condition.
