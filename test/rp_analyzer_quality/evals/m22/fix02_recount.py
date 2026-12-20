"""Recount saved trials against read-only SQL. Never starts a worker or writes to PostgreSQL."""

import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timedelta
import json
import os
from pathlib import Path

from .admission import KEYS, cold_rebuild
from .audit import reconcile, server_journal
from .fix01_admission import CLOCKS, DIRECT, RESTARTS, WORKERS, admit_rebuild
from .fix01_audit import reconcile_worker
from .fix01_grades import MEMBER, business_reads, check_reservation, verify_findings
from .fix02_admission import admit
from .fix02_audit import timed_sql
from .fix02_grades import DISPATCH, OFFLINE, PAIRS, RECOVERY, audit_native, grade_version
from .grades import check, digest, same


def read_json(path: Path) -> dict:
    return json.loads(path.read_bytes())


def compare_sql(connection, saved: dict) -> None:
    """Match every retained row, including the checkpoint link. The temporary trigger's
    INSERT history is retained only in the independent supervisor record.
    """
    job = saved["job"]
    identity = (job["job"], job["revision"])
    for table, order in (("jobs", "job"), ("actions", "step"), ("attempts", "seq"),
                         ("views", "execution"), ("reports", "report_id")):
        rows = connection.execute(
            f"SELECT * FROM analyzer.{table} WHERE job=%s AND revision=%s ORDER BY {order}", identity).fetchall()
        same(json.loads(json.dumps(rows, default=str)), [job] if table == "jobs" else saved[table], "SQL " + table)
    checkpoint = connection.execute("""
        SELECT checkpoint->'channel_versions' AS versions, metadata
        FROM analyzer.checkpoints WHERE thread_id=%s AND checkpoint_id=%s
    """, (job["thread_id"], job["checkpoint_id"])).fetchone()
    # Several original negative controls intentionally mutate the pointer's metadata.
    same(checkpoint, saved["checkpoint"], "SQL checkpoint")


def fixed_source(key: str, inventory: dict) -> dict:
    if key in RESTARTS:
        source = inventory["restarts"][key]["source"]
    elif key.startswith("legacy_"):
        source = inventory["legacy"][key.removeprefix("legacy_")]["source"]
    elif key in ("db_expired", "takeover"):
        source = "complete"
    else:
        source = key.removeprefix("replay_")
    return inventory["sources"][source]


def replay_original(key: str, observed: dict, inventory: dict, *, related: str | None = None) -> None:
    plan = inventory["scenarios"][key]
    source = inventory["sources"][related or plan["source"]]
    sql = timed_sql(observed["sql"])
    readers = {v["execution"] for v in sql["views"]}
    replies = observed["replies"]
    viewers = [r for r in replies if r["execution"] in readers]
    reconcile(key, source, plan["http_limit"], sql, observed["journal"], replies, viewers)


def replay_fix(key: str, observed: dict, inventory: dict) -> None:
    sample = observed | dict(sql=timed_sql(observed["sql"]))
    if sample["before"]:
        sample["before"] = timed_sql(sample["before"])
    reconcile_worker(key, fixed_source(key, inventory), sample)


def reject_altered(fix: Path, inventory: dict) -> int:
    """Retain ten FIX-01 mutations. Never modify an original receipt."""
    tests = (
        ("db_expired", lambda o: o["sql"]["attempts"][-1].update(outcome="ok")),
        ("takeover", lambda o: o["sql"]["attempts"][-1].update(outcome="not_sent")),
        ("legacy_committed", lambda o: o["sql"]["views"].clear()),
        ("parent_object", lambda o: o["sql"]["attempts"][5].update(outcome="ok")),
        ("intact", lambda o: o["sql"]["job"].update(used=0)),
        ("intact", lambda o: o["sql"]["reports"][0]["result"]["report"].update(stopReason="denied")),
        ("intact", lambda o: o["journal"].pop()),
        ("intact", lambda o: o["sql"]["history"][0].update(operation="UPDATE")),
        ("intact", lambda o: o["replies"][0]["result"]["claims"][1].update(support=["logs:75"])),
        ("stats_sibling", lambda o: o["sql"]["actions"].pop()),
    )
    for key, edit in tests:
        sample = read_json(fix / "worker" / key / "observations.json")
        replay_fix(key, sample, inventory)
        edit(sample)
        try:
            replay_fix(key, sample, inventory)
        except (ValueError, KeyError, IndexError):
            continue
        raise ValueError("accepted altered receipt " + key)
    return len(tests)


def check_expiry_receipt(fix: Path, inventory: dict) -> None:
    """A real expiry may settle on the boundary. Only its owner can claim it."""
    original = read_json(fix / "worker" / "db_expired" / "observations.json")
    launch = original["sql"]["attempts"][1]
    launch["saved_at"] = original["sql"]["job"]["deadline"]
    replay_fix("db_expired", original, inventory)
    early = datetime.fromisoformat(launch["saved_at"]) - timedelta(microseconds=1)
    for field, value in (("saved_at", early.isoformat()), ("generation", True), ("generation", 1.0)):
        sample = deepcopy(original)
        row = sample["sql"]["attempts"][1] if field == "saved_at" else sample["replies"][0]
        row[field] = value
        try:
            replay_fix("db_expired", sample, inventory)
        except ValueError:
            continue
        raise ValueError("accepted invalid expiry " + field)


def reject_missing_sibling(fix: Path, inventory: dict) -> None:
    """Remove A and both paid slots, renumber final access and balance both saved reports."""
    original = read_json(fix / "worker" / "stats_mid" / "observations.json")
    replay_fix("stats_mid", original, inventory)
    altered = deepcopy(original)
    sql = altered["sql"]
    sql["actions"].pop()
    sql["job"]["used"] -= 2
    for rows in (sql["attempts"], altered["journal"]):
        rows.sort(key=lambda a: a["seq"])
        check("item=75&" in rows[-2]["path"] and rows[-3]["path"] == MEMBER, "sibling control")
        del rows[-3:-1]
        rows[-1]["seq"] -= 2
    for row in (sql["reports"][0], altered["replies"][0]):
        result = row["result"]
        result["steps"].pop(1)
        result["remaining"] = result["steps"][0]["remaining"]
        result["steps"][-1].update(step=2, remaining=result["remaining"])
        result["evidence"] = [r for r in result["evidence"] if r["id"] != "logs:75"]
    try:
        replay_fix("stats_mid", altered, inventory)
    except ValueError as failure:
        check(str(failure) == "unexpected GET or identity overhead", "rejected for unrelated reason")
        return
    raise ValueError("accepted missing eligible sibling")


def check_direct(fix: Path, inventory: dict) -> None:
    for key in DIRECT:
        sample = read_json(fix / "direct" / key / "observations.json")
        if key in CLOCKS:
            check_reservation(key, sample)
            continue
        case = inventory["sources"][key]
        paths = business_reads(case, key)
        expected = [leg for path in (paths[:2] if key == "uuid" else paths) for leg in (MEMBER, path)]
        same(sample["sends"], [*expected, MEMBER], "fresh lookup")
        verify_findings(sample["result"], case, key)


def counts(observed: dict) -> Counter:
    sql, sent = observed["sql"], observed["journal"]
    return Counter(revisions=1, workers=len(observed["pids"]), kills=observed["exits"].count(-9),
                   logical=len(sql["actions"]), identity=sum(e["path"] == MEMBER and bool(e["seq"]) for e in sent),
                   business=sum(e["path"] != MEMBER for e in sent), occupied=len(sql["attempts"]),
                   inserts=len(sql["history"]), withheld=int(not sql["reports"]), views=len(sql["views"]),
                   unknown=sum(a["outcome"] == "unknown" for a in sql["attempts"]))


def recount(connection, lane: str, roots: list[Path], inventory: dict) -> dict:
    """Accept extra storage tests in the same DB, never extra assigned trials in the denominator."""
    keys = {"original": KEYS, "fix01": WORKERS, "baseline": PAIRS,
            "candidate": tuple(dict.fromkeys(PAIRS + RECOVERY + DISPATCH))}.get(lane)
    if lane == "preview":
        keys = sorted(p.name for root in roots for p in root.iterdir() if (p / "observations.json").exists())
    check(keys and len(set(keys)) == len(keys), "empty or duplicate plan")
    totals, rows, identities = Counter(), {}, set()
    if lane == "fix01":
        check_direct(roots[0], inventory)
        print("direct", len(DIRECT), "altered receipts rejected", reject_altered(roots[0], inventory))
        check_expiry_receipt(roots[0], inventory)
        reject_missing_sibling(roots[0], inventory)
        print("coordinated sibling omission rejected")
    jobs = [(key, key, ".") for key in keys]
    if lane == "original":
        jobs += [(key, "S7-complete", "other") for key in ("S1-independent", "S7-isolated", "S5-reanalyze")]
    for key, script, suffix in jobs:
        directories = [root / ("worker" if lane == "fix01" else ".") / key / suffix for root in roots]
        directory, = [p for p in directories if (p / "observations.json").exists()]
        observed = read_json(directory / "observations.json")
        if key not in OFFLINE:
            sql = observed["sql"]
            identity = (sql["job"]["job"], sql["job"]["revision"])
            check(identity not in identities, "duplicate assignment")
            identities.add(identity)
            compare_sql(connection, sql)
            journal = server_journal(directory)
            if "journal" in observed:
                same(journal, observed["journal"], "saved source differs")
            observed["journal"] = journal
            totals.update(counts(observed))
        if lane == "original":
            related = None
            if suffix == "other":
                related = "same_total" if key == "S5-reanalyze" else "peer"
            replay_original(script, observed, inventory, related=related)
        elif lane == "fix01":
            replay_fix(script, observed, inventory)
        else:
            source = next(r["source"] for r in inventory["native"]+inventory["pairs"] if r["key"] == key)
            case = inventory["sources"][source]
            grade = (grade_version if key in PAIRS else audit_native)(key, case, observed)
            stored = read_json(directory / "grade.json")
            same(grade, {k: stored[k] for k in grade}, "grade mismatch " + key)
            if lane != "baseline":
                check(grade["grade"] == 1, "rejected candidate " + key)
        rows[key + ("/other" if suffix == "other" else "")] = digest(observed)
    return dict(lane=lane, assigned=len(keys), counts=dict(totals), checked=rows)


def main() -> int:
    import psycopg
    from psycopg.rows import dict_row

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane", choices=("original", "fix01", "baseline", "candidate", "preview"), required=True)
    parser.add_argument("--directory", type=Path, nargs="+", required=True)
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--index", type=Path, required=True)
    args = parser.parse_args()
    directory = args.index.parent
    data = admit_rebuild(directory) if args.lane == "fix01" else cold_rebuild(directory)
    if args.lane not in ("original", "fix01"):
        data = admit(args.inventory.read_bytes(), data)
    check(os.environ.get("PGHOST") == "127.0.0.1", "isolated loopback database only")
    with psycopg.connect(options="-c default_transaction_read_only=on", row_factory=dict_row, connect_timeout=5) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        same(db.execute("""
            SELECT current_database() AS db, current_user AS actor, current_schemas(false) AS schemas,
                   current_setting('transaction_read_only') AS mode
        """).fetchone(), dict(db="rp_analyzer_recovery", actor="analyzer_recovery", schemas=["analyzer"], mode="on"),
             "wrong database or access mode")
        result = recount(db, args.lane, args.directory, data)
    with args.index.open("x") as stream:
        json.dump(result, stream, sort_keys=True)
    print(args.lane, result["assigned"], result["counts"], digest(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
