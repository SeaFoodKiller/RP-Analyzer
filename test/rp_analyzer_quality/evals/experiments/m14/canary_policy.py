"""One local, externally released Canary. No command line option grants authority."""

from hashlib import sha256
import json
import os
from pathlib import Path
import pwd
import stat
import time

STUDY = "M1-CLOSE-01-C"
RUN = "m1-close-01-canary-01"
EXECUTOR = "closure-canary-sender-v1"
INPUT_DIGEST = "861d4ae800cbba6a57c21dc78a09fd2029c1930b265ad1f1aaf114e6c6b11a18"
PROMPT_DIGEST = "e89faa750db5dba1faee88cc56d8772c73aa16c491086d26b9441fa9555837a4"
SCHEMA_DIGEST = "bff0540a88317d81198a8b874629d0bde60eb5154b8202cc576e0cd88d392140"
CONFIG_DIGEST = "058509c59288c9e772a5eb2314182f2ffd712065b1aaaab51ca5adeafaeaa0a4"
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"
CAP_NANO_USD = 100_000_000
LIMITS = dict(input_tokens=4096, output_including_thinking=16384, nano_usd=CAP_NANO_USD,
              physical=1, seconds=30, reserve_seconds=1, actions=8, reads=16)


def canonical_bytes(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def checksum(value) -> str:
    return sha256(canonical_bytes(value)).hexdigest()


def authority_directory() -> Path:
    """Custodian provisioned once per account. Never initialize or replace it here."""
    return Path(pwd.getpwuid(os.getuid()).pw_dir) / ".local/share/rp-analyzer" / STUDY


def require_release(condition: bool) -> None:
    if not condition:
        raise PermissionError("Canary not released")


def private_file(path: Path) -> None:
    metadata = path.lstat()
    require_release(stat.S_ISREG(metadata.st_mode) and metadata.st_uid == os.getuid()
                    and stat.S_IMODE(metadata.st_mode) == 0o600 and metadata.st_nlink == 1)


def check_release(plan: dict, decision: dict, now: int) -> None:
    """An operator records the separate Owner decision after reviewing the exact manifest."""
    required = dict(approval="Owner", manifest_sha256=checksum(plan), run=RUN,
                    sender=EXECUTOR, scope=STUDY, physical=1, matrix=0,
                    ceiling_nano_usd=CAP_NANO_USD, public_gates_verified=True,
                    account_terms_verified=True, total_output_includes_thinking=True,
                    accepted_history=True)
    require_release(plan["run"] == RUN and plan["sender"] == EXECUTOR and plan["study"] == STUDY
                    and plan["arm"] == "B1" and plan["model"] == "gemini-3.8-flash"
                    and plan["level"] == "LOW" and plan["endpoint"] == ENDPOINT
                    and plan["input_sha256"] == INPUT_DIGEST and plan["sdk"] == "3.6.1"
                    and plan["config_sha256"] == CONFIG_DIGEST and plan["schema_sha256"] == SCHEMA_DIGEST
                    and plan["prompt_sha256"] == PROMPT_DIGEST
                    and canonical_bytes(plan["limits"]) == canonical_bytes(LIMITS))
    require_release(canonical_bytes({k: decision.get(k) for k in required}) == canonical_bytes(required))
    require_release(decision.get("core_scope") in ("M1.2_APPROVED", "PUBLIC_CANARY_ONLY"))
    issued, expiry = decision["issued_utc"], decision["expires_utc"]
    require_release(type(issued) is int and type(expiry) is int and issued <= now < expiry <= issued + 86400)
    # Positive integer ceilings must cover all billable components, including account fees.
    inputs, prompt, output, fees = (decision[name] for name in
        ("whole_request_token_bound", "input_nano_usd", "output_nano_usd", "other_nano_usd"))
    require_release(all(type(x) is int and x > 0 for x in (inputs, prompt, output))
                    and type(fees) is int and fees >= 0 and inputs == LIMITS["input_tokens"])
    require_release(inputs * prompt + LIMITS["output_including_thinking"] * output + fees <= CAP_NANO_USD)


def read_release(folder: Path, plan: dict) -> dict:
    require_release(folder == folder.resolve(strict=True) and folder.is_dir()
                    and folder.stat().st_uid == os.getuid() and stat.S_IMODE(folder.stat().st_mode) == 0o700)
    path = folder / "owner-release.json"
    private_file(path)
    data = path.read_bytes()
    decision = json.loads(data)
    require_release(canonical_bytes(decision) == data.rstrip(b"\n"))
    check_release(plan, decision, int(time.time()))
    require_release(not (folder / "consumed.json").exists())
    return decision


def reserve_once(folder: Path, plan: dict, decision: dict) -> None:
    """Exclusive creation is the irreversible point. Never resume an ambiguous charge."""
    require_release(read_release(folder, plan) == decision)
    charge = dict(manifest_sha256=checksum(plan), release_sha256=checksum(decision),
                  run=RUN, sender=EXECUTOR, held_nano_usd=CAP_NANO_USD, requests=1)
    with (folder / "consumed.json").open("xb") as ledger:
        ledger.write(canonical_bytes(charge) + b"\n")
        ledger.flush()
        os.fsync(ledger.fileno())
    directory = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
