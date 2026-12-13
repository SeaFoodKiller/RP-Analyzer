"""M1-FIX-01 unscored variations on public K02/K03 and synthetic sender events."""

from copy import deepcopy
from hashlib import sha256

from .. import make_m1
from .produce import encode


def _siblings(original: dict) -> dict[str, dict]:
    """Hold the original attempt constant while varying which child owns the event."""
    pair = deepcopy(original)
    items = pair["evidence"]["items"]
    items.append(items[-1] | {"id": 112, "uuid": "00000000-0000-4000-8000-000000000112"})
    reads = pair["evidence"]["reads"]
    reads.append(reads[0] | {"itemId": 112, "total": 0, "pages": [1], "logs": []})
    variants = {}
    for prefix in ("", "implicit_"):
        for position in ("", "_second"):
            name = prefix + "two" + position
            row = deepcopy(pair)
            if prefix:
                del row["request"]["assertionId"]
            if position:
                first, second = row["evidence"]["reads"]
                second.update(total=1, logs=[first["logs"].pop() | {"itemId": 112}])
                first["total"] = 0
            variants[name] = row
            reverse = deepcopy(row)
            evidence = reverse["evidence"]
            evidence["items"][2:] = reversed(evidence["items"][2:])
            evidence["reads"].reverse()
            variants[name + "_reversed"] = reverse

    def change(name: str) -> dict:
        row = deepcopy(pair)
        variants["two_" + name] = row
        return row["evidence"]

    hit = deepcopy(reads[0]["logs"][0]) | {"id": 522, "itemId": 112}
    change("hits")["reads"][1].update(total=1, logs=[hit])
    change("missing")["reads"].pop()
    change("partial")["reads"][1].update(
        outcome="partial", total=2, pageSize=1,
        logs=[{"id": 523, "itemId": 112, "time": hit["time"], "message": "Reading invoice"}],
    )
    change("denied")["reads"][1].update(outcome="denied", total=None, pages=[])
    change("duplicate")["items"].append(deepcopy(items[-1]))
    change("read_duplicate")["reads"].append(deepcopy(reads[-1]))
    change("launch")["items"][-1]["launchId"] = 62
    retry = change("retry")["items"]
    retry[1]["hasChildren"] = True
    retry[-1]["parent"] = 102
    limited = deepcopy(pair)
    limited["request"]["limits"] = {"actions": 2, "reads": 2, "seconds": 30}
    variants["two_budget"] = limited
    return variants


def _sources(original: dict) -> dict[str, dict]:
    """Change one source at a time, including a second feed for the same execution."""
    variants = {}

    def change(name: str) -> dict:
        row = deepcopy(original)
        variants[name] = row
        return row["evidence"]["trace"]

    observation = original["evidence"]["reads"][0]["logs"][0]["assertion"]
    change("trace_snapshot")["rows"][0]["snapshot"] = "run-78"
    change("trace_attempt")["rows"][0]["attemptId"] = 102
    change("trace_source")["rows"][0]["source"] = observation["source"]
    for outcome in ("denied", "unavailable"):
        change("trace_" + outcome).update(outcome=outcome, rows=[])
    reference = deepcopy(original)
    reference["evidence"]["reference"]["rows"][0]["snapshot"] = "run-78"
    variants["reference_snapshot"] = reference
    equivalent = deepcopy(variants["trace_snapshot"])
    other = original["evidence"]["trace"]["rows"][0] | {"id": "trace-2", "source": "audit"}
    equivalent["evidence"]["trace"]["rows"].append(other)
    variants["trace_equivalent"] = equivalent
    return variants


def build() -> dict[tuple[str, str], dict]:
    """Keep the variant names outside each investigation and the frozen M1 suite."""
    copies = {}
    for original in make_m1.build():
        case = original["case_id"]
        if case in ("K02", "K03"):
            rows = {"original": original} | _siblings(original) | _sources(original)
            copies.update({(case, name): row for name, row in rows.items()})
    return copies


def faults() -> dict[str, tuple[str, ...]]:
    """One synthetic event per B key in plan order. A crash names the last durable event."""
    singles = ("before_permit", "permitted", "receipt", "terminal", "fallback",
               "timeout", "refusal", "abstain", "200")
    return {event: (event,) for event in singles} | {
        "auth_401": ("401", "200"),
        "auth_403": ("403", "200"),
        "interrupted": ("503", "503", "200", "503", "200"),
        "outage": ("503", "503", "503", "200"),
        "identity": ("identity", "200", "200", "200", "200", "200"),
        "no_receipt": ("permitted", "200"),
    }


if __name__ == "__main__":
    rows = [{"variant": name, "row": row} for (_, name), row in build().items()]
    for family, values in (("amount", rows), ("events", faults())):
        print(f"{family} inputs={len(values)} sha256={sha256(encode(values)).hexdigest()} scored=0")
