"""One optional suggestion beside an already published, unchanged report."""

from collections.abc import Callable
from copy import deepcopy
import time

RESERVE_SECONDS = 1.0


def resolves(view: dict, pointer: str | None) -> bool:
    """A deliberate abstention or a unique location. Relevance belongs to the grader."""
    return pointer is None or (
        type(pointer) is str and sum(row["log_ref"] == pointer for row in view["logs"]) == 1
    )


def navigate(
    view: dict, baseline: str | None, result: dict, deadline: float,
    permitted: Callable[[], bool], propose: Callable[[dict, float], dict] | None = None,
    *, clock: Callable[[], float] = time.monotonic,
) -> dict:
    """The adapter returns a sanitized receipt. Pass it only the common view and deadline."""
    receipt = dict(baseline=baseline, proposal=None, proposal_actions=0,
                   pointer=None, origin="withheld", reason="OK", reference="unchecked")
    if not resolves(view, baseline):
        return receipt | dict(reason="invalid_baseline", reference="failed")
    if clock() >= deadline:
        return receipt | dict(reason="deadline")
    pointer, origin = baseline, "A"
    if propose is None:
        receipt["reference"] = "passed"
    else:
        origin = "fallback"
        send_deadline = deadline - RESERVE_SECONDS
        if result["remaining"]["actions"] < 1:
            receipt["reason"] = "actions"
        elif not permitted():
            return receipt | dict(reason="revoked")
        elif clock() >= send_deadline:
            receipt["reason"] = "reserve"
        else:
            receipt["proposal_actions"] = 1
            try:
                proposal = propose(deepcopy(view), send_deadline)
            except TimeoutError:
                proposal = {"status": "TIMEOUT"}
            except OSError:
                proposal = {"status": "TRANSPORT"}
            receipt["proposal"] = proposal
            if clock() >= send_deadline:
                receipt["reason"] = "TIMEOUT"
            elif proposal["status"] != "OK":
                receipt["reason"] = proposal["status"]
            elif "log_ref" not in proposal or not resolves(view, proposal["log_ref"]):
                receipt.update(reason="unknown_handle", reference="failed")
            else:
                pointer, origin = proposal["log_ref"], "model"
                receipt["reference"] = "passed"

    # A successful response, a fallback and A itself all cross this last boundary.
    if not permitted():
        return receipt | dict(reason="revoked")
    if clock() >= deadline:
        return receipt | dict(reason="deadline")
    return receipt | dict(pointer=pointer, origin=origin)
