"""Prepare, demonstrate or score. Never repair evaluation inputs implicitly."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import uuid

from .admission import admit
from .datasets.dev.make_m1 import PLAN, PUBLIC, prepare
from .offline import BuildFailed, IsolationUnavailable, OUTPUT
from .readiness import DataError, require
from .source import OfflineSource

EXIT = {"OK": 0, "FAILED": 1, "DATA_BLOCKED": 2, "INVALID_EVALUATION": 3,
        "PENDING_AUTHORIZATION": 4, "ISOLATION_BLOCKED": 5}


def public_inputs() -> list[dict]:
    return admit(json.loads(PLAN.read_bytes()), PUBLIC.read_bytes())


def demonstrate(rows: list[dict], selected: list[str]) -> dict:
    from rp_analyzer_agent.investigation import investigate

    cases = {row["case_id"]: row for row in rows}
    reports = {}
    for case in selected:
        require(case in cases, "Unknown public case")
        source = OfflineSource(cases[case])
        result = investigate(source.request, evidence_source=source, limits=source.limits)
        steps = [{field: step[field] for field in
                  ("step", "skill", "itemId", "outcome", "coverage", "refs", "reason")
                  if field in step} for step in result["steps"]]
        claims = {claim["id"]: claim for claim in result["claims"]}
        decisions = [dict(claim=d["claimId"], values=claims[d["claimId"]]["values"],
                          refs=d["checked"], verdict=d["disposition"], reason=d["reason"])
                     for d in result["decisions"]]
        reports[case] = {"steps": steps, "decisions": decisions, "report": result["report"]}
    return dict(status="OK", scored=0, demonstrations=reports)


def evaluation_inputs(args: argparse.Namespace) -> tuple:
    from .rubrics.public import PUBLIC as expectations

    private = [args.plan, args.inputs, args.references, args.canary, args.output]
    require(args.split == "dev" and not any(private), "Public uses the fixed inventory")
    require(not getattr(args, "protocol", None), "Protocol option is protected only")
    plan, raw = PLAN.read_bytes(), PUBLIC.read_bytes()
    rows = admit(json.loads(plan), raw)
    rubrics = expectations
    canary, output = PLAN, OUTPUT / uuid.uuid4().hex
    receipt = {}
    receipt.update(split=args.split, inputs=hashlib.sha256(raw).hexdigest(),
                   plan=hashlib.sha256(plan).hexdigest())
    return rows, rubrics, receipt, canary, output


def evaluate_protected(args: argparse.Namespace) -> dict:
    from . import protected

    blocked = {"blocked": 8, "scored": 0}
    paths = [args.plan, args.inputs, args.references, args.canary, args.output]
    if not all(paths):
        return {"status": "DATA_BLOCKED", **blocked}
    try:
        return protected.evaluate(protected.Files(*paths), getattr(args, "protocol", None) or "P.1")
    except protected.PendingAuthorization:
        return {"status": "PENDING_AUTHORIZATION", **blocked}
    except protected.IsolationBlocked:
        return {"status": "ISOLATION_BLOCKED", **blocked}
    except (DataError, FileNotFoundError, json.JSONDecodeError, UnicodeError):
        return {"status": "DATA_BLOCKED", **blocked}
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, AssertionError,
            KeyError, IndexError, AttributeError, ImportError):
        # Both exception details and filenames belong to the evaluator.
        return {"status": "INVALID_EVALUATION", **blocked}


def run(args: argparse.Namespace) -> dict:
    if args.action == "evaluate" and args.split == "protected":
        return evaluate_protected(args)
    try:
        if args.action == "prepare":
            target = prepare()
            return dict(status="OK", cases=len(public_inputs()), scored=0,
                        sha256=hashlib.sha256(target.read_bytes()).hexdigest())
        if args.action == "demo":
            return demonstrate(public_inputs(), args.case)
        inputs = evaluation_inputs(args)
    except (OSError, DataError, json.JSONDecodeError, UnicodeError):
        return dict(status="DATA_BLOCKED", scored=0,
                    blocked=52 if args.action == "evaluate" else 0)
    from .runner import evaluate

    try:
        return evaluate(*inputs)
    except IsolationUnavailable as error:
        return dict(status="ISOLATION_BLOCKED", scored=0, blocked=52, reason=str(error))
    except BuildFailed as error:
        return dict(status="INVALID_EVALUATION", scored=0, blocked=52, reason=str(error))
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, AssertionError, RuntimeError,
            KeyError, IndexError, AttributeError, ImportError) as error:
        # Exceptions may contain evaluator-local filenames or private reference values.
        return dict(status="INVALID_EVALUATION", scored=0, reason=type(error).__name__,
                    blocked=52)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("prepare")
    demo = commands.add_parser("demo")
    demo.add_argument("--case", nargs="+", default=["C02", "C03"])
    evaluate = commands.add_parser("evaluate")
    evaluate.add_argument("--split", choices=("dev", "protected"), required=True)
    evaluate.add_argument("--protocol", choices=("P.1", "P.2", "P.2-R1"))
    for flag in ("plan", "inputs", "references", "canary", "output"):
        evaluate.add_argument("--" + flag, type=Path)
    result = run(parser.parse_args())
    if "demonstrations" in result:
        for case, demo in result["demonstrations"].items():
            print(case)
            for record in [*demo["steps"], *demo["decisions"], demo["report"]]:
                print(" ", json.dumps(record))
    else:
        print(json.dumps(result, indent=2))
    return EXIT[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
