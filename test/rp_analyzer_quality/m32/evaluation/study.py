"""Reconcile sealed A/B service outputs before computing any event-level comparison."""

from collections import Counter, defaultdict
from math import ceil
from pathlib import Path
from statistics import median, mean

from .admission import Record, canonical, digest, read, require, rows
from .grade import atoms, grader_hash, score


def key(row: Record) -> tuple[str, str, int]:
    return row["example"], row["arm"], int(row["rep"])


def reconcile(plan: list[Record], trials: list[Record], reference: Record) -> dict[tuple, Record]:
    expected = {key(r) for r in plan}
    actual = {key(t): t for t in trials}
    require(len(expected) == len(plan) == 48, "wrong planned denominator")
    require(len(actual) == len(trials) and actual.keys() == expected, "missing or duplicate trial")
    require({k[0] for k in expected} == set(reference) and len(reference) == 24, "missing reference")
    by_event, by_input = {}, {}
    for p in plan:
        event = p["event"]
        require(by_event.setdefault(event, p["family"]) == p["family"], "family rebind")
        require(by_input.setdefault((event, p["variant"]), p["example"]) == p["example"], "changed key")
    require(Counter(by_event.values()) == {"J03": 6, "J19": 6}, "event strata")
    require({(event, v) for event in by_event for v in ("rich", "limited")} == by_input.keys(),
            "missing variant")
    require(len(set(by_input.values())) == 24, "example reuse")
    for field in ("execution", "report_version"):
        ids = [t[field] for t in trials if t[field]]
        require(len(ids) == len(set(ids)), "reused service artifact")
    for example, ref in reference.items():
        snapshots = []
        for arm in "AB":
            trial = actual[example, arm, 1]
            require(trial["mode"] in ("live_service", "replay_service") and trial["model_mode"] == "off",
                    "unexpected study mode")
            visible = trial["visible"]
            require(set(visible) == {"scenario", "coverage", "fragments"}, "unreviewed context")
            require(all(set(f) == {"text", "ref", "kind"} for f in visible["fragments"]), "metadata leak")
            require([f["text"] for f in visible["fragments"]] == ref["lines"], "input mismatch")
            require(visible["scenario"] in ref["scenarios"], "unreviewed title")
            require(trial["readback"] == trial["published"], "readback divergence")
            snapshots.append(visible)
        require(snapshots[0] == snapshots[1], "snapshot drift")
    return actual


def latency(numbers: list[float]) -> dict:
    require(numbers and all(x >= 0 for x in numbers), "timings missing")
    return dict(p50=median(numbers), p95=sorted(numbers)[ceil(len(numbers) * .95)-1])


def summarize_events(plan: list[Record], scored: dict[tuple, Record]) -> dict:
    """One unit is an independent event. Average repeats, variants, then events."""
    groups = defaultdict(lambda: defaultdict(list))
    for p in plan:
        groups[p["family"], p["event"], p["arm"]][p["variant"]].append(scored[key(p)]["strict"])
    events = []
    for family, event in sorted({(p["family"], p["event"]) for p in plan}):
        rates = {}
        for arm in "AB":
            versions = groups[family, event, arm]
            require(set(versions) == {"rich", "limited"}, "unpaired event")
            rates[arm] = mean(mean(values) for values in versions.values())
        events.append(dict(family=family, event=event, **rates, delta=rates["B"] - rates["A"]))
    strata = {}
    for family in ("J03", "J19", "all"):
        data = [e for e in events if family == "all" or e["family"] == family]
        require(data, "empty stratum")
        strata[family] = dict(events=len(data), A=mean(e["A"] for e in data), B=mean(e["B"] for e in data),
                              delta=mean(e["delta"] for e in data),
                              wins=sum(e["delta"] > 0 for e in data),
                              ties=sum(e["delta"] == 0 for e in data),
                              losses=sum(e["delta"] < 0 for e in data))
    return dict(strata=strata, events=events)


def diagnostics(plan: list[Record], actual: dict, scored: dict, details: dict, references: dict) -> dict:
    arms = {}
    for arm in "AB":
        keys = [k for k in actual if k[1] == arm]
        tp, fp, fn = [sum(details[k][name] for k in keys) for name in ("tp", "fp", "fn")]
        missing_after_deletion, retained_deleted = 0, 0
        for event in {row["event"] for row in plan}:
            pair = {p["variant"]: key(p) for p in plan if p["event"] == event and p["arm"] == arm}
            rich, limited = pair["rich"], pair["limited"]
            after = references[limited[0]]["facts"]
            common = {f["id"] for f in after}
            missing_after_deletion += len(set(details[rich]["hits"]) & common - set(details[limited]["hits"]))
            removed = {atom for f in references[rich[0]]["facts"] if f["id"] not in common
                       for alias in f["aliases"] for atom in atoms(alias)}
            readback = actual[limited]["readback"] or {"facts": []}
            retained_deleted += sum(atom in removed for f in readback["facts"] for atom in atoms(f["summary"]))
        arms[arm] = dict(
            count=len(keys), reviewable=sum(scored[k]["strict"] for k in keys),
            critical=sum(scored[k]["critical"] for k in keys),
            reports_with_critical=sum(bool(scored[k]["critical"]) for k in keys),
            tp=tp, fp=fp, fn=fn, f1=2 * tp / (2 * tp + fp + fn),
            lost_unchanged=missing_after_deletion, retained_deleted=retained_deleted,
            reasons=Counter(reason for k in keys for _, reason in details[k]["errors"]),
            limits_required=sum(len(details[k]["gaps"]) for k in keys),
            limits_found=sum(len(set(details[k]["gaps"]) & set(details[k]["hits"])) for k in keys),
            projection_loss=sum(len(details[k]["projection_loss"]) for k in keys),
            elapsed_ms=latency([actual[k]["elapsed_ms"] for k in keys]),
            extraction_ms=latency([actual[k]["extraction_ms"] for k in keys]),
            mode=Counter(actual[k]["mode"] for k in keys),
            rules={name: Counter(rule for k in keys for rule in details[k][name])
                   for name in ("selected", "applied", "omitted", "misapplied", "rules")} if arm == "B" else None,
        )
    return arms


def evaluate(plan_path: Path, trials: Path, references: Path, freeze_path: Path, out: Path) -> None:
    freeze = read(freeze_path)
    for path in (plan_path, references):
        require(digest(path.read_bytes()) == freeze[path.name], "freeze mismatch")
    require(grader_hash() == freeze["grader_sha256"], "grader drift")
    plan, ref = rows(plan_path), read(references)
    actual = reconcile(plan, read(trials), ref)
    scored, details = {}, {}
    for k, trial in actual.items():
        scored[k], details[k] = score(trial, ref[k[0]], freeze["pack"] if k[1] == "B" else None)
    summary = summarize_events(plan, scored)
    summary["arms"] = diagnostics(plan, actual, scored, details, ref)
    summary["sha256"] = digest(trials.read_bytes())
    summary["projection_mismatches"] = 0
    summary["model_requests"] = 0
    out.mkdir()
    for name, value in (("summary", summary), ("scores", list(scored.values())),
                        ("diagnostics", [dict(**details[k], **scored[k]) for k in scored])):
        (out / f"{name}.json").write_bytes(canonical(value))


if __name__ == "__main__":
    import sys
    evaluate(*map(Path, sys.argv[1:]))
