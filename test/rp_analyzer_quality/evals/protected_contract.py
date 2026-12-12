"""Independent protected admission. A historical assignment cannot authorize a reassessment."""

from hashlib import sha256
import json
from pathlib import Path

from .admission import DEV_SHA, RULE, admit_protected, utc
from .graders.history import independent_sources
from .graders.m1 import grade
from .graders.support import assertion_witness, bound_amount_log, independent_findings, log_targets
from .ledger import planned_keys
from .offline import LOCK, ROOT, digest
from .readiness import DataError, require

PLAN_ID = "M1-CLOSE-01-P"
VERSION = "P.1"
FREEZE = ROOT / "docs/evaluation/M1_CLOSURE_PLAN.md"
T0 = "27dd3187811b74b7c1696270825fe55cd37a62cad7676056d6988e1b5e56a368"
SCOPE = {
    "suite": PLAN_ID, "version": VERSION, "split": "protected", "profile": "m1.v1",
    "population": "unchanged-v1", "arm": "deterministic", "repetitions": [1, 2],
    "cases": 4, "executions": 1, "models": 0, "external_calls": 0,
    "limits": {"actions": 8, "reads": 16, "seconds": 30},
}
P2 = SCOPE | {"suite": "M1-CLOSE-02-P.2", "version": "P.2"}
PROTOCOLS = {VERSION: SCOPE, "P.2": P2}
P2_FREEZE = ROOT / "docs/evaluation/M1_CLOSE_02_INDEPENDENT.md"
# Only the committed T0 prefix is normative. Later results are appended below it.
P2_T0_BYTES = 5154
P2_T0 = "1dd2eab2fa6b7f5c7933b9d8e603eeb6c82225e4e8bfd3764f9128b7f29ee438"


def evaluator_digest() -> str:
    """Commit the evaluator entry points, support logic and all rubric files by relative name."""
    directory = Path(__file__).resolve().parent
    files = [p for pattern in ("*.py", "graders/*.py", "rubrics/*.py", "rubrics/*.md")
             for p in directory.glob(pattern)]
    entries = {p.relative_to(directory).as_posix(): digest(p) for p in files}
    return sha256(json.dumps(entries, sort_keys=True).encode()).hexdigest()


def contract_pins(candidate: str, wheel: str, protocol: str = VERSION) -> dict:
    require(digest(FREEZE) == T0, "changed closure contract")
    require(protocol in PROTOCOLS, "unknown protected protocol")
    contract = T0
    if protocol == "P.2":
        contract = sha256(P2_FREEZE.read_bytes()[:P2_T0_BYTES]).hexdigest()
        require(contract == P2_T0, "changed adjudication")
    return dict(candidate=candidate, wheel=wheel, lock=digest(LOCK),
                grader=evaluator_digest(), contract=contract, public_inputs=DEV_SHA)


def strict_json(raw: bytes) -> dict | list:
    def distinct(pairs):
        record = dict(pairs)
        require(len(pairs) == len(record), "duplicate field")
        return record

    return json.loads(raw, object_pairs_hook=distinct)


def same_record(observed: object, expected: object) -> bool:
    """JSON booleans and floats are not integer trial numbers or explicit counts."""
    return json.dumps(observed, sort_keys=True) == json.dumps(expected, sort_keys=True)


def evidence_pattern(row: dict) -> str:
    """Compare evidence structure after stripping labels, identifiers and incidental text.

    Preserve relationships such as whether an event is timely and whether two
    source inputs agree. The independent reviewer must also compare meaning.
    """
    evidence, request = row["evidence"], row["request"]
    cutoff = utc(request["cutoff"])
    items = evidence["items"]
    roles = {item["id"]: ("original" if item["id"] == request["attemptId"]
                          else "child" if item.get("parent") == request["attemptId"]
                          else "retry" if item.get("retries") else "other") for item in items}
    topology = sorted((roles[i["id"]], i.get("status"), i.get("launchId") == request["launchId"],
                       "launchId" in i, len(i.get("retries", []))) for i in items)
    reads = []
    for query in evidence["reads"]:
        events = []
        for entry in query["logs"]:
            assertion = entry.get("assertion", {})
            timing = ("absent" if not entry.get("time") else
                      "late" if utc(entry["time"]) > cutoff else "visible")
            value = ("missing" if "actual" not in assertion else
                     "null" if assertion["actual"] is None else "present")
            events.append((timing, bool(assertion), value))
        reads.append((roles[query["itemId"]], query["outcome"], sorted(events)))
    comparisons = []
    if request.get("rule") == RULE:
        reference = evidence["reference"]
        trace = evidence["trace"]
        comparisons = [reference["outcome"], len(reference["rows"]), trace["outcome"]]
        for entry in trace["rows"]:
            comparisons.append([entry.get("side")] + [
                entry.get(field) == reference["rows"][0].get(field)
                for field in ("quantity", "unit", "snapshot", "currency")
            ])
    return json.dumps([topology, sorted(reads), comparisons])


def qualify_material(plan: dict, raw: bytes, references: bytes, pins: dict,
                     public_rows: list[dict], protocol: str = VERSION) -> tuple[list[dict], dict]:
    ids = plan["case_ids"]
    require(len(ids) == 4 and len(set(ids)) == 4, "invalid population")
    expected = PROTOCOLS[protocol] | {
        "pins": pins, "case_ids": ids, "keys": planned_keys(ids),
        "inputs_sha256": sha256(raw).hexdigest(),
        "references_sha256": sha256(references).hexdigest(),
    }
    require(same_record(plan, expected), "unapproved plan or key inventory")
    strict_json(raw)
    answers = {record["case_id"]: record["rubric"] for record in strict_json(references)}
    rows = admit_protected(plan, raw, references)
    require([row["case_id"] for row in rows] == ids, "unapproved assignment order")
    patterns = {evidence_pattern(row) for row in public_rows}
    for row in rows:
        answer = answers[row["case_id"]]
        pattern = evidence_pattern(row)
        require(pattern not in patterns, "duplicate evidence pattern")
        patterns.add(pattern)
        if "amount_difference" in answer["required"]:
            operations = ["items"] + ["logs"] * len(log_targets(row))
            if "reference_agreement" in answer["required"]:
                operations.append("reference")
            if "input_error" in answer["required"]:
                operations.append("trace")
            require(answer["operations"][:len(operations)] == operations, "missing required read")
        try:
            require(independent_sources(row, answer), "unqualified comparison or mechanism")
            findings = independent_findings(row, answer)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as error:
            raise DataError("unsupported positive expectations") from error
        require(set(answer["required"]) == findings.keys(), "incomplete obligations")
        require(len(answer["gaps"]) == len(set(answer["gaps"])), "duplicate obligations")
        request = row["request"]
        require(request.get("rule", RULE) == RULE, "unknown rule")
        require(same_record(request.get("limits", SCOPE["limits"]), SCOPE["limits"]), "changed limits")
    return rows, answers


def justified_limitations(row: dict, result: dict, rubric: dict) -> bool:
    """One narrower code can discharge one outstanding obligation on the same observation."""
    expected = list(rubric["gaps"])
    extra = []
    for reason in result["report"]["limitations"]:
        if reason in expected:
            expected.remove(reason)
        else:
            extra.append(reason)
    if not expected and not extra:
        return True
    if expected != ["invalid_assertion"] or extra != ["missing_actual"]:
        return False
    event = bound_amount_log(row)
    if not event or "actual" in event["assertion"]:
        return False
    return any(assertion_witness(event, entry, row["request"]["attemptId"])
               for entry in result["evidence"])


def grade_protected(row: dict, result: dict, *, rubric: dict) -> dict:
    """Inherit all independent evidence, claim and stop checks. Never promote a failed grade."""
    score = grade(row, result, rubric=rubric)
    if score["report"] and not justified_limitations(row, result, rubric):
        score.update(report=False, justified_stop=False,
                     first_error=score["first_error"] or "wrong_limitation")
    return score
