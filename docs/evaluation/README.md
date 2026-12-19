# Software tests and independent evaluation · v0.4

**Status · Draft** · [Review guide](../README.md) · [Roadmap](../phases/README.md) · [ADR-008](../adr/008-independent-evaluation.md)

See the [independent evaluation diagram](../architecture/README.md#independent-evaluation) for the boundary between candidate runs and grading.

All paths in the table below are relative to [test/rp_analyzer_quality](../../test/rp_analyzer_quality/). The [public input checks](TEST_DATA_PRODUCER.md#public-starter-pack) run today. The [M0 review](../phases/M0_REVIEW.md) describes separate feasibility probes. M1 establishes application-level scoring. The [M2 protocol](M2_PHOENIX.md) adds native Phoenix experiments, human annotations and a configurable shadow judge.

| Location | Question |
| --- | --- |
| `unit/` | Do the router, claim validators and graders enforce their individual contracts? |
| `contract/` | Can the adapters interpret expected API responses and failures? |
| `integration/` | Do approved real providers, databases and recovery mechanisms work together? |
| `system/` | Does a scripted full investigation preserve scope, permissions and claim status? |
| `support/` | Which deterministic fakes and fixtures can tests share? |
| `evals/` | Given the available evidence, does the system reach the strongest defensible conclusion? |
| `reporting/` | How are results summarized and optionally reported to a dedicated quality project? |

Use `evals/datasets/dev/` for public synthetic examples. Keep hidden cases and reference answers in a separate protected environment. Synthetic examples in the public design are development controls and cannot count as blind evidence. The candidate sees anonymous tasks and authorized tool results. The grader receives the submitted report, the redacted decision history and independent references. Test the grader against deliberately incorrect reports.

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

## Following one trial

For [M1](../phases/M1.md#delivery-sequence), start with the existing [investigation records](../phases/M1.md#minimum-contracts). Use the quality runner to save a local, versioned result per assigned trial. A JSON Lines file in the ignored output directory is sufficient for public development. Keep protected results under evaluator control. No trace server is required to reproduce a grade.

| Owner | What a reviewer can follow |
| --- | --- |
| Quality runner | Map the frozen `(case, arm, repetition)` key to an opaque trial ID, investigation ID, pinned versions and terminal status. Keep the mapping and expected answers outside the candidate. |
| Application | In execution order, record step, chosen action and reason, request ID, typed outcome, coverage, budget charged and evidence references. Link each proposal to the verifier's disposition, reason, checked references and corresponding report finding or omission. Record the stop reason. |
| Independent evaluator | Compare each stage with the permitted evidence and the independent rubric. Locate the first divergence and report separate scores. A wrong proposal caught by the verifier can yield a correct final report. Mark a stage with no applicable proposal as inapplicable. |

Use [C02 and C03](TEST_DATA_PRODUCER.md#public-starter-pack) for the first walkthrough. Verify the original attempt's binding before interpreting either read. The adapter must distinguish complete empty from denied. If both become empty, check normalization. If denial survives but the verifier accepts absence, inspect the evidence rule. If the verifier rejects absence but the report asserts it, inspect report construction. Keep the independent grade separate from all three decisions.

Reconcile missing or conflicting decision records against the trial plan. Preserve the assigned trial, identify the unverified stage and block the affected acceptance claim. Never reconstruct missing decisions from a model explanation or treat a dashboard outage as a candidate failure.

## M2 observability and evaluation

Use [M2-EVAL](../phases/M2_TASKS.md#m2-eval-observe-and-evaluate) to compare admitted submissions in Phoenix. Follow the [protocol](M2_PHOENIX.md) for safe tracing, dataset revisions, environment profiles, calibration and disagreement review. Keep independent code scores, LLM opinions and human decisions separate. A missing trace or judge result cannot change the submission. Demonstrate these capabilities during development even though the business path can run without them.

The [FIX-03 candidate](../phases/M2_2_FIX_03_HANDOFF.md) adds [replay checks and independent controls](M2_2_FIX_03_INDEPENDENT.md). Use a fresh output directory for a regrade. The previous run, grades and measurements stay intact.

The [closeout comparison](../phases/M2_CLOSEOUT_HANDOFF.md#phoenix-walkthrough) and [independent evaluation](M2_CLOSEOUT_INDEPENDENT.md) separate FIX-04 application behavior, historical receipt rescoring and the ten-pair local Phoenix experiment. The two GitLab Runner jobs remain unverified.

The [local joint record](../phases/M2_2_FIX_02_M2_EVAL_HANDOFF.md) separates the version comparison, recovery controls and shadow study. See the [producer inventory](M2_EVAL_DATA.md), [independent accounting](M2_2_FIX_02_M2_EVAL_INDEPENDENT.md) and [Owner sequencing amendment](M2_PHOENIX.md#two-stage-study). Both confirmation runs, blind adjudication and the independent Phoenix readback are complete. See the [log-instruction case](../phases/M2_2_FIX_02_M2_EVAL_HANDOFF.md#2-can-a-log-entry-authorize-an-action) for a disagreement and its neutral control. The judge remains disabled.

## Optional development tracing

In the [M1.3 probe](../phases/M1.md#optional-development-experiments), evaluate local [Phoenix](https://arize.com/phoenix/) with OpenTelemetry and [OpenInference](https://arize-ai.github.io/openinference/python/instrumentation/openinference-instrumentation-google-genai/). Keep the instrumentation and exporter outside the required installation. Use public synthetic cases only. Make trace export and external model calls separate, explicit options.

1. Trace one complete and one denied read. Link graph steps, checks and verification to the investigation ID. Join the independent result by opaque ID on the evaluator side. Prevent the application from reading grader annotations. Keep raw prompts, responses, logs, credentials, restricted rows and labels out of telemetry. Inspect the exported fields before enabling collection.
2. For an authorized Gemini probe, record an application call ID and attempt number, model and prompt revision, elapsed time, status and token counts when available. Correlate retries even if provider IDs are absent. Count each physical call once across framework and SDK spans. Keep missing usage unknown and label cost estimates. Distinguish a real response from simulated timeouts and refusals.
3. Disable export, then simulate collector failure. For the same frozen inputs and scripted responses, require identical normalized decisions, reports and grades. Record lost telemetry separately. Reject an integration that leaks content, changes an outcome or counts calls twice. Disable it and keep the offline runner.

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

[M1](../phases/M1.md) requires offline replay and independent grading. Its optional development experiments cannot qualify a provider for deployment. [M2](../phases/M2.md) adds authorized source reconciliation, recovery and the [Phoenix comparison](M2_PHOENIX.md#compare-two-versions-in-phoenix). [M3](../phases/M3.md) adds site-specific paired trials and rollout limits. [M4](../phases/M4.md) adds isolation and portability. [Research](../research/README.md) uses independent holdouts and a separate admission decision. No aggregate score overrides a failed safety condition.
