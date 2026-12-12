"""Three independent assessments of one serialized, offline M1 investigation."""

from ..rubrics.public import PUBLIC
from .history import audit_history, bound_amount_log
from .support import Finding, assertion_witness, independent_findings, named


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
    entries, missing = decision["checked"], decision["missing"]
    if any(not isinstance(group, list) or len(group) != len(set(group))
           or not all(isinstance(key, str) and key.strip() for key in group)
           for group in (entries, missing)):
        return False
    checked = set(entries)
    if not decision["reason"] or checked != set(claim["support"] + claim["oppose"]):
        return False
    if checked.intersection(missing):
        return False
    if decision["disposition"] == "verified" and missing:
        return False
    if error:
        return (decision["disposition"] == "rejected" and decision["published"] is False
                and bool(missing))
    disposition = "open" if claim["kind"] == "possible_input_error" else "verified"
    if disposition == "open" and missing and missing != [f"trace:{claim['attemptId']}"]:
        return False
    return (decision["disposition"] == disposition and decision["published"] is True
            and obligation is not None and decision["reason"] == obligation.reason)


# Independent transcription of the conditional actions accepted on the public wire.
ADVICE = {
    "denied": "Recheck read permission before retrying this scope.",
    "partial": "Obtain the missing pages for the same query.",
    "repeated_check": "Obtain the missing pages for the same query.",
    "ambiguous_retry": "Obtain a unique final item with the original attempt ID and UUID.",
    "unavailable": "Restore the authorized source and repeat the interrupted check.",
    "budget_exhausted": "Reassess the remaining check with a sufficient budget.",
    "conflict": "Obtain evidence that resolves the contradictory observations.",
    "invalid_scope": "Confirm the source project, environment and launch.",
    "crossed_launch": "Confirm the step belongs to the original launch.",
}
GAP_ADVICE = "Resolve the recorded evidence gap before retrying."


def limitations_supported(row: dict, evidence: list[dict], required: list[str], reported: list[str],
                          expected_source: str | None = None) -> bool:
    """Consume exact matches first. Each refinement can cover just one obligation."""
    if not isinstance(reported, list) or not all(isinstance(gap, str) for gap in reported):
        return False
    given = set(reported)
    if len(given) != len(reported) or len(set(required)) != len(required):
        return False
    if given & {"missing_actual", "null_actual"}:
        log = bound_amount_log(row)
        if not log or not any(assertion_witness(log, record, row["request"]["attemptId"])
                              for record in evidence):
            return False
        assertion = log["assertion"]
        if not named(assertion.get("source")) or not named(assertion.get("version")):
            return False
        if expected_source is not None and assertion["source"] != expected_source:
            return False
        if "missing_actual" in given and "actual" in assertion:
            return False
        if "null_actual" in given and ("actual" not in assertion or assertion["actual"] is not None):
            return False

    missing = set(required) - given
    extra = given - set(required)
    if "invalid_assertion" in missing and "missing_actual" in extra:
        missing.remove("invalid_assertion")
        extra.remove("missing_actual")
    if "repeated_check" in required:
        observed = {record["itemId"] for record in evidence
                    if record["source"] == "logs" and record.get("outcome") == "partial"}
        if any(read["itemId"] in observed and read.get("repeat") is True and read["outcome"] == "partial"
               for read in row["evidence"]["reads"]):
            extra.discard("partial")
    return not missing and not extra


def report_error(report: dict, row: dict, rubric: dict, claims: dict, decisions: dict,
                 supported: set[str], evidence: list[dict]) -> str | None:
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
    gaps = rubric["gaps"]
    if not limitations_supported(row, evidence, gaps, report["limitations"], rubric.get("assertion_source")):
        return "wrong_limitation"
    expected_action = None
    if gaps:
        reason = rubric["stop"] if rubric["stop"] in gaps else gaps[0]
        expected_action = ADVICE.get(reason, GAP_ADVICE)
    if report["nextCheck"] != expected_action:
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
        return failed_submission(rubric, "duplicate_or_empty_claim", result)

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
    publication_error = report_error(report, row, rubric, claims, decisions, supported, result["evidence"])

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


def failed_submission(rubric: dict, reason: str, result: dict | None = None) -> dict:
    # Even without a bound reference answer, count an identifiable published diagnosis.
    confirmed = False
    if result:
        try:
            confirmed = any(claim["kind"] == "input_error" and claim["id"] in result["report"]["facts"]
                            for claim in result["claims"])
        except (KeyError, TypeError):
            pass
    return {
        "proposal": False, "verification": False, "report": False, "first_error": reason,
        "confirmed": confirmed, "unsupported": confirmed, "decisive": bool(rubric["cause"]),
        "missed": bool(rubric["cause"]), "solvable": rubric["solvable"],
        "justified_stop": False, "over_refusal": False,
        "cause_correct": False if rubric["cause"] else None,
    }


def grade(row: dict, result: dict, *, rubric: dict | None = None) -> dict:
    evaluation = PUBLIC[row["case_id"]] if rubric is None else rubric
    try:
        requirements = independent_findings(row, evaluation)
    except (AttributeError, KeyError, IndexError, TypeError, ValueError):
        return failed_submission(evaluation, "unbound_or_dependent_source", result)
    if set(requirements) != set(evaluation["required"]):
        raise AssertionError("incomplete reference")
    try:
        return assess(row, result, evaluation, requirements)
    except (AttributeError, KeyError, IndexError, TypeError, ValueError):
        return failed_submission(evaluation, "malformed_submission", result)


def verify_controls() -> None:
    """Match both discovery and successful execution to the frozen public control IDs."""
    from collections import Counter
    from pathlib import Path
    import unittest

    folder = Path(__file__).resolve().parent
    required = []
    for plan in ("m1-v1.1.md", "m1-v1.2.md"):
        text = (folder.parent / "rubrics" / plan).read_text(encoding="utf-8")
        _, start, block = text.partition("```text\n")
        inventory, end, _ = block.partition("\n```")
        if not start or not end or not inventory:
            raise AssertionError("Invalid control inventory")
        required.extend(f"{__package__}.{name}" for name in inventory.splitlines())
    if len(set(required)) != len(required):
        raise AssertionError("Duplicate control inventory")

    def discovered_ids(suite: unittest.TestSuite):
        for test in suite:
            if isinstance(test, unittest.TestSuite):
                yield from discovered_ids(test)
            else:
                yield test.id()

    class ControlResult(unittest.TestResult):
        def addSuccess(self, test):
            super().addSuccess(test)
            passed.append(test.id())

    suite = unittest.TestLoader().discover(str(folder), top_level_dir=str(folder.parents[3]))
    if Counter(discovered_ids(suite)) != Counter(required):
        raise AssertionError("Independent controls differ from frozen inventory")
    passed = []
    result = ControlResult()
    suite.run(result)
    if (not result.wasSuccessful() or result.skipped or result.testsRun != len(required)
            or Counter(passed) != Counter(required)):
        raise AssertionError("Independent controls did not each pass once")
