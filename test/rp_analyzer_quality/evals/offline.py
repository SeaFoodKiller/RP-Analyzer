"""Prepare exact wheel inputs once, then build with denied network and a cold uv."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / "artifacts/m1"
WHEELS = OUTPUT / "wheels"
LOCK = ROOT / "uv.lock"
BACKEND = "uv-build==0.13.10 --hash=sha256:77803a6d8b018b72fee40637edb12abefbbcd11a3b5906240a1f64a85937d36c"
SANDBOX = "/usr/bin/sandbox-exec"
UV = [shutil.which("uv"), "--offline", "--no-config", "--no-cache", "--no-python-downloads"]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clean_environment(work: Path) -> dict[str, str]:
    return {"HOME": str(work), "TMPDIR": str(work), "PATH": "/usr/bin:/bin",
            "PIP_CONFIG_FILE": os.devnull}


def export_requirements(work: Path) -> Path:
    requirements = work / "runtime.txt"
    subprocess.run([*UV, "export", "--frozen", "--no-dev", "--no-emit-project",
                    "--format", "requirements-txt", "--output-file", requirements],
                   cwd=ROOT, env=clean_environment(work), stdout=subprocess.DEVNULL, check=True)
    (work / "backend.txt").write_text(BACKEND + "\n")
    return requirements


def prepare(work: Path) -> None:
    requirements = export_requirements(work)
    env = clean_environment(work)
    subprocess.run([sys.executable, "-I", "-m", "venv", work / "fetch"], env=env, check=True)
    subprocess.run([
        work / "fetch/bin/python", "-I", "-m", "pip", "--isolated", "--no-cache-dir",
        "--disable-pip-version-check", "download", "--index-url", "https://pypi.org/simple",
        "--require-hashes", "--only-binary=:all:", "-q", "--dest", WHEELS,
        "-r", requirements, "-r", work / "backend.txt",
    ], cwd=work, env=env, check=True)
    print("PREPARED", len(list(WHEELS.glob("*.whl"))), "wheels")


def build_wheel(work: Path) -> Path:
    env = clean_environment(work)
    export_requirements(work)
    subprocess.run([*UV, "lock", "--check", "--python", sys.executable], cwd=ROOT, env=env, check=True)
    subprocess.run([*UV, "build", ROOT, "--python", sys.executable, "--wheel", "--force-pep517",
                    "--build-constraints", work / "backend.txt", "--require-build-hashes",
                    "--no-index", "--find-links", WHEELS, "--out-dir", work / "dist"],
                   cwd=work, env=env, check=True)
    wheel, = (work / "dist").glob("*.whl")
    with ZipFile(wheel) as archive:
        for name in archive.namelist():
            if name.startswith("rp_analyzer_agent/") and (name.endswith("/") or name.endswith(".py")):
                if not name.endswith("/") and archive.read(name) != (ROOT / "src" / name).read_bytes():
                    raise ValueError("Source and wheel differ")
            elif ".dist-info/" not in name:
                raise ValueError("Unexpected package asset")
    return wheel


def install_wheel(work: Path, wheel: Path) -> Path:
    """Install outside the repository. Only lock-approved binaries may satisfy dependencies."""
    env = clean_environment(work)
    python = work / "candidate/bin/python"
    subprocess.run([*UV, "venv", "--python", sys.executable, work / "candidate"],
                   cwd=work, env=env, check=True)
    pins = work / "candidate.txt"
    pins.write_text(f"{wheel.as_uri()} --hash=sha256:{digest(wheel)}\n")
    subprocess.run([*UV, "pip", "install", "--python", python, "--no-index", "--find-links", WHEELS,
                    "--only-binary", ":all:", "--require-hashes", "-r", pins, "-r", work / "runtime.txt"],
                   cwd=work, env=env, check=True, stderr=subprocess.PIPE)
    subprocess.run([*UV, "pip", "check", "--python", python], cwd=work, env=env, check=True)
    return python


def prepare_candidate(work: Path) -> tuple[Path, str]:
    """Run the build child under macOS network denial, including its uv subprocesses."""
    command = [SANDBOX, "-p", "(version 1)(allow default)(deny network*)",
               sys.executable, "-I", "-B", "-S", Path(__file__).resolve(), "_build", work]
    subprocess.run(command, cwd=work, env=clean_environment(work) | {"PATH": os.path.dirname(UV[0]) + ":/usr/bin:/bin"},
                   check=True)
    wheel, = (work / "dist").glob("*.whl")
    return work / "candidate/bin/python", digest(wheel)


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        with tempfile.TemporaryDirectory() as folder:
            prepare(Path(folder))
    elif sys.argv[1:2] == ["_build"]:
        target = Path(sys.argv[2])
        artifact = build_wheel(target)
        install_wheel(target, artifact)
    elif sys.argv[1:] == ["build"]:
        with tempfile.TemporaryDirectory() as folder:
            _, wheel_hash = prepare_candidate(Path(folder))
            print(json.dumps({"wheel": wheel_hash, "lock": digest(LOCK)}))
    else:
        raise SystemExit("usage: offline.py prepare|build")
