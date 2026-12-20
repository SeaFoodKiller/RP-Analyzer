"""Contrasting source responses. Only the independent loopback source changes."""

import signal
from .contract import require
from .harness import TARGET, Lab
from .recovery import terminal


def rejection(lab: Lab, scenario, reason):
    lab.choose(scenario)
    job = lab.submit()["investigation_id"]
    lab.worker()
    saved = lab.settle()
    terminal(lab, saved, "stopped", reason)
    require(not saved["reports"] and all(entry["operation"] != "logs" for entry in saved["source"]),
            "no redirect to logs")
    if scenario == "pending":
        lab.choose()
        lab.revise(job)
        lab.worker()
        terminal(lab, lab.settle())


def log_read(lab: Lab, scenario, target=TARGET):
    lab.choose(scenario)
    lab.submit(target=target)
    lab.worker()
    saved = lab.settle()
    report = terminal(lab, saved)
    logs = [e for e in saved["source"] if e["operation"] == "logs"]
    require(logs and all(e["target"] == target["failed_item_id"] for e in logs), "selected original only")
    facts = {c["kind"] for c in report["facts"]}
    require(("logs_empty" in facts) == (scenario == "zero"), "complete zero only")
    require(("status_mismatch" in facts) == (scenario in ("stable", "retry", "pages")), "usable assertion")
    if scenario in ("pages", "truncated", "denied", "timeout"):
        require([e["page"] for e in logs[:2]] == [1, 2], "traversed second page")
    if scenario == "denied":
        require(sum(e["page"] == 2 for e in logs) == 1 and "denied" in report["limitations"],
                "no repeat after scoped denial")
    if scenario in ("truncated", "timeout", "invalid_assertion", "denied"):
        require(report["limitations"] and report["next_check"] and report["outcome"] != "COMPLETE",
                "bounded missing evidence")
    if scenario == "retry":
        require("retry_status" in facts, "retry distinguished from original")
    return report


def publication_loss(lab: Lab):
    # Keep all original reads valid. Withdraw membership once publication is reached.
    lab.submit()
    held = lab.worker(dict(event="reserved", purpose="publish"), hold=True)
    prefix = lab.snapshot()
    require(any(r["operation"] == "logs" for r in prefix["source"]), "completed observations")
    lab.choose("revoked")
    held.send_signal(signal.SIGCONT)
    terminal(lab, lab.settle(), "stopped", "ACCESS_REVOKED")


def history_loss(lab: Lab):
    report = log_read(lab, "stable")
    job = report["investigation_id"]
    committed = lab.snapshot()
    for scenario, code in (("revoked", 403), ("identity_timeout", 503)):
        lab.choose(scenario)
        lab.report(job, expected=code)
    lab.choose()
    require(lab.report(job) == report, "read after restored access")
    saved = lab.snapshot()
    require(all(saved[k] == committed[k] for k in ("reports", "jobs", "actions", "attempts")),
            "view does not spend original budget")
