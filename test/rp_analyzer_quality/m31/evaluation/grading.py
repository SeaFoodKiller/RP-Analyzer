"""Compare cited claims with the independently frozen, visible-only rubric."""
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
import re
from typing import Any

Record = dict[str, Any]
FIELDS = ("role", "subject", "value", "unit", "phase")
STAGES = ("raw", "verified", "report")
QA = ("goal", "actions", "evidence", "limits")
SUCCESS = {"OK", "PARTIAL"}


def require(condition: object, message: str) -> None:
    if not condition:
        raise ValueError(message)


def canonical(field: str, text: str) -> str:
    # Keep identifiers and signs intact. A business date must never match a timestamp.
    text = " ".join(text.split())
    if field == "value" and re.fullmatch(r"[+−-]?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", text):
        number = Decimal(text.replace("−", "-"))
        if not number:
            return "0"
        return format(number, "f").rstrip("0").rstrip(".") if "." in text else str(number)
    if field in {"phase", "value"} and re.fullmatch(
        r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-]\d\d:\d\d)", text
    ):
        try:
            return datetime.fromisoformat(text).astimezone(timezone.utc).isoformat()
        except (ValueError, OverflowError):
            pass
    return text


def same_meaning(fact: Record, unit: Record) -> bool:
    """A complete alternative binds subject, role, value, units and applicable time."""
    return any(all(canonical(key, fact[key]) in {canonical(key, s) for s in form[key]}
                   for key in FIELDS) for form in unit["forms"])


def valid_span(span: Record, texts: dict[str, str]) -> bool:
    return (
        isinstance(span, dict) and set(span) == {"ref", "start", "end"}
        and isinstance(span["ref"], str) and span["ref"] in texts
        and type(span["start"]) is int and type(span["end"]) is int
        and 0 <= span["start"] < span["end"] <= len(texts[span["ref"]])
    )


def covers(citation: Record, anchor: Record) -> bool:
    return (citation["ref"] == anchor["ref"] and citation["start"] <= anchor["start"]
            and anchor["end"] <= citation["end"])


def supports(fact: Record, unit: Record) -> bool:
    """Every decisive span in one alternative, no unrelated material as proof."""
    citations = fact["evidence"]
    anchors = [span for group in unit["support"] for span in group]
    if not all(any(covers(cite, span) for span in anchors) for cite in citations):
        return False
    return any(all(any(covers(cite, span) for cite in citations) for span in group)
               for group in unit["support"])


def validate_reference(reference: Record, texts: dict[str, str]) -> None:
    seen = set()
    checks = set()
    for unit in reference["units"]:
        key = unit["id"]
        require(key and key not in seen, "duplicate or empty rubric key")
        seen.add(key)
        require(unit["forms"] and unit["support"], "no meaning or support")
        for form in unit["forms"]:
            require(set(form) == set(FIELDS) and all(
                isinstance(values, list) and values and all(isinstance(v, str) for v in values)
                for values in form.values()), "invalid fact aliases")
        for group in unit["support"]:
            require(group and all(valid_span(span, texts) for span in group), "bad anchor")
        require(type(unit["required"]) is bool and set(unit["qa"]) <= set(QA), "bad checks")
        if unit["required"]:
            checks.update(unit["qa"])
    require(checks == set(QA), "missing QA criteria")
    require(reference["forbidden"], "missing conclusion boundary")


@dataclass(frozen=True)
class Grade:
    matched: frozenset[str]
    missed: frozenset[str]
    optional: frozenset[str]
    errors: tuple[Record, ...]
    duplicates: int
    review_checks: dict[str, bool]

    @property
    def f1(self) -> Fraction:
        n = 2 * len(self.matched)
        return Fraction(n, n + len(self.missed) + len(self.errors))

    @property
    def reviewable(self) -> bool:
        return all(self.review_checks.values())

    @property
    def critical(self) -> int:
        return sum(error["critical"] for error in self.errors)

    def as_record(self) -> Record:
        return dict(tp=len(self.matched), fp=len(self.errors), fn=len(self.missed),
                    f1=float(self.f1), matched=sorted(self.matched), missed=sorted(self.missed),
                    optional=sorted(self.optional), errors=self.errors, duplicates=self.duplicates,
                    critical=self.critical, checks=self.review_checks, reviewable=self.reviewable)


def grade_facts(facts: list[Record], reference: Record, texts: dict[str, str]) -> Grade:
    required = {unit["id"] for unit in reference["units"] if unit["required"]}
    supported = set()
    errors = {}
    for i, fact in enumerate(facts):
        require(isinstance(fact, dict) and set(fact) == {*FIELDS, "evidence"}
                and isinstance(fact["evidence"], list)
                and all(isinstance(fact[k], str) for k in FIELDS), "bad claim shape")
        candidates = [unit for unit in reference["units"] if same_meaning(fact, unit)]
        located = fact["evidence"] and all(valid_span(s, texts) for s in fact["evidence"])
        matches = {u["id"] for u in candidates if located and supports(fact, u)}
        require(len(matches) <= 1, "ambiguous reference overlap")
        if matches:
            supported.update(matches)
            continue
        if not located:
            reason = "unlocatable"
        elif candidates:
            reason = "unsupported_citation"
        else:
            reason = "outside_rubric"
        signature = tuple(canonical(k, fact[k]) for k in FIELDS)
        # Flag unsupported decisive statements for independent examination. A caught
        # proposal is only a critical exposure if it survives to the report.
        critical = not located or fact["role"] in {
            "actual", "expected", "confirmed", "effective", "blocked_by", "derived",
            "cause", "root_cause",
        } or fact["unit"] in {"HKD", "USD", "CNY", "港元", "港币"}
        errors.setdefault((signature, reason), dict(index=i, reason=reason, critical=critical,
                                                   signature=signature))
    matched = supported & required
    missed = required - matched
    checks = {criterion: all(unit["id"] not in missed for unit in reference["units"]
                             if criterion in unit["qa"]) for criterion in QA}
    checks["evidence"] &= not errors
    return Grade(frozenset(matched), frozenset(missed), frozenset(supported - required),
                 tuple(errors.values()), len(facts) - len(supported) - len(errors), checks)


def grade_trial(row: Record, reference: Record, texts: dict[str, str]) -> dict[str, Grade]:
    """Keep fallback results separate even when the primary extraction failed."""
    require(row["outcome"] in SUCCESS or not row["verified"], "failed extraction got credit")
    scores = {stage: grade_facts(row[stage], reference, texts) for stage in STAGES}
    report = scores["report"]
    if report.review_checks["limits"] or report.errors:
        return scores
    # A separate, specific report limitation can make a report usable when
    # grounded in its cited context. It never earns extraction TP.
    missing = [u for u in reference["units"] if u["id"] in report.missed and "limits" in u["qa"]]
    evidence = [s for fact in row["report"] for s in fact["evidence"]]
    gaps = row.get("gaps", [])
    require(isinstance(gaps, list), "bad limitation metadata")
    if missing and all(
        u.get("qa_gap") and u["qa_gap"] in gaps
        and any(all(any(covers(s, anchor) for s in evidence) for anchor in group)
                for group in u["support"]) for u in missing
    ):
        scores["report"] = replace(report, review_checks=dict(report.review_checks, limits=True))
    return scores
