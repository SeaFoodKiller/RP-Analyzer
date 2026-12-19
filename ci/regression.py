"""Bind all A phases to the same wheel. Export only version identifiers and counts."""

from hashlib import sha256
from importlib.metadata import distribution, version
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
from sysconfig import get_path
from urllib.parse import unquote, urlsplit
from zipfile import ZipFile

GROUPS = ("unit", "contract", "system", "producer", "grader", "runner")
# SHA-256 of the six ordered arrays in the FIX-03 macOS suite.ids file.
FIX03 = "d376ea1392e3d1daa745f8c35628631fe9f1bdf871c339ae5e15ed27115c4392"


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def write(path: Path, value: dict) -> None:
    with path.open("x") as output:
        json.dump(value, output, indent=2, sort_keys=True)
        output.write("\n")


def installed_version(work: Path, expected: str) -> dict:
    """Check both the ordinary -m import and the isolated worker's wheel against Git."""
    import rp_analyzer_agent
    from test.rp_analyzer_quality.integration.m22_fix02 import applications

    require(sys.version_info[:2] == (3, 12), "Python 3.12 required")
    require(Path(sys.prefix).resolve() == work / "replay", "unexpected interpreter")
    app = applications(Path.cwd(), Path(sys.executable))
    require(not expected or expected == app["revision"], "unexpected checkout")
    wheel, = (work / "dist").glob("*.whl")
    origin = json.loads(distribution("rp-analyzer-agent").read_text("direct_url.json"))
    require(Path(unquote(urlsplit(origin["url"]).path)) == wheel, "wrong installed wheel")
    require(sha256(wheel.read_bytes()).hexdigest() == app["wheel"], "changed wheel")
    imported = Path(rp_analyzer_agent.__file__).resolve()
    expected_import = Path(get_path("purelib")) / "rp_analyzer_agent/__init__.py"
    require(imported == expected_import, "source shadowed installed application")
    with ZipFile(wheel) as archive:
        allowed = {str(p.relative_to("src")) for p in Path("src/rp_analyzer_agent").rglob("*.py")}
        for name in allowed:
            parts = Path(name).parts
            require(not any(p.startswith(("test", "grader", "answer", "fixture")) for p in parts),
                    "quality material in application")
            require(archive.read(name) == (imported.parents[1] / name).read_bytes(), "changed import")
        metadata = f"rp_analyzer_agent-{version('rp-analyzer-agent')}.dist-info/"
        allowed.update(metadata + name for name in ("METADATA", "RECORD", "WHEEL", "entry_points.txt"))
        files = [name for name in archive.namelist() if not name.endswith("/")]
        require(sorted(files) == sorted(allowed), "unexpected wheel payload")

    def git_tree(folder: str) -> str:
        return subprocess.check_output(["git", "rev-parse", "HEAD:" + folder], text=True).strip()

    versions = {name: version(name) for name in ("langgraph", "langgraph-checkpoint-postgres",
                                                "psycopg", "psycopg-binary", "psycopg-pool")}
    versions["python"] = platform.python_version()
    versions["uv"] = subprocess.check_output(["uv", "--version"], text=True).split()[1]
    require(all(re.fullmatch(r"\d+\.\d+\.\d+", v) for v in versions.values()), "unexpected version")
    require(platform.system() in {"Linux", "Darwin"} and platform.machine() in {"arm64", "aarch64", "x86_64"},
            "unsupported environment")
    return dict(revision=app["revision"], wheel=app["wheel"], source=git_tree("src"),
                tests=git_tree("test"), ci=git_tree("ci"), lock=sha256(Path("uv.lock").read_bytes()).hexdigest(),
                system=platform.system(), machine=platform.machine(), versions=versions)


def count_groups(methods: dict, history: dict) -> dict:
    """One passing execution per collected method. No group swaps, renames or removals."""
    require(set(methods) == set(history) == set(GROUPS), "missing or unexpected group")
    seen = set()
    counts = {}
    for label in GROUPS:
        row = methods[label]
        ids = set(row["collected"])
        require(bool(ids) and not seen.intersection(ids), "empty group or repeated method")
        seen.update(ids)
        require(sorted(ids) == row["collected"] == row["executed"] == row["passed"], "method did not pass once")
        require(set(history[label]) <= ids, "missing FIX-03 method")
        for field in ("failed", "errors", "skipped"):
            require(row[field] == [], "non-passing group")
        counts[label] = dict(collected=len(ids), executed=len(row["executed"]), passed=len(row["passed"]),
                             failed=len(row["failed"]), errors=len(row["errors"]), skipped=len(row["skipped"]),
                             added=len(ids) - len(history[label]), removed=0)
    return counts


def regression_counts(work: Path) -> dict:
    history = json.loads(Path("ci/fix03-methods.json").read_bytes())
    raw = json.dumps([history[label] for label in GROUPS]).encode()
    require(sha256(raw).hexdigest() == FIX03, "changed FIX-03 baseline")
    methods = json.loads((work / "methods.json").read_bytes())
    return count_groups(methods, history)


def native_counts(work: Path, app: dict) -> dict:
    from test.rp_analyzer_quality.evals.datasets.dev.m22.fix04 import verify

    trials = verify(work / "fix04.json")["native"]
    keys = {plan["key"] for plan in trials}
    require(len(keys) == len(trials) == 14, "incomplete FIX-04 inventory")
    folder = work / "native"
    installed = json.loads((folder / "application.json").read_bytes())
    require(all(installed[key] == app[key] for key in ("revision", "wheel")), "native version drift")
    require({p.parent.name for p in folder.glob("*/observations.json")} == keys, "missing native case")
    require(not (work / "pg/pg.env").exists(), "database login retained")
    return dict(postgres="18.6", fix04=len(keys), interrupted_duplicate=1)


def main(phase: str, directory: str, expected: str) -> None:
    work = Path(directory)
    app = installed_version(work, expected)
    if phase == "build":
        write(work / "build.json", app)
    else:
        require(json.loads((work / "build.json").read_bytes()) == app, "installation drift")
    if phase in {"all", "offline", "guest"}:
        app["groups"] = regression_counts(work)
    if phase in {"all", "native", "guest"}:
        app["native"] = native_counts(work, app)
    if phase in {"offline", "native", "all", "guest"}:
        write(Path("artifacts/m2-a.json") if phase == "all" else work / f"{phase}.json", app)
        print(json.dumps(app, sort_keys=True))


if __name__ == "__main__":
    main(*sys.argv[1:])
