"""One separately authorized public status probe. The full matrix stays offline."""

import argparse
from importlib.metadata import version
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Timer
from time import monotonic

from ...datasets.dev.closure.produce import canary
from ...isolated import isolated_command, preflight
from ...offline import digest, LOCK, ROOT, prepare_candidate
from ...runner import candidate_revision
from . import canary_policy as policy
from .trials import investigate_once, recommend

HERE = Path(__file__).resolve().parent
OUTPUT = ROOT / "artifacts/closure"
KEY = (17, 1, "B1")
SOURCES = ("provider.py", "canary_policy.py", "canary_wire.py")


def make_manifest(candidate: str, wheel: str, proof: dict) -> dict:
    """Bind the captured SDK bytes from the rehearsal and the full trusted source version."""
    from . import provider
    from hashlib import sha256
    policy.require_release(proof["config_sha256"] == policy.CONFIG_DIGEST
                           and sha256(provider.PROMPT.encode()).hexdigest() == policy.PROMPT_DIGEST
                           and policy.checksum(provider.SCHEMA) == policy.SCHEMA_DIGEST)
    senders = {name: digest(HERE / name) for name in (*SOURCES, "canary.py")}
    return dict(study=policy.STUDY, run=policy.RUN, sender=policy.EXECUTOR,
                sender_sha256=policy.checksum(senders), candidate=candidate, wheel=wheel,
                lock=digest(LOCK), input_sha256=policy.INPUT_DIGEST, arm="B1",
                model="gemini-3.8-flash", level="LOW", sdk=version("google-genai"),
                endpoint=policy.ENDPOINT, prompt_version="m14-v1",
                prompt_sha256=policy.PROMPT_DIGEST, schema_sha256=policy.SCHEMA_DIGEST,
                limits=policy.LIMITS, matrix_requests=0, retries=0, **proof)


def sender_command(python: Path, key_file: Path | None) -> list[str]:
    """Only the single approved process may use TLS or read the dedicated file."""
    sources = [(HERE / name).read_text() for name in SOURCES]
    command = isolated_command(python, "\n".join([*sources, "run_sender()"]))
    if key_file is not None:
        profile = command[2]
        policy.require_release(profile.count("(deny network*)") == 1)
        permissions = (f"(allow file-read* (literal {json.dumps(str(key_file))})) "
                       '(allow network-outbound (remote tcp "*:443"))')
        command[2] = profile.replace("(deny network*)", permissions)
    return command


class SingleOffer:
    """Recheck authorization after the SDK constructs the request and before sending."""

    def __init__(self, python: Path, candidate: str, wheel: str, approved: dict | None):
        self.python, self.candidate, self.wheel = python, candidate, wheel
        self.approved = approved
        self.mode = "live" if approved is not None else "mock"
        self.manifest = None
        self.consumed = False

    def submit(self, key: tuple, view: dict, deadline: float, permitted) -> dict:
        policy.require_release(self.manifest is None and key == KEY and permitted())
        folder = policy.authority_directory()
        key_file = folder / "dedicated-key" if self.approved else None
        command = sender_command(self.python, key_file)
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, env={}, text=True,
                              cwd=self.python.parent.parent) as child:
            kill = Timer(max(0, deadline - monotonic()), child.kill)
            kill.start()
            try:
                message = dict(view=view, cutoff=deadline, mode=self.mode, dedicated_file=str(key_file))
                print(json.dumps(message), file=child.stdin, flush=True)
                proof = json.loads(child.stdout.readline(2048))
                policy.require_release(set(proof) == {"config_sha256", "view_sha256",
                                                       "request_sha256", "wire_bytes"}
                                       and proof["view_sha256"] == policy.checksum(view))
                self.manifest = make_manifest(self.candidate, self.wheel, proof)
                permit = dict(request=proof["request_sha256"], mode=self.mode)
                if self.approved is not None:
                    policy.require_release(policy.checksum(self.manifest) == policy.checksum(self.approved)
                                           and candidate_revision() == self.candidate)
                    decision = policy.read_release(folder, self.manifest)
                    policy.require_release(permitted() and monotonic() < deadline)
                    policy.reserve_once(folder, self.manifest, decision)
                    self.consumed = True
                    permit["expires"] = decision["expires_utc"]
                policy.require_release(permitted() and monotonic() < deadline)
                print(json.dumps(permit), file=child.stdin, flush=True)
                receipt = json.loads(child.stdout.readline(8192))
                policy.require_release(child.wait(timeout=max(0, deadline - monotonic())) == 0)
                return receipt
            except (OSError, ValueError, subprocess.TimeoutExpired):
                if self.consumed:
                    return dict(status="DELIVERY_UNKNOWN", reserved=True, live_sends=None, mock_sends=0)
                return {"status": "BLOCKED"}
            finally:
                kill.cancel()
                if child.poll() is None:
                    child.kill()


def run(mode: str) -> dict:
    policy.require_release(mode in {"mock", "live"})
    candidate = candidate_revision()
    approved = None
    manifest_file = OUTPUT / "canary-manifest.json"
    if mode == "live":
        # No key lookup at preflight. The custodian gate precedes all investigations.
        approved = json.loads(manifest_file.read_bytes())
        policy.require_release(approved["candidate"] == candidate and not (OUTPUT / "canary-live.json").exists())
        policy.read_release(policy.authority_directory(), approved)
    row = canary()
    policy.require_release(policy.checksum(row) == policy.INPUT_DIGEST)
    with TemporaryDirectory() as temp:
        python, wheel = prepare_candidate(Path(temp).resolve())
        preflight(python, HERE / "score.py")
        sender = SingleOffer(python, candidate, wheel, approved)
        observation = investigate_once(python, row, KEY)
        trial = recommend(KEY, observation, sender)
    proposal = trial.get("proposal") or {}
    nav = trial.get("navigation") or {}
    policy.require_release(sender.manifest is not None)
    if mode == "live":
        policy.require_release(sender.consumed)
    technical = "FAILED"
    if nav.get("origin") == "withheld":
        technical = "WITHHELD"
    elif nav.get("origin") == "model" and proposal.get("status") == "OK" and nav["reference"] == "passed":
        technical = "OK"
    output = dict(candidate=candidate, wheel=wheel, mode=mode, technical=technical,
                  trial=trial, manifest_sha256=policy.checksum(sender.manifest))
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if mode == "mock":
        save(manifest_file, sender.manifest)
    save(OUTPUT / f"canary-{mode}.json", output)
    return dict(technical=technical, mode=mode, manifest_sha256=output["manifest_sha256"],
                mock_sends=proposal.get("mock_sends"), live_sends=proposal.get("live_sends"))


def save(path: Path, record: dict) -> None:
    with path.open("xb") as stream:
        stream.write(policy.canonical_bytes(record))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["mock", "live"], default="mock")
    args = parser.parse_args()
    try:
        result = run(args.mode)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print("BLOCKED check the release and reservation, never retry a live run")
        return 2
    print(json.dumps(result))
    return int(result["technical"] != "OK")


if __name__ == "__main__":
    raise SystemExit(main())
