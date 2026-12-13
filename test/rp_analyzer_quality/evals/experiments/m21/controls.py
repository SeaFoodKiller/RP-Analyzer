"""Explicit, unscored observation controls. These never contribute to the fourteen keys."""

import argparse
from pathlib import Path

from rp_analyzer_agent.adapters.reportportal import RPSource, run
from rp_analyzer_agent.observation import measure_investigation

from ...datasets.dev.m21.inputs import load_inventory
from ...graders.m21 import grade
from .public import digest, inventory, save
from .trace import deliver
from .trial import run_trial


def compare_modes(folder: Path) -> None:
    """Exercise the same approved replay in each mode, including the failed destination."""
    for key, row in inventory().items():
        if row["case_id"] not in ("C02", "C03"):
            continue
        for mode in ("off", "local", "failed"):
            trial = run_trial(row, measured=mode != "off")
            result = trial["result"]
            trial["scores"] = grade(row, result, trial["returns"])
            observed = trial.pop("measured")
            if observed:
                # Feed an excluded branch to the actual exporter in both delivery paths.
                observed.children[-1].fields["debug"] = {"marker": "M21-PRIVATE-SENTINEL"}
            trial["telemetry"] = deliver(observed, result, mode=mode, example=key, arm="control")
            save(folder / f"{row['case_id']}-{mode}.json", trial)


def combined(folder: Path, item: dict) -> None:
    """Use identical inputs. Reserve the last identity check in both budgets."""
    key = digest(item)[:12]
    for label, limit in (("full", 19), ("short", 17), ("bff_unavailable", 21)):
        paths = []

        def respond(path, seconds):
            paths.append(path)
            return item["responses"][path]

        def unavailable(path, seconds):
            paths.append(path)
            return {"status": 503}

        source = RPSource(item["target"], transport=respond, http_limit=limit,
                          bff=unavailable if label == "bff_unavailable" else None)
        with measure_investigation() as measured:
            record = run(source)
        record["paths"] = paths
        record["telemetry"] = deliver(measured, record["investigation"], example=key, arm="replay",
                                      mode="off" if label == "bff_unavailable" else "local")
        save(folder / f"{label}.json", record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", type=Path, required=True, help="New directory for local Phoenix receipts")
    parser.add_argument("--inventory", type=Path, required=True)
    args = parser.parse_args()
    bundle = load_inventory(args.inventory)
    args.local.mkdir(mode=0o700)
    combined(args.local, bundle["combined"]["complete"])
    compare_modes(args.local)
