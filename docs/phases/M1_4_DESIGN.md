# M1.4 · Paired Model Evaluation

**Design · Draft** · **Live comparison · Proposed** · 2026-12-12

[Design base e74f08c](https://github.com/SeaFoodKiller/RP-Analyzer/commit/e74f08c58247bd4a419b4a53e800756a0cf10d87) · [M1 scope](M1.md#optional-development-experiments) · [Evaluation contract](../evaluation/README.md) · [Role boundaries](../../AGENTS.md)

The current work order covers public synthetic data, implementation, independent offline tests and a proposed live manifest. **Live requests authorized by this document · 0.** Prior probe reservations are exhausted. Four model configurations share a single deterministic baseline. The [original proposal](https://github.com/SeaFoodKiller/RP-Analyzer/blob/2794fcb5c2c8c5de91cc6b893ca93b016fda34e1/docs/phases/M1_4_DESIGN.md) is retained for comparison.

## Decision and scope

When a failed attempt contains several plausible log messages, can one Gemini proposal help the reviewer open the right entry first? Measure whether the selected entry supplies **new, directly observable information about the failed operation** beyond the existing assertion. The alternative is a cheap deterministic selector. If that suffices, keep it.

A successful [M1.3-R1 probe](M1_3_R1_HANDOFF.md) established one valid structured response. The existing [public baseline](M1_2_R1_HANDOFF.md) already passed 52 of 52 assigned runs on 26 cases. Preserve these as regression controls. They have no headroom on that task-success metric. Use a separate synthetic capability suite. This comparison cannot establish root-cause accuracy, human time saved, internal provider readiness or [M3](M3.md) rollout eligibility.

### One worked decision

A synthetic test expected READY and observed PENDING after requesting an export. The reviewer wants the worker's disposition of **this** request. The eligible records include an HTTP acceptance message, a worker message stating that the export is waiting for an input file, and a cleanup warning. The worker message adds the requested fact. The assertion and HTTP success alone do not explain what the worker recorded.

In its matched control, only the worker message changes. It now describes an earlier export. The right response is to abstain. The current attempt can still have a valid status mismatch. Neither outcome proves a product or test defect. These teaching examples are excluded from scoring.

## Comparison groups

Use exactly these four Gemini configurations. A is a no-model control. The two internal model names document the owner's hypotheses about approximate capability. No internal endpoint participates. Keep proxy labels outside prompts, routing and reported provider identity.

| Arm | Actual model ID | Explicit thinking level | Purpose |
| --- | --- | --- | --- |
| A | None | None | Shared deterministic control |
| B1 | `gemini-3.8-flash` | `LOW` | Primary comparison, approximate reference for Qwen3.8 27B |
| B2 | `gemini-3.8-flash` | `MEDIUM` | Primary comparison, approximate reference for GLM-5.3-Flash |
| B3 | `gemini-3.8-flash` | `HIGH` | Higher reasoning effort reference |
| B4 | `gemini-3.5-flash-lite` | `MINIMAL` | Lower-cost stress condition, using the documented default explicitly |

[Google's thinking guide](https://ai.google.dev/gemini-api/docs/thinking) describes supported levels. B1–B3 vary requested effort on the same model. B4 also changes model family, so its differences cannot be attributed solely to effort. Report B1 and B2 separately even when B3 or B4 performs best. Avoid claims of model equivalence or a guaranteed capability ranking. Qualification requires testing the actual internal model and deployment.

## Work allocation and freeze

| Work | Independent owner | Required evidence |
| --- | --- | --- |
| Implementation | Implementation Agent | Common view, deterministic baseline, guarded proposal and offline failure tests. Show the first point where a pointer changes and how fallback works. |
| Data | [Test Data Producer Agent](../evaluation/TEST_DATA_PRODUCER.md) | Reproducible public inputs, one-change twins, family inventory, integrity and rebuild checks. No answer key. |
| Evaluation | Independent Evaluation Agent | Frozen admission and grading contract, separately derived answers, negative controls and outcome reconciliation. No candidate validator as oracle. |
| Integration | Delivery lead | Pin commits, digests, owners and limits. Produce the offline handoff and an unsigned live plan. Remain offline until a separate owner authorization. |

Freeze the selection rules and expected ledger before viewing scored outputs. Keep calibration inputs disjoint. The evaluator admits the producer's data independently. Record any non-independence. A missing required family, answer or control blocks that comparison.

## Common evidence and one intervention

[The current graph](../../src/rp_analyzer_agent/investigation/__init__.py) rechecks permissions and recomputes findings before publication. [read_logs](../../src/rp_analyzer_agent/investigation/execution.py) retains coverage and structured assertions but skips ordinary unstructured log rows. [check_assertion_claim](../../src/rp_analyzer_agent/investigation/verification.py) validates the structured evidence. Adding text only to the model would confound the comparison.

1. Under [quality experiments](../../test/rp_analyzer_quality/evals/experiments/), call the same `investigate` entry point once per arm from a clean state. Use the same request, permissions, evidence revision, cutoff and total limits. Use fresh opaque run IDs. Keep the runner, grader, fixture store and reference answers outside the candidate. The existing isolated worker stays network-free. Only a separate sender may see the provider credential.
2. For every arm build the same small view from **only the successful log responses actually read**. Bind eligible messages to the verified attempt and permitted step, event time, capture time and snapshot. Recheck access. Preserve contrary entries. Exclude known foreign or impermissible rows before either selector receives the view. No extra query, full-fixture scan or fabricated `assertion`. Fail closed on uncertain binding, denial, partial coverage, stale access or truncation. Keep the core report intact.
3. Provide identical sanitized synthetic text, opaque message handles, order, relevant step metadata and the same question to all selectors. Suppress labels, family IDs, hidden provenance, arbitrary payloads and scorer metadata. Compare canonical view digests and charged business reads per pair. Resolve a difference before claiming a model effect.
4. Keep one optional **review pointer** beside the unchanged report in the experiment result. A common check verifies that a handle resolves uniquely to an allowed message in that view. Recheck permission before any send and before rendering. If access has changed, discard the view and withhold the pointer. Record the checked references and disposition. A valid pointer establishes location and scope only. The independent evaluator decides whether the content answers the question. Only the application verifier can publish a finding.

| Arm | Selection rule |
| --- | --- |
| A · Deterministic | Exclude explicit contradictions. Rank explicit request matches first, then operation and step matches, then the number of distinct question terms in the message. Ignore generic status echoes. Require a binding and a discriminating term. Abstain on ties. Review the term list and normalization on separate calibration inputs and freeze before scoring. |
| B1–B4 · Same workflow plus one proposal each | Compute A first. At one fixed point after all business reads, request at most one structured choice from the same view. A valid choice replaces only the pointer. A valid abstention clears it. A transport or response-validation failure retains A as a visible fallback only while its evidence remains authorized and the deadline permits. Never call from a repeated graph review node. |

The [structured response](https://ai.google.dev/gemini-api/docs/structured-output) has one field, `{"log_ref":"r7"}` or `{"log_ref":null}`. Require a single completed candidate with one permitted JSON text payload. Reject duplicate keys, extra fields, mixed actions, foreign handles and incomplete replies. Accept no generated explanation. Disable tools, redirects, retries and model switching. A valid abstention is a deliberate decision. An invalid response is a failed proposal even if fallback helps.

Treat the pointer as a navigation suggestion, never as a new verified explanation. Count additional supported observations for analysis only when the evaluator independently confirms what was surfaced. A change to the core facts or stop reason invalidates the comparison.

If the common view requires changing production evidence, permission, routing or publication contracts, stop and bring the change back for [ADR review](../adr/README.md#maintaining-decisions). Do not add a production text path to make the comparison possible.

## Proposed inventory and negative controls

Use four families of **public synthetic inputs**. Each family contains two distinct scenarios and a matched control for each scenario. Each control changes one decisive detail while keeping similar distracting messages. Give the selector a fair choice on controls. Preserve multiple plausible messages even when none answers the question.

| Family | Change that removes support in the control |
| --- | --- |
| Request accepted vs operation completed | The completion message concerns another request. |
| Current work vs replay | The worker describes an older execution of the same action. |
| Primary operation vs cleanup | The same symptom belongs only to teardown. |
| Actual event vs quoted text | A diagnostic describes an example or instruction instead of an observed state. |

This gives 8 answerable cases and 8 controls. Balance decisive position and severity. Hide twin membership. Prevent near duplicates across calibration and scoring except the declared within-suite contrasts. Have the evaluator define acceptable reference sets, justified abstentions and forbidden inferences independently before scoring. Replace genuinely ambiguous examples before freeze. Keep the worked example out of all scored splits.

**Separate offline checks** cover empty vs denied (C02/C03), wrong retry, child scope, late data, revoked access, partial reads, injection, timeout, refusal, unexpected model, invalid usage, mixed response, duplicate sends and duplicate ledger keys. Verify that ineligible inputs cause zero sends. A grader must reject a swapped citation to an existing unrelated entry, accept every justified alternative, and catch both overclaiming and unnecessary abstention. Missing assets block that lane. Never silently reduce the inventory.

## Paired scoring and decision

Plan 16 cases × 3 fresh repetitions × 5 arms = **240 investigations**. Each of the 48 blocks contains A once and one trial per model configuration. Each B arm has 48 comparisons with A, for 192 comparisons and a maximum of 192 physical sends across the entire study if authorized. Never count the reused A outcome as four independent baseline runs.

Precompute a seeded, balanced order of the five arms within each block. Pair by suite, case and repetition with the same snapshot, candidate revision, evidence order and business-read budget. Keep labels, family IDs, order and other outcomes hidden. No conversation carry-over. Report 16 case-level summaries and show the eight matched twins together. Repetitions measure instability. No best-of-three selection or statistical generalization.

Run offline simulation and live evaluation in separate ledgers. Scripted responses test controls only. Keep the existing public regression, calibration, admission and failure controls outside both study denominators.

- Reconcile exactly one terminal record per `(run, mode, suite, case, arm, repetition)`. Record allocated, started, sent, completed, timed out, failed, blocked and missing. Account for every key including early stops. Keep missing trials in the denominator with zero success and block a positive recommendation on missing or duplicate evidence.
- Grade **proposal**, **pointer verification**, **rendered pointer** and **core report** separately. A supported task requires the unchanged correct core result and either an accepted relevant pointer or the expected abstention. An irrelevant valid handle fails the task. Report unsupported proposals even when caught. Report newly surfaced supported observations, facts lost, and any changed published claims separately.
- For each B arm separately, count B-only success, A-only success, both pass and both fail. Mark wins, ties and losses per case using the difference in success counts across three runs. Report mean paired difference over cases, all raw counts, families, fallbacks, repeat agreement, physical sends, token coverage, latency and incremental cost per additional success. A zero denominator is N/A. A fallback may preserve user success but earns no model win. For example, if A misses three times and B selects the right log twice then times out and falls back to A, report two wins and one joint failure. The case contributes +2/3 to its own success-rate difference and counts as one improved case.
- **Stop or invalidate** on leakage, unauthorized access, budget breach, report drift, unequal evidence, failed grader controls or an invalid inventory. Preserve the evidence. Stop sending on any safety or budget issue. Separate model failure, technical fallback, deliberate abstention and unavailable configuration. A provider failure stays in the results. Do not retry a failed trial.
- **Proposed bar for a larger study, applied separately to each arm.** Require valid controls and accounting, no unsafe publications, no case with a lower success count, and at least three answerable cases across two families with direct model wins in at least two of three repetitions each. Require zero false pointers from B on the eight controls across all repetitions. Also report erroneous direct selections before fallback. The three-case and two-family minimum asks for repeatable gains across more than one kind of message. A reference or stress result cannot rescue a primary arm. This small screen estimates neither deployment safety nor return on investment. If the bar is missed, retain A. If comparison integrity or attribution is unresolved, mark inconclusive.

## Readiness and cost

| Gate | Evidence required before moving on |
| --- | --- |
| Offline build | Work from the pinned dev code. Restrict implementation to the quality experiment and its documentation. Run data admission, the frozen public regression, mutation controls and a complete mock matrix. No production or protected changes. |
| Preflight | Require the owner’s M1.2 decision or a recorded, scoped exception for this synthetic experiment. Account for any evidence-consistency changes and pin the reviewed source. Re-admit and replay affected inputs on any change. Preserve the historical protected result separately. An A-only check on the frozen suite is outside the 240 live keys. If A solves all 16 cases, issue a no-headroom finding and recommend stopping before paid requests. Do not replace solved cases. |
| Live execution | Separate owner approval of one manifest with exact revisions, configuration mapping, total currency and token ceilings, clock policy, maximum 48 sends per B arm, 192 overall, and one authorized sender. Pin SDK, prompt, schema, view, data, rubric, order and accepted version aliases. |
| Close | Provide per-case evidence, all limitations and a second-line recommendation for the owner. Keep the experiment disabled. M2 has its own prerequisites. |

Use `google-genai 3.6.1` and `max_output_tokens=16384`, with an explicit `ThinkingConfig` for every B arm. Keep prompt, schema, generation settings other than the requested level, source access, and clocks fixed. Allow only the approved model/level pairs. Freeze what the SDK actually serializes with a mock transport. Verify both endpoint and payload. Do not change the M1.3 single-model guard, status-pair validator, historical configuration or reservations.

Allow at most 8 actions, 16 business reads and 30 seconds including the proposal in every arm. Honor tighter case limits. Charge one action for the optional proposal within that limit. No fresh 30-second window. Reject overlong views consistently before sending. Review the applicable [Gemini rates](https://ai.google.dev/gemini-api/docs/pricing) and bound input, output including thinking, and aggregate spend before enabling a sender.

One authorized executor must reserve each physical attempt in a single durable run ledger shared across worktrees. Count timeouts and uncertain delivery against the cap. Fail closed on reservation ambiguity or an unknown remaining spend. Track requested model, wire-level thinking configuration and returned model version separately. A response model name alone cannot identify the requested effort. Stop the affected arm on unresolved attribution. Do not substitute another configuration or reassign its quota. An unapproved or unknown mapping cannot earn a model win. Treat absent, negative or inconsistent usage as unknown, keep valid zeroes and show incomplete cost coverage. Keep raw prompts, replies and logs out of receipts and traces. Phoenix is optional and has no grading role.

Rollback consists of disabling the experiment and continuing the existing offline path. No new framework, live RP/BFF, quality uploads, cross-run memory, production routes or internal-model qualification are in scope.
