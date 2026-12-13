"""M0-04 on macOS arm64. Only the explicit prepare mode uses PyPI."""

import errno
import hashlib
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WHEELS = ROOT / "artifacts/m0/build-macos-arm64/wheels"
FIXTURE = ROOT / "test/rp_analyzer_quality/evals/datasets/dev/clearing/evidence/m0-v1.json"
LOCKED, CANDIDATE, BACKEND = (HERE / f"{name}.txt" for name in ("locked", "candidate", "backend"))
LOCK_HASH = "5bd58e8edf6d1d43eae8032e6d743c75354096ba2c28605432cfbe9cd2567789"
PY = sys.executable
UV = [shutil.which("uv"), "--offline", "--no-config", "--no-cache", "--no-python-downloads", "-q"]


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def prepare():
    subprocess.run([PY, "-I", "-m", "venv", "download"], check=True)
    subprocess.run([
        "download/bin/python", "-I", "-m", "pip", "--isolated", "--no-cache-dir",
        "--disable-pip-version-check", "download", "--index-url", "https://pypi.org/simple",
        "--require-hashes", "--only-binary=:all:", "-q", "--dest", WHEELS,
        "-r", LOCKED, "-r", CANDIDATE, "-r", BACKEND,
    ], check=True)
    print("M0-04-PREP downloaded pinned wheels")


def install(label, wheels):
    python = Path(label) / "bin/python"
    subprocess.run([*UV, "venv", "--python", PY, label], check=True)
    args = [*UV, "pip", "install", "--python", python, "--no-index",
            "--find-links", wheels, "--find-links", "dist", "--only-binary", ":all:",
            "--require-hashes", "-r", "project.txt", "-r", LOCKED]
    if label != "baseline":
        args.extend(["-r", CANDIDATE])
    if label == "missing":
        result = subprocess.run(args, capture_output=True, text=True)
        if result.returncode != 1 or "langgraph was not found" not in result.stderr:
            raise SystemExit("Expected missing LangGraph resolution failure")
        print(f"M0-04-NEG exit={result.returncode}", result.stderr.strip())
        return
    subprocess.run(args, check=True)
    subprocess.run([*UV, "pip", "check", "--python", python], check=True)
    inputs = []
    if label == "candidate":
        fixture = json.loads(FIXTURE.read_text())
        target = fixture["target"]
        assertion, = (row["assertion"] for row in fixture["logs"]
                      if row["item"] == target["stepId"]
                      and row.get("assertion", {}).get("id") == target["assertionId"])
        inputs = [assertion["expected"], assertion["actual"]]
    subprocess.run([python, "-I", HERE / "smoke.py", *inputs], check=True)
    if label == "candidate":
        subprocess.run([python, "-I", HERE / "provider_shapes.py"], check=True)


def accept():
    with socket.socket() as sock:
        if sock.connect_ex(("127.0.0.1", 1)) != errno.EPERM:
            raise SystemExit("Network control failed")
    print("M0-04-NET loopback denied (EPERM)")
    subprocess.run([*UV, "lock", "--check", "--python", PY], cwd=ROOT, check=True)
    if digest(ROOT / "uv.lock") != LOCK_HASH:
        raise SystemExit("Lock changed, recheck trial pins before use")
    print("M0-04-LOCK sha256", LOCK_HASH)
    hashes = [row.split("sha256:")[1] for path in (LOCKED, CANDIDATE, BACKEND)
              for row in path.read_text().splitlines()]
    files = list(WHEELS.iterdir())
    if (any(f.is_symlink() or f.suffix != ".whl" for f in files)
            or sorted(hashes) != sorted(map(digest, files))):
        raise SystemExit("Wheelhouse does not match manifests")
    print("M0-04-ARTIFACTS", len(hashes), "SHA-256 matches")
    subprocess.run([
        *UV, "build", ROOT, "--python", PY, "--wheel", "--out-dir", "dist",
        "--force-pep517", "--build-constraints", BACKEND, "--require-build-hashes",
        "--no-index", "--find-links", WHEELS,
    ], check=True)
    wheel, = Path("dist").glob("*.whl")
    print("M0-04-WHEEL", wheel.name, digest(wheel))
    Path("project.txt").write_text(f"rp-analyzer-agent==0.1.0 --hash=sha256:{digest(wheel)}\n")
    install("baseline", WHEELS)
    install("candidate", WHEELS)
    shutil.copytree(WHEELS, "incomplete", ignore=shutil.ignore_patterns("langgraph-*.whl"))
    install("missing", "incomplete")


if __name__ == "__main__":
    if (sys.version_info[:2], sys.platform, platform.machine()) != ((3, 12), "darwin", "arm64"):
        raise SystemExit("This manifest targets macOS arm64 with Python 3.12")
    if not sys.argv[1:]:
        sandbox = "/usr/bin/sandbox-exec"
        os.execv(sandbox, [
            sandbox, "-p", "(version 1)(allow default)(deny network*)",
            PY, "-I", "-S", "-u", Path(__file__).resolve(), "--sandboxed",
        ])
    if sys.argv[1:] not in (["prepare"], ["--sandboxed"]):
        raise SystemExit("usage: probe.py [prepare]")
    with tempfile.TemporaryDirectory(dir="/private/tmp") as work:
        os.chdir(work)
        os.environ.clear()
        os.environ.update(HOME=work, TMPDIR=work, PATH="/usr/bin:/bin", PIP_CONFIG_FILE=os.devnull)
        if sys.argv[1] == "prepare":
            prepare()
        else:
            accept()
