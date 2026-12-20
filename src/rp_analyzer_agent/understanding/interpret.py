"""One interpretation per evidence snapshot. Readers never run this function."""

from .baseline import explicit
from .contract import Visible, digest, original_spans, select
from .provider import empty_receipt
from .verify import advice, review


def interpret(original: Visible, arm="A", send=None) -> dict:
    if arm not in ("A", "B", "C"):
        raise ValueError("Unknown arm")
    selected, mapping, omissions = select(original)
    if arm == "A":
        receipt = empty_receipt() | dict(raw=explicit(selected))
    elif not send or not selected.fragments or "untrusted_instruction" in omissions:
        receipt = empty_receipt() | dict(outcome="UNSENT", reason="disabled_or_incomplete")
    else:
        receipt = send(selected, arm)
    raw = [original_spans(row, mapping) for row in receipt["raw"]]
    checked = original if not omissions else original.model_copy(update={"coverage": "partial"})
    approved, rejected, conflicts, derived = review(checked, raw)
    fallback = arm != "A" and (receipt["outcome"] not in ("OK", "PARTIAL") or not approved)
    if fallback:
        approved = []
        effective, _, conflicts, derived = review(checked, [original_spans(row, mapping) for row in explicit(selected)])
    else:
        effective = approved
    if rejected and receipt["outcome"] == "OK":
        receipt = receipt | dict(outcome="PARTIAL", reason="unsupported_fields")
    needs = advice(checked)
    return receipt | dict(raw=raw, verified=approved, report=effective+conflicts+derived,
                          dropped=rejected, fallback=fallback, selection_sha256=digest(selected.model_dump()),
                          coverage=checked.coverage, gaps=omissions+[name for name, _ in needs],
                          next_check=[action for _, action in needs])
