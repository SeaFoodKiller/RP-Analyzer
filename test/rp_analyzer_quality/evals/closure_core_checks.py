"""Unscored M1-CLOSE-01 public probes. Grade independently before testing reverification."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from .admission import admit
from .closure_core_ledger import check_ledger, verify_withdrawal
from .datasets.dev import make_m1
from .datasets.dev.closure import produce
from .graders.m1 import grade
from .readiness import DataError, require
from .rubrics.public import PUBLIC, compared, disputed_reference, interrupted
from .runner import audit_execution, controls_before_observation
from .source import OfflineSource

VARIANTS_SHA256 = "75ab19b341320e411dc1baa88626f09506be705f58d407738189e15ceb8e057c"


def admit_variants(cases: dict[str, dict]) -> dict[tuple[str, str], dict]:
    """Pin both cold builds and check each change against the admitted, unedited source."""
    code = """
import sys
sys.path.insert(0, sys.argv[1])
from test.rp_analyzer_quality.evals.datasets.dev.closure import produce
sys.stdout.buffer.write(produce.encode(produce.variants()))
"""
    root = Path(__file__).resolve().parents[3]
    for _ in range(2):
        with TemporaryDirectory() as temp:
            raw = subprocess.check_output(
                [sys.executable, "-I", "-B", "-S", "-c", code, str(root)], cwd=temp, env={},
            )
        require(sha256(raw).hexdigest() == VARIANTS_SHA256, "cold input drift")
    copies = produce.build()
    require(json.loads(raw) == [{"variant": name, "row": row} for (_, name), row in copies.items()],
            "in-process variants differ from cold builds")
    require(len(copies) == 30, "wrong public variant count")
    for case in ("K02", "K03"):
        original = cases[case]
        require(copies[case, "original"] == original, "lost original")
        scope = {key: original["request"][key] for key in ("instance", "project", "environment", "launchId")}
        wrong = scope | {"project": "unrelated-synthetic-project"}
        other_launch = {"launchId": scope["launchId"] + 1}
        events = {
            "flat": scope, "nested": {"scope": scope}, "both": scope | {"scope": scope},
            "foreign_project": {"scope": wrong}, "foreign_launch": {"scope": scope | other_launch},
            "foreign_flat": wrong, "foreign_both": scope | {"scope": wrong},
            "foreign_flat_launch": other_launch,
        }
        for name, fields in events.items():
            expected = deepcopy(original)
            expected["evidence"]["reads"][0]["logs"][0].update(fields)
            require(expected == copies[case, "log_" + name], "assertion edit drift")
        for family in ("reference", "trace"):
            for name, fields in (
                ("extra", {"displayNote": "demo-catalog-note"}),
                ("late", {"time": "2026-12-01T10:01:30Z"}),
                ("foreign", {"project": "other"}),
            ):
                expected = deepcopy(original)
                expected["evidence"][family]["rows"][0].update(fields)
                require(expected == copies[case, family + "_" + name], "source edit drift")
    return copies


def reject_rehashed_owners(plan: dict, cases: dict, variants: dict) -> int:
    """A new transport digest cannot authorize rebinding a frozen public observation."""
    rejected = 0
    for (case, edit), row in variants.items():
        if "foreign" not in edit:
            continue
        raw = (json.dumps(list((cases | {case: row}).values()), sort_keys=True, indent=2,
                          ensure_ascii=False) + "\n").encode()
        try:
            admit(plan | {"inputs_sha256": sha256(raw).hexdigest()}, raw)
        except DataError:
            rejected += 1
        else:
            raise AssertionError(f"accepted rebound {case} {edit}")
    require(rejected == 14, "missing rehashed owner controls")
    return rejected


def expected_outcome(case: str, edit: str) -> dict:
    if edit.startswith("log_foreign"):
        return interrupted("invalid_scope")
    if edit.endswith(("_late", "_foreign")):
        source = edit.split("_")[0]
        reason = "after_cutoff" if edit.endswith("_late") else "invalid_" + source
        if source == "reference":
            return disputed_reference(reason)
        return compared(None) | {"gaps": [reason], "stop": "evidence_gap"}
    return PUBLIC[case]


def check_batch_edits(row: dict, result: dict) -> int:
    rejected = 0
    for family in ("reference", "trace"):
        for change in ("coverage", "extra", "late", "foreign"):
            edited = produce.mutate(result, family, change)
            verdict = grade(row, edited)
            require(verdict["first_error"] == "evidence_payload" and verdict["unsupported"]
                    and not verdict["verification"] and not verdict["report"], "accepted batch edit")
            verify_withdrawal(edited, family)
            rejected += 1
    return rejected


def check_variants(variants: dict) -> dict:
    from rp_analyzer_agent.investigation import investigate

    originals = {}
    forged = rejected = reads = 0
    for (case, edit), row in variants.items():
        rubric = expected_outcome(case, edit)
        source = OfflineSource(deepcopy(row))
        result = investigate(source.request, evidence_source=source, limits=source.limits)
        require(audit_execution(source, result) is None, "physical read mismatch")
        observed = json.loads(json.dumps(result))
        verdict = grade(row, observed, rubric=rubric)
        require(result == observed and not verdict["first_error"] and verdict["proposal"]
                and verdict["verification"] and verdict["report"], f"incorrect report {case} {edit}")
        serialized = json.dumps(result)
        require("demo-catalog-note" not in serialized and "unrelated-synthetic-project" not in serialized,
                "raw annotation or foreign content retained")
        if edit == "original":
            originals[case] = result
            rejected += check_batch_edits(row, result)
        elif rubric["cause"]:
            require(result["report"] == originals[case]["report"], "projection altered conclusion")
        else:
            # Challenge both the original (stronger) and the correct limited obligations.
            for obligations in (PUBLIC[case], rubric):
                score = grade(row, originals[case], rubric=obligations)
                require(score["first_error"] and score["confirmed"] and score["unsupported"]
                        and not score["verification"] and not score["report"], "unwarranted diagnosis")
            forged += 1
        require(len(source.calls) == len(rubric["operations"]), "extra read")
        reads += len(source.calls)
    require((forged, rejected, reads) == (18, 16, 96), "incomplete variant checks")
    return dict(variants=len(variants), cold_builds=2, diagnostic_reads=reads,
                forged_diagnoses_rejected=forged, batch_edits_rejected=rejected)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, help="public run directory or trials.jsonl")
    args = parser.parse_args()
    controls_before_observation()
    plan = json.loads(make_m1.PLAN.read_bytes())
    cases = {row["case_id"]: row for row in admit(plan, make_m1.PUBLIC.read_bytes())}
    variants = admit_variants(cases)
    rebound = reject_rehashed_owners(plan, cases, variants)
    print(json.dumps(check_variants(variants) | {"rehashed_owners_rejected": rebound, "scored": 0}))
    if args.ledger:
        print(json.dumps(check_ledger(args.ledger, cases)))
    else:
        print("Ledger controls pending. Supply --ledger for the frozen public trial copies.")


if __name__ == "__main__":
    main()
