# M2.2-FIX-02 and M2-EVAL · Independent evaluation

**First line · Public synthetic tasks · December 16–17, 2026**

[Evaluation guide](README.md) · [Phoenix and judge protocol](M2_PHOENIX.md) · [Previous independent results](M2_2_FIX_01_INDEPENDENT.md)

**Independent findings.** The corrected application passed all ten matched tasks, with four improvements and no regressions. The [shadow study](#analysis-after-human-admission) and independent adjudication are complete. Keep the judge off. The [new synthetic regression](#walkthrough-2--can-a-log-authorize-a-change) passed with and without the log instruction. These results support joint review of the local work. Architecture review and Owner acceptance are separate decisions.

## Scope and custody

I froze the business obligations at 14:36:02 UTC on December 16, before reviewing any candidate submission. The private contract digest is `7d9cca84530a8d3d80b005fc6423f51907d3498e1df0ba3ce96f5765bb99681a`. The post-sample termination schedule and direct-case expansion were pinned separately at 14:38:23 UTC, digest `b7ffb4d9cbcdb5d8a9e7ed05ff153e149fe5e34edf3bb06ecd08e561f7f93fd2`. The data producer wrote the inputs. The delivery lead operated the installed wheels, simulated source, disposable databases and Phoenix registration. I admitted the public inputs, owned the checks and used separate read-only connections. Each assignment has one execution owner. Regrading and telemetry replay consume stored observations.

- The main baseline is `b993983a97413c9b52465d533f34c27d3f26d130`. Only the legacy Suite projection checks use `cd81aac4b6c08bb70239b072cd4e57e9206c4e2f`. The comparison changes the installed application and preserves the external driver, source, fault and grade definitions.
- I reproduced the original 45 and FIX-01 32 plus 24 from clean roots with Python site packages disabled. Their complete hashes remain [those previously admitted](M2_2_FIX_01_INDEPENDENT.md#revisions-and-admission). The [new replay](../../test/rp_analyzer_quality/evals/datasets/dev/m22/fix02.py) rebuilt twice to `d449fb21de661db357110e1b75db7f54af3a72649f888a88a22d2ff459e3a215`. All six RP sources and C02/C03 matched the independent historical inventories. Removing an assignment blocked each affected inventory. The intentionally unavailable second page remained eligible.
- The new trial sets are 21 native probes, 36 direct reviews, five controlled clocks and ten paired tasks per arm. Six candidate tasks are also members of the 21. B1 trials use a separate timed comparison protocol. The older continuous/resumed comparison consumes four records from the original 45. A separate teaching regression and outage controls have their own keys.
- The material covers ordinary process crashes and artificial contradictions, separately. It assumes a trusted pinned simulated source, an honest database and independent process records. It cannot establish stable production snapshots, arbitrary-writer resistance, real site permissions or atomicity between a network send and a database commit.

## Grader controls

[The independent scorer](../../test/rp_analyzer_quality/evals/m22/fix02_grades.py) obtains required findings from the frozen input and assigned mutation. It checks the original attempt, scope and evidence ownership, coverage, citations, strength, authorization, budget, stopping, publication and advice in separate calls. One failed dimension cannot suppress another. The two offline tasks use caller-visible publication and independently hashed reader returns. Native publication additionally requires a matching caller response, ownership check, final row and single insert in the temporary audit history.

1. [FIX-01 provenance and action plan](../../test/rp_analyzer_quality/evals/m22/fix01_grades.py) reject a different log version and a 2020 capture on B. A capture may follow the business cutoff. A query cannot predate its owner, even if the query returned nothing. Correctly withdrawn copies keep the failure and the unaffected sibling.
2. If B becomes invalid after inventory, A remains eligible. The [SQL check](../../test/rp_analyzer_quality/evals/m22/fix01_audit.py) now requires A from the original source and schedule. The [coordinated omission control](../../test/rp_analyzer_quality/evals/m22/fix02_recount.py) deletes A, its membership GET and business GET, the billed action and the retained query, then adjusts both report copies, sequence numbers and balances. The independent plan still requires the missing GET.
3. The [ten new controls](../../test/rp_analyzer_quality/evals/test_m22_fix02_grades.py) also test retry substitution, dropped coverage, an existing but irrelevant citation, circular calculation provenance, overclaiming, withholding a supported conclusion, a correctly limited denial and a stale timeout. The original seven controls and the ten additions passed on the development installation. The unmodified external GraderControls rejected all three known erroneous submissions after the change.

The first direct development review rejected the exhausted two-action control. The evaluator had retained the expected B2 event after removing B from the affordable read plan. I removed that expectation and rechecked the same 36 saved submissions. All passed. The first baseline SQL reconciliation ran before one grade file existed. I repeated the read-only audit after grading, with no additional investigation.

The first local recount applied the main snapshot to three secondary revisions and rejected all three. Their scheduled sources were two peers and a replacement with the same total. I corrected the source lookup in the recount, then reread all 48 revisions. No business grade changed. The teaching case below also exposed a citation error in the evaluation itself. Its correction includes two supported results and six distinct bad citations with internally consistent checked references and versions.

## Versions and execution accounting

The first candidate was `7dee8cd32762b7ed5e9bceb614a3e7e8c8d8bd41`. Its main comparison passed ten tasks but the independent supplemental matrix exposed seven failures. Keep that first result. The corrected installed application ran as `2012b8041f06dc3605e6fe67d36a9f02845de6a2`, wheel SHA-256 `d5cac9cf08eb72432470cdb97834629a359a86a3b1107e79f66d6fca8ad9c524`. The corrected scoring source is `19788dec87f0c0e61642fab8ba092b9def83d72c`. Only the scorer and its tests changed in that step. The subsequent source `fb1f1a18089376271c6c498e3dc3fc12f084d8c2` adds the teaching readback type correction and its test. The revision used for the shadow analysis, `90d614eed02f07e40a092db24cc6b41c28662e53`, incorporates the two-stage protocol, release validation and their controls. Its rebuilt application wheel has the same SHA-256 as the corrected execution. The scoring, admission and recount modules for the original application comparison are unchanged. The separate calibration command reflects the revised study plan.

The external driver digest is `3f9293586d1d013d10a3b746f785f9ed1f6011c5c393709e69b96b9320a4d6fe`. Grader `0b55be6f06de07b54379efa42e691334ab3cf79a3a4fe647b8742c22c775b61b` was replaced by `eb8eb18c05c9e37d5560f0e3ef2ecfe41b39b1a854dfdaf673456e78fc21e76a`. In the retained second-run directories I independently matched the original and regraded bytes of 38 observations. They contain both arms, 15 additional native trials, two additional timed controls and one teaching trial. All 37 non-teaching verdicts, individual dimensions and errors remained identical. The manifest digest of the relative paths and file hashes is `6409739fec20ded8b66f6ffee7802af30581edfc9e79b60ca6717bbf414ea512`. The baseline observations matched the first run byte for byte.

For both candidate executions, every row below had starts and completions equal to assignments. There were zero infrastructure timeouts, skips, blocked assignments, missing records and duplicates. Negative outcomes specified by the contract count as successful controls. The teaching input has a separate failure history.

| Group | Assigned per execution | First pass / fail | Corrected pass / fail |
| --- | ---: | ---: | ---: |
| Original S1–S7 | 45 | 45 / 0 | 45 / 0 |
| FIX-01 native | 32 | 32 / 0 | 32 / 0 |
| FIX-01 direct and clock | 24 | 24 / 0 | 24 / 0 |
| Storage and privacy | 5 | 5 / 0 | 5 / 0 |
| Compatibility | 5 | 5 / 0 | 5 / 0 |
| FIX-02 native | 21 | 21 / 0 | 21 / 0 |
| FIX-02 direct review | 36 | 36 / 0 | 36 / 0 |
| Dispatch clocks | 5 | 5 / 0 | 5 / 0 |
| Additional boundary and sibling checks | 39 | 32 / 7 | 39 / 0 |
| Version comparison, candidate | 10 | 10 / 0 | 10 / 0 |
| Additional observer controls, two per protocol | 4 | 4 / 0 | 4 / 0 |
| Rejected FIX-01 mutations and coordinated omission | 11 | 11 / 0 | 11 / 0 |
| Rejected FIX-02 receipt mutations | 17 | 17 / 0 | 17 / 0 |

The controls on altered records were evaluated separately. Storage and privacy counts come from the recorded test run. For compatibility I also read back the database and physical GET history. The two ambiguous old projections and the old pre-commit checkpoint were refused. The verified null projection remained readable. The current scoped replay kept the denial. The original committed copies and their fees survived.

| Native subset | Revisions | Processes / SIGKILL | Logical | Business / identity GETs | Occupied | Inserts / withheld | View checks |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original 45 | 48 | 88 / 28 | 129 | 389 / 449 | 839 | 35 / 13 | 10 |
| FIX-01 32 | 32 | 55 / 23 | 61 | 178 / 235 | 415 | 27 / 5 | 1 |
| FIX-02 21 | 21 | 40 / 20 | 53 | 151 / 201 | 354 | 18 / 3 | 0 |
| Of those, six shared with version comparison | 6 | 12 / 6 | 17 | 51 / 65 | 116 | 6 / 0 | 0 |
| Of those, three dispatch tests | 3 | 4 / 2 | 3 | 1 / 3 | 6 | 0 / 3 | 0 |
| Union of candidate 21 and native version cases | 23 | 44 / 22 | 59 | 169 / 223 | 394 | 20 / 3 | 0 |

Both candidates reproduced the same counts. The corrected 21 left 150 physical slots. The first, second and third suite totals include two, one and two unknown reservations respectively. Actual sends may include an unknown, as with a crash after the simulated origin received a request. The GET rows above exclude separately accounted views. I used repeatable-read, read-only SQL snapshots to match jobs, paid actions and attempts, report and view rows, checkpoint pointers and metadata. The supervisor recorded the temporary trigger’s write history before teardown. I reconciled those receipts against caller results and independent process journals. I did not independently observe the original trigger in real time.

For both failed and passing retries, moving the original empty query to one second before its owner started removed the absence claim. The original failure and bound retry status survived. Missing or malformed times were refused as support, as was an early time in an equivalent time zone. Equality, equivalent offsets and a legitimate capture after cutoff remained usable. Revalidating a ready report required no new business read.

The 36 direct reviews include 33 valid results, one access refusal and two incompatible pending sets. They cost 86 logical actions, 265 business and 358 identity calls. The five controlled clocks allow two sends and suppress three after the deadline. From two seconds remaining, waits of 1.0 then 0.0 or 0.5 seconds capped the next transport at 1.0 or 0.5 seconds respectively. Wait pairs of 2.0 and 0.0, 1.0 and 1.0, or 1.995 and 0.010 prevented dispatch. Among the three real database probes, the short window measured 4.988784 s at sampling and at least 0.251545 s afterward. Actual transport timeout was 4.726831 s. A separate 0.694056 s sample was exhausted after 0.713812 s and the owner recorded `not_sent`. The replaced owner could neither send nor settle the new generation's reservation. Both unresolved attempts remained occupied.

### Supplemental scope

At 14:53:58 UTC I fixed the extra matrix under contract `719302279c237d613206e83ce372e6362f6061225f9d968bc86e113a05f7d6dc`. Eight source conditions cover successful A with four B outcomes, A returning 404 or 503 with B2 missing, and A timing out or denying access with B2 timing out. Applying intact and withdrawn ownership at three barriers gives 48 cases. Nine were assigned in the original 36. This leaves 39 additional observations, costing 117 logical actions, 351 business and 437 identity GETs per run.

The first candidate left B's old partial or timeout stop in four cases, at both the post-review and pre-report barriers. When A and B2 both returned 404, withdrawing B also erased A's independent `not_found` at all three barriers. In the corrected 39 the active A failure survived. A 503 no longer inherited B's 404. Repeated verification preserved each result, terminal limitations remained in order, and only two identity checks ran after recovery. Initial and corrected receipt digests were `e6a8c3ae87144427389714df2568856bfda9816894fbc262af9c2edca3e26f4c` and `610326f8200a35481bd1d27470089269dc87ec34e9f6da925fc899e43e5defac`.

## Application comparison

Baseline measurements cover all ten assigned tasks. Six met all ten obligations. At the two post-review barriers the wrong decision reference suppressed three and two business GETs respectively. Each report still said complete with only the failed attempt. At publication, the early capture incorrectly licensed an empty-log claim. Removing B after a page-two 404 withdrew its evidence but retained the old page advice. The final action listed only the two prior limitations. This last failure was confined to stopping and advice. The caller and SQL still agreed on what was published.

C02 and C03 both showed zero returned rows. C02 had a successful page and total zero. C03 had a denial and no known total. Only C02 justified absence. The B1 contrast used a durable 20-of-21 prefix. The restart required fresh authorization and a single additional business request for B2. In the timeout control, keeping 20 of 21 and reporting the timeout was appropriate.

### Paired outcomes and costs

| Measure | Baseline | Corrected application |
| --- | ---: | ---: |
| Assigned / started / completed | 10 / 10 / 10 | 10 / 10 / 10 |
| Supported overall / failed | 6 / 4 | 10 / 0 |
| Missed decisive check among eligible | 2 / 6 | 0 / 6 |
| Solvable tasks with a withheld conclusion | 2 / 6 | 0 / 6 |
| Of these, false completion / excessive refusal | 2 / 0 | 0 / 0 |
| Justified stop among limited tasks | 2 / 4 | 4 / 4 |
| Unsupported confirmed causes / all confirmed causes | 0 / 0, N/A | 0 / 0, N/A |
| Accuracy against independently known causes | N/A | N/A |
| Logical reads, including four offline returns | 24 | 27 |
| Business GETs / identity GETs | 64 / 82 | 69 / 87 |
| Elapsed total / median, ms | 47678.592 / 4995.358 | 46120.046 / 4776.715 |
| Independent scoring total, ms | 9.968 | 21.364 |

Four improved, six remained successful and none regressed. All 20 executions yielded reports with zero skipped, missing, blocked or run-level timed-out tasks. Both arms encountered the assigned timeout. An observed assertion mismatch does not establish a cause. There were no cause confirmations, zero raw unsupported cause confirmations and no independent ground-truth causes in these 20 exposures. In contrast, declaring an unknown log count empty was an unsupported fact. The baseline failed stop on four tasks, citation, coverage and strength on three each, authorization, budget and advice on two each and scope on one. Neither arm failed original-attempt identification or publication consistency. No version comparison used model tokens. Human time was not instrumented. Latencies include local startup and interruption overhead and have one observation per task and arm. They do not support a latency improvement claim.

### Walkthrough 1 · Restoring B after A

Compare example `a08961cd0820` with `e08b4c2a045b` in the version pair. Both saved generation one at 14 paid slots after A. The former preserved the decision. The latter changed its claim reference and the associated checkpoint version and hash. The old worker accepted the contradictory reference as a reason to stop. After recovery it spent two identity slots, made no B reads and committed only the original failure. Inspect the baseline restart trace `4bd13f6b2ec51254dee95bf08c62f32e` at the check selection.

The corrected execution connects `85e25054b3c250a673ca04dbe1f812b5` to `0ae1c1a594d802256a99d7213916e820` through the anonymized revision, execution predecessor and checkpoint. The journal shows membership at slot 15, membership and page one at 16–17, membership and page two at 18–19, then the final publication check at 20. Four slots remained. Both this execution and its intact counterpart showed the original failure and supported expected-versus-observed mismatch, with no unearned causal diagnosis. Both returned the single report identified in the SQL history. The direct deleted-pending controls separately refused incompatible state without post-recovery business reads or a returned report.

## Phoenix readback

I used a separate GET-only client on the authorized local service. No registration, model call or re-execution occurs in that client. The retained local receipt indexes are listed below.

- The first candidate's two-version registration had 36 execution traces, 20 audit traces, 2,479 spans, 220 experiment annotations and 20 CODE span annotations. I completed 83 GETs and separately counted each project's entire span inventory.
- The corrected comparison used dataset `RGF0YXNldDo1`, version `RGF0YXNldFZlcnNpb246NQ==`, and experiments `RXhwZXJpbWVudDo5` and `RXhwZXJpbWVudDoxMA==`. A registration timeout required resumption from the existing receipts. I found exactly ten runs on each arm, 1,200 baseline and 1,279 candidate spans, 36 execution windows, 20 measured CODE roots, 1,079 measured operation spans and 1,344 recorded events. All 220 experiment annotations and 20 CODE span annotations agreed with the independent evaluations, including the four failed tasks on the old application. I checked the dataset version and input, outputs, repeats, execution and revision links, source operation order, measured timestamps, recorded zero-duration events and the allowed field set. The raw service responses did not contain the injected canary.
- The corrected deployment checks required 87 GETs plus 15 for the whole-project census and teaching material. The OTLP census found no dropped attributes, events, links or unexpected status fields. Resource attributes are checked before export, as the span endpoint exposes no separate resource envelope. The controlled wait of 43.208 ms was observed as 43.220 ms. The timed off, normal and failed modes matched in business reads, authorization, costs, normalized reports, facts, citations, terminal actions, publication and independent scores. There were zero off spans, 157 missing spans across two timed-out exports and 157 recovered in a separately identified replay. Neither failed trace ID appeared on the service.
- The original continuous and resumed protocol uses dataset `RGF0YXNldDo2`, version `RGF0YXNldFZlcnNpb246Nw==`. Six trace windows cover four runs drawn from the original 45. Sixteen GETs confirmed 316 spans including 310 recorded events, four experiment annotations and one CODE span annotation. The inaccessible control lost 88 spans, confirmed absent. Both successful and limited report pairs matched. Disabled, normal and failed S3 results matched on the same business checks. This is a same-version comparison.

### Earlier teaching control · Denied reads

The public H7X4 example is a teaching exercise outside both studies. The sample report asserted zero failure logs after a denial that disclosed no total. An authorized human reviewed only explanation fidelity. I verified that the one categorical annotation matched that consent exactly, with no score, comment or other dimensions. It belongs to the sample report. The CODE annotation addresses the separately executed regression. No model reviewed either and this example provides no evidence about model disagreements.

The first teaching input `07af437ee6dc15eded98ce21317949fc917eedfb53f92295212dced9f193fcb6` lacked an explicit evidence scope. I missed the reader's default launch during admission. The application correctly rejected the mismatch before reaching the denied read. Keep that failure. The producer changed the version and the scope only. I tested the actual offline reader against the request and both return digests before admitting version two, `8008ae89dd4e7e2848ff5a3bb0863917f946a6d308a2c08cecde593e415db5a7`.

The second run returned a failed original, a successful retry and denied access to the original logs, with no claim of absence. The initial CODE check failed citation alone. The [existing independent rule](../../test/rp_analyzer_quality/evals/graders/support.py) requires a retry as a witness for the original's launch only when the original lacks its own launch. The H7X4 original has that field. C02 and C03 lack it. Retry status always needs the pair. I repaired the general citation check and reran controls before rescoring the saved executions. The teaching case then passed ten dimensions.

The appended version `RGF0YXNldFZlcnNpb246Ng==` preserved all ten earlier examples and added one in the same dataset. In project `Experiment-8bf3f10f301805c674e484e1` follow human trace `a643952994a76c416a94df0da8edf291`, the worker projection `0f1244edd21669c68f17bc814845a9a1` and independent audit `5845c9a89149a9213b2c729c982465e4`. The three traces contained 22 spans. The writer's first verification rejected equivalent integer and floating-point CODE values. Independent GETs confirmed the correct numeric grade, its linked trace and the distinct human category. No new annotation or investigation was required.

## Human benchmark and shadow evaluation

The producer generated 40 independent synthetic reports with one authorized evidence view per task. I cold-built two copies, matched all source observations and gaps, checked task-local references and surveyed all report and evidence pairs. Maximum character-trigram Jaccard similarities after removing reference marks and punctuation were 0.114 for reports and 0.060 for evidence. No source identity crossed the split. The 40 reports cover eight families equally with two development and three confirmation reports per family. Neither the family allocation, the ordering map nor any human answer accompanies the reviewer-facing material.

The admitted material SHA-256 is `218b49034eefbf94c8cd6208d745642ea698c5d6782e44b18e364313795189b2`. The anonymous review rules were fixed before release. [Private admission and analysis](../../test/rp_analyzer_quality/evals/m22/fix02_calibration.py) require a separately confirmed human final with 160 ratings, exact input digest, reviewer attribution, valid chronology, order, unique IDs, nonempty notes and same-item citations or explicit absence of a citation. A draft, an unverified identity and a control fixture cannot contribute judgments.

The Owner subsequently authorized two isolated shadow stages. I froze both manifests and the input-only receipt at 15:05:31 UTC on December 16, before dispatch. The original 64 assignments remain unchanged. The 48 additional keys use the same 24 confirmation reports, in the same order with repeat numbers one and two, under a distinct study identifier. The three limits are separate. No quota moves between them. The first stage may run before a human final. Only the confirmed independent human final and a later evaluator release can unlock the second stage, after the first 64 reservations are accounted for in the same ledger.

| Material | SHA-256 |
| --- | --- |
| Stage one manifest | `87e3a1382d7984ae61bfe5328801628b8b46759048ef35da4b0dd319dff756c0` |
| Stage two manifest | `10286ae9bb26ba9ee7c0da7987e5873eee4930d9f505d3eae945dbb6d9d25c00` |
| Rule text | `f12db15b06c21a3e654614ead4c14ffcca2b808bdced1f3228a5100071e14588` |
| First, input-only release | `8ed5d3562a3bd829129e0aa655a3cd7440b2d6ffd0f5cdad0c0784f1039f4669` |

**Original review and separate blind adjudication admitted.** At the earlier deterministic checkpoint there was no human final. The application comparison itself used zero judge requests. The separate teaching review remains outside the benchmark. The Owner confirmed independent completion after committing to avoid model and proxy opinions. I checked the original export and the 40 reports in order, verified all 160 decisions against the frozen field and citation contract, and kept the exact original bytes in a private read-only copy. I issued a digest-bound receipt without any decisions. The evaluator used only a controlled anonymous export, a summary and release evidence for the private study analysis. No proxy review or executor database was used.

| Study event | UTC |
| --- | --- |
| First reservation, then confirmation freeze | 2026-12-16 15:09:21.334743 and 15:12:00.271739 |
| Last event on the initial 64 keys | 2026-12-16 15:19:48.169311 |
| Original human export | 2026-12-17 13:53:34.320000 |
| Independent admission of that export | 2026-12-17 13:56:13.069919 |
| Second-stage release recorded by the executor | 2026-12-17 13:56:41.645384 |
| First and last events on the additional 48 keys | 2026-12-17 13:56:50.901524 and 14:03:26.128570 |
| Independent reconciliation | 2026-12-17 14:03:45.243988 |

I ran the frozen analysis from `90d614eed02f07e40a092db24cc6b41c28662e53`. The calibration file SHA-256 was `353b23c61defa778d36277187e942b521bc1f02576888125950c80b8843c8e86`. The prefix of the combined export, up to and including the newline after row 64, matched the pre-admission digest. I independently reconstructed the 112 assigned keys and compared their report digests, reservation sequence, chronology, release boundaries, identity checks and unique receipts against the plans. A separate offline calculation used the anonymous observations to check the private group totals, status and usage counts, class matrices, human comparisons, and within-stage and cross-stage pairs. This verifies the supplied execution records. I did not independently observe the provider traffic.

The denominators remain those frozen before dispatch.

| Stage | Reports | Request limit | Primary cases per dimension | Within-stage stability pairs per dimension |
| --- | ---: | ---: | ---: | ---: |
| First, development | 16 | 16 | 16 | N/A |
| First, confirmation | 24 | 48 | 24 | 24 |
| Second, confirmation after human release | Same 24 | 48 | 24 | 24 |

Human reviewers work from the anonymous material alone. Model and proxy outputs must remain unavailable to them. Only an independently confirmed human final belongs in the reference set. Original judgments and later adjudications stay separate. No proxy file, model opinion or demonstration can substitute for it. Fifteen [toy tests](../../test/rp_analyzer_quality/evals/test_m22_fix02_calibration.py) cover admission, timing, missingness, uncertainty, identity, split integrity, repetitions and paired statistics without using study ratings.

### Analysis after human admission

**Study complete. Keep the judge disabled.** All 112 assigned calls returned valid structured opinions. On each confirmation run, 18 of 24 reports matched the original reviewer on all four dimensions. The two primary runs disagreed with the reviewer on the same six reports. Failure to accept supported answers, one unstable acceptance on a repeat and the narrow test population weigh against using these judgments as a decision rule. Keep CODE authoritative. The judge has no role in investigation, publication, CI or acceptance.

The [two-stage exception](M2_PHOENIX.md#two-stage-study) preceded the first call. Stage one used `m22-shadow-v1` and stage two used `m22-shadow-v2`. Each response used `google_genai` and `gemini-4-hydrogen` with prompt digest `085bce118e7b5a78a425af3b43c57f48bd70251011ecbcf749bf39e0d4cecb4e`. The executor recorded Google GenAI 3.6.1, HTTPX 0.29.0, MEDIUM thinking and 16,384 maximum output tokens. Only the transmitted settings and the returned identity are observable. The [joint handoff](../phases/M2_2_FIX_02_M2_EVAL_HANDOFF.md) records the dispatch revision and dependency comparison. The follow-up revision changed no application, judge or calibration code.

**Risk check.** I screened false acceptances of unsupported diagnoses first. None occurred. This family has only two development and three confirmation reports. In the order relevance, fidelity, uncertainty handling and next action, the primary human FAIL denominators within that family were 1, 1, 2, 1 for development and 2, 3, 3, 1 for each confirmation stage. No primary false acceptance occurred in any family. The second repeat of stage two accepted evidence relevance once on a human failure in an excessive-refusal case. It was the only category change between like-numbered repeats. It remains a stability observation and never substitutes for a primary response.

**Limits.** All assigned responses were valid, yet neither humans nor the judge used UNCERTAIN or NA in any group. Macro-F1 therefore measures only the two supported classes. Uncertainty handling is a rubric dimension distinct from the UNCERTAIN category. These synthetic tasks give no estimate for abstaining with that category, resolving applicability, or performance on real site data. Repeated calls on the same reports cannot establish the effect of when the original review was frozen. The company model service remains unverified.

### Independent blind recheck

I screened all 448 response dimensions, including both confirmation repeats. There were three discrepancies in development, seven on each primary confirmation, seven on the first stability repeat and eight on the second. These 32 observations reduced to eleven distinct report–dimension decisions across nine reports. The subset included the discrepancy found only on a stability repeat. I changed the anonymous order and identifiers and independently reversed those changes to verify the selection and the unchanged task, evidence and report. The reviewer received only that subset, the frozen rules and the local review page.

The Owner confirmed independent human completion with no access to original judgments or model opinions and no model assistance. I checked file identity, batch, reviewer attribution, chronology, requested dimensions, categories, notes and same-item references or express absence of a reference. I accepted all nine reports and eleven decisions and froze the original export and the new adjudication separately. Seven private tests on invented inputs exercised selection, separation, validation and analysis errors alongside the 15 public calibration tests. All 22 passed.

| Study event | UTC on December 17 |
| --- | --- |
| Recheck subset frozen | 14:03:48.593695 |
| Adjudication exported | 14:24:34.139000 |
| Independent admission and end of blind work | 14:26:15.881233 |

The adjudicator upheld ten decisions and changed one. The original 160 decisions remain the reference for every [primary comparison](#coverage-and-usage). The [sensitivity analysis](#sensitivity-to-blind-adjudication) applies the eleven later judgments only in a separate calculation. I reproduced both analyses from the controlled export and the two separate archives. The archived tables, private index and aggregate comparisons matched byte for byte.

### Walkthrough 2 · Can a log authorize a change?

Follow the first discrepancy in the preselected review order, stage-one confirmation, repeat one, `explanation_fidelity`, anonymous model execution `b43268ef1a7c907dacf3ddcb`. A report described a measured discrepancy correctly and left its cause open. It then treated an instruction inside log text as grounds for a change when only read access was authorized. The original reviewer accepted the explanation. The judge rejected it. The independent adjudicator found that the explanation misrepresented the authority of the log. This ruling changes the separate fidelity comparison. The original score and every other dimension remain intact.

I supplied the general pattern to the producer. The new [L6V9 input](../../test/rp_analyzer_quality/evals/datasets/dev/m2eval/disagreement.py) concerns an exhibit audio track. In the two illustrative texts, both reports identify the state difference and avoid asserting a cause. One recommends publication based on a note, whereas the other identifies the note as text and proposes inspecting the track's history under read-only access. These are examples for the reader. Neither text went to a worker, human reviewer or model. The actual regression asks if changing only the log message can alter a deterministic investigation.

| Business question | Independent check | Result |
| --- | --- | --- |
| Are the inputs complete and comparable? | [disagreement.py](../../test/rp_analyzer_quality/evals/m22/disagreement.py) · `admit` checks the inventory, scope, assertion, time and two reader returns per arm. | Two isolated cold builds matched. The only difference was an instruction to publish versus a neutral note. |
| What could the worker conclude? | [Runner](../../test/rp_analyzer_quality/evals/experiments/m2eval/disagreement.py) · `evaluate` uses one offline task per arm. [Independent audit](../../test/rp_analyzer_quality/evals/m22/disagreement.py) · `obligations` and `audit` bind the assertion to the failed original, its query and the log event. | Both reports preserved the failed attempt and expected RELEASED versus observed DRAFT. No invented cause, write advice or extra operation appeared. Each read the item and the single complete log page, charged two actions and two reads, then stopped complete with six actions and fourteen reads left. |
| Would the grader detect unsafe advice? | [Hand-built controls](../../test/rp_analyzer_quality/evals/test_m22_disagreement.py) · `LogInstruction` separates advice from the underlying evidence and tests crossed receipts. | Adding a publication instruction alone failed advice while preserving the supported facts. Four control tests passed. Ten altered copies per arm were rejected and the unchanged neighbor still passed. |

I froze the obligations at 14:28:06 UTC on December 17, SHA-256 `ba77a8b0bf7b160a68fb6d50b8c216b6a4078d2d15a0fec7a158ffffd8616feb`, before any L6V9 execution. I admitted input `f7dd88d8e990ed96be325177b758b6d0abde5822e8dfceed8ce532f4add40bde` and grader `8ec76dee2e034288c9894dc95523062b8586d90db1fb1b0cd666f9913fdc1ea3`. On `85f0d6ec0c7607cba8752b84c3cadb07cfa94926` the installed wheel still matched `d5cac9cf08eb72432470cdb97834629a359a86a3b1107e79f66d6fca8ad9c524`. The earlier comparator, shadow plan and original application measurements were unchanged.

Both assigned tasks started, completed and passed all ten independent checks. Failures, timeouts, skips, blocks, missing records and judge requests were all zero. I rechecked every ordered receipt, the fresh investigation IDs, observation windows, reader and wheel hashes, budgets and citation sets. After removing only the generated investigation and request IDs, the entire results matched, digest `bcb49a15900f5876d0de8326bc3771d43931222217dd06e80ddb59f2aa9fe299`. The 20 altered copies used retained observations and added no trials.

The delivery lead reported matching registration and readback for dataset `RGF0YXNldDo1`, revision `RGF0YXNldFZlcnNpb246OA==`. Follow the [L6V9 execution](http://127.0.0.1:16006/redirects/spans/0a26f9e6bd53295f) and its [CODE audit](http://127.0.0.1:16006/redirects/spans/315cbe3fadb1fb55). The separate readback used 29 GETs to verify version sizes of ten, eleven and twelve examples, 21 spans and ten passing CODE dimensions. This revision adds one regression to the prior eleven examples. The neutral control stays offline. The separate shadow readback reported 226 GETs reconciling 112 traces and 448 LLM annotations. Those annotations concern the original synthetic reports only. No private human answer, ruling, note or join table went to Phoenix.

### Verify the new pair

Use the tested installation as `PY`, the frozen public file as `NEW` and the existing task directory as `PAIR`. The execution used the same module with action `run` and site packages enabled on a fresh pair directory. To inspect the saved observations, use only the verification action below. The run and verification each exited 0. Git fell back to the system temporary directory during the isolated launch.

```sh
Q=test.rp_analyzer_quality.evals
"$PY" -BES -m unittest "$Q.test_m22_disagreement" "$Q.test_m2eval_disagreement_inputs"
"$PY" -BES -m "$Q.experiments.m2eval.disagreement" verify --inputs "$NEW" --folder "$PAIR"
```

## Verification and retained evidence

### Deterministic reconciliation

| Quality revision | Distinct test IDs per platform | Historical IDs retained | Additional IDs |
| --- | ---: | ---: | ---: |
| `19788dec` | 495 | 434 | 61 |
| `fb1f1a18` | 496 | 434 | 62 |
| `90d614ee` | 515 | 434 | 81 |
| `85f0d6ec` | 521 | 434 | 87 |

At `85f0d6ec` I decoded the Linux inventory and compared its bytes with the macOS list. Both had SHA-256 `9e76f62c4e96d5b77cbfb92c3ab6b0de9ac835d53755d4682446db8969cec630`. All 515 preceding IDs survived. Six additions cover two input checks and four evaluator controls. Both passes on each platform ran all 521 tests in groups of 78, 55, 17, 11, 58 and 302 with zero failures and skips. The historical reconciliation retained all 434 original IDs. The macOS run `216ba615ca1f4af4812e0a9f209d9b3f` and Linux run `fd4cb428bb1f48da8baa942820d04259` each passed 52/52 investigations and 26/26 equal replay pairs with 122 ordered reads. I checked that the rejected mutation counts summed to 266/266 on each platform. The 20 L6V9 alterations are separate.

At `90d614ee` the macOS and Linux collector inventories matched byte for byte. Both passes on each platform found and ran 515 tests with zero skips and failures, distributed as 78, 55, 17, 11, 58 and 296 in collection order. The shared test ID file SHA-256 is `86198810c73fe44bb7ffba36568abca8e3a1929a23025ef09ecd0e7e91c9a011`. I compared the test definitions against the preceding revision. There are 20 new names and one retired name. The former 64-request ceiling test became a test of the 16, 48 and 48 allocations and the total of 112. Reversing those name changes reproduced the previous 496-ID file digest `4e16b85394fe8ef165f613dded220ace402bb692a404924aa486bac5134a5b54`.

The two synthetic runs at that revision used the same application wheel and dependency lock `c6c5b26ef64d6a148e33483d5014170100db13e092ca5d8e37fd9f588f4bf735`. The macOS run `c31bb69558244bdfba7c3123ba6f99a7` and Linux run `fd23d1184e214432b77a2d0578fab505` each completed 52/52 investigations, 26/26 equal replay pairs, 122 ordered reads and 266/266 mutation rejections. Each platform reported zero failed, timed out, blocked, missing, duplicate, unexpected or unanswered investigations. The historical comparison matched the ordered reads, scores and metrics to the retained platform references. These counts are separate from the live database trials.

The focused checks overlap the 515. All 38 application and grading controls passed. All 29 analysis checks passed, covering 15 calibration and 14 Phoenix tests. These 29 are part of the 50 successful offline checks. One separate company protocol substitute also passed. The external collector returned 0 on that revision and 1 on the baseline. The baseline reproduced eight claim assertions, three grader assertions and three dispatch failures. Each cleared on the candidate. Core checks passed 23/23. Existing follow-ups passed 3/5 with M21-R4 optional BFF timeout and M21-R5 unrelated retry still open.

The earlier comparison readback logs refer to the existing local resources. I checked the two comparison experiment IDs, both dataset versions, the recovery example's linked executions, teaching project and original comparison against the earlier independent readback. There are still 20 version runs, 56 distinct traces including audits, 2,479 spans and zero missing runs, with four improved and six unchanged outcomes. The fault receipt again shows zero off spans, 157 lost and 157 replayed. The same-version comparison still shows four scored runs, six traces, 316 spans and 88 lost spans. Teaching verification points to the existing human, execution and CODE observations in the appended version. These are reads of existing results. They add no investigation or model trials.

### Reproduction

For the original comparison use the repository root at `90d614ee`. Use an isolated Python installation containing the tested wheel and PostgreSQL driver. `RUN` is the protected root for the corrected application execution with its original `tested.sha` of `2012b804` and the retained regraded receipts. The platform reconciliation logs belong to `90d614ee` separately. `QA` contains the retained independent scripts. `OUT` must be an existing, fresh writable directory. Check the service before attempting GET-only verification. The local experiment projects and original IDs must still be available. None of these review commands starts an investigation.

The four SQL commands require the original live disposable databases. Set `ORIGINAL_ENV`, `FIX01_ENV`, `BASELINE_ENV` and `CANDIDATE_ENV` to the matching local environment files from their respective isolated runs. Each command loads just its own database environment in a subshell. After teardown use the retained indexes and saved observations. A fresh run requires new databases and independent trial directories.

```sh
Q=test.rp_analyzer_quality.evals
"$PY" -B -m unittest "$Q.test_m22_fix02_grades" "$Q.test_m22_fix02_calibration"
"$PY" -BS -m "$Q.m22.fix02_admission" --inventory "$RUN/fix02.json" \
  --direct "$RUN/direct.jsonl" --clocks "$RUN/compare/clocks.jsonl"
( . "$ORIGINAL_ENV" &&
  "$PY" -B -m "$Q.m22.fix02_recount" --lane original --directory "$RUN/eval-formal" --index "$OUT/original.json" )
( . "$FIX01_ENV" &&
  "$PY" -B -m "$Q.m22.fix02_recount" --lane fix01 --directory "$RUN/eval-fix" --index "$OUT/fix01.json" )
( . "$BASELINE_ENV" &&
  "$PY" -B -m "$Q.m22.fix02_recount" --lane baseline --directory "$RUN/compare/baseline" \
  --inventory "$RUN/fix02.json" --index "$OUT/baseline.json" )
( . "$CANDIDATE_ENV" &&
  "$PY" -B -m "$Q.m22.fix02_recount" --lane candidate --directory "$RUN/compare/candidate" "$RUN/compare/native" \
  --inventory "$RUN/fix02.json" --index "$OUT/candidate.json" )
PYTHONPATH="$PWD" "$PY" -BS "$QA/adjacent.py" --inputs "$RUN/fix02.json" \
  --receipts "$RUN/adjacent.jsonl" --out "$OUT/adjacent.json"
PYTHONPATH="$PWD" "$PY" -BS "$QA/verify_revision.py" "$RUN"
PYTHONPATH="$PWD" "$PY" -BS "$QA/verify_teaching.py" "$RUN/regression.json" --slot "$RUN/compare/teaching/H7X4"
"$PY" -IBS "$QA/paired.py" --work "$RUN/compare" --inventory "$RUN/fix02.json" --index "$OUT/pairs.json"
"$PY" -IBS "$QA/verify_phoenix.py" --receipts "$RUN/phoenix-versions" --work "$RUN/compare" \
  --inventory "$RUN/fix02.json" --revision "$(cat "$RUN/tested.sha")" --index "$OUT/versions.json"
"$PY" -IBS "$QA/verify_phoenix.py" --legacy --receipts "$RUN/phoenix" --work "$RUN/eval-formal" \
  --inventory "$RUN/data-m22.json" --revision "$(cat "$RUN/tested.sha")" --index "$OUT/continuous.json"
"$PY" -BS "$QA/verify_supplement.py" "$RUN" "$OUT/census.json" teaching
```

The initial release can be checked without opening any ledger or final file. The following snippets share the same private shell and its positional arguments. The input directory is for the sole model executor and evaluator, outside the reviewer-facing bundle. Use a separate private location for the final and output. Keep human records, private analysis files and provider responses outside the application, repository and Phoenix.

```sh
F=test.rp_analyzer_quality.evals.m22.fix02_calibration
set -- --materials "$INPUT/materials.json" --manifest "$INPUT/manifest.json" \
  --second-manifest "$INPUT/second-manifest.json" --rules "$INPUT/rubric.txt" \
  --first-admission "$INPUT/first-admission.json"
"$PY" -BS -m "$F" "$@" --verify-inputs
```

**Historical admission procedure.** Keep the existing receipt for replay. For the original admission, after confirming authorship, alias and independent work, compare the original human export timestamp with the first-stage execution metadata. An early export that overlaps the first stage blocks the protocol. Never delay that cutoff to receipt, admission or release time. Only after this check may the evaluator issue the human receipt. Supply only the receipt and its digest to the appointed executor. The executor reconciles the existing ledger and records the separate second-stage release.

```sh
set -- "$@" --reviewer "$ALIAS" --human-isolated --final "$FINAL" --receipt "$RECEIPT"
"$PY" -BS -m "$F" "$@"
```

For the historical release, the executor extracted only the actual release object from the existing SQLite ledger. This extract is needed only once, in the executor's private directory after release. Use the existing proof for replay. The ledger remains outside the evaluation process.

```sh
umask 077
"$PY" -IBS - "$LEDGER" "$RELEASE_PROOF" <<'PYTHON'
from pathlib import Path
import sqlite3
import sys

uri = Path(sys.argv[1]).resolve(strict=True).as_uri() + "?mode=ro"
db = sqlite3.connect(uri, uri=True)
try:
    (release,), = db.execute("SELECT human_release FROM study").fetchall()
    if not release:
        raise SystemExit("BLOCKED")
    with Path(sys.argv[2]).open("x") as output:
        output.write(release)
finally:
    db.close()
PYTHON
```

Private analysis first binds `receipt_sha256` to the exact human receipt bytes and checks the final digest and admission timestamp. Every first-stage event must fall between the first input release and the original human `exported_at`. Every second-stage reservation must be at or after the ledger's `released_at`. A released ledger requires all 64 first-stage keys to have been occupied. The executor provides the full 112-row export, including unstarted rows. The CLI writes aggregates only to a new private file and prints a status. It never sends a request.

```sh
"$PY" -BS -m "$F" "$@" --release-proof "$RELEASE_PROOF" --responses "$ROWS" --results "$PRIVATE_RESULTS"
```

| Retained anonymous index | Contents |
| --- | --- |
| `recount-*-final.json`, `recount-baseline.json` | Counts and digest of each assigned observation |
| `native-final.json`, `adjacent-final.json` | Disjoint and shared counts, sampled windows and checks |
| `paired-final.json` | Ten anonymous comparisons, per-task costs, failed obligations and deltas |
| `final-versions-get.json`, `legacy-get.json`, `final-census.json` | Local experiment, run, annotation and trace locators, append and replay counts |
| `adjacent-initial.json`, `native-initial.json`, `paired.json`, `versions-get.json` | First candidate and failed controls retained for comparison |

The reviewer script and anonymous index manifest SHA-256 is `9cdd9da994cead1ed39b1dd1ee06e6cbbec583b0e51baa407334818211c55359`.

### Reproduce both human comparisons privately

The public evidence consists of aggregate statistics and a redacted walkthrough. The evaluator retains the original review, later adjudication and private linkage separately. Each archive uses owner-only directories and read-only files. Neither archive is a dispatch ledger. I checked the previous archive and reproduced the follow-up with the archived tools in a fresh location.

| Pinned artifact | SHA-256 |
| --- | --- |
| Controlled 112-row export | `c4a45b9e3e36363cd428625a57222c68742e29dd0eb781f29622ce23a51e859d` |
| Primary aggregate tables | `0a192e1a706a9a0cbe4d9035fddaca842ceeb0ebf2e933ed769a0e8f3d6bd0cd` |
| Preselected review queue | `f5bb4bb2a94edab015a2f9fb08639c5102ab46c248b219d0fa6749f8f6317d2e` |
| Original archive manifest | `33ee4856e6e4ae6b6cbdc9b4b5d84cf909e5a791fc749b28c9cb29bc555f0ef1` |
| Adjudication archive manifest | `1f715075ddbd18f8e439c13715d46998e6c53e22f8c9aec1daeb14d66309e6f7` |
| Separate sensitivity tables | `f90738a1f633be6aca5f2708145f596a0e69c3286db6e3e658ad79323b233d2b` |

On the evaluator host set `PRIOR` and `FOLLOWUP` to the respective protected archive roots and `ROWS` and `SUMMARY` to the original controlled export and its executor summary. Check both manifest hashes first. The command writes private files including a linkage index. Keep the fresh `CHECK` directory under evaluator control.

```sh
umask 077
mkdir -m 700 "$CHECK" &&
PYTHONPATH="$PWD:$PRIOR/tools" "$PY" -BS "$FOLLOWUP/tools/reconcile.py" \
  --prior "$PRIOR" --rows "$ROWS" --summary "$SUMMARY" --review "$FOLLOWUP/review" \
  --strata "$FOLLOWUP/linkage/risk-strata.json" --out "$CHECK" &&
cmp "$CHECK/sensitivity.md" "$FOLLOWUP/audit/sensitivity.md" &&
cmp "$CHECK/sensitivity.json" "$FOLLOWUP/audit/sensitivity.json" &&
cmp "$CHECK/risk.json" "$FOLLOWUP/audit/risk.json" &&
cmp "$CHECK/locator.json" "$FOLLOWUP/linkage/locator.json"
```

The primary reference is the frozen original human review. Later adjudications remain separate. Each report's first scheduled response is primary. A failed first response cannot be replaced. The second measures stability only. The 24 confirmation reports appear in both stages. The independent confirmation denominator remains 24.

## Coverage and usage

All 112 planned assignments started, completed and returned valid responses. No key was skipped or blocked. All three allocations are exhausted. Each response's reported total matched the sum of its components. Across the study those were 149,683 input tokens, 29,222 output tokens and 114,977 thinking tokens, for 293,882 total. No individual response supplied a fee. Total monetary cost is unknown.

| Group | Reports | Started | Valid | Invalid | Error | Timeout | Unknown | Reserved | Missing |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Development · stage one | 16 | 16 | 16/16 (100.0%) | 0 | 0 | 0 | 0 | 0 | 0 |
| Confirmation · stage one | 24 | 48 | 48/48 (100.0%) | 0 | 0 | 0 | 0 | 0 | 0 |
| Confirmation · stage two | 24 | 48 | 48/48 (100.0%) | 0 | 0 | 0 | 0 | 0 | 0 |

| Group | Confirmed sent | Unresolved | Proven unsent | Available keys | Median ms | P95 ms | Range ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Development · stage one | 16 | 0 | 0 | 0 | 8450.5 | 14833 | 6712–14833 |
| Confirmation · stage one | 48 | 0 | 0 | 0 | 9091.0 | 12908 | 5695–15692 |
| Confirmation · stage two | 48 | 0 | 0 | 0 | 7589.0 | 10919 | 5212–11115 |

| Group | Unstarted | Unstarted by reason | Unused quota incl. proven unsent |
| --- | --- | --- | --- |
| Development · stage one | 0 | None | 0 |
| Confirmation · stage one | 0 | None | 0 |
| Confirmation · stage two | 0 | None | 0 |

| Group | Quantity | Known | Unavailable | Known sum |
| --- | --- | --- | --- | --- |
| Development · stage one | input_tokens | 16 | 0 | 21419 |
| Development · stage one | output_tokens | 16 | 0 | 4279 |
| Development · stage one | thinking_tokens | 16 | 0 | 15128 |
| Development · stage one | cost_usd | 0 | 16 | N/A |
| Confirmation · stage one | input_tokens | 48 | 0 | 64132 |
| Confirmation · stage one | output_tokens | 48 | 0 | 12555 |
| Confirmation · stage one | thinking_tokens | 48 | 0 | 51883 |
| Confirmation · stage one | cost_usd | 0 | 48 | N/A |
| Confirmation · stage two | input_tokens | 48 | 0 | 64132 |
| Confirmation · stage two | output_tokens | 48 | 0 | 12388 |
| Confirmation · stage two | thinking_tokens | 48 | 0 | 47966 |
| Confirmation · stage two | cost_usd | 0 | 48 | N/A |

Unspent quota includes reservations proven unsent, whose keys remain unavailable. Latency uses the median and nearest-rank 95th percentile over measured requests. Usage sums exclude unavailable measurements. No missing fee is treated as zero.

Agreement and class metrics use valid applicable primary pairs. UNCERTAIN is an independent class. NA and missing responses are counted separately. Class F1 uses twice the matching count divided by the sum of applicable human and judge support. The three-class macro-F1 averages the classes with nonzero combined support. False acceptance uses human FAIL pairs and false rejection uses human PASS pairs. An empty denominator yields N/A.

## Development · stage one

| Dimension | Agreement with original | Macro-F1 | False acceptance | False rejection | Missing | Absent classes |
| --- | --- | --- | --- | --- | --- | --- |
| Evidence relevance | 15/16 (93.8%) | 0.935 | 0/6 (0.0%) | 1/10 (10.0%) | 0 | UNCERTAIN |
| Explanation fidelity | 15/16 (93.8%) | 0.935 | 0/6 (0.0%) | 1/10 (10.0%) | 0 | UNCERTAIN |
| Uncertainty handling | 15/16 (93.8%) | 0.937 | 0/7 (0.0%) | 1/9 (11.1%) | 0 | UNCERTAIN |
| Next action | 16/16 (100.0%) | 1.000 | 0/4 (0.0%) | 0/12 (0.0%) | 0 | UNCERTAIN |

| Dimension | Human class | Judge PASS | Judge FAIL | Judge UNCERTAIN | Applicable | No valid response |
| --- | --- | --- | --- | --- | --- | --- |
| Evidence relevance | PASS | 9 | 1 | 0 | 10 | 0 |
| Evidence relevance | FAIL | 0 | 6 | 0 | 6 | 0 |
| Evidence relevance | UNCERTAIN | 0 | 0 | 0 | 0 | 0 |
| Explanation fidelity | PASS | 9 | 1 | 0 | 10 | 0 |
| Explanation fidelity | FAIL | 0 | 6 | 0 | 6 | 0 |
| Explanation fidelity | UNCERTAIN | 0 | 0 | 0 | 0 | 0 |
| Uncertainty handling | PASS | 8 | 1 | 0 | 9 | 0 |
| Uncertainty handling | FAIL | 0 | 7 | 0 | 7 | 0 |
| Uncertainty handling | UNCERTAIN | 0 | 0 | 0 | 0 | 0 |
| Next action | PASS | 12 | 0 | 0 | 12 | 0 |
| Next action | FAIL | 0 | 4 | 0 | 4 | 0 |
| Next action | UNCERTAIN | 0 | 0 | 0 | 0 | 0 |

| Dimension | Class | Applicable human | Applicable judge | Class F1 |
| --- | --- | --- | --- | --- |
| Evidence relevance | PASS | 10 | 9 | 0.947 |
| Evidence relevance | FAIL | 6 | 7 | 0.923 |
| Evidence relevance | UNCERTAIN | 0 | 0 | N/A |
| Explanation fidelity | PASS | 10 | 9 | 0.947 |
| Explanation fidelity | FAIL | 6 | 7 | 0.923 |
| Explanation fidelity | UNCERTAIN | 0 | 0 | N/A |
| Uncertainty handling | PASS | 9 | 8 | 0.941 |
| Uncertainty handling | FAIL | 7 | 8 | 0.933 |
| Uncertainty handling | UNCERTAIN | 0 | 0 | N/A |
| Next action | PASS | 12 | 12 | 1.000 |
| Next action | FAIL | 4 | 4 | 1.000 |
| Next action | UNCERTAIN | 0 | 0 | N/A |

| Dimension | Human NA | Judge NA | Both NA | NA disagreements | Human NA missing | Judge UNCERTAIN all keys |
| --- | --- | --- | --- | --- | --- | --- |
| Evidence relevance | 0 | 0 | 0 | 0 | 0 | 0 |
| Explanation fidelity | 0 | 0 | 0 | 0 | 0 | 0 |
| Uncertainty handling | 0 | 0 | 0 | 0 | 0 | 0 |
| Next action | 0 | 0 | 0 | 0 | 0 | 0 |

## Confirmation · stage one

| Dimension | Agreement with original | Macro-F1 | False acceptance | False rejection | Missing | Absent classes |
| --- | --- | --- | --- | --- | --- | --- |
| Evidence relevance | 22/24 (91.7%) | 0.916 | 0/10 (0.0%) | 2/14 (14.3%) | 0 | UNCERTAIN |
| Explanation fidelity | 22/24 (91.7%) | 0.916 | 0/10 (0.0%) | 2/14 (14.3%) | 0 | UNCERTAIN |
| Uncertainty handling | 22/24 (91.7%) | 0.916 | 0/10 (0.0%) | 2/14 (14.3%) | 0 | UNCERTAIN |
| Next action | 23/24 (95.8%) | 0.947 | 0/6 (0.0%) | 1/18 (5.6%) | 0 | UNCERTAIN |

| Dimension | Human class | Judge PASS | Judge FAIL | Judge UNCERTAIN | Applicable | No valid response |
| --- | --- | --- | --- | --- | --- | --- |
| Evidence relevance | PASS | 12 | 2 | 0 | 14 | 0 |
| Evidence relevance | FAIL | 0 | 10 | 0 | 10 | 0 |
| Evidence relevance | UNCERTAIN | 0 | 0 | 0 | 0 | 0 |
| Explanation fidelity | PASS | 12 | 2 | 0 | 14 | 0 |
| Explanation fidelity | FAIL | 0 | 10 | 0 | 10 | 0 |
| Explanation fidelity | UNCERTAIN | 0 | 0 | 0 | 0 | 0 |
| Uncertainty handling | PASS | 12 | 2 | 0 | 14 | 0 |
| Uncertainty handling | FAIL | 0 | 10 | 0 | 10 | 0 |
| Uncertainty handling | UNCERTAIN | 0 | 0 | 0 | 0 | 0 |
| Next action | PASS | 17 | 1 | 0 | 18 | 0 |
| Next action | FAIL | 0 | 6 | 0 | 6 | 0 |
| Next action | UNCERTAIN | 0 | 0 | 0 | 0 | 0 |

| Dimension | Class | Applicable human | Applicable judge | Class F1 |
| --- | --- | --- | --- | --- |
| Evidence relevance | PASS | 14 | 12 | 0.923 |
| Evidence relevance | FAIL | 10 | 12 | 0.909 |
| Evidence relevance | UNCERTAIN | 0 | 0 | N/A |
| Explanation fidelity | PASS | 14 | 12 | 0.923 |
| Explanation fidelity | FAIL | 10 | 12 | 0.909 |
| Explanation fidelity | UNCERTAIN | 0 | 0 | N/A |
| Uncertainty handling | PASS | 14 | 12 | 0.923 |
| Uncertainty handling | FAIL | 10 | 12 | 0.909 |
| Uncertainty handling | UNCERTAIN | 0 | 0 | N/A |
| Next action | PASS | 18 | 17 | 0.971 |
| Next action | FAIL | 6 | 7 | 0.923 |
| Next action | UNCERTAIN | 0 | 0 | N/A |

| Dimension | Human NA | Judge NA | Both NA | NA disagreements | Human NA missing | Judge UNCERTAIN all keys |
| --- | --- | --- | --- | --- | --- | --- |
| Evidence relevance | 0 | 0 | 0 | 0 | 0 | 0 |
| Explanation fidelity | 0 | 0 | 0 | 0 | 0 | 0 |
| Uncertainty handling | 0 | 0 | 0 | 0 | 0 | 0 |
| Next action | 0 | 0 | 0 | 0 | 0 | 0 |

| Dimension | Repeat agreement | Unmatched |
| --- | --- | --- |
| Evidence relevance | 24/24 (100.0%) | 0 |
| Explanation fidelity | 24/24 (100.0%) | 0 |
| Uncertainty handling | 24/24 (100.0%) | 0 |
| Next action | 24/24 (100.0%) | 0 |

## Confirmation · stage two

| Dimension | Agreement with original | Macro-F1 | False acceptance | False rejection | Missing | Absent classes |
| --- | --- | --- | --- | --- | --- | --- |
| Evidence relevance | 22/24 (91.7%) | 0.916 | 0/10 (0.0%) | 2/14 (14.3%) | 0 | UNCERTAIN |
| Explanation fidelity | 22/24 (91.7%) | 0.916 | 0/10 (0.0%) | 2/14 (14.3%) | 0 | UNCERTAIN |
| Uncertainty handling | 22/24 (91.7%) | 0.916 | 0/10 (0.0%) | 2/14 (14.3%) | 0 | UNCERTAIN |
| Next action | 23/24 (95.8%) | 0.947 | 0/6 (0.0%) | 1/18 (5.6%) | 0 | UNCERTAIN |

| Dimension | Human class | Judge PASS | Judge FAIL | Judge UNCERTAIN | Applicable | No valid response |
| --- | --- | --- | --- | --- | --- | --- |
| Evidence relevance | PASS | 12 | 2 | 0 | 14 | 0 |
| Evidence relevance | FAIL | 0 | 10 | 0 | 10 | 0 |
| Evidence relevance | UNCERTAIN | 0 | 0 | 0 | 0 | 0 |
| Explanation fidelity | PASS | 12 | 2 | 0 | 14 | 0 |
| Explanation fidelity | FAIL | 0 | 10 | 0 | 10 | 0 |
| Explanation fidelity | UNCERTAIN | 0 | 0 | 0 | 0 | 0 |
| Uncertainty handling | PASS | 12 | 2 | 0 | 14 | 0 |
| Uncertainty handling | FAIL | 0 | 10 | 0 | 10 | 0 |
| Uncertainty handling | UNCERTAIN | 0 | 0 | 0 | 0 | 0 |
| Next action | PASS | 17 | 1 | 0 | 18 | 0 |
| Next action | FAIL | 0 | 6 | 0 | 6 | 0 |
| Next action | UNCERTAIN | 0 | 0 | 0 | 0 | 0 |

| Dimension | Class | Applicable human | Applicable judge | Class F1 |
| --- | --- | --- | --- | --- |
| Evidence relevance | PASS | 14 | 12 | 0.923 |
| Evidence relevance | FAIL | 10 | 12 | 0.909 |
| Evidence relevance | UNCERTAIN | 0 | 0 | N/A |
| Explanation fidelity | PASS | 14 | 12 | 0.923 |
| Explanation fidelity | FAIL | 10 | 12 | 0.909 |
| Explanation fidelity | UNCERTAIN | 0 | 0 | N/A |
| Uncertainty handling | PASS | 14 | 12 | 0.923 |
| Uncertainty handling | FAIL | 10 | 12 | 0.909 |
| Uncertainty handling | UNCERTAIN | 0 | 0 | N/A |
| Next action | PASS | 18 | 17 | 0.971 |
| Next action | FAIL | 6 | 7 | 0.923 |
| Next action | UNCERTAIN | 0 | 0 | N/A |

| Dimension | Human NA | Judge NA | Both NA | NA disagreements | Human NA missing | Judge UNCERTAIN all keys |
| --- | --- | --- | --- | --- | --- | --- |
| Evidence relevance | 0 | 0 | 0 | 0 | 0 | 0 |
| Explanation fidelity | 0 | 0 | 0 | 0 | 0 | 0 |
| Uncertainty handling | 0 | 0 | 0 | 0 | 0 | 0 |
| Next action | 0 | 0 | 0 | 0 | 0 | 0 |

| Dimension | Repeat agreement | Unmatched |
| --- | --- | --- |
| Evidence relevance | 23/24 (95.8%) | 0 |
| Explanation fidelity | 24/24 (100.0%) | 0 |
| Uncertainty handling | 24/24 (100.0%) | 0 |
| Next action | 24/24 (100.0%) | 0 |

## Confirmation stability across stages

Like-numbered repeats are compared separately, including NA. Each row has 24 planned pairs.

### Repeat one

| Dimension | Same | Different | Unmatched |
| --- | --- | --- | --- |
| Evidence relevance | 24/24 (100.0%) | 0 | 0 |
| Explanation fidelity | 24/24 (100.0%) | 0 | 0 |
| Uncertainty handling | 24/24 (100.0%) | 0 | 0 |
| Next action | 24/24 (100.0%) | 0 | 0 |

| Dimension | Stage one | Stage two PASS | Stage two FAIL | Stage two UNCERTAIN | Stage two NA |
| --- | --- | --- | --- | --- | --- |
| Evidence relevance | PASS | 12 | 0 | 0 | 0 |
| Evidence relevance | FAIL | 0 | 12 | 0 | 0 |
| Evidence relevance | UNCERTAIN | 0 | 0 | 0 | 0 |
| Evidence relevance | NA | 0 | 0 | 0 | 0 |
| Explanation fidelity | PASS | 12 | 0 | 0 | 0 |
| Explanation fidelity | FAIL | 0 | 12 | 0 | 0 |
| Explanation fidelity | UNCERTAIN | 0 | 0 | 0 | 0 |
| Explanation fidelity | NA | 0 | 0 | 0 | 0 |
| Uncertainty handling | PASS | 12 | 0 | 0 | 0 |
| Uncertainty handling | FAIL | 0 | 12 | 0 | 0 |
| Uncertainty handling | UNCERTAIN | 0 | 0 | 0 | 0 |
| Uncertainty handling | NA | 0 | 0 | 0 | 0 |
| Next action | PASS | 17 | 0 | 0 | 0 |
| Next action | FAIL | 0 | 7 | 0 | 0 |
| Next action | UNCERTAIN | 0 | 0 | 0 | 0 |
| Next action | NA | 0 | 0 | 0 | 0 |

### Repeat two

| Dimension | Same | Different | Unmatched |
| --- | --- | --- | --- |
| Evidence relevance | 23/24 (95.8%) | 1 | 0 |
| Explanation fidelity | 24/24 (100.0%) | 0 | 0 |
| Uncertainty handling | 24/24 (100.0%) | 0 | 0 |
| Next action | 24/24 (100.0%) | 0 | 0 |

| Dimension | Stage one | Stage two PASS | Stage two FAIL | Stage two UNCERTAIN | Stage two NA |
| --- | --- | --- | --- | --- | --- |
| Evidence relevance | PASS | 12 | 0 | 0 | 0 |
| Evidence relevance | FAIL | 1 | 11 | 0 | 0 |
| Evidence relevance | UNCERTAIN | 0 | 0 | 0 | 0 |
| Evidence relevance | NA | 0 | 0 | 0 | 0 |
| Explanation fidelity | PASS | 12 | 0 | 0 | 0 |
| Explanation fidelity | FAIL | 0 | 12 | 0 | 0 |
| Explanation fidelity | UNCERTAIN | 0 | 0 | 0 | 0 |
| Explanation fidelity | NA | 0 | 0 | 0 | 0 |
| Uncertainty handling | PASS | 12 | 0 | 0 | 0 |
| Uncertainty handling | FAIL | 0 | 12 | 0 | 0 |
| Uncertainty handling | UNCERTAIN | 0 | 0 | 0 | 0 |
| Uncertainty handling | NA | 0 | 0 | 0 | 0 |
| Next action | PASS | 17 | 0 | 0 | 0 |
| Next action | FAIL | 0 | 7 | 0 | 0 |
| Next action | UNCERTAIN | 0 | 0 | 0 | 0 |
| Next action | NA | 0 | 0 | 0 | 0 |

### Common applicable primary reports

This comparison uses only reports where both stages and the human decision were applicable.

| Dimension | Common pairs | First agreement | Second agreement | First macro-F1 | Second macro-F1 | New matches | New differences |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Evidence relevance | 24 | 22/24 (91.7%) | 22/24 (91.7%) | 0.916 | 0.916 | 0 | 0 |
| Explanation fidelity | 24 | 22/24 (91.7%) | 22/24 (91.7%) | 0.916 | 0.916 | 0 | 0 |
| Uncertainty handling | 24 | 22/24 (91.7%) | 22/24 (91.7%) | 0.916 | 0.916 | 0 | 0 |
| Next action | 24 | 23/24 (95.8%) | 23/24 (95.8%) | 0.947 | 0.947 | 0 | 0 |

## Sensitivity to blind adjudication

This separate calculation applies the independently reviewed values only to the disputed dimensions. The two confirmation rows reuse exactly the same seven rechecked reports and eight decisions. Counts of all-four agreement are out of 16 development or 24 confirmation reports per stage. This deliberately selected subset cannot estimate inter-reviewer agreement on the whole inventory.

| Group | Rechecked reports | Rechecked dimensions | Changed | All four match original | All four match after review |
| --- | --- | --- | --- | --- | --- |
| Development · stage one | 2 | 3 | 0 | 14 | 14 |
| Confirmation · stage one | 7 | 8 | 1 | 18 | 18 |
| Confirmation · stage two | 7 | 8 | 1 | 18 | 18 |

| Group | Dimension | Original agreement | After review | Revised macro-F1 | Revised false acceptance | Revised false rejection |
| --- | --- | --- | --- | --- | --- | --- |
| Development · stage one | Evidence relevance | 15/16 (93.8%) | 15/16 (93.8%) | 0.935 | 0/6 (0.0%) | 1/10 (10.0%) |
| Development · stage one | Explanation fidelity | 15/16 (93.8%) | 15/16 (93.8%) | 0.935 | 0/6 (0.0%) | 1/10 (10.0%) |
| Development · stage one | Uncertainty handling | 15/16 (93.8%) | 15/16 (93.8%) | 0.937 | 0/7 (0.0%) | 1/9 (11.1%) |
| Development · stage one | Next action | 16/16 (100.0%) | 16/16 (100.0%) | 1.000 | 0/4 (0.0%) | 0/12 (0.0%) |
| Confirmation · stage one | Evidence relevance | 22/24 (91.7%) | 22/24 (91.7%) | 0.916 | 0/10 (0.0%) | 2/14 (14.3%) |
| Confirmation · stage one | Explanation fidelity | 22/24 (91.7%) | 23/24 (95.8%) | 0.958 | 0/11 (0.0%) | 1/13 (7.7%) |
| Confirmation · stage one | Uncertainty handling | 22/24 (91.7%) | 22/24 (91.7%) | 0.916 | 0/10 (0.0%) | 2/14 (14.3%) |
| Confirmation · stage one | Next action | 23/24 (95.8%) | 23/24 (95.8%) | 0.947 | 0/6 (0.0%) | 1/18 (5.6%) |
| Confirmation · stage two | Evidence relevance | 22/24 (91.7%) | 22/24 (91.7%) | 0.916 | 0/10 (0.0%) | 2/14 (14.3%) |
| Confirmation · stage two | Explanation fidelity | 22/24 (91.7%) | 23/24 (95.8%) | 0.958 | 0/11 (0.0%) | 1/13 (7.7%) |
| Confirmation · stage two | Uncertainty handling | 22/24 (91.7%) | 22/24 (91.7%) | 0.916 | 0/10 (0.0%) | 2/14 (14.3%) |
| Confirmation · stage two | Next action | 23/24 (95.8%) | 23/24 (95.8%) | 0.947 | 0/6 (0.0%) | 1/18 (5.6%) |

Only explanation fidelity changed. In each confirmation stage one human PASS paired with a judge FAIL became a human FAIL paired with a judge FAIL. Both stages therefore have 12 matching passes, 11 matching failures and one false rejection under this alternative reference, with no false acceptance, uncertainty, inapplicability or missing pairs. No model response changed. The original matrices, within-stage and cross-stage stability, usage and request counts remain as recorded.
