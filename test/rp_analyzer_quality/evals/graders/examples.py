"""Hand-authored small submissions. These do not run a candidate or consult the grader."""

SCOPE = {"instance": "fixture", "project": "one", "environment": "lab", "launchId": 12}
CAPTURE = "2026-12-01T10:02:00Z"
CUTOFF = "2026-12-01T10:01:00Z"
EVENT = "2026-12-01T10:00:00Z"
RULE = "synthetic-amount-v1"
VERSION = "m1.v1"
UNKNOWN = {"total": None, "pages": [], "pageSize": None, "returned": 0}


def claim(kind: str, values: dict, refs: list[str], *, rule: str = VERSION) -> dict:
    return {"id": kind, "kind": kind, "attemptId": 1, "values": values, "support": refs,
            "versions": {ref: VERSION for ref in refs}, "oppose": [], "rule": rule}


def record(result: dict, proposal: dict, reason: str, disposition: str = "verified") -> None:
    result["claims"].append(proposal)
    published = disposition != "rejected"
    key = proposal["id"]
    result["decisions"].append({
        "claimId": key, "reason": reason, "disposition": disposition, "published": published,
        "checked": list(proposal["support"]), "missing": [] if published else ["permission"],
    })
    if published:
        section = "hypotheses" if disposition == "open" else "facts"
        result["report"][section].append(key)


def step(number: int, operation: str | None, outcome: str, refs: list[str], coverage: dict) -> dict:
    runs = operation is not None
    cost = int(runs)
    remaining = 8 - (number if runs else number - 1)
    # Explicitly describe each hand-built decision independently of the grader.
    skill, reason = {
        "items": ("bind_failed_attempt", "obtain_attempt"),
        "logs": ("read_attempt_logs", "obtain_assertion"),
        "reference": ("compare_reference", "obtain_comparison"),
        "trace": ("trace_input", "obtain_mechanism"),
        None: (None, outcome),
    }[operation]
    event = {
        "step": number, "mode": "deterministic", "action": "run" if runs else "stop",
        "skill": skill, "reason": reason,
        "policy": VERSION, "version": VERSION, "refs": refs, "missing": [],
        "charged": {"actions": cost, "reads": cost},
        "remaining": {"actions": remaining, "reads": remaining + 8},
    }
    if runs:
        event.update(operation=operation, outcome=outcome, itemId=1,
                     requestId=f"read-{number}", coverage=coverage)
    return event


def evidence(key: str, source: str, **fields) -> dict:
    return {"id": key, "source": source, "version": VERSION, "scope": dict(SCOPE),
            "attemptId": 1, "itemId": 1, "eventTime": None, "capturedAt": CAPTURE,
            "complete": True, "redacted": True} | fields


def denied_example() -> tuple[dict, dict]:
    request = SCOPE | {"cutoff": CUTOFF, "attemptId": 1}
    first = {"id": 1, "uuid": "one", "status": "FAILED", "testCaseId": "test",
             "type": "TEST", "hasChildren": False}
    retry = first | {"id": 2, "uuid": "two", "launchId": 12,
                     "retries": [{"id": 1, "uuid": "one", "status": "FAILED"}]}
    denied = {"itemId": 1, "outcome": "denied", "total": None, "pages": [], "pageSize": 20, "logs": []}
    row = {"case_id": "C03", "request": request, "evidence": {
        "capturedAt": CAPTURE, "items": [first, retry], "reads": [denied],
    }}
    items = []
    for item in (first, retry):
        fields = {key: value for key, value in item.items() if key != "id"}
        items.append(evidence(f"item:{item['id']}", "items", itemId=item["id"], **fields))
    refs = ["item:1", "item:2"]
    result = {
        "version": VERSION, "request": request | {"profile": VERSION, "authority": "offline-reader",
            "investigationId": "example", "goal": "investigate_failure"},
        "limits": {"actions": 8, "reads": 16, "seconds": 30},
        "remaining": {"actions": 6, "reads": 14}, "skills": {
            "bind_failed_attempt": VERSION, "read_attempt_logs": VERSION,
        },
        "steps": [
            step(1, "items", "complete", refs, UNKNOWN | {"total": 2, "returned": 2}),
            step(2, "logs", "denied", [], UNKNOWN), step(3, None, "denied", [], {}),
        ],
        "evidence": items, "claims": [], "decisions": [],
        "report": {"attemptId": 1, "cutoff": CUTOFF, "facts": [], "hypotheses": [],
                   "limitations": ["denied"], "stopReason": "denied",
                   "nextCheck": "Recheck read permission before retrying this scope."},
    }
    record(result, claim("attempt_failed", {"status": "FAILED"}, refs.copy()), "bound_attempt")
    record(result, claim("retry_status", {"itemId": 2, "status": "FAILED"}, refs.copy()), "unique_retry")
    return row, result


def mechanism_example() -> tuple[dict, dict]:
    """Four units at 1.25 yield 5.00. At 1.00 they yield 4.00. Reverting restores 5.00."""
    row, result = denied_example()
    row["case_id"] = "K02"
    for request in (row["request"], result["request"]):
        request.update(rule=RULE, assertionId="A")
    assertion = {"id": "A", "expected": "5.00", "actual": "4.00", "currency": "USD",
                 "source": "assertion", "version": "v1", "snapshot": "snap"}
    common = {"attemptId": 1, "assertionId": "A", "currency": "USD", "snapshot": "snap",
              "quantity": "4", "version": "v2", "rule": RULE, "time": EVENT}
    reference = common | {"id": "r", "source": "catalog", "unit": "1.00",
                          "validFrom": "2026-11-01T00:00:00Z", "validUntil": "2027-01-01T00:00:00Z"}
    execution = common | {"id": "t", "source": "execution", "unit": "1.25", "side": "test"}
    log = {"id": 3, "itemId": 1, "time": EVENT, "assertion": assertion}
    query = {"itemId": 1, "outcome": "ok", "total": 1, "pages": [1], "pageSize": 20, "logs": [log]}
    row["evidence"].update(reads=[query], reference={"outcome": "ok", "rows": [reference]},
                           trace={"outcome": "ok", "rows": [execution]})
    coverage = {"total": 1, "pages": [1], "pageSize": 20, "returned": 1}
    result["skills"].update(compare_reference=VERSION, trace_input=VERSION)
    batch = UNKNOWN | {"total": 1, "returned": 1}
    result["steps"][1:] = [
        step(2, "logs", "complete", ["logs:1", "log:3"], coverage),
        step(3, "reference", "complete", ["reference:1"], batch.copy()),
        step(4, "trace", "complete", ["trace:1"], batch.copy()), step(5, None, "complete", [], {}),
    ]
    result["remaining"] = {"actions": 4, "reads": 12}
    result["evidence"].extend([
        evidence("logs:1", "logs", coverage=coverage.copy(), outcome="complete"),
        evidence("log:3", "logs", eventTime=EVENT, assertion=assertion.copy()),
        evidence("reference:1", "reference", eventTime=EVENT, rows=[reference.copy()], outcome="complete"),
        evidence("trace:1", "trace", eventTime=EVENT, rows=[execution.copy()], outcome="complete"),
    ])
    result["report"].update(limitations=[], nextCheck=None, stopReason="complete")
    observation = ["item:1", "item:2", "logs:1", "log:3"]
    compared = observation + ["reference:1"]
    record(result, claim("amount_difference", {
        "assertionId": "A", "expected": "5.00", "actual": "4.00", "currency": "USD",
        "difference": "+1.00",
    }, observation, rule=RULE), "comparable_amounts")
    record(result, claim("reference_agreement", {
        "side": "actual", "amount": "4.00", "currency": "USD",
    }, compared, rule=RULE), "independent_calculation")
    record(result, claim("input_error", {
        "side": "test", "field": "unit", "used": "1.25", "corrected": "1.00",
        "observed": "5.00", "replaced": "4.00", "restored": "5.00", "currency": "USD",
    }, compared + ["trace:1"], rule=RULE), "reproduced_input")
    return row, result
