"""Measure four exporter modes against four independently sealed fixed-response service runs."""

import argparse
import json
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from time import monotonic

from rp_analyzer_quality.m31.telemetry.publish import canonical, exact, require
from .collect import LocalPhoenix
from .project import read, report_hash, study
from .publish import deliver, last_record


def fail_connection(plan: dict, out: Path, mode: str) -> dict:
    """Reserve a loopback port. Decline TCP or accept the handshake and withhold the response."""
    with socket.socket() as endpoint, TemporaryDirectory() as temp:
        endpoint.bind(("127.0.0.1", 0))
        if mode == "timeout":
            endpoint.listen(1)
        fake = Path(temp) / "dummy.key"
        fake.write_text("test-only")
        fake.chmod(0o600)

        class FaultCollector(LocalPhoenix):
            port = endpoint.getsockname()[1]
            timeout = 0.25

        if mode == "unreachable":
            endpoint.close()

        start = monotonic()
        try:
            deliver(plan, out, fake, "publish", FaultCollector)
        except (ConnectionRefusedError, TimeoutError) as error:
            elapsed = round(1000 * (monotonic() - start))
            expected = TimeoutError if mode == "timeout" else ConnectionRefusedError
            require(isinstance(error, expected) and elapsed < 3000, "unexpected outage behavior")
            receipt = last_record(out / "outcomes.ndjson")
            require(receipt["writes"] == 0 and receipt["reads"] == 1, "unexpected retry")
            return dict(receipt, elapsed_ms=elapsed, lost_spans=receipt["spans"])
        raise AssertionError("fault collector unexpectedly available")


def compare(proof: Path, out: Path, key: Path, candidate: str, pack: str) -> dict:
    comparison = read(proof / "harness-fixture-meta/comparison.json")
    results = {}
    baseline = None
    for mode in ("off", "normal", "unreachable", "timeout"):
        trials = read(proof / f"harness-{mode}/trials.json")
        scores = read(proof / f"evaluation/harness-{mode}.scores.json")
        trial, = trials
        score, = scores
        require(trial["model_mode"] == "fixture", "missing fixed model proposal")
        exact(comparison["bindings"][mode], dict(execution=trial["execution"],
              report_sha256=score["projection_sha256"]), "detached service or score receipt")
        service = comparison["service"][mode]
        report = {k: v for k, v in trial["readback"].items() if k not in (
            "report_id", "committed_at", "investigation_id",
        )}
        require(report_hash(report) == service["report_sha256"] and service["publications"] == 1
                and service["fixed_proposals"] == 1 and service["real_requests"] == service["provider_charges"] == 0,
                "business accounting mismatch")
        code = {k: score[k] for k in ("strict", "dimensions", "reasons", "critical", "grader_sha256")}
        current = dict(service=service, code=code)
        baseline = baseline or current
        exact(current, baseline, "fixed-response parity")
        plan = study(trials, scores, "control", candidate, pack)
        if mode in {"normal", "off"}:
            receipt = deliver(plan, out / mode, key, "publish" if mode == "normal" else "off")
            receipt["lost_spans"] = 0
        else:
            receipt = fail_connection(plan, out / mode, mode)
        results[mode] = dict(receipt, execution=trial["execution"])
    return dict(candidate=candidate, pack=pack, parity=baseline, export=results)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("proof", "out", "key"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("candidate", "pack"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    verdict = compare(args.proof, args.out, args.key, args.candidate, args.pack)
    (args.out / "comparison.json").write_bytes(canonical(verdict))
    print(json.dumps(verdict["export"], sort_keys=True))
