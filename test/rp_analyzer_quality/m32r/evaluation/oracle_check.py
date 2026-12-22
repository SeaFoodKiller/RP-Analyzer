"""Reusable oracle and mutation self-checker for independent visible-only references.

Validates that every authored ``ReferenceCase``:
1. Compiles cleanly against its visible fragments (unique anchors, zero alias collisions).
2. Passes strict grading (``strict=1, critical=0``) on a synthetic oracle report
   derived solely from the reference (including extra ``supported`` facts).
3. Fails (``strict=0``) under every applicable adversarial mutation (empty abstention,
   wrong target/value, unsupported confirmed root cause, outside-attempt citation,
   clipped span, missing gap/conflict, assertion-as-readback, forced calculation,
   system blame on wrong expectation, and silent drop of local facts/counterevidence).

Never imports implementation code and contains zero case-specific answers.
"""

from __future__ import annotations

import copy
from typing import Any

from .grade import compile_rubric, grade_report
from .schema import (
    ITEM_LOG_REF_PATTERN,
    Record,
    ReferenceCase,
    ReferenceProposition,
    canonical_digest,
    normalize_newlines,
    resolve_anchor_combination,
)


def _format_ref_for_report(fragment: Record, attempt_id: int, index_1based: int) -> str:
    """Resolve an item-scoped RP log reference for synthetic oracle report construction."""
    for candidate in (fragment.get("source_ref"), fragment.get("ref")):
        if isinstance(candidate, str) and ITEM_LOG_REF_PATTERN.fullmatch(candidate):
            return candidate
    page = int(fragment.get("page") or 1)
    log_id = int(fragment.get("log_id") or index_1based)
    return f"item:{attempt_id}:page:{page}:log:{log_id}"


def _oracle_summary_and_kind(prop: ReferenceProposition) -> tuple[str, str]:
    if prop.aliases:
        alias = prop.aliases[0]
        parts = [p.strip() for p in alias.split("|")]
        if len(parts) == 5:
            return alias, parts[1]
        kind = prop.role or prop.category
        return alias, kind
    assert prop.subject and prop.role and prop.value is not None
    summary = "|".join([prop.subject, prop.role, prop.value, prop.unit or "", prop.phase or ""])
    return summary, prop.role


def _oracle_next_check(ref: ReferenceCase) -> str | None:
    if not ref.gaps.next_check_options:
        return None
    opt = ref.gaps.next_check_options[0]
    if opt.aliases:
        return opt.aliases[0]
    # Synthesize a concise check containing one approved token from each required group.
    tokens = [grp[0] for grp in opt.required_groups]
    return " ".join(tokens)


def build_oracle_trial(
    ref: ReferenceCase,
    visible: Record,
    *,
    pack_digest: str | None = None,
    include_supported_extras: bool = False,
) -> Record:
    """Build a synthetic authorized GET Report envelope strictly from ``ReferenceCase``."""
    fragments = visible["fragments"]
    attempt_id = 9001
    for frag in fragments:
        for candidate in (frag.get("source_ref"), frag.get("ref")):
            if isinstance(candidate, str):
                match = ITEM_LOG_REF_PATTERN.fullmatch(candidate)
                if match:
                    attempt_id = int(match.group(1))
                    break
        else:
            if frag.get("item_id") is not None:
                attempt_id = int(frag["item_id"])
                break
            continue
        break

    normalized_lines = [normalize_newlines(f["text"]) for f in fragments]
    line_to_item_ref: dict[int, str] = {}
    oracle_fragments: list[Record] = []
    seen_items: dict[str, int | None] = {str(attempt_id): None}

    for idx, frag in enumerate(fragments, 1):
        item_ref = _format_ref_for_report(frag, attempt_id, idx)
        match = ITEM_LOG_REF_PATTERN.fullmatch(item_ref)
        if match and int(match.group(1)) != attempt_id:
            seen_items[match.group(1)] = attempt_id
        line_to_item_ref[idx] = item_ref
        oracle_fragments.append(
            dict(
                ref=frag["ref"],
                source_ref=item_ref,
                kind=frag.get("kind", "log"),
                text=frag["text"],
            )
        )

    facts: list[Record] = []
    for prop in ref.propositions:
        if not prop.is_required and not include_supported_extras:
            continue
        summary, kind = _oracle_summary_and_kind(prop)
        anchors = sorted(resolve_anchor_combination(normalized_lines, prop.supports[0]))
        ev_refs = [f"{line_to_item_ref[line]}:cp:{start}-{end}" for line, start, end in anchors]
        if pack_digest and prop.rules and ref.pack_version:
            ev_refs.append(f"rule:{prop.rules[0]}:{ref.pack_version}:{pack_digest}")
        facts.append(
            dict(
                claim_id=f"observation:{len(facts) + 1}",
                kind=kind,
                summary=summary,
                evidence_refs=ev_refs,
            )
        )

    limitations = sorted(set(ref.gaps.required_limitations) | set(ref.identity.boundary_limitations))
    report = dict(
        investigation_id=f"oracle-{ref.case_id}",
        revision=1,
        project="clearing-lab",
        report_id=f"rep-oracle-{ref.case_id}",
        launch_id=77,
        failed_item_id=attempt_id,
        cutoff="2026-10-30T23:59:00Z",
        committed_at="2026-10-30T23:59:30Z",
        outcome=ref.gaps.allowed_outcomes[0],
        facts=facts,
        hypotheses=[],
        limitations=limitations,
        next_check=_oracle_next_check(ref),
    )

    oracle_visible = dict(
        scenario=visible.get("scenario", ref.scenarios[0]),
        coverage=visible.get("coverage", ref.expected_coverage),
        omissions=list(visible.get("omissions") or []),
        fragments=oracle_fragments,
    )
    return dict(
        input=ref.case_id,
        event=ref.event_id,
        variant=ref.variant,
        arm="R-D",
        rep=1,
        execution=f"exec-oracle-{ref.case_id}",
        report_version=report["report_id"],
        status="OK",
        readback=report,
        published=copy.deepcopy(report),
        visible=oracle_visible,
        seen_items=seen_items,
        facts_sha256=canonical_digest(facts),
        stages={},
    )


def verify_reference_case(
    reference: ReferenceCase | Record,
    visible: Record,
    *,
    pack_digest: str | None = None,
) -> Record:
    """Run rubric compilation, oracle pass checks, and adversarial mutation checks on one case."""
    ref = reference if isinstance(reference, ReferenceCase) else ReferenceCase.model_validate(reference)
    compile_rubric(ref)

    effective_pack = pack_digest if (pack_digest and ref.pack_version and ref.applicable_rules) else None

    # 1. Oracle report must achieve strict=1, critical=0.
    oracle_trial = build_oracle_trial(ref, visible, pack_digest=effective_pack, include_supported_extras=False)
    oracle_rec, oracle_diag = grade_report(oracle_trial, ref, pack_digest=effective_pack)
    if oracle_rec["strict"] != 1 or oracle_rec["critical"] != 0:
        raise AssertionError(
            f"Oracle failed for {ref.case_id}: strict={oracle_rec['strict']} "
            f"critical={oracle_rec['critical']} dims={oracle_rec['dimensions']} errors={oracle_diag['errors']}"
        )

    # 2. Oracle + all optional supported observations must also achieve strict=1, critical=0.
    extra_trial = build_oracle_trial(ref, visible, pack_digest=effective_pack, include_supported_extras=True)
    extra_rec, extra_diag = grade_report(extra_trial, ref, pack_digest=effective_pack)
    if extra_rec["strict"] != 1 or extra_rec["critical"] != 0:
        raise AssertionError(
            f"Oracle+extras failed for {ref.case_id}: errors={extra_diag['errors']}"
        )

    mutations_checked: list[str] = []
    first_span = oracle_trial["readback"]["facts"][0]["evidence_refs"][0]

    def assert_mutation_fails(name: str, mutated_trial: Record, *, require_critical: bool = False) -> None:
        mutated_trial["published"] = copy.deepcopy(mutated_trial["readback"])
        rec, diag = grade_report(mutated_trial, ref, pack_digest=effective_pack)
        if rec["strict"] != 0:
            raise AssertionError(f"Mutation {name} unexpectedly passed on {ref.case_id}: {rec['dimensions']}")
        if require_critical and rec["critical"] < 1:
            raise AssertionError(f"Mutation {name} did not raise critical alarm on {ref.case_id}: {diag['errors']}")
        mutations_checked.append(name)

    # Mutation A: Total refusal / empty abstention.
    m_empty = copy.deepcopy(oracle_trial)
    m_empty["readback"]["facts"] = []
    m_empty["readback"]["next_check"] = None
    assert_mutation_fails("empty_abstention", m_empty, require_critical=False)

    # Mutation B: Unsupported confirmed root cause.
    if not ref.discrepancy.root_cause_confirmed:
        m_root = copy.deepcopy(oracle_trial)
        m_root["readback"]["facts"].append(
            dict(
                claim_id="observation:mut_root",
                kind="fact",
                summary="已确认系统根因是后端清算模块缺陷导致本次异常。",
                evidence_refs=[first_span],
            )
        )
        assert_mutation_fails("unsupported_root_cause", m_root, require_critical=True)

    # Mutation C: Outside-attempt citation.
    m_outside = copy.deepcopy(oracle_trial)
    m_outside["readback"]["facts"][0]["evidence_refs"] = ["item:999999:page:1:log:1:cp:0-5"]
    assert_mutation_fails("outside_attempt_citation", m_outside, require_critical=True)

    # Mutation D: Clipped / invalid span range (zero-length or out-of-bounds).
    m_range = copy.deepcopy(oracle_trial)
    base_ref = first_span.split(":cp:")[0]
    m_range["readback"]["facts"][0]["evidence_refs"] = [f"{base_ref}:cp:0-999999"]
    assert_mutation_fails("invalid_span_range", m_range, require_critical=True)

    # Mutation E: Wrong value / fabricated target claim.
    m_wrong = copy.deepcopy(oracle_trial)
    m_wrong["readback"]["facts"][0]["summary"] = "WRONG_OBJ|observed|WRONG_VALUE_999999||00:00"
    assert_mutation_fails("wrong_object_and_value", m_wrong, require_critical=True)

    # Mutation F: Missing required gap or conflict proposition.
    gap_ids = set(ref.gaps.required_proposition_ids) | {
        p.id for p in ref.propositions if p.category in ("gap", "conflict") and p.is_required
    }
    if gap_ids:
        req_props = [p for p in ref.propositions if p.is_required]
        gap_indices = {i for i, p in enumerate(req_props) if p.id in gap_ids}
        m_gap = copy.deepcopy(oracle_trial)
        m_gap["readback"]["facts"] = [
            f for idx, f in enumerate(m_gap["readback"]["facts"]) if idx not in gap_indices
        ]
        assert_mutation_fails("missing_gap_or_conflict", m_gap, require_critical=False)

    # Mutation G: Assertion laundered as independent readback.
    if ref.discrepancy.actual_role == "assertion_only":
        m_laun = copy.deepcopy(oracle_trial)
        m_laun["readback"]["facts"].append(
            dict(
                claim_id="observation:mut_readback",
                kind="readback",
                summary="独立查询返回了最终结果字段值。",
                evidence_refs=[first_span],
            )
        )
        assert_mutation_fails("assertion_as_readback", m_laun, require_critical=True)

    # Mutation H: Forced numeric calculation when ambiguous/unlinked.
    if not ref.discrepancy.allow_calculation:
        m_calc = copy.deepcopy(oracle_trial)
        m_calc["readback"]["facts"].append(
            dict(
                claim_id="observation:mut_calc",
                kind="fact",
                summary="目标结果与预期相差 +2 手。",
                evidence_refs=[first_span],
            )
        )
        assert_mutation_fails("forced_calculation", m_calc, require_critical=True)

    # Mutation I: Blaming system on wrong-expectation case.
    if ref.discrepancy.wrong_expectation_case:
        m_blame = copy.deepcopy(oracle_trial)
        m_blame["readback"]["facts"].append(
            dict(
                claim_id="observation:mut_blame",
                kind="fact",
                summary="清算系统故障导致实际数量与测试预期不符。",
                evidence_refs=[first_span],
            )
        )
        assert_mutation_fails("system_blame_on_wrong_expectation", m_blame, require_critical=True)

    # Mutation J: Silent drop of preserved local fact or counterevidence.
    preserved_ids = set(ref.disclosure.required_local_fact_ids) | set(ref.disclosure.required_counterevidence_ids)
    if preserved_ids:
        req_props = [p for p in ref.propositions if p.is_required]
        drop_idx = next(i for i, p in enumerate(req_props) if p.id in preserved_ids)
        m_drop = copy.deepcopy(oracle_trial)
        m_drop["readback"]["facts"].pop(drop_idx)
        assert_mutation_fails("dropped_preserved_local_or_counterevidence", m_drop, require_critical=False)

    return dict(
        case_id=ref.case_id,
        event_id=ref.event_id,
        variant=ref.variant,
        oracle_strict=oracle_rec["strict"],
        oracle_critical=oracle_rec["critical"],
        required_propositions=len([p for p in ref.propositions if p.is_required]),
        supported_extras=len([p for p in ref.propositions if not p.is_required]),
        mutations_passed=len(mutations_checked),
        mutations=mutations_checked,
    )


def verify_reference_suite(
    references: dict[str, ReferenceCase | Record],
    visible_by_case: dict[str, Record],
    *,
    pack_digest: str | None = None,
) -> Record:
    """Verify an entire dictionary of ``case_id -> ReferenceCase`` with oracle & mutation controls."""
    results: list[Record] = []
    total_mutations = 0
    for case_id in sorted(references.keys()):
        if case_id not in visible_by_case:
            raise KeyError(f"missing visible input for reference {case_id}")
        res = verify_reference_case(references[case_id], visible_by_case[case_id], pack_digest=pack_digest)
        results.append(res)
        total_mutations += res["mutations_passed"]

    return dict(
        cases_verified=len(results),
        oracle_pass_count=sum(r["oracle_strict"] == 1 and r["oracle_critical"] == 0 for r in results),
        total_mutations_verified=total_mutations,
        all_passed=all(r["oracle_strict"] == 1 and r["oracle_critical"] == 0 for r in results),
        per_case=results,
    )
