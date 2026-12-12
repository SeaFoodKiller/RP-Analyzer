# M1.4 · Paired Model Evaluation

**Design · Draft for owner review** · **Experiment · Proposed** · 2026-12-12

[Design base e74f08c](https://github.com/SeaFoodKiller/RP-Analyzer/commit/e74f08c58247bd4a419b4a53e800756a0cf10d87) · [M1 scope](M1.md#optional-development-experiments) · [Evaluation contract](../evaluation/README.md) · [Role boundaries](../../AGENTS.md)

**Only design work is open. Current authorization is zero external requests.** No implementation, suite generation, scored runs, protected access, Phoenix deployment or live provider calls. All counts and thresholds below are proposals. The owner decides whether to proceed after second-line review.

## Decision and scope

When a failed attempt contains several plausible log messages, can one Gemini proposal help the reviewer open the right entry first? Measure whether the selected entry supplies **new, directly observable information about the failed operation** beyond the existing assertion. The alternative is a cheap deterministic selector. If that suffices, keep it.

A successful [M1.3-R1 probe](M1_3_R1_HANDOFF.md) established one valid structured response. The existing [public baseline](M1_2_R1_HANDOFF.md) already passed 52 of 52 assigned runs on 26 cases. Preserve these as regression controls. They have no headroom on that task-success metric. Use a separate synthetic capability suite. This comparison cannot establish root-cause accuracy, human time saved, internal provider readiness or [M3](M3.md) rollout eligibility.

### One worked decision

A synthetic test expected READY and observed PENDING after requesting an export. The reviewer wants the worker's disposition of **this** request. The eligible records include an HTTP acceptance message, a worker message stating that the export is waiting for an input file, and a cleanup warning. The worker message adds the requested fact. The assertion and HTTP success alone do not explain what the worker recorded.

In its matched control, only the worker message changes. It now describes an earlier export. The right response is to abstain. The current attempt can still have a valid status mismatch. Neither outcome proves a product or test defect. These teaching examples are excluded from scoring.

## Design tasks for the first line

Work in parallel on the same pinned design. Return text specifications only. Identify separate owners. Do not inspect candidate outcomes, provider credentials or protected materials.

| ID and owner | Deliverable for review | Completion test |
| --- | --- | --- |
| D1 · Implementation Agent | Map the common input projection, deterministic selector, optional proposal, validation, failure handling and clock to existing symbols. Specify the exact tie rule and input limits. | Walk the example and its control through both arms. Demonstrate how to disable the experiment with the current application interface intact. |
| D2 · [Test Data Producer Agent](../evaluation/TEST_DATA_PRODUCER.md) | Specify family counts, generation recipe, scope metadata, seed policy, position balancing, cold rebuild, duplicate detection and repair owner. | An independent reviewer can reconstruct each planned input type and distinguish a missing asset from intentional uncertainty. No answer keys. |
| D3 · Independent Evaluation Agent | Specify private reference format, admission tests, trial keys, hard failures, scoring examples and expected aggregate arithmetic. Independently challenge the cheap baseline. | Show how a real but irrelevant citation, a missing trial, a fallback and a correct abstention are scored differently. No use of the candidate validator as an oracle. |
| D4 · Delivery lead | Reconcile D1–D3, document differences and propose one versioned run manifest. | Include model identity policy, wire limits, cost ceiling, role assignments, rollback and unresolved dependencies. Stop for architecture review. |

The implementing agent cannot curate inputs or grade the candidate. The evaluator owns the expected inventory and references. The producer supplies inputs under that contract. A later implementation task must be issued separately.

## Common evidence and one intervention

[The current graph](../../src/rp_analyzer_agent/investigation/__init__.py) rechecks permissions and recomputes findings before publication. [read_logs](../../src/rp_analyzer_agent/investigation/execution.py) retains coverage and structured assertions but skips ordinary unstructured log rows. [check_assertion_claim](../../src/rp_analyzer_agent/investigation/verification.py) validates the structured evidence. Adding text only to the model would confound the comparison.

1. In a future experiment under [quality experiments](../../test/rp_analyzer_quality/evals/experiments/), call the same `investigate` entry point once per arm from a clean state. Use the same request, permissions, evidence revision, cutoff and total limits. Use fresh opaque run IDs. Keep the runner, grader, fixture store and references outside the candidate.
2. In both arms build the same small view from **only the successful log responses actually read**. Bind eligible messages to the verified attempt and permitted step, event time, capture time and snapshot. Recheck access. Preserve contrary entries. No extra query, full-fixture scan or fabricated `assertion`. Fail closed on uncertain binding, denial, partial coverage, stale access or truncation. Keep the core report intact.
3. Provide identical sanitized synthetic text, opaque message handles, order, relevant step metadata and the same question to both selectors. Suppress labels, family IDs, hidden provenance, arbitrary payloads and scorer metadata. Compare canonical view digests and charged business reads per pair. Resolve a difference before claiming a model effect.
4. Keep one optional **review pointer** beside the unchanged report in the experiment result. A common check verifies that a handle resolves uniquely to an allowed message in that view. Recheck permission before any send and before rendering. If access has changed, discard the view and withhold the pointer. Record the checked references and disposition. A valid pointer establishes location and scope only. The independent evaluator decides whether the content answers the question. Only the application verifier can publish a finding.

| Arm | Selection rule |
| --- | --- |
| A · Deterministic | Rank by exact operation or request binding, step and relevant terms. Exclude explicit contradictions. Require a unique sufficiently supported match or abstain. Use explicit request matches first, then operation and step matches, then the number of distinct question terms in the message. Ignore generic status echoes. Require a binding and a discriminating term. Abstain on ties. Review the term list and normalization on separate calibration inputs and freeze before scoring. |
| B · Same workflow plus one proposal | Compute A first. At one fixed point after all business reads, request at most one structured choice from the same view. A valid choice replaces only the pointer. A valid abstention clears it. A transport or validation failure retains A as a visible fallback. Never call from a repeated graph review node. |

The response has one field, `{"log_ref":"r7"}` or `{"log_ref":null}`. Require a single completed candidate with one permitted JSON text payload. Reject duplicate keys, extra fields, mixed actions, foreign handles and incomplete replies. Accept no generated explanation. Disable tools, redirects, retries and model switching. A valid abstention is a deliberate decision. An invalid response is a failed proposal even if fallback helps.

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

Propose 16 cases × 3 fresh repetitions × 2 arms = **96 assigned investigations**, 48 matched comparisons and at most 48 external sends **if separately authorized**. Freeze order and counterbalance A-first and B-first. Pair on case and repetition. The 16 cases are the units for summarizing results. Show all eight scenario/control contrasts together. Repetitions measure instability. No best-of-three selection or statistical generalization.

- Reconcile exactly one terminal record per `(suite, case, arm, repetition)`. Record allocated, started, sent, completed, timed out, failed, blocked and missing. Account for every key including early stops. Keep missing trials in the denominator with zero success and block a positive recommendation on missing or duplicate evidence.
- Grade **proposal**, **pointer verification**, **rendered pointer** and **core report** separately. A supported task requires the unchanged correct core result and either an accepted relevant pointer or the expected abstention. An irrelevant valid handle fails the task. Report unsupported proposals even when caught. Report newly surfaced supported observations, facts lost, and any changed published claims separately.
- For each matched run count B-only success, A-only success, both pass and both fail. Mark wins, ties and losses per case using the difference in success counts across three runs. Report mean paired difference over cases, all raw counts, families, fallbacks, repeat agreement, physical sends, token coverage, latency and incremental cost per additional success. A zero denominator is N/A. A fallback may preserve user success but earns no model win. For example, if A misses three times and B selects the right log twice then times out and falls back to A, report two wins and one joint failure. The case contributes +2/3 to its own success-rate difference and counts as one improved case.
- **Stop or invalidate** on leakage, unauthorized access, budget breach, report drift, unequal evidence, failed grader controls or an invalid inventory. Preserve the evidence. Stop sending on any safety or budget issue. A provider failure stays in the results. Do not retry a failed trial.
- **Proposed bar for a larger study only.** Require valid controls and accounting, no unsafe publications, no case with a lower success count, and at least three answerable cases across two families with direct model wins in at least two of three repetitions each. Require zero false pointers from B on the eight controls across all repetitions. The three-case and two-family minimum asks for repeatable gains across more than one kind of message. This small screen estimates neither deployment safety nor return on investment. If the bar is missed, retain A. If comparison integrity or attribution is unresolved, mark inconclusive.

## Readiness and cost

| Gate | Evidence required before moving on |
| --- | --- |
| Design review | Owner agrees on the business question, arm difference, thresholds, allowed data and next scope. All D1–D4 gaps have a disposition. |
| Offline execution | Explicit implementation brief. Record M1.2 disposition and re-pin the accepted comparison base, including any relevant evidence-consistency fixes. Repeat admission, base regressions, grader mutations and simulated provider controls before scoring. On a predeclared offline A-only check, stop for lack of headroom if A is perfect. Keep this check outside the 96 keys, freeze the suite before it and never replace solved cases. Preserve the historical protected result separately. |
| Live execution | Separate owner approval of one manifest, exact model, identity mapping, total currency and token ceilings, clock policy, request count and single sender. Pin candidate SHA, lock, prompt, schema, view, data, grader and order. The M1.3 reservation is exhausted. |
| Close | Provide per-case evidence and all limitations, compare with the cheap selector and record a second-line recommendation for the owner. Keep the experiment disabled. M2 has its own prerequisites. |

For planning, reuse the M1.3-R1 candidate configuration of `gemini-3.8-flash`, `google-genai 3.6.1`, default thinking and 16,384 maximum output tokens. The new pointer schema needs separate validation. Do not reuse the probe's status-pair validator. Use the same per-arm limits of at most 8 actions, 16 business reads and 30 seconds including the proposal. Honor any tighter case limits. Reserve one action for the optional proposal within that limit. No fresh 30-second window. Never start if the remaining allowance cannot cover the call and final checks.

One authorized executor must reserve each physical attempt in a single durable run ledger shared across worktrees. Count timeouts and uncertain delivery against the cap. Fail closed on reservation ambiguity or an unknown remaining spend. Track requested and returned model versions separately. An unapproved or unknown mapping cannot earn a model win. Treat absent, negative or inconsistent usage as unknown, keep valid zeroes and show incomplete cost coverage. Keep raw prompts, replies and logs out of receipts and traces. Phoenix is optional and has no grading role.

Rollback consists of disabling the experiment and continuing the existing offline path. No new framework, live RP/BFF, quality uploads, cross-run memory, production routes or internal-model qualification are in scope.
