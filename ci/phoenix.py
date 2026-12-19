"""M2.3-B. Check a frozen public comparison and replay its projection only."""

from argparse import ArgumentParser, Namespace
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from test.rp_analyzer_quality.evals.experiments.m21.public import save
from test.rp_analyzer_quality.evals.experiments.m2eval.projection import ARMS, CANARY, INPUTS, load, prepare
from test.rp_analyzer_quality.evals.experiments.m2eval.readback import compare, readback
from test.rp_analyzer_quality.evals.experiments.m2eval.registration import publish
from test.rp_analyzer_quality.evals.m22 import fix03_regrade
from test.rp_analyzer_quality.evals.m22.grades import check, digest, same


def snapshot(inventory: Path, folder: Path, destination: Path) -> str:
    """Freeze only the files prepare consumes. Never scan other studies in the run directory."""
    hashes = {}
    destination.mkdir(mode=0o700)

    def copy(source: Path, name: str) -> bytes:
        check(source.is_file() and not source.is_symlink(), "missing or linked input")
        data = source.read_bytes()
        hashes[name] = sha256(data).hexdigest()
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return data

    raw = copy(inventory, "fix02.json")
    same(hashes["fix02.json"], INPUTS, "unadmitted FIX-02 inventory")
    pairs = json.loads(raw)["pairs"]
    check(not folder.is_symlink(), "linked run")

    def capture(path: Path) -> bytes:
        return copy(folder / path, "compare/" + path.as_posix())

    capture(Path("plan.json"))
    for arm in ARMS:
        capture(Path(arm + ".json"))
        check(not (folder / arm).is_symlink(), "linked arm")
        for pair in pairs:
            slot = Path(arm) / pair["key"]
            check(not (folder / slot).is_symlink(), "linked trial")
            capture(slot / "grade.json")
            observed = json.loads(capture(slot / "observations.json"))
            if pair["checkpoint"] != "none":
                for execution, pid in observed["pids"].items():
                    check(re.fullmatch("[0-9a-f]{32}", execution) and type(pid) is int and pid > 0, "worker")
                    capture(slot / f"{execution}.events.jsonl")
                    capture(slot / f"{pid}.timing")
    return digest(hashes)


def checkout_revision() -> str:
    def git(*args):
        return subprocess.check_output(["git", *args], text=True, stderr=subprocess.DEVNULL).strip()

    head = git("rev-parse", "HEAD")
    same(head, os.environ.get("CI_COMMIT_SHA", head), "wrong CI revision")
    check(not git("status", "--porcelain", "--", "src", "test", "ci", ".gitlab", ".gitlab-ci.yml",
                  "pyproject.toml", "uv.lock"), "modified checkout")
    return head


def comparison(folder: Path, plan: dict, arms: dict, pin: str) -> dict:
    """Report decisions from the same allowlisted projection that Phoenix will receive."""
    pairs = compare(arms)
    same(len(pairs), 10, "paired denominator")
    versions, passed = {}, {}
    for arm in ARMS:
        versions[arm] = dict(revision=plan["revisions"][arm], wheel=load(folder / f"{arm}.json")["wheel"])
        passed[arm] = sum(t.scores["audit"] for t in arms[arm].values())
        for trial in arms[arm].values():
            fields = ("stop", "limitations", "facts", "reads", "logs", "attempts", "identity", "business",
                      "remaining", "commits")
            evidence = {k: trial.output[k] for k in fields if k in trial.output}
            pairs[trial.example["example"]][arm] = dict(audit=trial.scores["audit"], **evidence)
    for pair in pairs.values():
        pair["changed_fields"] = sorted(k for k in pair["baseline"] if k != "audit"
                                        and pair["baseline"][k] != pair["candidate"].get(k))
    result = dict(inputs=INPUTS, sha256=pin, versions=versions, driver=plan["driver"], grader=plan["grader"],
                  judge="off", scope="Public synthetic task compliance. Root cause accuracy is unmeasured.",
                  passed=passed, pairs=pairs)
    check(CANARY not in json.dumps(result), "unfiltered summary")
    return result


def admit(args: Namespace, destination: Path) -> tuple[dict, dict, dict]:
    pin = snapshot(args.inventory, args.folder, destination)
    same(pin, args.sha256, "input drift")
    folder = destination / "compare"
    plan, arms = prepare(destination / "fix02.json", folder)
    same(plan["revisions"]["candidate"], checkout_revision(), "wrong candidate")
    same(plan["driver"], fix03_regrade.driver_id(), "wrong driver")
    same(plan["grader"], fix03_regrade.grader_id(), "wrong grader")
    return plan, arms, comparison(folder, plan, arms, pin)


def require_exporter() -> None:
    """Resolve the separate OpenTelemetry dependencies before a first write."""
    from test.rp_analyzer_quality.evals.experiments.m13.telemetry import post_local

    check(callable(post_local), "missing quality exporter")


def publication_digest(folder: Path, arms: dict) -> str:
    """Bind every acknowledged REST request and OTLP trace to the original publication."""
    paths = [folder / "dataset.json"]

    def include(slot: Path, name: str, *extensions: str):
        paths.extend(slot / f"{name}.{suffix}" for suffix in ("intent", "json", *extensions))

    include(folder, "created")
    for arm, trials in arms.items():
        include(folder, arm)
        for key, trial in trials.items():
            slot = folder / arm / key
            paths.append(slot / "traces.json")
            for name in ("run", "annotation", *("score-" + dimension for dimension in trial.scores)):
                include(slot, name)
            include(slot, "audit", "ack")
            for index in range(1, len(trial.traces) + 1):
                include(slot, f"execution-{index}", "ack")
    return digest({str(p.relative_to(folder)): sha256(p.read_bytes()).hexdigest() for p in paths})


def evaluate(args: Namespace) -> dict:
    with TemporaryDirectory() as tmp:
        plan, arms, report = admit(args, Path(tmp) / "inputs")

    receipts = args.receipts
    prepared = receipts / "prepared.json"
    intent = receipts / "publish.intent"
    published = receipts / "published.json"
    registrations = receipts / "phoenix"
    binding = dict(sha256=args.sha256, summary=digest(report),
                   projection=digest([asdict(t) for trials in arms.values() for t in trials.values()]))
    check(not receipts.is_symlink() and not registrations.is_symlink(), "linked receipt directory")
    if args.action == "prepare" and not receipts.exists():
        receipts.mkdir(mode=0o700)
        save(prepared, binding)
    same(load(prepared), binding, "different submission")
    if args.action == "prepare":
        return report | dict(export="off")

    # One writer for the whole batch. On interruption, including an unknown POST outcome,
    # every retry is GET-only. Never create a replacement batch to fill a gap.
    if args.action == "publish" and not intent.exists():
        check(set(receipts.iterdir()) == {prepared}, "unexpected pre-existing registrations")
        require_exporter()
        save(intent, binding)
        publish(registrations, plan, arms, batch=args.sha256)
        save(published, dict(binding, ledger=publication_digest(registrations, arms)))
    same(load(intent), binding, "different publication")
    same(load(published), dict(binding, ledger=publication_digest(registrations, arms)), "publication ledger drift")
    result = readback(registrations, plan, arms)
    same(result["pairs"], compare(arms), "different readback")
    observations = [r for arm in ARMS for r in result["observations"][arm].values()]
    check(len(observations) == 20 and result["missing"] == 0, "incomplete experiment")
    return report | dict(export="verified", tasks=len(observations), missing=result["missing"],
                         spans=result["spans"], traces=sum(len(r["traces"]) for r in observations),
                         audits=len(observations))


def main() -> int:
    parser = ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("fingerprint", "prepare", "publish", "readback"))
    for name in ("inventory", "folder", "receipts", "summary", "out"):
        parser.add_argument("--" + name, type=Path, required=name in ("inventory", "folder"))
    parser.add_argument("--sha256")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        check(sys.version_info[:2] == (3, 12), "use Python 3.12")
        if args.action == "fingerprint":
            with TemporaryDirectory() as tmp:
                print(snapshot(args.inventory, args.folder, args.out or Path(tmp) / "inputs"))
            return 0
        if not args.receipts or not args.sha256 or args.out:
            parser.error("supply --receipts and --sha256. --out is for fingerprint only")
        result = evaluate(args)
        if args.summary:
            args.summary.parent.mkdir(parents=True, exist_ok=True)
            save(args.summary, result)
        print(json.dumps(result, sort_keys=True))
    except Exception as error:
        # Do not copy exception messages, paths or service responses into Runner logs.
        pending = args.receipts and (args.receipts / "publish.intent").exists()
        print(json.dumps(dict(status="FAIL", stage=args.action, error=type(error).__name__,
                              export="pending" if pending else "off")))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
