"""Unscored changes to restored public states. Keep the original decisions and report."""

from copy import deepcopy
import json


def _restore(state: dict) -> dict:
    return json.loads(json.dumps(state, allow_nan=False))


def _read_index(state: dict, operation: str) -> int:
    index, = (i for i, step in enumerate(state["steps"]) if step.get("operation") == operation)
    return index


def log_variants(state: dict) -> dict[str, dict]:
    """Change one aspect of the sole log read, leaving its evidence intact."""
    restored = _restore(state)
    index = _read_index(restored, "logs")
    names = ("denied", "unlinked", "uncharged", "missing_step")
    copies = {name: deepcopy(restored) for name in names}
    copies["denied"]["steps"][index]["outcome"] = "denied"
    copies["unlinked"]["steps"][index]["refs"] = []
    copies["uncharged"]["steps"][index]["charged"]["reads"] = 0
    del copies["missing_step"]["steps"][index]
    return copies


def item_variants(state: dict) -> dict[str, dict]:
    """Vary only the child step's completeness, including a non-boolean value."""
    restored = _restore(state)
    index, = (i for i, item in enumerate(restored["evidence"]) if item["id"] == "item:111")
    copies = {name: deepcopy(restored) for name in ("incomplete", "missing", "integer")}
    copies["incomplete"]["evidence"][index]["complete"] = False
    del copies["missing"]["evidence"][index]["complete"]
    copies["integer"]["evidence"][index]["complete"] = 1
    return copies


def trace_before_reference(state: dict) -> dict:
    """Exchange the two reads while retaining step numbers, request IDs and charges."""
    restored = _restore(state)
    reference = restored["steps"][_read_index(restored, "reference")]
    trace = restored["steps"][_read_index(restored, "trace")]
    for field in ("operation", "skill", "reason", "missing", "refs"):
        reference[field], trace[field] = trace[field], reference[field]
    return restored
