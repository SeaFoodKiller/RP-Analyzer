"""Audit the sealed service ledger before disclosing scores. No production imports or network calls."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import sys

from ..evaluation.admission import Record, canonical, digest, read, require, rows
from ..evaluation.grade import grader_hash
from ..evaluation.study import key
from .compare import summarize
from .plan import ARMS, FREEZE, HISTORICAL, MODEL, expand, save, sha
from .stages import stage_outcome, verify_historical_scores
from .provider import provider_audit
from .risks import open_issues


def supplement_hash() -> str:
    directory = Path(__file__).parent
    files = [directory / "PROTOCOL.md", *directory.glob("*.py")]
    return digest(canonical({path.name: sha(path) for path in files}))


def validate_inventory(root: Path) -> tuple[list[Record], Record, Record]:
    audit = root / "supp/eval/admission"
    manifest = read(audit / "manifest.json")
    frozen = root / "proof/evaluation/freeze.json"
    reference = root / "private/evaluation/visible.final.json"
    require(sha(frozen) == FREEZE, "old freeze drift")
    require(sha(reference) == read(frozen)[reference.name] == manifest["visible"], "reference drift")
    require(grader_hash() == read(frozen)["grader_sha256"] == manifest["original_grade"], "grader drift")
    require(sha(audit / "plan.csv") == manifest["plan"] and sha(audit / "allowlist.json") == manifest["allowlist"],
            "supplement plan drift")
    expected = expand(rows(root / "proof/evaluation/plan_ab.csv"))
    actual = rows(audit / "plan.csv")
    require(len(expected) == len(actual) == 336
            and expected == [r | dict(rep=int(r["rep"])) for r in actual], "unexpected supplement keys")
    return expected, read(reference), read(frozen)


def verify_receipt(trial: Record, directory: Path) -> str:
    """Check original attempt, publication and duplicate authorized readbacks offline."""
    receipt, result, evidence = [read(directory / f"{name}.json") for name in ("receipt", "result", "verification")]
    report = trial["readback"]
    require(report == trial["published"] == result["readback"] == result["published"], "readback divergence")
    require(trial["execution"] == result["execution"]
            and trial["report_version"] == report["report_id"] == result["report_version"], "report rebind")
    scope = ["investigation_id", "revision", "launch_id", "project", "failed_item_id"]
    require(all(report[k] == receipt[k] for k in scope) and receipt["status"] == "QUEUED"
            and not receipt["report_available"], "wrong receipt")
    require(evidence["publication"] and all(r["outcome"] == "ok" for r in evidence["views"] + evidence["audit"]),
            "service permissions or publication")
    require(sum(o["operation"] == "report" for o in evidence["audit"]) == 2, "GET ledger")
    sources = {f["ref"]: digest(canonical([f["text"], False])) for f in trial["visible"]["fragments"]}
    counts = Counter()
    for item in evidence["observations"]:
        operation = item["operation"]
        response = item["response"]
        counts[operation] += 1
        if operation == "launch":
            require(response["id"] == report["launch_id"] and not response["hasRetries"], "unexpected retry")
        if operation == "item":
            require(response["launchId"] == report["launch_id"]
                    and response["parent"] == trial["seen_items"][str(response["id"])], "unexpected item")
        if operation == "logs" and trial["mode"] == "replay_service":
            content = response["content"]
            logs = {f"item:{f['itemId']}:page:{item['page']}:log:{f['id']}": f["text_digest"] for f in content}
            require(len(content) == response["page"]["totalElements"] == len(sources) and logs == sources,
                    "changed RP snapshot")
    require(counts["logs"] and counts["item"] and counts["launch"], "missing service observations")
    return evidence["publication"]


def load_receipts(directory: Path) -> tuple[list[Record], list[str]]:
    trials = read(directory / "trials.json")
    locations = {digest(canonical(read(p))): p.parent for p in directory.glob("*/trial.json")}
    keys = [digest(canonical(t)) for t in trials]
    require(set(locations) == set(keys) and len(locations) == len(keys), "trial evidence mismatch")
    return trials, [verify_receipt(t, locations[h]) for t, h in zip(trials, keys, strict=True)]


def compare_snapshot(trial: Record, original: Record) -> None:
    require(trial["visible"] == original["visible"], "visible evidence drift")
    require(trial["mode"] == original["mode"] == "replay_service", "wrong trial mode")
    require(trial["model_mode"] == ("recorded" if trial["arm"] in MODEL else "off"), "unexpected provider")
    require(all(trial["readback"][k] == original["readback"][k]
                for k in ("project", "launch_id", "failed_item_id", "cutoff", "revision")), "scope drift")


def verify_crossover(actual: dict) -> None:
    """Blind reuses exactly the corresponding C0 response, not merely a similar generated answer."""
    for (example, arm, rep), trial in actual.items():
        if arm != "Cblind":
            continue
        counterpart = actual[example, "C0", rep]
        require(trial["proposal_sha256"] == counterpart["proposal_sha256"]
                and trial["stages"]["raw"] == counterpart["stages"]["raw"], "blind rebind")


def load_study(root: Path, plan: list[Record], held: list[Record]) -> tuple[dict, dict, dict]:
    paths = root / "supp"
    prior = {key(t): t for t in held}
    actual, stages, publications = {}, {}, []
    for arm in ARMS:
        if arm in HISTORICAL:
            dirs = [root / "proof" / f"formal-{arm.lower()}"]
        else:
            dirs = [paths / "harness" / arm / str(i) for i in range(1, 4 if arm in MODEL else 2)]
        for n, directory in enumerate(dirs, 1):
            trials, identities = load_receipts(directory)
            require(len(trials) == 24, "missing trial")
            publications.extend(identities)
            for trial in trials:
                k = key(trial)
                example = trial["example"]
                require(k not in actual and k[1:] == (arm, n), "wrong or duplicate trial")
                compare_snapshot(trial, prior[example, "A", 1])
                actual[k] = trial
                if arm in HISTORICAL:
                    require(prior[k] == trial, "archived trial changed")
                    stage = read(paths / "deterministic" / arm / f"{example}.json")
                    stages[k] = stage.get("stages", stage)
                    require(stages[k]["verified"] == trial["pre_projection"], "deterministic replay drift")
                else:
                    stages[k] = trial["stages"]
                if arm in MODEL:
                    source = "C0" if arm == "Cblind" else arm
                    answer = paths / "provider" / source / str(n) / f"{example}.json"
                    require(sha(answer) == trial["proposal_sha256"], "provider record mismatch")
    require(len(actual) == len(set(publications)) == len(plan) and set(actual) == {key(p) for p in plan},
            "incomplete or duplicate publication")
    for field in ("execution", "report_version"):
        require(len({t[field] for t in actual.values()}) == len(plan), "service deduplication")
    require(len({t["readback"]["investigation_id"] for t in actual.values()}) == len(plan),
            "reused service investigation")
    verify_crossover(actual)
    proof = dict(total=len(actual), get_count=len(actual)*2, publication_count=len(set(publications)),
                 source_arms=dict(Counter(k[1] for k in actual)), blind_reuses=72, original_reuses=48,
                 sealed_sha256=digest(canonical(list(actual.values()))))
    return actual, stages, proof


def evaluate(root: Path, target: Path) -> None:
    plan, refs, frozen = validate_inventory(root)
    held, old = verify_historical_scores(root, refs, frozen)
    actual, stages, proof = load_study(root, plan, held)
    meter = provider_audit(root / "supp", "study", actual)
    scores, metrics, details = {}, {}, {}
    for k, trial in actual.items():
        scores[k], metrics[k], details[k] = stage_outcome(
            trial, stages[k], refs[k[0]], frozen["pack"], old.get(k))
    summary = summarize(plan, actual, scores, metrics, details)
    for arm in ARMS:
        counts = Counter()
        for k, trial in actual.items():
            if k[1] == arm:
                counts.update(open_issues(trial, refs[k[0]], details[k]["final"]))
        summary["arms"][arm]["known_risks"] = counts
    target.mkdir(mode=0o700)
    save(target / "meter.json", meter)
    save(target / "scores.json", list(scores.values()))
    save(target / "stages.json", list(metrics.values()))
    save(target / "summary.json", summary)
    save(target / "reconciliation.json", proof | dict(adapter=supplement_hash(), scorer=grader_hash()))
    private = target / "private"
    private.mkdir(mode=0o700)
    save(private / "trials.json", list(actual.values()))
    save(private / "detail.json", [dict(execution=actual[k]["execution"], **details[k]) for k in actual])
    print(json.dumps(proof, sort_keys=True))


if __name__ == "__main__":
    evaluate(*map(Path, sys.argv[1:]))
