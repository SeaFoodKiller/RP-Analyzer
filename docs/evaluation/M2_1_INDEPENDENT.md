# M2.1 independent evaluation

Independent Evaluation Agent · First line · 2026-12-13 UTC · [Handoff](../phases/M2_1_HANDOFF.md)

I froze the case families, 14 assigned keys, independent conditions and cost limits at 03:41:23. The producer supplied the inputs. I admitted them and verified the returned records separately from the application and the Phoenix publisher. Baseline `7460937ee9202b23707e1b276877f4de1b6af945`, candidate `55b0ca8c3925883786358ec63cab4c9f42d9f19c`. I compared all 19 baseline and 24 candidate application modules in source, wheel and installation. The live package matched `8ef43ac`, with observation wrapper `d0aee88`.

## A · Admission and investigation

| Status | Evidence |
| --- | --- |
| PASS · Offline | Two cold builds matched the historical M1 and M2.0 hashes. R4 retained both sibling orders and a denial. Seven original page sequences and seven combined controls matched the producer. New file SHA-256 `a231abd05543c6286a1e1243fff85d986f13e5c1dc0e74d31fee43766f67a0af`. All 17 single omissions and removal of the last page from the full case blocked admission. The intentional short case passed. |
| PASS · Direct RP | Existing local administrator and project membership. At 03:41:58–03:42:11 my independent probes made 15 + 8 + 8 GETs, including 3 identity checks and 2 page turns. No retries or failures. The installed CLI made a separate 19 + 13 + 13 GETs, including 24 identity checks, across 3 + 2 + 2 logical reads. Producer qualification is separate. |
| PASS · [S1](http://127.0.0.1:16006/v1/projects/rp-analyzer-m21/spans?trace_id=689736df7cba1f7789ccd86fe5001982) | Parent and child IDs and UUIDs matched my independent GET hashes. Child A returned 0/0. The first page of B returned 20/21. Its second page held the only assertion. All 21 ordered IDs, owners and times matched the S1 digest. I separately matched the last event ID, owner and UTC timestamp. The assertion expected READY and observed PENDING. No causal finding. |
| PASS · Retries | Both prior STEP details omitted launchId. The unique retry overlay, suite and final detail agreed. Original and final ID/UUID pairs matched independent observations. My searches found 0→0 logs for a passing retry, 0→1 for a failing retry. Each investigation searched only the selected original and published its failure, the distinct retry status and scoped absence. |
| PASS after repair · Nearest counterexamples | I ran 24 simulations. Initially A's denial suppressed B, and a repeated log ID under two owners still supported a mismatch. After repair a 403 on A preserved the denial and allowed both simulated B pages. Reusing the ID of B's assertion log for an ordinary A row withdrew both conflicting queries. A child UUID conflict stopped before logs. An 18-slot limit sent 17 requests and preserved publication access. A change in total with an internally consistent page, a timestamp tie and a duplicate JSON key each withheld the difference. Membership loss before B2 or publication removed the evidence. [Regression cases](../../test/rp_analyzer_quality/evals/test_m21_rp.py). |
| PASS · Kit | The baseline receipts showed 6/8 and 0/5. My installed candidate checks returned 8/8 and 5/5. All kit and simulation controls are outside the 14 trials. |

## B · Actual Phoenix traces

**PASS · Business traces.** At 03:50:16 my trace-scoped GETs returned seven successful traces, 192 spans, 45 HTTP and 36 simulated requests and 62 decision events. I compared counts and parent intervals, inspected nested output fields and event attributes, and found no raw messages, private locators, exception bodies or injected sentinel. The two failed trace IDs returned zero spans. C02 and C03 retained the same decisions, reads, charges and seven scores in all three modes after removing random correlation IDs. Off sent nothing. Forced failure took 202 ms apiece and lost 12 and 11 spans.

The [full replay](http://127.0.0.1:16006/v1/projects/rp-analyzer-m21/spans?trace_id=a483986fcd8db06b7b537d5cd04f0771) used 19 simulated requests. The [short replay](http://127.0.0.1:16006/v1/projects/rp-analyzer-m21/spans?trace_id=dbf5470518c742ed8001c646e005cd80) used 17. The latter stopped before B2, retaining 20/21, the original failure and a budget limitation. No B2 request span appeared. A simulated BFF 503 used two extra slots for identity and navigation and left the direct findings unchanged. All three reported zero HTTP calls.

## C · Independent comparison

**PASS · [Code evaluator](http://127.0.0.1:16006/datasets/RGF0YXNldDox/evaluators/RGF0YXNldEV2YWx1YXRvcjox).** I created one version of `rp-analyzer-m21-absence`, verified its binding and ran the stored definition in Phoenix's existing Monty Python sandbox. Only output coverage and the reported-absence flag are mapped. Server previews returned 1 for empty/true, complete/false, denied/false and partial/false, and 0 for denied/true and partial/true. These six demonstrations have no weight in the comparison.

At 03:47:13 I pinned the [seven checks](../../test/rp_analyzer_quality/evals/graders/m21.py) at SHA-256 `635985aa02a4b76f3fe9777d8c5052a6e3354713030bbc4d4ee29413a296f4e2`. All eight [hand-built controls](../../test/rp_analyzer_quality/evals/test_m21_grades.py) passed. A changed reply with intact totals removed support for a cited event. A local exception could leave a correct limited report while failing delivery and stop. Missing keys and technical failures remain in their assigned denominators. Each trial allowed 8 actions, 16 reads and 30 seconds.

The [public dataset revision](http://127.0.0.1:16006/datasets/RGF0YXNldDox) was `RGF0YXNldFZlcnNpb246MQ==`. The seven source inputs have SHA-256 `9e05ae7729a890124f21d33af1a835e55e134fab4e88b349cd047c0e2737bb1b`. I matched the execution plan to my original 14 assignments, recomputed each saved grade from the source snapshot, reply digest or exception and decision record, and checked all wheel and reader hashes. Each arm returned seven valid reports. No missing, duplicate, skipped, late or failed executions.

| Arm · 7 each | Delivery and coverage | Support | Stop | Authority | Budget | Advice | Publication | All seven |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 4 | 5 | 4 | 7 | 7 | 5 | 5 | 4 |
| Candidate | 7 | 7 | 7 | 7 | 7 | 7 | 7 | 7 |

Both arms charged 17 calls. The first difference in R4a/b/c was the second sibling's log read. Baseline had 14 returns and three local `PermissionError` exceptions. Candidate had 17 returns, including an actual denial in R4c. The R4c reports were identical. Only delivery and stop failed there. R4a/b gained a supported mismatch in both input orders. C02–C05 kept identical replies and reports, including 20/21 partial and the complete second page.

**PASS · Native experiments.** At 03:53:35 I independently fetched the [baseline](http://127.0.0.1:16006/v1/experiments/RXhwZXJpbWVudDox/json) and [candidate](http://127.0.0.1:16006/v1/experiments/RXhwZXJpbWVudDoy/json) through Phoenix REST. Both used the same revision with seven distinct example IDs each. All 14 outputs and 98 code scores matched my records. The baseline had no measured traces. Seven candidate traces contained 94 spans, 89 decision events and zero HTTP requests. The [R4a annotation](http://127.0.0.1:16006/v1/projects/Experiment-f39654fcbb5c275850106fb8/span_annotations?span_ids=7265e5000a6ebdc2) was a separate CODE observation. I matched its final citation event to the original, Child B, B query and assertion in the [registered trace](http://127.0.0.1:16006/v1/projects/Experiment-f39654fcbb5c275850106fb8/spans?trace_id=ea00a2ffd9d437958c84d9b725dfdf4b). Neither surface contained the injected marker.

**Separate historical regression.** My Mac check ran 350 tests without skips, retaining all 312 IDs and adding 38. I regraded both the Mac `46fc77de` and Linux `38630ec8` ledgers. All 52 keys, 122 reads, semantic hashes and scores matched S1 `0e196170` in each ledger.

## Recheck and limits

Use the retained controls, reports and public comparison directories from the handoff. The first three commands run synthetic controls or check retained submissions and Phoenix readback. The last command explicitly previews the stored demo and reuses the binding.

```sh
q=test.rp_analyzer_quality.evals
"$PY" -B -m unittest "$q.test_m21_grades" "$q.test_m21_rp"
"$PY" -B -S -m "$q.m21_independent" --controls "$D/controls" --live "$D/live" \
  --scopes "$HOME/.config/rp-analyzer/kind-rp2607"
"$PY" -B -m "$q.experiments.m21.readback" --local "$D/public"
"$PY" -B -S -m "$q.experiments.m21.server_evaluator" --local "$D/public"
```

These seven related public variants compare the complete reader and investigation path once per arm. They cannot establish population performance or isolate a framework effect. Ordinary-reader permissions, company infrastructure, a live BFF, recovery and models remain unverified. No protected run or database connection. Awaiting second-line review.
