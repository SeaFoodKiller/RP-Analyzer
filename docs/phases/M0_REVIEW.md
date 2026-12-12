# M0 · Second-line feasibility review

**Disposition · Conditional recommendation for offline M1 only** · 2026-12-12 · Owner decision pending.

Reviewed [1170b2c](https://github.com/SeaFoodKiller/RP-Analyzer/commit/1170b2c70acc3742c06fd8c3e8a297d09be80447), a direct child of [cbdb5cd](https://github.com/SeaFoodKiller/RP-Analyzer/commit/cbdb5cd9b5aacf040d1fec5fb1ca7889c1290f53). The candidate remains on `m0/technical-feasibility`. This review does not merge it or authorize a release.

[Handoff](https://github.com/SeaFoodKiller/RP-Analyzer/blob/1170b2c70acc3742c06fd8c3e8a297d09be80447/docs/phases/M0_HANDOFF.md) · [Compatibility matrix](https://github.com/SeaFoodKiller/RP-Analyzer/blob/1170b2c70acc3742c06fd8c3e8a297d09be80447/docs/phases/M0_COMPATIBILITY.md) · [Public controls](https://github.com/SeaFoodKiller/RP-Analyzer/blob/1170b2c70acc3742c06fd8c3e8a297d09be80447/test/rp_analyzer_quality/contract/M0_CASES.md) · [Mac build record](https://github.com/SeaFoodKiller/RP-Analyzer/blob/1170b2c70acc3742c06fd8c3e8a297d09be80447/labs/m0/packaging/BUILD.md)

## Decision against the exit criteria

| Criterion | Finding | Decision |
| --- | --- | --- |
| Reconstruct a failing attempt without mixing retries | The synthetic public fixture binds 101 → step 111 → log 521 despite final pass 102 and same-name case 103. Denied, partial, timeout and complete empty are distinct in the evidence probe. | Sufficient to start limited offline work. Require the additional guards below before reuse. |
| Independently challenge the evidence | 23 public replay checks and two arithmetic examples. R01–R07 are manual controls. The arithmetic examples do not invoke a diagnosing application. | Sufficient for feasibility. No blind evaluation or agent success rate. |
| Reproducible offline graph | First line reports fresh Mac arm64 installs, a network-denied graph twice and a missing-package control. The lock and manifest checks are consistent. | Accept the recorded Mac evidence for this target only. The reviewer could not rerun macOS sandboxing on Linux. |
| Complete scope accounting | All seven categories have observations or retest conditions. The 47 rows comprise 27 Verified, 6 Failed, 3 Unavailable and 11 Untested. | Sufficient inventory. The counts are capabilities with different scopes, never a pass rate. |

Recommend accepting the feasibility evidence for planning and building an offline M1 slice after owner sign-off. Keep the M0 labs isolated. Do not reuse their validation or fake read path as application code. M1 acceptance, live pilot readiness and model enablement remain open. No live result needs financial fields to establish retrieval feasibility. The arithmetic example demonstrates only a toy calculation and deterministic graph execution.

## Findings that change the next phases

| Priority and owner | Reproduced finding | Required action and retest |
| --- | --- | --- |
| High · M1 tool execution | [Fake probe](https://github.com/SeaFoodKiller/RP-Analyzer/blob/1170b2c70acc3742c06fd8c3e8a297d09be80447/labs/m0/fake_model.py#L80) returns success and reads once with `read.outcome=denied` while stale rows remain. It also accepts a step on a different launch and a future observation. | Treat the fake as a scripted protocol test only. Check scope, permission, outcome and cutoff before releasing any row. Denied reads must deliver no data to a model. Test these mutations against the M1 executor. |
| High · M1 verification | [Evidence replay](https://github.com/SeaFoodKiller/RP-Analyzer/blob/1170b2c70acc3742c06fd8c3e8a297d09be80447/labs/m0/evidence.py#L96) accepts two blank assertion IDs. Two null snapshot references still yield agreement. | Require nonblank, well-typed identifiers before equality. A missing assertion ID invalidates binding. A missing reference snapshot withholds B while retaining independently valid A. |
| High · M2 integration | The pinned BFF cannot directly address the prior attempt. The inspector omits child logs and the decisive 21st row. Five upstream conditions collapse to an empty list. | Use direct authorized RP reads for attempt and log coverage. Verify descendants and completeness. Reserve BFF excerpts for navigation until a stronger contract is demonstrated. |
| High · M3 model integration | First line reports zero Gemini requests, no internal model trial and lost explicit IDs in local adapter conversion. | Retain application-owned call correlation. Test wrong or missing IDs and concurrent ordering over the approved provider path before enabling it. Local serialization is insufficient. |
| Medium · quality lead | At this revision root `unittest discover` found zero checks. The documented explicit discovery found 38. All use public data or scripted examples. The live probe pins one case inside a ten-launch window. | Explicitly collect required groups and demand nonzero counts. Use the [data production workflow](../evaluation/TEST_DATA_PRODUCER.md) for reproducible offline suites and a separately authorized live sample. |
| Medium · operator | The handoff describes secrets in a locally edited tracked example and a globally privileged viewer. | Keep local settings in ignored configuration or a secret manager. Check staged paths before publishing. Verify a restricted reader separately. No secret value was required for this review. |

## Independent reproduction

The second line inspected the 19 changed files and matched the candidate Git tree `c2d323717f29300e6c7a5ad8f43fb91bdb1e55ee`. On Linux x86_64, CPython 3.12.16 and uv 0.13.13, the commands below worked from that revision. The 38 checks comprise 5 evidence, 8 fake and 25 independent public controls with zero skips. The 12 fake scenarios are also exercised by tests. Do not add them to the test count.

```sh
python3 -B -S -m unittest discover -s test/rp_analyzer_quality/contract -p 'test_m0_*.py' -v
python3 -B -S labs/m0/evidence.py
python3 -B -S labs/m0/fake_model.py
uv lock --check --offline --no-python-downloads
uv build --wheel --offline --no-python-downloads --out-dir artifacts/m0/review-wheel
```

The fixture, replay source, public case document and lock digests matched the handoff. The 48 manifest entries have distinct names and hashes. All 26 locked runtime pins matched the root lock. This checks manifests. It cannot attest the unavailable Mac wheel files.

For the BFF control, the reviewer checked the nine source blobs at [bfdc56b](https://github.com/SeaFoodKiller/rp-portfolio-dashboard/tree/bfdc56bf98742b8db0dc898397c8cdbb9f0c4c69) against Git hashes. An isolated replay of [the submitted assertions](https://github.com/SeaFoodKiller/RP-Analyzer/blob/1170b2c70acc3742c06fd8c3e8a297d09be80447/labs/m0/bff.cjs) used Node 24.24.0 built-in TypeScript transformation and local module resolution in place of the Mac compiler step. The prior ID returned 404, the request selected leaf 102 with size 20 and the excerpt omitted row 521. Empty, missing page, network error, forbidden and timeout all yielded `[]`. Unauthorized and aborted propagated. This validates the pinned method with stubbed upstream responses only.

### Reproduce the additional counterexamples

Run on the exact candidate. Each mutation starts with fresh synthetic data. These assertions document observed failures of the guards. In M1 invert the unsafe expectations.

```python
from labs.m0.evidence import load_fixture, replay
from labs.m0.fake_model import probe

for change in ("denied", "other_launch", "late"):
    data = load_fixture()
    if change == "denied":
        data["read"]["outcome"] = "denied"
    elif change == "other_launch":
        data["items"][-1]["launchId"] = 62
    else:
        data["logs"][-1]["time"] = "2026-12-02T10:00:29Z"
    assert replay(data)["status"] != "complete"
    result = probe("round_trip", data)
    assert result["reads"] == 1 and result["failure"] is None

data = load_fixture()
data["target"]["assertionId"] = data["logs"][-1]["assertion"]["id"] = ""
assert replay(data)["status"] == "complete"
data = load_fixture()
data["target"]["snapshot"] = data["rule"]["snapshot"] = None
assert replay(data)["agreement"] is True
```

## Follow-up checks on dev

The [data producer brief and commands](../evaluation/TEST_DATA_PRODUCER.md#public-starter-pack) are a separate follow-up to this review. They do not change the candidate or its score. On a fresh export of the proposed dev tree, 7 unit tests and 6 input contract tests passed. Removing the shared data and plan directories still allowed all 7 unit tests to run. Two clean regenerations of the six public cases produced the pinned SHA-256. Missing files, empty or changed data, duplicate IDs, a public plan presented as protected and incomplete dummy references all blocked their affected checks. No hidden score was computed.

A disposable compatibility run with both sets of test files discovered 51 tests and passed them all. This was a local compatibility check only. The candidate has 38 checks and the separate dev update has 13. No quality files appeared in the built application wheel.

## Limits and handoff

The Mac RP and BFF observations, explicit provider ID loss, restricted networking and Mac installs are first-line evidence. The second line had no Mac session, private receipts, internal provider or target site. No live request or RP change was made during review. Retain those distinctions on rerun.

Before M2 obtain a non-admin identity, authorized nested-step and retry data, page coverage and site build evidence. Before any protected score establish separate evaluator custody and evidence of isolation. Before M3 require provider-specific trials. These limitations restrict the relevant claims and do not prevent public offline development.

**Owner disposition · Pending.** Record the reviewed SHA, decision, date, scope and exceptions per the [roadmap](README.md#handoff-and-review).
