"""Build public FIX-03 recovery inputs. Keep checkpoint scripts outside the worker."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from ..m21.fix01 import FIRST, LAST, ROOT, ownership_cases
from ..m21.inputs import combined_cases
from . import inputs

INPUTS_SHA256 = "d685a6fe45a53318da27f6f2b7b49fd132c215e0f57e3f05e62783dbc4f3d94a"


def _both_invalid(invalid: dict) -> dict:
    """Use the public failed sibling A and give its own log the same malformed value as B."""
    source = deepcopy(invalid)
    replies = source["responses"]
    sibling = ownership_cases()["distinct"]["responses"]
    listing, = (path for path in replies if "/item?" in path)
    for path in (ROOT + "/item/75", listing, FIRST):
        replies[path] = sibling[path]
    replies[FIRST]["body"]["content"][0]["message"] = replies[LAST]["body"]["content"][0]["message"]
    return source


def build() -> dict:
    original = inputs.sources()
    invalid = combined_cases()["invalid_assertion"]
    sources = dict(complete=original["complete"], denied_stale=original["denied_stale"],
                   invalid_assertion=invalid, both_invalid=_both_invalid(invalid))
    pairs = (
        ("review1", "complete", "review_items", "stale_budget"),
        ("review2", "complete", "review_a", "stale_budget"),
        ("review3_invalid_assertion", "invalid_assertion", "review_b", "clear_gaps"),
        ("review3_denied_stale", "denied_stale", "review_b", "clear_gaps"),
        ("invalid_assertion", "invalid_assertion", "publish", "stats"),
        ("both_invalid", "both_invalid", "publish", "stats"),
    )
    native = [
        dict(key=f"{prefix}_{change}", source=source, checkpoint=checkpoint, change=change)
        for prefix, source, checkpoint, variant in pairs
        for change in ("intact", variant)
    ]
    changes = dict(stale_budget=dict(path="gaps", value=["budget_exhausted"]),
                   clear_gaps=dict(path="gaps", value=[]),
                   stats=dict(ref="item:79", field="hasStats", value=True))
    return dict(version="m22-fix03-v1", budget=inputs.BUDGET.copy(), sources=sources, native=native, changes=changes)


def verify(path: Path) -> dict:
    """Check the stored bytes independently of the generator, including the deliberate 403."""
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != INPUTS_SHA256:
        raise ValueError("missing or changed FIX-03 inputs")
    return json.loads(raw)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--verify", type=Path)
    args = parser.parse_args()
    try:
        if args.out:
            with args.out.open("xb") as file:
                file.write((json.dumps(build(), sort_keys=True) + "\n").encode())
        bundle = verify(args.out or args.verify)
    except (OSError, ValueError):
        print("DATA_BLOCKED")
        return 2
    print("INVENTORY_OK", f"sources={len(bundle['sources'])}", f"native={len(bundle['native'])}", "scored=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
