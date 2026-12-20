"""Observed ordinary graph reads and controlled reservation timing, separate from the SQL lane."""

from copy import deepcopy

from rp_analyzer_agent.adapters.reportportal import RPSource, run
from rp_analyzer_agent.adapters.reportportal.access import Target, Unreadable
from rp_analyzer_agent.adapters.reportportal.durable import DurableReader
from rp_analyzer_agent.recovery.database import Stop

from ..evals.m22.fix01_grades import MEMBER, business_reads, verify_findings
from ..evals.m22.grades import check, same


class ClockLedger:
    """An explicit barrier advances both clocks right after the assigned reservation."""

    def __init__(self, timing: dict, case: dict):
        self.plan = timing
        self.case = case
        self.elapsed = 0
        self.stale = False
        self.attempts = []
        self.transport = []

    def left(self):
        if self.stale:
            raise Stop("stale")
        return self.plan["http_limit"] - len(self.attempts), self.plan["db_seconds"] - self.elapsed

    def cached(self, path):
        return None

    def reserve(self, operation, path, target, page):
        self.attempts.append(dict(path=path, outcome="unknown", sent=False))
        if operation == self.plan["operation"]:
            self.elapsed += self.plan["wait"]
            self.stale = self.plan["transfer"]

    def send(self, path, timeout):
        self.transport.append(dict(path=path, timeout=timeout, elapsed=self.elapsed))
        return deepcopy(self.case["responses"][path])

    def sent(self):
        self.attempts[-1]["sent"] = True

    def save(self, outcome, response=None):
        check(not self.stale and self.attempts[-1]["outcome"] == "unknown", "late or duplicate save")
        check(outcome == "ok" or response is None, "invented response")
        self.attempts[-1]["outcome"] = outcome


def time_reservation(key: str, data: dict) -> dict:
    case, timing = data["sources"]["complete"], data["clocks"][key]
    ledger = ClockLedger(timing, case)
    reader = DurableReader(Target(**case["target"]), ledger.send, timing["http_limit"], timing["reader_seconds"],
                           lambda: ledger.elapsed, ledger=ledger)
    reason = "ok"
    try:
        if key == "final":
            reader.check_membership()
        else:
            reader.get("launch", "/launch/43", 43)
    except (Unreadable, Stop) as error:
        reason = str(error)
    return dict(reason=reason, attempts=ledger.attempts, transport=ledger.transport)


def read_fresh(case: dict) -> dict:
    sends = []

    def deliver(path, timeout):
        sends.append(path)
        return deepcopy(case["responses"][path])

    result = run(RPSource(case["target"], transport=deliver, http_limit=24, seconds=30))
    return dict(result=result["investigation"], sends=sends)


def check_fresh(key: str, case: dict, observed: dict) -> None:
    paths = business_reads(case, key)
    if key == "uuid":
        paths = paths[:2]
    expected = [leg for path in paths for leg in (MEMBER, path)]
    same(observed["sends"], [*expected, MEMBER], "ordinary GET order")
    verify_findings(observed["result"], case, key)
