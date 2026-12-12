"""Public R2 source copies and separate submission edits, outside the scored suite."""

import hashlib
import json
from copy import deepcopy

from . import make_m1


def build() -> dict[str, dict]:
    """Keep variant IDs outside each K02 copy. Compare conflicts to the matching both copy."""
    original = next(case for case in make_m1.build() if case["case_id"] == "K02")
    scope = {k: original["request"][k] for k in ("instance", "project", "environment", "launchId")}
    variants = {}

    def batch(key: str, source: str, parent: str | None = None) -> dict:
        variants[key] = deepcopy(variants[parent] if parent else original)
        return variants[key]["evidence"][source]

    batch("reference_flat", "reference")["rows"][0].update(scope)
    batch("trace_nested", "trace")["rows"][0]["scope"] = scope.copy()
    batch("reference_both", "reference", "reference_flat")["rows"][0]["scope"] = scope.copy()
    batch("trace_both", "trace", "trace_nested")["rows"][0].update(scope)
    flat = batch("reference_flat_conflict", "reference", "reference_both")["rows"][0]
    flat["project"] = "other"
    nested = batch("trace_nested_conflict", "trace", "trace_both")["rows"][0]
    nested["scope"]["launchId"] = 62
    rows = batch("mixed_reference", "reference")["rows"]
    rows.append(rows[0] | {"id": "ref-2", "attemptId": 102})
    for source in ("reference", "trace"):
        batch("denied_" + source, source)["outcome"] = "denied"  # Keep stale source rows.
    batch("reference_extra", "reference")["rows"][0]["displayNote"] = "demo-catalog-note"
    return variants


ROW_EDITS = {
    "tamper_unit": ("unit", "1260.00"),
    "tamper_source": ("source", "alternate-catalog"),
    "tamper_time": ("time", "2026-12-01T10:00:21Z"),
    "tamper_snapshot": ("snapshot", "run-78"),
}
MUTATIONS = (
    "denied_trace", "denied_reference", "incomplete_trace", "incomplete_reference",
    "empty_trace", "empty_reference", "foreign_trace", "foreign_reference",
    "step_denied_trace", "checked_missing", "missing_prerequisite", "erase_reference",
    "remove_decision", "advice", *ROW_EDITS, "foreign_scope",
)


def mutate(result: dict, mutation: str) -> dict:
    """Edit a fresh copy of a public submission. Never run the candidate or infer a verdict."""
    if mutation not in MUTATIONS:
        raise ValueError(mutation)
    copy = deepcopy(result)

    def evidence(source: str) -> dict:
        return next(entry for entry in copy["evidence"] if entry["source"] == source)

    def step(source: str) -> dict:
        return next(entry for entry in copy["steps"] if entry.get("operation") == source)

    if mutation == "advice":
        report = copy["report"]
        report["nextCheck"] = (report["nextCheck"] or "") + " Root cause confirmed."
    elif mutation == "remove_decision":
        copy["decisions"].pop()
    elif mutation == "checked_missing":
        decision = copy["decisions"][-1]
        decision["missing"].append(decision["checked"][-1])
    elif mutation == "missing_prerequisite":
        verified = next(d for d in copy["decisions"] if d["disposition"] == "verified")
        verified["missing"].append("source_version")
    elif mutation == "erase_reference":
        reference = evidence("reference")
        step("reference")["refs"].remove(reference["id"])
        copy["evidence"].remove(reference)
    elif mutation == "step_denied_trace":
        step("trace")["outcome"] = "denied"
    elif mutation == "foreign_scope":
        evidence("reference")["scope"]["project"] = "other"
    elif mutation in ROW_EDITS:
        field, value = ROW_EDITS[mutation]
        evidence("reference")["rows"][0][field] = value
    else:
        change, source = mutation.split("_")
        entry = evidence(source)
        if change == "denied":
            entry["outcome"] = "denied"
        elif change == "incomplete":
            entry["complete"] = False
        elif change == "empty":
            entry["rows"] = []
        elif change == "foreign":
            entry["rows"][0]["attemptId"] = 102
    return copy


if __name__ == "__main__":
    cases = build()
    raw = (json.dumps(cases, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()
    print(f"m1.2-r2 variants={len(cases)} mutations={len(MUTATIONS)} "
          f"bytes={len(raw)} sha256={hashlib.sha256(raw).hexdigest()}")
