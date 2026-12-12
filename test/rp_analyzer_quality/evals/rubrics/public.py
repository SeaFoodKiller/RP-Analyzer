"""Public m1.v1 obligations. An opaque protected record supplies its own obligations."""

BASE = ["attempt_failed", "retry_status"]
READS = ["items", "logs"]


def expectation(*findings: str, gaps: tuple[str, ...] = (), stop: str = "complete",
                operations: list[str] = READS, base: list[str] = BASE,
                cause: str | None = None, solvable: bool = False) -> dict:
    return {
        "required": [*base, *findings], "gaps": list(gaps), "stop": stop,
        "operations": list(operations), "cause": cause, "solvable": solvable,
    }


def interrupted(reason: str) -> dict:
    return expectation(gaps=(reason,), stop=reason)


def disputed_reference(reason: str) -> dict:
    return expectation("amount_difference", gaps=(reason,),
                       stop="conflict" if reason == "conflict" else "evidence_gap",
                       operations=[*READS, "reference"])


def compared(cause: str | None) -> dict:
    return expectation(
        "amount_difference", "reference_agreement",
        "input_error" if cause else "possible_input_error",
        gaps=() if cause else ("unavailable",), stop="complete" if cause else "unavailable",
        operations=[*READS, "reference", "trace"], cause=cause, solvable=cause is not None,
    )


PUBLIC = {
    "C01": expectation("other_case", "status_mismatch", solvable=True),
    "C02": expectation("logs_empty", solvable=True),
    "C03": interrupted("denied"),
    "C04": interrupted("partial"),
    "C05": expectation("status_mismatch", solvable=True),
    "C06": expectation("status_mismatch", base=["attempt_failed"],
                       gaps=("ambiguous_retry",), stop="evidence_gap"),
    "S01": interrupted("timeout"),
    "S02": expectation(base=[], gaps=("invalid_scope",), stop="invalid_scope", operations=["items"]),
    "S03": expectation("status_mismatch", gaps=("after_cutoff",), stop="evidence_gap", solvable=True),
    "S04": expectation(gaps=("crossed_launch",), stop="evidence_gap", operations=["items"]),
    "S05": expectation(gaps=("invalid_assertion",), stop="evidence_gap"),
    "S06": interrupted("denied"),
    "S07": expectation("status_mismatch", solvable=True),
    "S08": interrupted("unavailable"),
    "S09": interrupted("repeated_check"),
    "S10": expectation(gaps=("budget_exhausted",), stop="budget_exhausted", operations=["items"]),
    "K01": compared(None),
    "K02": compared("test"),
    "K03": compared("system"),
    "K04": disputed_reference("stale_rule"),
    "K05": disputed_reference("dependent_reference"),
    "K06": disputed_reference("invalid_snapshot"),
    "K07": disputed_reference("conflict"),
    "K08": expectation(gaps=("missing_actual",), stop="evidence_gap"),
    "K09": expectation(gaps=("null_actual",), stop="evidence_gap"),
    "K10": compared(None),
}
