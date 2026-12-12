# Software tests and independent evaluation

See the [independent evaluation diagram](../architecture/README.md#independent-evaluation) for the boundary between candidate runs and grading.

All paths below are relative to [test/rp_analyzer_quality](../../test/rp_analyzer_quality/). This is a layout for future work. No automated investigation suite has been implemented yet.

| Location | Question |
| --- | --- |
| `unit/` | Do the router, claim validators and graders enforce their individual contracts? |
| `contract/` | Can the adapters interpret expected API responses and failures? |
| `integration/` | Do approved real providers, databases and recovery mechanisms work together? |
| `system/` | Does a scripted full investigation preserve scope, permissions and claim status? |
| `support/` | Which deterministic fakes and fixtures can tests share? |
| `evals/` | Given the available evidence, does the system reach the strongest defensible conclusion? |
| `reporting/` | How are results summarized and optionally reported to a dedicated quality project? |

Use `evals/datasets/dev/` for public synthetic examples. Keep hidden cases and reference answers in a separate protected environment. The candidate sees anonymous tasks and authorized tool results. The grader receives the submitted report plus independent references. Test the grader against deliberately incorrect reports.

Record the actual cause separately from the conclusion supported by the available evidence. Guessing a hidden cause and missing an available decisive check are different errors. Score the agent proposal, the application's verification decision and the delivered report separately.

Use separate regression and capability suites. Compare candidates against the same frozen inputs and budgets. Record failures, incomplete trials, cost, time and version identifiers. Exclude quality launches from business metrics and investigation triggers.
