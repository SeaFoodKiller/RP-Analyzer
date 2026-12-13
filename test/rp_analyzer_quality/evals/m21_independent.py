"""Check already saved M2.1 reports. No imports from the application, investigation or live calls."""

import argparse
from contextlib import contextmanager
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

from .admission import utc
from .datasets.dev.make_m1 import build
from .datasets.dev.m21.inputs import combined_cases
from .graders.history import ROUTES, counts_match
from .graders.m1 import ADVICE
from .graders.m21 import grade


def load(path: Path) -> dict:
    return json.loads(path.read_bytes())


def check(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def instant(value: str) -> datetime:
    try:
        return utc(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("invalid UTC time") from None


def verify_modes(folder: Path) -> None:
    """Compare three executions, allowing only a new correlation ID in the business state."""
    cases = {row["case_id"]: row for row in build()}
    for key in ("C02", "C03"):
        comparisons = []
        for mode in ("off", "local", "failed"):
            record = load(folder / f"{key}-{mode}.json")
            state, replies = record["result"], record["returns"]
            scores = grade(cases[key], state, replies)
            check(record["scores"] == scores and all(scores.values()), "independent score")
            stable = json.dumps(state, sort_keys=True).replace(state["request"]["investigationId"], "<run>")
            comparisons.append((stable, replies, scores))
        check(comparisons[0] == comparisons[1] == comparisons[2], "export changed investigation")


@contextmanager
def submitted_record():
    """Reject a malformed submission without exposing any raw field values."""
    try:
        yield
    except (AttributeError, IndexError, KeyError, TypeError, OverflowError):
        raise ValueError("malformed investigation record") from None


def verify_access(access: dict, operations: list[str], *, live: bool) -> list[dict]:
    """Check the identity request before each retrieval and the reserved last permission check."""
    sent, counts = access["requests"], access["counts"]
    expected = [entry for op in operations for entry in ("identity", op)] + ["identity"]
    check([r["operation"] for r in sent] == expected, "physical sequence")
    check(all(r["status"] == (503 if r["operation"] == "bff" else 200) for r in sent), "transport status")
    check(all(r["outcome"] == ("unavailable" if r["operation"] == "bff" else "complete")
              for r in sent if r["operation"] != "logs"), "physical outcome")
    times = [instant(r["capturedAt"]) for r in sent]
    check(times == sorted(times), "receipt order")
    check(all(type(row[key]) is int for row in sent if row["operation"] == "logs"
              for key in ("page", "target", "total", "returned")), "page counts")
    check(len(sent) == access["http_limit"] and access["remaining"] == 0, "request budget")
    bff = operations.count("bff")
    check(counts == dict(http=len(sent) if live else 0, simulation=0 if live else len(sent),
                         permissions=len(operations) + 1, failures=bff, bff=bff, retries=0,
                         additional_pages=int(operations.count("logs") == 3)), "request counts")
    return [r for r in sent if r["operation"] == "logs"]


def verify_items(state: dict, access: dict, target: dict, ids: list[int]) -> dict[int, dict]:
    """Bind the submitted attempt and related items to the scope and detail receipts."""
    request = state["request"]
    check(request["authority"] == "rp-reader" and request["launchId"] == target["launch"]
          and request["attemptId"] == target["original"] and request["goal"] == "investigate_failure"
          and all(request[k] == target[k] for k in ("project", "environment"))
          and instant(request["cutoff"]) == instant(target["cutoff"]), "target")
    details = [e for e in state["evidence"] if e["source"] == "items"]
    items = {e["itemId"]: e for e in details}
    check(len(set(ids)) == len(ids) == len(details)
          and items.keys() == set(ids), "item identities")
    original = items[target["original"]]
    check(original["status"] == "FAILED" and original["uuid"] == target["original_uuid"]
          and original["type"] == "TEST", "original failure")
    sent = access["requests"]
    check([r["target"] for r in sent if r["operation"] == "item"] == ids
          and all(r["target"] == target["launch"] for r in sent if r["operation"] in ("launch", "retries", "children"))
          and [r["target"] for r in sent if r["operation"] == "suite"] == [original["parent"]], "item receipts")
    for owner, row in items.items():
        check(type(owner) is int and owner > 0 and row["id"] == f"item:{owner}" and row["complete"] is True
              and row.get("launchId", target["launch"]) == target["launch"], "item ownership")
        latest = min(instant(row["capturedAt"]), instant(request["cutoff"]))
        check(instant(row["eventTime"]) <= instant(row["endTime"]) <= latest, "item time")
    return items


def verify_query(step: dict, query: dict, pages: list[dict]) -> None:
    """Reconstruct this owner's coverage from actual receipts before trusting a claim."""
    total = pages[0]["total"]
    count = sum(p["returned"] for p in pages)
    coverage = dict(total=total, returned=count, pages=[p["page"] for p in pages], pageSize=20)
    outcome = "partial" if count < total else "complete" if total else "empty"
    check(instant(query["capturedAt"]) >= instant(pages[-1]["capturedAt"]), "query time")
    check(step["outcome"] == query["outcome"] == outcome and query["complete"] is (count == total),
          "log read outcome")
    check(all(type(c["returned"]) is type(c["total"]) is int and all(type(p) is int for p in c["pages"])
              for c in (step["coverage"], query["coverage"])), "log coverage")
    check(step["coverage"] == query["coverage"] == coverage and query["eventTime"] is None, "log coverage")


def verify_report(state: dict, expected: dict, owners: list[int], pages: list[dict], *,
                  short: bool = False) -> None:
    """Trace all published values and verified decisions to their individual source reads."""
    request, report = state["request"], state["report"]
    original = request["attemptId"]
    stop = "budget_exhausted" if short else "complete"
    check(report["stopReason"] == state["steps"][-1]["reason"] == stop and
          report["nextCheck"] == ADVICE.get(stop) and report["attemptId"] == original and
          report["cutoff"] == request["cutoff"] and not report["hypotheses"] and
          set(report["limitations"]) == ({"budget_exhausted", "partial"} if short else set()), "stop or advice")
    calls, final = state["steps"][:-1], state["steps"][-1]
    run_id = request["investigationId"]
    check(isinstance(run_id, str) and run_id.strip() and request["profile"] == state["version"] == "m1.v1",
          "investigation identity")
    check(all(type(v) is int for step in state["steps"] for budget in ("charged", "remaining")
              for v in step[budget].values()), "logical budget")
    check(final["action"] == "stop" and final["step"] == len(calls) + 1 and not final["refs"]
          and final["charged"] == dict(actions=0, reads=0) and final["skill"] is None
          and not any(k in final for k in ("operation", "requestId", "itemId", "outcome", "coverage"))
          and set(final["missing"]) == set(report["limitations"]), "terminal step")
    check(state["limits"]["actions"] == state["limits"]["reads"] == 3, "logical limits")
    check([(s["operation"], s["itemId"]) for s in calls] ==
          [("items", original), *(("logs", owner) for owner in owners)], "logical read sequence")
    evidence = {e["id"]: e for e in state["evidence"]}
    retained = [ref for s in calls for ref in s["refs"]]
    check(len(evidence) == len(state["evidence"]) == len(retained) and set(retained) == evidence.keys(),
          "unreconciled evidence")
    for index, step in enumerate(calls, 1):
        check(step["action"] == "run" and type(step["step"]) is int and step["step"] == index
              and step.get("requestId") == f"{run_id}-{index}", "executed request")
        check((step["skill"], step["reason"]) == ROUTES[step["operation"]]
              and step["version"] == step["policy"] == state["skills"][step["skill"]] == state["version"],
              "read route")
        if step["operation"] == "items":
            check(step["outcome"] == "complete" and counts_match(step["coverage"], len(step["refs"])),
                  "item read outcome")
        else:
            owner = step["itemId"]
            verify_query(step, evidence[f"logs:{owner}"], [p for p in pages if p["target"] == owner])
        check(step["charged"] == dict(actions=1, reads=1) and
              step["remaining"] == dict(actions=3-index, reads=3-index), "logical budget")
        for ref in step["refs"]:
            row = evidence[ref]
            check(row["attemptId"] == original and row["source"] == step["operation"]
                  and row["redacted"] is True and row["version"] == state["version"]
                  and row["scope"] == {k: request[k] for k in ("project", "environment", "instance", "launchId")}
                  and (step["operation"] == "items" or row["itemId"] == step["itemId"]), "reference ownership")
    check(final["remaining"] == state["remaining"] == calls[-1]["remaining"], "final budget")
    claims = {c["id"]: c for c in state["claims"]}
    decisions = {d["claimId"]: d for d in state["decisions"]}
    check(len(state["claims"]) == len(state["decisions"]) == len(report["facts"]) == len(expected)
          and claims.keys() == decisions.keys() == set(report["facts"]) == expected.keys(), "publication")
    reasons = dict(attempt_failed="bound_attempt", retry_status="unique_retry",
                   status_mismatch="bound_assertion", logs_empty="complete_empty")
    for key, (values, refs) in expected.items():
        claim, decision = claims[key], decisions[key]
        check(claim["kind"] == key and claim["values"] == values and claim["attemptId"] == original
              and claim["rule"] == state["version"] and claim["versions"] == {k: evidence[k]["version"] for k in refs}
              and len(claim["support"]) == len(decision["checked"]) == len(refs)
              and set(claim["support"]) == set(decision["checked"]) == refs <= evidence.keys()
              and not claim["oppose"] and not decision["missing"] and decision["published"] is True
              and decision["disposition"] == "verified", "citation or decision")
        check(decision["reason"] == reasons[key], "decision reason")


def verify_nested(record: dict, target: dict, *, live: bool, short: bool = False, bff: bool = False) -> None:
    with submitted_record():
        state, access = record["investigation"], record["access"]
        operations = ["launch", "item", "suite", "children", "item", "item"] + ["logs"] * (2 if short else 3)
        pages = verify_access(access, operations + (["bff"] if bff else []), live=live)
        a, b = pages[0]["target"], pages[1]["target"]
        first = target["original"]
        wanted = [(a, 1, 0, 0, "empty"), (b, 1, 20, 21, "partial")] + ([] if short else [(b, 2, 1, 21, "complete")])
        check([(p["target"], p["page"], p["returned"], p["total"], p["outcome"]) for p in pages] == wanted,
              "physical pages")
        items = verify_items(state, access, target, [first, a, b])
        check(all(i["launchId"] == target["launch"] for i in items.values())
              and all(items[owner]["parent"] == first and items[owner]["type"] == "STEP"
                      and instant(items[first]["eventTime"]) <= instant(items[owner]["eventTime"])
                      and instant(items[owner]["endTime"]) <= instant(items[first]["endTime"]) for owner in (a, b)), "parent")
        expected = {"attempt_failed": ({"status": "FAILED"}, {f"item:{first}"})}
        events = [e for e in state["evidence"] if "assertion" in e]
        check(len(events) == int(not short), "assertion count")
        if not short:
            event, = events
            assertion = (dict(id="state-1", expected="READY", actual="PENDING") if live
                         else dict(id="queue-7", expected="DONE", actual="QUEUED"))
            check(event["assertion"] == assertion and event["page"] == 2 and event["itemId"] == b, "last page")
            check(event["source"] == "logs" and event["complete"] is True and event["id"].startswith("log:"),
                  "assertion evidence")
            observed = instant(event["eventTime"])
            check(instant(items[b]["eventTime"]) <= observed <= instant(items[b]["endTime"])
                  and observed <= instant(pages[-1]["capturedAt"]) <= instant(event["capturedAt"]),
                  "assertion time")
            if not live:
                check((a, b, event["id"]) == (75, 79, "log:910"), "synthetic log owner and ID")
            values = dict(assertionId=assertion["id"], expected=assertion["expected"], actual=assertion["actual"])
            expected["status_mismatch"] = values, {f"item:{first}", f"item:{b}", f"logs:{b}", event["id"]}
        verify_report(state, expected, [a, b], pages, short=short)


def verify_controls(folder: Path) -> None:
    verify_modes(folder)
    example = combined_cases()["complete"]
    full, short, fault = [load(folder / f"{name}.json") for name in ("full", "short", "bff_unavailable")]
    for record in (full, short, fault):
        verify_nested(record, example["target"], live=False, short=record is short, bff=record is fault)
        check(len(record["paths"]) == record["access"]["counts"]["simulation"], "actual attempts")
        for path in record["paths"]:
            check(path in example["responses"] or record is fault and path == "/navigation", "unassigned read")
    paths = full["paths"]
    check(paths[::2] == ["/api/users"] * 10 and set(paths) == example["responses"].keys(), "query inventory")
    check("item=79&page.page=2" in paths[-2] and short["paths"] == paths[:-3] + ["/api/users"], "unfunded page")
    check(fault["paths"] == full["paths"] + ["/navigation", "/api/users"], "BFF sequence")
    for field in ("claims", "decisions", "report"):
        check(full["investigation"][field] == fault["investigation"][field], "BFF changed conclusions")


def verify_live(folder: Path, scopes: Path) -> None:
    """Check retained local targets and the ordered digest independently pinned by S1 admission."""
    nested = load(folder / "s1.json")
    verify_nested(nested, load(scopes / "m21-target-s1.json"), live=True)
    pin = load(scopes / "m20-s1-scope.json")
    subject, a, b = [s["itemId"] for s in nested["investigation"]["steps"][:-1]]
    items = {e["itemId"]: e["uuid"] for e in nested["investigation"]["evidence"] if e["source"] == "items"}
    check(items == {subject: pin["parent_uuid"], a: pin["a_uuid"], b: pin["b_uuid"]}, "S1 item identities")
    ordered = nested["access"]["ordered_sha256"]
    expected = "8cf5161d529082e54efdca47de93530f3b02716192e93fc5309b339074308908"
    check(ordered == {str(a): sha256(b"[]").hexdigest(), str(b): expected}, "S1 ordered log IDs")
    for number, status in ((1, "PASSED"), (2, "FAILED")):
        scope = load(scopes / f"m21-retry-{number}.json")
        record = load(folder / f"{number}.json")
        verify_retry(record, scope, status, live=True)


def verify_retry(record: dict, scope: dict, status: str, *, live: bool) -> None:
    """A prior detail lacking launchId requires a unique link from the corroborated final."""
    with submitted_record():
        state, access = record["investigation"], record["access"]
        page, = verify_access(access, ["launch", "item", "retries", "suite", "item", "logs"], live=live)
        first, final = scope["original"], scope["final"]
        items = verify_items(state, access, scope, [first, final])
        prior, later = items[first], items[final]
        check(first == page["target"] and page["page"] == 1 and page["outcome"] == "empty"
              and page["total"] == page["returned"] == 0
              and access["ordered_sha256"] == {str(first): sha256(b"[]").hexdigest()}, "original search")
        check(later["uuid"] == scope["final_uuid"] and later["status"] == status
              and later["launchId"] == scope["launch"] and later["parent"] == prior["parent"]
              and later["testCaseId"] == prior["testCaseId"] and instant(prior["endTime"]) < instant(later["eventTime"])
              and later["retries"] == [dict(id=first, uuid=prior["uuid"], status="FAILED")], "retry lineage")
        refs = {f"item:{first}", f"item:{final}"}
        verify_report(state, {
            "attempt_failed": ({"status": "FAILED"}, refs),
            "retry_status": ({"itemId": final, "status": status}, refs),
            "logs_empty": ({"itemId": first}, refs | {f"logs:{first}"}),
        }, [first], [page])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controls", type=Path, required=True)
    parser.add_argument("--live", type=Path)
    parser.add_argument("--scopes", type=Path)
    args = parser.parse_args()
    if bool(args.live) != bool(args.scopes):
        parser.error("Supply --live and --scopes together")
    verify_controls(args.controls)
    print("Verified six export controls and three simulated investigations")
    if args.live:
        verify_live(args.live, args.scopes)
        print("Verified three live reports")
