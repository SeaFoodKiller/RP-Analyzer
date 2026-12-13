"""M1-CLOSE-01 independent public admission and mutations. Never send a proposal."""

import argparse
from collections import Counter
from copy import deepcopy
from pathlib import Path
import subprocess
import sys

from ...datasets.dev import make_m1
from ...ledger import semantic_record
from .admission import ROOT, admit, digest, inspect_subject, require, strict_json
from .canary_review import INPUT, disposition, measured_usage
from .score import Grade, account_execution, assess, compare, reconcile, verify_evidence

VARIANTS = "75ab19b341320e411dc1baa88626f09506be705f58d407738189e15ceb8e057c"


def check_sources() -> list[str]:
    code = ("import sys,json\nsys.path.insert(0,sys.argv[1])\n"
            "from test.rp_analyzer_quality.evals.datasets.dev.closure import produce\n"
            "print(json.dumps([produce.variants(),produce.canary()]))")
    first, second = [subprocess.check_output([sys.executable, "-I", "-B", "-S", "-c", code, ROOT], env={})
                     for _ in range(2)]
    variants, canary = strict_json(first)
    require(first == second and digest(variants) == VARIANTS and digest(canary) == INPUT, "cold drift")
    require(len(inspect_subject(canary)) == 4 and "rule" not in canary["request"], "Canary scope")
    originals = {r["case_id"]: r for r in make_m1.build()}
    observed = {(entry["row"]["case_id"], entry["variant"]): entry["row"] for entry in variants}
    require(len(observed) == len(variants) == 30, "variant identity")
    for case in ("K02", "K03"):
        original = originals[case]
        require(observed[case, "original"] == original, "wrong case")
        for kind in ("reference", "trace"):
            for name, field, value in (("extra", "displayNote", "demo-catalog-note"),
                                       ("foreign", "project", "other"),
                                       ("late", "time", "2026-12-01T10:01:30Z")):
                expected = deepcopy(original)
                expected["evidence"][kind]["rows"][0][field] = value
                require(expected == observed[case, f"{kind}_{name}"], "unexpected calculation edit")
        scope = {k: original["request"][k] for k in ("instance", "project", "environment", "launchId")}
        project = scope | {"project": "unrelated-synthetic-project"}
        other = {"launchId": scope["launchId"] + 1}
        fields = dict(flat=scope, nested={"scope": scope}, both=scope | {"scope": scope},
                      foreign_project={"scope": project}, foreign_launch={"scope": scope | other},
                      foreign_flat=project, foreign_both=scope | {"scope": project}, foreign_flat_launch=other)
        for name, changes in fields.items():
            expected = deepcopy(original)
            expected["evidence"]["reads"][0]["logs"][0].update(changes)
            require(expected == observed[case, "log_" + name], "unexpected assertion edit")
    require(measured_usage(dict(input=0, candidate=0, thought=0, total=0)) is not None
            and measured_usage(dict(input=0, candidate=1, thought=1, total=3)) is None
            and measured_usage(dict(input=4097, candidate=0, thought=0, total=4097)) is None
            and measured_usage(dict(input=0, candidate=1, thought=16384, total=16385)) is None
            and measured_usage(None) is None, "unknown usage")
    return ["SRC-cold", "SRC-30", "SRC-Canary", "C-usage"]


def fault_controls(records: list[dict], rows: dict, refs: dict) -> list[str]:
    """Separate counterfactual ledger. Only the direct model branch can earn direct credit."""
    case = next(t["case_no"] for t in records if t["arm"] == "A"
                and t["mapping"].get(t["baseline"]) in refs[t["case_no"]])
    allowed = refs[case]
    subset = [t for t in records if t["case_no"] == case and t["arm"] == "B1"]
    require(len(subset) == 3, "fault repetitions")
    pairs = []
    for trial, failure in zip(subset, ("TIMEOUT", "TRANSPORT", "TIMEOUT"), strict=True):
        edit = deepcopy(trial)
        edit["proposal"].update(status=failure, reason=failure, returned_model=None,
                                log_ref=None, schema_checked=False, schema_valid=None)
        edit["navigation"].update(origin="fallback", reason=failure, pointer=edit["baseline"],
                                  reference="unchecked")
        _, mapping, _ = verify_evidence(edit, rows[case], edit["rep"])
        a = assess(mapping[edit["baseline"]], allowed, "A")
        tech, _, b = disposition(edit, "B1", mapping, allowed)
        require(tech == "FAILED" and b.fallback and not b.direct, "technical fallback")
        pairs.append((a, b))
    require(compare(pairs)["both"] == 3 and compare(pairs)["direct_wins"] == 0, "three rescues")
    passed = ["L01-three-rescues"]
    for fault in ("identity", "foreign", "irrelevant", "null", "unknown", "revoked"):
        edit = deepcopy(subset[0])
        _, mapping, _ = verify_evidence(edit, rows[case], edit["rep"])
        nav, proposal = edit["navigation"], edit["proposal"]
        other = next(key for key, source in mapping.items() if source not in allowed)
        if fault == "identity":
            proposal.update(returned_model="gemini-3.5-flash-lite", status="IDENTITY", reason="IDENTITY",
                            schema_valid=None, schema_checked=False, log_ref=None)
            nav.update(origin="fallback", reason="IDENTITY", reference="unchecked", pointer=edit["baseline"])
        elif fault == "foreign":
            proposal.update(log_ref="rffffffffffffffff")
            nav.update(origin="fallback", reason="unknown_handle", reference="failed", pointer=edit["baseline"])
        elif fault == "unknown":
            edit["proposal"] = dict(status="DELIVERY_UNKNOWN", reserved=True)
            nav.update(origin="fallback", reason="DELIVERY_UNKNOWN", reference="unchecked", pointer=edit["baseline"])
        elif fault == "revoked":
            edit["state"] = "blocked"
            nav.update(origin="withheld", reason="revoked", pointer=None)
        else:
            proposal.update(log_ref=other if fault == "irrelevant" else None)
            nav.update(pointer=proposal["log_ref"])
        totals = Counter()
        account_execution(totals, edit)
        tech, content, outcome = disposition(edit, "B1", mapping, allowed)
        require(not outcome.direct and totals["reserved"] == 1
                and totals["delivery_unknown"] == (fault == "unknown")
                and totals["mock_sends"] == (fault != "unknown"), "physical count")
        if fault == "revoked":
            require(tech == "WITHHELD" and outcome == Grade() and totals["displayed"] == 0, fault)
        elif fault in ("irrelevant", "null"):
            expected = "IRRELEVANT" if fault == "irrelevant" else "UNNECESSARY_NULL"
            require(tech == "OK" and not outcome.success and content == expected, fault)
        else:
            require(tech == "FAILED" and outcome.success and outcome.fallback, fault)
        passed.append("FAULT-" + fault)
    return passed


def ledger_checks(records: list[dict], mode: str, candidate: str, rows: dict, refs: dict) -> list[str]:
    _, export = reconcile(records, mode, candidate, rows, refs)
    require(len(export) == (16 if mode == "baseline" else 240), "need intact matrix")
    passed = []

    def reject(name: str, edits: list[dict]) -> dict:
        audit, projection = reconcile(edits, mode, candidate, rows, refs)
        require(audit["status"] == "INCONCLUSIVE" and not projection, name)
        passed.append(name)
        return audit

    target = next(t for t in records if t["arm"] == "A" and t["baseline"] is not None)
    for change in ("abstain", "different"):
        replacement = None if change == "abstain" else next(h for h in target["mapping"] if h != target["baseline"])
        edits = deepcopy(records)
        for trial in edits:
            if (trial["case_no"], trial["rep"]) == (target["case_no"], target["rep"]):
                trial["baseline"] = replacement
                if trial["arm"] == "A":
                    trial["navigation"]["pointer"] = replacement
        audit = reject(f"F01-{mode}-{change}", edits)
        require(sum(audit["inventory"]["invalid"].values()) == (1 if mode == "baseline" else 5), change)
    if mode == "baseline":
        return passed
    altered = deepcopy(records)
    for trial in altered[:5]:
        decision = trial["result"]["decisions"][-1]
        decision["missing"] = [decision["checked"][0]]
        trial["core_sha256"] = digest(semantic_record(trial["result"]))
    audit = reject("F02-overlap", altered)
    require(sum(audit["inventory"]["invalid"].values()) == 5, "core evidence completeness")
    for name, field, extra in (
        ("reason", "proposal", {"reason": "IDENTITY"}),
        ("payload", "proposal", {"raw_response": "marker"}),
        ("cause", "navigation", {"rootCause": "marker"}),
        ("usage", "proposal", {"usage": dict(input=1, candidate=1, thought=0, total=2)}),
    ):
        modified = deepcopy(records[1])
        modified[field].update(extra)
        reject("F03-" + name, [records[0], modified, *records[2:]])
    revoked = deepcopy(records)
    t = next(r for r in revoked if r["arm"] == "B1" and not refs[r["case_no"]])
    t["state"] = "blocked"
    t["navigation"].update(origin="withheld", reason="revoked", pointer=None)
    audit = reject("L01-after-send", revoked)
    totals = sum(audit["accounting"].values(), Counter())
    require(audit["inventory"]["started"] == totals["terminal"] == 240
            and totals["reserved"] == totals["mock_sends"] == 192
            and totals["scored"] == totals["displayed"] == 239 and totals["withheld"] == 1,
            "post-send exposure")
    t["state"] = "completed"
    t["proposal"]["log_ref"] = None
    t["navigation"].update(origin="model", reason="OK", reference="passed")
    tech, content, outcome = disposition(t, "B1", t["mapping"], [])
    require(tech == "OK" and content == "CORRECT_NULL" and outcome.success, "valid abstention")
    passed.append("FAULT-correct-null")
    missing = reject("L01-missing", records[:-1])
    require(missing["inventory"]["missing"] == 1 and missing["inventory"]["allocated"] == 240
            and all(stats["assigned"] == 48 for stats in missing["arms"].values()), "denominator")
    return passed + fault_controls(records, rows, refs)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("ledger", "input", "key"):
        parser.add_argument("--" + name, type=Path)
    parser.add_argument("--candidate")
    parser.add_argument("--mode", choices=("baseline", "mock"))
    args = parser.parse_args()
    results = check_sources()
    if any(vars(args).values()):
        if not all(vars(args).values()):
            parser.error("supply all ledger review arguments")
        try:
            rows, refs = admit(args.input, args.key)
            records = [strict_json(line) for line in args.ledger.read_bytes().splitlines()]
            results += ledger_checks(records, args.mode, args.candidate, rows, refs)
        except (OSError, KeyError, IndexError, StopIteration, TypeError, ValueError, AttributeError):
            print("INCONCLUSIVE")
            return 3
    print(*results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
