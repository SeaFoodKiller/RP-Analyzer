"""Per-arm Task B accounting. Count physical events even when display or grading fails."""

from collections import Counter, defaultdict
from dataclasses import asdict
from math import ceil

from .admission import require
from .score import ARMS, REPS, Grade, Key, meets_screen, summarize

TOKENS = ("input", "candidate", "thought", "total")


def token_counts(partial: dict, complete: dict | None) -> dict:
    """Keep reported components. Never infer that a missing thought count is zero."""
    require(set(partial) == set(TOKENS), "token shape")
    known = {k: v for k, v in partial.items() if v is not None}
    require(all(type(n) is int and 0 <= n <= 2**31 for n in known.values()), "token type")
    output = known.get("candidate", 0) + known.get("thought", 0)
    require(output <= 16384, "output limit")
    if "total" in known:
        observed = known.get("input", 0) + output
        require(observed <= known["total"] and (len(known) < 4 or observed == known["total"]),
                "inconsistent token total")
    require((len(known) < 4 and complete is None)
            or (len(known) == 4 and complete == known
                and all(type(n) is int for n in complete.values())), "usage disagreement")
    return known


def cost(arm: str, observed: list[dict], net_gain: int | None) -> dict:
    """CONTRACT rates in nano-USD per token. Coverage uses the 48 planned B dispatches."""
    input_rate, output_rate = (300, 2500) if arm == "B4" else (750, 3750)
    coverage = {k: sum(k in entry for entry in observed) for k in TOKENS}
    totals = {k: sum(entry.get(k, 0) for entry in observed) if count else None
              for k, count in coverage.items()}
    priced = any(coverage[k] for k in TOKENS[:-1])
    charge = ((totals["input"] or 0) * input_rate
              + ((totals["candidate"] or 0) + (totals["thought"] or 0)) * output_rate)
    complete = sum(len(entry) == 4 for entry in observed)
    return dict(coverage=coverage, reported_tokens=totals, complete_usage=complete,
                known_nano_usd=charge if priced else None,
                incremental_usd=charge / (10**9 * net_gain)
                if complete == 48 and net_gain and net_gain > 0 else None)


def execution(trials: list[dict], reservations: list[dict], receipts: list[dict]) -> dict:
    """Separate independent reservation, wire receipt and investigation terminal evidence."""
    counts = {name: Counter(planned=48) for name in ARMS}
    durations = defaultdict(list)
    for item in reservations:
        counts[item["key"][2]]["reserved"] += 1
    for item in receipts:
        stats = counts[item["key"][2]]
        p, network = item["proposal"], item["transport"] or {}
        stats.update(receipts=1, attempted=int(p.get("live_sends") == 1),
                     unknown_delivery=int(network.get("stage") == "delivery_unknown"),
                     http=int(network.get("http_status") is not None))
    for trial in trials:
        arm = trial["arm"]
        stats = counts[arm]
        nav = trial.get("navigation") or {}
        stats.update(terminal=1, reads=len(trial.get("reads", [])),
                     proposal_actions=int(nav.get("proposal_actions") == 1),
                     fallback=int(nav.get("origin") == "fallback"),
                     model_display=int(nav.get("origin") == "model"),
                     withheld=int(nav.get("origin") == "withheld"))
        stats[trial["state"]] += 1
        if type(trial.get("ms")) is int and trial["ms"] >= 0:
            durations[arm].append(trial["ms"])
    for arm, stats in counts.items():
        elapsed = sorted(durations[arm])
        stats["latency_n"] = len(elapsed)
        for p in (50, 95):
            stats[f"p{p}_ms"] = elapsed[ceil(p * len(elapsed) / 100) - 1] if elapsed else None
    return counts


def paired_results(rows: dict, refs: dict, grades: dict[Key, Grade], displays: dict[Key, int | None],
                   usage: dict, complete: bool) -> dict:
    """One A per block. Retain all 48 pairs even when a terminal is absent or ineligible."""
    # Reuse the 48-block assignment and arithmetic only. The mock response rule never runs here.
    report = summarize(rows, refs, grades, "mock")
    for arm, stats in report.items():
        strata = {"answerable": Counter(assigned=24), "abstain": Counter(assigned=24)}
        stable_entry = stable_task = 0
        repeat_gains, deltas = [], []
        for case in stats["cases"]:
            number = case["case_no"]
            bucket = strata["answerable" if refs[number] else "abstain"]
            keys = [(number, rep, arm) for rep in REPS]
            if all(k in displays for k in keys):
                stable_entry += len({displays[k] for k in keys}) == 1
                stable_task += len({grades[k].success for k in keys}) == 1
            direct_wins = 0
            for key in keys:
                akey = (number, key[1], "A")
                a, b = grades.get(akey, Grade()), grades.get(key, Grade())
                bucket.update(asdict(b))
                bucket["rescued"] += b.success and b.fallback
                bucket["surfaced"] += b.new_fact and not a.new_fact and akey in grades
                bucket["lost"] += a.new_fact and not b.new_fact
                direct_wins += b.direct and not a.success and akey in grades
            case["direct_wins"] = direct_wins
            if refs[number] and direct_wins >= 2:
                repeat_gains.append(rows[number]["family"])
            deltas.append(case["delta"])
        stats.update(stable=stable_task, stable_entry=stable_entry, strata=strata,
                     rescued=sum(s["rescued"] for s in strata.values()))
        if arm != "A":
            pair = stats["paired"]
            pair["direct_wins"] = sum(c["direct_wins"] for c in stats["cases"])
            net = pair["b_only"] - pair["a_only"]
            stats.update(repeat_gains=len(repeat_gains), gain_families=len(set(repeat_gains)),
                         net_successes=net, tokens=cost(arm, usage[arm], net if complete else None),
                         expand=meets_screen(repeat_gains, deltas, stats["false_controls"], complete))
    return report


def dispatch_policy(plan: list[Key], terminals: dict, holds: dict, receipts: dict,
                    starts: dict | None = None, permits: dict | None = None) -> dict:
    """Replay stop rules in plan order. Count an orphan reservation even without a terminal."""
    streams = dict(terminals=terminals, reservations=holds, receipts=receipts)
    if starts is not None:
        streams.update(starts=starts, permits=permits)
    positions = {key: n for n, key in enumerate(plan, 1)}
    observed = set().union(*streams.values())
    stop = None
    stopped, violations = {}, []
    outages = 0

    def violation(key: Key, cause: str, trigger: int | None = None) -> None:
        violations.append(dict(position=positions.get(key), key=key, cause=cause, trigger=trigger))

    for name, stream in streams.items():
        last = 0
        for key, records in stream.items():
            if key not in positions:
                violation(key, "unassigned_" + name)
                continue
            if positions[key] < last or len(records) != 1:
                violation(key, "reordered_or_duplicate_" + name)
            last = positions[key]

    gap = None
    for key, position in positions.items():
        arm = key[2]
        if arm == "A":
            continue
        barrier = stop or stopped.get(arm)
        if key not in observed:
            if not barrier and gap is None:
                gap = position
            continue
        if barrier:
            violation(key, barrier["reason"], barrier["position"])
            continue
        if gap is not None:
            violation(key, "skipped_eligible_key", gap)
        if starts is not None and (key not in starts or
                                   (key in receipts and key not in permits) or
                                   (key in permits and key not in holds)):
            violation(key, "dispatch_link")
        if key not in holds or key not in receipts:
            reason = "delivery_unknown" if permits is None or key in permits else "no_permit"
            stop = dict(reason=reason, position=position)
            continue
        reply = receipts[key][0]
        network = reply.get("transport") or {}
        proposal = reply.get("proposal") or {}
        http, stage = network.get("http_status"), network.get("stage")
        outage = http in (502, 503, 504) or stage == "connection"
        outages = outages + 1 if outage else 0
        reason = None
        if http in (401, 403):
            reason = f"http_{http}"
        elif not network or stage == "delivery_unknown" or proposal.get("status") == "DELIVERY_UNKNOWN":
            reason = "delivery_unknown"
        elif stage == "credential" or (proposal.get("live_sends"), proposal.get("mock_sends")) == (0, 0):
            reason = "not_sent"
        elif outages == 3:
            reason = "three_outages"
        elif key not in terminals:
            reason = "receipt_without_terminal"
        elif starts is not None and terminals[key][0].get("state") != "completed":
            reason = "incomplete_investigation"
        if reason:
            stop = dict(reason=reason, position=position)
        if proposal.get("status") == "IDENTITY" or (
                http == 200 and proposal.get("returned_model") != ARMS[arm][0]):
            stopped[arm] = dict(reason="identity", position=position)

    first = min(violations, key=lambda v: v["position"] or 0, default=None)
    return dict(status="REJECTED" if first else "STOPPED" if stop or stopped else "OK",
                global_stop=stop, arm_stops=stopped, first_violation=first)
