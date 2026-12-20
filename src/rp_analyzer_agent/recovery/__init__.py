"""A single-process worker. Only the current caller supplies access and a pinned simulation."""

from collections.abc import Callable
from functools import partial
import re
from uuid import uuid4

import psycopg

from rp_analyzer_agent.adapters.reportportal import RPSource
from rp_analyzer_agent.adapters.reportportal.access import Reader, Target, Transport, Unreadable
from rp_analyzer_agent.adapters.reportportal.durable import DurableReader
from rp_analyzer_agent.investigation import build_graph, initial_state, revalidate_report

from .database import Stop, connect, ensure, validate
from .ledger import Ledger
from .progress import Progress


def investigate(ledger: Ledger, row: dict, transport: Transport) -> dict:
    spec = ledger.spec
    source = RPSource(spec["target"], transport=transport, http_limit=spec["http_limit"],
                      seconds=min(30, spec["seconds"]), investigation_id="{}-{}".format(*ledger.ids),
                      reader_factory=partial(DurableReader, ledger=ledger))
    with connect() as native:
        saver = Progress(native, ledger)
        prior = None
        if row["generation"]:
            source.recheck_resume_access()
            ledger.event("authorized", remaining=ledger.left()[0])
            prior = saver.resume(row, source)
        if prior and "report" in prior["channel_values"]:
            # The graph finished but its previous publication permission expired with the worker.
            source.recheck_publication_access()
        else:
            graph = build_graph(source.request, evidence_source=source, limits=source.limits,
                                checkpointer=saver, before_read=ledger.action)
            graph.invoke(None if prior else initial_state(source.request, source.limits),
                         config=saver.config, durability="sync")
        ensure(not source.access_failure, source.access_failure)
        with ledger.owned() as latest:
            pending = saver.read(latest)
        ensure(pending)
        result = revalidate_report(pending.checkpoint["channel_values"], source=source)
        ledger.event("verified", outcome=result["report"]["stopReason"])
        return ledger.publish(result)


def worker(*, key: str, target: dict, actor: str, transport: Transport, snapshot: str,
           execution: str | None = None, operation: str = "submit", revision: int = 1,
           takeover: int | None = None, limit: int = 24, seconds: float = 120,
           emit: Callable[[dict], None] = lambda event: None) -> dict:
    """Trusted caller pins the actor and the immutable business-response digest, never old grants."""
    execution = execution or uuid4().hex
    ledger = None
    try:
        ensure(actor == Target(**target).reader, "denied")
        ensure(operation in ("submit", "view", "revise") and isinstance(key, str) and 0 < len(key) <= 200
               and (operation != "revise" or revision > 1)
               and type(revision) is int and 1 <= revision <= 2**31 - 1
               and (takeover is None or type(takeover) is int and takeover >= 0)
               and type(limit) is int and 1 <= limit <= 256 and type(seconds) in (int, float)
               and 0 < seconds <= 3600 and re.fullmatch("[0-9a-f]{64}", snapshot))
        spec = dict(target=target, instance="simulated-rp", policy="rp-reader-1",
                    actions=3, reads=3, http_limit=limit, seconds=seconds)
        with connect() as db:
            validate(db)
            ledger = Ledger(db, execution, emit)
            row = ledger.admit(key, spec, snapshot, revision, operation)
            if row["state"] != "committed":
                row = ledger.claim(takeover)
            if row["state"] == "committed":
                def authorize():
                    try:
                        Reader(Target(**target), transport, 1, 10).check_membership()
                        return "ok"
                    except Unreadable as error:
                        return error.reason
                reply = ledger.view(authorize)
            else:
                reply = investigate(ledger, row, transport)
            return ledger.context | reply
    except Stop as error:
        status = str(error)
    except Unreadable as error:
        status = error.reason
    except (ValueError, TypeError, KeyError, IndexError):
        status = "incompatible"
    except psycopg.Error:
        status = "storage_unavailable"
    return (ledger.context if ledger else dict(execution=execution)) | dict(status=status)
