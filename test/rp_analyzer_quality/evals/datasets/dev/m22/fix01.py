"""Rebuild the public M2.2-FIX-01 responses and injection scripts for independent admission.

Only the selected target and its GET replies are for the worker. The supervising
process owns the case keys, saved-state changes, barriers and clocks.
"""

import argparse
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

from ..m21.fix01 import LAST, PREFIX, ROOT
from ..m21.inputs import _page, _stamp
from . import inputs

INPUTS_SHA256 = "d9cc29390ce5763a25ab1aaf251a20957d9650f5df7219a734e2b9a310899682"
SUITE = ROOT + "/item/51"
ORIGINAL = ROOT + "/item/62"
CHILD_B = ROOT + "/item/79"


def _attempts(base: dict) -> dict[str, dict]:
    """Keep the public 20+1 pages for the original fault and isolate both time boundaries."""
    cases = {name: base[name] for name in ("complete", "peer", "distinct")}
    complete = cases["complete"]
    for name in ("uuid", "stats", "early", "single"):
        cases[name] = deepcopy(complete)
    cases["uuid"]["responses"][ORIGINAL]["body"]["uuid"] = cases["peer"]["target"]["original_uuid"]
    cases["stats"]["responses"][CHILD_B]["body"]["hasStats"] = True
    cases["early"]["responses"][LAST]["body"]["content"][0]["time"] = _stamp(5)

    # Moving 910 past B's end on page two would also violate descending order.
    replies = cases["single"]["responses"]
    replies[PREFIX]["body"] = _page(replies.pop(LAST)["body"]["content"])
    for name, second in (("before", 8), ("start", 9), ("end", 43), ("after", 44)):
        cases[name] = deepcopy(cases["single"])
        cases[name]["responses"][PREFIX]["body"]["content"][0]["time"] = _stamp(second)
    return cases


def _mutations(cases: dict) -> dict[str, dict]:
    """Apply one change to a serialized copy while leaving the simulated origin untouched."""
    def log_time(name: str, path: str) -> dict:
        row, = cases[name]["responses"][path]["body"]["content"]
        return dict(ref="log:910", field="eventTime", value=datetime.fromisoformat(row["time"]).isoformat())

    return {
        "reverse": dict(ref="items", field="refs", value="reverse"),
        "uuid": dict(ref="item:62", field="uuid", value=cases["peer"]["target"]["original_uuid"]),
        "stats": dict(ref="item:79", field="hasStats", value=True),
        "early": log_time("early", LAST),
        "after": log_time("after", PREFIX),
    }


def _restarts() -> dict[str, dict]:
    """Kill the first worker at the barrier, then inject before the successor takes over."""
    def restart(mutation: str | None = None, source: str = "complete", barrier: str = "before_commit") -> dict:
        return dict(source=source, barrier=barrier, mutation=mutation)

    return {
        "intact": restart(),
        "reverse": restart("reverse"),
        "uuid": restart("uuid"),
        "stats": restart("stats"),
        "early": restart("early"),
        "start": restart(source="start"),
        "end": restart(source="end"),
        "after": restart("after", source="end"),
        "uuid_mid": restart("uuid", barrier="items_checkpoint"),
        "stats_mid": restart("stats", barrier="items_checkpoint"),
        "stats_sibling": restart("stats", source="distinct"),
    }


def _parent_sources(complete: dict) -> dict[str, dict]:
    variants = dict(null=None, int=999, object={"id": 999}, array=[999], float=1.5, bool=False, empty="")
    cases = {"parent_missing": deepcopy(complete)}
    for name, value in variants.items():
        case = deepcopy(complete)
        case["responses"][SUITE]["body"]["parent"] = value
        cases["parent_" + name] = case
    return cases


def _legacy(cases: dict) -> dict[str, dict]:
    """The cd81aac Suite projection stored both an object and an explicit null as JSON null."""
    projected = cases["parent_null"]["responses"][SUITE]["body"]
    return {
        "null": dict(source="parent_null", barrier="suite_ledger", response=deepcopy(projected)),
        "object": dict(source="parent_object", barrier="suite_ledger", response=deepcopy(projected)),
        "committed": dict(source="complete", barrier="before_ack",
                          response=deepcopy(cases["complete"]["responses"][SUITE]["body"])),
    }


def _clocks() -> dict[str, dict]:
    """Advance both clocks only after reserving the named operation. All times are seconds."""
    launch = dict(operation="launch", reader_seconds=30, db_seconds=120, wait=0, transfer=False, http_limit=24)
    return {
        **{f"wait_{seconds}": launch | dict(wait=seconds) for seconds in (0, 29, 30, 31)},
        "db_short": launch | dict(db_seconds=2, wait=1),
        "db_expired": launch | dict(db_seconds=2, wait=2),
        "takeover": launch | dict(transfer=True),
        "final": launch | dict(operation="identity", http_limit=1),
    }


def inventory() -> dict:
    cases = _attempts(inputs.sources())
    suites = _parent_sources(cases["complete"])
    parents = {key: dict(source=key, barrier="suite_ledger", operation="suite", path=SUITE) for key in suites}
    cases.update(suites)
    return dict(version="m22-fix01-v1", base_sha256=inputs.INPUTS_SHA256, sources=cases,
                mutations=_mutations(cases), restarts=_restarts(), parents=parents, legacy=_legacy(cases),
                clocks=_clocks())


def load_inventory(path: Path) -> dict:
    """Verify the emitted bytes before decoding. Never repair missing data during a run."""
    data = path.read_bytes()
    if sha256(data).hexdigest() != INPUTS_SHA256:
        raise ValueError("missing or changed M2.2-FIX-01 inputs")
    return json.loads(data)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    if args.verify is None:
        print(json.dumps(inventory(), sort_keys=True))
        return 0
    try:
        bundle = load_inventory(args.verify)
    except (OSError, ValueError):
        print("DATA_BLOCKED")
        return 2
    groups = ("sources", "mutations", "restarts", "parents", "legacy", "clocks")
    print("INVENTORY_OK", *(f"{group}={len(bundle[group])}" for group in groups))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
