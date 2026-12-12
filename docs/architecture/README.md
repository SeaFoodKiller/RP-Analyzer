# Architecture map · v0.4

This map describes target responsibilities. Directory markers reserve locations and carry no runtime behavior.

| Application area | Responsibility |
| --- | --- |
| `contracts/` | Investigation scope, typed evidence, claims and result schemas |
| `investigation/` | A single LangGraph workflow, candidate selection, context building, verification and reporting |
| `shared/skills/regression/` | Reusable investigation methods and reviewed instructions |
| `domains/clearing/skills/settlement/` | Domain-specific checks and applicable rule bindings |
| `adapters/models/` | Local Gemini and approved internal provider integrations |
| `adapters/reportportal/` | Read-only evidence retrieval and normalization |
| `adapters/persistence/` | Graph checkpoints, investigation records and result storage |

## Investigation policy

Build the simplest workflow that can answer the requested question. Select a plan with a deterministic decision function. Use a bounded agent only where evaluation shows additional value. Decide separately whether to maintain explicit hypotheses across steps.

The capability resolver filters methods by applicability and permission. The context builder assembles the evidence needed for the current step, including contradictory evidence. Each tool call is subject to current resource permissions and remaining budget.

## Example of a decision boundary

If a valid, independently computed amount agrees with the observed output, report the agreement for that attempt. An error in the expected value remains a hypothesis until its origin is verified. Continue only when an authorized check can distinguish explanations within budget. Retain verified facts when the investigation stops.

Separate recovery checkpoints, published results and review history. Capture minimal evidence references and change history from the start. Cross-investigation recall and automated improvement remain separate evaluation questions.
