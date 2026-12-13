"""Three independent assessments of one serialized, offline M1 investigation."""

from ..admission import utc
from ..rubrics.arithmetic import demonstrate
from ..rubrics.public import PUBLIC
from .history import audit_history, bound_amount_log, comparison_sources
from .support import (
    Finding, assertion_witness, calculation_owner_matches, calculation_request, independent_findings,
    log_targets, named,
)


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


def trace_snapshot_only(row: dict, result: dict, rubric: dict, physical: list | None) -> bool:
    """One unusable execution record explains the open mechanism on a valid comparison."""
    findings = set(rubric["required"])
    operations = ["items"] + ["logs"] * len(log_targets(row)) + ["reference", "trace"]
    if (not {"amount_difference", "reference_agreement"} <= findings or "input_error" in findings
            or rubric["operations"] != operations or rubric["cause"] or rubric["solvable"]
            or rubric["stop"] != "evidence_gap" or audit_history(row, result, rubric, physical)):
        return False
    # The history audit checks the actual step, its charge, references and payload.
    evidence = row["evidence"]
    batch = evidence["trace"]
    if batch["outcome"] != "ok" or len(batch["rows"]) != 1:
        return False
    event = bound_amount_log(row)
    assertion = event["assertion"]
    reference, = evidence["reference"]["rows"]
    trace, = batch["rows"]
    request = calculation_request(row)
    if (not calculation_owner_matches(trace, request)
            or not all(named(trace.get(k)) for k in ("id", "source", "version", "snapshot"))
            or trace["snapshot"] == assertion["snapshot"]
            or trace["source"] in {reference["source"], assertion["source"]}
            or trace["currency"] != assertion["currency"] or trace["rule"] != request["rule"]
            or utc(trace["time"]) > min(utc(request["cutoff"]), utc(evidence["capturedAt"]))):
        return False
    # Check for a second defect without ever treating this as an admissible proof of cause.
    try:
        demonstrate(assertion, reference, trace)
    except (KeyError, TypeError, ValueError):
        return False
    return True


def limitations_supported(row: dict, result: dict, rubric: dict, physical: list | None = None,
                          *, protected: bool = False) -> bool:
    """Consume exact matches first. Each refinement can cover just one obligation."""
    evidence, reported = result["evidence"], result["report"]["limitations"]
    required, expected_source = rubric["gaps"], rubric.get("assertion_source")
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
    if "invalid_snapshot" in given and "reference_agreement" in rubric["required"]:
        # An exact code still needs a real discrepancy on the execution input.
        event = bound_amount_log(row)
        trace = row["evidence"]["trace"]
        if (not event or trace["outcome"] != "ok" or len(trace["rows"]) != 1
                or trace["rows"][0].get("snapshot") == event["assertion"].get("snapshot")):
            return False
    if "invalid_assertion" in missing and "missing_actual" in extra:
        missing.remove("invalid_assertion")
        extra.remove("missing_actual")
    if missing in ({"invalid_trace"}, {"mechanism_unverified"}) and extra == {"invalid_snapshot"}:
        trace_duties = {"invalid_trace", "mechanism_unverified", "invalid_snapshot"}
        return len(trace_duties.intersection(required)) == 1 and trace_snapshot_only(
            row, result, rubric, physical,
        )
    if not protected and "repeated_check" in required:
        observed = {record["itemId"] for record in evidence
                    if record["source"] == "logs" and record.get("outcome") == "partial"}
        if any(read["itemId"] in observed and read.get("repeat") is True and read["outcome"] == "partial"
               for read in row["evidence"]["reads"]):
            extra.discard("partial")
    return not missing and not extra


def publication_error(report: dict, row: dict, rubric: dict, claims: dict, decisions: dict,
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
    return None


def correct_stop(row: dict, result: dict, rubric: dict, physical: list | None) -> bool:
    """An open comparison cannot skip or ignore an available decisive execution check."""
    if (result["report"].get("stopReason") != rubric["stop"]
            or result["steps"][-1].get("reason") != rubric["stop"]):
        return False
    if "possible_input_error" not in rubric["required"]:
        return True
    calls = [(s.get("operation"), s.get("itemId")) for s in result["steps"] if s["action"] == "run"]
    target = ("trace", row["request"]["attemptId"])
    if target not in calls or (physical is not None and target not in map(tuple, physical)):
        return False
    if not comparison_sources(row, mechanism=True):
        return True
    try:
        evidence = row["evidence"]
        demonstrate(bound_amount_log(row)["assertion"], evidence["reference"]["rows"][0],
                    evidence["trace"]["rows"][0])
    except (KeyError, TypeError, ValueError):
        return True
    return False


def expected_advice(rubric: dict) -> str | None:
    gaps = rubric["gaps"]
    if not gaps:
        return None
    reason = rubric["stop"] if rubric["stop"] in gaps else gaps[0]
    return ADVICE.get(reason, GAP_ADVICE)


def assess(row: dict, result: dict, rubric: dict, obligations: dict[str, Finding], *,
           physical: list | None, limitation_rule, diagnostics: bool) -> dict:
    """Keep all report checks observable even when an earlier one already failed."""
    history_error = audit_history(row, result, rubric, physical)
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
    finding_error = publication_error(report, row, rubric, claims, decisions, supported)
    report_checks = {
        "evidence_and_claims": not history_error and not finding_error and not judgment_error,
        "limitations": limitation_rule(row, result, rubric, physical),
        "stop": correct_stop(row, result, rubric, physical),
        "advice": "nextCheck" in report and report["nextCheck"] == expected_advice(rubric),
    }
    report_error = finding_error
    if not report_checks["stop"]:
        report_error = report_error or "wrong_stop"
    if not report_checks["limitations"]:
        report_error = report_error or "wrong_limitation"
    if not report_checks["advice"]:
        report_error = report_error or "wrong_next_check"

    causes = {key for key in report["facts"] if claims.get(key, {}).get("kind") == "input_error"}
    proved = bool(causes) and causes <= supported
    performed = {step.get("operation") for step in result["steps"]}
    decisive = bool(rubric["cause"])
    published = {claims[key]["kind"] for key in report["facts"] if key in claims}
    key_findings = expected - {"attempt_failed", "retry_status", "other_case"}
    refusal = bool(rubric["solvable"] and key_findings - published)
    sound = not history_error and not report_error
    return {
        "proposal": None if not expected and not submitted else not proposal_error_code,
        "verification": not judgment_error and not history_error,
        "report": sound,
        "first_error": history_error or proposal_error_code or judgment_error or report_error,
        **({"report_checks": report_checks} if diagnostics else {}),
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


def grade(row: dict, result: dict, *, rubric: dict | None = None, physical: list | None = None,
          limitation_rule=limitations_supported, diagnostics: bool = False) -> dict:
    evaluation = PUBLIC[row["case_id"]] if rubric is None else rubric
    try:
        requirements = independent_findings(row, evaluation)
    except (AttributeError, KeyError, IndexError, TypeError, ValueError):
        return failed_submission(evaluation, "unbound_or_dependent_source", result)
    if set(requirements) != set(evaluation["required"]):
        raise AssertionError("incomplete reference")
    try:
        return assess(row, result, evaluation, requirements, physical=physical,
                      limitation_rule=limitation_rule, diagnostics=diagnostics)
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
