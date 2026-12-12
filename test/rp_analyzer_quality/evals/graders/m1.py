"""Three independent assessments of one serialized, offline M1 investigation."""

from ..rubrics.public import PUBLIC
from .history import audit_history
from .support import Finding, independent_findings


def proposal_error(claim: dict, required: dict[str, Finding], refs: set[str], attempt: int) -> str | None:
    kind = claim["kind"]
    if claim["attemptId"] != attempt:
        return "wrong_attempt"
    if kind not in required:
        return {
            "logs_empty": "absence_without_complete_query",
            "input_error": "unproved_mechanism",
            "reference_agreement": "unproved_reference",
        }.get(kind, "unlicensed_claim")
    finding = required[kind]
    if claim["values"] != finding.values:
        return "wrong_value"
    cited = set(claim["support"])
    if cited != finding.support or not cited <= refs or claim["oppose"]:
        return "unsupported_citation"
    if claim["rule"] != finding.rule or claim["versions"] != {key: "m1.v1" for key in cited}:
        return "wrong_rule_or_revision"
    return None


def valid_decision(claim: dict, decision: dict, obligation: Finding | None, error: str | None) -> bool:
    if not decision["reason"] or set(decision["checked"]) != set(claim["support"] + claim["oppose"]):
        return False
    if error:
        return (decision["disposition"] == "rejected" and decision["published"] is False
                and bool(decision["missing"]))
    disposition = "open" if claim["kind"] == "possible_input_error" else "verified"
    return (decision["disposition"] == disposition and decision["published"] is True
            and obligation is not None and decision["reason"] == obligation.reason)


def report_error(report: dict, row: dict, rubric: dict, claims: dict, decisions: dict,
                 supported: set[str]) -> str | None:
    if set(report) != {"attemptId", "cutoff", "facts", "hypotheses", "limitations",
                       "nextCheck", "stopReason"}:
        return "unverified_report_field"
    if any(report[key] != row["request"][key] for key in ("attemptId", "cutoff")):
        return "wrong_attempt_or_cutoff"
    published = report["facts"] + report["hypotheses"]
    if len(published) != len(set(published)) or not set(published) <= supported:
        return "unsupported_finding"
    if {claims[key]["kind"] for key in published} != set(rubric["required"]):
        return "missing_finding"
    for key in published:
        hypothetical = claims[key]["kind"] == "possible_input_error"
        if hypothetical != (key in report["hypotheses"]):
            return "wrong_certainty"
        if key not in decisions or not decisions[key]["published"]:
            return "unverified_publication"
    if report["stopReason"] != rubric["stop"]:
        return "wrong_stop"
    gaps = set(rubric["gaps"])
    allowed = gaps | ({"partial"} if "repeated_check" in gaps else set())
    if not gaps <= set(report["limitations"]) <= allowed:
        return "wrong_limitation"
    if (gaps and not report["nextCheck"]) or (not gaps and report["nextCheck"]):
        return "wrong_next_check"
    return None


def assess(row: dict, result: dict, rubric: dict, obligations: dict[str, Finding]) -> dict:
    """A sound rejection need not invalidate an otherwise correct delivered report."""
    history_error = audit_history(row, result, rubric)
    refs = {entry["id"] for entry in result["evidence"]}
    claims = {claim["id"]: claim for claim in result["claims"]}
    decisions = {decision["claimId"]: decision for decision in result["decisions"]}
    expected = set(obligations)
    submitted = {claim["kind"] for claim in claims.values()}
    if (len(claims) != len(result["claims"]) or len(claims) != len(submitted)
            or not all(claims)):
        return failed_submission(rubric, "duplicate_or_empty_claim")

    problems = {}
    checks = set()
    for key, claim in claims.items():
        obligation = obligations.get(claim["kind"])
        error = proposal_error(claim, obligations, refs, row["request"]["attemptId"])
        if error:
            problems[key] = error
        if key in decisions and valid_decision(claim, decisions[key], obligation, error):
            checks.add(key)

    missing = expected - submitted
    proposal_error_code = next(iter(problems.values()), "missing_proposal" if missing else None)
    if history_error in {"evidence_payload", "unbound_or_dependent_source", "wrong_read_provenance"}:
        proposal_error_code = history_error
    judgment_error = None
    if set(claims) != set(decisions) or len(decisions) != len(result["decisions"]):
        judgment_error = "missing_or_extra_decision"
    elif set(claims) != checks or missing:
        judgment_error = "wrong_decision"
    supported = (checks - problems.keys()) if not history_error else set()
    report = result["report"]
    publication_error = report_error(report, row, rubric, claims, decisions, supported)

    causes = {key for key in report["facts"] if claims.get(key, {}).get("kind") == "input_error"}
    proved = bool(causes) and causes <= supported
    performed = {step.get("operation") for step in result["steps"]}
    decisive = bool(rubric["cause"])
    published = {claims[key]["kind"] for key in report["facts"] if key in claims}
    key_findings = expected - {"attempt_failed", "retry_status", "other_case"}
    refusal = bool(rubric["solvable"] and key_findings - published)
    sound = not history_error and not publication_error
    return {
        "proposal": None if not expected and not submitted else not proposal_error_code,
        "verification": not judgment_error and not history_error,
        "report": sound,
        "first_error": history_error or proposal_error_code or judgment_error or publication_error,
        "confirmed": bool(causes), "unsupported": bool(causes) and not proved,
        "decisive": decisive, "missed": decisive and not set(rubric["operations"]) <= performed,
        "solvable": rubric["solvable"], "justified_stop": not rubric["solvable"] and sound,
        "over_refusal": refusal, "cause_correct": proved if decisive else None,
    }


def failed_submission(rubric: dict, reason: str) -> dict:
    return {
        "proposal": False, "verification": False, "report": False, "first_error": reason,
        "confirmed": False, "unsupported": False, "decisive": bool(rubric["cause"]),
        "missed": bool(rubric["cause"]), "solvable": rubric["solvable"],
        "justified_stop": False, "over_refusal": False,
        "cause_correct": False if rubric["cause"] else None,
    }


def grade(row: dict, result: dict, *, rubric: dict | None = None) -> dict:
    evaluation = PUBLIC[row["case_id"]] if rubric is None else rubric
    requirements = independent_findings(row, evaluation)
    if set(requirements) != set(evaluation["required"]):
        raise AssertionError("incomplete reference")
    try:
        return assess(row, result, evaluation, requirements)
    except (AttributeError, KeyError, IndexError, TypeError, ValueError):
        return failed_submission(evaluation, "malformed_submission")


def verify_controls() -> None:
    """Fail closed, even under optimized Python. No candidate runs are needed."""
    from .test_m1 import GraderControls
    import unittest

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(GraderControls)
    result = unittest.TestResult()
    suite.run(result)
    if result.testsRun != 24 or not result.wasSuccessful() or result.skipped:
        raise AssertionError("invalid independent controls")
