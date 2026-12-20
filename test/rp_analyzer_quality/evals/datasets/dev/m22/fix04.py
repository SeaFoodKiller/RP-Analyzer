"""Freeze synthetic FIX-04 inputs. Only the supervisor sees the assignment scripts."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from ..m21.fix01 import FIRST, LOGS
from ..m2eval import regression
from . import fix02, fix03, inputs

INPUTS_SHA256 = "4cbc36cfbe565095bce9509331f86772b5e89836829d415c121a53450840113f"


def sources() -> dict[str, dict]:
    """Pair each A query with a one-ID variant. B's two pages stay identical."""
    base = inputs.sources()["complete"]
    denied = deepcopy(base)
    replies = denied["responses"]
    first = replies[FIRST]["body"]
    first["page"].update(totalElements=21, totalPages=2)
    first["content"] = [
        dict(id=7441 + n, itemId=75, time=f"2026-01-02T14:05:06.{99 - n}Z", message="ok")
        for n in range(20)
    ]
    replies[LOGS.format(75, 2)] = {"status": 403}

    tied = deepcopy(base)
    page = tied["responses"][FIRST]["body"]
    page["page"].update(totalElements=2, totalPages=1)
    page["content"] = [
        dict(id=log, itemId=75, time="2026-01-02T14:05:06Z", message="ok") for log in (7442, 7441)
    ]

    result = {}
    for name, distinct in (("denied", denied), ("tied", tied)):
        shared = deepcopy(distinct)
        shared["responses"][FIRST]["body"]["content"][0]["id"] = 910
        result[name + "_distinct"] = distinct
        result[name + "_shared"] = shared
    return result


def build() -> dict:
    cases = sources()
    native = [
        dict(key=f"{source}_{checkpoint}_intact", source=source, checkpoint=checkpoint, change="intact")
        for source in cases for checkpoint in ("none", "review_a", "publish")
    ]
    changes = {}
    for change in ("drop_owner", "stale_digest"):
        native.append(dict(key=f"tied_shared_review_a_{change}", source="tied_shared",
                           checkpoint="review_a", change=change))
        changes[change] = dict(path="reader_state.log_owners", remove=[910, 75], refresh_digest=change == "drop_owner")

    # Existing public bundles supply the R3–R5 tasks. Keep the originals and vary receipt copies only.
    receipts = dict(
        dispatch=dict(inputs=fix02.INPUTS_SHA256, keys=["dispatch_short", "dispatch_expired", "dispatch_takeover"]),
        capture=dict(inputs=fix03.INPUTS_SHA256, key="review1_intact", items=[62, 75, 79],
                     end_offsets_us=[0, -1], equivalent_zone="+08:00"),
        teaching=dict(H7X4=regression.INPUTS_SHA256, C03=fix02.INPUTS_SHA256),
    )
    return dict(version="m22-fix04-v1", budget=inputs.BUDGET.copy(), sources=cases, native=native,
                changes=changes, receipts=receipts)


def verify(path: Path) -> dict:
    """Read only the stored bundle. A missing fixture must never trigger regeneration."""
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != INPUTS_SHA256:
        raise ValueError("missing or changed FIX-04 inputs")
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
