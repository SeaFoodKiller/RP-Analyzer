# ADR-008 · Independent evaluation

**Status · Draft** · [Decision index](README.md) · [Evaluation protocol](../evaluation/README.md)

## Context and proposal

Unit tests can establish that a component follows its contract. The project also needs to know whether the whole investigation reached the strongest defensible conclusion. Keep quality assets in [test/rp_analyzer_quality](../../test/rp_analyzer_quality/), outside the production package. Protect hidden tasks, labels and reference calculations in a separate evaluation environment. Grade proposals, verification decisions and published reports independently.

A dedicated [Test Data Producer Agent](../evaluation/TEST_DATA_PRODUCER.md) constructs repeatable inputs independently of implementation. A different evaluator sets the required inventory, qualifies case meaning and owns the hidden references. Freeze and admit inputs before a scored run. This separates failures in data delivery from failures to investigate an intentionally incomplete case.

## Alternatives and consequences

Reusing production validators as graders can reproduce the same defect. Self-grading by the investigating model can reward a plausible unsupported answer. Independent cases and controls require additional curation and may need blinded human adjudication. A directory boundary alone provides no protection against a candidate that can inspect a checkout.

## Validation and reconsideration

Prove that the application cannot read the protected material. Challenge graders with unsupported correct guesses, overcautious abstention, wrong attempts and incomplete reads. Replay matched trials after any grader, provider or fixture change. Revisit physical repository separation if release packaging, ownership or access requirements cannot be met with the current layout.

Engineering reference — [Demystifying evals for AI agents](https://www.anthropic.com/research/demystifying-evals-for-ai-agents).
