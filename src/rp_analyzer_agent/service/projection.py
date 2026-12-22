"""Disclose only the claims the core explicitly published for this attempt."""

from rp_analyzer_agent.adapters.reportportal.access import instant
from rp_analyzer_agent.recovery.database import Stop, digest, ensure
from .config import Project
from .messages import Claim, Report
from .operations import Refusal

SUMMARIES = {
    "attempt_failed": "The original attempt failed.",
    "other_case": "A different case is outside the selected attempt.",
    "logs_empty": "The complete log query for the original attempt returned no entries.",
    "status_mismatch": "The recorded assertion differs from its expected status.",
    "amount_difference": "The recorded amounts differ.",
    "reference_agreement": "The observation agrees with the reference calculation.",
    "possible_input_error": "An incorrect expected value remains a possibility.",
    "input_error": "The trace establishes an incorrect input.",
}


def claims(result: dict, group: str) -> list[Claim]:
    projected = []
    for key in result["report"][group]:
        claim, = [c for c in result["claims"] if c["id"] == key]
        decision, = [d for d in result["decisions"] if d["claimId"] == key]
        refs = claim["support"] + claim["oppose"]
        ensure(decision["published"] is True and not decision["missing"] and decision["checked"] == refs
               and decision["disposition"] == ("verified" if group == "facts" else "open")
               and claim["kind"] == key and claim["attemptId"] == result["report"]["attemptId"]
               and len(set(refs)) == len(refs))
        if key == "retry_status":
            value = claim["values"]["status"].lower()
            ensure(value in ("passed", "failed", "skipped", "interrupted", "cancelled"))
            summary = f"The linked retry {value}."
        else:
            summary = SUMMARIES[key]
        projected.append(Claim(claim_id=key, kind=key, summary=summary, evidence_refs=refs))
    return projected


def read_report(db, row: dict, project: Project) -> Report:
    from .worker import authorize_view

    if row["state"] != "committed":
        pending = row["state"] in ("ready", "running", "recovering")
        raise Refusal(409, "REPORT_PENDING" if pending else "NO_REPORT")
    ids = row["job"], row["revision"]
    saved = db.execute("SELECT * FROM reports WHERE job=%s AND revision=%s", ids).fetchone()
    ensure(saved and saved["execution"] == row["execution"] and saved["generation"] == row["generation"])
    result, report_id = saved["result"], saved["report_id"]
    ensure(saved["checksum"] == digest([*ids, row["spec"], row["snapshot"], report_id, result]))
    report = result["report"]
    ensure(report["attemptId"] == row["failed_item_id"] and result["request"]["launchId"] == row["launch_id"]
           and result["request"]["project"] == project.rp_project
           and instant(report["cutoff"]) == instant(row["target"]["cutoff"]))
    try:
        authorize_view(db, row, project)
    except Stop as error:
        if str(error) == "denied":
            raise Refusal(403, "FORBIDDEN") from None
        raise
    return render_saved(row, project, saved)


def render_saved(row: dict, project: Project, saved: dict) -> Report:
    """Pure serialization after the binding, checksum and membership checks."""
    ids = row["job"], row["revision"]
    result, report_id = saved["result"], saved["report_id"]
    report = result["report"]
    business = result.get("business")
    facts = claims(result, "facts")
    hypotheses = claims(result, "hypotheses")
    limitations = list(report["limitations"])
    advice = report["nextCheck"]
    if business:
        facts.extend(Claim.model_validate(fact) for fact in business["facts"])
        if "hypotheses" in business:
            hypotheses.extend(Claim.model_validate(item) for item in business["hypotheses"])
        limitations += business["omissions"] + [gap.replace(" ", "_") for gap in business["gaps"]]
        if business["coverage"] != "complete":
            limitations.append("incomplete_context")
        if business["fallback"]:
            limitations.append("model_fallback")
        if business["reason"]:
            limitations.append(business["reason"])
        if business["next_check"]:
            advice = " ".join(business["next_check"])
            if len(advice) > 512:
                advice = business["next_check"][0]
                limitations.append("additional_checks_required")
    outcome = report["stopReason"].upper()
    if (
        getattr(project, "environment", None) == "m32r"
        and business
        and outcome == "COMPLETE"
        and isinstance(business.get("outcome"), str)
    ):
        outcome = business["outcome"]
    return Report(investigation_id=ids[0], revision=ids[1], project=project.project, report_id=report_id,
                  launch_id=row["launch_id"], failed_item_id=row["failed_item_id"],
                  cutoff=instant(report["cutoff"]), committed_at=saved["committed_at"],
                  outcome=outcome, facts=facts,
                  hypotheses=hypotheses, limitations=list(dict.fromkeys(limitations)),
                  next_check=advice)
