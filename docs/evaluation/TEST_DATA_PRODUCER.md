# Test Data Producer Agent

**Role · First line, independent of implementation and grading** · [Evaluation protocol](README.md) · [Roadmap](../phases/README.md)

Assign this role at the start of **every** M1–M4 task set and research study that requires cases. A dedicated workbench agent owns inputs. The implementation agent owns the candidate. A different independent test or evaluation agent owns case requirements, reference answers, grading and rejection of unsuitable inputs. These are development roles outside the runtime.

## Work order for Codex or Antigravity

> Act as the Test Data Producer Agent for the assigned milestone. Read its HLD, the approved case inventory and this role card. Work from the evidence contract before looking at candidate output. Return deterministic, scoped input data, a replay command, version and digest, source permissions, coverage counts and outstanding gaps. Reuse a compatible pack only after rechecking its coverage. Keep labels and grader logic out of candidate inputs. Never derive ground truth from the implementation or change a case to make a run pass. Request precise authorization before any live write. If one environment is unavailable, keep the independent offline lanes runnable and report the exact blocked claim. Hand the result to an independent tester for admission.

The lead may parallelize the remaining work. Give this agent its own context and owned paths. If the workbench cannot isolate a subagent, use a separate human or agent session. Record any missing independence. A different chat on a shared filesystem alone cannot protect hidden answers.

## M2 assignment

Start [M2-DATA](../phases/M2_TASKS.md#m2-data-independent-inputs) alongside the runtime probe. Deliver separate recovery sequences, an authorized RP readback and synthetic judge examples. Keep related variants together when splitting the [calibration set](M2_PHOENIX.md#judge-calibration). The evaluator obtains independent human labels before scoring. A reviewer can turn a trace into a proposed regression case by supplying a sanitized failure description. Rebuild it with synthetic inputs and admit the new revision before reuse.

## Before a scored run

1. **Architect and evaluator** freeze the capability, case families, required IDs or strata, minimum counts, splits, sources, cost limits, trial repetitions, exclusions and acceptance criteria. Identify deliberately incomplete cases. Record a target for each required family before looking at results. Unit tests can use owned, tiny inline examples.
2. **Data producer** builds the inputs, pins the generator and seed if applicable, and records a case-to-source map outside the candidate view. Supply a clean-checkout command that recreates the approved public revision. For restricted cases use the authorized store, version, retention and regeneration owner. Record the native ID mapping after a live readback.
3. **Independent tester** reconstructs the relevant facts from source evidence and checks family coverage, identity, provenance, deliberate gaps and complete counterparts. Compare against independent calculations or a domain reviewer. Review the frozen manifest separately from the generator. Maintain private rubrics under separate credentials.
4. **Execution lead** runs inventory checks and semantic tests before any scored run. Freeze the same admitted bytes across all arms. Provide only the current task and permitted reads to a fresh candidate. Record the tested revision, plan hash, input hash, required and available counts and independent receipt.
5. **Evaluator** reconciles the planned trial ledger against actual attempts. Report started, completed, failed, timed out, skipped, missing and excluded separately. Incomplete assigned trials remain visible. A missing required family, empty suite or missing reference blocks the affected score. The architect checks these receipts before recommending acceptance.

## Availability and recovery

| Condition | Response |
| --- | --- |
| Public bundle absent | Rebuild from the pinned generator and verify the original digest. Never invent substitute data during scoring. |
| Corrupt, truncated or changed artifact | Quarantine the affected copy. Restore the exact version or issue a new reviewed plan and rerun all affected arms. |
| Designed missing evidence | A complete case can intentionally contain a denied read, a missing field or a partial page. Keep the case and independently grade the appropriate limits. |
| Missing case, required field outside the design, empty fixture or missing private rubric | Mark the affected lane `DATA_BLOCKED`. Assign repair to the producer or evaluator, record the retest command and keep unrelated lanes running. |
| Missing live identity, stale launch or unavailable provider | Record the environment gap. Use authorized replay for offline coverage. Preserve the live gate and its original scope. |
| Production example cannot be shared | Have the producer create a synthetic equivalent for public development. Keep the protected original and its answers in the approved environment. |

## Public starter pack

[Generator](../../test/rp_analyzer_quality/evals/datasets/dev/shared/make_attempts.py) · [Frozen inventory](../../test/rp_analyzer_quality/evals/suites/attempts-v1.json) · [Semantic checks](../../test/rp_analyzer_quality/contract/test_attempt_inputs.py) · [Inventory tests](../../test/rp_analyzer_quality/unit/test_readiness.py)

Run from a clean checkout with Python 3.12. No RP, credentials, provider, package install or other checkout is required.

```sh
python3 -B -S -m test.rp_analyzer_quality.evals.readiness prepare
python3 -B -S -m test.rp_analyzer_quality.evals.readiness verify
python3 -B -S -m unittest test.rp_analyzer_quality.unit.test_readiness test.rp_analyzer_quality.contract.test_attempt_inputs -v
```

`prepare` materializes a missing `artifacts/quality/attempts-v1.json` under the ignored output directory. It refuses to overwrite drift. `verify` reads the stored bundle. Both commands return `INVENTORY_OK split=dev cases=6 scored=0` on success. Missing, empty, duplicate, extra, malformed or changed inputs fail with exit 2. Run the independent contract tests as well. A digest alone cannot establish the meaning of the cases.

| Public case | Capability present in the input |
| --- | --- |
| C01 | Failed attempt with child-owned status assertion, passing retry and a same-name decoy |
| C02 and C03 | Two failures, original detail missing launch ID, same empty log array from a complete read versus a denied read |
| C04 and C05 | Same first 20 rows, truncated versus complete second page with the decisive row |
| C06 | Two conflicting final items claim the same prior attempt |

The six inputs exercise data delivery and case semantics. They supply neither a complete M1 suite nor protected evaluation. Downstream suites add their phase-specific cases. Use a new immutable suite ID and review any changed hash. Do not replace a production prerequisite with a public case.

## Protected inventory protocol

For this JSON format the trusted plan contains `suite`, `split`, a unique nonempty `case_ids` list and `inputs_sha256` over exact UTF-8 file bytes. Each input has only `case_id`, `request` and `evidence`. A protected plan additionally pins `references_sha256`. Each private record has a matching `case_id` and a nonempty `rubric` object. Verify on the evaluator side only, against a plan independently approved before the run.

```sh
python3 -B -S -m test.rp_analyzer_quality.evals.readiness verify --split protected \
  --plan "$PRIVATE_PLAN" --inputs "$PRIVATE_INPUTS" --references "$PRIVATE_REFERENCES"
```

The [checker](../../test/rp_analyzer_quality/evals/readiness.py) rejects a dev plan for a protected run, missing references, mismatched IDs and changed bytes. It does not certify semantic correctness, hidden-label isolation, absence of nested leakage or independence. Verify candidate access restrictions, remove case IDs or remap them to random per-run handles and test for label leakage before scoring. Never mount the grader, raw answer files or other cases in the candidate process.

## Live data provisioning

A source project and a writer are separate decisions. First inspect an authorized existing sample. If insufficient, deliver an offline manifest and a precise request for a designated synthetic project, allowed record types, counts, expiry and cleanup owner. With explicit write authorization only, use a separate producer identity, unique run marker, bounded idempotent creation and readback of actual IDs, counts, retries, step ownership and log coverage. Reject an incomplete seed before evaluation. The Analyzer stays read-only. No implicit cleanup, membership changes, project creation or writes to a business project.
