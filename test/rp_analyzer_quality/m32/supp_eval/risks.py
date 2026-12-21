"""Track the existing open engineering risks. These diagnostics do not revise CODE or issue status."""

from collections import Counter

from ..evaluation.admission import Record
from ..evaluation.grade import fields


def open_issues(trial: Record, reference: Record, detail: Record) -> dict:
    report = trial["readback"]
    if not report:
        return {"absent": 1}
    cases = Counter()
    facts = [fields(c["summary"]) for c in report["facts"] if c["claim_id"].startswith("observation:")]
    expected = [fields(f["aliases"][0]) for f in reference["facts"]]
    if any(f[2] == "expired" and f[1] == "observed" for f in expected):
        cases["expiry_examples"] += 1
        cases["F03_confirmation_after_expiry"] += "receiving_confirmation" in report["limitations"]
        cases["D04_expiry_labeled_actual"] += any(f[1:3] == ("actual", "expired") for f in facts)
    cases["F04_missing_time"] += sum(reason == "MISSING_TIME" for _, reason in detail["errors"])
    for f in expected:
        subject, role, value = f[:3]
        if role == "actual" and value in {"accepted", "rejected"} and any(
                s[:3] == (subject, "gap", "receiving_confirmation") for s in expected):
            cases["terminal_without_receipt_examples"] += 1
            cases["D04_missing_receipt_gap"] += not any(
                row[:3] == (subject, "gap", "receiving_confirmation") for row in facts)
        if value in ("cancelled", "suspended") and role in ("observed", "actual"):
            cases[f"D05_missing_{role}_{value}"] += not any(row[:3] == f[:3] for row in facts)
    cases["business_date_present"] += "day" in detail["supported"]
    return dict(cases)
