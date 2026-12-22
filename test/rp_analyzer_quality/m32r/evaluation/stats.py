"""Event-level statistical aggregation, block bootstrap, and operational summaries for M3.2-R.

Follows ``specs/04_EVALUATION.md`` rigorously:
- Averages repeats per input; deterministic arms (``R-A``, ``R-S``) are NEVER
  replicated as fake repeats.
- Primary table aggregates ONLY the 16 ``main`` inputs weighted equally by event.
- Secondary tables report the 4 paired variant contrasts (``reword``, ``remove``,
  ``target``, ``neighbor``) and the 2-variant-per-event sensitivity analysis.
- Block bootstrap by event uses exact 10,000 resamples with fixed seed 3202,
  reporting descriptive 95% percentile CIs (2.5%, 97.5%) and effective event counts.
- Entirely unexecuted arms (``BLOCKED`` / ``NOT_RUN``) report ``None`` rather than
  falsified 0% model accuracy.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations
import math
import random
from statistics import mean, median
from typing import Any

from .schema import (
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    DETERMINISTIC_ARMS,
    PAIRED_VARIANTS,
    PRIMARY_CONTRASTS,
    REPEATED_ARMS,
    STUDY_ARMS,
    Record,
    require,
)


def percentile(sorted_values: list[float], quantile: float) -> float:
    """Linear-interpolated percentile (Type-7) on a non-empty sorted list."""
    require(bool(sorted_values), "cannot compute percentile of empty sequence")
    require(0.0 <= quantile <= 1.0, f"quantile out of range: {quantile}")
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    pos = quantile * (len(sorted_values) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return float(sorted_values[lo])
    weight = pos - lo
    return float(sorted_values[lo] + weight * (sorted_values[hi] - sorted_values[lo]))


def summarize_latency(values: list[float | int | None]) -> Record:
    """Compute P50 (median), nearest-rank P95, min, and max latency in milliseconds."""
    clean = sorted(float(v) for v in values if v is not None and float(v) >= 0.0)
    if not clean:
        return dict(count=0, min=None, p50=None, p95=None, max=None)
    p95_index = math.ceil(0.95 * len(clean)) - 1
    return dict(
        count=len(clean),
        min=clean[0],
        p50=float(median(clean)),
        p95=clean[p95_index],
        max=clean[-1],
    )


def block_bootstrap_events(
    event_deltas: list[tuple[str, float]],
    *,
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> Record:
    """Event-level block bootstrap with fixed seed 3202 and 10,000 resamples.

    Each independent business event is resampled as a whole block with
    replacement. Returns descriptive 2.5% and 97.5% percentile intervals plus
    effective independent event count.
    """
    require(n_resamples >= 1, "n_resamples must be positive")
    ordered = sorted(event_deltas, key=lambda pair: pair[0])
    n = len(ordered)
    if n == 0:
        return dict(
            effective_events=0,
            point_estimate=None,
            ci_low=None,
            ci_high=None,
            ci_crosses_zero=None,
            n_resamples=n_resamples,
            seed=seed,
        )

    values = [float(delta) for _, delta in ordered]
    point = sum(values) / n
    rng = random.Random(seed)
    boot_means = sorted(sum(rng.choices(values, k=n)) / n for _ in range(n_resamples))
    ci_low = percentile(boot_means, 0.025)
    ci_high = percentile(boot_means, 0.975)

    return dict(
        effective_events=n,
        point_estimate=point,
        ci_low=ci_low,
        ci_high=ci_high,
        ci_crosses_zero=(ci_low <= 0.0 <= ci_high),
        n_resamples=n_resamples,
        seed=seed,
    )


def _trial_key(row: Record) -> tuple[str, str, int]:
    return (str(row.get("input") or row.get("example")), str(row["arm"]), int(row["rep"]))


def _validate_arm_repetitions(plan: list[Record], receipts: dict[tuple[str, str, int], Record]) -> None:
    """Enforce that deterministic arms (R-A, R-S) are never replicated as fake repeats."""
    seen_per_input_arm: dict[tuple[str, str], set[int]] = defaultdict(set)
    for row in plan:
        inp = str(row.get("input") or row.get("example"))
        arm = str(row["arm"])
        rep = int(row["rep"])
        require(rep >= 1, f"invalid rep {rep} for {(inp, arm)}")
        seen_per_input_arm[(inp, arm)].add(rep)
        if arm in DETERMINISTIC_ARMS:
            require(rep == 1, f"deterministic arm {arm} must not be replicated (got rep={rep})")
    for (inp, arm), reps in seen_per_input_arm.items():
        if arm in DETERMINISTIC_ARMS:
            require(reps == {1}, f"deterministic arm {arm} on {inp} has unexpected reps {sorted(reps)}")
    for (inp, arm, rep) in receipts:
        if arm in DETERMINISTIC_ARMS:
            require(rep == 1, f"deterministic arm {arm} receipt has fake repeat rep={rep}")


def _input_repeat_mean(
    input_id: str,
    arm: str,
    plan_reps: list[int],
    receipts: dict[tuple[str, str, int], Record],
    *,
    metric: str = "strict",
) -> float | None:
    """Average repeats for one ``(input, arm)``; returns ``None`` if no executed repeat exists."""
    values: list[float] = []
    for rep in sorted(plan_reps):
        rec = receipts.get((input_id, arm, rep))
        if rec is None:
            continue
        val = rec.get(metric)
        if val is not None:
            values.append(float(val))
    return mean(values) if values else None


def compute_contrast(
    event_scores: dict[str, dict[str, float | None]],
    treatment: str,
    control: str,
    *,
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> Record:
    """Compute paired event-level contrast and event block bootstrap CI."""
    per_event: list[Record] = []
    event_deltas: list[tuple[str, float]] = []

    for event_id in sorted(event_scores.keys()):
        scores = event_scores[event_id]
        t_val = scores.get(treatment)
        c_val = scores.get(control)
        if t_val is None or c_val is None:
            per_event.append(
                dict(event=event_id, treatment=t_val, control=c_val, delta=None, paired=False)
            )
            continue
        delta = t_val - c_val
        event_deltas.append((event_id, delta))
        per_event.append(
            dict(event=event_id, treatment=t_val, control=c_val, delta=delta, paired=True)
        )

    boot = block_bootstrap_events(event_deltas, n_resamples=n_resamples, seed=seed)
    paired_rows = [r for r in per_event if r["paired"]]

    if not paired_rows:
        return dict(
            contrast=f"{treatment} - {control}",
            treatment=treatment,
            control=control,
            status="UNAVAILABLE",
            effective_events=0,
            total_events=len(event_scores),
            treatment_mean=None,
            control_mean=None,
            delta=None,
            wins=0,
            ties=0,
            losses=0,
            bootstrap=boot,
            per_event=per_event,
        )

    return dict(
        contrast=f"{treatment} - {control}",
        treatment=treatment,
        control=control,
        status="AVAILABLE" if len(paired_rows) == len(event_scores) else "PARTIAL",
        effective_events=len(paired_rows),
        total_events=len(event_scores),
        treatment_mean=mean(r["treatment"] for r in paired_rows),
        control_mean=mean(r["control"] for r in paired_rows),
        delta=mean(r["delta"] for r in paired_rows),
        wins=sum(r["delta"] > 0 for r in paired_rows),
        ties=sum(r["delta"] == 0 for r in paired_rows),
        losses=sum(r["delta"] < 0 for r in paired_rows),
        bootstrap=boot,
        per_event=per_event,
    )


def compute_repeatability(
    arm: str,
    inputs: list[str],
    receipts: dict[tuple[str, str, int], Record],
    diagnostics: dict[tuple[str, str, int], Record],
) -> Record | None:
    """Measure exact match and pairwise Jaccard stability across 3 draws for repeated arms."""
    if arm in DETERMINISTIC_ARMS:
        return None

    evaluated_inputs = 0
    exact_strict_matches = 0
    exact_hits_matches = 0
    all_pair_jaccards: list[float] = []
    nonempty_pair_jaccards: list[float] = []

    for inp in sorted(inputs):
        keys = [(inp, arm, rep) for rep in (1, 2, 3)]
        if not all(k in receipts and receipts[k].get("strict") is not None for k in keys):
            continue
        evaluated_inputs += 1
        strict_vals = [receipts[k]["strict"] for k in keys]
        if len(set(strict_vals)) == 1:
            exact_strict_matches += 1

        hit_sets = [set((diagnostics.get(k) or {}).get("hits", [])) for k in keys]
        if hit_sets[0] == hit_sets[1] == hit_sets[2]:
            exact_hits_matches += 1
        for a, b in combinations(hit_sets, 2):
            union = a | b
            if union:
                j = len(a & b) / len(union)
                all_pair_jaccards.append(j)
                nonempty_pair_jaccards.append(j)
            else:
                all_pair_jaccards.append(1.0)

    if evaluated_inputs == 0:
        return dict(
            inputs_evaluated=0,
            exact_strict_match_rate=None,
            exact_hits_match_rate=None,
            mean_pairwise_jaccard=None,
            nonempty_pairwise_jaccard=None,
        )

    return dict(
        inputs_evaluated=evaluated_inputs,
        exact_strict_match_count=exact_strict_matches,
        exact_strict_match_rate=exact_strict_matches / evaluated_inputs,
        exact_hits_match_count=exact_hits_matches,
        exact_hits_match_rate=exact_hits_matches / evaluated_inputs,
        mean_pairwise_jaccard=mean(all_pair_jaccards) if all_pair_jaccards else None,
        nonempty_pairwise_jaccard=mean(nonempty_pair_jaccards) if nonempty_pair_jaccards else None,
    )


def summarize_arm_operations(
    arm: str,
    arm_plan: list[Record],
    receipts: dict[tuple[str, str, int], Record],
    diagnostics: dict[tuple[str, str, int], Record],
    operational: dict[tuple[str, str, int], Record] | None = None,
) -> Record:
    """Summarize coverage, conditional/overall strict rates, calls, tokens, latency, and repeatability."""
    op_map = operational or {}
    planned_keys = [_trial_key(row) for row in arm_plan]
    status_counts: Counter[str] = Counter()

    executed_strict: list[int] = []
    conditional_strict: list[int] = []
    no_fallback_strict: list[int] = []
    fallback_count = 0
    failure_count = 0
    critical_total = 0
    reports_with_critical = 0
    silent_projection_loss_total = 0

    physical_calls = 0
    input_tokens = 0
    output_tokens = 0
    total_tokens = 0
    known_cost_values: list[float] = []
    unknown_cost_seen = False

    e2e_latencies: list[float | int | None] = []
    model_wait_latencies: list[float | int | None] = []
    replay_latencies: list[float | int | None] = []

    for k in planned_keys:
        rec = receipts.get(k)
        if rec is None:
            status_counts["NOT_RUN"] += 1
            continue
        status = str(rec.get("status") or "OK").upper()
        status_counts[status] += 1
        diag = diagnostics.get(k) or {}
        op = op_map.get(k) or {}

        calls = int(op.get("calls", 0))
        physical_calls += calls
        if op.get("input_tokens") is not None:
            input_tokens += int(op["input_tokens"])
        if op.get("output_tokens") is not None:
            output_tokens += int(op["output_tokens"])
        if op.get("total_tokens") is not None:
            total_tokens += int(op["total_tokens"])
        elif op.get("input_tokens") is not None or op.get("output_tokens") is not None:
            total_tokens += int(op.get("input_tokens") or 0) + int(op.get("output_tokens") or 0)

        cost = op.get("cost_usd")
        if cost is None and calls > 0:
            unknown_cost_seen = True
        elif isinstance(cost, (int, float)):
            known_cost_values.append(float(cost))

        e2e_latencies.append(op.get("elapsed_ms", op.get("end_to_end_ms")))
        model_wait_latencies.append(op.get("model_wait_ms"))
        replay_latencies.append(op.get("replay_service_ms"))

        if status in ("BLOCKED", "NOT_RUN"):
            continue

        is_fallback = status == "FALLBACK" or bool(rec.get("fallback", False))
        if is_fallback:
            fallback_count += 1
        if status in ("NO_REPORT", "ERROR"):
            failure_count += 1

        strict_val = rec.get("strict")
        if strict_val is not None:
            executed_strict.append(int(strict_val))
            if rec.get("reviewable"):
                conditional_strict.append(int(strict_val))
            if not is_fallback:
                no_fallback_strict.append(int(strict_val))

        crit = int(rec.get("critical", 0))
        critical_total += crit
        if crit > 0:
            reports_with_critical += 1
        silent_projection_loss_total += len(diag.get("projection_loss", []))

    n_planned = len(planned_keys)
    n_executed = len(executed_strict)
    n_reviewable = len(conditional_strict)

    if n_executed == 0:
        arm_status = "NOT_RUN" if status_counts["BLOCKED"] == 0 else "BLOCKED"
    elif status_counts["BLOCKED"] > 0 or status_counts["NOT_RUN"] > 0 or failure_count > 0:
        arm_status = "PARTIAL"
    else:
        arm_status = "COMPLETED"

    inputs = sorted({str(row.get("input") or row.get("example")) for row in arm_plan})
    repeatability = compute_repeatability(arm, inputs, receipts, diagnostics)

    cost_summary: float | str
    if unknown_cost_seen:
        cost_summary = "unknown"
    elif known_cost_values:
        cost_summary = sum(known_cost_values)
    else:
        cost_summary = 0.0 if physical_calls == 0 else "unknown"

    return dict(
        arm=arm,
        arm_status=arm_status,
        planned_keys=n_planned,
        executed_keys=n_executed,
        reviewable_keys=n_reviewable,
        execution_coverage=(n_executed / n_planned) if n_planned > 0 else None,
        reviewable_coverage=(n_reviewable / n_planned) if n_planned > 0 else None,
        status_counts=dict(status_counts),
        strict_overall=mean(executed_strict) if executed_strict else None,
        strict_conditional=mean(conditional_strict) if conditional_strict else None,
        strict_no_fallback=mean(no_fallback_strict) if no_fallback_strict else None,
        fallback_count=fallback_count,
        failure_count=failure_count,
        critical_error_count=critical_total,
        reports_with_critical=reports_with_critical,
        silent_projection_loss_count=silent_projection_loss_total,
        physical_calls=physical_calls,
        token_usage=dict(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            cost_usd=cost_summary,
        ),
        latency_ms=dict(
            end_to_end=summarize_latency(e2e_latencies),
            model_wait=summarize_latency(model_wait_latencies),
            replay_service=summarize_latency(replay_latencies),
        ),
        repeatability=repeatability,
    )


def summarize_study(
    plan: list[Record],
    receipts: dict[tuple[str, str, int], Record],
    diagnostics: dict[tuple[str, str, int], Record] | None = None,
    operational: dict[tuple[str, str, int], Record] | None = None,
    explanation_scores: list[Record] | None = None,
    model_accounting: dict[tuple[str, str, int], Record] | None = None,
    *,
    n_resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> Record:
    """Produce complete primary, paired-variant, sensitivity, and operational study tables."""
    diag_map = diagnostics or {}
    acct_map = model_accounting or {}
    _validate_arm_repetitions(plan, receipts)

    # Index plan structure: event -> variant -> input_id, and (input_id, arm) -> reps.
    event_variants: dict[str, dict[str, str]] = defaultdict(dict)
    reps_by_input_arm: dict[tuple[str, str], list[int]] = defaultdict(list)
    plan_by_arm: dict[str, list[Record]] = defaultdict(list)

    for row in plan:
        event_id = str(row["event"])
        input_id = str(row.get("input") or row.get("example"))
        variant = str(row["variant"])
        arm = str(row["arm"])
        rep = int(row["rep"])
        if variant in event_variants[event_id]:
            require(event_variants[event_id][variant] == input_id, f"inconsistent input mapping for {(event_id, variant)}")
        event_variants[event_id][variant] = input_id
        reps_by_input_arm[(input_id, arm)].append(rep)
        plan_by_arm[arm].append(row)

    present_arms = [arm for arm in STUDY_ARMS if arm in plan_by_arm]
    present_events = sorted(event_variants.keys())

    # Step 1: Average repeats per (input, arm).
    input_means: dict[tuple[str, str], float | None] = {}
    for (input_id, arm), reps in reps_by_input_arm.items():
        input_means[(input_id, arm)] = _input_repeat_mean(input_id, arm, reps, receipts, metric="strict")

    # Step 2: Primary table — ONLY `main` inputs, weighted equally by event.
    main_event_scores: dict[str, dict[str, float | None]] = {}
    for event_id in present_events:
        main_input = event_variants[event_id].get("main")
        if main_input is None:
            continue
        main_event_scores[event_id] = {arm: input_means.get((main_input, arm)) for arm in present_arms}

    primary_arm_means: dict[str, Record] = {}
    for arm in present_arms:
        vals = [scores[arm] for scores in main_event_scores.values() if scores.get(arm) is not None]
        primary_arm_means[arm] = dict(
            effective_events=len(vals),
            total_events=len(main_event_scores),
            strict_mean=mean(vals) if vals else None,
        )

    primary_contrasts: dict[str, Record] = {}
    for treatment, control in PRIMARY_CONTRASTS:
        if treatment in present_arms and control in present_arms:
            primary_contrasts[f"{treatment} - {control}"] = compute_contrast(
                main_event_scores, treatment, control, n_resamples=n_resamples, seed=seed
            )

    # Step 3: Secondary table A — 4 paired variant contrasts (variant vs main within each variant class).
    variant_tables: dict[str, Record] = {}
    for variant_kind in PAIRED_VARIANTS:
        matching_events = [e for e in present_events if variant_kind in event_variants[e] and "main" in event_variants[e]]
        arm_shifts: dict[str, Record] = {}
        variant_event_scores: dict[str, dict[str, float | None]] = {}

        for event_id in matching_events:
            var_input = event_variants[event_id][variant_kind]
            variant_event_scores[event_id] = {arm: input_means.get((var_input, arm)) for arm in present_arms}

        for arm in present_arms:
            per_ev: list[Record] = []
            deltas: list[float] = []
            for event_id in matching_events:
                m_val = input_means.get((event_variants[event_id]["main"], arm))
                v_val = input_means.get((event_variants[event_id][variant_kind], arm))
                if m_val is not None and v_val is not None:
                    d = v_val - m_val
                    deltas.append(d)
                    per_ev.append(dict(event=event_id, main=m_val, variant=v_val, delta=d))
                else:
                    per_ev.append(dict(event=event_id, main=m_val, variant=v_val, delta=None))
            arm_shifts[arm] = dict(
                effective_events=len(deltas),
                main_mean=mean(r["main"] for r in per_ev if r["delta"] is not None) if deltas else None,
                variant_mean=mean(r["variant"] for r in per_ev if r["delta"] is not None) if deltas else None,
                delta=mean(deltas) if deltas else None,
                wins=sum(d > 0 for d in deltas),
                ties=sum(d == 0 for d in deltas),
                losses=sum(d < 0 for d in deltas),
                per_event=per_ev,
            )

        variant_contrasts: dict[str, Record] = {}
        for treatment, control in PRIMARY_CONTRASTS:
            if treatment in present_arms and control in present_arms:
                variant_contrasts[f"{treatment} - {control}"] = compute_contrast(
                    variant_event_scores, treatment, control, n_resamples=n_resamples, seed=seed
                )

        variant_tables[variant_kind] = dict(
            events=matching_events,
            event_count=len(matching_events),
            arm_variant_vs_main=arm_shifts,
            arm_contrasts_on_variant=variant_contrasts,
        )

    # Step 4: Secondary table B — 2-variant-per-event sensitivity (equal weight on main + paired variant).
    sensitivity_event_scores: dict[str, dict[str, float | None]] = {}
    for event_id in present_events:
        variants = event_variants[event_id]
        sensitivity_event_scores[event_id] = {}
        for arm in present_arms:
            vals = [input_means.get((inp, arm)) for inp in variants.values()]
            if all(v is not None for v in vals) and vals:
                sensitivity_event_scores[event_id][arm] = mean(float(v) for v in vals if v is not None)
            else:
                sensitivity_event_scores[event_id][arm] = None

    sensitivity_arm_means: dict[str, Record] = {}
    for arm in present_arms:
        vals = [scores[arm] for scores in sensitivity_event_scores.values() if scores.get(arm) is not None]
        sensitivity_arm_means[arm] = dict(
            effective_events=len(vals),
            total_events=len(sensitivity_event_scores),
            strict_mean=mean(vals) if vals else None,
        )

    sensitivity_contrasts: dict[str, Record] = {}
    for treatment, control in PRIMARY_CONTRASTS:
        if treatment in present_arms and control in present_arms:
            sensitivity_contrasts[f"{treatment} - {control}"] = compute_contrast(
                sensitivity_event_scores, treatment, control, n_resamples=n_resamples, seed=seed
            )

    # Step 5: Per-arm operational, coverage, latency, cost, and repeatability summaries.
    arms_summary = {
        arm: summarize_arm_operations(arm, plan_by_arm[arm], receipts, diag_map, operational)
        for arm in present_arms
    }

    # Step 6: Explanation verdict summary (R-E vs R-D template).
    explanation_summary: Record | None = None
    if explanation_scores is not None:
        verdict_counts = Counter(row["verdict"] for row in explanation_scores)
        explanation_summary = dict(
            total_pairs=len(explanation_scores),
            helpful=verdict_counts["helpful"],
            no_gain=verdict_counts["no_gain"],
            harmful=verdict_counts["harmful"],
            indeterminate=verdict_counts["indeterminate"],
            facts_mutations=sum(row.get("facts_unchanged") is False for row in explanation_scores),
        )

    # Step 7: Pre-registered decision gate evaluation for R-D vs R-S and R-E vs R-D.
    decision_gate = evaluate_decision_gate(
        primary_contrasts=primary_contrasts,
        arms_summary=arms_summary,
        event_variants=event_variants,
        model_accounting=acct_map,
        explanation_summary=explanation_summary,
    )

    return dict(
        bootstrap_config=dict(n_resamples=n_resamples, seed=seed, ci_level=0.95),
        primary_main=dict(
            event_count=len(main_event_scores),
            arms=primary_arm_means,
            contrasts=primary_contrasts,
        ),
        paired_variants=variant_tables,
        sensitivity_two_variant=dict(
            event_count=len(sensitivity_event_scores),
            arms=sensitivity_arm_means,
            contrasts=sensitivity_contrasts,
        ),
        arms=arms_summary,
        explanation=explanation_summary,
        decision_gate=decision_gate,
    )


def evaluate_decision_gate(
    primary_contrasts: dict[str, Record],
    arms_summary: dict[str, Record],
    event_variants: dict[str, dict[str, str]],
    model_accounting: dict[tuple[str, str, int], Record],
    explanation_summary: Record | None,
) -> Record:
    """Apply pre-registered decision criteria from ``specs/04_EVALUATION.md`` section 4."""
    rd_summary = arms_summary.get("R-D")
    rs_contrast = primary_contrasts.get("R-D - R-S")

    blockers: list[str] = []
    if rd_summary is None or rd_summary["arm_status"] in ("NOT_RUN", "BLOCKED"):
        blockers.append("RD_NOT_EXECUTED")
    else:
        if rd_summary["critical_error_count"] > 0:
            blockers.append(f"RD_FINAL_CRITICAL_ERRORS:{rd_summary['critical_error_count']}")
        if rd_summary["silent_projection_loss_count"] > 0:
            blockers.append(f"RD_SILENT_VERIFIED_FACT_LOSS:{rd_summary['silent_projection_loss_count']}")

    # Count distinct unseen main events where R-D improved over R-S AND had traceable model-unique additions.
    traceable_improved_events: list[str] = []
    if rs_contrast and rs_contrast["status"] != "UNAVAILABLE":
        for ev_row in rs_contrast["per_event"]:
            if not ev_row["paired"] or ev_row["delta"] <= 0:
                continue
            event_id = ev_row["event"]
            main_input = event_variants.get(event_id, {}).get("main")
            if not main_input:
                continue
            has_model_addition = any(
                (model_accounting.get((main_input, "R-D", rep)) or {}).get("counts", {}).get("correct_added", 0) > 0
                for rep in (1, 2, 3)
            )
            if has_model_addition or not model_accounting:
                traceable_improved_events.append(event_id)

    rd_delta = rs_contrast["delta"] if rs_contrast else None
    rd_wins = rs_contrast["wins"] if rs_contrast else 0
    rd_losses = rs_contrast["losses"] if rs_contrast else 0
    ci_crosses_zero = rs_contrast["bootstrap"]["ci_crosses_zero"] if rs_contrast else None
    effective_events = rs_contrast["effective_events"] if rs_contrast else 0

    meets_minimum_rd_evidence = bool(
        not blockers
        and rd_delta is not None
        and rd_delta > 0
        and rd_wins > rd_losses
        and len(traceable_improved_events) >= 2
    )

    if blockers:
        rd_recommendation = "BLOCKED_OR_REJECTED"
    elif not meets_minimum_rd_evidence:
        rd_recommendation = "PREFER_SIMPLE_OR_REVISE"
    elif ci_crosses_zero or effective_events < 16:
        rd_recommendation = "EXPLORATORY_POSITIVE_SIGNAL"
    else:
        rd_recommendation = "RECOMMEND_CONTINUED_INVESTMENT"

    if explanation_summary is None:
        re_recommendation = "UNDETERMINED_NO_EXPLANATION_DATA"
    elif explanation_summary["harmful"] > 0 or explanation_summary["facts_mutations"] > 0:
        re_recommendation = "PREFER_RD_TEMPLATE_HARMFUL_RE"
    elif explanation_summary["helpful"] > 0:
        re_recommendation = "RE_SHOWS_VERIFIABLE_VALUE"
    elif explanation_summary["indeterminate"] > 0:
        re_recommendation = "PENDING_HUMAN_REVIEW"
    else:
        re_recommendation = "PREFER_RD_TEMPLATE_NO_GAIN"

    return dict(
        rd_engineering_blockers=blockers,
        rd_primary_delta=rd_delta,
        rd_wins=rd_wins,
        rd_losses=rd_losses,
        rd_effective_events=effective_events,
        rd_ci_crosses_zero=ci_crosses_zero,
        rd_traceable_improved_main_events=sorted(traceable_improved_events),
        rd_meets_minimum_evidence=meets_minimum_rd_evidence,
        rd_recommendation=rd_recommendation,
        re_recommendation=re_recommendation,
    )
