"""Rebuild the public M1.2-R1 regression inputs in memory, outside the scored suite."""

import hashlib
import json
from copy import deepcopy

from . import make_m1

# The map stays with the producer. Only the opaque row ID travels with the source data.
MARKERS = {
    "foreign_reference": "row-d0f093",
    "foreign_trace": "row-089fa6",
    "wrong_assertion": "row-994d23",
    "mixed_trace": "row-145e80",
    "foreign_project": "row-c20cad",
    "foreign_scope": "row-744462",
}


def build() -> dict[str, dict]:
    """Keep the source case ID on each copy and the variant name outside the case."""
    originals = {case["case_id"]: case for case in make_m1.build()}
    amount = originals["K02"]
    variants = {}

    def copy_amount(key: str) -> dict:
        variants[key] = deepcopy(amount)
        return variants[key]["evidence"]

    scope = {key: amount["request"][key] for key in ("instance", "project", "environment", "launchId")}
    for key, source, change in (
        ("foreign_reference", "reference", {"attemptId": 102}),
        ("foreign_trace", "trace", {"attemptId": 102}),
        ("wrong_assertion", "trace", {"assertionId": "total-2"}),
        ("foreign_project", "reference", {"project": "other"}),
        ("foreign_scope", "trace", {"scope": scope | {"launchId": 62}}),
    ):
        row = copy_amount(key)[source]["rows"][0]
        row.update(id=MARKERS[key], **change)

    traces = copy_amount("mixed_trace")["trace"]["rows"]
    traces.append(traces[0] | {"id": MARKERS["mixed_trace"], "attemptId": 102})

    event = amount["evidence"]["reads"][0]["logs"][0]["time"]
    between = "2026-12-01T10:00:45Z"
    for key, field, boundary in (
        ("expires_before_cutoff", "validUntil", between),
        ("starts_after_event", "validFrom", between),
        ("at_valid_from", "validFrom", event),
        ("at_valid_until", "validUntil", event),
    ):
        copy_amount(key)["reference"]["rows"][0][field] = boundary
    del copy_amount("missing_event_time")["reads"][0]["logs"][0]["time"]

    variants["multiple_decoys"] = deepcopy(originals["C01"])
    items = variants["multiple_decoys"]["evidence"]["items"]
    items.append(items[-1] | {"id": 104, "uuid": "00000000-0000-4000-8000-000000000104",
                              "testCaseId": "job-C"})
    return variants


if __name__ == "__main__":
    cases = build()
    raw = (json.dumps(cases, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()
    print(f"m1.2-r1 variants={len(cases)} bytes={len(raw)} sha256={hashlib.sha256(raw).hexdigest()}")
