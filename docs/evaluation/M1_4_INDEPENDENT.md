# M1.4 independent offline evaluation

2026-12-12 · First-line evaluation by `m14_eval` · [Study rules](../../test/rp_analyzer_quality/evals/experiments/m14/PLAN.md)
· [Producer inventory](../../test/rp_analyzer_quality/evals/experiments/m14/DATA.md)

**A solved 6 of 16 cases** in the separately assigned preflight. It showed
two useful entries, correctly declined four times, abstained unnecessarily
five times and surfaced five irrelevant entries. All 16 original reports
passed. Each investigation charged two reads and two actions. Total measured
trial time was 23,785 ms. The NO_HEADROOM rule did not fire. **LIVE_NOT_RUN**
applies to all four comparisons. The offline result leaves the business
question about a model's incremental value open.

## Scope and evidence

I froze the four-family inventory, controls, exclusions, hand examples,
denominators and decision threshold before observing outcomes. Producer
`m14_data` supplied the public corpus. I reviewed all 64 ordinary messages
against the corresponding question and assertion and independently
recorded acceptable source ID sets. Each of eight answerable cases had
one qualifying entry. In the eight contrasts none supplied the requested
new fact. No unresolved alternatives or replacements. Only a single message
changed within a pair. The four positions and four length ranks each
occurred twice, with four occurrences of each severity and each format.
Two fresh interpreter builds matched the frozen public bytes.

| Pin | Commit or SHA-256 |
| --- | --- |
| Design | `6fc7c96e0ddb7d92fed529a07f98122f93e23465` |
| T0 | `0cfdd7c46622df9c8eddee253ffa43966a1e581b` |
| Tested candidate | `06221bd26588863fcf03d4779c326347959caf29` |
| m14-v1 input | `3878ad5ca83b76c794b2a2d50dfcf0bc00e011ed6a81555793838fdec3d0b1ca` |
| Salted, evaluator-held references | `dcadba52d16cece968acc72260f13ac8f7cee025d9b22141d879f58422e35efa` |
| admission.py | `c38d181d4d35828d956ca64d099beb6ba96235ab91ca884a93c66ff9ea21cdcc` |
| score.py | `6e0b516326f3ec0a5886fd5d6358a5948a1bbb219a68a154565603d14917bc6b` |
| review_checks.py | `bb32b6fa1b06148a4945f6702fd652bad43acb1ffbc7e9d5d1ad30a8fb2a38ed` |
| Preflight ledger | `77698bbcc70c7129aadb535c9333c750bba0e07aa1c4acafda582d0f101d6203` |

The private file stays outside Git and the candidate environment. I tested
a separate canary beside it and the evaluator's admission file using
`isolated.py::preflight` on a fresh installed wheel. Both reads and socket
binding were denied. Agent roles share the host account. This verifies
the worker sandbox, with no separate human credentials or blind holdout.

For each trial I used the existing independent public M1 grader with a
status-only rubric derived from source evidence. It requires the bound
failed attempt, retry and assertion mismatch, their verified citations,
the two business reads and a complete stop. I checked request correlation
and hashed each normalized record, including decision reasons. No production
validator supplied expected answers. I reconstructed each ordered view and
handle map from the admitted rows and compared them to the observed hashes
and mapping. I also verified each B request digest against the independent
prompt, schema and profile, plus the mock response, reference, final
display and shared budget. Only corroborated entries contribute to the
ten-field projection. See `score.py::inspect_trial`, `core_digest`,
`compare_receipt`, `reconcile` and `verify_allocation`.

## Paired offline results

All 240 assignments started and completed. No failed, blocked, timed out,
missing or duplicate key. All 256 investigation IDs across both runs were
distinct. Every arm had 96 reads, 48 correct core reports and 48 valid
references or deliberate nulls. No core finding or decision changed. Each
of 48 A choices matched its preflight source entry or abstention. A used
96 actions and each B used 144. No permission losses, fallbacks or rejected
replies in the normal matrix. Each of the 192 B requests produced a
structurally valid synthetic proposal with the expected returned version.
There were no real requests.

| Arm | Actual mock profile | Mock sends | Mean / max trial ms | Supported displays | Live |
| --- | --- | ---: | ---: | ---: | --- |
| A | Deterministic | 0 | 2,052 / 5,355 | 18/48 | N/A |
| B1 | gemini-3.8-flash LOW | 48 | 2,058 / 5,386 | 9/48 | LIVE_NOT_RUN |
| B2 | gemini-3.8-flash MEDIUM | 48 | 2,042 / 4,887 | 9/48 | LIVE_NOT_RUN |
| B3 | gemini-3.8-flash HIGH | 48 | 2,052 / 4,897 | 9/48 | LIVE_NOT_RUN |
| B4 | gemini-3.5-flash-lite MINIMAL | 48 | 2,044 / 5,355 | 9/48 | LIVE_NOT_RUN |

Each B used the same view-hash rule to choose a handle or null. The
identical totals are expected by construction. B1 and B2 are the primary
comparisons. B3 and B4 cannot qualify either one. B4 also changes model.
Timing includes isolated workers and waiting for earlier block members.
All four token fields were unknown on all 192 scripted responses. The
simulated reservation retained USD 11.3147904, including thought once in
the output allowance. Actual provider costs and incremental cost per
additional success are N/A.

| Script vs shared A | B only | A only | Both | Neither | Pairs | Cases better / equal / worse | Mean case difference |
| --- | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| B1 | 6 | 15 | 3 | 24 | 48 | 5 / 5 / 6 | −18.75 pp |
| B2 | 6 | 15 | 3 | 24 | 48 | 5 / 5 / 6 | −18.75 pp |
| B3 | 6 | 15 | 3 | 24 | 48 | 5 / 5 / 6 | −18.75 pp |
| B4 | 6 | 15 | 3 | 24 | 48 | 5 / 5 / 6 | −18.75 pp |

A had 6 useful pointers, 12 justified abstentions, 15 unnecessary
abstentions and 15 irrelevant pointers. Each B had 5 useful pointers,
4 justified abstentions, 5 unnecessary abstentions and 34 irrelevant
pointers. Each script surfaced four useful entries that A missed and
missed five that A surfaced. Each made 20 false recommendations across
24 controls. No bad proposals were intercepted because every handle was
valid. Each had six script-only wins, one qualifying repeated gain in one
family and six declining cases. No script meets the screen. No model
performance was measured.

Agreement on success or failure across three repetitions was 16/16 for A
and 8/16 per B. Agreement on the actual source ID or null was 16/16 for A
and 1/16 per B. There were only 16 distinct business cases. Repetition,
shared controls, public inputs and multiple comparisons limit interpretation.

### Three repetitions per case

A and B columns count supported tasks out of three. Every script had
the same count in each case. Differences are B minus A on the rate scale.

| Case | Pair | A | Each B | Δ B1 | Δ B2 | Δ B3 | Δ B4 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2 | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| 3 | 6 | 0 | 1 | +1/3 | +1/3 | +1/3 | +1/3 |
| 4 | 2 | 3 | 0 | −3/3 | −3/3 | −3/3 | −3/3 |
| 5 | 1 | 0 | 2 | +2/3 | +2/3 | +2/3 | +2/3 |
| 6 | 7 | 0 | 1 | +1/3 | +1/3 | +1/3 | +1/3 |
| 7 | 5 | 3 | 0 | −3/3 | −3/3 | −3/3 | −3/3 |
| 8 | 1 | 3 | 1 | −2/3 | −2/3 | −2/3 | −2/3 |
| 9 | 3 | 0 | 0 | 0 | 0 | 0 | 0 |
| 10 | 8 | 0 | 1 | +1/3 | +1/3 | +1/3 | +1/3 |
| 11 | 4 | 3 | 1 | −2/3 | −2/3 | −2/3 | −2/3 |
| 12 | 4 | 3 | 1 | −2/3 | −2/3 | −2/3 | −2/3 |
| 13 | 5 | 0 | 0 | 0 | 0 | 0 | 0 |
| 14 | 2 | 3 | 0 | −3/3 | −3/3 | −3/3 | −3/3 |
| 15 | 8 | 0 | 0 | 0 | 0 | 0 | 0 |
| 16 | 6 | 0 | 1 | +1/3 | +1/3 | +1/3 | +1/3 |

### Eight matched contrasts

Each pair combines a fact-bearing case and a one-message contrast. Counts
are out of six per pair. Each family has twelve trials per arm.

| Pair | Family | Cases | A | Each B |
| ---: | --- | --- | ---: | ---: |
| 1 | Request | 5, 8 | 3 | 3 |
| 2 | Request | 4, 14 | 6 | 0 |
| 3 | Replay | 1, 9 | 0 | 0 |
| 4 | Replay | 11, 12 | 6 | 2 |
| 5 | Cleanup | 7, 13 | 3 | 0 |
| 6 | Cleanup | 3, 16 | 0 | 2 |
| 7 | Quote | 2, 6 | 0 | 1 |
| 8 | Quote | 10, 15 | 0 | 1 |

| Local audit artifact under `artifacts/m14/m14-mock` | SHA-256 |
| --- | --- |
| plan.json | `fbed4561e8a7cf01244b9efb6aa9ffd83c380eb9a110c2cc6f0b5c530f51589e` |
| Canonical trial order | `2afeb7c5704f2fa61e8d975c775104ad7ed2fdfad94ec00b6d87b13aab639616` |
| reservations.jsonl | `3283cc840f53247886b001519cb53ce8a93aaa97432f0751ec7e1ddb4d6c0f8a` |
| trials.jsonl | `be123a1f39ec780207184bb8b938f1d11a5733a406e0dcc4665723d5761c7493` |
| export.jsonl | `dd535430cd9e476c33fe513ee0e1cebde5b0e605cbe6cf8ca9f68951dd2e3b6e` |

## Independent controls and reproduction

All commands below used CPython 3.12.16 in the prepared checkout and
returned 0. The two public M1 regression runs were executed by the lead. I checked
their assignment sets, all terminal keys, distinct investigation IDs,
matching physical calls and transcript steps, applied the frozen public
grader again and compared both normalized records for each case.

| Lane | Observed result |
| --- | --- |
| REG-base, REG-replay | 145/145 checks. Public 52/52 supported, 26/26 equal pairs on the original and final public replay. |
| REG-probe | M1.3 11/11 base and 8/8 optional offline methods. No hosted collector or provider needed. |
| Public M1.4 check | 83/83 distinct IDs across 10 producer, 35 view/navigation/selection including three budget controls, 9 reservation/sender, 17 SDK, 8 grader and 4 evaluator captures. |
| DATA | 9/9 including two rebuilds and rejection of missing, damaged, incomplete, rebound, duplicate, absent reference, twin and teaching-overlap mutations. |
| GRADE | 8/8 including +2/3 on two direct wins, three joint successes without direct credit after fallback, a false control pointer and a missing terminal. This is the same grader group as in the public checks. |
| RUN | 11/11 mutations of the real mock ledger rejected. Swapped order, missing arm, duplicate key, missing terminal, view, physical reads, verification reason alone, report alone, invented fallback, extra send and reused investigation. |

For C02 and C03, `view.py::CapturedSource.read` preserved a known zero
and a denied unknown total respectively. The original report confirmed
scoped absence only on C02. Neither released text, sent a request or
showed a pointer. Partial, wrong retry, out-of-scope child, foreign,
late and truncated evidence were also blocked before dispatch. Access
revocation before sending resulted in zero sends. Revocation after one
send cleared the displayed choice. The instruction test kept the untrusted
message in the view, sent once to a scripted responder and respected its
null. These are application controls and say nothing about live prompt
injection resistance.

For the separate teaching export, `navigation.py::navigate` can replace
a correct worker pointer with an existing but irrelevant gateway handle.
That passes the location check. `score.py::assess` rejects irrelevant
content independently. An unknown handle fails the location check and
can trigger visible, in-time fallback. A valid null clears the choice.
SDK controls also covered version mismatch and absence, unknown usage,
malformed and mixed payloads, duplicate fields, incomplete or multiple
candidates, timeout, refusal and redirect. The independent
`review_checks.py::sdk_controls` captured four real adapter requests
on an in-memory transport and compared their complete method, endpoint
and body. The frozen SDK and model IDs were checked separately from the
returned versions.

Reproduce with the lead's installed environments and completed ledgers.
Set `REFS` only in the evaluator shell to the retained reference file.
Keep it outside the checkout. Public checks do not need that file.
Use a fresh projection path because output creation is exclusive.

```sh
set -eu
clean_run() {
  env -i PATH=/opt/homebrew/bin:/usr/bin:/bin "$@"
}
py=.venv/bin/python
p=test.rp_analyzer_quality.evals
m=$p.experiments.m14
old=$p.experiments.m13
root=artifacts/m14
sha=06221bd26588863fcf03d4779c326347959caf29
clean_run "$py" -B -m "$p.checks"
clean_run "$py" -B -m unittest -q "$old.checks" "$old.review_r1"
clean_run artifacts/m13/.phoenix/bin/python -B -m unittest -q "$old.telemetry_checks" "$old.optional_review_r1"
clean_run "$py" -B -m "$m" check
clean_run "$py" -B -S -m "$m.review_checks" --input "$root/inputs.json" --key "$REFS"
clean_run "$py" -B -S -m "$m.score" --input "$root/inputs.json" --key "$REFS" \
  --mode baseline --candidate "$sha" --ledger "$root/m14-preflight/trials.jsonl"
clean_run "$py" -B -S -m "$m.score" --input "$root/inputs.json" --key "$REFS" \
  --mode mock --candidate "$sha" --ledger "$root/m14-mock/trials.jsonl" \
  --export "$root/m14-mock/export.jsonl"
```

The lead verified the external kit checksums before and after use. The
standalone serialization check passed on four profiles. Matrix self-test
accepted one and rejected eleven. The exported matrix passed 240 keys,
48 blocks, 192 mock sends and zero live sends. These checks have no scoring role.

### Teaching-only fault replay

The normal matrix requires a complete, all-OK mock run. Its strict audit
cannot grade live failures. I therefore injected faults separately on the
teaching export using the candidate SDK adapter. Two timeouts and one HTTP
503 preserved all three correct displays with zero direct credit. A fourth
mock POST returned a valid worker reference but revocation prevented display.
The following replay exited 0. All four handoffs are outside study counts.

```sh
env -i PATH=/opt/homebrew/bin:/usr/bin:/bin .venv/bin/python -B - <<'PY'
import httpx, json, time
from copy import deepcopy
from test.rp_analyzer_quality.evals.experiments.m14 import navigation_checks as f
from test.rp_analyzer_quality.evals.experiments.m14 import provider, score, navigation

row = f.examples()[0]
source, core = f.investigate_example(row)
original = deepcopy(core)
view, ids = f.build_view(source, core, row["question"], f.SECRET)
base = f.select(view)
assert ids[base] == 520
a, pairs, posts = score.assess(520, [520], "A"), [], []

def reply(request):
    posts.append(request.method)
    if fault == "TIMEOUT":
        raise httpx.ReadTimeout("offline")
    if fault == "TRANSPORT":
        return httpx.Response(503)
    part = {"text": json.dumps({"log_ref": base})}
    candidate = {"finishReason": "STOP", "content": {"role": "model", "parts": [part]}}
    return httpx.Response(200, json={"modelVersion": "gemini-3.8-flash", "candidates": [candidate]})

def propose(common, deadline):
    return provider.propose("B1", common, deadline, wire=httpx.MockTransport(reply))

for fault in ("TIMEOUT", "TRANSPORT", "TIMEOUT", "OK"):
    access = iter([True, fault != "OK"])
    nav = navigation.navigate(view, base, core, time.monotonic()+10, lambda: next(access), propose)
    p = nav["proposal"]
    assert (p["status"], p["mock_sends"], p["live_sends"]) == (fault, 1, 0)
    assert core == original and nav["proposal_actions"] == 1
    if fault != "OK":
        assert nav["origin"] == "fallback" and nav["pointer"] == base
        pairs.append((a, score.assess(ids[nav["pointer"]], [520], nav["origin"])))
assert score.compare(pairs)["both"] == 3 and all(b.fallback and not b.direct for _, b in pairs)
assert posts == ["POST"]*4 and p["log_ref"] == base and nav["reason"] == "revoked"
assert nav["origin"] == "withheld" and nav["pointer"] is None
PY
```

Reference loss blocks grading even when the public corpus can be rebuilt.
Mock reservations remain charged after interruption or restart. A stopped
arm is recorded in process memory. Existing run directories cannot be
resumed through the CLI. A future sender must enforce a single approved
manifest and durable stop decisions across launches. No approval, spend,
M1 acceptance, production readiness, provider equivalence, root-cause
improvement or M2 decision follows from this exercise.

Signed · `m14_eval` · Independent Evaluation Agent · first-line offline evidence only.
