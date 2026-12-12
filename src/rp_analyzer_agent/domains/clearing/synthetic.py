"""Opt-in controlled experiment. This rule has no exchange applicability."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP, localcontext
from re import fullmatch

from rp_analyzer_agent.contracts import AMOUNT_RULE, Evidence, Request
from rp_analyzer_agent.shared.skills.attempts import (
    assertion_matches_request, identifier, item_id, utc_time,
)


@dataclass(frozen=True)
class AmountReview:
    observation: dict | None = None
    agreement: dict | None = None
    mechanism: dict | None = None
    gaps: tuple[str, ...] = ()


def decimal_value(text: object) -> Decimal | None:
    # Bound precision before arithmetic. No binary floats, non-finite values or exponents.
    if isinstance(text, str) and fullmatch(r"[+-]?[0-9]{1,24}(?:\.[0-9]{1,12})?", text):
        return Decimal(text)
    return None


def calculate(quantity: Decimal, unit: Decimal) -> Decimal:
    with localcontext() as context:
        context.prec = 80
        return (quantity * unit).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def observe_difference(request: Request, assertion: dict) -> AmountReview:
    if request.get("rule") != AMOUNT_RULE or not assertion_matches_request(request, assertion):
        return AmountReview(gaps=("invalid_assertion",))
    currency = assertion.get("currency")
    if not isinstance(currency, str) or not fullmatch("[A-Z]{3}", currency):
        return AmountReview(gaps=("invalid_currency",))
    for field in ("expected", "actual"):
        if field not in assertion:
            return AmountReview(gaps=(f"missing_{field}",))
        if assertion[field] is None:
            return AmountReview(gaps=(f"null_{field}",))
    expected, actual = decimal_value(assertion["expected"]), decimal_value(assertion["actual"])
    if expected is None or actual is None:
        return AmountReview(gaps=("invalid_amount",))
    with localcontext() as context:
        context.prec = 80
        difference = expected - actual
        if difference != difference.quantize(Decimal("0.01")):
            return AmountReview(gaps=("invalid_amount",))
    return AmountReview(observation={
        "assertionId": assertion["id"], "expected": assertion["expected"],
        "actual": assertion["actual"], "currency": currency, "difference": f"{difference:+.2f}",
    })


def input_gap(request: Request, assertion: dict, row: dict, source: str) -> str | None:
    if not (
        identifier(row.get("id")) and identifier(row.get("source")) and identifier(row.get("version"))
        and item_id(row.get("attemptId")) and row["attemptId"] == request["attemptId"]
        and row.get("assertionId") == assertion["id"] and row.get("rule") == AMOUNT_RULE
        and decimal_value(row.get("quantity")) is not None and decimal_value(row.get("unit")) is not None
    ):
        return "invalid_" + source
    if row.get("currency") != assertion["currency"]:
        return "invalid_currency"
    if not identifier(row.get("snapshot")) or row["snapshot"] != assertion.get("snapshot"):
        return "invalid_snapshot"
    if not identifier(assertion.get("version")) or not identifier(assertion.get("source")):
        return "invalid_reference"
    if row["source"] == assertion["source"]:
        return "dependent_reference" if source == "reference" else "invalid_trace"
    return None


def reproduce_input_error(
    observation: dict, agreement: dict, reference: dict, trace: dict,
) -> dict | None:
    """Keep all other inputs fixed. Require both correction and reversal."""
    side = "test" if agreement["side"] == "actual" else "system"
    if trace.get("side") != side or trace["source"] == reference["source"]:
        return None
    original = {key: Decimal(trace[key]) for key in ("quantity", "unit")}
    changed = [key for key, value in original.items() if Decimal(reference[key]) != value]
    if len(changed) != 1:
        return None
    field = changed[0]
    replacement = original | {field: Decimal(reference[field])}
    observed = calculate(**original)
    replaced = calculate(**replacement)
    restored = calculate(**(replacement | {field: original[field]}))
    suspect = observation["expected" if side == "test" else "actual"]
    if not (observed == restored == Decimal(suspect) and replaced == Decimal(agreement["amount"])):
        return None
    if replaced == observed:
        return None
    return {
        "side": side, "field": field, "used": trace[field], "corrected": reference[field],
        "observed": str(observed), "replaced": str(replaced), "restored": str(restored),
        "currency": observation["currency"],
    }


def review_amount(
    request: Request, log: Evidence, references: list[dict] | None, traces: list[dict] | None,
) -> AmountReview:
    assertion = log["assertion"]
    review = observe_difference(request, assertion)
    observation = review.observation
    if not observation or references is None:
        return review
    if not references:
        return AmountReview(observation, gaps=("invalid_reference",))

    for row in references:
        gap = input_gap(request, assertion, row, "reference")
        if gap:
            return AmountReview(observation, gaps=(gap,))
        start, end = utc_time(row.get("validFrom")), utc_time(row.get("validUntil"))
        event = utc_time(log["eventTime"])
        if not (start and end and event and start <= event <= end):
            return AmountReview(observation, gaps=("stale_rule",))
    inputs = {(Decimal(row["quantity"]), Decimal(row["unit"])) for row in references}
    if len(inputs) > 1:
        return AmountReview(observation, gaps=("conflict",))
    if len(references) != 1:
        return AmountReview(observation, gaps=("invalid_reference",))

    result = calculate(*inputs.pop())
    matches = [side for side in ("actual", "expected") if result == Decimal(observation[side])]
    if len(matches) != 1:
        return AmountReview(observation, gaps=("invalid_reference",))
    agreement = {"side": matches[0], "amount": str(result), "currency": observation["currency"]}
    if traces is None:
        return AmountReview(observation, agreement)
    if len(traces) != 1:
        return AmountReview(observation, agreement, gaps=("invalid_trace",))
    gap = input_gap(request, assertion, traces[0], "trace")
    if gap:
        return AmountReview(observation, agreement, gaps=(gap,))
    mechanism = reproduce_input_error(observation, agreement, references[0], traces[0])
    if not mechanism:
        return AmountReview(observation, agreement, gaps=("mechanism_unverified",))
    return AmountReview(observation, agreement, mechanism)
