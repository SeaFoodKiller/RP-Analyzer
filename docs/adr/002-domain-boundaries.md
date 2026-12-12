# ADR-002 · Domain packs and project profiles

**Status · Draft** · [Decision index](README.md) · [M4](../phases/M4.md)

## Context and proposal

A settlement calculation varies by rule and product. Scope, identity, budget and publication checks apply across domains. Keep common contracts in the core, reusable procedures in shared skills, domain logic in versioned packs and deployment-specific bindings in project profiles. Resolve only permitted capabilities and pin their versions at admission.

## Alternatives and consequences

Project-specific branches in the graph are quick for one fixture but risk inconsistent enforcement. A general plugin system adds packaging and compatibility work before reuse is demonstrated. Start with explicit Python modules and simple configuration. The cost is maintaining small, versioned contracts and testing each binding.

## Validation and reconsideration

Use a synthetic clearing check in [M1](../phases/M1.md). Then require a second project's profile-only change and a second domain without a domain branch in the core. Show that colliding identifiers cannot cross projects. If a new domain needs a missing general concept, document it and replay existing packs before changing the contract.
