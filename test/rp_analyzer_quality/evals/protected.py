"""Evaluator-only execution boundary for one protected assignment per approved protocol.

The independent custodian provisions the fixed release on their approved
account after authenticating the exact Owner decision. It is an attestation,
not a signature service. Neither a trial plan nor a CLI flag can issue it.
The Owner accepts role and worker isolation on the shared account.
This boundary cannot prevent a malicious peer under the same UID.
"""

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import pwd
import re
import stat
import subprocess
from tempfile import TemporaryDirectory

from .admission import admit
from .datasets.dev.make_m1 import PLAN, PUBLIC
from .isolated import preflight
from .ledger import planned_keys, summarize
from .offline import OUTPUT, ROOT, prepare_candidate
from .protected_contract import (
    PROTOCOLS, VERSION, contract_pins, grade_protected, qualify_material, same_record, strict_json,
)
from .readiness import require

# Frozen R2 projection of ordered physical calls, semantic records and scores.
PUBLIC_REPLAY = "528c6019f02e01fa8c4e29ea157c811beae2f350aeae60c5052a5b53efa9ee00"


class PendingAuthorization(Exception):
    """No applicable decision, or the only authorized execution was already consumed."""


class IsolationBlocked(Exception):
    """Could not prove the worker and custody boundary."""


@dataclass(frozen=True)
class Files:
    plan: Path
    inputs: Path
    references: Path
    canary: Path
    output: Path


def custody_root(protocol: str = VERSION) -> Path:
    # Ignore HOME, working directory, branch, output path and run identity.
    return Path(pwd.getpwuid(os.geteuid()).pw_dir) / ".rp-analyzer" / PROTOCOLS[protocol]["suite"]


def guarded_file(path: Path, root: Path) -> bytes:
    if path.parent != root:
        raise IsolationBlocked()
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(descriptor)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or info.st_nlink != 1 or info.st_mode & 0o077):
            raise IsolationBlocked()
        return stream.read()


def owner_release(root: Path, protocol: str = VERSION) -> dict:
    """This is the first read. It must succeed before any candidate or private material access."""
    if (root / "consumed").exists() or not (root / "owner-release.json").is_file():
        raise PendingAuthorization()
    info = root.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077 or info.st_uid != os.geteuid()
            or root != root.resolve() or root.is_relative_to(ROOT)):
        raise IsolationBlocked()
    release = strict_json(guarded_file(root / "owner-release.json", root))
    required = PROTOCOLS[protocol] | {
        "decision": "owner-approved", "custodian_uid": os.geteuid(),
        "admission": "original-digests-and-independence-verified",
        "review": "public-and-cross-split-controls-passed",
    }
    fields = {"pins", "plan_sha256", "inputs_sha256", "references_sha256", "public_run"}
    if (not isinstance(release, dict) or set(release) != set(required) | fields
            or not same_record({k: release[k] for k in required}, required)
            or not re.fullmatch("[0-9a-f]{32}", release["public_run"])):
        raise PendingAuthorization()
    for name in ("plan_sha256", "inputs_sha256", "references_sha256"):
        if not re.fullmatch("[0-9a-f]{64}", release[name]):
            raise PendingAuthorization()
    # Reassessment reuses the original commitments. Each predecessor must still be consumed.
    preceding = {"P.1": (), "P.2": ("P.1",), "P.2-R1": ("P.1", "P.2")}
    for version in preceding[protocol]:
        previous = custody_root(version)
        original = strict_json(guarded_file(previous / "owner-release.json", previous))
        if (guarded_file(previous / "consumed", previous) != original["plan_sha256"].encode()
                or original["suite"] != PROTOCOLS[version]["suite"] or original["version"] != version
                or any(original[k] != release[k] for k in ("inputs_sha256", "references_sha256"))):
            raise PendingAuthorization()
    return release


def verify_public_success(release: dict, pins: dict) -> list[dict]:
    """Reconcile the exact accepted public key projection, not a claimed pass flag."""
    rows = admit(json.loads(PLAN.read_bytes()), PUBLIC.read_bytes())
    folder = OUTPUT / release["public_run"]
    summary = strict_json((folder / "summary.json").read_bytes())
    require(summary["status"] == "OK" and summary["split"] == "dev"
            and summary["run"] == release["public_run"]
            and summary["inputs"] == pins["public_inputs"]
            and all(summary[field] == pins[field] for field in ("candidate", "wheel", "lock")),
            "public candidate not qualified")
    trials = [strict_json(line) for line in (folder / "trials.jsonl").read_bytes().splitlines()]
    counts = summarize(planned_keys([row["case_id"] for row in rows]), trials)
    require(counts["status"] == "OK" and counts["reads"] == 122, "public checks failed")
    projected = sorted([r["key"], r["physical"], r["semantic_hash"], r["score"]] for r in trials)
    require(sha256(json.dumps(projected, sort_keys=True).encode()).hexdigest() == PUBLIC_REPLAY,
            "public key drift")
    return rows


def check_workspace(files: Files, root: Path) -> None:
    members = [files.plan, files.inputs, files.references, files.canary, files.output]
    if (len(set(members)) != len(members) or any(p.parent != root for p in members)
            or any(p.name in {"owner-release.json", "consumed"} for p in members)
            or os.path.lexists(files.output)):
        raise IsolationBlocked()
    # Check that the probe names a marker, never actual evaluation material.
    if guarded_file(files.canary, root) != b"M1 public isolation marker":
        raise IsolationBlocked()


def probe_isolation(python: Path, canary: Path, *materials: Path) -> None:
    """Prove actual access denial with the installed runtime before assigning any key."""
    try:
        preflight(python, canary)
        preflight(python, Path(__file__).with_name("graders") / "m1.py")
        for path in materials:
            preflight(python, path)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise IsolationBlocked() from error


def reserve_once(root: Path, release: dict) -> None:
    """A crash consumes the one execution. Never clear this durable marker on exit."""
    if not same_record(owner_release(root, release["version"]), release):
        raise PendingAuthorization()
    try:
        fd = os.open(root / "consumed", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as error:
        raise PendingAuthorization() from error
    with os.fdopen(fd, "wb") as record:
        record.write(release["plan_sha256"].encode())
        record.flush()
        os.fsync(record.fileno())
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def read_admitted_files(files: Files, root: Path, release: dict, public: list[dict]) -> tuple:
    plan = guarded_file(files.plan, root)
    require(sha256(plan).hexdigest() == release["plan_sha256"], "unapproved plan")
    record = strict_json(plan)
    require(record.get("suite") == release["suite"] and record.get("pins") == release["pins"],
            "historic or mismatched plan")
    require(all(record[k] == release[k] for k in ("inputs_sha256", "references_sha256")),
            "unapproved data revision")
    raw = guarded_file(files.inputs, root)
    references = guarded_file(files.references, root)
    return qualify_material(record, raw, references, release["pins"], public, release["version"])


def evaluate(files: Files, protocol: str = VERSION) -> dict:
    """Return aggregate measurements only. Keep the full record under the custodian."""
    from . import runner

    root = custody_root(protocol)
    release = owner_release(root, protocol)
    check_workspace(files, root)
    runner.controls_before_observation()
    revision = runner.candidate_revision()
    pins = contract_pins(revision, release["pins"]["wheel"], protocol)
    require(release["pins"] == pins, "unapproved frozen candidate")
    public = verify_public_success(release, pins)
    with TemporaryDirectory() as directory:
        try:
            python, wheel = prepare_candidate(Path(directory).resolve())
        except (OSError, subprocess.SubprocessError) as error:
            raise IsolationBlocked() from error
        require(wheel == pins["wheel"], "wheel mismatch")
        materials = (files.inputs, files.references) if protocol in ("P.2", "P.2-R1") else ()
        probe_isolation(python, files.canary, *materials)
        rows, rubrics = read_admitted_files(files, root, release, public)
        metadata = {
            "split": "protected", "candidate": revision, "wheel": wheel, "lock": pins["lock"],
            "environment": runner.environment(python), "profile": release["profile"],
            "rubric_version": protocol, "contract": pins["contract"],
            "grader": pins["grader"], "plan": release["plan_sha256"],
            "inputs": release["inputs_sha256"], "references": release["references_sha256"],
        }
        require(contract_pins(runner.candidate_revision(), wheel, protocol) == pins, "changed candidate")
        reserve_once(root, release)
        result = runner._run_assigned(python, rows, rubrics, metadata, files.output, grade_protected)
    return {key: result[key] for key in ("status", "trials", "cases", "metrics", "violations",
                                         "reads", "trial_ms", "max_ms") if key in result}
