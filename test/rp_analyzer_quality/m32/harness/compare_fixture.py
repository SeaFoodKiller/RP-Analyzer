"""Reconcile four sealed fixture trials before inspecting independent scores or export receipts."""

import argparse
import json
from pathlib import Path

from rp_analyzer_agent.service import trace

from ...m30.demo import check
from .receipts import digest


def fingerprint(trial: dict, directory: Path) -> dict:
    report = trial["readback"]
    check(trial["arm"] == "B" and trial["rep"] == 1 and trial["mode"] == "replay_service"
          and trial["model_mode"] == "fixture" and "model_fallback" in report["limitations"],
          "expected deterministic fallback after the fixture")
    check(report == trial["published"] and trial["report_version"] == report["report_id"],
          "fixture publication drift")
    saved = json.loads((directory / "verification.json").read_bytes())
    events = trace.events(directory / "trace")
    roots = [e for e in events if e["name"] == "investigation.execute"]
    proposals = [e for e in events if e["name"] == "propose"]
    publications = [e for e in events if e["name"] == "publish"]
    reads = [e for e in events if e["name"] == "authorized_readback"]
    check(len(roots) == len(proposals) == len(publications) == 1 and len(reads) == 2, "wrong call counts")
    secret = (directory / "trace/aliases.key").read_bytes()
    version = trace.alias(secret, "report_version", report["report_id"])
    check(all(e["attrs"]["report_version"] == version for e in publications + reads)
          and all(e["attrs"]["projection"] == trace.alias(secret, "projection", report) for e in reads),
          "trace/report mismatch")
    proposal = proposals[0]["attrs"]
    check(all(e["attrs"]["outcome"] == "finished" for e in roots + proposals + publications + reads)
          and roots[0]["attrs"]["execution"] == trial["execution"] and proposal["model_mode"] == "fixture"
          and proposal["decision"] == "REJECT" and proposal["calls"] == 0, "unexpected model dispatch")
    # Keep every business field, reference, read outcome and query. Only run-specific identity varies.
    normalized = {k: v for k, v in report.items() if k not in {"report_id", "committed_at", "investigation_id"}}
    attempts = [{k: v for k, v in row.items() if k != "checksum"} for row in saved["observations"]]
    return dict(example=trial["example"], report_sha256=digest(normalized), visible_sha256=digest(trial["visible"]),
                facts_sha256=digest(trial["pre_projection"]), decisions_sha256=digest(trial["decisions"]),
                template_sha256=proposal["template_digest"], attempts_sha256=digest(attempts),
                views_sha256=digest(saved["views"]), audit_sha256=digest(saved["audit"]),
                worker_gets=len(attempts), view_gets=len(saved["views"]), authorized_gets=len(reads),
                publications=len(publications), fixed_proposals=len(proposals), real_requests=proposal["calls"],
                provider_charges=0)


def compare(proof: Path) -> dict:
    results, bindings = {}, {}
    for mode in ("off", "normal", "unreachable", "timeout"):
        parent = (proof / ("harness-" + mode)).resolve()
        trial, = json.loads((parent / "trials.json").read_bytes())
        directory = Path(trial["trace_dir"]).resolve().parent
        check(directory.parent == parent and json.loads((directory / "trial.json").read_bytes()) == trial,
              "foreign trial")
        results[mode] = fingerprint(trial, directory)
        bindings[mode] = dict(execution=trial["execution"], report_sha256=digest(trial["readback"]))
    check(len({digest(r) for r in results.values()}) == 1, "service changed between fixture runs")
    check(len({r["execution"] for r in bindings.values()}) == len(bindings), "reused execution")
    return dict(bindings=bindings, service=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proof", type=Path, required=True)
    print(json.dumps(compare(parser.parse_args().proof), indent=2))
