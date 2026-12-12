"""Owner amendment C.2. Retain each technical investigation. Never retry on relevance."""

import argparse
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import stat
import subprocess
from tempfile import TemporaryDirectory
from threading import Timer
import time

from test.rp_analyzer_quality.evals.experiments.m14 import canary, canary_policy as policy
from test.rp_analyzer_quality.evals.experiments.m14.trials import investigate_once, recommend
from test.rp_analyzer_quality.evals.isolated import isolated_command, preflight
from test.rp_analyzer_quality.evals.offline import digest, prepare_candidate
from test.rp_analyzer_quality.evals.runner import candidate_revision

HERE = Path(__file__).resolve().parent
SERIES = "M1-CLOSE-01-C.2"
ORIGINAL = "a27a5858e7240eb71095fbf1611ecbc12cd0b581fd3e8d0af293d69bdc1eacf3"
FIRST_MANIFEST = "426563d5ceeb7dae6e7d27a286e6b8881b54caa62cdc7e36a124bca5b35a563a"
FIRST_RESULT = "8764797584a272a1901d1d8536860a478e8d639b33eba60176912f2f18c8c78b"
SECOND_MANIFEST = "055e2bfde0fc877478c634472d0b39d18c3117cc334d1533451db9a2940ea5fc"
SECOND_RESULT = "e638066369af56b8ca6f712a10cb8d8702e67cff3f0375644cc071f103fc455e"
RETRY_CAUSES = {"connection", "timeout", "transport", "http", "sdk", "credential", "tls",
                "response", "unknown_delivery"}
require = policy.require_release


def execution_plan() -> dict:
    original = canary.OUTPUT / "canary-manifest.json"
    require(digest(original) == ORIGINAL)
    previous = json.loads(original.read_bytes())
    proof = {name: previous[name] for name in
             ("config_sha256", "request_sha256", "view_sha256", "wire_bytes")}
    require(canary.make_manifest(candidate_revision(), previous["wheel"], proof) == previous)
    restricted = {k: previous["limits"][k] for k in
                  ("actions", "reads", "seconds", "reserve_seconds", "output_including_thinking")}
    components = {name: digest(HERE / name) for name in ("run.py", "sender.py")}
    return previous | dict(study=SERIES, supersedes=SECOND_MANIFEST, envelope="passive-metadata-v1", original=ORIGINAL, limits=restricted,
                           sender="closure-canary-sender-v2.2", sender_sha256=policy.checksum(components),
                           retries=0, retry_policy="manual_after_technical_diagnosis_only",
                           automatic_retries=0, aggregate_request_limit=None, cost_limit=None,
                           pricing="estimate_only", credential="owner_designated_development_file",
                           terminal="first_technical_success")


def write_once(path: Path, record: dict) -> None:
    """Persist both the file and its directory entry before the next state transition."""
    with path.open("xb") as handle:
        handle.write(policy.canonical_bytes(record))
        handle.flush()
        os.fsync(handle.fileno())
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def load(path: Path) -> dict:
    policy.private_file(path)
    raw = path.read_bytes()
    record = json.loads(raw)
    require(policy.canonical_bytes(record) == raw)
    return record


def authorization(folder: Path, plan: dict) -> dict:
    info = folder.lstat()
    require(folder.resolve() == folder and stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) == 0o700 and not (folder / "owner-release.json").exists()
            and not (folder / "consumed.json").exists())
    release = load(folder / "c2-r2-release.json")
    require(release["manifest"] == policy.checksum(plan) and release["scope"] == SERIES
            and release["decision"] == "Owner" and release["matrix"] == 0
            and release["public_research_exception"] is True
            and release["sender"] == plan["sender"] and release["expires"] > time.time())
    return release


def next_attempt(folder: Path, plan: dict, diagnosis: str | None) -> dict:
    """A crash or a technically valid display stops the series, even for an irrelevant log."""
    attempts = sorted(folder.glob("attempt-*"))
    previous = None
    for index, path in enumerate(attempts, 1):
        require(path.name == f"attempt-{index:08d}")
        record = load(path / "result.json")
        receipt = load(path / "receipt.json")
        expected = policy.checksum(plan)
        # Preserve the failed pre-DNS dispatch under its actual reviewed manifest.
        if index == 1 and record["manifest"] == FIRST_MANIFEST:
            require(digest(path / "result.json") == FIRST_RESULT)
            expected = FIRST_MANIFEST
        if index == 2 and record["manifest"] == SECOND_MANIFEST:
            require(digest(path / "result.json") == SECOND_RESULT)
            expected = SECOND_MANIFEST
        require(record["receipt"] == digest(path / "receipt.json")
                and record["attempt"] == index and record["previous"] == previous
                and record["manifest"] == receipt["manifest_sha256"] == expected
                and record["technical"] == receipt["technical"] == "FAILED"
                and record["stage"] in RETRY_CAUSES and record["mode"] == receipt["mode"] == "live")
        previous = digest(path / "result.json")
    if attempts:
        require(diagnosis == record["stage"])
    else:
        require(diagnosis is None)
    return dict(attempt=len(attempts)+1, previous=previous, diagnosis=diagnosis,
                manifest=policy.checksum(plan))


@contextmanager
def allocate(folder: Path, plan: dict, diagnosis: str | None):
    auth = authorization(folder, plan)
    with (folder / "c2-lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assignment = next_attempt(folder, plan, diagnosis)
        if diagnosis:
            review = load(folder / ("diagnosis-%08d.json" % assignment["attempt"]))
            require(review["assignment"] == assignment and review["resolution"] in
                    {"environment_corrected", "transient_fault_confirmed", "delivery_reviewed"})
        path = folder / ("attempt-%08d" % assignment["attempt"])
        path.mkdir(mode=0o700)
        write_once(path / "start.json", assignment)
        yield path, assignment, auth


class Sender:
    """One SDK offer within the original investigation deadline. No key in the coordinator."""

    def __init__(self, python: Path, plan: dict, path: Path, release: dict | None):
        self.python, self.plan, self.path, self.release = python, plan, path, release
        self.mode = "live" if release else "mock"
        self.stage, self.http_status, self.audit = "sdk", None, None

    def command(self) -> list[str]:
        files = [canary.HERE / "provider.py", canary.HERE / "canary_policy.py", HERE / "sender.py"]
        program = "\n".join([*(f.read_text() for f in files), "run_sender()"])
        cmd = isolated_command(self.python, program)
        if self.release:
            source = json.dumps(self.release["source"])
            require(cmd[2].count("(deny network*)") == 1)
            rule = f'(allow file-read* (literal {source})) (allow network-outbound (remote tcp "*:443"))'
            # macOS resolves the pinned hostname through this local Unix socket.
            rule += ' (allow network-outbound (literal "/private/var/run/mDNSResponder"))'
            cmd[2] = cmd[2].replace("(deny network*)", rule)
        return cmd

    def submit(self, key: tuple, view: dict, deadline: float, permitted) -> dict:
        require(key == canary.KEY and permitted() and policy.checksum(view) == self.plan["view_sha256"])
        with subprocess.Popen(self.command(), cwd=self.python.parent.parent, env={}, text=True,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as child:
            timer = Timer(max(0, deadline - time.monotonic()), child.kill)
            timer.start()
            dispatched = False
            try:
                source = self.release["source"] if self.release else None
                print(json.dumps(dict(mode=self.mode, source=source, view=view, cutoff=deadline)),
                      file=child.stdin, flush=True)
                proof = json.loads(child.stdout.readline(2048))
                expected = {name: self.plan[name] for name in
                            ("config_sha256", "request_sha256", "view_sha256", "wire_bytes")}
                require(proof == expected and execution_plan() == self.plan)
                if self.release:
                    require(authorization(self.path.parent, self.plan) == self.release)
                require(permitted() and time.monotonic() < deadline)
                write_once(self.path / "dispatch.json", proof)
                require(permitted() and time.monotonic() < deadline)
                dispatched = True
                print(json.dumps(dict(request=proof["request_sha256"], mode=self.mode,
                                      expires=self.release["expires"] if self.release else None)),
                      file=child.stdin, flush=True)
                reply = json.loads(child.stdout.readline(8192))
                require(child.wait(timeout=max(0, deadline-time.monotonic())) == 0)
                self.stage, self.http_status = reply["stage"], reply["http_status"]
                self.audit = reply["audit"]
                return reply["proposal"]
            except (ValueError, OSError, subprocess.TimeoutExpired):
                if dispatched and self.release:
                    self.stage = "unknown_delivery"
                    return dict(status="DELIVERY_UNKNOWN", reserved=True, live_sends=None, mock_sends=0)
                return dict(status="BLOCKED", mock_sends=0, live_sends=0)
            finally:
                timer.cancel()
                if child.poll() is None:
                    child.kill()


def investigate(python: Path, plan: dict, path: Path, assignment: dict, release: dict | None):
    sender = Sender(python, plan, path, release)
    row = canary.canary()
    require(policy.checksum(row) == plan["input_sha256"])
    trial = recommend(canary.KEY, investigate_once(python, row, canary.KEY), sender)
    proposal, nav = trial.get("proposal") or {}, trial.get("navigation") or {}
    technical = "FAILED"
    if nav.get("origin") == "withheld":
        technical = "WITHHELD"
    elif nav.get("origin") == "model" and proposal.get("status") == "OK" and nav["reference"] == "passed":
        technical = "OK"
    receipt = dict(candidate=plan["candidate"], wheel=plan["wheel"], mode=sender.mode,
                   technical=technical, trial=trial, manifest_sha256=policy.checksum(plan))
    write_once(path / "receipt.json", receipt)
    usage = proposal.get("usage")
    estimate = None
    if release and usage:
        estimate = usage["input"] * 750 + (usage["candidate"] + usage["thought"]) * 3750
    result = assignment | dict(mode=sender.mode, technical=technical, receipt=digest(path / "receipt.json"),
                               stage=sender.stage, http_status=sender.http_status, ms=trial["ms"],
                               status=proposal.get("status"), finish=proposal.get("finish_reason"),
                               mock_sends=proposal.get("mock_sends"), live_sends=proposal.get("live_sends"),
                               usage=usage, estimated_nano_usd=estimate, origin=nav.get("origin"))
    if sender.audit is not None:
        write_once(path / "envelope.json", sender.audit)
        result["envelope"] = digest(path / "envelope.json")
    write_once(path / "result.json", result)
    print(json.dumps(result))
    return technical == "OK"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("mock", "live"))
    parser.add_argument("--diagnosis", choices=sorted(RETRY_CAUSES))
    args = parser.parse_args()
    os.umask(0o077)
    plan = execution_plan()
    public = canary.OUTPUT / "c2-r2"
    if args.mode == "live":
        require(load(public / "manifest.json") == plan)
        require(load(public / "result.json")["technical"] == "OK")
        authorization(policy.authority_directory(), plan)
    with TemporaryDirectory() as install:
        python, wheel = prepare_candidate(Path(install).resolve())
        require(wheel == plan["wheel"])
        preflight(python, canary.HERE / "score.py")
        if args.mode == "mock":
            public.mkdir(mode=0o700)
            write_once(public / "manifest.json", plan)
            start = dict(attempt=1, previous=None, diagnosis=None, manifest=policy.checksum(plan))
            return int(not investigate(python, plan, public, start, None))
        with allocate(policy.authority_directory(), plan, args.diagnosis) as (path, assignment, release):
            return int(not investigate(python, plan, path, assignment, release))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        raise SystemExit("BLOCKED preserve existing records for review")
