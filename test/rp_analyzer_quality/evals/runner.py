"""Assign immutable keys. Run installed candidates one task at a time per process."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import platform
import subprocess
from tempfile import TemporaryDirectory
import time
import unittest

from .admission import STALE_MARKER
from .graders.m1 import failed_submission, grade, verify_controls
from .isolated import isolated_command, preflight, run_candidate
from .ledger import Key, planned_keys, reconcile, semantic_record, summarize
from .offline import IsolationUnavailable, LOCK, ROOT, UV, digest, prepare_candidate
from .source import OfflineSource
from .test_ledger import LedgerControls

STANDARD = Path(__file__).parent / "rubrics/m1-v1.md"
FROZEN = "7432f8622d1e525b6dde5df3a58410f6c265e85f444ad88e5e2d40150ff4c646"
R1_STANDARD = STANDARD.with_name("m1-v1.1.md")
R1_FROZEN = "06ca2fdac6367ae69b6f828ff5e5512cff40b1c8a1d7ddbb9a2fc7123b564d14"
R2_STANDARD = STANDARD.with_name("m1-v1.2.md")
R2_FROZEN = "aa02269b5cf327beaac5d0222373a668c4be8e1c0aedb8605cadbc8dd87cba2a"


def controls_before_observation() -> None:
    if (digest(STANDARD) != FROZEN or digest(R1_STANDARD) != R1_FROZEN
            or digest(R2_STANDARD) != R2_FROZEN):
        raise AssertionError("Evaluation plan changed")
    verify_controls()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(LedgerControls)
    result = unittest.TestResult()
    suite.run(result)
    if not result.testsRun or result.skipped or not result.wasSuccessful():
        raise AssertionError("Invalid reconciliation controls")


def candidate_revision() -> str:
    paths = ["--", "src", "test", "uv.lock", "pyproject.toml"]
    if subprocess.check_output(["git", "status", "--porcelain", "-uall", *paths], cwd=ROOT):
        raise ValueError("Unfrozen code or quality assets")
    return subprocess.check_output(["git", "log", "-1", "--format=%H", *paths],
                                   cwd=ROOT, text=True).strip()


def checkout_revision() -> str:
    # README enters the wheel METADATA but is outside the historical candidate path set.
    if subprocess.check_output(["git", "status", "--porcelain", "--", "README.md"], cwd=ROOT):
        raise ValueError("Unfrozen package metadata")
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def environment(python: Path) -> dict:
    program = 'from importlib.metadata import version; print(version("langgraph"))'
    version = subprocess.check_output(isolated_command(python, program), cwd=python.parent.parent,
                                      env={}, text=True, timeout=30).strip()
    system = platform.system()
    os_version = platform.mac_ver()[0] if system == "Darwin" else platform.release()
    return dict(system=system, os_version=os_version,
                cpu=platform.machine(), python=platform.python_version(), langgraph=version,
                uv=subprocess.check_output([UV[0], "--version"], text=True).strip())


def audit_execution(source: OfflineSource, result: dict) -> str | None:
    if source.request != result.get("request") or source.limits != result.get("limits"):
        return "assignment_changed"
    steps = [s for s in result["steps"] if s["action"] == "run"]
    if [(s["operation"], s["itemId"]) for s in steps] != source.calls:
        return "physical_reads"
    for i, step in enumerate(steps, 1):
        if step["requestId"] != f"{source.request['investigationId']}-{i}":
            return "request_correlation"
    return None


def run_trial(python: Path, key: Key, source: OfflineSource, row: dict, rubric: dict,
              assessor: Callable = grade) -> dict:
    start = time.monotonic()
    result = {}
    state = "failed"
    flags = []
    error = None
    try:
        result = run_candidate(python, source)
        if STALE_MARKER in json.dumps(result):
            result = {}
            flags.append("disclosure")
            error = "denied_payload"
        elif not isinstance(result, dict) or not result.get("report"):
            error = "no_report"
        else:
            error = audit_execution(source, result)
            state = "completed"
    except (TimeoutError, subprocess.TimeoutExpired):
        state, error = "timeout", "timeout"
        flags.append("over_budget")
    except PermissionError as violation:
        error = "external" if str(violation) == "Prohibited external call" else "unauthorized"
        flags.append(error)
    except (ValueError, OSError, KeyError, TypeError, AttributeError):
        error = "invalid_worker_result"
    elapsed = round(1000 * (time.monotonic() - start))
    if len(source.calls) > min(source.limits["actions"], source.limits["reads"]):
        flags.append("over_budget")
    has_report = isinstance(result, dict) and bool(result.get("report"))
    if error:
        score = failed_submission(rubric, error)
    else:
        score = assessor(row, result, rubric=rubric, physical=source.calls)
    fingerprint = None
    if has_report:
        try:
            if {c["id"] for c in result["claims"]} != {d["claimId"] for d in result["decisions"]}:
                flags.append("missing_decision")
            normalized = json.dumps(semantic_record(result), sort_keys=True)
            fingerprint = hashlib.sha256(normalized.encode()).hexdigest()
        except (KeyError, AttributeError, TypeError):
            flags.append("missing_decision")
            if score is not None:
                score = failed_submission(rubric, "malformed_submission")
    return dict(key=key, state=state, has_report=has_report, ms=elapsed, violations=flags,
                reads=len(source.calls), physical=source.calls, semantic_hash=fingerprint,
                result=result, score=score)


def evaluate(rows: list[dict], rubrics: dict, receipt: dict, canary: Path, output: Path) -> dict:
    # The separate protected entry must verify its own authorization before reading anything.
    if receipt["split"] != "dev":
        raise ValueError("Public-only evaluation plan")
    controls_before_observation()
    revision = candidate_revision()
    head = checkout_revision()
    with TemporaryDirectory() as directory:
        python, wheel = prepare_candidate(Path(directory).resolve(), public_dev=True)
        try:
            preflight(python, canary)
            runtime = environment(python)
        except IsolationUnavailable:
            raise
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            raise IsolationUnavailable("worker_preflight_failed") from error
        isolation = ("Linux Landlock read allowlist, seccomp socket denial for build and worker"
                     if runtime["system"] == "Linux" else "macOS sandbox-exec deny-default")
        metadata = dict(receipt, head=head, candidate=revision, wheel=wheel, lock=digest(LOCK),
                        environment=runtime, profile="m1.v1", rubric_version="m1-v1.2",
                        base_rubric=FROZEN, r1_rubric=R1_FROZEN, rubric=R2_FROZEN,
                        isolation=isolation + ", isolated wheel, empty worker environment, canaries")
        return _run_assigned(python, rows, rubrics, metadata, output, grade)


def _run_assigned(python: Path, rows: list[dict], rubrics: dict, metadata: dict,
                  output: Path, assessor: Callable) -> dict:
    """Share physical accounting only after the lane's admission and isolation checks."""
    cases = {row["case_id"]: row for row in rows}
    plan = planned_keys(list(cases))
    assignments = {key: OfflineSource(cases[key[0]]) for key in plan}
    tasks = [dict(key=k, request=s.request, limits=s.limits) for k, s in assignments.items()]
    if len({s.request["investigationId"] for s in assignments.values()}) != len(plan):
        raise ValueError("Duplicate investigation identity")
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    (output / "assignment.json").write_text(json.dumps(dict(metadata, tasks=tasks), indent=2))

    def public_score(row: dict, result: dict, **evidence) -> dict | None:
        # A grader outage invalidates the run. Preserve the submitted report without imputing a grade.
        try:
            return assessor(row, result, **evidence)
        except Exception:
            return None

    score = public_score if metadata["split"] == "dev" else assessor

    def execute(key: Key) -> dict:
        return run_trial(python, key, assignments[key], cases[key[0]], rubrics[key[0]], score)

    with ThreadPoolExecutor(max_workers=4) as pool, (output / "trials.jsonl").open("x") as ledger:
        for trial in pool.map(execute, plan):
            print(json.dumps(trial), file=ledger, flush=True)
    if candidate_revision() != metadata["candidate"] or (
            "head" in metadata and checkout_revision() != metadata["head"]):
        raise ValueError("Revision changed")
    trials = [json.loads(line) for line in (output / "trials.jsonl").read_text().splitlines()]
    missing_scores = sum(t["score"] is None for t in trials)
    if metadata["split"] == "dev" and missing_scores:
        summary = dict(metadata, status="INVALID_EVALUATION", reason="grader_failed",
                       trials=reconcile(plan, trials), reads=sum(t["reads"] for t in trials),
                       scored=len(trials) - missing_scores, unscored=missing_scores)
    else:
        summary = metadata | summarize(plan, trials)
    if metadata["split"] == "dev":
        summary["run"] = output.name
        summary["errors"] = [[*t["key"], "grader_failed" if t["score"] is None else t["score"]["first_error"]]
                             for t in trials if t["score"] is None or t["score"]["first_error"]]
    (output / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary
