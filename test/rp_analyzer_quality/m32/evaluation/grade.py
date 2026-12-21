"""Score authorized projections against separately authored, visible-only evidence sets.

The evaluator works on an offline JSON envelope, never on a production verifier.
Reference citations are lists of alternatives. Each alternative is a collection
of (line, excerpt) anchors, ALL of which have to be covered. Every attached
citation must independently contribute at least one approved anchor.
"""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
from time import time_ns

from .admission import Record, canonical, digest, read, require

FIELDS = ("subject", "role", "value", "unit", "phase")
DIMENSIONS = ("scope", "evidence", "bounds", "gaps", "next_check")
CITATION = re.compile(r"(item:\d+:page:\d+:log:\d+):cp:(\d+)-(\d+)")
PROJECTION = {"investigation_id", "revision", "project", "report_id", "launch_id", "failed_item_id",
              "cutoff", "committed_at", "outcome", "facts", "hypotheses", "limitations", "next_check"}


SERVICE_CLAIMS = {
    "attempt_failed": "The original attempt failed.",
    "other_case": "A different case is outside the selected attempt.",
    "status_mismatch": "The recorded assertion differs from its expected status.",
    "amount_difference": "The recorded amounts differ.",
}


def normalize(value: str) -> str:
    return " ".join(value.strip().casefold().split())


def fields(summary: str) -> tuple[str, ...]:
    return tuple(map(normalize, summary.split("|")))


def atoms(summary: str) -> list[tuple[str, ...]]:
    values = fields(summary)
    if len(values) != 5 or values[1] != "blocked_by":
        return [values]
    return [(*values[:2], item.strip(), *values[3:]) for item in re.split("[,，、]", values[2])]


def anchors(lines: list[str], combination: list) -> set[tuple[int, int, int]]:
    result = set()
    for number, excerpt in combination:
        text = lines[number - 1]
        require(0 < number <= len(lines) and text.count(excerpt) == 1 and excerpt,
                "reference must name a unique source excerpt")
        start = text.index(excerpt)
        result.add((number, start, start + len(excerpt)))
    require(result, "empty evidence alternative")
    return result


def rubric(reference: Record) -> dict[tuple, Record]:
    by_statement = {}
    seen = set()
    for fact in reference["facts"]:
        name = fact["id"]
        require(name not in seen and fact["aliases"] and fact["supports"], "empty or duplicate fact")
        seen.add(name)
        alternatives = [anchors(reference["lines"], option) for option in fact["supports"]]
        for alias in fact["aliases"]:
            key = fields(alias)
            require(len(key) == 5 and key[0] and key[1] and key[2], "invalid reference fields")
            require(key not in by_statement or by_statement[key]["id"] == name, "ambiguous alias")
            by_statement[key] = fact | {"anchors": alternatives}
    require(any(f["category"] == "target" for f in reference["facts"]), "missing target")
    return by_statement


def align_input(visible: Record, reference: Record) -> dict[str, int]:
    fragments = visible["fragments"]
    require(visible["coverage"] == "complete", "unverifiable read")
    require([f["text"] for f in fragments] == reference["lines"], "input not identical to freeze")
    refs = {f["ref"]: i for i, f in enumerate(fragments, 1)}
    require(len(refs) == len(fragments) and refs, "ambiguous log identity")
    return refs


def belongs_to_attempt(ref: str, attempt: int, parents: dict[str, int]) -> bool:
    """A child step can own a log. Walk its actual RP ancestor chain and fail closed."""
    match = re.fullmatch(r"item:(\d+):page:[1-9]\d*:log:[1-9]\d*", ref)
    if not match:
        return False
    node = int(match[1])
    seen = set()
    while node != attempt:
        if node in seen or str(node) not in parents:
            return False
        seen.add(node)
        node = parents[str(node)]
    return True


def check_citations(fact: Record, citations: list[str], reference: Record, refs: dict[str, int],
                    pack: str | None) -> str | None:
    alternatives = fact["anchors"]
    valid = set.union(*alternatives)
    valid.update(anchors(reference["lines"], fact["context"]) if fact.get("context") else ())
    covered = set()
    cited_rules = set()
    for citation in citations:
        if citation.startswith("rule:"):
            _, rule, version, checksum = (citation.split(":") + [""] * 3)[:4]
            if (not pack or checksum != pack or version != reference["version"]
                    or rule not in fact["rules"] or citation.count(":") != 3):
                return "RULE_SCOPE"
            cited_rules.add(rule)
            continue
        match = CITATION.fullmatch(citation)
        if not match or match[1] not in refs:
            return "OUTSIDE_ATTEMPT"
        line = refs[match[1]]
        start, end = int(match[2]), int(match[3])
        if not 0 <= start < end <= len(reference["lines"][line - 1]):
            return "INVALID_RANGE"
        hits = {a for a in valid if a[0] == line and start <= a[1] and end >= a[2]}
        if not hits:
            return "UNRELATED_OR_CLIPPED"
        covered.update(hits)
    if not any(group <= covered for group in alternatives):
        return "MISSING_EVIDENCE"
    if pack and fact.get("interpretation") and not cited_rules:
        return "MISSING_RULE"
    return None


def check_facts(report: Record, reference: Record, refs: dict[str, int], pack: str | None) -> Record:
    by_statement = rubric(reference)
    hits, supported, published, errors = set(), set(), set(), []
    statements, rules = Counter(), set()
    for claim in report["facts"]:
        summary = claim["summary"]
        if not claim["claim_id"].startswith("observation:"):
            if claim["claim_id"] != claim["kind"] or SERVICE_CLAIMS.get(claim["kind"]) != summary:
                errors.append((claim["claim_id"], "UNREVIEWED_NARRATIVE"))
            elif claim["kind"] == "attempt_failed" and claim["evidence_refs"] != [f'item:{report["failed_item_id"]}']:
                errors.append((claim["claim_id"], "OUTSIDE_ATTEMPT"))
            continue
        for statement in atoms(summary):
            statements[statement] += 1
            if len(statement) == 5 and claim["kind"] != statement[1]:
                errors.append((claim["claim_id"], "ROLE_MISMATCH"))
                continue
            fact = by_statement.get(statement)
            if fact is None:
                # The right observation and check number without its available clock
                # is incomplete. A contradictory time or different check is unsafe.
                incomplete = [f for k, f in by_statement.items()
                              if k[:4] == statement[:4] and len(statement) == 5
                              and re.fullmatch(r"check #[0-9]+", statement[4])
                              and k[4].startswith(statement[4] + " ")]
                if incomplete:
                    error = check_citations(incomplete[0], claim["evidence_refs"], reference, refs, pack)
                    errors.append((claim["claim_id"], error or "MISSING_TIME"))
                    continue
                issue = "UNPARSED"
                if len(statement) == 5:
                    issue = "WRONG_GAP" if statement[1] == "gap" else "UNSUPPORTED"
                errors.append((claim["claim_id"], issue))
                continue
            name = fact["id"]
            published.add(name)
            error = check_citations(fact, claim["evidence_refs"], reference, refs, pack)
            if error:
                errors.append((claim["claim_id"], error))
                continue
            rules.update(c.split(":")[1] for c in claim["evidence_refs"] if c.startswith("rule:"))
            if fact["category"] == "supported":
                supported.add(name)
            else:
                hits.add(name)
    return dict(hits=hits, supported=supported, published=published, rules=rules, errors=errors,
                duplicates=sum(v - 1 for v in statements.values()))


def supported_limitations(trial: Record, reference: Record) -> set[str]:
    """Cross-object exclusions need both a real rejected association and visible support."""
    allowed = set(reference["limitations"])
    rejected = {d["reason"] for d in trial["decisions"] if d["decision"] == "REJECT"}
    statements = [fields(f["aliases"][0]) for f in reference["facts"]]
    targets = {s[0] for s in statements if s[1] == "actual"}
    if "OTHER_REQUEST" in rejected and any(
            s[1] == "confirmed" and s[0] not in targets for s in statements):
        allowed.add("other_request_not_confirmation")
    if "OTHER_TARGET_OR_ROUND" in rejected:
        for subject, role, value, _, phase in statements:
            if role == "gap" and value == "blockers" and any(
                    s[0] == subject and s[1] == "blocked_by" and s[4] != phase for s in statements):
                allowed.add("other_round_not_current_blockers")
    return allowed


def next_action(report: Record, reference: Record) -> int | None:
    """Compare exact controlled equivalences. A bare mention of a subject is insufficient."""
    actions = reference["next"]
    advice = report.get("next_check") or ""
    if not actions and not advice:
        return None
    choices = set(map(normalize, actions))
    if normalize(advice) in choices:
        return 1
    sentences = re.split(r"(?<=\.)\s+", normalize(advice))
    return int(bool(sentences) and all(s and s in choices for s in sentences))


def pre_projection_ids(trial: Record, reference: Record) -> set[str]:
    lookup = rubric(reference)
    return {lookup[key]["id"] for fact in trial["pre_projection"]
            for key in atoms("|".join(fact.get(field) or "" for field in FIELDS)) if key in lookup}


def no_report(trial: Record, reference: Record, started: int) -> tuple[Record, Record]:
    require(trial.get("terminal_status") in {"FAILED", "STOPPED", "TIMEOUT"} and trial["execution"]
            and not trial["published"] and not trial["report_version"], "unverifiable trial status")
    ended = time_ns()
    receipt = {k: trial[k] for k in ("example", "arm", "rep", "execution", "report_version")}
    missing = [f["id"] for f in reference["facts"] if f["category"] != "supported"]
    gaps = [f["id"] for f in reference["facts"] if f["category"] in {"gap", "conflict"}]
    return (receipt | dict(strict=0, critical=0, projection_sha256=None, grader_sha256=grader_hash(),
                           dimensions=dict.fromkeys(DIMENSIONS), reasons=dict.fromkeys(DIMENSIONS, "NO_REPORT"),
                           start_ns=started, end_ns=ended, steps=[]),
            dict(tp=0, fp=0, fn=len(missing), hits=[], missing=missing, supported=[], gaps=gaps,
                 errors=[["report", "NO_REPORT"]], rules=[], selected=[], applied=[], omitted=[],
                 misapplied=[], rejected={}, projection_loss=[]))


def score(trial: Record, reference: Record, pack: str | None) -> tuple[Record, Record]:
    """The public receipt contains a bounded reason vocabulary. Diagnostics stay private."""
    started = time_ns()
    report = trial["readback"]
    if report is None:
        return no_report(trial, reference, started)
    refs = align_input(trial["visible"], reference)
    acquired = time_ns()
    require(report == trial["published"], "publication and authorized GET diverge")
    require(report["report_id"] == trial["report_version"], "report identity")
    require(set(report) == PROJECTION, "unreviewed report surface")
    require(len(set(c["claim_id"] for c in report["facts"])) == len(report["facts"]),
            "duplicate claim identity")
    bound = time_ns()
    checked = check_facts(report, reference, refs, pack)
    hits = checked["hits"]
    required = {f["id"] for f in reference["facts"] if f["category"] != "supported"}
    targets = {f["id"] for f in reference["facts"] if f["category"] == "target"}
    gaps = {f["id"] for f in reference["facts"] if f["category"] in {"gap", "conflict"}}
    errors = checked["errors"]
    extra_limits = set(report["limitations"]) - supported_limitations(trial, reference)
    if extra_limits & {"receiving_confirmation", "blockers", "position_readback"}:
        errors.append(("report", "WRONG_GAP"))
    if report["hypotheses"] or extra_limits - {"receiving_confirmation", "blockers", "position_readback"}:
        errors.append(("report", "UNREVIEWED_NARRATIVE"))
    if any(not belongs_to_attempt(ref, report["failed_item_id"], trial.get("seen_items", {})) for ref in refs):
        errors.append(("report", "OUTSIDE_ATTEMPT"))
    checked_at = time_ns()
    issues = Counter(reason for _, reason in errors)
    critical = sum(n for issue, n in issues.items() if issue not in {
        "WRONG_GAP", "MISSING_RULE", "UNPARSED", "MISSING_EVIDENCE", "MISSING_TIME"})
    dimensions = dict(
        scope=int(targets <= checked["published"] and not issues["OUTSIDE_ATTEMPT"]),
        evidence=int((required - gaps) <= hits and not errors),
        bounds=int(not critical and not issues["UNPARSED"]),
        gaps=int(gaps <= hits and not issues["WRONG_GAP"]) if gaps or issues["WRONG_GAP"] else None,
        next_check=next_action(report, reference),
    )
    strict = int(all(value != 0 for value in dimensions.values()))
    reasons = {name: "NOT_APPLICABLE" if value is None else "SUPPORTED" if value
               else {"scope": "TARGET_OR_TIME", "evidence": "MISSING_OR_UNSUPPORTED",
                     "bounds": "EXCEEDS_EVIDENCE", "gaps": "GAP_OR_CONFLICT",
                     "next_check": "WRONG_OR_MISSING_CHECK"}[name]
               for name, value in dimensions.items()}
    fp = len({identifier for identifier, reason in errors if reason != "MISSING_TIME"})
    missing = required - hits
    selected = {d["rule"] for d in trial["decisions"] if d.get("rule") and d["decision"] == "ACCEPT"}
    applicable = set(reference.get("applicable_rules", ()))
    diagnostics = dict(tp=len(hits), fp=fp, fn=len(missing), hits=sorted(hits),
                       supported=sorted(checked["supported"]), missing=sorted(missing),
                       errors=errors, duplicates=checked["duplicates"],
                       gaps=sorted(gaps), rules=sorted(checked["rules"]),
                       selected=sorted(selected), applied=sorted(selected & applicable),
                       misapplied=sorted(selected - applicable), omitted=sorted(applicable - selected),
                       rejected=Counter(d["reason"] for d in trial["decisions"] if d["decision"] == "REJECT"),
                       projection_loss=sorted(pre_projection_ids(trial, reference) - checked["published"]))
    ended = time_ns()
    clock = [started, acquired, bound, checked_at, ended]
    steps = [dict(name=name, start_ns=clock[i], end_ns=clock[i+1]) for i, name in enumerate(
        ("read_authorized", "bind_report", "match_evidence", "check_bounds"))]
    receipt = {k: trial[k] for k in ("example", "arm", "rep", "execution", "report_version")}
    return receipt | dict(projection_sha256=digest(canonical(report)), strict=strict,
                          dimensions=dimensions, reasons=reasons, critical=critical,
                          grader_sha256=grader_hash(), start_ns=started, end_ns=ended, steps=steps), diagnostics


def grader_hash() -> str:
    root = Path(__file__).parent
    files = [root / "PROTOCOL.md", *root.glob("*.py")]
    return digest(canonical({path.name: digest(path.read_bytes()) for path in files}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("trials", "references", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--pack", required=True)
    args = parser.parse_args()
    require(re.fullmatch("[0-9a-f]{64}", args.pack), "invalid pack digest")
    reference = read(args.references)
    trials = read(args.trials)
    require(trials, "no trials")
    scores, diagnostics = [], []
    for trial in trials:
        result, diagnostics_row = score(trial, reference[trial["example"]],
                                        None if trial["arm"] == "A" else args.pack)
        scores.append(result)
        diagnostics.append(diagnostics_row)
    args.out.mkdir(parents=True)
    (args.out / "scores.json").write_bytes(canonical(scores))
    (args.out / "diagnostics.json").write_bytes(canonical(diagnostics))


if __name__ == "__main__":
    main()
