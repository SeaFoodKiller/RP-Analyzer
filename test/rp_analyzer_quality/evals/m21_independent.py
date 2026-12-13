"""Check already saved M2.1 reports. No imports from the application, investigation or live calls."""

import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

from .datasets.dev.make_m1 import build
from .datasets.dev.m21.inputs import combined_cases
from .graders.m1 import ADVICE
from .graders.m21 import grade


def load(path: Path) -> dict:
    return json.loads(path.read_bytes())


def check(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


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


def verify_access(access: dict, operations: list[str], *, live: bool) -> list[dict]:
    """Check the identity request before each retrieval and the reserved last permission check."""
    sent, counts = access["requests"], access["counts"]
    expected = [entry for op in operations for entry in ("identity", op)] + ["identity"]
    check([r["operation"] for r in sent] == expected, "physical sequence")
    check(all(r["status"] == (503 if r["operation"] == "bff" else 200) for r in sent), "transport status")
    check(len(sent) == access["http_limit"] and access["remaining"] == 0, "request budget")
    bff = operations.count("bff")
    check(counts == dict(http=len(sent) if live else 0, simulation=0 if live else len(sent),
                         permissions=len(operations) + 1, failures=bff, bff=bff, retries=0,
                         additional_pages=int(operations.count("logs") == 3)), "request counts")
    return [r for r in sent if r["operation"] == "logs"]


def verify_report(state: dict, expected: dict, owners: list[int], *, short: bool = False) -> None:
    """Trace all published values and verified decisions to their individual source reads."""
    request, report = state["request"], state["report"]
    original = request["attemptId"]
    stop = "budget_exhausted" if short else "complete"
    check(report["stopReason"] == state["steps"][-1]["reason"] == stop and
          report["nextCheck"] == ADVICE.get(stop) and report["attemptId"] == original and
          report["cutoff"] == request["cutoff"] and not report["hypotheses"] and
          set(report["limitations"]) == ({"budget_exhausted", "partial"} if short else set()), "stop or advice")
    calls, final = state["steps"][:-1], state["steps"][-1]
    check(final["action"] == "stop" and final["charged"] == dict(actions=0, reads=0), "terminal charge")
    check([(s["operation"], s["itemId"]) for s in calls] ==
          [("items", original), *(("logs", owner) for owner in owners)], "logical read sequence")
    evidence = {e["id"]: e for e in state["evidence"]}
    retained = [ref for s in calls for ref in s["refs"]]
    check(len(evidence) == len(state["evidence"]) == len(retained) and set(retained) == evidence.keys(),
          "unreconciled evidence")
    for index, step in enumerate(calls, 1):
        check(step["charged"] == dict(actions=1, reads=1) and
              step["remaining"] == dict(actions=3-index, reads=3-index), "logical budget")
        for ref in step["refs"]:
            row = evidence[ref]
            check(row["attemptId"] == original and row["source"] == step["operation"]
                  and row["scope"] == {k: request[k] for k in ("project", "environment", "instance", "launchId")}
                  and (step["operation"] == "items" or row["itemId"] == step["itemId"]), "reference ownership")
    check(final["remaining"] == state["remaining"] == calls[-1]["remaining"], "final budget")
    claims = {c["id"]: c for c in state["claims"]}
    decisions = {d["claimId"]: d for d in state["decisions"]}
    check(len(state["claims"]) == len(state["decisions"]) == len(report["facts"]) == len(expected)
          and claims.keys() == decisions.keys() == set(report["facts"]) == expected.keys(), "publication")
    for key, (values, refs) in expected.items():
        claim, decision = claims[key], decisions[key]
        check(claim["kind"] == key and claim["values"] == values and claim["attemptId"] == original
              and set(claim["support"]) == set(decision["checked"]) == refs <= evidence.keys()
              and not claim["oppose"] and not decision["missing"] and decision["published"] is True
              and decision["disposition"] == "verified", "citation or decision")


def verify_nested(record: dict, target: dict, *, live: bool, short: bool = False, bff: bool = False) -> None:
    state, access = record["investigation"], record["access"]
    operations = ["launch", "item", "suite", "children", "item", "item"] + ["logs"] * (2 if short else 3)
    pages = verify_access(access, operations + (["bff"] if bff else []), live=live)
    a, b = pages[0]["target"], pages[1]["target"]
    first = target["original"]
    check(first == state["request"]["attemptId"] and len({first, a, b}) == 3, "nested ownership")
    wanted = [(a, 1, 0, 0), (b, 1, 20, 21)] + ([] if short else [(b, 2, 1, 21)])
    check([(p["target"], p["page"], p["returned"], p["total"]) for p in pages] == wanted, "physical pages")
    request = state["request"]
    check(request["authority"] == "rp-reader" and request["launchId"] == target["launch"]
          and all(request[k] == target[k] for k in ("project", "environment"))
          and datetime.fromisoformat(request["cutoff"]) == datetime.fromisoformat(target["cutoff"]), "target")
    items = {e["id"]: e for e in state["evidence"]}
    check(items[f"item:{first}"]["uuid"] == target["original_uuid"] and
          all(items[f"item:{owner}"]["parent"] == first for owner in (a, b)), "parent")
    for owner, count, total, numbers in ((a, 0, 0, [1]), (b, 20 if short else 21, 21, [1] if short else [1, 2])):
        query = items[f"logs:{owner}"]
        check(query["coverage"] == dict(total=total, returned=count, pages=numbers, pageSize=20)
              and query["complete"] is (count == total), "logical pages")
    expected = {"attempt_failed": ({"status": "FAILED"}, {f"item:{first}"})}
    events = [e for e in items.values() if "assertion" in e]
    check(len(events) == int(not short), "assertion count")
    if not short:
        event, = events
        assertion = (dict(id="state-1", expected="READY", actual="PENDING") if live
                     else dict(id="queue-7", expected="DONE", actual="QUEUED"))
        check(event["assertion"] == assertion and event["page"] == 2 and event["itemId"] == b, "last page")
        if not live:
            check((a, b, event["id"]) == (75, 79, "log:910"), "synthetic log owner and ID")
        values = dict(assertionId=assertion["id"], expected=assertion["expected"], actual=assertion["actual"])
        expected["status_mismatch"] = values, {f"item:{first}", f"item:{b}", f"logs:{b}", event["id"]}
    verify_report(state, expected, [a, b], short=short)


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
        state, access = record["investigation"], record["access"]
        page, = verify_access(access, ["launch", "item", "retries", "suite", "item", "logs"], live=True)
        first, final = scope["original"], scope["final"]
        request = state["request"]
        check(request["launchId"] == scope["launch"] and request["project"] == scope["project"]
              and request["environment"] == scope["environment"] and request["authority"] == "rp-reader"
              and datetime.fromisoformat(request["cutoff"]) == datetime.fromisoformat(scope["cutoff"]), "target")
        check(first == request["attemptId"] == page["target"] and page["page"] == 1
              and page["total"] == page["returned"] == 0
              and access["ordered_sha256"] == {str(first): sha256(b"[]").hexdigest()}, "original search")
        items = {e["itemId"]: e for e in state["evidence"] if e["source"] == "items"}
        check(items[first]["uuid"] == scope["original_uuid"] and items[final]["uuid"] == scope["final_uuid"]
              and items[first]["status"] == "FAILED" and items[final]["status"] == status
              and datetime.fromisoformat(items[first]["endTime"]) < datetime.fromisoformat(items[final]["eventTime"]),
              "retry lineage")
        refs = {f"item:{first}", f"item:{final}"}
        verify_report(state, {
            "attempt_failed": ({"status": "FAILED"}, refs),
            "retry_status": ({"itemId": final, "status": status}, refs),
            "logs_empty": ({"itemId": first}, refs | {f"logs:{first}"}),
        }, [first])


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
