"""Check the report, the service ledger and every GET observed by the synthetic RP."""

from collections import Counter
from copy import deepcopy
import json
import signal

from ...m30.data.inputs import ORIGINAL, RETRY
from ...m30.evaluation.contract import require
from ...m30.evaluation.harness import A, B, BASE, DASH, TARGET, wait_for
from ...m30.evaluation.reconcile import compare_generation

from .lab import LogLab
from .source import LAST, STEPS, WITNESS


def kinds(report):
    return {f["kind"] for f in report["facts"]}


def corroborate(report, kind, text, location):
    require(any(f["kind"] == kind and text in f["summary"]
                and any(ref.startswith(location) for ref in f["evidence_refs"])
                for f in report["facts"]), f"missing {kind} {text} at {location}")


def comparison(report):
    last = f"item:{ORIGINAL}:page:2:log:41000:cp:"
    for kind, value in (("expected", "900"), ("actual", "800"), ("derived", "-100")):
        corroborate(report, kind, value + " HKD", last)


def check_failure(lab, snapshot, reason):
    job, = snapshot["jobs"]
    status = lab.call(BASE + "/" + job["job"], project=A)
    state = "expired" if reason == "DEADLINE_EXCEEDED" else "stopped"
    require((job["state"], job["reason"]) == (state, reason), f"expected {state} {reason}")
    require(status["status"] == state.upper() and status["reason"] == reason, "stop reason on wire")
    require(not status["report_available"] and not snapshot["reports"], "no publication on stop")
    require(lab.report(job["job"], expected=409)["code"] == "NO_REPORT", "no stale view")


def read_scope(lab: LogLab, scenario: str):
    lab.choose(scenario)
    job = lab.submit()["investigation_id"]
    lab.worker()
    snapshot = lab.settle()
    report = lab.report(job)
    stored, = snapshot["reports"]
    parent, = [s for s in stored["result"]["steps"] if s.get("operation") == "logs" and s["itemId"] == ORIGINAL]
    gaps = set(report["limitations"])
    steps = [a["target"] for a in snapshot["actions"] if a["operation"] == "logs"]
    extra = scenario in ("at_limit", "beyond_limit")
    owners = [ORIGINAL, *STEPS, *([89805, 89806] if extra else [])]
    require(steps == owners, "parent plus each eligible child exactly once")
    if scenario == "retry":
        corroborate(report, "retry_status", "passed", f"item:{RETRY}")
        require(not any(a["operation"] == "logs" and a["target"] in (RETRY, 89901)
                        for a in snapshot["attempts"]), "never query retry evidence")
        require("777 HKD" not in json.dumps(report), "no retry evidence")
    require(len(snapshot["actions"]) == 1 + len(owners), "paid inventory and bounded log reads")
    require(snapshot["jobs"][0]["spec"]["actions"] == snapshot["jobs"][0]["spec"]["reads"] == 8,
            "pinned logical budget")
    require("logs_empty" not in kinds(report), "other owners have observations")
    require(not {"effective", "confirmed", "order"} & kinds(report), "no execution or chronology invented")
    require(all("ACCT-01" in f["summary"] for f in report["facts"] if f["kind"] == "request"),
            "bind both requests to ACCT-01 despite duplicate display names")
    corroborate(report, "request", "1 lot R1", "item:89801:page:1:log:42000:")
    corroborate(report, "request", "2 lots R2", "item:89804:page:1:log:42003:")
    corroborate(report, "accepted", "ACCT-02", "item:89802:page:1:log:42001:")
    if scenario not in ("empty", "denied"):
        corroborate(report, "entity", "2025-12-31", f"item:{ORIGINAL}:page:1:log:41020:")
    if scenario in ("empty", "denied", "timeout", "missing", "damaged"):
        require(not {"expected", "actual", "derived"} & kinds(report), "no comparison without its only support")
    if scenario == "empty":
        require(parent["outcome"] == "empty" and parent["coverage"]["total"] == 0, "known zero")
    elif scenario == "denied":
        require(parent["outcome"] == "denied" and parent["coverage"]["total"] is None
                and "denied" in gaps, "scoped denial retracts the first page too")
    elif scenario in ("missing", "timeout"):
        require(parent["outcome"] == "partial"
                and parent["coverage"] == dict(total=21, returned=20, pages=[1], pageSize=20),
                "bounded partial coverage")
        require({"partial", "not_found" if scenario == "missing" else "timeout"} <= gaps, "distinct page failure")
    else:
        require(parent["coverage"] == dict(total=21, returned=21, pages=[1, 2], pageSize=20),
                "physical rows not assertion count")
        if scenario == "damaged":
            require("invalid_assertion" in gaps, "malformed legacy assertion")
        elif scenario == "beyond_limit":
            require("budget_exhausted" in gaps and "derived" not in kinds(report), "bounded incomplete report")
            require(any("89807" in gap for gap in gaps), "name the unread step")
            require(not any(a["operation"] == "logs" and a["target"] == 89807 for a in snapshot["attempts"]),
                    "unread step did not spend log calls")
        elif scenario == "conflict":
            for owner in (ORIGINAL, WITNESS):
                corroborate(report, "conflict", "", f"item:{owner}:")
            require(not {"actual", "derived"} & kinds(report), "no conflict winner")
            lab.choose("withdraw_opposition")
            lab.report(job, expected=403)
        else:
            comparison(report)
            require(("ambiguous_order" in gaps) == (scenario == "tie"), "same millisecond uncertainty")
            if scenario == "stable":
                check_budget(snapshot)
                for changed in ("title", "body", "heading", "denied", "revoked"):
                    lab.choose(changed)
                    lab.report(job, expected=403 if changed in ("denied", "revoked") else 503)
                lab.choose()
                require(report == lab.report(job), "read access restored for the exact published content")
                intent, = [f for f in report["facts"] if f["kind"] == "intent"]
                ref, = intent["evidence_refs"]
                source, offsets = ref.split(":cp:")
                start, end = map(int, offsets.split("-"))
                require(source == f"item:{ORIGINAL}" and "Check VA" in "Scenario: Check VA"[start:end],
                        "intent citation resolves to the original title including its prefix")


def check_budget(snapshot):
    by_use = Counter(a["purpose"] for a in snapshot["attempts"])
    # 8 hierarchy calls + 6 log pages, each preceded by identity. One graph
    # close, then two publication passes each with a final membership check.
    require(by_use == dict(observe=29, publish=56, final=2), "14 paths, two publication checks")
    require(Counter(a["operation"] for a in snapshot["attempts"])["identity"] == 45, "exact membership count")
    require([a["purpose"] for a in snapshot["attempts"] if a["path"] == LAST]
            == ["observe", "publish", "publish"], "last page checked twice before publication")


def without_text_digest(attempt):
    projection = deepcopy(attempt["response"])
    row = projection["content"][0] if "content" in projection else projection
    row.pop("text_digest")
    return projection


def change_after_read(lab: LogLab, stage: str, change: str):
    """Mutate exactly one field after the page is durable or interpretation finishes."""
    takeover = stage == "resume"
    lab.choose("conflict" if change == "withdraw_opposition" else "stable")
    job = lab.submit()["investigation_id"]
    ahead = takeover and change != "withdraw_opposition"
    pause = dict(event="saved", purpose="observe", operation="logs", page=2) if ahead else dict(event="interpreted")
    old = lab.worker(pause, hold=not takeover)
    prefix = lab.snapshot()
    row, = prefix["jobs"]
    require(row["generation"] == 1 and row["checkpoint_id"] and not prefix["reports"], "interrupted before commit")
    if ahead:
        last = prefix["attempts"][-1]
        require(last["path"] == LAST and last["outcome"] == "ok", "page saved ahead of checkpoint")
    lab.choose("stable" if change == "low_budget" else change)
    if takeover:
        wait_for(lambda: lab.sql("SELECT 1 FROM jobs WHERE lease_until<=clock_timestamp()"))
        lab.worker()
    else:
        old.send_signal(signal.SIGCONT)
        require(old.wait(timeout=20) == 0, "same worker continued")
    snapshot = lab.settle()
    if takeover:
        compare_generation(prefix, snapshot)
    else:
        require(snapshot["jobs"][0]["generation"] == 1, "no unintended lease change")
    fresh = snapshot["attempts"][len(prefix["attempts"]):]
    require(fresh and fresh[0]["operation"] == "identity" and fresh[0]["purpose"] == stage,
            "fresh membership before reread")
    if change in ("body", "title", "heading"):
        check_failure(lab, snapshot, "SOURCE_CHANGED")
        altered = fresh[-1]
        path = altered["path"]
        saved, = [a for a in prefix["attempts"] if a["path"] == path and a["purpose"] == "observe"]
        require(altered["purpose"] == stage and altered["outcome"] == "ok", "readable changed response")
        require(altered["response"] != saved["response"], "durable fingerprint differs")
        require(without_text_digest(altered) == without_text_digest(saved), "IDs, timestamps and scope unchanged")
        require(altered["operation"] in ("children", "item") if change == "title" else path == LAST,
                "change at expected source")
    elif change in ("revoked", "low_budget"):
        check_failure(lab, snapshot, "ACCESS_REVOKED" if change == "revoked" else "BUDGET_EXHAUSTED")
    else:
        report = lab.report(job)
        if change == "stable":
            comparison(report)
            if takeover:
                seen = [a["path"] for a in prefix["attempts"] if a["operation"] != "identity"]
                replayed = [a["path"] for a in fresh if a["purpose"] == "resume" and a["operation"] != "identity"]
                require(seen == replayed, "full successful prefix including the second page")
                require(snapshot["jobs"][0]["used"] == 108, "87 normal calls, 1 membership and 10 pairs on resume")
            return
        lost = WITNESS if change == "withdraw_opposition" else ORIGINAL
        require("denied" in report["limitations"], "disclose incomplete access")
        require("derived" not in kinds(report), "no difference after withdrawing evidence")
        require("820 HKD" not in json.dumps(report), "do not expose opposing value")
        if lost == WITNESS:
            require("actual" not in kinds(report) and "800 HKD" not in json.dumps(report),
                    "withdrawal cannot choose a previously disputed actual")
        else:
            require(not {"expected", "actual"} & kinds(report)
                    and all(text not in json.dumps(report) for text in ("900 HKD", "800 HKD", "2025-12-31")),
                    "no values without sole support")
        facts = snapshot["reports"][0]["result"]["business"]["facts"]
        require(not any(f"item:{lost}:page:" in ref for fact in facts for ref in fact["evidence_refs"]),
                "withdrawn owner cannot support business facts")
        corroborate(report, "accepted", "ACCT-02", "item:89802:page:1:log:42001:")


def stale_interpretation(lab: LogLab):
    """The suspended generation already has a complete, verified SDK response."""
    target = TARGET | dict(project=B)
    job = lab.submit(caller=DASH, target=target)["investigation_id"]
    old = lab.worker(dict(event="interpreted"), hold=True)
    before = lab.check()
    calls = lab.out / (lab.name + ".calls")
    require(not before["reports"] and calls.exists() and len(calls.read_text().splitlines()) == 1,
            "one mock send before publication")
    wait_for(lambda: lab.sql("SELECT 1 FROM jobs WHERE lease_until<=clock_timestamp()"))
    lab.worker(dict(event="committed"))
    after = lab.check()
    compare_generation(before, after)
    old.send_signal(signal.SIGCONT)
    require(old.wait(timeout=20) == 0, "late generation exited")
    require(lab.check() == after, "late generation cannot write")
    repeated = lab.submit(caller=DASH, target=target, expected=200)
    require((repeated["investigation_id"], repeated["revision"]) == (job, 1), "same key maps to same revision")
    report = lab.report(job, project=B)
    require(report == lab.report(job, project=B), "historical view is stable")
    require("model_fallback" not in report["limitations"], "verified model response recovered")
    require(not {"derived", "expected"} & kinds(report), "only the mock supplied actual, no fallback comparison")
    corroborate(report, "actual", "800 HKD", f"item:{ORIGINAL}:page:1:log:51000:")
    require(len(calls.read_text().splitlines()) == 1 and len(lab.sql("SELECT 1 FROM reports")) == 1,
            "one physical mock send and one publication")
