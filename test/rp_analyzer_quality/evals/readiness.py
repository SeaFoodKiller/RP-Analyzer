"""Offline input checks. Run protected checks only in the evaluator environment."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = HERE / "suites" / "attempts-v1.json"
PUBLIC = HERE.parents[2] / "artifacts" / "quality" / "attempts-v1.json"


class DataError(ValueError):
    """Safe messages only. Never echo case contents or private labels."""


def require(condition, message):
    if not condition:
        raise DataError(message)


def check_ids(ids):
    require(isinstance(ids, list) and ids, "empty or invalid case inventory")
    require(all(isinstance(key, str) and key.strip() for key in ids), "invalid case ID")
    require(len(ids) == len(set(ids)), "duplicate case ID")
    return set(ids)


def check_rows(raw, digest, required, fields):
    rows = json.loads(raw)
    require(isinstance(rows, list), "expected a JSON array")
    for row in rows:
        require(isinstance(row, dict) and set(row) == {"case_id", *fields},
                "unexpected record shape")
        for field in fields:
            require(isinstance(row[field], dict) and row[field], "empty required object")
    actual = check_ids([row["case_id"] for row in rows])
    require(actual == required, "case inventory differs from frozen plan")
    require(hashlib.sha256(raw).hexdigest() == digest, "content differs from frozen digest")


def validate(plan, inputs, references=None, *, split="dev"):
    require(isinstance(plan, dict) and plan.get("split") in ("dev", "protected"),
            "invalid suite split")
    require(plan["split"] == split, "unexpected split for this run")
    require(isinstance(plan.get("suite"), str) and plan["suite"].strip(), "missing suite ID")
    required = check_ids(plan.get("case_ids"))
    check_rows(inputs, plan.get("inputs_sha256"), required, ("request", "evidence"))
    if plan["split"] == "protected":
        require(references is not None, "missing evaluator references")
        check_rows(references, plan.get("references_sha256"), required, ("rubric",))
    else:
        require(references is None, "do not mix references into public checks")
    return len(required)


def prepare(output=PUBLIC):
    """Rebuild a missing public bundle without overwriting changed evidence."""
    from .datasets.dev.shared.make_attempts import build

    plan = json.loads(PLAN.read_bytes())
    raw = (json.dumps(build(), indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()
    validate(plan, raw)
    output.parent.mkdir(parents=True, exist_ok=True)
    if not output.exists():
        with output.open("xb") as f:
            f.write(raw)
    return validate(plan, output.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("prepare", help="build or verify the pinned public attempts suite")
    verify = commands.add_parser("verify", help="check an existing bundle against a frozen plan")
    verify.add_argument("--split", choices=("dev", "protected"), default="dev")
    verify.add_argument("--plan", type=Path, default=PLAN)
    verify.add_argument("--inputs", type=Path, default=PUBLIC)
    verify.add_argument("--references", type=Path, help="evaluator only, outside the candidate")
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            count = prepare()
            split = "dev"
        else:
            require((args.split == "protected") == bool(args.references),
                    "protected runs require an evaluator reference file, public runs exclude it")
            plan = json.loads(args.plan.read_bytes())
            refs = args.references.read_bytes() if args.references else None
            count = validate(plan, args.inputs.read_bytes(), refs, split=args.split)
            split = plan["split"]
    except (ImportError, OSError, ValueError) as exc:
        reason = str(exc) if isinstance(exc, DataError) else type(exc).__name__
        print(f"DATA_BLOCKED {reason}", file=sys.stderr)
        return 2
    print(f"INVENTORY_OK split={split} cases={count} scored=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
