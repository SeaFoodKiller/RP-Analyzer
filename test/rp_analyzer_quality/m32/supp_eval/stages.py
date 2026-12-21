"""Measure proposals separately from the authorized QA report using the original business rubric."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
import sys

from ..evaluation.admission import Record, digest, canonical, read, require
from ..evaluation.grade import FIELDS, align_input, check_facts, grader_hash, score
from ..evaluation.study import key
from .plan import HISTORICAL, MODEL, PACK, SCORES, TRIALS, save, sha


def fact_metrics(count: int, tp: int, fp: int, fn: int, extras: int, alarms: int) -> Record:
    return dict(count=count, tp=tp, fp=fp, fn=fn, f1=2 * tp / (2 * tp + fp + fn),
                supported=extras, critical=alarms)


def candidate(fact: Record, number: int) -> Record:
    """Keep offsets exactly as submitted. Substituting full lines would silently repair bad evidence."""
    values = [fact.get(field) for field in FIELDS]
    valid = all(value is None or isinstance(value, str) and "|" not in value for value in values)
    statement = "|".join(value or "" for value in values) if valid else ""
    spans = []
    for span in fact.get("evidence") or []:
        if not isinstance(span, dict):
            spans.append("invalid")
        else:
            spans.append(f"{span.get('ref')}:cp:{span.get('start')}-{span.get('end')}")
    return dict(kind=fact.get("role"), claim_id=f"observation:{number}",
                summary=statement, evidence_refs=spans)


def assess_candidates(facts: list[Record], visible: Record, reference: Record) -> tuple[Record, Record]:
    """Pre-publication attribution uses original log spans, with no rule citation requirement."""
    require(isinstance(facts, list), "unknown stage")
    claims = [candidate(fact, n) for n, fact in enumerate(facts)]
    checked = check_facts(dict(facts=claims), reference, align_input(visible, reference), None)
    mandatory = {f["id"] for f in reference["facts"] if f["category"] != "supported"}
    missed = mandatory - checked["hits"]
    errors = checked["errors"]
    false = {item for item, reason in errors if reason != "MISSING_TIME"}
    alarms = sum(reason not in {"WRONG_GAP", "MISSING_RULE", "UNPARSED", "MISSING_EVIDENCE", "MISSING_TIME"}
                 for _, reason in errors)
    metrics = fact_metrics(len(claims), len(checked["hits"]), len(false), len(missed),
                           len(checked["supported"]), alarms)
    details = dict(hits=sorted(checked["hits"]), missing=sorted(missed), errors=errors,
                   supported=sorted(checked["supported"]), duplicates=checked["duplicates"])
    return metrics, details


def report_metrics(readback: Record | None, diagnostic: Record, receipt: Record) -> Record:
    claims = readback["facts"] if readback else []
    count = sum(f["claim_id"].startswith("observation:") for f in claims)
    return fact_metrics(count, diagnostic["tp"], diagnostic["fp"], diagnostic["fn"],
                        len(diagnostic["supported"]), receipt["critical"])


def verify_historical_scores(root: Path, refs: Record, freeze: Record) -> tuple[list, dict]:
    """Compare every business field but retain original evaluation spans and timestamps."""
    directory = root / "proof/confirmation"
    scores = directory / "evaluation/scores.json"
    trials = directory / "trials.json"
    require(sha(scores) == SCORES and sha(trials) == TRIALS, "archived readback changed")
    old = {key(r): r for r in read(scores)}
    held = read(trials)
    require(len(held) == len(old) == 48 and {key(r) for r in held} == set(old), "missing original key")
    for trial in held:
        require(trial["arm"] in HISTORICAL, "unexpected legacy arm")
        result, _ = score(trial, refs[trial["example"]], freeze["pack"] if trial["arm"] == "B" else None)
        identity = {k for k in result if k not in ("start_ns", "end_ns", "steps")}
        require(all(result[k] == old[key(trial)][k] for k in identity), "old score divergence")
    return held, old


def stage_outcome(trial: Record, stages: Record, reference: Record,
                  pack: str, original: Record | None = None) -> tuple[Record, Record, Record]:
    """Keep full verified facts distinct from retained proposals in the model arms."""
    arm = trial["arm"]
    result, report_detail = score(trial, reference, pack if arm in PACK else None)
    if original is not None:
        require(arm in HISTORICAL and key(result) == key(original)
                and result["projection_sha256"] == original["projection_sha256"], "old projection drift")
        result = original
    metrics = {k: result[k] for k in ("example", "arm", "rep", "execution",
                                       "report_version", "projection_sha256")}
    metrics["final"] = report_metrics(trial["readback"], report_detail, result)
    details = dict(final=report_detail)
    for name in ("raw", "verified", "added", "combined"):
        facts = trial["pre_projection"] if name == "combined" else stages.get(name)
        if name == "added" and arm not in MODEL:
            metrics[name] = None
            continue
        require(facts is not None, f"missing {name} stage")
        metrics[name], details[name] = assess_candidates(facts, trial["visible"], reference)
    if arm in MODEL:
        details["model"] = model_transitions(stages) | opportunity_counts(details)
    return result, metrics, details


def opportunity_counts(details: Record) -> Record:
    """Distinguish a known, supported duplicate from a missing supported observation."""
    def uncovered(field: str) -> set[str]:
        return set(details["raw"][field]) - set(details["verified"][field])

    missed = uncovered("hits")
    optional = uncovered("supported")
    present = set(details["final"]["hits"])
    extra = set(details["final"]["supported"])
    return dict(raw_supported_already_reported=len(missed & present),
                raw_supported_not_reported=len(missed - present),
                raw_optional_already_reported=len(optional & extra),
                raw_optional_not_reported=len(optional - extra),
                raw_duplicates=details["raw"]["duplicates"])


def model_transitions(stages: Record) -> Record:
    """Use multiset differences so duplicate proposals cannot manufacture additional uptake."""
    def statements(stage: str) -> Counter:
        return Counter(canonical([f.get(k) for k in FIELDS]) for f in stages[stage])
    raw, verified, added = map(statements, ("raw", "verified", "added"))
    return dict(not_retained=sum((raw - verified).values()), verified_not_added=sum((verified - added).values()),
                transformed_at_verification=sum((verified - raw).values()),
                transformed_at_addition=sum((added - verified).values()))


def historical(root: Path, out: Path) -> None:
    frozen = read(root / "proof/evaluation/freeze.json")
    path = root / "private/evaluation/visible.final.json"
    require(sha(path) == frozen[path.name] and frozen["grader_sha256"] == grader_hash(),
            "old grading drift")
    trials, old = verify_historical_scores(root, read(path), frozen)
    save(out, dict(reproduced=len(trials), exact_grades=len(old), preserved_timestamps=True,
                   grader=grader_hash(), trials=TRIALS, scores=SCORES,
                   required=["A", "B"], grade_identity=digest(canonical(sorted(x["execution"] for x in trials)))))


if __name__ == "__main__":
    historical(*map(Path, sys.argv[1:]))
