"""Observe public investigations. Join the score only on the evaluator side."""

import hashlib
import json
from time import time_ns
from uuid import uuid4

from rp_analyzer_agent.investigation import investigate

from ...ledger import semantic_record
from ...m1 import public_inputs
from ...source import OfflineSource
from .observation import Measurement, deliver, validate_projection


class MeasuredSource(OfflineSource):
    def __init__(self, row: dict):
        super().__init__(row)
        self.reads: list[Measurement] = []

    def read(self, operation: str, item_id: int) -> dict:
        start = time_ns()
        payload = super().read(operation, item_id)
        self.reads.append(Measurement("read", start, time_ns(),
                                      dict(step=len(self.calls), operation=operation)))
        return payload


def check_coverage(step: dict) -> None:
    """An allowed field can still misrepresent a denied or incomplete observation."""
    coverage = step["coverage"]
    if step["outcome"] == "denied":
        if (coverage["total"] is not None or coverage["pages"] != [] or step["refs"] != []
                or type(coverage["returned"]) is not int or coverage["returned"] != 0):
            raise ValueError("Contradictory denial")
    if step["outcome"] == "empty":
        if (coverage["pages"] != [1] or type(coverage["pages"][0]) is not int
                or type(coverage["pageSize"]) is not int or coverage["pageSize"] <= 0
                or coverage["total"] != 0 or coverage["returned"] != 0):
            raise ValueError("Unconfirmed empty page")


def recorded_events(result: dict) -> list[tuple[str, dict]]:
    """Only project decision codes and counts. Omit unknown totals instead of reporting zero."""
    events = []
    for step in result["steps"]:
        if step["action"] == "run":
            check_coverage(step)
            fields = {key: step[key] for key in ("step", "operation", "skill", "reason", "outcome")}
            coverage = step["coverage"]
            if coverage["total"] is not None:
                fields.update(total=coverage["total"], returned=coverage["returned"])
            events.append(("perform_check", dict(fields, origin="record")))
    for decision in result["decisions"]:
        events.append(("verify_claims", dict(
            origin="record", claim=decision["claimId"], disposition=decision["disposition"],
            reason=decision["reason"], checked=len(decision["checked"]),
        )))
    events.append(("publish_report", dict(origin="record", reason=result["report"]["stopReason"],
                                          step=result["steps"][-1]["step"])))
    return events


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def run_trial(row: dict, mode: str) -> dict:
    source = OfflineSource(row) if mode == "off" else MeasuredSource(row)
    investigation_id = source.request["investigationId"]
    start = time_ns()
    result = investigate(source.request, evidence_source=source, limits=source.limits)
    end = time_ns()

    # Only this evaluator receipt can associate the independent grade with a trial.
    from ...graders.m1 import grade

    # grade returns only fixed first_error codes, booleans and nulls.
    score = grade(row, result, physical=source.calls)
    expected_calls = [(s["operation"], s["itemId"]) for s in result["steps"] if s["action"] == "run"]
    references = dict(evidence=[e["id"] for e in result["evidence"]],
                      steps=[s["refs"] for s in result["steps"]],
                      checked=[d["checked"] for d in result["decisions"]])
    receipt = dict(
        trial_id=uuid4().hex, score=score,
        semantic_hash=digest(semantic_record(result)), report_hash=digest(result["report"]),
        references_hash=digest(references), physical_hash=digest(source.calls), reads=len(source.calls),
        reads_match=source.calls == expected_calls,
    )

    # Grade the original record even when the observation must be withheld.
    reads = source.reads if isinstance(source, MeasuredSource) else []
    recording = Measurement("investigate", start, end, dict(investigation_id=investigation_id), reads)
    try:
        recording.events = recorded_events(result)
        validate_projection(recording)
        claims = (fields["claim"] for name, fields in recording.events if name == "verify_claims")
        published = [claim for claim, decision in zip(claims, result["decisions"], strict=True)
                     if decision["published"] is True]
    except (KeyError, TypeError, ValueError, IndexError):
        return receipt | dict(export="failed", error="projection", trace_id=None, spans=0,
                              lost_spans=0 if mode == "off" else 1 + len(reads))
    receipt.update(investigation_id=investigation_id, events=recording.events, published=published)
    return receipt | deliver(mode, recording)


def run_pair(mode: str) -> dict:
    cases = {row["case_id"]: row for row in public_inputs()}
    trials = [run_trial(cases[name], mode) for name in ("C02", "C03")]
    expected = {"off": "off", "local": "ok", "failed": "failed"}[mode]
    success = all(
        t["reads_match"] and t["score"]["first_error"] is None and t["export"] == expected
        and (mode != "failed" or (t.get("error") in ("timeout", "refused")
                                  and t["lost_spans"] == t["spans"] == 3 and t["export_ms"] < 2000))
        for t in trials
    )
    return dict(mode=mode, status="OK" if success else "FAILED", trials=trials)
