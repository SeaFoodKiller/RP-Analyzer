"""Run the additional FIX-01 inventory on installed wheels and disposable PostgreSQL."""

from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
import sys
import traceback
from types import SimpleNamespace
from unittest.mock import patch

from langgraph.checkpoint.postgres import PostgresSaver

from ..evals.m22.audit import server_journal, watch_publications
from ..evals.m22.fix01_admission import CLOCKS, DIRECT, FIX_SHA, RESTARTS, WORKERS, admit_rebuild
from ..evals.m22.fix01_audit import reconcile_worker
from ..evals.m22.fix01_grades import check_reservation
from ..evals.m22.grades import check, digest, same
from ..evals.m22.scenarios import Trial
from ..evals.m22_process import connect, finish, halt, resume
from .m22_fix01_direct import check_fresh, read_fresh, time_reservation


def change_checkpoint(trial: Trial, job: dict, mutation: dict | None, mid: bool) -> dict:
    """Keep old claim decisions while rewriting one native channel with a valid store digest."""
    saver = PostgresSaver(trial.db)
    config = dict(configurable=dict(thread_id=job["thread_id"], checkpoint_id=job["checkpoint_id"],
                                    checkpoint_ns=""))
    old = saver.get_tuple(config)
    binding = {k: old.metadata[k] for k in ("job", "revision", "generation", "version", "snapshot", "policy")}
    prefix = [binding, old.metadata["step"]]
    same(digest([*prefix, old.checkpoint]), job["checkpoint_hash"], "initial checkpoint integrity")
    state = old.checkpoint["channel_values"]
    check(("report" in state) != mid, "wrong barrier")
    if not mid:
        same(state["report"]["facts"], ["attempt_failed", "status_mismatch"], "initial findings")
        check(state["report"]["stopReason"] == "complete" and len(state["decisions"]) == 2, "initial report")
    if not mutation:
        return dict(hash=job["checkpoint_hash"])
    channel = "steps" if mutation["ref"] == "items" else "evidence"
    if channel == "steps":
        state["steps"][0]["refs"].reverse()
    else:
        row, = [e for e in state[channel] if e["id"] == mutation["ref"]]
        check(row[mutation["field"]] != mutation["value"], "no-op change")
        row[mutation["field"]] = mutation["value"]
    versions = old.checkpoint["channel_versions"]
    versions[channel] = saver.get_next_version(versions[channel], None)
    saver.put(config, old.checkpoint, old.metadata, {channel: versions[channel]})
    checksum = digest([*prefix, old.checkpoint])
    changed = trial.db.execute("""
        UPDATE analyzer.jobs SET checkpoint_hash=%s
        WHERE job=%s AND request_key=%s AND revision=1 AND checkpoint_hash=%s
    """, (checksum, job["job"], trial.request_key, job["checkpoint_hash"]))
    check(changed.rowcount == 1 and checksum != job["checkpoint_hash"], "checkpoint injection")
    reread = saver.get_tuple(config)
    same(digest([*prefix, reread.checkpoint]), checksum, "native reload integrity")
    return dict(hash=checksum, mutation=mutation, channel=channel)


def stop_at_reservation(trial: Trial, key: str) -> dict:
    """Expire the database deadline or transfer ownership before allowing the sender to continue."""
    first = trial.start(pause="reserved", match="/launch/")
    event = trial.paused(first)
    prior = trial.observe()
    check(event["seq"] == 2 and prior["job"]["used"] == 2, "launch not reserved")
    if key == "db_expired":
        changed = trial.db.execute("""
            UPDATE analyzer.jobs SET deadline=clock_timestamp()
            WHERE job=%s AND request_key=%s AND revision=1 AND execution=%s
        """, (event["job"], trial.request_key, first.execution))
        check(changed.rowcount == 1, "expire only this trial")
    else:
        second = trial.start(pause="claimed", takeover=event["generation"])
        successor = trial.paused(second)
        check(successor["generation"] == 2, "transfer failed")
    resume(first)
    trial.replies.append(finish(first))
    if key == "takeover":
        trial.kill(second)
    return prior


def supervise(trial: Trial, key: str, bundle: dict, baseline: Path) -> dict:
    prior = injection = None
    if key in RESTARTS:
        plan = bundle["restarts"][key]
        mid = plan["barrier"] == "items_checkpoint"
        first = trial.start(pause="checkpoint" if mid else "before_commit", match="items" if mid else "")
        event = trial.paused(first)
        trial.kill(first)
        prior = trial.observe()
        change = bundle["mutations"].get(plan["mutation"])
        injection = change_checkpoint(trial, prior["job"], change, mid)
        trial.replies.append(finish(trial.start(takeover=event["generation"])))
    elif key.startswith(("replay_", "legacy_")):
        old = key.startswith("legacy_")
        committed = key == "legacy_committed"
        # Only the first launch uses the old interpreter. The harness always stays on this checkout.
        interpreter = str(baseline) if old else sys.executable
        with patch("test.rp_analyzer_quality.evals.m22_process.sys", SimpleNamespace(executable=interpreter)):
            first = trial.start(pause="committed" if committed else "saved", match="" if committed else "/item/51")
        event = trial.paused(first)
        trial.kill(first)
        prior = trial.observe()
        options = dict(operation="view") if committed else dict(takeover=event["generation"])
        trial.replies.append(finish(trial.start(**options)))
    elif key in ("db_expired", "takeover"):
        prior = stop_at_reservation(trial, key)
    else:
        trial.replies.append(finish(trial.start()))
    return dict(sql=trial.observe(), before=prior, injection=injection, replies=trial.replies,
                barriers=trial.breaks, pids={p.execution: p.pid for p in trial.children},
                exits=[p.returncode for p in trial.children], journal=server_journal(trial.folder))


def run_worker(folder: Path, key: str, bundle: dict, baseline: Path) -> dict:
    if key in RESTARTS:
        name = bundle["restarts"][key]["source"]
    elif key.startswith("legacy_"):
        name = bundle["legacy"][key.removeprefix("legacy_")]["source"]
    elif key in ("db_expired", "takeover"):
        name = "complete"
    else:
        name = key.removeprefix("replay_")
    case = bundle["sources"][name]
    with connect() as db, watch_publications(db) as probe:
        trial = Trial(db, probe, folder, case, 24, "local")
        try:
            observed = supervise(trial, key, bundle, baseline)
            (folder / "observations.json").write_text(json.dumps(observed, default=str))
            return reconcile_worker(key, case, observed)
        finally:
            for child in trial.children:
                if child.poll() is None:
                    halt(child)


def run_direct(folder: Path, key: str, bundle: dict) -> dict:
    (folder / "started").touch()
    if key in CLOCKS:
        observed = time_reservation(key, bundle)
        (folder / "observations.json").write_text(json.dumps(observed))
        check_reservation(key, observed)
        return dict(reason=observed["reason"], sends=len(observed["transport"]))
    case = bundle["sources"][key]
    observed = read_fresh(case)
    (folder / "observations.json").write_text(json.dumps(observed))
    check_fresh(key, case, observed)
    return dict(stop=observed["result"]["report"]["stopReason"], sends=len(observed["sends"]))


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--baseline-python", type=Path, required=True)
    args = parser.parse_args()
    base, directory = args.baseline_python.absolute(), args.directory.absolute()
    directory.mkdir(mode=0o700, parents=True)
    trials = [("direct", key) for key in DIRECT] + [("worker", key) for key in WORKERS]
    output = {f"{lane}/{key}": dict(status="BLOCKED") for lane, key in trials}
    index = directory / "results.json"
    index.write_text(json.dumps(output))
    print(f"planned={len(trials)} manifest={FIX_SHA}", flush=True)
    bundle = admit_rebuild(directory)
    for lane, key in trials:
        label = f"{lane}/{key}"
        folder = directory / label
        folder.mkdir(mode=0o700, parents=True)
        try:
            if lane == "direct":
                result = run_direct(folder, key, bundle)
            else:
                result = run_worker(folder, key, bundle, base)
            output[label] = dict(status="PASS", **result)
        except Exception as error:
            (folder / "error.txt").write_text(traceback.format_exc())
            status = "FAIL" if (folder / "started").exists() else "BLOCKED"
            output[label] = dict(status=status, error=type(error).__name__)
        print(label, output[label]["status"], flush=True)
        index.write_text(json.dumps(output, indent=2))
    counts = Counter(row["status"] for row in output.values())
    completed = sum((directory / key / "observations.json").exists() for key in output)
    print(dict(planned=len(trials), started=len(trials)-counts["BLOCKED"], completed=completed,
               passed=counts["PASS"], failed=counts["FAIL"], blocked=counts["BLOCKED"]))
    return int(counts["PASS"] != len(trials))


if __name__ == "__main__":
    raise SystemExit(main())
