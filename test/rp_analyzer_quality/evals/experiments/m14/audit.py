"""Read-only operational reconciliation. No reference material or relevance score."""

from collections import Counter
import json
from pathlib import Path

from ...offline import digest
from . import inputs
from .budget import PROFILES, CEILING, full_reservation
from .trials import assignments, fingerprint


def summary(folder: Path) -> dict:
    manifest = json.loads((folder / "plan.json").read_bytes())
    mode = manifest["mode"]
    plan = assignments(mode)
    path = folder / "trials.jsonl"
    trials = [json.loads(line) for line in path.read_bytes().splitlines()]
    actual = [(t["case_no"], t["rep"], t["arm"]) for t in trials]
    states = Counter(t["state"] for t in trials)
    reservations = []
    if mode == "mock":
        reservations = [json.loads(line) for line in
                        (folder / "reservations.jsonl").read_bytes().splitlines()]
    held = sum(charge for _, _, _, charge in reservations)
    planned = [[c, r, arm, full_reservation(arm)] for c, r, arm in plan if arm != "A"]
    matching = (
        manifest["run"] == folder.name and manifest["inputs"] == inputs.SHA256
        and manifest["suite"] == inputs.VERSION
        and fingerprint(plan) == manifest["order_sha256"] == fingerprint(manifest["order"])
        and actual == plan and states["completed"] == len(plan)
        and planned == reservations and held <= CEILING
    )
    physical, live, reads = Counter(), 0, 0
    unknown = fallbacks = displayed = withheld = 0
    blocks = {}
    identities = set()
    for t in trials:
        arm = t["arm"]
        reads += len(t["reads"])
        # Physical and display events precede eligibility. Revocation cannot undo a send.
        p = t.get("proposal") or {}
        origin = t.get("navigation", {}).get("origin")
        physical[arm] += p.get("mock_sends", 0)
        live += p.get("live_sends", 0)
        unknown += p.get("status") == "DELIVERY_UNKNOWN"
        fallbacks += origin == "fallback"
        displayed += origin in {"model", "fallback", "A"}
        withheld += origin == "withheld"
        if t["state"] != "completed":
            continue
        if any(t[k] != manifest[k] for k in ("candidate", "mode", "run", "suite")):
            matching = False
        identities.add(t["result"]["request"]["investigationId"])
        block = t["case_no"], t["rep"]
        core = tuple(t[k] for k in ("view_sha256", "reads_sha256", "core_sha256", "baseline"))
        if blocks.setdefault(block, core) != core:
            matching = False
        if arm == "A":
            if t["proposal"] is not None or t["navigation"]["origin"] != "A":
                matching = False
            continue
        if arm not in PROFILES:
            matching = False
            continue
        if ((p.get("model"), p.get("level")) != PROFILES[arm]
                or p.get("returned_model") != p.get("model") or p.get("status") != "OK"
                or p.get("mock_sends") != 1 or p.get("live_sends") != 0
                or t["navigation"]["origin"] != "model"):
            matching = False
    complete = matching and len(identities) == len(plan) and not (unknown or live or physical["A"])
    return dict(status="RECONCILED" if complete else "INCONCLUSIVE", mode=mode,
                run=folder.name, candidate=manifest["candidate"], allocated=len(plan),
                started=len(trials), terminal=sum(states.values()), delivery_unknown=unknown,
                displayed=displayed, fallbacks=fallbacks, withheld=withheld,
                states=states, missing=len(set(plan) - set(actual)), duplicate=len(actual) - len(set(actual)),
                identities=len(identities), blocks=len(blocks), reads=reads, mock_sends=physical,
                live_sends=live, reserved_nano_usd=held, reservations=len(reservations),
                ledger_sha256=digest(path), order_sha256=manifest["order_sha256"])
