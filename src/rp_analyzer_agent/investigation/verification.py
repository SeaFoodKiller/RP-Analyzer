"""The report addresses only the selected subject and independently checked claims."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from typing import Literal

from rp_analyzer_agent.contracts import (
    AMOUNT_RULE, CALCULATION_BATCH_FIELDS, CALCULATION_ROW_FIELDS, VERSION, Claim, Decision,
    Coverage, Evidence, EvidenceSource, Investigation, Report, Request, Step,
)
from rp_analyzer_agent.domains.clearing.synthetic import AmountReview, review_amount
from rp_analyzer_agent.shared.skills.attempts import (
    Binding, assertion_matches_request, bind_failed_attempt, complete_item, complete_log_coverage,
    consistent_ownership, event_gap, identifier, item_id, matches_scope, utc_time, valid_request,
    verify_log_absence,
)


@dataclass
class Review:
    claims: list[Claim] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)


def executed_read(
    state: Investigation, step: Step, operation: str, owner: int, skill: str, reason: str,
) -> bool:
    """A restored route is evidence of a read only with its own execution and charge."""
    request, number, charge = state["request"], step.get("step"), step.get("charged")
    remaining = step.get("remaining")
    return (
        item_id(number) and number <= len(state["steps"]) and state["steps"][number - 1] == step
        and step.get("requestId") == f"{request['investigationId']}-{number}"
        and sum(row.get("requestId") == step["requestId"] for row in state["steps"]) == 1
        and state.get("version") == VERSION and state["skills"].get(skill) == VERSION
        and step.get("action") == "run" and step.get("mode") == "deterministic"
        and step.get("policy") == VERSION and step.get("version") == VERSION
        and step.get("operation") == operation and step.get("skill") == skill and step.get("reason") == reason
        and item_id(step.get("itemId")) and step["itemId"] == owner
        and consistent_ownership(step, request, owner)
        and charge == {"actions": 1, "reads": 1} and all(type(value) is int for value in charge.values())
        and isinstance(remaining, dict) and remaining.keys() == charge.keys()
        and all(type(value) is int and value >= 0 and value + number == state["limits"][key]
                for key, value in remaining.items())
    )


def cites_exactly(step: Step, expected: list[str]) -> bool:
    refs = step.get("refs")
    return (
        isinstance(refs, list) and all(identifier(ref) for ref in refs)
        and len(refs) == len(expected) == len(set(expected)) and set(refs) == set(expected)
    )


def verified_binding(state: Investigation, *, source: EvidenceSource | None = None) -> Binding:
    """Every finding starts with the executed inventory, even when old decisions survive."""
    steps, request = state["steps"], state["request"]
    items = [row for row in state["evidence"] if row["source"] == "items"]
    if not steps or not items:
        return Binding(gaps=("invalid_binding",))
    inventory = steps[0]
    coverage = inventory.get("coverage")
    if not (
        executed_read(state, inventory, "items", request["attemptId"], "bind_failed_attempt", "obtain_attempt")
        and inventory["step"] == 1 and inventory.get("outcome") == "complete"
        and not any(s.get("operation") == "items" and s.get("skill") == "bind_failed_attempt" for s in steps[1:])
        and cites_exactly(inventory, [row["id"] for row in items])
        and not any(row.get("id") in inventory["refs"] and row.get("source") != "items"
                    for row in state["evidence"])
        and isinstance(coverage, dict) and item_id(coverage.get("total")) and item_id(coverage.get("returned"))
        and coverage == dict(total=coverage["returned"], returned=coverage["returned"], pages=[], pageSize=None)
    ):
        return Binding(gaps=("invalid_binding",))

    if request["authority"] == "rp-reader":
        # The count describes the executed inventory. A failed child check can remove
        # its citation without changing the original read or invalidating a sibling.
        if (not valid_request(request, source) or coverage["total"] != source.inventory_size
                or len(items) > coverage["total"]):
            return Binding(gaps=("invalid_binding",))
        confirmed = [item for item in items if source.matches_item(item)]
        binding = bind_failed_attempt(request, confirmed, parent_logs=source.text_enabled)
        if binding.support and len(confirmed) != coverage["total"]:
            return replace(binding, gaps=(*binding.gaps, "invalid_child"))
        return binding

    if not all(item_id(row.get("itemId")) and row.get("id") == f"item:{row['itemId']}" for row in items):
        return Binding(gaps=("invalid_binding",))
    # The offline reader counts raw rows, but drops every crossed launch before
    # retaining references. Only this documented exclusion can explain fewer rows.
    excluded = "crossed_launch" in state.get("gaps", []) or (
        steps[-1].get("action") == "stop" and "crossed_launch" in steps[-1].get("missing", [])
    )
    if coverage["total"] != len(items) and not (
        request["authority"] == "offline-reader" and excluded and coverage["total"] > len(items)
    ):
        return Binding(gaps=("invalid_binding",))
    return bind_failed_attempt(request, items)


def searched_all_targets(state: Investigation, binding: Binding) -> bool:
    """Only the amount rule needs a complete search over every eligible log owner."""
    steps = state["steps"]
    if not steps or not binding.targets or len(set(binding.targets)) != len(binding.targets):
        return False
    reads = [step for step in steps if step.get("operation") == "logs" or step.get("skill") == "read_attempt_logs"]
    return (
        steps[0]["coverage"]["total"] == len(steps[0]["refs"]) and "invalid_binding" not in binding.gaps
        and len(reads) == len(binding.targets) and reads == steps[1:1 + len(reads)]
        and all(complete_amount_search(state, owner) for owner in binding.targets)
    )


def belongs_to_target(row: Evidence, request: Request, owner: int, *, complete: bool = True) -> bool:
    """Even a complete empty query must belong to the same attempt and child."""
    return (
        row.get("complete") is complete and row.get("redacted") is True and row.get("version") == VERSION
        and row.get("itemId") == owner and row.get("attemptId") == request["attemptId"]
        and "scope" in row and consistent_ownership(row, request, owner)
        # RP validates the observed instant against its own item and recorded pages in matches_query.
        and (request["authority"] == "rp-reader" or utc_time(row.get("capturedAt")) is not None)
    )


def complete_amount_search(state: Investigation, owner: int) -> bool:
    """A unique amount needs a complete item and query even for an empty sibling."""
    items = [row for row in state["evidence"] if row["id"] == f"item:{owner}"]
    return (
        len(items) == 1 and items[0]["source"] == "items"
        and belongs_to_target(items[0], state["request"], owner) and verified_log_read(state, owner)
    )


def log_coverage_matches(coverage: Coverage | None, outcome: str | None, *, allow_partial: bool) -> bool:
    if not isinstance(coverage, dict):
        return False
    if allow_partial and outcome == "partial":
        total, returned, pages = coverage.get("total"), coverage.get("returned"), coverage.get("pages")
        return (
            item_id(returned) and type(total) is int and total >= returned
            and item_id(coverage.get("pageSize")) and isinstance(pages, list)
            and returned <= coverage["pageSize"] * len(pages)
            and all(item_id(page) and page == i for i, page in enumerate(pages, 1))
        )
    return complete_log_coverage(coverage) and outcome == ("complete" if coverage["total"] else "empty")


def verified_log_read(
    state: Investigation, owner: int, *, allow_partial: bool = False, source: EvidenceSource | None = None,
) -> bool:
    """Reconcile one executed query and its retained events. Only an observation can use a partial page."""
    request = state["request"]
    ref = f"logs:{owner}"
    queries = [row for row in state["evidence"] if row["id"] == ref]
    reads = [step for step in state["steps"] if step.get("operation") == "logs" and step.get("itemId") == owner]
    if len(queries) != 1 or len(reads) != 1:
        return False
    query, read = queries[0], reads[0]
    coverage, outcome = query.get("coverage"), query.get("outcome")
    if not isinstance(read.get("refs"), list):
        return False
    # RP can corroborate the original page independently. A misattributed event
    # invalidates its cited search without contaminating the other owner's query.
    events = [row for row in state["evidence"] if row["source"] == "logs" and "assertion" in row
              and (row["id"] in read["refs"] if request["authority"] == "rp-reader" else row.get("itemId") == owner)]
    return (
        executed_read(state, read, "logs", owner, "read_attempt_logs", "obtain_assertion")
        and read["step"] > 1
        and query["source"] == "logs" and query.get("eventTime") is None
        and all(belongs_to_target(row, request, owner, complete=outcome != "partial") for row in (query, *events))
        and read.get("outcome") == outcome and read.get("coverage") == coverage
        and log_coverage_matches(coverage, outcome, allow_partial=allow_partial)
        and log_coverage_matches(read["coverage"], outcome, allow_partial=allow_partial)
        and len(events) <= coverage["returned"]
        and (request["authority"] != "rp-reader" or all(
            item_id(event.get("page")) and event["page"] in coverage["pages"] for event in events
        ))
        and all(event.get("capturedAt") == query.get("capturedAt") for event in events)
        and cites_exactly(read, [ref, *(event["id"] for event in events)])
        and (request["authority"] != "rp-reader"
             or valid_request(request, source) and source.matches_query(query, events))
    )


def reviewed_read_limits(
    state: Investigation, binding: Binding, source: EvidenceSource, previous: list[str],
) -> list[str]:
    """Rebuild RP read limits by owner. A withdrawn page loses its parse and
    coverage limits. A scoped refusal and a spent budget remain in force.
    """
    reads = [step for step in state["steps"] if step.get("operation") == "logs"]
    remaining = state["remaining"]
    # One paid inventory and one action per log owner. The terminal stop is free.
    if remaining != state["steps"][-1]["remaining"] or not all(
        type(remaining[key]) is int and remaining[key] >= 0 and type(state["limits"][key]) is int
        and remaining[key] + 1 + len(reads) == state["limits"][key] <= source.limits[key]
        for key in ("actions", "reads")
    ):
        raise ValueError("Inconsistent investigation budget")
    if not binding.support:
        limits = source.inventory_limitations
        inventory = state["steps"][0]
        if (not limits or reads or state["evidence"] or inventory.get("outcome") != limits[-1]
                or not cites_exactly(inventory, [])
                or not executed_read(state, inventory, "items", state["request"]["attemptId"],
                                     "bind_failed_attempt", "obtain_attempt")):
            raise ValueError("Inconsistent inventory failure")
        return list(limits)
    if source.log_conflict:
        # Withdrawal masks both log steps as invalid. The reader still knows
        # which owners refused access, even when the saved gaps are stale.
        return ["denied", "invalid", "conflict"] if source.denied_owners else ["invalid", "conflict"]
    if source.denied_owners != {step["itemId"] for step in reads if step.get("outcome") == "denied"}:
        raise ValueError("Inconsistent log denials")
    gaps = []
    withdrawn = False
    for step in reads:
        owner = step["itemId"]
        reasons = source.query_limitations(owner)
        failure = source.failed_query(owner)
        if failure == "denied":
            gaps.append("denied")
        elif owner in binding.targets and failure:
            if failure != step.get("outcome"):
                raise ValueError("Inconsistent log failure")
            gaps.extend((*reasons, failure))
        elif owner in binding.targets and verified_log_read(state, owner, allow_partial=True, source=source):
            gaps.extend(reasons)
        elif "budget_exhausted" in reasons:
            gaps.append("budget_exhausted")
        if step.get("outcome") == "invalid" and failure != "invalid":
            withdrawn = True

    if source.pending_owners.intersection(binding.targets) and min(remaining.values()) == 0:
        gaps.append("budget_exhausted")
    gaps.extend(binding.gaps)
    # A hidden citation cannot be checked a second time. Preserve its original
    # time diagnostic only when the billed step records a withdrawal.
    if withdrawn:
        gaps.extend(gap for gap in previous if gap in ("invalid_query_time", "invalid_time"))
        gaps.append("unsupported_claim")
    return list(dict.fromkeys(gaps))


def assertion_context(
    state: Investigation, binding: Binding, gaps: list[str], *, source: EvidenceSource | None = None,
) -> list[Evidence]:
    """Keep contrary assertions in view. Never join a retry's log to the first run."""
    request, evidence = state["request"], state["evidence"]
    if request.get("rule") == AMOUNT_RULE and not searched_all_targets(state, binding):
        return []
    assertions = []
    for row in evidence:
        if "assertion" not in row or row["source"] != "logs":
            continue
        if not (
            row.get("itemId") in binding.targets and isinstance(row["assertion"], dict)
            and assertion_matches_request(request, row["assertion"])
        ):
            gaps.append("invalid_assertion")
            continue
        if not (
            matches_scope(request, row.get("scope")) and row.get("attemptId") == request["attemptId"]
            and consistent_ownership(row, request, row["itemId"])
            and consistent_ownership(row["assertion"], request, row["itemId"])
        ):
            gaps.append("invalid_scope")
            continue
        if gap := event_gap(row.get("eventTime"), row.get("capturedAt"), request["cutoff"]):
            gaps.append(gap)
            continue
        assertions.append(row)
    if len(assertions) > 1:
        gaps.append("conflict")
        return []
    if assertions and request.get("rule") != AMOUNT_RULE:
        if not verified_log_read(state, assertions[0]["itemId"], allow_partial=True, source=source):
            gaps.append("unsupported_claim")
            return []
    return assertions


def calculation_rows(
    state: Investigation, source: Literal["reference", "trace"],
) -> list[dict] | None:
    """Return None for absent evidence or [] to flag an unusable batch in review_amount."""
    request = state["request"]
    attempt = request["attemptId"]
    ref = f"{source}:{attempt}"
    batches = [e for e in state["evidence"] if e["source"] == source or e["id"] == ref]
    reads = [s for s in state["steps"] if s.get("operation") == source]
    if not batches:
        # An erased successful read differs from no authorized evidence. Revocation
        # clears both the citations and the observed counts.
        if any(s.get("refs") or (s.get("outcome") in ("complete", "empty")
                                 and (s.get("coverage") or {}).get("total") is not None) for s in reads):
            return []
        return None
    if len(batches) != 1 or len(reads) != 1:
        return []
    batch, read = batches[0], reads[0]
    rows = batch.get("rows")
    if not (
        batch.keys() == CALCULATION_BATCH_FIELDS
        and batch["id"] == ref and batch["source"] == source and batch["version"] == VERSION
        and batch["eventTime"] is None and batch["redacted"] is True
        and item_id(batch["attemptId"]) and batch["attemptId"] == attempt
        and item_id(batch["itemId"]) and batch["itemId"] == attempt
        and matches_scope(request, batch["scope"], owner=attempt) and batch.get("complete") is True
        and batch.get("outcome") == "complete"
        and isinstance(rows, list) and rows
        and all(isinstance(row, dict) and row.keys() <= set(CALCULATION_ROW_FIELDS)
                and not event_gap(row.get("time"), batch["capturedAt"], request["cutoff"])
                for row in rows)
    ):
        return []
    coverage = read.get("coverage")
    skill, reason = (("compare_reference", "obtain_comparison") if source == "reference"
                     else ("trace_input", "obtain_mechanism"))
    if not (
        executed_read(state, read, source, attempt, skill, reason)
        and read.get("outcome") == "complete" and read.get("refs") == [ref]
        and isinstance(coverage, dict) and item_id(coverage.get("total")) and item_id(coverage.get("returned"))
        and coverage == {"total": len(rows), "returned": len(rows), "pages": [], "pageSize": None}
    ):
        return []
    # review_amount checks the reference itself. An early trace invalidates only the mechanism.
    if source == "trace" and not any(
        step.get("operation") == "reference" for step in state["steps"][:read["step"] - 1]
    ):
        return []
    return rows


def propose_amount_findings(
    review: AmountReview, refs: list[str], attempt: int, record: Callable[[str, dict, list[str], str], None],
) -> None:
    if not review.observation:
        return
    record("amount_difference", review.observation, refs, AMOUNT_RULE)
    if not review.agreement:
        return
    refs = [*refs, f"reference:{attempt}"]
    record("reference_agreement", review.agreement, refs, AMOUNT_RULE)
    if review.mechanism:
        record("input_error", review.mechanism, [*refs, f"trace:{attempt}"], AMOUNT_RULE)
    else:
        side = "test" if review.agreement["side"] == "actual" else "system"
        record("possible_input_error", {"side": side, "alternative": "other_input_or_rule"},
               refs, AMOUNT_RULE)


def excluded_cases(
    request: Request, original: Evidence, evidence: Iterable[Evidence],
) -> tuple[dict, list[str]]:
    """One finding cites every same-name item with a distinct test identity."""
    others = sorted(
        (row["itemId"], row["id"]) for row in evidence
        if complete_item(request, row) and row.get("sameName") is True
        and row.get("launchId") == request["launchId"]
        and identifier(row.get("testCaseId")) and row["testCaseId"] != original["testCaseId"]
    )
    ids = [item for item, _ in others]
    values = {"itemId": ids[0]} if len(ids) == 1 else {"itemIds": ids}
    return values, [ref for _, ref in others]


def propose_findings(state: Investigation, *, source: EvidenceSource | None = None) -> Review:
    request, evidence = state["request"], state["evidence"]
    review = Review()
    if not evidence:
        return review
    binding = verified_binding(state, source=source)
    review.gaps.extend(binding.gaps)
    if not binding.support:
        return review
    records = {row["id"]: row for row in evidence}

    def record(kind: str, values: dict, refs: list[str], rule: str = VERSION) -> None:
        review.claims.append(Claim(
            id=kind, kind=kind, attemptId=request["attemptId"], values=values,
            support=refs, oppose=[], rule=rule,
            versions={ref: records[ref]["version"] for ref in refs if ref in records},
        ))

    support = list(binding.support)
    original = records[support[0]]
    record("attempt_failed", {"status": original["status"]}, support)
    if retry := binding.retry:
        record("retry_status", {"itemId": retry["itemId"], "status": retry["status"]},
               [support[0], retry["id"]])
    excluded, citations = excluded_cases(request, original, evidence)
    if citations:
        record("other_case", excluded, [*support, *citations])
    for row in evidence:
        if row.get("outcome") == "empty" and row["source"] == "logs":
            target = row["itemId"]
            if target == request["attemptId"] and binding.targets == (target,):
                if verified_log_read(state, target, source=source) and verify_log_absence(row):
                    record("logs_empty", {"itemId": target}, [*support, row["id"]])
                else:
                    review.gaps.append("unsupported_claim")

    for log in assertion_context(state, binding, review.gaps, source=source):
        item = log["itemId"]
        refs = list(support)
        if item != request["attemptId"]:
            refs.append(f"item:{item}")
        refs.extend([f"logs:{item}", log["id"]])
        if request.get("rule") == AMOUNT_RULE:
            comparison = review_amount(
                request, log, calculation_rows(state, "reference"), calculation_rows(state, "trace"),
            )
            review.gaps.extend(comparison.gaps)
            propose_amount_findings(comparison, refs, request["attemptId"], record)
        else:
            assertion = log["assertion"]
            expected, actual = assertion.get("expected"), assertion.get("actual")
            if "currency" in assertion or not identifier(expected) or not identifier(actual):
                review.gaps.append("invalid_assertion")
            elif expected != actual:
                record("status_mismatch", {"assertionId": assertion["id"],
                                           "expected": expected, "actual": actual}, refs)
    return review


def check_proposition(
    state: Investigation, binding: Binding, claim: Claim, records: dict[str, Evidence],
    *, source: EvidenceSource | None = None,
) -> str | None:
    """Reconstruct the required joins for this particular claim, independent of proposal order."""
    request = state["request"]
    kind, refs, values = claim["kind"], claim["support"], claim["values"]
    support = list(binding.support)
    if not support or claim["id"] != kind or claim["oppose"] or not isinstance(values, dict):
        return None
    if kind in ("attempt_failed", "retry_status", "other_case", "logs_empty") and claim["rule"] != VERSION:
        return None
    original = records[support[0]]
    if kind == "attempt_failed":
        if refs == support and values == {"status": "FAILED"}:
            return "bound_attempt"
    elif kind == "retry_status":
        retry = binding.retry
        if retry and refs == [support[0], retry["id"]]:
            if values == {"itemId": retry["itemId"], "status": retry["status"]}:
                return "unique_retry"
    elif kind == "other_case":
        excluded, citations = excluded_cases(request, original, records.values())
        if citations and refs == [*support, *citations] and values == excluded:
            return "distinct_test_case"
    elif kind == "logs_empty":
        query = records[refs[-1]]
        if (
            refs == [*support, f"logs:{request['attemptId']}"]
            and query["source"] == "logs" and query["itemId"] == request["attemptId"]
            and query["itemId"] in binding.targets and values == {"itemId": query["itemId"]}
            and verified_log_read(state, query["itemId"], source=source) and verify_log_absence(query)
        ):
            return "complete_empty"
    else:
        return check_assertion_claim(state, binding, claim, records, source=source)
    return None


def check_assertion_claim(
    state: Investigation, binding: Binding, claim: Claim, records: dict[str, Evidence],
    *, source: EvidenceSource | None = None,
) -> str | None:
    request = state["request"]
    logs = assertion_context(state, binding, [], source=source)
    if len(logs) != 1:
        return None
    log = logs[0]
    item, attempt = log["itemId"], request["attemptId"]
    query = records.get(f"logs:{item}")
    if not (
        query and query["itemId"] == item and query["source"] == "logs"
        and query.get("outcome") in ("complete", "partial") and query["coverage"]["returned"] > 0
    ):
        return None
    required = list(binding.support)
    if item != attempt:
        required.append(f"item:{item}")
    required.extend([query["id"], log["id"]])
    kind, refs, values = claim["kind"], claim["support"], claim["values"]
    assertion = log["assertion"]
    if kind == "status_mismatch":
        expected, actual = assertion.get("expected"), assertion.get("actual")
        if (
            "rule" not in request and "currency" not in assertion and refs == required and expected != actual
            and identifier(expected) and identifier(actual)
            and values == {"assertionId": assertion["id"], "expected": expected, "actual": actual}
        ):
            return "bound_assertion"
        return None
    if claim["rule"] != AMOUNT_RULE or request.get("rule") != AMOUNT_RULE:
        return None
    review = review_amount(
        request, log, calculation_rows(state, "reference"), calculation_rows(state, "trace"),
    )
    if kind == "amount_difference" and refs == required and values == review.observation:
        return "comparable_amounts"
    required.append(f"reference:{attempt}")
    if not review.agreement:
        return None
    if kind == "reference_agreement" and refs == required and values == review.agreement:
        return "independent_calculation"
    if kind == "possible_input_error" and refs == required and not review.mechanism:
        side = "test" if review.agreement["side"] == "actual" else "system"
        if values == {"side": side, "alternative": "other_input_or_rule"}:
            return "mechanism_unverified"
    if kind == "input_error" and refs == [*required, f"trace:{attempt}"] and values == review.mechanism:
        return "reproduced_input"
    return None


def check_recorded_decision(
    state: Investigation, current: Decision, evidence: dict[str, Evidence], *, publishing: bool,
) -> Decision:
    """A fresh proposal can have no decision yet. A published claim must have exactly one."""
    claim_id = current["claimId"]
    previous = [d for d in state.get("decisions", []) if isinstance(d, dict) and d.get("claimId") == claim_id]
    report = state.get("report", {})
    already_reported = claim_id in report.get("facts", []) or claim_id in report.get("hypotheses", [])
    if not previous and not already_reported and not publishing:
        return current
    if len(previous) == 1:
        recorded = previous[0]
        missing = recorded.get("missing")
        if (
            current["disposition"] == "open" and isinstance(missing, list)
            and all(identifier(ref) and ref not in evidence for ref in missing)
        ):
            current = current | {"missing": list(missing)}
        if recorded.get("published") is True and recorded == current:
            return current
    return current | {"published": False, "disposition": "rejected",
                      "reason": "invalid_decision", "missing": ["valid_decision"]}


def verify_claims(
    state: Investigation, *, publishing: bool = False, source: EvidenceSource | None = None,
) -> list[Decision]:
    """Check subject, provenance and support again after every material change."""
    request = state["request"]
    binding = verified_binding(state, source=source)
    records = {row["id"]: row for row in state["evidence"]}
    decisions = []
    claim_ids = [claim["id"] for claim in state["claims"]]
    for claim in state["claims"]:
        refs = claim["support"] + claim["oppose"]
        checked = [ref for ref in refs if ref in records]
        missing = [ref for ref in refs if ref not in records]
        eligible = (
            valid_request(request, source) and not missing and bool(checked) and claim_ids.count(claim["id"]) == 1
            and (not publishing or request["authority"] != "rp-reader" or source.publication_authorized)
            and (source is None or all(source.permitted(records[ref]["source"]) is True for ref in checked))
            and claim["attemptId"] == request["attemptId"]
            and claim["rule"] in (VERSION, request.get("rule", VERSION))
            and claim["versions"] == {ref: VERSION for ref in checked}
            and all(matches_scope(request, records[ref].get("scope"))
                    and records[ref].get("attemptId") == request["attemptId"]
                    and records[ref].get("version") == VERSION for ref in checked)
        )
        reason = check_proposition(state, binding, claim, records, source=source) if eligible else None
        status = "open" if claim["kind"] == "possible_input_error" else "verified"
        decision = Decision(
            claimId=claim["id"], disposition=status if reason else "rejected",
            reason=reason or "unsupported_claim", checked=checked,
            missing=missing or ([] if reason else ["valid_support"]), published=bool(reason),
        )
        if reason:
            decision = check_recorded_decision(state, decision, records, publishing=publishing)
        decisions.append(decision)
    return decisions


# A saved diagnostic is a reason code, never a text field for a previous finding.
STOP_REASONS = {
    "complete", "evidence_gap", "denied", "unavailable", "timeout", "invalid", "invalid_binding",
    "invalid_scope", "budget_exhausted", "partial", "conflict", "repeated_check", "no_skill", "not_found",
}
LIMITATIONS = STOP_REASONS - {"complete"} | {
    "ambiguous_retry", "crossed_launch", "invalid_child", "invalid_time", "after_cutoff", "invalid_assertion",
    "invalid_currency", "missing_expected", "missing_actual", "null_expected", "null_actual",
    "invalid_amount", "invalid_reference", "invalid_trace", "invalid_snapshot", "dependent_reference",
    "stale_rule", "mechanism_unverified", "unsupported_claim", "invalid_decision",
    "invalid_query_time", "missing_log_read",
}


def publish_report(
    state: Investigation, gaps: list[str], stop: str, *, source: EvidenceSource | None = None,
) -> Report:
    """Use references to approved claims for the whole report, including its summary."""
    actions = {
        "denied": "Recheck read permission before retrying this scope.",
        "partial": "Obtain the missing pages for the same query.",
        "ambiguous_retry": "Obtain a unique final item with the original attempt ID and UUID.",
        "unavailable": "Restore the authorized source and repeat the interrupted check.",
        "budget_exhausted": "Reassess the remaining check with a sufficient budget.",
        "conflict": "Obtain evidence that resolves the contradictory observations.",
        "invalid_scope": "Confirm the source project, environment and launch.",
        "crossed_launch": "Confirm the step belongs to the original launch.",
        "invalid_child": "Verify the nested step against the selected attempt before using its logs.",
    }
    if state["request"].get("authority") == "rp-reader":
        actions["invalid_time"] = "Verify the log time against the start and end of its owning item."
        actions["invalid_query_time"] = "Verify the query observation time against the start of its owning item."
        actions["missing_log_read"] = "Check the unread log owners after confirming access and budget."
    if state["request"].get("authority") == "rp-reader" and getattr(source, "access_failure", None):
        actions.update(
            unavailable="Restore the identity service before repeating the membership check.",
            timeout="Check identity service response time and the timeout before retrying.",
        )
    from rp_analyzer_agent.observation import record_decision, span

    with span("verify_publication"):
        decisions = verify_claims(state, publishing=True, source=source)
        for decision in decisions:
            record_decision(decision)
    if stop not in STOP_REASONS:
        stop, gaps = "evidence_gap", ["unsupported_claim"]
    gaps = [gap if gap in LIMITATIONS else "unsupported_claim" for gap in gaps]
    binding = verified_binding(state, source=source)
    if state["claims"] and not binding.support:
        # Once the inventory is gone, even the prior advice about logs or a calculation has expired.
        gaps, stop = ["invalid_binding"], "invalid_binding"
    rp = state["request"]["authority"] == "rp-reader"
    proposals = propose_findings(state, source=source)
    recorded = rp and bool(binding.support or valid_request(state["request"], source) and source.inventory_limitations)
    if recorded:
        prior = gaps
        gaps = reviewed_read_limits(state, binding, source, prior)
        if len(proposals.claims) > len(state["claims"]):
            if "invalid_decision" in prior:
                gaps.append("invalid_decision")
            gaps.append("unsupported_claim")
    gaps = list(dict.fromkeys([*gaps, *proposals.gaps]))
    for decision in decisions:
        if not decision["published"] and decision["reason"] not in gaps:
            gaps.append(decision["reason"])
    if recorded:
        from .routing import select_next_check

        stop = "denied" if "denied" in gaps else select_next_check(
            [], gaps, state["remaining"], tried=state["steps"],
        )["reason"]
    if stop == "complete" and not gaps and rp:
        # An owner without assertions still needs an executed, fully covered query.
        if not binding.support:
            gaps.append("invalid_binding")
        elif any(not verified_log_read(state, owner, source=source) for owner in binding.targets):
            gaps.append("missing_log_read")
    if gaps and stop == "complete":
        stop = "evidence_gap"
    next_check = None
    if gaps:
        reason = stop if stop in gaps else gaps[0]
        if stop == "repeated_check" and "partial" in gaps:
            reason = "partial"
        if "invalid_child" in gaps and stop not in ("denied", "budget_exhausted"):
            reason = "invalid_child"
        next_check = actions.get(reason, "Resolve the recorded evidence gap before retrying.")
    return Report(
        attemptId=state["request"]["attemptId"], cutoff=state["request"]["cutoff"],
        facts=[d["claimId"] for d in decisions if d["disposition"] == "verified" and d["published"]],
        hypotheses=[d["claimId"] for d in decisions if d["disposition"] == "open" and d["published"]],
        limitations=gaps, nextCheck=next_check, stopReason=stop,
    )
