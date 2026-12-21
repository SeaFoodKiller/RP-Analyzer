"""One service worker owns one revision at a time. API clients never select a generation."""

from collections.abc import Callable
from contextlib import contextmanager
from threading import Event, Thread

import psycopg

from rp_analyzer_agent.adapters.reportportal.access import Unreadable
from rp_analyzer_agent.investigation import build_graph, initial_state, revalidate_report
from rp_analyzer_agent.recovery.database import Stop, ensure
from .config import Project, Settings, load_settings
from .evidence import (
    ProjectGET, ProjectReader, ProjectScope, authorize_view, compare_sources, current_project, locate,
)
from .storage import connect
from .trace import annotate, span
from .worker_ledger import ServiceLedger, ServiceProgress, claim

__all__ = ["run_one", "authorize_view"]


@contextmanager
def renewing(row: dict, seconds: int):
    """A separate connection keeps even a slow GET from delaying lease renewal."""
    done = Event()

    def keep_lease():
        try:
            with connect() as db:
                ledger = ServiceLedger(db, row, lambda event: None)
                while not done.wait(seconds / 3):
                    ledger.renew(seconds)
        except (Stop, psycopg.Error):
            # No grant follows a missed renewal. Every mutation must pass its own fence.
            return

    thread = Thread(target=keep_lease, daemon=True)
    thread.start()
    try:
        yield
    finally:
        done.set()
        thread.join()


def reader(project: Project, ledger: ServiceLedger) -> ProjectReader:
    return ProjectReader(ProjectScope(project.reader_id, project.rp_project), ProjectGET(project),
                         ledger.spec["http_limit"], 30, ledger=ledger)


def investigate(ledger: ServiceLedger, row: dict, settings: Settings) -> None:
    project = current_project(ledger.db, settings, row)
    denied = set()
    if row["state"] == "recovering":
        denied = compare_sources(ledger, reader(project, ledger), "resume")
    with span("resolve_attempt", target=row["failed_item_id"]):
        source = locate(ledger, row, project, reader(project, ledger))
        annotate(decision="ACCEPT")
    saver = ServiceProgress(ledger.db, ledger)
    prior = None
    if row["state"] == "recovering":
        prior = saver.resume_verified(row, source, denied)
        ledger.resume_graph()
    if not prior or "report" not in prior["channel_values"]:
        graph = build_graph(source.request, evidence_source=source, limits=source.limits,
                            checkpointer=saver, before_read=ledger.action)
        with span("read_pages"):
            graph.invoke(None if prior else initial_state(source.request, source.limits),
                         config=saver.config | {"recursion_limit": 3 * source.limits["actions"] + 5}, durability="sync")
            if project.lab_mode:
                pages = [entry for entry in ledger.journal() if entry["operation"] == "logs"]
                annotate(pages=len(pages), count=len(ledger.fragments),
                         coverage="partial" if source.access_failure else "unknown")
    if source.access_failure:
        raise Unreadable(source.access_failure)
    with ledger.owned() as latest:
        pending = saver.read(latest)
    ensure(pending)
    values = pending.checkpoint["channel_values"]
    ledger.event("pending")
    project = current_project(ledger.db, load_settings(), row)
    denied = compare_sources(ledger, reader(project, ledger), "publish")
    source.withdraw(values, denied)
    ledger.purpose = "final"
    source.recheck_publication_access()
    if source.access_failure:
        raise Unreadable(source.access_failure)
    result = revalidate_report(values, source=source)
    if source.text_enabled and result["evidence"]:
        from .log_context import interpret_authorized
        interpret_authorized(ledger, project, row, result, source)
        ledger.event("interpreted")
        # The source and access can change while an extractor is running.
        with span("reauthorize"):
            project = current_project(ledger.db, load_settings(), row)
            denied = compare_sources(ledger, reader(project, ledger), "publish")
            annotate(decision="WITHDRAW" if denied else "KEEP", count=len(denied))
        if denied:
            ledger.lab_audit = None
            source.withdraw(values, denied)
            result = revalidate_report(values, source=source)
            interpret_authorized(ledger, project, row, result, source, only_local=True)
        ledger.purpose = "final"
        reader(project, ledger).check_membership()
    with span("publish"):
        receipt = ledger.publish(result)
        annotate(report_version=receipt["report_id"], state="published",
                 count=len(result.get("business", {}).get("facts", [])))
    if getattr(ledger, "lab_audit", None):
        from .lab_analysis import audit
        try:
            audit(*ledger.lab_audit)
        except (OSError,ValueError,TypeError):
            # A missing receipt fails the offline trial. A committed result remains committed.
            pass


def run_one(settings: Settings, emit: Callable[[dict], None]) -> bool:
    """Return false when idle. Lost connections leave the durable lease for recovery."""
    with connect() as db:
        row = claim(db, settings.lease_seconds)
        if not row:
            return False
        if row.get("retired"):
            return True
        ledger = ServiceLedger(db, row, emit)
        with renewing(row, settings.lease_seconds), span(
            "investigation.execute", investigation=row["job"], revision=row["revision"],
            execution=row["execution"], previous_execution=row.get("previous_execution"),
            mode=row["spec"].get("lab_mode"), model_mode="fixture" if row["spec"].get("fixture_mode") else "off" if row["spec"].get("lab_mode") else None,
            snapshot=row["snapshot"], state=row["state"],
        ):
            with span("resume" if row["state"] == "recovering" else "admit",
                      remaining=row["spec"]["http_limit"]-row["used"]):
                ledger.event("claimed")
            try:
                investigate(ledger, row, settings)
                return True
            except Unreadable as error:
                reason = {"denied": "ACCESS_REVOKED", "budget_exhausted": "BUDGET_EXHAUSTED"}.get(
                    error.reason, "UPSTREAM_ERROR")
            except Stop as error:
                if str(error) in ("paused", "stale"):
                    return True
                reason = "ACCESS_REVOKED" if str(error) == "denied" else str(error).upper()
            except (ValueError, TypeError, AttributeError, KeyError, IndexError, OverflowError):
                reason = "INCOMPATIBLE"
            except psycopg.Error:
                raise
            except Exception:
                reason = "INTERNAL_ERROR"
            try:
                annotate(decision="STOP", reason=reason)
                ledger.retire(reason)
            except Stop as error:
                if str(error) != "stale":
                    raise
            return True
