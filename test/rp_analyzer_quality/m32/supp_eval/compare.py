"""Use event pairs as the independent unit. Repeats and exposure variants stay nested."""

from collections import Counter, defaultdict
from itertools import combinations
from statistics import mean

from ..evaluation.admission import Record, require
from ..evaluation.study import key, latency
from .plan import ARMS, MODEL

CONTRASTS = (("B0", "A"), ("B", "B0"), ("C0", "B0"), ("C", "C0"), ("C", "B"),
             ("C", "Cblind"), ("Cblind", "C0"), ("Drop", "B"), ("Swap", "B"))
STAGES = ("raw", "verified", "added", "combined", "final")


def aggregate_stage(records: list[Record]) -> Record | None:
    if all(r is None for r in records):
        return None
    require(all(r is not None for r in records), "incomplete stage")
    totals = {metric: sum(row[metric] for row in records)
              for metric in ("tp", "fp", "fn", "count", "supported", "critical")}
    correct = totals["tp"]
    totals["f1"] = 2 * correct / (2 * correct + totals["fp"] + totals["fn"])
    totals["reports_with_alarm"] = sum(bool(r["critical"]) for r in records)
    return totals


def compare_events(plan: list[Record], scores: dict, treatment: str, control: str) -> Record:
    groups = defaultdict(list)
    for row in plan:
        if row["arm"] in (treatment, control):
            groups[row["family"], row["event"], row["variant"], row["arm"]].append(scores[key(row)]["strict"])
    events = []
    for family, event in sorted({(f, e) for f, e, _, _ in groups}):
        outcomes = {}
        for arm in (treatment, control):
            versions = []
            for variant in ("rich", "limited"):
                repeated = groups[family, event, variant, arm]
                require(len(repeated) == (3 if arm in MODEL else 1), "missing paired outcome")
                versions.append(mean(repeated))
            outcomes[arm] = mean(versions)
        events.append(dict(family=family, event=event, **outcomes, delta=outcomes[treatment]-outcomes[control]))
    strata = {}
    for family in ("J03", "J19", "all"):
        data = [row for row in events if row["family"] == family or family == "all"]
        require(data, "empty stratum")
        strata[family] = dict(events=len(data), treatment=mean(x[treatment] for x in data),
                              control=mean(x[control] for x in data), delta=mean(x["delta"] for x in data),
                              wins=sum(x["delta"] > 0 for x in data),
                              losses=sum(x["delta"] < 0 for x in data),
                              ties=sum(x["delta"] == 0 for x in data))
    return dict(strata=strata, events=events)


def compare_facts(examples: set[str], details: dict, treatment: str, control: str) -> Record:
    """Compare same-repeat results. One deterministic outcome is held fixed across three draws."""
    repeat = 3 if treatment in MODEL or control in MODEL else 1
    totals = Counter()
    for example in examples:
        for i in range(1, repeat + 1):
            after = details[example, treatment, i if treatment in MODEL else 1]["final"]
            before = details[example, control, i if control in MODEL else 1]["final"]
            new = set(after["hits"]) - set(before["hits"])
            lost = set(before["hits"]) - set(after["hits"])
            totals.update(required_gained=len(new), required_lost=len(lost),
                          optional_gained=len(set(after["supported"]) - set(before["supported"])),
                          optional_lost=len(set(before["supported"]) - set(after["supported"])),
                          rows_improved=bool(new), rows_worse=bool(lost),
                          fp_delta=after["fp"] - before["fp"])
    return dict(rows=repeat * len(examples), repetitions=repeat, **totals)


def repeatability(arm: str, examples: set[str], scores: dict, details: dict) -> Record:
    repeated = dict(examples=len(examples))
    repeated["same_strict"] = sum(len({scores[x, arm, n]["strict"] for n in (1, 2, 3)}) == 1 for x in examples)
    for stage in STAGES:
        distances, identical = [], 0
        for x in examples:
            matched = [set(details[x, arm, n][stage]["hits"]) for n in (1, 2, 3)]
            identical += matched[0] == matched[1] == matched[2]
            for a, b in combinations(matched, 2):
                if a or b:
                    distances.append(len(a & b) / len(a | b))
        repeated[stage] = dict(same_hits=identical, nonempty_pairs=len(distances),
                               jaccard=mean(distances) if distances else None)
    return repeated


def summarize(plan: list[Record], trials: dict, scores: dict, metrics: dict, details: dict) -> Record:
    examples = {p["example"] for p in plan}
    arms = {}
    for arm in ARMS:
        keys = [key(row) for row in plan if row["arm"] == arm]
        require(len(keys) == (72 if arm in MODEL else 24), "wrong arm size")
        row = dict(runs=len(keys), strict=sum(scores[k]["strict"] for k in keys),
                   critical=sum(scores[k]["critical"] for k in keys),
                   dimensions={name: Counter(str(scores[k]["dimensions"][name]) for k in keys)
                               for name in scores[keys[0]]["dimensions"]},
                   stages={stage: aggregate_stage([metrics[k][stage] for k in keys]) for stage in STAGES},
                   elapsed_ms=latency([trials[k]["elapsed_ms"] for k in keys]),
                   extraction_ms=latency([trials[k]["extraction_ms"] for k in keys]),
                   trial_modes=Counter(trials[k]["model_mode"] for k in keys),
                   raw_errors=Counter(reason for k in keys for _, reason in details[k]["raw"]["errors"]),
                   final_errors=Counter(reason for k in keys for _, reason in details[k]["final"]["errors"]),
                   rules=Counter(rule for k in keys for rule in details[k]["final"]["selected"]),
                   rejected=Counter(d["reason"] for k in keys for d in trials[k]["decisions"]
                                    if d["decision"] == "REJECT"))
        if arm in MODEL:
            counts = Counter()
            for k in keys:
                counts.update(details[k]["model"])
            row["transitions"] = counts
            row["model_reasons"] = Counter(reason for k in keys for reason in trials[k]["stages"]["reasons"])
            row["stability"] = repeatability(arm, examples, scores, details)
        arms[arm] = row
    deltas = {}
    for after, before in CONTRASTS:
        change = compare_events(plan, scores, after, before)
        change["facts"] = compare_facts(examples, details, after, before)
        deltas[f"{after}-{before}"] = change
    return dict(arms=arms, comparisons=deltas)
