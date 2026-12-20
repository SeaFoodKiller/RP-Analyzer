"""External observation of the installed worker. Both versions use these exact hooks."""

from contextlib import contextmanager
from functools import wraps
import json
import os
from pathlib import Path
import sys
from time import time_ns

import rp_analyzer_agent
from rp_analyzer_agent import investigation, observation
from rp_analyzer_agent.adapters.reportportal import access, logs
from rp_analyzer_agent.adapters.reportportal.durable import DurableReader
from rp_analyzer_agent.recovery import database
from rp_analyzer_agent.recovery.__main__ import main
from rp_analyzer_agent.recovery.ledger import Ledger
from rp_analyzer_agent.recovery.progress import Progress


def record(name: str, start: int, fields: dict) -> None:
    """Keep completed timings even on SIGKILL. A trace producer further restricts field values."""
    end = time_ns()
    keys = ("operation", "page", "returned", "total", "outcome", "reason", "actions", "reads",
            "http_left", "step", "generation", "version", "remaining", "hit", "target", "action", "claim", "disposition",
            "published", "pages", "transport", "checkpoint_id")
    safe = {k: fields[k] for k in keys if k in fields and type(fields[k]) in (int, str, bool)}
    if "refs" in fields:
        safe["refs"] = list(fields["refs"])
    with open(f"{os.getpid()}.timing", "a", encoding="utf-8") as stream:
        stream.write(json.dumps(dict(name=name, start_ns=start, end_ns=end, fields=safe)) + "\n")


def time_operations() -> None:
    """Observe existing graph spans at return, without automatic argument or exception capture."""
    original = investigation.span

    @contextmanager
    def measured(name: str, **fields):
        start = time_ns()
        with original(name, **fields) as detail:
            try:
                yield detail
            finally:
                record(name, start, detail)

    decide = investigation.record_decision

    def decision(row):
        start = time_ns()
        decide(row)
        record("decision", start, dict(claim=row["claimId"], disposition=row["disposition"], reason=row["reason"],
                                       published=row["published"], refs=row["checked"]))

    investigation.record_decision = decision

    observation.record_decision = decision
    for module in (observation, investigation, access, logs, investigation.verification):
        module.span = measured

    def observe(owner, name):
        method = getattr(owner, name)

        @wraps(method)
        def clock(self, *args, **kwargs):
            start = time_ns()
            result = method(self, *args, **kwargs)
            fields = {}
            if isinstance(self, Progress):
                fields.update(generation=self.ledger.generation, version=database.VERSION)
                if name == "resume":
                    fields["hit"] = bool(result)
                    if result:
                        fields["checkpoint_id"] = result["id"]
                else:
                    fields["checkpoint_id"] = args[1]["id"]
            if name == "publish":
                fields["outcome"] = result["status"]
            record(name, start, fields)
            return result

        setattr(owner, name, clock)

    for owner, names in ((Ledger, ("admit", "claim", "publish")), (Progress, ("put", "resume"))):
        for name in names:
            observe(owner, name)


def after_review() -> None:
    """Block after the native save and pointer commit, before executing choose_check."""
    put = Progress.put

    def save(self, config, checkpoint, metadata, new_versions):
        result = put(self, config, checkpoint, metadata, new_versions)
        state = checkpoint["channel_values"]
        steps = state.get("steps", [])
        if (self.ledger.generation == 1 and "branch:to:choose_check" in state
                and state.get("decisions") and len(steps) in (1, 2, 3)):
            self.ledger.event("checkpoint", operation=f"review{len(steps)}", target=steps[-1]["itemId"],
                              node="review_findings", successor="choose_check", version=database.VERSION,
                              checkpoint_id=checkpoint["id"], remaining=self.ledger.left()[0])
        return result

    Progress.put = save


def after_sample() -> None:
    """Intercept the real SQL result, then wait outside its transaction before returning it."""
    original = Ledger.owned
    execute = database.psycopg.Connection.execute

    class ClockResult:
        def __init__(self, cursor):
            self.cursor = cursor

        def fetchone(self):
            row = self.cursor.fetchone()
            sample.append((row["seconds"], time_ns()))
            return row

    sample = []
    budget = DurableReader.check_budget
    limit = {}

    def check_budget(self, needed, operation, page):
        cap = budget(self, needed, operation, page)
        if operation == "launch":
            limit.update(request_cap=cap, reader=self)
        return cap

    DurableReader.check_budget = check_budget

    def query(connection, sql, *args, **kwargs):
        cursor = execute(connection, sql, *args, **kwargs)
        return ClockResult(cursor) if str(sql).strip().startswith("SELECT extract(epoch FROM") else cursor

    @contextmanager
    def ownership(self, **kwargs):
        sample.clear()
        with original(self, **kwargs) as row:
            yield row
        if sample and self.attempt.get("operation") == "launch":
            seconds, at = sample.pop()
            reader = limit["reader"]
            self.event("sampled", seq=self.attempt["seq"], sample_left=float(seconds), sampled_ns=at,
                       request_cap=limit["request_cap"], reader_left=reader.deadline-reader.clock())

    database.psycopg.Connection.execute = query
    Ledger.owned = ownership


if __name__ == "__main__":
    if not Path(rp_analyzer_agent.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()):
        raise RuntimeError("Install the selected wheel first")
    mode, capture = sys.argv[1:]
    if capture == "local" and mode != "dispatch":
        time_operations()
    if mode == "review":
        after_review()
    if mode == "dispatch":
        after_sample()
    sys.argv[1:] = ["run"]
    main()
