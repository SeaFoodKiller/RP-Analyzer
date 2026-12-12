"""Evaluator arithmetic. Parse decimal strings into integer ratios without product code."""

import re
from fractions import Fraction


def ratio(value: str) -> Fraction:
    if not isinstance(value, str) or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value):
        raise ValueError("invalid number")
    return Fraction(value)


def cents(value: Fraction) -> str:
    """Round ties away from zero and format an exact number of cents."""
    whole, remainder = divmod(abs(value.numerator) * 100, value.denominator)
    whole += int(remainder * 2 >= value.denominator)
    sign = "-" if value < 0 and whole else ""
    return f"{sign}{whole // 100}.{whole % 100:02}"


def difference(assertion: dict) -> str:
    amount = cents(ratio(assertion["expected"]) - ratio(assertion["actual"]))
    return amount if amount.startswith("-") else "+" + amount


def recompute(inputs: dict) -> str:
    return cents(ratio(inputs["quantity"]) * ratio(inputs["unit"]))


def demonstrate(assertion: dict, reference: dict, execution: dict) -> dict:
    """Only one changed input may separate the used and corrected executions."""
    variables = ("quantity", "unit")
    changed = [key for key in variables if ratio(reference[key]) != ratio(execution[key])]
    if len(changed) != 1:
        raise ValueError("not a single-input contrast")
    field = changed[0]
    before = recompute(execution)
    replacement = execution | {field: reference[field]}
    after = recompute(replacement)
    restored = recompute(replacement | {field: execution[field]})
    observed, target = {"test": ("expected", "actual"), "system": ("actual", "expected")}[execution["side"]]
    if (before == after or before != restored
            or (before, after) != (assertion[observed], assertion[target])):
        raise ValueError("unreproduced mechanism")
    return {
        "side": execution["side"], "field": field, "used": execution[field],
        "corrected": reference[field], "observed": before, "replaced": after,
        "restored": restored, "currency": assertion["currency"],
    }
