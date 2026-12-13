"""The additional FIX-01 assignments are separate from the original 45 scripts."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from .admission import PUBLIC_SHA, cold_rebuild
from .grades import business_paths, check, same

FIX_SHA = "d9cc29390ce5763a25ab1aaf251a20957d9650f5df7219a734e2b9a310899682"
PARENTS = tuple("parent_" + name for name in "missing null int object array float bool empty".split())
RESTARTS = "intact reverse uuid stats early start end after uuid_mid stats_mid stats_sibling".split()
CLOCKS = "wait_0 wait_29 wait_30 wait_31 db_short db_expired takeover final".split()
FRESH = "complete uuid early single before start end after".split()
LEGACY = ("null", "object", "committed")
DIRECT = [*FRESH, *PARENTS, *CLOCKS]
WORKERS = [*RESTARTS, *PARENTS, *("replay_" + name for name in PARENTS),
           *("legacy_" + name for name in LEGACY), "db_expired", "takeover"]


def admit_fix(raw: bytes, original: dict) -> dict:
    check(sha256(raw).hexdigest() == FIX_SHA, "unadmitted FIX-01 inputs")
    bundle = json.loads(raw)
    check(bundle["base_sha256"] == PUBLIC_SHA and len(set(WORKERS)) == 32 and len(set(DIRECT)) == 24,
          "base or trial inventory")
    for group, expected in (("parents", PARENTS), ("clocks", CLOCKS), ("legacy", LEGACY), ("restarts", RESTARTS)):
        same(sorted(bundle[group]), sorted(expected), group + " inventory")
    cases = bundle["sources"]
    for name in ("complete", "distinct", "peer"):
        same(cases[name], original["sources"][name], "public " + name)
    base = cases["complete"]
    paths = business_paths(base)
    for key, parent in zip(PARENTS, ("missing", None, 999, {"id": 999}, [999], 1.5, False, ""), strict=True):
        expected = deepcopy(base)
        if parent != "missing":
            expected["responses"][paths[2]]["body"]["parent"] = parent
        same(cases[key], expected, "unpaired Suite " + key)
    for key, seconds in (("single", 15), ("before", 8), ("start", 9), ("end", 43), ("after", 44)):
        body = cases[key]["responses"][paths[7]]["body"]
        same(body["page"], dict(number=1, size=20, totalElements=1, totalPages=1), "independent time control")
        expected = deepcopy(base)
        log, = expected["responses"].pop(paths[8])["body"]["content"]
        log["time"] = f"2026-01-02T14:05:{seconds:02}Z"
        expected["responses"][paths[7]]["body"] = dict(content=[log], page=body["page"])
        same(cases[key], expected, "one-page event " + key)
    same(bundle["mutations"], {
        "uuid": dict(ref="item:62", field="uuid", value=cases["peer"]["target"]["original_uuid"]),
        "stats": dict(ref="item:79", field="hasStats", value=True),
        "early": dict(ref="log:910", field="eventTime", value="2026-01-02T14:05:05+00:00"),
        "after": dict(ref="log:910", field="eventTime", value="2026-01-02T14:05:44+00:00"),
        "reverse": dict(ref="items", field="refs", value="reverse"),
    }, "fault definitions")
    for key, trial in bundle["restarts"].items():
        change = key.split("_")[0]
        same(trial, dict(source={"start": "start", "end": "end", "after": "end",
                                 "stats_sibling": "distinct"}.get(key, "complete"),
                         barrier="items_checkpoint" if key.endswith("_mid") else "before_commit",
                         mutation=change if change in bundle["mutations"] else None), "restart schedule")
    return bundle


def admit_rebuild(folder: Path) -> dict:
    """Compare two empty roots containing only public generators and no site packages."""
    base = cold_rebuild(folder)
    inputs = Path(__file__).resolve().parents[1] / "datasets/dev"
    builds = []
    for _ in range(2):
        with TemporaryDirectory(dir=folder) as root:
            for module in ("m22/inputs.py", "m22/fix01.py", "m21/inputs.py", "m21/fix01.py",
                           "m20/inputs.py", "shared/make_attempts.py"):
                target = Path(root) / "public" / module
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(inputs / module, target)
            builds.append(subprocess.check_output([sys.executable, "-BS", "-m", "public.m22.fix01"],
                                                  cwd=root, env={"PYTHONUTF8": "1"}))
    check(builds[0] == builds[1], "cold build mismatch")
    return admit_fix(builds[0], base)
