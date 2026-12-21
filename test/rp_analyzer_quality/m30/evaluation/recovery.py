"""Interrupt real workers and compare their saved generation, next owner and source reads."""

import signal
import time

from .contract import require
from .harness import A, BASE, Lab, wait_for
from .reconcile import compare_generation, check_projection

PAGE = dict(event="saved", operation="logs", page=1)
PIN = dict(event="checkpoint", operation="items")


def terminal(lab: Lab, snapshot, state="committed", reason=None):
    row = snapshot["jobs"][-1]
    require((row["state"], row["reason"]) == (state, reason), f"expected {state} {reason}")
    public = lab.call(BASE + "/" + row["job"], project=A)
    expected = "COMPLETED" if state == "committed" else state.upper()
    require((public["status"], public["reason"]) == (expected, reason), "wire and SQL agree on stop")
    if state != "committed":
        require(not public["report_available"], "no report on stop")
        return
    report = lab.report(row["job"], row["revision"])
    check_projection(report, snapshot["reports"][-1], row)
    return report


def takeover(lab: Lab, event, before="stable", after=None, reason=None, *, damage=None):
    lab.choose(before)
    job = lab.submit()["investigation_id"]
    lab.worker(event)
    prefix = lab.snapshot()
    require(len(prefix["jobs"]) == 1 and prefix["jobs"][0]["generation"] == 1, "first owner")
    if event in (PIN, PAGE) or event["event"] == "before_commit":
        require(prefix["jobs"][0]["checkpoint_id"] is not None, "graph checkpoint")
    if event["event"] in ("sent", "reserved"):
        require(prefix["attempts"][-1]["outcome"] == "unknown", "unsettled charge")
    if damage == "checkpoint":
        lab.sql("UPDATE jobs SET checkpoint_hash=repeat('f',64)")
    if damage == "clock":
        lab.sql("""UPDATE attempts SET reserved_at=(
                   SELECT saved_at - interval '664854 microseconds' FROM attempts WHERE seq=1) WHERE seq=2""")
        lab.snapshot()
    if after:
        lab.choose(after)
    # Status may be inspected after the lease lapses without taking possession.
    if event["event"] != "committed":
        wait_for(lambda: lab.sql("SELECT 1 FROM jobs WHERE lease_until<=clock_timestamp()"))
        lab.call(f"{BASE}/{job}", project=A)
        require(lab.sql("SELECT generation FROM jobs")[0]["generation"] == 1, "read-only status")
    owner = lab.worker()
    if event["event"] == "committed":
        wait_for(lambda: lab.sql("SELECT 1 FROM heartbeats WHERE worker!='held-for-interruption'"), owner)
        time.sleep(0.25)
    final = lab.settle()
    if damage == "clock":
        require(prefix["jobs"][0]["deadline"] == final["jobs"][0]["deadline"], "no clock extension")
    else:
        compare_generation(prefix, final, after_commit=event["event"] == "committed")
    if after:
        new = final["source"][len(prefix["source"]):]
        require(new and all(e["scenario"] == after for e in new), "fresh reads after takeover")
    if not reason and event["event"] in ("checkpoint", "saved", "before_commit"):
        resume = [entry for entry in final["attempts"] if entry["purpose"] == "resume"]
        require(resume and resume[0]["operation"] == "identity", "reauthorize before continuing")
        used = [r["path"] for r in prefix["attempts"] if r["purpose"] == "observe"
                and r["operation"] != "identity" and r["outcome"] == "ok"]
        require(used == [r["path"] for r in resume if r["operation"] != "identity"], "reread prefix")
    terminal(lab, final, "stopped" if reason else "committed", reason)
    if after == "late":
        lab.revise(job)
        lab.worker()
        terminal(lab, lab.settle())


def competition(lab: Lab):
    lab.submit()
    lab.restart()
    lab.worker()
    lab.worker()
    saved = lab.settle()
    require(saved["jobs"][0]["generation"] == 1, "competing daemons share one claim")
    terminal(lab, saved)


def stale(lab: Lab):
    lab.submit()
    held = lab.worker(dict(event="sent", operation="logs"), hold=True)
    prefix = lab.snapshot()
    require(prefix["attempts"][-1]["outcome"] == "unknown", "old owner in flight")
    lab.restart()
    lab.worker()
    wait_for(lambda: lab.sql("SELECT 1 FROM jobs WHERE generation=2 AND state='committed'"))
    saved = lab.snapshot()
    held.send_signal(signal.SIGCONT)
    held.wait(timeout=20)
    late = lab.settle()
    compare_generation(prefix, late)
    require(saved == late, "superseded owner cannot write")
    terminal(lab, late)


def expired(lab: Lab):
    lab.submit()
    wait_for(lambda: lab.sql("SELECT 1 FROM jobs WHERE deadline<=clock_timestamp()"))
    lab.worker()
    saved = lab.settle()
    require(not saved["source"] and not saved["reports"], "expiry precedes RP")
    terminal(lab, saved, "expired", "DEADLINE_EXCEEDED")
