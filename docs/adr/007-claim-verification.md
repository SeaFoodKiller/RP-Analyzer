# ADR-007 · Claim-level verification

**Status · Draft** · [Decision index](README.md) · [M1 examples](../phases/M1.md#claim-verification-and-fixture-design)

## Context and proposal

A failed assertion can establish a difference, while a separate calculation supports agreement with the system. Neither establishes how the test obtained its expected value. Verify each claim's subject, provenance, applicability, supporting evidence, contrary evidence and required mechanism. Limit report text to verified statements, explicitly open hypotheses and unresolved gaps. Record any next action separately.

## Alternatives and consequences

A single confidence label or citation-presence check cannot express mixed evidence strength. Requiring a complete root cause for every report discards useful verified facts. Per-claim checks require domain validators, careful report generation and re-evaluation on conflicting evidence. Preserve the reason for every rejected or withheld assertion.

## Validation and reconsideration

Hold the observed difference fixed. Vary the provenance of the expectation, the system input, the attempt and the availability of a decisive check. Require a stronger conclusion only with stronger applicable evidence. If a new claim type cannot be checked, leave it unverified until domain review defines its evidence requirements and the independent suite covers it.
