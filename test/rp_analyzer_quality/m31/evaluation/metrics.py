"""Keep repeated trials paired within inputs, variants paired within each event."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
import math
import random
from statistics import mean, median

from .grading import Grade, Record, STAGES, SUCCESS, require, same_meaning
from .inventory import Case, FAMILIES, VIEWS

COMPARISONS = ("CA", "BA", "CB")
TAGS = ("amount", "time", "assertion", "intent", "order", "unknown")


@dataclass(frozen=True)
class Trial:
    case: Case
    row: Record
    grades: dict[str, Grade]


def percent(value: Fraction) -> float:
    return round(float(value) * 100, 5)


def distribution(values: list[int | None]) -> Record:
    known = sorted(x for x in values if x is not None)
    return dict(n=len(known), unknown=len(values) - len(known),
                median=median(known) if known else None,
                p95=known[math.ceil(len(known) * .95) - 1] if known else None)


def spend(trials: list[Trial]) -> Record:
    result = dict(trials=len(trials), calls=sum(t.row["calls"] for t in trials))
    for name in ("elapsed_ms", "model_ms"):
        result[name] = distribution([t.row[name] for t in trials])
    for name in ("input_tokens", "output_tokens", "thinking_tokens", "cached_tokens",
                 "total_tokens", "cost_usd"):
        values = [Decimal(str(t.row[name])) for t in trials if t.row[name] is not None]
        require(all(v.is_finite() and v >= 0 for v in values), "invalid spend")
        total = sum(values)
        result[name] = dict(known_sum=(str(total) if name == "cost_usd" else int(total))
                            if values else None, unknown=len(trials) - len(values))
    return result


def stage_counts(trials: list[Trial], stage: str) -> Record:
    grades = [t.grades[stage] for t in trials]
    tags = defaultdict(Counter)
    for trial, grade in zip(trials, grades, strict=True):
        for unit in trial.case.reference["units"]:
            if unit["required"]:
                for tag in unit["tags"]:
                    tags[tag]["required"] += 1
                    tags[tag]["hit"] += unit["id"] in grade.matched
    supported = sum(len(g.matched) + len(g.optional) for g in grades)
    fp = sum(len(g.errors) for g in grades)
    duplicates = sum(g.duplicates for g in grades)
    return dict(tp=sum(len(g.matched) for g in grades), fp=fp, fn=sum(len(g.missed) for g in grades),
                critical=sum(g.critical for g in grades), reviewable=sum(g.reviewable for g in grades),
                supported_citations=[supported, supported + fp],
                duplicates=[duplicates, supported + fp + duplicates],
                exact_by_tag={tag: [tags[tag]["hit"], tags[tag]["required"]] for tag in TAGS},
                empty_outputs=sum(not t.row[stage] for t in trials),
                withheld_despite_evidence=sum(not g.matched for g in grades),
                over_refusal=sum(not g.matched and t.row["outcome"] in SUCCESS | {"REFUSED"}
                                 for t, g in zip(trials, grades, strict=True)))


def summarize_group(trials: list[Trial]) -> Record:
    valid = [t.grades["verified"].f1 for t in trials if t.row["outcome"] in SUCCESS]
    errors_caught = 0
    for t in trials:
        raw = {error["signature"] for error in t.grades["raw"].errors}
        exposed = {error["signature"] for error in t.grades["report"].errors}
        errors_caught += len(raw - exposed)
    return dict(
        trials=len(trials), outcomes=dict(Counter(t.row["outcome"] for t in trials)),
        available=[len(valid), len(trials)], conditional_f1=percent(mean(valid)) if valid else None,
        blocked_raw_errors=errors_caught, spend=spend(trials),
        stages={stage: stage_counts(trials, stage) for stage in STAGES},
    )


def input_score(trials: list[Trial]) -> dict[str, Fraction]:
    """Require the scheduled count before assigning any mean to this input."""
    expected = 3 if trials[0].case.info["split"] == "confirm" and trials[0].row["arm"] != "A" else 1
    require(len(trials) == expected, "incomplete repetitions")
    scores = {s: mean(t.grades[s].f1 for t in trials) for s in STAGES}
    scores["reviewable"] = mean(Fraction(t.grades["report"].reviewable) for t in trials)
    return scores


def compare_events(events: dict[str, dict[str, Fraction]]) -> Record:
    deltas = {f"{a}-{b}": [scores[a] - scores[b] for scores in events.values()]
              for a, b in COMPARISONS}
    return dict(n=len(events),
                percent={a: percent(mean(e[a] for e in events.values())) for a in "ABC"},
                delta_pp={k: percent(mean(v)) for k, v in deltas.items()},
                wins_ties_losses={k: [sum(d > 0 for d in v), v.count(0), sum(d < 0 for d in v)]
                                  for k, v in deltas.items()})


def paired_interval(events: dict[str, dict[str, Fraction]]) -> list[float]:
    """The event is the resampling unit. Retain all paired observations in its mean."""
    strata = [[percent_delta for key, percent_delta in sorted(
        (event, float(v["C"] - v["A"]) * 100) for event, v in events.items()
        if event.startswith(f"confirm-{family}-"))] for family in FAMILIES]
    require(len(events) == 32 and all(len(group) == 8 for group in strata), "incomplete strata")
    rng = random.Random(31001)
    draws = []
    for _ in range(10_000):
        total = sum(sum(rng.choices(group, k=8)) for group in strata)
        draws.append(total / 32)
    draws.sort()
    return [round(draws[249], 5), round(draws[9749], 5)]


def stability(by_case: dict[str, list[Trial]]) -> Record:
    divergent = {}
    unstable_qa = []
    failed = []
    for case, trials in by_case.items():
        require(len(trials) == 3, "missing stability repeat")
        sets = [(g.matched, g.optional, frozenset(e["signature"] for e in g.errors))
                for g in (t.grades["verified"] for t in trials)]
        if len(set(sets)) > 1:
            divergent[case] = [t.row["proof"] for t in trials]
        if len({t.grades["report"].reviewable for t in trials}) > 1:
            unstable_qa.append(case)
        if any(t.row["outcome"] not in SUCCESS for t in trials):
            failed.append(case)
    n = len(by_case)
    return dict(identical_sets=[n - len(divergent), n], divergent=divergent,
                stable_reviewability=[n - len(unstable_qa), n], unstable_qa=unstable_qa,
                all_successful=[n - len(failed), n], failed=failed)


def deletion(by_case: dict[str, list[Trial]], stage: str) -> Record:
    totals = Counter()
    for key, rich in by_case.items():
        if not key.endswith("-rich"):
            continue
        limited = by_case[key.removesuffix("rich") + "limited"]
        for full, reduced in zip(rich, limited, strict=True):
            require(full.row["rep"] == reduced.row["rep"], "unpaired repetition")
            common = full.grades[stage].matched & reduced.case.required_ids
            totals["retained_opportunities"] += len(common)
            totals["lost"] += len(common - reduced.grades[stage].matched)
            for unit in full.case.reference["units"]:
                if unit["required"] and unit["id"] not in reduced.case.required_ids:
                    totals["removed"] += 1
                    totals["still_asserted"] += any(same_meaning(fact, unit)
                                                    for fact in reduced.row[stage])
    return dict(asserted_after_deletion=[totals["still_asserted"], totals["removed"]],
                lost_unchanged=[totals["lost"], totals["retained_opportunities"]])


def summarize_split(trials: list[Trial], split: str) -> Record:
    by_arm = {arm: defaultdict(list) for arm in "ABC"}
    groups = defaultdict(list)
    meta = {}
    for trial in trials:
        info, arm = trial.case.info, trial.row["arm"]
        by_arm[arm][info["case_id"]].append(trial)
        meta[info["event"]] = (info["family"], info["style"], trial.case.reference["cluster"])
        groups[arm].append(trial)
        groups[f"{arm}/rep/{trial.row['rep']}"].append(trial)
        groups[f"{arm}/outcome/{trial.row['outcome']}"].append(trial)
        for key in ("family", "style", "view"):
            groups[f"{arm}/{key}/{info[key]}"].append(trial)
    scores = {(case, arm): input_score(group)
              for arm, cases in by_arm.items() for case, group in cases.items()}
    summary = dict(groups={key: summarize_group(group) for key, group in groups.items()},
                   deletion={arm: {stage: deletion(cases, stage) for stage in STAGES}
                             for arm, cases in by_arm.items()})
    if split == "confirm":
        summary["stability"] = {arm: stability(by_arm[arm]) for arm in "BC"}
    for metric in (*STAGES, "reviewable"):
        events = {event: {arm: mean(scores[f"{event}-{view}", arm][metric] for view in VIEWS)
                          for arm in "ABC"} for event in meta}
        clusters = {c: {a: mean(v[a] for e, v in events.items() if meta[e][2] == c)
                        for a in "ABC"} for c in {item[2] for item in meta.values()}}
        result = dict(
            overall=compare_events(events), equal_clusters=compare_events(clusters),
            events={e: compare_events({e: v}) for e, v in events.items()},
            views={view: compare_events({
                e: {a: scores[f"{e}-{view}", a][metric] for a in "ABC"} for e in events
            }) for view in VIEWS},
        )
        for index, name in enumerate(("families", "styles")):
            result[name] = {group: compare_events({e: v for e, v in events.items()
                                                   if meta[e][index] == group})
                            for group in {item[index] for item in meta.values()}}
        if split == "confirm" and metric == "verified":
            result["C-A_ci95_pp"] = paired_interval(events)
        summary[metric] = result
    changes = {"gain": [], "loss": []}
    for case, alternatives in by_arm["C"].items():
        baseline = by_arm["A"][case][0].grades["report"].reviewable
        for trial in alternatives:
            readable = trial.grades["report"].reviewable
            if baseline != readable:
                changes["gain" if readable else "loss"].append([case, trial.row["rep"]])
    summary["reviewability_changes"] = {**changes, "net_input_equivalent": (
        len(changes["gain"]) - len(changes["loss"])) / (3 if split == "confirm" else 1)}
    return summary
