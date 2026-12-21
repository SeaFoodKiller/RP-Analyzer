"""Offline proposals only. The LAB service has no model transport or credential."""
from collections.abc import Callable
import json

from rp_analyzer_agent.understanding.contract import approve_payload, digest
from rp_analyzer_agent.understanding.provider import observations
from rp_analyzer_agent.understanding.verify import supports
from .trace import annotate, span


def fixed_response(_payload):
    """A deliberately malformed return exercises deterministic fallback."""
    return dict(candidates=[dict(finishReason="MAX_TOKENS")])


def propose(visible, engine, response: Callable = fixed_response):
    """Admit only new, cited observations within an existing authorized object scope."""
    clauses = {r.id: (r.meaning,r.evidence) for selected in engine.selections.values() for r in selected.rules}
    with span("propose", model_mode="fixture", calls=0, template_digest=digest(clauses)):
        try:
            approve_payload(visible)
            if not clauses:
                raise ValueError("No rules")
            envelope = response(dict(visible=visible.model_dump(), selected=clauses))
            status, _, candidates = observations(envelope,visible)
            if status != "OK":
                raise ValueError("No usable proposal")
        except (ValueError,TypeError,AttributeError,KeyError,IndexError,TimeoutError,RecursionError,json.JSONDecodeError):
            annotate(decision="REJECT", reason="NO_DECISION")
            return False
        admitted = False
        for claim in candidates:
            keys = ("subject","role","phase")
            known = [r for r in engine.facts if all(r[k]==claim[k] for k in keys)]
            if known or claim["role"] != "observed" or supports(claim,visible):
                engine.decide(claim["subject"],claim["role"],"AMBIGUOUS_SCOPE",None,claim["evidence"])
                continue
            if (claim["subject"] in ("IF","FO") and engine.context.operation == "ccd"
                    and any(r["subject"]==claim["subject"] and
                            r["phase"].split()[:2]==claim["phase"].split()[:2] and
                            r["value"]==claim["value"] and r["role"]=="actual" for r in engine.facts)):
                admitted |= engine.admit("CCD_STATUS",claim | dict(rule="CCD-01"))
        annotate(decision="KEEP" if admitted else "REJECT",count=len(candidates))
        return admitted
