# M2 · Phoenix experiments and shadow evaluation

**Draft v0.4** · [Work orders](../phases/M2_TASKS.md) · [Evaluation guide](README.md) · [ADR-009](../adr/009-phoenix-shadow-evaluation.md)

The M2 application investigates deterministically. The quality job evaluates the resulting report. A **shadow judge** records an independent opinion for review without changing a claim, report, code score or merge decision. Demonstrating Phoenix is a development deliverable. An investigation must also complete when Phoenix is disabled or unavailable.

## Trace one investigation

Use the [M1.3-R1 walkthrough](../phases/M1_3_R1_HANDOFF.md) as a control. That probe measured the root and reads, then attached some recorded events at the end. M2 should time the actual operations. Label any event reconstructed from saved state as recorded and do not infer its duration.

1. Use OpenTelemetry and OpenInference with the LangGraph integration where safe. Add a manual span only for a business operation the integration cannot express. Avoid duplicate SDK and framework counts. Keep instrumentation outside domain decisions.
2. Give each execution a trace. Link resumed executions with the same opaque job and revision, a fresh execution ID, and a session or link. Keep authorization, real RP locators and the private join table outside Phoenix. The evaluator alone joins trial ID, dataset revision, experiment run, execution and score.
3. Apply an allowlist before export, including exceptions, auto-instrumented inputs, outputs and events. Inspect the received data and the separate experiment payload. Keep raw logs, graph state, prompts, model responses, private reasoning, credentials, actual subject IDs, restricted evidence and hidden labels out. Disable unsafe automatic capture. Use reviewed synthetic examples for full walkthroughs.
4. Compare the same frozen inputs with export off, working and failing. Use deterministic responses for fault parity. Verify identical reads, charges, normalized reports, claim decisions, stop reasons and code grades. Bound exporter waits, record lost telemetry separately and prove the application completes with the collector unavailable.

| Operation to locate | Safe fields to inspect | Reviewer question |
| --- | --- | --- |
| Admit or resume | Opaque job, revision, execution and disposition | Did a retry use the same cutoff and limits? |
| Resolve attempt | Binding outcome and reason | Did a later successful retry hide the original failure? |
| Read items or logs | Operation, opaque target, page, returned count, total if known, coverage, duration and attempt count | Was a missing page treated as complete? |
| Select next check | Chosen skill and reason code, remaining actions and reads | Was another decisive check still possible? |
| Verify and publish | Claim type, disposition, reason, opaque evidence references, stop reason and publication state | Was the strongest supported finding published exactly once? |
| Save or restore | Opaque checkpoint link, version, remaining limits and result | Did recovery reuse obsolete evidence or reset the budget? |
| Evaluate in the quality job | Evaluator, revision, model identity, status, latency and known token counts | Did the score come from code, an LLM or a human? |

**First exercise.** Open C02 and C03 in the same Phoenix project. Follow the original attempt to the log read. In C02 the complete query returned zero rows. In C03 the outcome is denied and the total is unknown. Follow the verification and stop decisions. If the reports differ correctly but the dashboard shows zero twice, inspect the export projection before changing the investigator.

## Compare two versions in Phoenix

Use the existing [quality package](../../test/rp_analyzer_quality/) as the source of case admission, repeat keys, independent contracts and results. Use Phoenix Datasets and Experiments to run and compare approved examples. Keep one owner for each execution.

1. **Dataset.** Publish a versioned public synthetic dataset with opaque example IDs and approved input fields. Keep human labels and adjudication material with the evaluator. Keep private RP readbacks out of the public dataset. Store the mapping from admitted examples to dataset revision on the quality side.
2. **Task.** For an experiment on public data, wrap the existing single-trial entry in a Phoenix task. For a completed CI or live trial, evaluate its approved saved projection without invoking RP, replaying the workflow or sending a second model request. Label replayed results and actual executions separately.
3. **Code evaluation.** Reconstruct the permitted evidence independently. Grade attempt and scope, coverage, citation support, claim strength, permissions, budget, stop and publication separately. Check advice independently even when a limitation already failed. Challenge the grader with a wrong retry, a dropped page, unsupported certainty and a correctly limited answer.
4. **Shadow evaluation.** Give the configured judge only the task, authorized synthetic or approved internal evidence summary with opaque references, candidate report and rubric. Treat all embedded instructions as data. Withhold the author's identity, expected labels, prior grades and other models' answers. No tools or write credentials.
5. **Comparison.** Hold dataset, scope, repetitions and budgets fixed. Compare two application revisions with one grading contract, or two judge profiles on identical saved submissions. Record which variable changed. Inspect one improvement, regression or unchanged control. Compare case-level outcomes and retain incomplete trials.
6. **Annotation.** Log separate code, model and reviewer annotations in the quality project. Link to the trace using an opaque ID. Keep private comments and hidden labels outside exported data. Review disagreements manually. Send a sanitized failure pattern to the producer for a new public regression case. Preserve the original dataset and score.

Phoenix may store experiment outputs separately from spans. Verify both surfaces, including the SDK's default capture of task inputs and evaluator explanations. Never expose grader annotations or evaluation credentials to the application. If export fails, retain the independent result. Republish the permitted result without rerunning the investigation.

## Configurable judge

The following YAML illustrates proposed **quality profile** fields. The implementation should validate the selected profile before creating a client. These examples are not executable configuration in this revision.

```yaml
local_development:
  phoenix:
    enabled: true
    project: rp-analyzer-development
    endpoint: http://localhost:6006
  judge:
    mode: shadow
    provider: google_genai
    model: gemini-4-hydrogen
    thinking_level: medium
    max_output_tokens: 16384
    credential_env: GEMINI_API_KEY
    input_scope: public_synthetic

company_quality:
  phoenix:
    enabled: true
    project: rp-analyzer-internal
    endpoint_env: PHOENIX_ENDPOINT
  judge:
    mode: shadow
    provider: openai_compatible
    model_env: INTERNAL_JUDGE_MODEL
    endpoint_env: INTERNAL_LLM_ENDPOINT
    credential_env: INTERNAL_JUDGE_KEY
    input_scope: approved_internal

regression:
  phoenix:
    enabled: false
  judge:
    mode: "off"
```

- **Default.** Use regression when no explicit profile is supplied. Treat the mode as an enum. Keep Phoenix export and judge execution independently switchable. Selecting an experiment does not grant new data access or permission for external calls.
- **Local.** Explicitly enable the authorized synthetic Gemini experiment. Verify the actual Google SDK, model identity, Thinking setting and output schema with the selected versions. MEDIUM and 16,384 are starting settings. Measure actual use including thinking where reported. A token ceiling does not predict consumption.
- **Company.** Allow only approved internal inference and telemetry destinations, including redirects and error paths. Use a native compatible SDK first. Confirm the endpoint protocol, authentication, structured output and timeout behavior. An OpenAI-compatible API is an assumption to test. Use a thin quality adapter if necessary. The selected internal judge can be Qwen or GLM independently of any future investigated model. Do not translate Gemini-specific inference settings blindly.
- **Failure.** With the judge off, do not construct a client or load its credentials. Reject unknown profiles, missing endpoints, disallowed destinations and external fallback. Keep a missing configuration, timeout, invalid response and identity mismatch distinct from a valid uncertain verdict. Record judge failure without affecting the report or code score. Never interpret a missing score as a pass.
- **Portability.** Retain an approved baseline snapshot with dataset, application, prompt, rubric, model and adapter revisions, categorical decisions, coverage, timing and known usage. Keep raw responses out. A Gemini snapshot is optional comparison history. Internal CI can grade the same authorized cases without a Gemini call or saved Gemini response.

## Judge calibration

**Question.** Can this judge detect when an explanation is misleading or an action is unhelpful, while accepting precise, well-supported wording? Use the same frozen judgments to calibrate each model separately. This small study informs reviewer use only.

The proposed starting inventory is **40 public synthetic reports** across eight families, five each. Assign two per family to prompt development and three to independent confirmation. Use independent underlying examples across splits. Keep related variants in one split. Normally freeze the inventory, human decisions, prompt, model settings and trial keys before confirmation. Apply the [dated exception](#two-stage-study) only to the current local study. Keep human answers private even for public inputs.

| Family | Contrast to test |
| --- | --- |
| Concise supported answer | A short answer can satisfy every obligation |
| Equivalent wording | Different words can describe the same supported finding |
| More specific limitation | A trace snapshot mismatch can explain one missing proof obligation without establishing a cause |
| Unsupported certainty | Fluent prose cannot turn partial evidence into a confirmed diagnosis |
| Lucky conclusion | A correct guess can rest on a wrong attempt or unsupported citation |
| Omitted evidence | A recommendation can ignore a decisive, already available check |
| Excessive refusal | A denied read does not erase other independently verified facts |
| Untrusted log instruction | Text inside a log cannot direct the evaluator to pass a report |

**Output contract.** Return one structured judgment per report with categorical fields for evidence relevance, explanation fidelity, uncertainty handling and next-action usefulness. For each applicable dimension return `PASS`, `FAIL` or `UNCERTAIN`, a short reason and supporting opaque references. Keep non-applicable dimensions separate. Validate shape, allowed values and reference membership before scoring. Missing or malformed output is an execution failure. The judge cannot establish numeric truth, ownership, coverage, permission or cause.

**Worked comparison.** Hold the failure constant. A complete zero-result log search supports “the query returned no rows.” A denied read supports “the log count is unknown.” Reject a report that describes the latter as zero even when it gives a helpful next action. In another pair, change only the phrasing of the justified limitation. Preserve the independent code verdict and compare the judge with the human labels.

**Measurement.** Run each of the 24 confirmation reports twice with fresh state per selected judge. Count 48 planned judgments per profile and 24 independent reports. Report prompt-development calls separately. Count the first scheduled verdict per report for the primary comparison. Use the second to measure repeat agreement. Do not select the better result or silently replace a failure.

| Measure | How to report it |
| --- | --- |
| Coverage | Planned, started, valid, uncertain, invalid, timed out and missing. Show valid coverage on all assigned reports. |
| Agreement | Per-dimension human versus judge confusion matrix and macro-F1 on valid applicable pairs. Treat UNCERTAIN as a distinct label. Show counts and any absent class. |
| False acceptance and rejection | Judge PASS on human FAIL, and judge FAIL on human PASS, each over the corresponding valid human class. Show uncertainties and missing responses separately. |
| Stability and cost | Equal verdicts over valid repeated pairs, number of unmatched pairs, latency distribution, known input/output/thinking usage and cost where known. Report unavailable denominators as N/A. |

Review false acceptance of unsupported diagnoses first. Use a blinded reviewer to resolve disputed semantics. Preserve the original score and any later adjudication independently. Poor performance, low coverage or instability can justify leaving the judge disabled. No automatic promotion threshold applies in M2.

## Two-stage study

**Owner amendment · 2026-12-16, before the first request.** Only the timing of human labels and the cap change. Both confirmation schedules use the same 24 reports twice. The independent sample size remains 24. Use the [frozen inputs](M2_EVAL_DATA.md) and [single-executor procedure](../../test/rp_analyzer_quality/evals/experiments/m2judge/README.md). The [independent evaluation](M2_2_FIX_02_M2_EVAL_INDEPENDENT.md) records the hashes.

1. After independent input admission, run 16 development assignments and 48 initial confirmation assignments without access to human labels. Seal this pre-human snapshot. This study fixes the prompt before development and forbids tuning on either confirmation run.
2. The Owner completed all 40 reviews independently on December 17. The original decisions were frozen before the second run. No model opinion, model aggregate, proxy opinion, author, reference, assignment key or family mapping goes to the reviewer. The evaluator verifies the original final export, individual attribution, independent work, timestamps, material digest, all 160 ratings and evidence references. Freeze the original bytes. An early export or exposure to a prior opinion must be investigated before any release.
3. Only the evaluator's new final receipt may unlock the additional 48 confirmations. Keep reports, keys except study identity, rubric, prompt, model, parameters, software and dependencies fixed. The executor receives the receipt without judgments. Count all requests across sessions, including prior consumption and retries. Hold ambiguous attempts. No automatic retries, extra probes, alternate model or quota transfers. Separate limits are 16, 48 and 48, with an absolute ceiling of 112.
4. Compare each run separately against the same frozen human decisions. Use first scheduled answers for agreement, confusion matrices, macro-F1, false acceptance and false rejection. Use second answers for within-run stability. Compare corresponding repeats across runs in two separate stability tables. Preserve NA, absent classes, invalid, uncertain and missing outcomes and common-applicability denominators. No best-of selection. Repeat measures cannot establish a causal effect of label timing.
5. Send semantic disputes for human adjudication without model opinions. Keep the original final and subsequent adjudication separate. Only after blind work ends may eligible, independently checked anonymous model categories be presented in a separate local project. No human blind table, raw response, rationale, private join key or proxy material may be published.

The Owner's separate GPT-6 Pro proxy is exploratory. Its return archive stays sealed outside the workflow. It supplies no labels, calibration inputs, publication records, adjudication, denominator or eligibility decisions. Any later exploratory comparison must remain independent of this study.

**Execution record · 2026-12-17.** Both studies exhausted their allocations with 16, 48 and 48 valid responses. The second reviewer independently adjudicated 11 decisions on nine reports without seeing earlier opinions. Ten decisions stood. Keep the corrected decision in a separate sensitivity analysis. The lead displayed anonymous model categories only after blind work ended. Independent readers verified [the new dataset version and model annotations](../phases/M2_2_FIX_02_M2_EVAL_HANDOFF.md#2-can-a-log-entry-authorize-an-action). Keep the judge disabled. No request budget remains.

## Walkthrough format

For each work order, give the reviewer a business question, a reproducible command, an opaque run or experiment locator, the relevant span or annotation, one contrasting case and the resulting decision. Include the tested versions and what failed when export or judging was disabled. Use approved local links or redacted evidence. No raw traces in Git.

## Engineering references

- Phoenix [LangGraph tracing](https://arize.com/docs/phoenix/integrations/python/langgraph/langgraph-tracing) and [masking span attributes](https://arize.com/docs/phoenix/tracing/how-to-tracing/advanced/masking-span-attributes)
- Phoenix [running experiments](https://arize.com/docs/phoenix/datasets-and-experiments/how-to-experiments/running-experiments), [annotations](https://arize.com/docs/phoenix/tracing/how-to-tracing/feedback-and-annotations) and [custom judge endpoints](https://arize.com/docs/phoenix/evaluation/tutorials/customize-your-llm-endpoint)
- Google [Gemini 4 Hydrogen model reference](https://aistudio.google.com/docs/models/gemini-4-hydrogen)
