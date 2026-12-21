"""Run the public deployment CLI against a fresh, locally owned database."""

import socket

from .admission import PEER
from .contract import require
from .harness import A, BASE, Lab, wait_for


def unavailable(lab: Lab) -> None:
    lab.call("/health/live")
    lab.call("/health/ready", expected=503)
    lab.submit(expected=503)
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        lab.restart(PGPORT=str(unused.getsockname()[1]))
        lab.call("/health/live")
        lab.call("/health/ready", expected=503)
        lab.submit(expected=503)
    lab.restart()
    require(not lab.snapshot()["jobs"], "no false receipt")
    process = lab.worker()
    wait_for(lambda: lab.raw("/health/ready")[0] == 200, process)
    lab.call("/health/ready")
    require(not lab.snapshot()["source"], "no business GET during health")
    lab.submit()
    saved = lab.settle()
    require(len(saved["reports"]) == 1, "operational recovery")
    wait_for(lambda: lab.raw("/health/ready")[0] == 503)
    lab.call("/health/live")


def rollback(lab: Lab) -> None:
    job = lab.submit()["investigation_id"]
    lab.cli("drain")
    lab.call("/health/ready", expected=503)
    lab.submit(target=PEER, key="second", expected=503)
    lab.submit(expected=200)
    lab.worker()
    saved = lab.settle()
    prior = lab.report(job)
    lab.cli("pause")
    lab.restart()
    require(lab.report(job) == prior and lab.call(f"{BASE}/{job}", project=A)["report_available"],
            "same-version readback")
    lab.cli("resume")
    require(saved["jobs"] == lab.snapshot()["jobs"], "no re-execution")
    # Alter only this disposable service version marker. The initializer may not rewrite it.
    marker = lab.sql("SELECT version FROM recovery_settings")[0]["version"]
    lab.sql("UPDATE recovery_settings SET version='unrecognized'")
    try:
        lab.cli("init", fail=True)
        require(lab.sql("SELECT version FROM recovery_settings")[0]["version"] == "unrecognized",
                "unknown store refused unchanged")
    finally:
        lab.sql("UPDATE recovery_settings SET version=%s", (marker,))
    lab.cli("init")
    require(lab.report(job) == prior, "restored marker permits read")
