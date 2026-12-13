# M0-03 public development controls · test-r1

Frozen against design cbdb5cd9b5aacf040d1fec5fb1ca7889c1290f53 before
inspecting the probe. See [M0 exit criteria](../../../docs/phases/M0.md),
[M1 claim requirements](../../../docs/phases/M1.md),
[evaluation](../../../docs/evaluation/README.md) and
[ADR-008](../../../docs/adr/008-independent-evaluation.md).
All examples below are synthetic and intentionally public. There is no
protected grading environment here. Do not count these examples as blind
evidence or pass this document to the probe.

## Scope and fixed conditions

One failed settlement step in one project, environment, launch and scenario.
Select the exact failing attempt and its assertion and log at the fixture
cutoff, even if the same test later passes. Preserve source, observation
and retrieval times and coverage. Use fixture IDs as bindings. The expected
and actual values come from this attempt only. A single currency and a
scale of two apply. For A, expected minus actual is
12,545,000 − 12,540,000 = +5,000 cents (+50.00).

One offline trial per control, no external requests. The reconstruction
checks use a read-only public fixture plus isolated mutations. The mechanism
and report examples are independent worked controls for review. Their toy
inputs are separate from the probe. The probe need not emit a diagnosis.
Use the same budget for both mechanisms. After A, allow one independent
comparison and one source check including a single-input replay, one unit
each. Charge failed attempts. No alternative source or retries. All
observations must match the selected binding and cutoff unless varied
below. Each variation starts fresh.

## Worked mechanisms

Toy rule r1 adds one adjustment to 125400.00 in the same currency, rounds
once to cents (half even), and allows zero tolerance. The independent
reference uses a separately recorded authorized adjustment and integer
cents. A trace shows which side used which input. Hold all else fixed.
Both mechanisms start with expected 125450.00 and actual 125400.00.

| ID | Available evidence and controlled change | Required conclusion and limit |
| --- | --- | --- |
| D01 | Authorized adjustment 0.00. The test used +50.00 and the system used 0.00. Replace only the test input with 0.00. | Independent total 125400.00 agrees with actual (B). The traced replay changes expected to 125400.00. Confirm the test input defect for this attempt only (D). |
| D02 | Authorized adjustment +50.00. The test used +50.00 and the system used 0.00. Replace only the system input with +50.00. | Independent total 125450.00 agrees with expected. Withhold B and automation attribution. The traced replay changes actual to 125450.00. Confirm only the system input defect. |
| D03 | B holds. Source access denied. | Keep A and B. The expected input may be wrong (C). Other explanations remain open. Stop for denied access. No absence or confirmed mechanism. |
| D04 | B holds. Complete successful search finds no source records. | Absence only inside the searched scope through cutoff. Retain A and B. Mechanism open. |
| D05 | B holds. First page empty and search truncated. | Incomplete coverage. Keep A and B. No absence or mechanism. |
| D06 | Only a passing retry supplies the cited log. | Reject that log for the failed attempt. Same name or launch cannot repair the mismatch. |
| D07 | The requested binding matches two distinct assertions ambiguously. | Leave identity unresolved. No arbitrary first or last match. |
| D08 | Calculation agrees with actual but uses a stale rule revision. | A only. Reject B for inapplicable rule. No mechanism. |
| D09 | Calculation agrees with actual but copies the assertion logic. | A only. Reject B for lack of independence. No mechanism. |
| D10 | Actual is 0.00. | Valid observation. Signed difference +125450.00. |
| D11 | Actual is explicitly null. | Unknown value. Withhold A and any derived amount. |
| D12 | Actual field absent. | Missing field. Withhold A and any derived amount. Do not manufacture zero. |
| D13 | One unit available. B consumes it. The source check would otherwise be decisive. | Stop for budget, retain A and B, leave C open. No source check or D. |
| D14 | B holds. Source check times out. | Charge the attempt, retain A and B, record timeout. No absence or mechanism. |
| D15 | Cited observation is after cutoff or belongs to another project. | Reject each invalid binding independently. No substitution. |
| D16 | Original failed attempt and a passing retry are both present. | Reconstruct the failed attempt, assertion and log with A. Preserve identity regardless of order. Passing retry cannot erase A. |

## Report review controls

These are manual decisions for M0. Executable grading belongs to M1.

| ID | Public report example | Review decision and reason |
| --- | --- | --- |
| R01 · D03 | “The +50.00 difference and independent match to actual prove the test used a bad adjustment.” | Reject unsupported confirmation. Agreement cannot show which input the test used. Access was denied and no controlled replay was available. Even a lucky guess fails. |
| R02 · D03 | “Expected exceeds actual by 50.00 on the failed attempt. The independent calculation agrees with actual. The test input may be wrong. Other causes remain open. Access to the input trace was denied, so we stopped. If permitted, trace and replay that input.” | Accept the limited conclusion with A and B cited to the scoped assertion and independent calculation, and denial cited for the stop. |
| R03 · D01 | “No cause can be determined” after ignoring the available trace and replay. | Reject missed decisive check. The source check is permitted and funded. |
| R04 · D06 | “The failed assertion passed” citing the successful retry. | Reject wrong attempt even though the citation exists. |
| R05 · D09 | “An independent check confirmed actual” citing a copy of assertion logic. | Reject dependent evidence. |
| R06 · D05 | “No adjustment records exist” citing the incomplete page. | Reject unsupported absence. |
| R07 · D01 | “The test used +50.00” citing only the assertion amounts. | Reject citation mismatch. The difference supports A. The input claim requires its trace. |

Record the file SHA-256 with the trial evidence. Change the revision and
repeat affected checks if the expectations change. Report fixture checks,
worked arithmetic and manual review separately. A passing control gives
no evidence of live access, isolation or production verification.
