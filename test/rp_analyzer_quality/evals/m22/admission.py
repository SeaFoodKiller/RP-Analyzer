"""Frozen public inventory and reachability checks before launching any worker."""

from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from .grades import business_paths, check, same, snapshot

PUBLIC_SHA = "d68bd0caa88fb0bc7a039f7b01f7e02eb7cfc42c0728f0bd61e4e086ee4fea79"
GROUPS = (
    "serial race takeover conflict independent",
    "admitted",
    "reserved unknown ledger checkpoint lost_ref page1 unversioned distinct shared",
    "before after confirmed revoked",
    "late_log same_total reopened new_retry reanalyze",
    "resume read publish fetch unavailable timeout missing_version wrong_job wrong_revision denied_stale other_actor",
    "complete page2_timeout resume_timeout page2_missing exact short ambiguous isolated retry_passed retry_failed",
)
KEYS = tuple(f"S{number}-{name}" for number, group in enumerate(GROUPS, 1) for name in group.split())
EXPERIMENT = {"S7-complete", "S3-page1", "S7-page2_timeout", "S7-resume_timeout"}


def admit(raw: bytes) -> dict:
    """Validate the exact scripts and an independent interpretation of their sources."""
    check(sha256(raw).hexdigest() == PUBLIC_SHA, "unadmitted input")
    bundle = json.loads(raw)
    same(bundle["budget"], dict(actions=3, reads=3, seconds=120, http_limit=24), "limits")
    check(set(KEYS) == bundle["scenarios"].keys() and len(KEYS) == 45, "trial inventory")
    sources = bundle["sources"]
    for key, trial in bundle["scenarios"].items():
        source = sources[trial["source"]]
        paths = business_paths(source)
        replies = source["responses"]
        check(all(p in replies for p in paths) and replies["/api/users"]["status"] == 200, "unreachable GET")
        check(trial["http_limit"] == {"S7-exact": 19, "S7-short": 18}.get(key, 24), "budget control")
        check(trial["events"][0] == "admit" and len(trial["events"]) > 1, "empty sequence")
        for event in trial["events"]:
            kind, _, name = event.partition(":")
            if kind == "switch":
                check(snapshot(source) != snapshot(sources[name]), "indistinguishable versions")
            if kind == "identity":
                check(name.split(":")[0] in bundle["identity"], "missing identity response")
    paths = business_paths(sources["complete"])
    replies = sources["complete"]["responses"]
    a, prefix, tail = [replies[p]["body"]["content"] for p in paths[-3:]]
    check(not a and len(prefix) == 20 and len(tail) == 1 and tail[0]["id"] == 910
          and all(row["itemId"] == 79 for row in prefix + tail)
          and not any("assertion" in r["message"] for r in prefix)
          and json.loads(tail[0]["message"])["assertion"]["actual"] == "QUEUED", "second child assertion")
    for name, status in (("page2_missing", 404), ("page2_timeout", None), ("denied_stale", 403)):
        response = sources[name]["responses"]
        same(response[paths[-2]], replies[paths[-2]], "unmatched prefix")
        same(response[paths[-1]]["status"], status, "missing control")
    same(sources["denied_stale"]["responses"][paths[-1]]["body"], replies[paths[-1]]["body"], "stale body")
    for name, expected in (("distinct", 8009), ("shared", 7441)):
        check(sources[name]["responses"][paths[-2]]["body"]["content"][8]["id"] == expected, "ownership pair")
    for name, expected in (("retry_passed", "PASSED"), ("retry_failed", "FAILED")):
        source = sources[name]
        original, listing, _, final, logs = [source["responses"][p]["body"] for p in business_paths(source)[1:]]
        check("launchId" not in original and original["id"] == 101 and final["id"] == 102
              and final["status"] == expected and final["retries"][0]["uuid"] == original["uuid"]
              and listing["content"][1]["testCaseId"] != original["testCaseId"] and logs["content"] == [],
              "retry and decoy")
    return bundle


def cold_rebuild(directory: Path) -> dict:
    """Two empty roots, no checkout imports, site packages, secrets or candidate."""
    inputs = Path(__file__).resolve().parents[1] / "datasets/dev"
    payloads = []
    for _ in range(2):
        with TemporaryDirectory(dir=directory) as root:
            for file in ("m22/inputs.py", "m21/inputs.py", "m21/fix01.py", "m20/inputs.py", "shared/make_attempts.py"):
                target = Path(root) / "public" / file
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(inputs / file, target)
            payloads.append(subprocess.check_output([sys.executable, "-BS", "-m", "public.m22.inputs"],
                                                    cwd=root, env={"PYTHONUTF8": "1"}))
    check(payloads[0] == payloads[1], "cold build mismatch")
    return admit(payloads[0])
