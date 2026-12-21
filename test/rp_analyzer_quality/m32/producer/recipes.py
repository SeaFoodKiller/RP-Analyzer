"""Public LAB exercises. Restricted command plans stay with the data owner."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

Record = dict[str, Any]
Journey = Callable[[str], list[Record]]

DEV = {
    "J03": {
        "family": "J03",
        "parts": [4, 6],
        "actions": [
            {"op": "give", "request": "G1", "leg": "M6:B:1", "to": "C"},
            {"op": "give", "request": "G2", "leg": "M6:B:2", "to": "C"},
            {"op": "clock", "at": "08:10:00"},
            {"op": "take", "request": "G2", "accept": True},
            {"op": "clock", "at": "09:00:00"},
        ],
        "target": "G1",
        "observe": 5,
        "expected": "ACCEPTED",
        "control": "PENDING",
    },
    "J19": {
        "family": "J19",
        "cycle": "C2",
        "actions": [
            {"op": "check", "scope": "IF", "dependencies": ["FO"], "gate": "17:00:00"},
            {"op": "check", "scope": "FO", "action": "start"},
            {"op": "check", "scope": "IF"},
            {"op": "clock", "at": "17:10:00"},
            {"op": "check", "scope": "FO", "valid": False},
            {"op": "check", "scope": "IF"},
        ],
        "target": "IF",
        "observe": 6,
        "expected": "COMPLETED",
        "control": "WAITING",
    },
}


def instructions(journey: Journey, case: Record) -> tuple[list[Record], list[int]]:
    """Build four stops for Ruby. The last step rechecks the exact observation."""
    actions = case["actions"]
    if case["family"] == "J03":
        template = journey("J03-PENDING")
        prefix = template[:7]
        prefix[5]["lots"] = sum(case["parts"])
        prefix[6]["parts"] = case["parts"]
        tape = prefix + actions + template[8:11]
        first_request = next(i for i, c in enumerate(tape, 1) if c["op"] == "give")
        stops = [len(prefix), first_request, len(prefix) + case["observe"], len(tape)]
    elif case["family"] == "J19":
        prefix = journey("J19")[:17]
        tape = prefix + actions
        if actions[-1]["scope"] != "IF" or case["observe"] != len(actions):
            raise ValueError("expected final IF poll")
        stops = [len(prefix), len(tape) - 1, len(tape), len(tape)]
    else:
        raise ValueError("unsupported family")
    return [dict(cmd, key=str(i)) for i, cmd in enumerate(tape, 1)], stops


def adjacent_examples() -> dict[str, Record]:
    """Two public counterexamples using fresh receipts at the same checkpoints."""
    transfer = DEV["J03"]
    batch = DEV["J19"]
    return {
        "match": dict(transfer, actions=transfer["actions"] + [
            {"op": "clock", "at": "09:05:00"},
            {"op": "take", "request": "G1", "accept": True},
        ]),
        "progress": dict(batch, expected="WAITING", control="COMPLETED", actions=[
            *batch["actions"][:-2],
            {"op": "check", "scope": "FO"},
            {"op": "check", "scope": "IF"},
        ]),
    }
