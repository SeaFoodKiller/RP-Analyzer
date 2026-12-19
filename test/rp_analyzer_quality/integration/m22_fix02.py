"""One installed application per task, with a separate simulator and a disposable native store."""

from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep, time_ns
from unittest.mock import patch

from langgraph.checkpoint.postgres import PostgresSaver

from ..evals.datasets.dev.m2eval import regression
from ..evals.m22.audit import server_journal, watch_publications
from ..evals.m22.fix03_regrade import assignment, driver_id, grader_id, measured_grade
from ..evals.m22.grades import check, digest, same
from ..evals.m22.scenarios import Trial
from ..evals.m22_process import connect, finish, halt, resume
from .m22_fix01_direct import ClockLedger, DurableReader, Target, Unreadable


def store(path: Path, value: dict) -> None:
    with path.open("x") as out:
        json.dump(value, out, sort_keys=True, default=str)


def test_windows(bundle: dict, destination: Path) -> None:
    """Use the same five scripted delays at the reservation and at the clock return."""
    with destination.open("x") as out:
        for plan in bundle["clocks"]:
            case = bundle["sources"]["complete"]
            params = dict(operation="launch", http_limit=24, db_seconds=2, transfer=False,
                          wait=plan["reserve_ms"] / 1000)

            class Delayed(ClockLedger):
                def left(self):
                    sample = super().left()
                    if len(self.attempts) == 2:
                        self.elapsed += plan["return_ms"] / 1000
                    return sample

            meter = Delayed(params, case)
            reader = DurableReader(Target(**case["target"]), meter.send, 24, 30, lambda: meter.elapsed, ledger=meter)
            reason = "ok"
            try:
                reader.get("launch", "/launch/43", 43)
            except Unreadable as error:
                reason = error.reason
            print(json.dumps(dict(key=plan["key"], reason=reason, transport=meter.transport,
                                  attempts=meter.attempts)), file=out, flush=True)


def change_saved_state(trial: Trial, job: dict, plan: dict, bundle: dict) -> dict:
    """Mutate exactly one reviewed channel. Re-read native bytes with the updated digest."""
    saver = PostgresSaver(trial.db)
    config = dict(configurable=dict(thread_id=job["thread_id"], checkpoint_id=job["checkpoint_id"],
                                    checkpoint_ns=""))
    saved = saver.get_tuple(config)
    pin = {k: saved.metadata[k] for k in ("job", "revision", "generation", "version", "snapshot", "policy")}
    prefix = [pin, saved.metadata["step"]]
    cp = saved.checkpoint
    same(digest([*prefix, cp]), job["checkpoint_hash"], "pre-injection digest")
    values = cp["channel_values"]
    review = plan["checkpoint"].startswith("review")
    if review:
        check("branch:to:choose_check" in values and "report" not in values, "wrong successor")
        same(values["decisions"][0]["claimId"], "attempt_failed", "missing previous decision")
        same(trial.breaks[0]["checkpoint_id"], cp["id"], "pointer moved")
    else:
        check("report" in values, "missing pending result")
    limits = bundle.get("version") == "m22-fix03-v1"
    channel = ("gaps" if limits else "decisions") if review else "evidence"
    if bundle.get("version") == "m22-fix04-v1":
        channel = "reader_state"
    change = plan["change"]
    version = cp["channel_versions"][channel]
    proof = dict(hash=job["checkpoint_hash"], channel=channel, prior_version=version, version=version,
                 node="review_findings" if review else "report", successor="choose_check" if review else "publish",
                 mutation=change)
    if limits:
        stats = bundle["changes"]["stats"]
        before = values["gaps"] if review else next(row[stats["field"]] for row in values["evidence"]
                                                    if row["id"] == stats["ref"])
        proof.update(before=before, after=before if change == "intact" else bundle["changes"][change]["value"])
    if channel == "reader_state":
        owners = values[channel]["log_owners"]
        proof.update(before=owners, after=owners)
    if change == "intact":
        return proof
    if change in ("drop_owner", "stale_digest"):
        mutation = bundle["changes"][change]
        remaining = owners.copy()
        remaining.remove(mutation["remove"])
        values[channel]["log_owners"] = proof["after"] = remaining
    elif change in ("clear_gaps", "stale_budget"):
        values[channel] = bundle["changes"][change]["value"]
    elif change == "wrong":
        values["decisions"][0]["claimId"] = bundle["changes"][change]["value"]
    elif change == "empty":
        values["decisions"] = []
    elif change == "early":
        query, = [row for row in values["evidence"] if row["id"] == "logs:101"]
        query["capturedAt"] = bundle["captured_at"][change]
    elif change == "stats":
        mutation = bundle["changes"][change]
        child, = [row for row in values["evidence"] if row["id"] == mutation["ref"]]
        child[mutation["field"]] = mutation["value"]
    else:
        raise ValueError("Unassigned mutation")
    new = saver.get_next_version(version, None)
    cp["channel_versions"][channel] = new
    saver.put(config, cp, saved.metadata, {channel: new})
    checksum = digest([*prefix, cp])
    if channel == "reader_state" and not mutation["refresh_digest"]:
        check(job["checkpoint_hash"] != checksum, "unchanged checkpoint")
        same(digest([*prefix, saver.get_tuple(config).checkpoint]), checksum, "native reload")
        return proof | dict(version=new)
    changed = trial.db.execute("""
        UPDATE analyzer.jobs SET checkpoint_hash=%s WHERE job=%s AND request_key=%s
        AND revision=1 AND checkpoint_hash=%s AND checkpoint_id=%s
    """, (checksum, job["job"], trial.request_key, job["checkpoint_hash"], cp["id"]))
    check(changed.rowcount == 1 and job["checkpoint_hash"] != checksum, "injection failed")
    reread = saver.get_tuple(config)
    same(digest([*prefix, reread.checkpoint]), checksum, "native reload")
    return proof | dict(hash=checksum, version=new)


def restart(trial: Trial, plan: dict, bundle: dict) -> tuple[dict, dict | None]:
    barrier = plan["checkpoint"]
    pause, match = {"review_items": ("checkpoint", "review1"), "review_a": ("checkpoint", "review2"),
                    "review_b": ("checkpoint", "review3"),
                    "b1": ("saved", "item=79&page.page=1"), "publish": ("before_commit", "")}[barrier]
    first = trial.start(pause=pause, match=match, probe="review" if pause == "checkpoint" else "time")
    event = trial.paused(first)
    trial.kill(first)
    prior = trial.observe()
    untouched = barrier == "b1" or (barrier == "publish" and bundle.get("version") == "m22-fix04-v1")
    change = None if untouched else change_saved_state(trial, prior["job"], plan, bundle)
    trial.replies.append(finish(trial.start(takeover=event["generation"], probe="time")))
    return prior, change


def dispatch(trial: Trial, kind: str) -> tuple[dict, dict]:
    """Control the launch after its sampled transaction commits. Observe delivery independently."""
    timing, prior = {}, {}
    started = []

    def wait_for_return(event):
        if event["event"] == "reserved" and event["operation"] == "launch":
            prior.update(trial.observe())
            if kind != "takeover":
                duration = 5.0 if kind == "short" else 0.7
                row = trial.db.execute("""
                    UPDATE analyzer.jobs SET deadline=clock_timestamp()+%s*interval '1 second'
                    WHERE job=%s AND request_key=%s AND revision=1 AND execution=%s
                """, (duration, event["job"], trial.request_key, event["execution"]))
                same(row.rowcount, 1, "deadline injection")
        if event["event"] != "sampled":
            return
        started.append(monotonic())
        timing.update(sample_left=event["sample_left"], sampled_ns=event["sampled_ns"],
                      request_cap=event["request_cap"], reader_left=event["reader_left"])
        if kind == "takeover":
            return
        # Wait for a database-clock predicate after the release, not a blind sleep before reservation.
        threshold = event["sample_left"] - .25 if kind == "short" else -.02
        while True:
            left = trial.db.execute("""
                SELECT extract(epoch FROM deadline-clock_timestamp()) AS seconds
                FROM analyzer.jobs WHERE job=%s AND revision=1
            """, (event["job"],)).fetchone()
            if float(left["seconds"]) <= threshold:
                break
            check(monotonic() - started[0] < 8, "deadline barrier")
            sleep(.005)
        timing["after_sample_s"] = monotonic() - started[0]

    pause = dict(short="sent", takeover="sampled", expired=None)[kind]
    first = trial.start(pause=pause, match="launch" if kind == "short" else "",
                        probe="dispatch", on_event=wait_for_return)
    if kind == "short":
        trial.paused(first)
        trial.kill(first)
    elif kind == "takeover":
        event = trial.paused(first)
        second = trial.start(pause="claimed", takeover=event["generation"])
        trial.paused(second)
        timing["after_sample_s"] = monotonic() - started[0]
        resume(first)
        trial.replies.append(finish(first))
        trial.kill(second)
    else:
        trial.replies.append(finish(first))
    wire = [json.loads(line) for line in (trial.folder / "transport.ndjson").read_text().splitlines()]
    timing.update(timeout=next((r["timeout"] for r in wire if r["seq"] == 2), None), wire=wire)
    return prior, timing


def run_trial(folder: Path, plan: dict, bundle: dict, python: Path, checkout: Path, observer="local") -> dict:
    """Run exactly one assigned public task. A new directory prevents accidental redispatch."""
    folder.mkdir(parents=True, mode=0o700)
    case = bundle["sources"][plan["source"]]
    if plan["checkpoint"] == "none" and bundle.get("version") != "m22-fix04-v1":
        path = Path(__file__).resolve().parents[1] / "evals/experiments/m21/trial.py"
        mode = "off" if observer == "off" else "candidate"
        output = subprocess.run([str(python), "-IB", str(path), mode], cwd=checkout, timeout=45, check=True,
                                input=json.dumps(case), text=True, env={"PATH": "/usr/bin:/bin"}, capture_output=True)
        return json.loads(output.stdout)
    with connect() as db, watch_publications(db) as audit, patch.object(sys, "executable", str(python)):
        trial = Trial(db, audit, folder, case, 24, observer)
        try:
            timing = change = None
            if plan["checkpoint"] == "none":
                before = None
                trial.replies.append(finish(trial.start(probe="time")))
            elif plan["checkpoint"] == "dispatch":
                before, timing = dispatch(trial, plan["change"])
            else:
                before, change = restart(trial, plan, bundle)
            return dict(sql=trial.observe(), before=before, injection=change, timing=timing,
                        replies=trial.replies, barriers=trial.breaks, pids={p.execution: p.pid for p in trial.children},
                        exits=[p.returncode for p in trial.children], journal=server_journal(folder))
        finally:
            for child in trial.children:
                if child.poll() is None:
                    halt(child)


def task(folder: Path, plan: dict, bundle: dict, python: Path, checkout: Path, observer="local",
         *, identity: dict | None = None) -> dict:
    """The Phoenix task has one investigation owner. Replaying a result only reads its receipt."""
    path = folder / "observations.json"
    if not path.exists():
        started = time_ns()
        observed = run_trial(folder, plan, bundle, python, checkout, observer)
        if identity:
            observed["assignment"] = identity
        store(path, observed | dict(start_ns=started, end_ns=time_ns()))
    return json.loads(path.read_bytes())


def pin(path: Path, data: dict) -> None:
    if not path.exists():
        store(path, data)
    same(json.loads(path.read_bytes()), data, "changed assignment, use a new run directory")


def applications(checkout: Path, python: Path) -> dict:
    """Prove the installed wheel and the exact source set before starting even native-only trials."""
    def git(*args):
        return subprocess.check_output(["git", "-C", str(checkout), *args], text=True).strip()

    check(not git("status", "--porcelain"), "dirty application checkout")
    check(python.is_absolute(), "use an absolute installed interpreter")
    script = """
from importlib.metadata import distribution
import json, sys, rp_analyzer_agent
from pathlib import Path
from urllib.parse import urlsplit, unquote
from zipfile import ZipFile
from hashlib import sha256
lib = Path(rp_analyzer_agent.__file__).resolve().parents[1]
assert lib.is_relative_to(Path(sys.prefix))
origin = json.loads(distribution("rp-analyzer-agent").read_text("direct_url.json"))
url = urlsplit(origin['url'])
assert url.scheme == 'file' and url.path.endswith('.whl')
path = Path(unquote(url.path))
with ZipFile(path) as whl:
    paths = {name for name in whl.namelist() if name.endswith('.py')}
    assert paths == {str(p.relative_to('src')) for p in Path('src').rglob('*.py')}
    assert all(whl.read(name) == (lib/name).read_bytes() == (Path('src')/name).read_bytes() for name in paths)
print(sha256(path.read_bytes()).hexdigest())
"""
    wheel = subprocess.check_output([str(python), "-IB", "-c", script], cwd=checkout, text=True).strip()
    return dict(revision=git("rev-parse", "HEAD"), wheel=wheel)


def assignments(arm: str, bundle: dict) -> list[dict]:
    if arm in ("baseline", "candidate"):
        return bundle["pairs"]
    if arm == "native":
        shared = {p["key"] for p in bundle["pairs"]}
        return [p for p in bundle["native"] if p["key"] not in shared]
    if arm == "teaching":
        return [dict(key="H7X4", checkpoint="none", source="H7X4")]
    raise ValueError("unknown arm")


def main() -> int:
    from ..evals.m22.admission import cold_rebuild
    from ..evals.m22.fix02_admission import PIN, admit

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=["baseline", "candidate", "native", "teaching", "clocks"])
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--checkout", type=Path, default=Path.cwd())
    parser.add_argument("--python", type=Path, default=Path(sys.executable))
    parser.add_argument("--teaching", type=Path)
    parser.add_argument("--grade-only", action="store_true", help="No worker launch, fail on missing evidence")
    args = parser.parse_args()
    arm, folder = args.arm, args.folder
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    bundle = admit(args.inventory.read_bytes(), cold_rebuild(folder))
    if arm == "clocks":
        check(not args.grade_only, "use fix02_admission to audit clocks")
        test_windows(bundle, folder / "clocks.jsonl")
        return 0
    driver = driver_id()
    grader = grader_id()
    slots = assignments(arm, bundle)
    if arm == "teaching":
        check(args.teaching is not None, "teaching inventory required")
        bundle["sources"]["H7X4"] = regression.verify(args.teaching)["source"]
    if not args.grade_only:
        app = applications(args.checkout, args.python)
        is_baseline = app["revision"] == "b993983a97413c9b52465d533f34c27d3f26d130"
        check(is_baseline == (arm == "baseline"), "wrong revision")
        info = folder / ("baseline.json" if is_baseline else "candidate.json")
        pin(info, app | dict(driver=driver, inputs=PIN))
    app = json.loads((folder / ("baseline.json" if arm == "baseline" else "candidate.json")).read_bytes())
    same([app["driver"], app["inputs"]], [driver, PIN], "changed execution protocol")
    if arm == "teaching":
        app = app | dict(inputs=regression.INPUTS_SHA256)
    failed = 0
    for plan in slots:
        key = plan["key"]
        slot = folder / arm / key
        if not args.grade_only:
            replay = (slot / "observations.json").exists()
            task(slot, plan, bundle, args.python, args.checkout, identity=assignment(arm, key, app))
            print(arm, key, "replay" if replay else "executed", flush=True)
            continue
        observed = json.loads((slot / "observations.json").read_bytes())
        case = bundle["sources"][plan["source"]]
        grade = measured_grade(arm, key, case, observed, app)
        path = slot / "grade.json"
        if not path.exists():
            store(path, grade)
        previous = json.loads(path.read_bytes())
        same(previous, grade | dict(start_ns=previous["start_ns"], end_ns=previous["end_ns"]), "score changed")
        print(arm, key, grade["status"], *grade["errors"], flush=True)
        failed += not grade["grade"]
    if args.grade_only and arm in ("baseline", "candidate"):
        versions = {label: json.loads((folder / f"{label}.json").read_bytes()) for label in ("baseline", "candidate")}
        check(all(v["driver"] == driver and v["inputs"] == PIN for v in versions.values()), "changed protocol")
        pin(folder / "plan.json", dict(revisions={k: v["revision"] for k, v in versions.items()},
                                      inputs=PIN, grader=grader, driver=driver, repeat=1,
                                      keys=[p["key"] for p in slots]))
    return int(failed > 0 and arm != "baseline")


if __name__ == "__main__":
    raise SystemExit(main())
