"""Prepare exact wheel inputs once, then build with denied network and a cold uv."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
from urllib.parse import urlsplit
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / "artifacts/m1"
WHEELS = OUTPUT / "wheels"
LOCK = ROOT / "uv.lock"
# uv-build 0.13.10 for macOS arm64, manylinux arm64 (2.17/2.28) and x86_64.
BACKEND = "uv-build==0.13.10" + "".join(" --hash=sha256:" + value for value in (
    "77803a6d8b018b72fee40637edb12abefbbcd11a3b5906240a1f64a85937d36c",
    "fefa258ea56f462226161a03a3e83dd818c76b497d9e65a65978a128865f25c5",
    "e0eac87463cb5de0f637fc4bcf839dd1d8b88825640f4a6132d82cb21ed93b82",
    "cb1d63c6b2320ff01f25132f2d8f853c477a16253fee376518ef930873d94986",
))
LINUX_LAUNCHER = Path(__file__).resolve().with_name("linux_isolation.py")
SANDBOX = "/usr/bin/sandbox-exec"
UV = [shutil.which("uv"), "--offline", "--no-config", "--no-cache", "--no-python-downloads"]


class IsolationUnavailable(OSError):
    """Only stable stage names may be returned to the public CLI."""


class BuildFailed(ValueError):
    """The offline build or installation failed before candidate dispatch."""


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clean_environment(work: Path) -> dict[str, str]:
    return {"HOME": str(work), "TMPDIR": str(work), "PATH": "/usr/bin:/bin",
            "PIP_CONFIG_FILE": os.devnull}


def verify_build_backend() -> None:
    if not UV[0]:
        raise BuildFailed("uv_missing")
    build = tomllib.loads((ROOT / "pyproject.toml").read_text()).get("build-system")
    if build != {"requires": ["uv_build>=0.13.10,<0.14.0"], "build-backend": "uv_build"}:
        raise BuildFailed("unexpected_backend")


def export_requirements(work: Path) -> Path:
    verify_build_backend()
    subprocess.run([*UV, "lock", "--check", "--python", sys.executable],
                   cwd=ROOT, env=clean_environment(work), check=True)
    requirements = work / "runtime.txt"
    subprocess.run([*UV, "export", "--frozen", "--no-dev", "--no-emit-project",
                    "--format", "requirements-txt", "--output-file", requirements],
                   cwd=ROOT, env=clean_environment(work), stdout=subprocess.DEVNULL, check=True)
    if any("@" in line or line.startswith("-") for line in requirements.read_text().splitlines()
           if not line.startswith("#")):
        raise BuildFailed("non_registry_requirement")
    (work / "backend.txt").write_text(BACKEND + "\n")
    return requirements


def prepare(work: Path) -> None:
    """Fetch only pinned wheels from one operator-selected index, with no inherited pip settings."""
    index = os.environ.get("RP_PIP_INDEX_URL", "")
    source = urlsplit(index)
    if source.scheme != "https" or not source.hostname or any(c.isspace() for c in index):
        raise ValueError("Specify an approved HTTPS RP_PIP_INDEX_URL")
    requirements = export_requirements(work)
    env = clean_environment(work)
    subprocess.run([sys.executable, "-I", "-m", "venv", work / "fetch"], env=env, check=True)
    # Do not leak an authenticated URL into argv, output or a CalledProcessError.
    run = subprocess.run([
        work / "fetch/bin/python", "-I", "-m", "pip", "--no-cache-dir", "--no-input",
        "--disable-pip-version-check", "download", "--no-deps", "--require-hashes",
        "--only-binary=:all:", "-q", "--dest", WHEELS,
        "-r", requirements, "-r", work / "backend.txt",
    ], cwd=work, env=env | {"PIP_INDEX_URL": index}, capture_output=True)
    if run.returncode:
        raise BuildFailed("dependency_download")
    print("PREPARED", len(list(WHEELS.glob("*.whl"))), "wheels")


def build_wheel(work: Path) -> Path:
    env = clean_environment(work)
    export_requirements(work)
    subprocess.run([*UV, "build", ROOT, "--python", sys.executable, "--wheel", "--force-pep517",
                    "--build-constraints", work / "backend.txt", "--require-build-hashes",
                    "--no-index", "--find-links", WHEELS, "--out-dir", work / "dist"],
                   cwd=work, env=env, check=True)
    wheel, = (work / "dist").glob("*.whl")
    package = ROOT / "src/rp_analyzer_agent"
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    expected = {path.relative_to(package.parent).as_posix() for path in package.rglob("*.py")}
    with ZipFile(wheel) as archive:
        members = archive.namelist()
        if len(set(members)) != len(members) or not expected.issubset(members):
            raise ValueError("Duplicate or missing package module")
        for name in members:
            if name.startswith("rp_analyzer_agent/") and (name.endswith("/") or name.endswith(".py")):
                if not name.endswith("/") and archive.read(name) != (ROOT / "src" / name).read_bytes():
                    raise ValueError("Source and wheel differ")
            elif not name.startswith(f"rp_analyzer_agent-{version}.dist-info/"):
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


def isolated_build_command(command: list[str]) -> list[str]:
    """Deny network access to the builder and all its descendants."""
    if sys.platform == "linux":
        if not LINUX_LAUNCHER.is_file() or not os.access(LINUX_LAUNCHER, os.R_OK):
            raise IsolationUnavailable("build_launcher_unavailable")
        return [sys.executable, "-I", "-B", "-S", str(LINUX_LAUNCHER), "build", *command]
    if sys.platform == "darwin" and Path(SANDBOX).is_file():
        return [SANDBOX, "-p", "(version 1)(allow default)(deny network*)", *command]
    raise IsolationUnavailable("build_isolation_unavailable")


def prepare_candidate(work: Path, *, public_dev: bool = False) -> tuple[Path, str]:
    """A Linux rehearsal grants no new access to historical protected or model runs."""
    if sys.platform == "linux" and not public_dev:
        raise IsolationUnavailable("linux_public_only")
    verify_build_backend()
    if work.resolve().is_relative_to(ROOT):
        raise IsolationUnavailable("build_inside_checkout")
    command = isolated_build_command([
        sys.executable, "-I", "-B", "-S", str(Path(__file__).resolve()), "_build", str(work),
    ])
    env = clean_environment(work) | {"PATH": os.path.dirname(UV[0]) + ":/usr/bin:/bin"}
    try:
        run = subprocess.run(command, cwd=work, env=env, capture_output=True)
    except OSError as error:
        raise IsolationUnavailable("build_launcher_unavailable") from error
    if run.returncode == 20:
        raise IsolationUnavailable("build_seccomp_unavailable")
    if run.returncode:
        raise BuildFailed("offline_install" if run.returncode == 23 else "offline_build")
    wheel, = (work / "dist").glob("*.whl")
    return work / "candidate/bin/python", digest(wheel)


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        with tempfile.TemporaryDirectory() as folder:
            prepare(Path(folder))
    elif sys.argv[1:2] == ["_build"]:
        target = Path(sys.argv[2])
        artifact = build_wheel(target)
        try:
            install_wheel(target, artifact)
        except (subprocess.SubprocessError, OSError, ValueError):
            raise SystemExit(23)
    elif sys.argv[1:] == ["build"]:
        with tempfile.TemporaryDirectory() as folder:
            _, wheel_hash = prepare_candidate(Path(folder), public_dev=True)
            print(json.dumps({"wheel": wheel_hash, "lock": digest(LOCK)}))
    else:
        raise SystemExit("usage: offline.py prepare|build")
