"""Resolve applicable skills separately from the deterministic routing policy."""

from dataclasses import dataclass

from rp_analyzer_agent.contracts import (
    AMOUNT_RULE, VERSION, Budget, EvidenceSource, Investigation, Operation, Route, Step,
)
from rp_analyzer_agent.shared.skills.attempts import valid_request

from .verification import verified_binding


@dataclass(frozen=True)
class Skill:
    """The operation names its read handler. Each check costs one action."""

    id: str
    operation: Operation
    target: int
    prerequisite: str
    expected: str
    cost: int = 1
    version: str = VERSION

    def matches(self, route: Route) -> bool:
        return (
            self.id == route["skill"] and self.version == route["version"]
            and self.operation == route.get("operation") and self.target == route.get("itemId")
        )


def applicable_checks(state: Investigation, *, source: EvidenceSource | None = None) -> list[Skill]:
    """One explicit prerequisite per handler. Never probe availability by reading."""
    request, steps = state["request"], state["steps"]
    target = request["attemptId"]
    if not steps:
        return [Skill("bind_failed_attempt", "items", target, "scope", "attempt")]
    facts = {d["claimId"] for d in state["decisions"] if d["disposition"] == "verified"}
    if "attempt_failed" not in facts:
        return []
    binding = verified_binding(state, source=source)
    if not binding.support:
        return []
    searched = {step["itemId"] for step in steps if step.get("operation") == "logs"}
    checks = [
        Skill("read_attempt_logs", "logs", item, "attempt_failed", "assertion")
        for item in binding.targets if item not in searched or state.get("repeat")
    ]
    if request.get("rule") == AMOUNT_RULE:
        tried = {step["operation"] for step in steps}
        if "amount_difference" in facts and "reference" not in tried:
            checks.append(Skill("compare_reference", "reference", target, "amount_difference", "comparison"))
        if "reference_agreement" in facts and "trace" not in tried:
            checks.append(Skill("trace_input", "trace", target, "reference_agreement", "mechanism"))
    return checks


def resolve_checks(state: Investigation, source: EvidenceSource) -> tuple[list[Skill], list[str]]:
    if not valid_request(state["request"], source):
        return [], ["invalid_scope"]
    checks = applicable_checks(state, source=source)
    permitted = [check for check in checks if source.permitted(check.operation) is True]
    return permitted, ["denied"] if len(checks) != len(permitted) else []


def select_next_check(
    checks: list[Skill], gaps: list[str], remaining: Budget, *, tried: list[Step] | None = None,
) -> Route:
    """Only novel checks can change a judgment at the pinned evidence revision."""
    route = Route(action="stop", mode="deterministic", policy=VERSION, version=VERSION,
                  skill=None, reason="complete", missing=gaps)
    for barrier in ("invalid_scope", "invalid_binding", "conflict", "budget_exhausted"):
        if barrier in gaps:
            return route | {"reason": barrier}
    if not checks:
        for gap in ("denied", "timeout", "unavailable", "partial", "invalid"):
            if gap in gaps:
                return route | {"reason": gap}
        if gaps:
            return route | {"reason": "evidence_gap"}
        return route if tried else route | {"reason": "no_skill"}

    novel = [check for check in checks if not any(check.matches(step) for step in tried or ())]
    if not novel:
        return route | {"reason": "repeated_check"}
    choice = novel[0] if len(novel) == 1 else min(novel, key=lambda c: (c.cost, c.id, c.target))
    if remaining["actions"] < 1 or remaining["reads"] < choice.cost:
        return route | {"reason": "budget_exhausted", "missing": [choice.expected]}
    return route | dict(action="run", reason="obtain_" + choice.expected, skill=choice.id,
                        version=choice.version, operation=choice.operation, itemId=choice.target,
                        missing=[choice.expected])
