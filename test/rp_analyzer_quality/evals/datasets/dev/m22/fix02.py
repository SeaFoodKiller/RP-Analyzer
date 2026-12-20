"""Rebuild public FIX-02 and M2-EVAL inputs without a worker, database or grader.

Keep the manifest in the supervisor. A worker gets only its scoped task, the
corresponding reader and the previously persisted state for its own revision.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from ..m2eval.pairs import ATTEMPTS_SHA256, attempts, pairs
from . import inputs

INPUTS_SHA256 = "d449fb21de661db357110e1b75db7f54af3a72649f888a88a22d2ff459e3a215"
RETRIES = ("retry_passed", "retry_failed")
PAGES = ("complete", "page2_missing", "page2_timeout", "denied_stale")


def _review_scripts() -> list[dict]:
    """The saved review precedes choose_check, after inventory or after A's empty search."""
    return [
        dict(key=f"review{number}_{change}", source="complete", checkpoint=checkpoint, change=change)
        for number, checkpoint in enumerate(("review_items", "review_a"), 1)
        for change in ("intact", "wrong", "empty")
    ]


def _publish_scripts(sources: tuple[str, ...], changes: tuple[str, ...]) -> list[dict]:
    return [dict(key=f"{source}_{change}", source=source, checkpoint="publish", change=change)
            for source in sources for change in changes]


def _direct_reviews() -> list[dict]:
    """Also isolate lost work, complete work, permission loss, exhaustion and withdrawal."""
    return _review_scripts() + [
        dict(key="review1_drop_pending", source="complete", checkpoint="review_items", change="drop_pending"),
        dict(key="review_b_intact", source="complete", checkpoint="review_b", change="intact"),
        *(dict(key="review2_" + change, source="complete", checkpoint="review_a", change=change)
          for change in ("drop_pending", "denied", "budget", "stats")),
    ]


def _clocks() -> list[dict]:
    """Delay launch reservation, then hold the client after sampling the database clock."""
    return [
        dict(key="before_sample", reserve_ms=1000, return_ms=0),
        dict(key="expired_before_sample", reserve_ms=2000, return_ms=0),
        dict(key="after_sample", reserve_ms=1000, return_ms=500),
        dict(key="expired_after_sample", reserve_ms=1000, return_ms=1000),
        dict(key="near_expiry", reserve_ms=1995, return_ms=10),
    ]


def build() -> dict:
    """Pin original source bytes and select the same six RP fixtures for all lanes."""
    original = inputs.inventory()
    if sha256((json.dumps(original, sort_keys=True) + "\n").encode()).hexdigest() != inputs.INPUTS_SHA256:
        raise ValueError("changed M2.2 inputs")
    sources = {name: original["sources"][name] for name in RETRIES + PAGES}
    captures = dict(early="2026-01-02T14:05:01+00:00", malformed="not-a-time", equal="2026-01-02T14:05:02+00:00",
                    offset="2026-01-02T22:05:02+08:00", offset_early="2026-01-02T22:05:01+08:00",
                    late="2026-01-02T14:05:47+00:00")
    native = [
        *_review_scripts(),
        *_publish_scripts(RETRIES, ("intact", "early")),
        *_publish_scripts(PAGES, ("intact", "stats")),
        *(dict(key="dispatch_" + change, source="complete", checkpoint="dispatch", change=change)
          for change in ("short", "expired", "takeover")),
    ]
    direct = [
        *_direct_reviews(),
        *_publish_scripts(RETRIES, ("intact", "missing", *captures)),
        *_publish_scripts(PAGES, ("intact", "stats")),
    ]
    return dict(version="m22-fix02-v1", base_sha256=inputs.INPUTS_SHA256, attempts_sha256=ATTEMPTS_SHA256,
                budget=original["budget"], sources=sources | attempts(), native=native, pairs=pairs(native),
                direct=direct, clocks=_clocks(), captured_at=captures,
                changes=dict(wrong=dict(path="decisions.0.claimId", value="retry_status"),
                             empty=dict(path="decisions", value=[]),
                             drop_pending=dict(path="reader_state.pending", remove_id=79),
                             stats=dict(ref="item:79", field="hasStats", value=True),
                             missing=dict(ref="logs:101", remove="capturedAt"),
                             denied=dict(resume_identity=original["identity"]["403"]),
                             budget=dict(actions=2, reads=2)),
                clock_setup=dict(operation="launch", db_ms=2000, reader_ms=30000, after="identity"))


def verify(path: Path) -> dict:
    """Require exact frozen bytes. Never substitute freshly generated data for a missing case."""
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != INPUTS_SHA256:
        raise ValueError("missing or changed FIX-02 inputs")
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
    groups = ("sources", "native", "direct", "clocks", "pairs")
    print("INVENTORY_OK", *(f"{group}={len(bundle[group])}" for group in groups), "scored=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
