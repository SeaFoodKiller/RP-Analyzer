"""M1-FIX-01-B92. Run the unstarted public keys once, with the original study held closed."""

import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from . import live, suffix_score
from .live import digest, key_of, records, require, strict_json, trials

STUDY = "M1-FIX-01-B92"
RUN = "live-m1-fix-01-b92"
DRY = "dry-m1-fix-01-b92"
EXPECTED = "e1b3f3258b25c6ed0013ea4b96dcebcf2f34682ed1e2234f0611977db9e43b4b"
CLOSED = "527c9eb0248c0096878e47fa76ac65bd41ca42268ccd4f16548d0f388e2870ec"
PREFIX = "eb46d0728dea8889e33163717cb45a8825470c526e0daba3b05b3fa1226bcd89"


def pending_order(closed: Path, expected: Path) -> tuple[list, dict]:
    """The kit fixes order. Only the retained execution evidence establishes non-use."""
    require(digest(expected) == EXPECTED, "unrecognized independent key list")
    kit = strict_json(expected.read_bytes())
    pins = {p.name: digest(p) for p in closed.iterdir()}
    require(pins == suffix_score.PREDECESSOR and pins["trials.jsonl"] == CLOSED
            and pins["plan.json"] == kit["historical_manifest_sha256"], "predecessor changed")
    lines = (closed / "trials.jsonl").read_bytes().splitlines(keepends=True)
    require(sha256(b"".join(lines[:125])).hexdigest() == PREFIX, "wrong interruption")
    keys = [key_of(strict_json(line)) for line in lines]
    planned = live.ORDER
    require(keys == planned[:125] + [key for key in planned[125:] if key[2] == "A"]
            and keys[124] == (5, 1, "B3") and len(keys) == 148, "offline continuation")
    # The predecessor recorded a durable hold before every permit. Any new event file
    # would change the seven-file inventory and prevent preparation.
    excluded = {key for key in keys if key[2] != "A"}
    for name, size in (("reservations", 100), ("receipts", 99)):
        ledger = records(closed / (name + ".jsonl"))
        require(len(ledger) == size, "historical accounting")
        excluded.update(tuple(item["key"]) for item in ledger)
    order = [key for key in planned if key[2] != "A" and key not in excluded]
    require(len(excluded) == 100 and len(order) == 92 and [list(k) for k in order] == kit["keys"]
            and trials.fingerprint(order) == kit["keys_sha256"]
            and Counter(k[2] for k in order) == {arm: 23 for arm in live.PROFILES}, "assignment mismatch")
    return order, pins


def compare_replay(prior: list, replay: list) -> dict:
    """Compare all 48 common views, all four wire identities and each original A exactly once."""
    require([key_of(t) for t in replay] == [key_of(t) for t in prior] == live.ORDER, "rotation drift")
    wire = ("request_sha256", "config_sha256", "prompt_version", "method", "url", "model", "level")
    for old, current in zip(prior, replay, strict=True):
        require(live.same_investigation(current, old) and old["reads"] == current["reads"],
                "core, evidence, mapping or selection drift")
        if current["arm"] != "A":
            require(all(old["proposal"][k] == current["proposal"][k] for k in wire), "wire drift")
    return {key_of(t): t for t in replay}


def prepare(root: Path, expected: Path, dry: bool) -> tuple[dict, dict]:
    order, pins = pending_order(root / live.RUN, expected)
    plan = live.execution_plan(root, series="m1-fix-01")
    replay = records(root / "mock-m1-fix-01/trials.jsonl")
    admitted = compare_replay(records(root / "mock-m1-close-02/trials.jsonl"), replay)
    for old in records(root / live.RUN / "trials.jsonl"):
        require(live.same_investigation(old, admitted[key_of(old)]), "historical A or B mismatch")
    plan.update(run=DRY if dry else RUN, study=STUDY, mode="dry" if dry else "live",
                order=order, order_sha256=trials.fingerprint(order), predecessor=pins,
                research_exception=not dry, sender=suffix_score.sender_digest(),
                evaluator=suffix_score.evaluator_digest())
    return plan, admitted


class PublicSender(live.Sender):
    def verify_release(self) -> None:
        book = self.journal
        live.released(book.folder, book.manifest, run=RUN, study=STUDY)


def execute(root: Path, plan: dict, admitted: dict, expected: Path, manifest: str) -> int:
    folder = root / plan["run"]
    dry = plan["mode"] == "dry"
    plan_path = folder / "plan.json"
    require(digest(plan_path) == manifest and plan_path.read_bytes() ==
            (json.dumps(plan, sort_keys=True) + "\n").encode(), "changed plan")
    if not dry:
        live.released(folder, manifest, run=RUN, study=STUDY)
    rows = {r["case_no"]: r for r in live.inputs.load(root / "inputs.json")}
    with closing(live.Journal(folder, manifest, suffix=plan["order"], dry=dry)) as book:
        if not book.queue:
            print("CLOSED", book.stop_reason or "CONSUMED")
            return 3
        with TemporaryDirectory() as scratch:
            python, wheel = live.prepare_candidate(Path(scratch).resolve())
            require(wheel == plan["wheel"] and prepare(root, expected, dry)[0] == plan, "build drift")
            live.preflight(python, live.HERE / "suffix_score.py")
            live.investigate(python, plan, rows, admitted, book, sender_type=PublicSender)
        require(prepare(root, expected, dry)[0] == plan, "study drift")
        print("B92", plan["mode"], book.stop_reason or ("ARM_STOP" if book.stopped else "ENDED"))
        return 3 if book.stopped else 0


def main() -> int:
    sys.addaudithook(live.deny_network)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "execute"))
    parser.add_argument("--mode", choices=("dry", "live"), default="dry")
    parser.add_argument("--expected", required=True, type=Path)
    parser.add_argument("--manifest")
    args = parser.parse_args()
    root = live.study_root()
    plan, admitted = prepare(root, args.expected, args.mode == "dry")
    if args.action == "prepare":
        folder = root / plan["run"]
        folder.mkdir(mode=0o700, exist_ok=False)
        live.append(folder / "plan.json", plan)
        print(digest(folder / "plan.json"))
        return 0
    return execute(root, plan, admitted, args.expected, args.manifest)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        raise SystemExit("B92 STOP " + type(error).__name__)
