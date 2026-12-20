"""Business inputs only. Every execution starts from a new neutral MCS tape."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

Record = dict[str, Any]
Journey = Callable[[str], list[Record]]

TITLES = {
    "J02": "Reconcile the daily VA for A-HOUSE",
    "J03": "Check source lots after partial give-up",
    "J19": "Check IF readiness during CCD",
    "J12": "Reconcile whole shares on early exercise",
}

DEV = {
    "J02": [
        {"style": "narrative", "carry": 1, "new": 1, "lag": "effective", "version": 2},
        {"style": "table", "carry": 2, "new": 1, "lag": "known", "version": 3, "applied": True},
        {"style": "json", "carry": 1, "new": 3, "lag": "none", "version": 2, "applied": True},
    ],
    "J03": [
        {"style": "narrative", "parts": [4, 6], "request": [1], "replies": []},
        {"style": "json", "parts": [4, 6], "request": [1], "replies": [1]},
        {"style": "dsl", "parts": [4, 6], "request": [1], "replies": [-1]},
    ],
    "J19": [
        {"style": "narrative", "checks": ["IF", "17:10", "IF", "bad", "IF"]},
        {"style": "table", "checks": ["IF", "17:10", "IF"]},
        {"style": "dsl", "checks": ["IF", "start", "IF", "17:10", "IF"], "noise": 96},
    ],
    "J12": [
        {"style": "narrative", "held": 6, "exercised": 5, "fix": "120.50", "receipt": "OK"},
        {"style": "table", "held": 6, "exercised": 5, "fix": "100.50", "receipt": "DELAY"},
        {"style": "json", "held": 7, "exercised": 3, "fix": "114.25", "receipt": "LOST"},
    ],
}


def quote_commands(journey: Journey, params: Record) -> tuple[list[Record], int, int]:
    tape = journey("J02B")
    tape[5]["lots"], tape[8]["lots"] = params["carry"], params["new"]
    first, second = tape[12:14]
    first["value"] = params.get("first", "20019")
    second["value"] = params.get("second", "20020")
    second["effective"] = "16:55:00"
    lag = params["lag"]
    if lag == "published":
        second.update(published="17:01:00", known="17:02:00", effective="17:03:00")
    elif lag in ("effective", "known"):
        second[lag] = "17:05:00"
    elif lag != "none":
        raise ValueError("unexpected quote timing")
    # Only for the separate, unscored matched-observation counterfactual.
    if params.get("counterfactual"):
        tape[-1]["force_quote"] = "V1"
    if params["version"] == 3:
        tape.append({"op": "report_correct", "report": 2, "reason": "Reissue daily positions"})
    return tape, 12, 15


def transfer_commands(journey: Journey, params: Record) -> tuple[list[Record], int, int]:
    tape = journey("J03-PENDING")
    tape[5]["lots"] = sum(params["parts"])
    tape[6]["parts"] = params["parts"]
    requests = [dict(tape[7], request=f"G{i}", leg=f"M6:B:{i}") for i in params["request"]]
    decisions = [{"op": "take", "request": f"G{abs(i)}", "accept": i > 0} for i in params["replies"]]
    return tape[:7] + requests + decisions + tape[8:11], 7, 7 + len(requests)


def batch_commands(journey: Journey, params: Record) -> tuple[list[Record], int, int]:
    tape = journey("J19")[:17]
    first_if = True
    for operation in params["checks"]:
        if operation == "IF":
            command = {"op": "check", "scope": "IF", "dependencies": ["FO"]}
            if first_if:
                command["gate"] = params.get("gate", "17:00:00")
                first_if = False
        elif ":" in operation:
            command = {"op": "clock", "at": operation + ":00"}
        elif operation == "bad":
            command = {"op": "check", "scope": "FO", "valid": False}
        elif operation == "release":
            command = {"op": "check", "scope": "FO"}
        else:
            command = {"op": "check", "scope": "FO", "action": operation}
        tape.append(command)
    return tape, 17, len(tape) - 1


def exercise_commands(journey: Journey, params: Record) -> tuple[list[Record], int, int]:
    tape = journey("J12")[:27]
    tape[4]["lots"], tape[5]["qty"] = params["held"], params["exercised"]
    tape[6]["value"] = params["fix"]
    tape[-1].update(result=params["receipt"], ref="F1")
    if params.get("confirm"):
        tape.append({"op": "confirm_delivery", "ref": "F1"})
    return tape, 5, 10


def instructions(journey: Journey, family: str, params: Record) -> tuple[list[Record], int, int]:
    """Bound execution to the target checkpoint. Re-key inserted commands once."""
    if family == "J02":
        commands, given, when = quote_commands(journey, params)
    elif family == "J03":
        commands, given, when = transfer_commands(journey, params)
    elif family == "J19":
        commands, given, when = batch_commands(journey, params)
    elif family == "J12":
        commands, given, when = exercise_commands(journey, params)
    else:
        raise ValueError(family)
    return [dict(c, key=str(i)) for i, c in enumerate(commands, 1)], given, when
