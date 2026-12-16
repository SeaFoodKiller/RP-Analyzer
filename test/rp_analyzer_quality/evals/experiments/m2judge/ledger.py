"""One private SQLite file. Reservations survive an interrupted or ambiguous handoff."""

from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
import fcntl
import os
from pathlib import Path
import sqlite3
from uuid import uuid4

from .contract import Blocked, LOCAL, canonical, digest, parse, require
from .study import LIMITS, SECOND, TOTAL, Study, human_release


def now() -> str:
    return datetime.now(UTC).isoformat()


def initialize(path: Path, study: Study) -> None:
    """The executor does this once, separately from any sending or recovery command."""
    require(path.parent.stat().st_mode & 0o077 == 0, "private_directory_required")
    for file in (path.with_suffix(".initialized"), path):
        os.close(os.open(file, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE study(versions TEXT NOT NULL, frozen_at TEXT, human_release TEXT)")
        db.execute("INSERT INTO study(versions) VALUES (?)", (canonical(study.versions),))
        db.execute("""CREATE TABLE attempts(
            study TEXT NOT NULL, split TEXT, case_id TEXT, repeat INTEGER,
            call_id TEXT UNIQUE NOT NULL, reserved_at TEXT NOT NULL, dispatched_at TEXT,
            completed_at TEXT, result TEXT,
            UNIQUE(study, split, case_id, repeat))""")


def key(row: dict) -> tuple:
    return row["study"], row["split"], row["case"], row["repeat"]


@contextmanager
def open_ledger(path: Path, study: Study) -> Iterator["Ledger"]:
    # Hold the local owner lock across reservation, the single send and settlement.
    # An abandoned reservation can only be inspected after its process has exited.
    require(not path.is_symlink() and path.stat().st_mode & 0o077 == 0, "private_ledger_required")
    # On macOS flock on the database file itself conflicts with SQLite byte-range locks.
    with path.with_suffix(".initialized").open("rb") as owner:
        try:
            fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Blocked("busy") from None
        with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA fullfsync=ON")
            require(db.execute("SELECT versions FROM study").fetchall()[0][0] == canonical(study.versions),
                    "study_drift")
            yield Ledger(db, study)


def stop_reason(rows: list[dict]) -> str | None:
    attempts = sorted((r for r in rows if r["status"] != "missing"), key=lambda r: r["sequence"])
    if not attempts:
        return None
    first = attempts[0]
    if not (first["status"] == "valid" and first["identity_verified"] and first["input_tokens"]
            and first["output_tokens"]):
        return "first_sample_failed"
    fatal = ("provider_identity", "model_identity", "redirect", "request_blocked")
    if any(r["reason"] in fatal or r["status"] == "error" for r in attempts):
        return "provider_stopped"
    if all(r["status"] != "valid" for r in attempts[-2:]):
        return "repeated_failure"
    return None


class Ledger:
    def __init__(self, db: sqlite3.Connection, study: Study):
        self.db = db
        self.study = study

    def records(self) -> list[dict]:
        by_key = {}
        for seq, row in enumerate(self.db.execute("SELECT * FROM attempts ORDER BY rowid"), 1):
            data = row["result"]
            status = "unknown" if row["dispatched_at"] else "reserved"
            result = parse(data) if data else dict(status=status, reason="interrupted", sent=None)
            by_key[row["study"], row["split"], row["case_id"], row["repeat"]] = dict(
                sequence=seq, call_id=row["call_id"], reserved_at=row["reserved_at"],
                dispatched_at=row["dispatched_at"], completed_at=row["completed_at"],
            ) | result
        base = dict(status="missing", reason="not_started", sent=False, ratings=None, latency_ms=None,
                    input_tokens=None, output_tokens=None, thinking_tokens=None, total_tokens=None,
                    cost_usd=None, provider=LOCAL.provider, model=LOCAL.model,
                    prompt_sha256=self.study.versions["prompt_sha256"])
        rows = [trial | base | by_key.pop(key(trial), {}) for trial in self.study.plan]
        require(not by_key, "unknown_reservation")
        if not self.db.execute("SELECT human_release FROM study").fetchone()[0]:
            for row in rows:
                if row["study"] == SECOND:
                    require(row["status"] == "missing", "unreleased_record")
                    row["reason"] = "awaiting_human_release"
        return rows

    def summary(self) -> dict:
        rows = self.records()
        frozen, release = self.db.execute("SELECT frozen_at, human_release FROM study").fetchone()
        snapshot = digest(canonical([self.study.versions, frozen, release, rows]).encode())
        summary = dict(after=snapshot, frozen_at=frozen, released_at=parse(release)["released_at"] if release else None)
        for scope, limit in {**LIMITS, "total": TOTAL}.items():
            used = [r for r in rows if r["status"] != "missing"
                    and scope in ("total", "second_confirm" if r["study"] == SECOND else r["split"])]
            summary[scope] = dict(
                planned=limit, reserved=len(used), confirmed=sum(r["sent"] is True for r in used),
                unknown=sum(r["sent"] is None for r in used), unsent=sum(r["sent"] is False for r in used),
                valid=sum(r["status"] == "valid" for r in used), remaining=limit - len(used),
            )
        summary["stop"] = stop_reason(rows)
        return summary

    def _reconcile(self, after: str) -> dict:
        summary = self.summary()
        require(summary["after"] == after, "stale_summary")
        require(not summary["stop"], summary["stop"])
        return summary

    def freeze(self, after: str) -> None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            state = self._reconcile(after)
            require(state["dev"]["remaining"] == 0 and not state["frozen_at"], "freeze_order")
            self.db.execute("UPDATE study SET frozen_at=?", (now(),))

    def release(self, after: str, admission: Path, expected_sha256: str) -> None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            state = self._reconcile(after)
            require(state["frozen_at"] and state["confirm"]["remaining"] == 0 and not state["released_at"],
                    "release_order")
            proof = human_release(self.study, admission, expected_sha256)
            self.db.execute("UPDATE study SET human_release=?", (canonical(proof | dict(released_at=now())),))

    def reserve(self, trial: tuple, after: str) -> str:
        study, split, case, repeat = trial
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            state = self._reconcile(after)
            require(state["total"]["remaining"] > 0, "total_limit")
            scope = "second_confirm" if study == SECOND else split
            require(scope in LIMITS and state[scope]["remaining"] > 0, "split_limit")
            require(type(repeat) is int and trial in map(key, self.study.plan), "unplanned_trial")
            require((split == "confirm") == bool(state["frozen_at"]), "freeze_required")
            if study == SECOND:
                require(state["released_at"], "human_release_required")
            if repeat == 2:
                require(self.db.execute("SELECT 1 FROM attempts WHERE study=? AND case_id=? AND repeat=1",
                                        (study, case)).fetchone(), "repeat_order")
            call_id = uuid4().hex
            try:
                self.db.execute("""INSERT INTO attempts(study,split,case_id,repeat,call_id,reserved_at)
                                   VALUES(?,?,?,?,?,?)""", (*trial, call_id, now()))
            except sqlite3.IntegrityError:
                raise Blocked("duplicate_trial") from None
        return call_id

    def mark_dispatch(self, call_id: str) -> None:
        with self.db:
            changed = self.db.execute("""UPDATE attempts SET dispatched_at=?
                WHERE call_id=? AND dispatched_at IS NULL AND result IS NULL""", (now(), call_id))
            require(changed.rowcount == 1, "dispatch_refused")

    def finish(self, call_id: str, receipt: dict) -> None:
        with self.db:
            changed = self.db.execute("""UPDATE attempts SET completed_at=?, result=?
                WHERE call_id=? AND result IS NULL""", (now(), canonical(receipt), call_id))
            require(changed.rowcount == 1, "already_settled")
