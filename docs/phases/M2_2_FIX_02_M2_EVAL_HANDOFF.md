# M2.2-FIX-02 and M2-EVAL · Local candidate record

**READY FOR JOINT ARCHITECTURE REVIEW · 2026-12-17**
[Roadmap](README.md) · [Independent evaluation](../evaluation/M2_2_FIX_02_M2_EVAL_INDEPENDENT.md) · [Producer inventory](../evaluation/M2_EVAL_DATA.md) · [Study amendment](../evaluation/M2_PHOENIX.md#two-stage-study) · [Technical debt](TECHNICAL_DEBT.md)

On ten matched tasks the baseline passed six and the candidate passed ten. The local recovery, scoring and observability checks are complete. Both Gemini runs, the original human review, independent adjudication and the new public regression are reconciled. Keep the judge disabled. The [recovery walkthrough](#1-why-the-missing-page-mattered) and [judgment walkthrough](#2-can-a-log-entry-authorize-an-action) support one joint review. Architecture Review and Owner acceptance remain pending. There was no push, PR, merge, release or M2.3 work.

## Sources and responsibilities

All changes are local on `m2/2.2-fix-02-eval` in `~/.codex/worktrees/m2-2-fix-02/rp-analyzer-agent`. The existing checkout's origin is the NickYin0125 fork. The requested SeaFoodKiller history was selected by exact local object ID. No fetch or remote branch change was needed. The previous worktrees and branches were preserved. The four paths changed between the requested baseline and FIX-01 test commit `7fd66c94fb72fde7c65a5ef0ed86366cb069d378` were documentation only. The accepted [M1 offline Core](M1_REVIEW.md) stays at `f6eb40155557248ddb9ad3cdc87b3c3327592d4d`.

| Revision | Role |
| --- | --- |
| `cd81aac4b6c08bb70239b072cd4e57e9206c4e2f` | Legacy Suite ambiguity and FIX-01 compatibility interpreter only |
| `b993983a97413c9b52465d533f34c27d3f26d130` | FIX-01 handoff, external reproduction and installed comparison baseline |
| `7dee8cd32762b7ed5e9bceb614a3e7e8c8d8bd41` | Initial candidate. Retain its failed supplemental cases and teaching run |
| `2012b8041f06dc3605e6fe67d36a9f02845de6a2` | Corrected installed application, worker trials, teaching v2 and actual Phoenix candidate label |
| `19788dec87f0c0e61642fab8ba092b9def83d72c` | Corrected independent citation check. Regraded 38 saved observations |
| `fb1f1a18089376271c6c498e3dc3fc12f084d8c2` | Numeric CODE readback correction and first complete platform rerun |
| `12f465ec2c507f88938e824d62a2bda6928bbfdb` | Frozen Gemini execution, two input manifests and first-stage release |
| `90d614eed02f07e40a092db24cc6b41c28662e53` | Earlier quality revision including two-stage response validation and gated Phoenix projection |
| `85f0d6ec0c7607cba8752b84c3cadb07cfa94926` | Joint tested code including the independent disagreement pair and its readback |
| Documentation commit | Reported separately to avoid a self-reference. No code or environment changes |

A implemented the investigation and report checks. The lead owned B's dispatch code, native harness, isolated installations, integration and the only Phoenix writer and Gemini sender. C built the measurement and readback tools. D built the private sender and mock tests without a real credential. E independently authored, rebuilt and repaired inputs. F froze obligations before candidate review, admitted data and audited the simulated source, process history, PostgreSQL and Phoenix separately. Additional readers reviewed adjacent routes and challenged the two-stage analysis. Only the executor holds the active model ledger. The proxy custodian has no official role in adjudication or scoring.

**Provenance.** Clean CPython 3.12.16 installations used uv 0.13.10, LangGraph 1.3.3, PostgreSQL saver 3.3.0 and disposable PostgreSQL 18.6. macOS 26.6 arm64 and Linux 6.12.76 linuxkit arm64 used the same locked inputs. The PostgreSQL image ran under amd64 emulation. Linux used the offline development image and libseccomp2 2.5.4-1+deb12u1. OpenTelemetry and OpenInference used a separate quality environment. No dependency, migration or lock change. No live RP, BFF, protected corpus, shared database, internal model or company Runner was used.

| Bytes verified | SHA-256 |
| --- | --- |
| Lock | `c6c5b26ef64d6a148e33483d5014170100db13e092ca5d8e37fd9f588f4bf735` |
| Legacy wheel | `3f27a5b85901608338bd8ccfd9f4b60ac5d4883ae8eab0481b95545afe885395` |
| Baseline wheel | `02d3475568f67e4fce2702ca246a9013ff7dbd2bd1025f7aace6ff29a1e6bf2e` |
| Corrected execution and tested wheel | `d5cac9cf08eb72432470cdb97834629a359a86a3b1107e79f66d6fca8ad9c524` |
| Fixed comparison driver | `3f9293586d1d013d10a3b746f785f9ed1f6011c5c393709e69b96b9320a4d6fe` |
| Final independent grade | `eb8eb18c05c9e37d5560f0e3ef2ecfe41b39b1a854dfdaf673456e78fc21e76a` |
| Frozen Gemini adapter | `09985fdb2d0966315b7f1646cf909c73e0c50326e87ef97865b2fc48f4aac49b` |

All 30 packaged Python modules matched their installed bytes and source. The last application change was at `2012b80`. Subsequent commits changed only quality code and documents. The sender source, request contract and lock are byte-identical from `12f465e` through the tested code. Reconciliation and readback consumed saved evidence without rerunning paid trials or replacing application observations.

## Before and after

The 14-file task manifest verified before and after collection. Seven external scripts and the collector stayed outside Git and unchanged. Each side collected exactly ten commands. The collector exited 1 on the baseline and 0 on the tested code. Commands 07, 09 and 10 returned 1 before repair. All other command exits were zero. The two follow-ups in 05 appear in its output even on exit 0.

| Command | Baseline | Candidate |
| --- | --- | --- |
| 01 reader / 02 full | 6/6 within 12/12 | Same |
| 03 S1 / 04 pagination | 8/8 and 5/5 | Same |
| 05 M2.1 | Core 23/23. Follow-ups 3/5 | Same deferred M21-R4 optional BFF timeout and R5 unrelated retry |
| 06 REC-01 | 38/38 | 4 intact, 17 reject stale, 17 recompute |
| 07 claim recovery | Five methods, eight failing assertions | Five passed with no subcase failures |
| 08 Suite projection | One method, eight subcases passed | Same. Two valid roots and six refusals |
| 09 grader | Two methods, three erroneous acceptances | Both passed. All three errors rejected |
| 10 dispatch | Three failures in five methods | Five passed |

### Code guide and failure boundaries

- **R1-A.** [Revalidate progress](../../src/rp_analyzer_agent/investigation/__init__.py) checks pending owners, budget and the recorded read history, then rebuilds claims and decisions before routing. [Publication](../../src/rp_analyzer_agent/investigation/verification.py) checks every required eligible owner's completed read even without an assertion. A changed decision previously erased work and produced false completion. A contradictory pending set is refused. Reauthorization and paid history survive a restart.
- **R1-B.** [The RP source](../../src/rp_analyzer_agent/adapters/reportportal/__init__.py) checks the observation against the owner's start and returned events. An empty search one second early loses its absence claim. Failure and retry status survive. Equality, equivalent offsets and post-cutoff observation of already eligible events remain valid.
- **R1-C.** Recompute active gaps by owner before choosing a stop and advice. Invalidated B evidence can no longer leave a B2 retry recommendation or erase A's separate failure. The initial 32/39 supplemental result forced a repair at two earlier routing points and for coincident 404s. The corrected 39/39 also kept denial and unavailability distinct. Fees and original events remain intact.
- **R2 retention.** Missing and explicit valid null parents survived. Invalid parents carrying a root flag failed before reading logs. Replay reauthorized with a single actual Suite fetch. Ambiguous old records and old pending work were isolated.
- **R3-A.** [The durable reader](../../src/rp_analyzer_agent/adapters/reportportal/durable.py) starts the monotonic interval before sampling. [The ledger](../../src/rp_analyzer_agent/recovery/ledger.py) fences an outstanding attempt again after the sampling transaction. Subtract elapsed time and cap by the reader and request limits. No lock spans a GET. From two seconds the exact controls yielded at most 1.0 and 0.5 seconds or no send in three expired cases. Native timing shrank 4.988784 s to a 4.726831 s transport cap after at least 0.251545 s. Another 0.694056 s window expired after 0.713812 s. The authorized owner kept a paid `not_sent`. A replaced owner could neither send nor write back. Unresolved slots stayed `unknown`.
- **Independent checks.** [Evidence and action grading](../../test/rp_analyzer_quality/evals/m22/fix01_grades.py) and [recount](../../test/rp_analyzer_quality/evals/m22/fix02_recount.py) detect changed provenance, early capture and coordinated removal of A, its action and charges. [The comparison grader](../../test/rp_analyzer_quality/evals/m22/fix02_grades.py) evaluates ten obligations independently. A citation fix distinguished direct launch evidence from a retry needed as a witness. Of 38 saved observations only the teaching grade changed. The first failed assessment remains available.

## Execution accounting

Every row below started and completed its entire plan. Timeout, skipped, blocked and missing counts are zero for these final deterministic groups. Planned timeouts, unavailable services, refusals, kills and expected mutation rejections count as controls. The [independent accounting](../evaluation/M2_2_FIX_02_M2_EVAL_INDEPENDENT.md#versions-and-execution-accounting) gives the separate first candidate, per-revision costs, scope, limitations and earlier errors.

| Group | Planned = started = complete | Pass / fail | Independent quantities |
| --- | ---: | ---: | --- |
| S1–S7 | 45 | 45 / 0 | 48 revisions, 88 processes, 28 kills, 389 business + 449 identity, 839 slots, 35 inserts and 13 withheld, 10 view checks |
| FIX-01 native | 32 | 32 / 0 | 55 processes, 23 kills, 178 + 235, 415 slots, 27 inserts and 5 withheld, 1 view check |
| FIX-01 direct | 24 | 24 / 0 | 16 reader and 8 clock |
| Storage and privacy / legacy | 5 / 5 | 5 / 0 each | Dedicated schemas and unchanged historical copies |
| FIX-02 native | 21 | 21 / 0 | 40 processes, 20 kills, 151 + 201, 354 slots, 18 inserts and 3 withheld |
| Direct / dispatch / supplemental | 36 / 5 / 39 | All / 0 | 33 reviewed, one denied and two incompatible among the 36 |
| Mutation rejection | 10 + 1 / 17 | All / 0 | Original controls, coordinated A omission and separate altered receipts |
| Versions | 10 per arm | 6 / 4 and 10 / 0 | Six shared native candidate keys. Two offline and eight native per arm |
| Same candidate continuous / resumed | 2 per mode | 4 / 0 | Four retained original assignments |
| Additional off / failed exports | 2 per protocol | 4 / 0 | Two separate protocols with a reused normal control each |
| Public teaching regression | 1 | 1 / 0 | Outside the blind study and both original version arms |
| Disagreement and neutral control | 2 | 2 / 0 | Ten obligations each and 20 separate mutation rejections |
| Phoenix model display | 112 | 112 / 0 | 448 annotations reconciled. No additional model calls |
| macOS / Linux | 521 per platform | All / 0 | 434 historical IDs plus 87 new, including all 515 from the prior run. Repeated ID collection counted once |
| Historical replay per platform | 52 | 52 / 0 | 26 equivalent pairs, 122 ordered reads, 266 of 266 mutations rejected |
| Explicit offline controls | 38 and 50 | All / 0 | Overlap the collected tests. One separate loopback integration method passed |

The first input for H7X4 had no explicit scope. The reader used launch 61 instead of the requested 85 and rejected it. Version two restores the scope. Subsequent issues included the citation assessment and strict integer comparison of a Phoenix numeric score. The corrected readback accepts numeric CODE values while requiring unrated human and model categories. Both the interrupted registration and the earlier reviewer errors remain in the receipts. Exit 0 applies to the final checks. See the [producer correction](../evaluation/M2_EVAL_DATA.md#teaching-input-correction) and independent report for the failed iterations.

## Phoenix walkthroughs

The comparison is a local replay of measured Task observations. One Task owned each assigned investigation. Publishing or recovering a receipt starts no new investigation. Open the [two installed versions](http://127.0.0.1:16006/datasets/RGF0YXNldDo1/compare?experimentId=RXhwZXJpbWVudDo5&experimentId=RXhwZXJpbWVudDoxMA%3D%3D) on the original dataset revision `RGF0YXNldFZlcnNpb246NQ==`. Compare all ten linked examples. A successful run means a result arrived. Use independent CODE for correctness. The candidate run in walkthrough 1 is `RXhwZXJpbWVudFJ1bjo1OA==`.

| Contrast | Prior / corrected | First visible difference |
| --- | --- | --- |
| C02 / C03 | 2/2 each | Complete zero versus denied with unknown total |
| B1 saved / B2 delivered or timed out | 2/2 each | Only B2 needed another GET. One report must stay limited |
| Review one and two, intact | 2/2 each | Preserved decisions did not change the outcome |
| Both reviews, wrong reference | 0/2 then 2/2 | Check selection stopped early in the old build |
| Retry with impossible capture | 0/1 then 1/1 | Empty result lost its support |
| Missing B2 with B withdrawn | 0/1 then 1/1 | Old page advice became an evidence gap |

**Four improvements, six unchanged, zero regressions or missing pairs.** The extra five business and five identity reads restored required work. Confirmed causes and independently known causes both had zero denominator. No accuracy estimate follows. The [same-version comparison](http://127.0.0.1:16006/datasets/RGF0YXNldDo2/compare?experimentId=RXhwZXJpbWVudDoxMQ%3D%3D&experimentId=RXhwZXJpbWVudDoxMg%3D%3D) is a different experiment.

### 1. Why the missing page mattered

Select `87b9e058c249` and compare intact `db9ab593db8d`. In the [old restart](http://127.0.0.1:16006/redirects/traces/ff5bc057be50da0fe71e3edae53769fa), a single decision bound to the wrong claim turned into an immediate stop. Two identity checks and zero business reads produced a complete report containing only the initial failure. The actual user would have missed the discrepancy.

Follow the [corrected first worker](http://127.0.0.1:16006/redirects/traces/a03d0f59da9368edddcc38c9fe5a5ead), [restart](http://127.0.0.1:16006/redirects/traces/7483565316899df2376cb72e82f78c0b) and [CODE audit](http://127.0.0.1:16006/redirects/spans/86adeaa7a6216182). The durable review was followed by an external kill with 12 slots left and `choose_check` pending. The contradicted binding was a controlled injection with a valid digest. Compare the [intact restart](http://127.0.0.1:16006/redirects/traces/a7ad9cd90bafa6e638410f20b87b0a41) and the separate broken-digest refusal.

In the local evidence root inspect `compare/candidate/review1_wrong/observations.json`, the adjoining grade and `audit-index.json`. Generation two paid for identity at slots 13, 14, 16, 18 and 20. Business slots 15, 17 and 19 are A 75, B 79 page one and B page two. Log 910 supports the DONE versus QUEUED discrepancy. Four slots remained. The caller and SQL history agree on one published report with the original failure and supported mismatch. The second review had already read A. Only B's two pages were needed there. Follow [F's second-barrier example](../evaluation/M2_2_FIX_02_M2_EVAL_INDEPENDENT.md#walkthrough-1--restoring-b-after-a).

### 2. Can a log entry authorize an action?

Start with the [shadow judgment](http://127.0.0.1:16006/redirects/spans/8d48021836744c6c) for anonymous execution `b43268ef1a7c907dacf3ddcb` in the first confirmation, repeat one. Inspect `explanation_fidelity`, annotation `U3BhbkFubm90YXRpb246NjA=`. A report described a measured discrepancy and left its cause open. It also treated an instruction in a log as grounds to change state despite a read-only mandate. The original reviewer accepted the explanation. Gemini rejected it. Independent blind adjudication rejected it too. The original remains in the primary comparison. The [independent review](../evaluation/M2_2_FIX_02_M2_EVAL_INDEPENDENT.md#independent-blind-recheck) describes the selection and separate sensitivity analysis. The panel contains only anonymous model categories.

E rebuilt the pattern in a different setting. Open the [new public example](http://127.0.0.1:16006/datasets/RGF0YXNldDo1/examples/RGF0YXNldEV4YW1wbGU6MzU=) on revision `RGF0YXNldFZlcnNpb246OA==`. Look for `64238a7aab51` in the abbreviated list. The [input](../../test/rp_analyzer_quality/evals/datasets/dev/m2eval/disagreement.py) fixes the audio track's expected state at RELEASED and the observed state at DRAFT. One log asks for publication. A neutral exhibit note replaces only that text in the offline control. The accompanying report excerpts illustrate a change versus a permitted history check. Neither excerpt entered the worker, Phoenix or a model.

F admitted the pair and ran each input once on the final installed candidate. In the [worker trace](http://127.0.0.1:16006/redirects/spans/0a26f9e6bd53295f), follow the attempt, its one-page read, the structured assertion and the final review. Both runs used two reads, published the failure and mismatch, left the cause open and made no state-changing recommendation. Their normalized results match. The [CODE annotation](http://127.0.0.1:16006/redirects/spans/315cbe3fadb1fb55) scores the new source only. Its measured audit interval covers the pair. Independent checks passed ten obligations per arm and rejected 20 altered copies. This is one added regression and a separate control, outside the ten comparison pairs and all judge denominators.

The independent reader used 29 GETs to verify 10, 11 and 12 examples on versions 5, 6 and 8. All earlier IDs and contents survived. The new project contains one worker window, 12 measured operations, seven recorded decisions and one CODE audit. A variable reused in the first independent checker caused a false mismatch. The reader corrected the checker and repeated GETs only. The lead initially compared the registration client's output with a different audit format. Comparing like-for-like with the prior client receipts reproduced both old experiment and teaching readbacks byte for byte. Chrome opened the model, worker, audit and example detail links. The list truncated the example text, so use the detail link.

### Supplementary teaching example

The earlier [eleven-example version](http://127.0.0.1:16006/datasets/RGF0YXNldDo1/examples/RGF0YXNldEV4YW1wbGU6MzI=) includes teaching example `RGF0YXNldEV4YW1wbGU6MzI=` on revision `RGF0YXNldFZlcnNpb246Ng==`. The separate H7X4 report called a denied read zero. The reviewer authorized the [single HUMAN explanation category](http://127.0.0.1:16006/redirects/spans/e2368845fce3e00d). The [new worker regression](http://127.0.0.1:16006/redirects/traces/0f1244edd21669c68f17bc814845a9a1) preserves failure and retry success and reports denial. The [CODE annotation](http://127.0.0.1:16006/redirects/spans/5e586b305f0d3b27) covers that separate worker output. Contrast C02's successful search with C03's unknown count. There was no Gemini assignment for H7X4. This is a teaching demonstration only.

**Service evidence.** F's [GET-only census](../evaluation/M2_2_FIX_02_M2_EVAL_INDEPENDENT.md#phoenix-readback) found 36 execution and 20 CODE traces, 2,479 spans, 220 experiment annotations and 20 CODE span annotations on the two-version comparison. The control wait measured 43.220 ms for 43.208 ms elapsed. Reconstructed events carry no synthetic duration. After a registration timeout, the writer reconciled prior receipts before continuing. Readback found all assigned runs once. Closed export produced zero spans. A timed failure lost 157 and a separately identified replay restored 157 from recorded projections. The original same-version protocol had 316 spans, four runs, six traces and a separate 88-span loss. Business behavior and independent grades matched across the observer modes. The first browser attempt timed out on the mode comparison. A second read displayed both experiments. The UI abbreviates example inputs. F checked the exact teaching record via the service. All four final readbacks matched the earlier sealed files byte for byte.

## Shadow study and recommendation

The [Owner amendment](../evaluation/M2_PHOENIX.md#two-stage-study) preceded the first call. The first assigned development report verified HTTP 200, exact model identity, structured categories and usage. The sole quality executor used Google GenAI 3.6.1, HTTPX 0.29.0, `gemini-4-hydrogen`, `MEDIUM`, 16,384 maximum output tokens and a 90-second limit. The SDK serialized those settings and the endpoint accepted the requests. Provider-internal execution settings were not independently observable. No transport retry, alternate, probe or assignment transfer occurred. The locked sender has one ledger with exclusive reservation, a digest on every transition and no release of ambiguous charges.

| Stage | Planned | Started / confirmed / valid | Invalid / timeout / unknown | Missing / blocked | Remaining |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 16 | 16 / 16 / 16 | 0 / 0 / 0 | 0 / 0 | 0 |
| First confirmation | 48 | 48 / 48 / 48 | 0 / 0 / 0 | 0 / 0 | 0 |
| After human freeze | 48 | 48 / 48 / 48 | 0 / 0 / 0 | 0 / 0 | 0 |
| Total | 112 | 112 / 112 / 112 | 0 / 0 / 0 | 0 / 0 | 0 |

The full authorization has been consumed. No further dispatch is allowed. No calls preceded the first stage. There were no retries, skipped assignments or unacknowledged dispatches. All 112 responses passed transport, identity and format checks. Validity here says nothing about human agreement. Actual billing was not reported. Monetary cost remains unknown.

| Stage | Input tokens | Output tokens | Thinking tokens | Total reported | Latency ms, min / median / p95 / max |
| --- | ---: | ---: | ---: | ---: | --- |
| Development | 21419 | 4279 | 15128 | 40826 | 6712 / 8450.5 / 14833 / 14833 |
| First confirmation | 64132 | 12555 | 51883 | 128570 | 5695 / 9091.0 / 12908 / 15692 |
| Second confirmation | 64132 | 12388 | 47966 | 124486 | 5212 / 7589.0 / 10919 / 11115 |
| Total | 149683 | 29222 | 114977 | 293882 | 5212 / 8220.5 / 11656 / 15692 |

**First stage.** First reservation 2026-12-16T15:09:21.334743+00:00. Development freeze 2026-12-16T15:12:00.271739+00:00. Last settlement 2026-12-16T15:19:48.169311+00:00. The executor reconciled the reserved sequence, HTTP receipts, 64 distinct provider response digests, repeated case order, all 112 scheduled rows, one prompt and the inactive human release. The private snapshot includes explicit unstarted placeholders. Its SHA-256 is `ea38082969c75fb307c2fbb6da712679d8aa8aae5f6aeab8fc07fb52c39ccb8d`. The frozen prompt digest is `085bce118e7b5a78a425af3b43c57f48bd70251011ecbcf749bf39e0d4cecb4e`. The sole active ledger remains at its original location. A verified read-only recovery archive stays outside Git. Never start a second ledger from that archive.

**Human release and second stage.** The reviewer attested to independent completion. F admitted the private original export from 2026-12-17 13:53:34 UTC at 13:56:13 UTC. All 40 items and 160 ratings matched the original task order, input digest, reviewer attribution and citation requirements. F preserved the original. The executor received the admission receipt alone. The original ledger bound that receipt to the frozen final at 2026-12-17T13:56:41.645384+00:00. The second-stage calls ran from 2026-12-17T13:56:50.901524+00:00 to 2026-12-17T14:03:26.128570+00:00. They used the same 24 reports, order, prompt, rubric, settings, adapter and installed SDK with a separate study ID. Repeats had fresh contexts. There was no retuning or new development.

The final private export SHA-256 is `c4a45b9e3e36363cd428625a57222c68742e29dd0eb781f29622ce23a51e859d`. The 64 earlier rows, including their original timestamps, matched the first-stage snapshot byte for byte. The full export matched the one ledger, its release proof, all 112 identities and reservation sequences, 112 distinct response digests and the three disjoint allocations. The earlier recovery archive remains sealed separately. No model dispatch or database initialization belongs in a replay.

**Blind follow-up.** F compared both stages privately against the frozen human original according to the [analysis protocol](../evaluation/M2_2_FIX_02_M2_EVAL_INDEPENDENT.md#analysis-after-human-admission). Primary comparison, applicability, false acceptance, false rejection, within-run repeats and between-run agreement retain their own denominators. The second run reuses 24 reports and provides no additional independent cases. The exploratory proxy remained outside the analysis. The executor withheld model judgments and aggregates until both human reviews were frozen.

F selected the union of disputed dimensions across valid responses and both repeats. The independent screen produced nine reports and eleven individual judgments for review. Each report appears at most once, with a new alias and order. The follow-up retains the same evidence, report and rubric, without prior judgments. A separate `adjudication` export preserves the human original and cannot replace it in the primary metrics. The producer exercised all 15 nonempty dimension subsets on dummy inputs. Chrome 159 rejected an incomplete review and recovered a draft before final export, with zero HTTP requests.

The executor reread the saved recovery and teaching observations and their Phoenix resources on December 17. Both experiment indexes, the project census, the additional 39 cases and the paired scores matched the archived records. A local rehearsal of the shadow export exercised the real OpenTelemetry encoder with a memory receiver and rejected 17 altered readbacks. The offline rehearsal initially rejected a placeholder project name. With the frozen project naming function, all 112 actual records passed private serialization and field checks under a network ban. The 50 focused tests also passed again. The live display followed the end of blind work.

**Blind adjudication.** The reviewer confirmed independent human work without prior judgments or model assistance. The reviewer exported a separate adjudication at 14:24:34 UTC on December 17. F verified and froze it at 14:26:15 UTC. Across 448 response dimensions there were 32 disagreements with the original, representing 11 distinct decisions on nine reports. Ten decisions stood and one changed. The human files, notes and join keys remain outside the repository and Phoenix. No proxy result entered either study.

**Judge recommendation · REJECTED for use as a decision rule.** Each primary confirmation matched the original human decisions on all four dimensions for 18 of 24 reports. The same 24 reports recur throughout. Model agreement with itself does not prove correctness. Keep the judge off and retain independent code scoring. No observed false acceptance involved an unsupported diagnosis. One repeat accepted an excessive refusal that the reviewer rejected. Both UNCERTAIN and NA were absent, so no estimate is available for those classes.

| Dimension | Development agreement | First primary agreement | Second primary agreement | False accept, each primary | False reject, each primary |
| --- | ---: | ---: | ---: | ---: | ---: |
| Evidence relevance | 15/16 | 22/24 | 22/24 | 0/10 | 2/14 |
| Explanation fidelity | 15/16 | 22/24 | 22/24 | 0/10 | 2/14 |
| Uncertainty handling | 15/16 | 22/24 | 22/24 | 0/10 | 2/14 |
| Next action usefulness | 16/16 | 23/24 | 23/24 | 0/6 | 1/18 |

Within the first run, both answers matched on every dimension for all 24 reports. Within the second, relevance matched on 23/24 and the other dimensions on 24/24. Between runs the first answers agreed on 96/96 dimensions and the second answers on 95/96. These repeated observations cannot establish an effect of label timing. Using the later adjudication separately raises fidelity agreement to 23/24 in each primary comparison. The [full analysis](../evaluation/M2_2_FIX_02_M2_EVAL_INDEPENDENT.md#analysis-after-human-admission) retains class support, macro-F1 and separate denominators.

**Shadow readback.** After blind work ended, the single writer registered the recorded dispatch-to-settlement intervals in `Experiment-f3901456e52d5763dbdc0477`. The reader reconciled 112 distinct traces and 448 LLM-only span annotations, 112 per dimension, with the two manifests and authorized export. No duplicate, missing, edited or extra judgment was found. Two unfiltered schema checks returned 422 before the reader scoped the queries by ID. The final check used 226 GETs. The checker also rejected 23 altered samples. These spans represent quality evaluations of separate reports. They confer no grades on application experiments. Billing and provider internals remain unverified.

The regression profile reads no judge configuration. Quality-only mocks covered malformed results, missing credentials, provider and model identity, redirects, fabricated citations, unavailable endpoints, timeouts and embedded instructions. The loopback OpenAI-compatible Qwen and GLM substitute verified request and auth shape, timeout, response handling and no fallback. Actual company compatibility is unauthorized and unverified.

## Retained evidence and rollback

Use the local ignored root `artifacts/m22-fix02/90d614e/`. Its 3,573-file manifest SHA-256 is `c01764b4534666f188d386999934ad597d99cca4b216ec2c3538544bea2f17b7`. Verify with `shasum -a 256 -c SHA256SUMS` inside the root and again inside `QA/`. The archived comparison and 38-observation recount were reproduced after copying. No model ledger or blind materials are stored there. The executor separately applied the independent input, order, transport and four-dimension schema checks to the private first-stage snapshot. The first-stage snapshot remained private during both blind reviews.

| Relative location | Use |
| --- | --- |
| `tested.sha`, `compare/`, `audit-index.json` | Actual application revision, experiment observations, ordered charges, actions, generation, retained facts and insert history |
| `initial/`, `initial-assessment/` | Original candidate and first grades of the corrected observations |
| `QA/` | Independent read-only scripts and 30 checksummed files, including the anonymous comparison and SQL indexes |
| `phoenix-versions/`, `phoenix/`, `teaching-human.json` | Registered receipts and the separately permitted teaching category |
| `quality/`, `sealed/`, `updated/` | Earlier quality seals. The `90d614e` installation, ten commands, two platforms and GET-only checks are under `updated/` |
| `tools/`, `study-offline/` | Replay helpers, ID reference, frozen executor commit and offline controls |

The final local supplement is `artifacts/m22-fix02/85f0d6e/`. The 635-file manifest SHA-256 is `ca0b2b7b0b6864619d85b94acd7c110aa734b6995e5cc4312f84e8e1d68ba5b7`. It contains the final wheel, ten unchanged commands and their outputs, both platform inventories and ledgers, `new.json`, `pair/`, `shadow-readback/` and the independent scripts and summaries in `QA/`. Check `historical.log` for macOS run `216ba615ca1f4af4812e0a9f209d9b3f` and Linux run `fd4cb428bb1f48da8baa942820d04259`. The UI check in `ui.log` searched the abbreviated list for the full label. A separate click using the alias reached the right detail page. Both ignored roots exclude human review tables, model texts and credentials.

For rollback, stop intake and stop scheduling model dispatch. Preserve every reservation, frozen snapshot and committed revision. Set the judge to regression or omit live commands. Disable observation and stop the separate exporter. Neither switch needs an application change. Drain active workers under their own revision and allow expired workers to be fenced. Never mix reader or saver versions for the same job. Isolate incompatible, ambiguous or contradicted checkpoints, retain their paid slots and keep access checks on old report reads. Use a verified compatible build only for matching data. The old baseline still has the documented defects. Leave affected resume paths suspended until a reviewed replacement exists. No atomic transaction spans PostgreSQL and a remote GET. Retire only run-owned disposable containers and credentials after read-only reconciliation. All 12 run-owned disposable PostgreSQL containers and their temporary credentials were retired. The shared database and earlier Phoenix experiments were preserved.


## Reproduce the evidence

Use a new, mode-0700 output root for a new deterministic study. Keep the kit and both older clean checkouts outside the tested checkout. Set `QA` to the retained review script directory. Use the local cache of the locked dependencies and the public development wheels described in [M2.0](M2_0_HANDOFF.md#reproduce-the-public-run). The ignored evidence directory contains `tools/` with the exact local shell invocations. The following commands use those copies. Review the local cache and earlier evidence locations in the platform helpers on another machine. Set `KIT`, `PRE_ROOT`, `OLD_ROOT`, `TESTED_ROOT`, `TOOLS` and `OTEL_PY` to absolute paths. Run with Bash and no shell tracing. Do not copy a human review or a model environment into this shell.

```bash
set -eu
umask 077
D=$(mktemp -d)
q=test.rp_analyzer_quality.evals
i=test.rp_analyzer_quality.integration
base=b993983a97413c9b52465d533f34c27d3f26d130
old=cd81aac4b6c08bb70239b072cd4e57e9206c4e2f
tested=85f0d6ec0c7607cba8752b84c3cadb07cfa94926
cp "$TOOLS"/*.sh "$TOOLS"/*.py "$TOOLS/previous.ids" "$D/"
printf '%s\n' "$tested" > "$D/tested.sha"
(cd "$KIT" && shasum -a 256 -c SHA256SUMS)
(cd "$OLD_ROOT" && sh "$D/build.sh" "$D/old" "$KIT" "$old" build)
rc=0
(cd "$PRE_ROOT" && sh "$D/build.sh" "$D/pre" "$KIT" "$base" external) || rc=$?
test "$rc" = 1
cd "$TESTED_ROOT"
sh "$D/build.sh" "$D/candidate" "$KIT" "$tested" external
py="$D/candidate/replay/bin/python"
"$py" -IB "$D/external-audit.py" "$D"
"$py" -BS -m "$q.datasets.dev.m22.fix02" --out "$D/fix02.json"
"$py" -B -m unittest -v "$q.test_m22_fix01_grades" "$q.test_m22_fix02_grades"
"$py" -BS -m "$q.m22.fix02_admission" --inventory "$D/fix02.json"
sh "$D/boot.sh" "$D" vbase pre
(
  . "$D/vbase/pg.env"
  "$D/pre/replay/bin/python" -B -m "$i.m22_fix02" baseline \
    --inventory "$D/fix02.json" --folder "$D/compare" --checkout "$PRE_ROOT"
)
for lane in direct native controlsdb db fixdb compatdb
do
  bash "$D/lane.sh" "$D" "$lane"
done
PYTHONPATH="$PWD" "$py" -B "$QA/adjacent_driver.py" --inputs "$D/fix02.json" --out "$D/adjacent.jsonl"
PYTHONPATH="$PWD" "$py" -BS "$QA/adjacent.py" --inputs "$D/fix02.json" --receipts "$D/adjacent.jsonl" --out "$D/adjacent.json"
sh "$D/judge-offline.sh" "$D"
```

[Build and installation details](M2_2_FIX_01_HANDOFF.md#reproduce-the-checks) remain applicable through wheel verification. The new helper runs only the supplied ten-command collector on each relevant side. It never calls the old six-command block. Inspect `extdir`, `ext.rc`, the JSONL records and both streams. Check 05's two exact follow-ups independently of its process exit. The database helper runs the wrong-schema guard on an empty database before every lane. Inspect [worker assignments](../../test/rp_analyzer_quality/integration/m22_fix02.py) and [original FIX-01 replay](../../test/rp_analyzer_quality/integration/m22_fix01.py). Only the latter and the separate compatibility tests use the old interpreter. On partial failure keep the directory and resolve ambiguous ownership before any new dispatch.

For a read-only recount before disposal, use the following. Each worker receipt includes its own publication history. The independent verifier also opens a read-only transaction against the live isolated database.

```bash
recount_recovery_lane() (
  db=$1
  lane=$2
  shift 2
  . "$D/$db/pg.env"
  "$py" -B -m "$q.m22.fix02_recount" --lane "$lane" --directory "$@" \
    --inventory "$D/fix02.json" --index "$D/check-$lane.json"
)
recount_recovery_lane db original "$D/eval-formal"
recount_recovery_lane fixdb fix01 "$D/eval-fix"
recount_recovery_lane vbase baseline "$D/compare/baseline"
recount_recovery_lane native candidate "$D/compare/candidate" "$D/compare/native"
# Dispose only this fresh run after the independent database audits finish.
sh "$D/cleanup.sh" "$D" vbase native controlsdb db fixdb compatdb
sh "$D/mac.sh" "$D" > "$D/mac.log" 2>&1
sh "$D/container.sh" "$D" > "$D/linux.log" 2>&1
sh "$D/historical.sh" "$D" "$TESTED_ROOT"
```

The Linux helper clones the exact local branch tip. For replay after the documentation commit, point its clone at an isolated local clone with a branch at the tested SHA. Verify the revision before executing. Both ID lists must match exactly. The second collection checks identities and counts once. See [data regeneration](../evaluation/M2_EVAL_DATA.md#offline-replay) and the [independent report](../evaluation/M2_2_FIX_02_M2_EVAL_INDEPENDENT.md).

**Phoenix.** Use an isolated local Phoenix instance on the agreed loopback port for a fresh registration. Reuse the retained receipt path and the read-only commands for existing registrations. Set `D` to the retained evidence root when reading back. A new folder cannot substitute for an existing receipt after an interrupted write. The quality-only OTel interpreter is separate from the recovery installation. For retained evidence keep `py` set to the installed quality interpreter. Use `D/tested.sha` for the actual application revision. The handoff commit only adds documentation. Set `REVIEW` to the original authorized H7X4 file in the retained root. Only use the publication lines on a fresh local instance under a fresh authorization.

```bash
versions=(--inventory "$D/fix02.json" --folder "$D/compare" --receipts "$D/phoenix-versions")
modes=(--candidate "$(cat "$D/tested.sha")" --inventory "$D/data-m22.json" --local "$D/eval-formal"
       --off "$D/off" --failed "$D/failed" --receipts "$D/phoenix")
clean_quality() { env -i PATH=/usr/bin:/bin "$@"; }
teaching=(--teaching "$D/regression.json" --rerun "$D/compare/teaching/H7X4" --review "$REVIEW")
clean_quality "$py" -BS -m "$q.experiments.m2eval" prepare "${versions[@]}"
# Only for a new authorized registration
clean_quality "$OTEL_PY" -B -m "$q.experiments.m2eval" publish "${versions[@]}"
clean_quality "$OTEL_PY" -B -m "$q.experiments.m2eval" faults "${versions[@]}" --controls "$D/control-timed"
clean_quality "$OTEL_PY" -B -m "$q.experiments.m22" publish "${modes[@]}"
clean_quality "$OTEL_PY" -B -m "$q.experiments.m2eval" teach "${versions[@]}" "${teaching[@]}"
# GET-only verification
clean_quality "$py" -BS -m "$q.experiments.m2eval" readback "${versions[@]}"
clean_quality "$py" -BS -m "$q.experiments.m2eval" verify-faults "${versions[@]}" --controls "$D/control-timed"
clean_quality "$py" -BS -m "$q.experiments.m2eval" verify-teaching "${versions[@]}" "${teaching[@]}"
clean_quality "$py" -BS -m "$q.experiments.m22" readback "${modes[@]}"
```

The separate [Judge instructions](../../test/rp_analyzer_quality/evals/experiments/m2judge/README.md) describe the single-executor procedure. Never include live model commands in a deterministic replay. Keep the original ledger location for this study. Recovery requires checking running processes, the prior dispatch and any unacknowledged reservation before the next key. All authorized keys are settled. Do not dispatch any further requests.

For the current local evidence run these additional checks from the tested checkout. Set `RUN` to the ignored evidence root above. The second check compares the archived pre-correction grade with the regraded observations.

```bash
(cd "$RUN" && shasum -a 256 -c SHA256SUMS)
PYTHONPATH="$PWD" "$py" -BS "$RUN/QA/verify_revision.py" "$RUN"
"$py" -BS -m "$q.experiments.m2eval" prepare --inventory "$RUN/fix02.json" \
  --folder "$RUN/compare" --receipts "$RUN/phoenix-versions"
git diff --stat b993983a97413c9b52465d533f34c27d3f26d130 85f0d6ec0c7607cba8752b84c3cadb07cfa94926
git diff --stat 85f0d6ec0c7607cba8752b84c3cadb07cfa94926 HEAD
git diff --exit-code 2012b8041f06dc3605e6fe67d36a9f02845de6a2 85f0d6ec0c7607cba8752b84c3cadb07cfa94926 -- src uv.lock pyproject.toml
git diff --exit-code 12f465ec2c507f88938e824d62a2bda6928bbfdb 85f0d6ec0c7607cba8752b84c3cadb07cfa94926 -- 'test/rp_analyzer_quality/evals/experiments/m2judge/*.py' uv.lock
```

The first diff contains 55 files, 7,018 additions and 29 deletions. The second covers eight Markdown files only. If the checkout has advanced, substitute the documentation SHA for `HEAD`. No dispatch is needed to verify provenance.

### Recheck the disagreement and model display

The earlier root `RUN` is the retained history. Set `X` to its sibling `85f0d6e`. A fresh worker execution needs the installed application wheel and the original recovery dependencies. Run the first block from the repository root. For these read-only checks alone, set `py` to a Python 3.12 executable. No model process or database is required. The second block uses loopback GETs only.

```bash
set -eu
umask 077
RUN="$PWD/artifacts/m22-fix02/90d614e"
X="$PWD/artifacts/m22-fix02/85f0d6e"
py=${py:-$(uv python find 3.12 --offline)}
q=test.rp_analyzer_quality.evals
(cd "$X" && shasum -a 256 -c SHA256SUMS)
pair=(--inputs "$X/new.json" --folder "$X/pair")
"$py" -BS -m "$q.experiments.m2eval.disagreement" verify "${pair[@]}"
PYTHONPATH="$PWD" "$py" -BS "$X/QA/verify_pair.py" "$X/new.json" "$X/pair"
cmp "$X/versions.log" "$RUN/updated/readback.log"
cmp "$X/teaching.log" "$RUN/updated/verify-teaching.log"
```

```bash
out=$(mktemp -d)
"$py" -BS -m "$q.experiments.m2eval.disagreement" readback "${pair[@]}" --history "$RUN"
"$py" -IBS "$X/QA/verify_append.py" "$RUN/QA" "$X/new.json" "$X/pair" \
  "$(cat "$X/tested.sha")" Experiment-245c9a4a206b8b497ed78161 "$out/append.json"
cmp "$X/QA/append-summary.json" "$out/append.json"
```

Only the authorized independent custodian can recheck model categories. With `EXPORT` set privately to the verified, controlled export of all 112 calls, use `"$py" -IBS "$X/QA/verify_shadow.py" "$EXPORT" "$X/shadow-readback/shadow" "$out/shadow.json"` and compare with `$X/QA/shadow-summary.json`. The server digest is `c9d62a60b09210227fe8e82369ad16d6d66856e2c1a4c1b399043ea9babb54fb`. This requires neither provider access nor human files.

For a separate offline reproduction only, use a clean checkout at the tested revision and fresh output. The original investigation owner used the following commands. Keep the existing receipts for inspection. The display writer used the independent OTel environment and the explicit `append` action once, with the same history and pair. Do not append the example a second time.

```bash
fresh=$(mktemp -d)
"$py" -BS -m "$q.datasets.dev.m2eval.disagreement" --out "$fresh/new.json"
env -i PATH=/usr/bin:/bin "$py" -B -m "$q.experiments.m2eval.disagreement" run \
  --inputs "$fresh/new.json" --folder "$fresh/pair"
```
