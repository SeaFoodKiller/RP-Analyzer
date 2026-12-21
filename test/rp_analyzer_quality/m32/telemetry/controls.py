"""Labelled synthetic transport controls only. Never include these rows in research."""

import argparse
from copy import deepcopy
import os
from pathlib import Path
from time import time_ns
from unittest.mock import patch

from rp_analyzer_agent.service import trace
from rp_analyzer_quality.m31.telemetry.publish import MissingObservation, canonical, digest, require
from .collect import LocalPhoenix
from .project import DIMENSIONS, STEPS, report_hash, study
from .publish import deliver


def fixtures(directory: Path) -> tuple[list, list]:
    """Two hand-made input aliases in each arm. These CODE values test storage only."""
    trials, scores = [], []
    for arm in ("A", "B"):
        for i in range(2):
            spool = directory / (arm + str(i))
            spool.mkdir(parents=True, mode=0o700)
            with patch.dict(os.environ, RPA_TRACE_DIR=str(spool)):
                report = dict(report_id="private-" + arm + str(i), revision=1, investigation_id="private",
                              facts=[dict(kind="actual")])
                attrs = dict(investigation="private", revision=1, execution="private", mode="recorded")
                with trace.span("investigation.execute", **attrs, model_mode="fixture"):
                    with trace.span("verify_claim", decision="REJECT", reason="OTHER_REQUEST",
                                    evidence=["private"], subject="private", exception="private"):
                        trace.annotate(role="confirmed")
                    with trace.span("publish", report_version=report["report_id"]):
                        pass
                with trace.span("authorized_readback", **attrs):
                    trace.annotate(report_version=report["report_id"], projection=report)
                execution = trace.events(spool)[0]["attrs"]["execution"]
            identity = dict(arm=arm, example=i, rep=1, execution=execution, report_version=report["report_id"])
            trials.append(dict(identity, trace_dir=str(spool), published=report, readback=report, mode="recorded"))
            clock = [time_ns() for _ in range(5)]
            steps = [dict(name=name, start_ns=clock[j], end_ns=clock[j + 1]) for j, name in enumerate(STEPS)]
            strict = int(i == 1 or arm == "A")
            dims = dict.fromkeys(DIMENSIONS, 1)
            dims.update(scope=strict, gaps=None)
            reasons = dict.fromkeys(DIMENSIONS, "SUPPORTED")
            reasons.update(scope="SUPPORTED" if strict else "TARGET_OR_TIME", gaps="NOT_APPLICABLE")
            scores.append(dict(identity, grader_sha256=digest("probe"), projection_sha256=report_hash(report),
                               dimensions=dims, reasons=reasons, start_ns=clock[0], end_ns=clock[-1],
                               steps=steps, strict=strict, critical=0))
    return trials, scores


class SmallPages(LocalPhoenix):
    page_size = 1


class LoseRunAcknowledgement(SmallPages):
    def request(self, path, body=None):
        data = super().request(path, body)
        if body and path.endswith("/runs"):
            raise TimeoutError("acknowledgement dropped after persistence")
        return data


class TruncatedPage(SmallPages):
    def get(self, path):
        data = super().get(path)
        if "/spans?" in path and data.get("next_cursor"):
            data["data"] = []
        return data


class TamperedCopy(LocalPhoenix):
    """Corrupt only a GET response in memory. An invalid inventory must not trigger repair."""

    def get(self, path):
        data = super().get(path)
        if path.endswith("/json") and self.fault == "wrong_report":
            data[0]["output"]["report"] = data[1]["output"]["report"]
        if path.endswith("/json") and self.fault == "wrong_score":
            data[0]["annotations"][0]["score"] = -1
        if "/spans?" in path and self.fault == "leak":
            data["data"][0]["attributes"]["http.url"] = "private"
        if "/spans?" in path and self.fault == "exception":
            data["data"][0]["events"] = [{"name": "exception"}]
        return data


def must_fail(reason, function, *args):
    try:
        function(*args)
    except reason:
        return
    raise AssertionError("fault control unexpectedly passed")


def controls(directory: Path, key: Path) -> None:
    directory.mkdir(mode=0o700, parents=True)
    trials, scores = fixtures(directory)
    settings = ("probe", digest("probe")[:40], digest("fixture"))
    plan = study(trials, scores, *settings)
    require(b"private" not in canonical(plan), "leaked private field")
    for field in ("execution", "report_version", "projection_sha256"):
        broken = deepcopy(scores)
        broken[0][field] = "wrong"
        must_fail(ValueError, study, trials, broken, *settings)
    args = (plan, directory, key)
    must_fail(TimeoutError, deliver, *args, "publish", LoseRunAcknowledgement)
    must_fail(ValueError, deliver, *args, "publish", SmallPages)
    must_fail(MissingObservation, deliver, *args, "verify", SmallPages)
    print("repair", deliver(*args, "publish", SmallPages))
    must_fail(ValueError, deliver, *args, "publish", TruncatedPage)
    for fault in ("wrong_report", "wrong_score", "leak", "exception"):
        with patch.object(TamperedCopy, "fault", fault, create=True):
            must_fail(ValueError, deliver, *args, "publish", TamperedCopy)
        print(fault, "rejected")
    result = deliver(*args, "publish", SmallPages)
    require(result["writes"] == 0 and result["continuations"] > 0, "duplicate deliveries")
    print("repeat", result)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--key", type=Path, required=True)
    args = parser.parse_args()
    controls(args.directory, args.key)
