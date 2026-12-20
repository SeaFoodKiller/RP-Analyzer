"""Verify the observations, independently from any success flag emitted by a Worker."""

from collections import Counter
from datetime import datetime
from hashlib import sha256
import json

from .contract import require


def belongs(row, job):
    return (row["job"], row["revision"]) == (job["job"], job["revision"])


def check_projection(report: dict, stored: dict, job: dict) -> None:
    state = stored["result"]
    verified = state["report"]
    require(belongs(stored, job), "stored report owner")
    require((report["investigation_id"], report["revision"], report["report_id"]) ==
            (job["job"], job["revision"], stored["report_id"]), "report identity")
    require((report["launch_id"], report["failed_item_id"]) ==
            (job["launch_id"], job["failed_item_id"]), "exact report target")
    require(datetime.fromisoformat(report["committed_at"]) ==
            datetime.fromisoformat(str(stored["committed_at"])), "commit time")
    require(datetime.fromisoformat(report["cutoff"]) == datetime.fromisoformat(verified["cutoff"]), "cutoff")
    require(report["outcome"] == verified["stopReason"].upper()
            and report["next_check"] == verified["nextCheck"]
            and report["limitations"] == verified["limitations"], "verified result fields")
    claims = {c["id"]: c for c in state["claims"]}
    decisions = {d["claimId"]: d for d in state["decisions"] if d["published"]}
    evidence = {row["id"]: row for row in state["evidence"]}
    for category, disposition in (("facts", "verified"), ("hypotheses", "open")):
        require([c["claim_id"] for c in report[category]] == verified[category], category)
        for value in report[category]:
            key = value["claim_id"]
            claim = claims[key]
            refs = claim["support"] + claim["oppose"]
            require(decisions[key]["disposition"] == disposition and value["kind"] == claim["kind"]
                    and set(value["evidence_refs"]) == set(refs) <= evidence.keys(), "claim scope")
            require(all(evidence[r]["attemptId"] == job["failed_item_id"] for r in refs),
                    "attempt-specific references")
    require("attempt_failed" in verified["facts"] and "input_error" not in verified["facts"],
            "failed attempt without causal overclaim")


def reconcile(snapshot: dict, bundle: dict, *, unsent=0, reversed_time=False):
    """Compare charges with RP-side receipts. A saved unknown may or may not have reached RP."""
    journal = snapshot["source"]
    expected = Counter()
    for event in journal:
        path, scenario, project = event["path"], event["scenario"], event["project"]
        fixture = bundle["projects"][project][scenario][path]
        encoded = (json.dumps(fixture["body"], sort_keys=True, separators=(",", ":")) + "\n").encode()
        fingerprint = sha256(encoded).hexdigest() if fixture["body"] is not None else None
        require(event["status"] == fixture["status"] and event["body_sha256"] == fingerprint,
                "RP returned bytes admitted for that project")
        require(event["reader"] == "svc_" + project.removeprefix("demo_"), "RP reader")
        expected[(project, path)] += 1
    charged = Counter()
    for job in snapshot["jobs"]:
        attempts = sorted((r for r in snapshot["attempts"] if belongs(r, job)), key=lambda r: r["seq"])
        project = "demo_" + job["binding_id"].split("-")[1]
        require([a["seq"] for a in attempts] == list(range(1, job["used"] + 1))
                and job["used"] <= job["spec"]["http_limit"], "contiguous physical budget")
        prior = None
        for row in attempts:
            require(row["generation"] <= job["generation"], "attempt generation")
            if row["outcome"] != "not_sent":
                charged[(project, row["path"])] += 1
            else:
                require(row["saved_at"] >= job["deadline"], "deadline before non-send")
            if not reversed_time:
                require(prior is None or row["reserved_at"] >= prior, "reservation follows prior settlement")
                require(not row["saved_at"] or row["saved_at"] >= row["reserved_at"], "attempt ordering")
            prior = row["saved_at"] or row["reserved_at"]
        actions = [r for r in snapshot["actions"] if belongs(r, job)]
        require([r["step"] for r in actions] == list(range(1, len(actions) + 1)), "logical sequence")
        reports = [r for r in snapshot["reports"] if belongs(r, job)]
        require(len(reports) == int(job["state"] == "committed"), "atomic publication count")
        if reports:
            stored = reports[0]
            require(stored["generation"] == job["generation"] and stored["execution"] == job["execution"],
                    "current owner published")
            require(stored["committed_at"] <= job["deadline"] and job["checkpoint_id"], "terminal checkpoint")
            require(any((r["thread_id"], r["checkpoint_id"]) == (job["thread_id"], job["checkpoint_id"])
                        for r in snapshot["checkpoints"]), "native pointer")
            require(attempts[-1]["operation"] == "identity" and attempts[-1]["outcome"] == "ok",
                    "final read authorization")
            steps = stored["result"]["steps"][:-1]
            require([(r["operation"], r["target"]) for r in actions] ==
                    [(s["operation"], s["itemId"]) for s in steps], "one action per graph step")
        for view in snapshot["views"]:
            if belongs(view, job):
                charged[(project, view["path"])] += 1
    require(not expected - charged and sum((charged - expected).values()) == unsent,
            "physical receipts vs worker and view reservations")


def compare_generation(previous: dict, current: dict, *, after_commit=False):
    old, new = previous["jobs"][0], current["jobs"][0]
    require(all(old[k] == new[k] for k in ("job", "revision", "deadline", "admitted_at", "spec")),
            "original policy and deadline")
    require(new["generation"] == old["generation"] + (0 if after_commit else 1), "generation monotonicity")
    require(new["used"] >= old["used"] and all(a in current["attempts"] for a in previous["attempts"]),
            "durable debits")
    require(all(a in current["actions"] for a in previous["actions"]), "durable graph steps")
    if after_commit:
        require(previous["reports"] == current["reports"] and previous["source"] == current["source"],
                "never reclaim committed version")
