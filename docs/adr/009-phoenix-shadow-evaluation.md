# ADR-009 · Phoenix during development and a configurable shadow judge

**Status · Draft** · [Decision index](README.md) · [Independent evaluation](008-independent-evaluation.md) · [M2 protocol](../evaluation/M2_PHOENIX.md)

## Context

The [M1.3 probe](../phases/M1_3_R1_HANDOFF.md) established that a local collector could receive selected spans. A reviewer still needs a way to follow an investigation, compare versions and diagnose disagreement with a grader. M2 must support both local development on synthetic data and a company environment without external model access.

## Proposal

Use Phoenix throughout M2 development for traces, datasets, experiments and reviewer annotations. Reuse native instrumentation and evaluation adapters when they meet the disclosure contract. Require a real demonstration and a failure control. Keep investigation, recovery and independent code scoring usable with collection disabled.

Run a configurable LLM judge in the quality job after a candidate submits a report. Start with a local public Gemini experiment. Support a separately configured internal endpoint without external fallback. Keep the model that grades a report independent of any future model that proposes a diagnosis. Separate application data, quality credentials and evaluator references.

## Alternatives and consequences

Local result files alone support replay but make comparative inspection harder. Requiring an online collector to verify claims makes a collector outage a business outage. Giving an uncalibrated model a casting vote risks rewarding plausible errors. A shadow score preserves disagreement for review while code enforces evidence rules. The team takes on maintenance of redaction, data split controls, provider compatibility and a small human-labeled calibration set.

## Evidence and reconsideration

Demonstrate a real trace, a versioned experiment, independent scores and a reviewer annotation. Probe lost exports, leaked fields, wrong endpoints and judge failures. Compare model judgments with independent human labels including correct abstention and unsupported certainty. Preserve negative results.

Disable the affected exporter or judge if it discloses data or changes a business decision. Keep authoritative records and rerun the deterministic controls. Any proposal to make a judge decisive requires a new review of target-specific evidence, error thresholds, ownership and rollback. M3 evaluates a separate question about model-assisted investigation.
