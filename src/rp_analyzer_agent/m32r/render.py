"""Concise Chinese QA report projection into closed API Report v1 contracts.

Projects verified facts, links, discrepancies, conflicts, and gaps into
``business["facts"]`` and verified R-E hypotheses STRICTLY into
``business["hypotheses"]`` (never into ``facts``). Enforces API v1 lexical
constraints, span/rule reference formatting, and cascading withdrawal on
owner authorization revocation.
"""

from __future__ import annotations

import re
from typing import Any

from .contracts import (
    Discrepancy,
    GapItem,
    HypothesisItem,
    InvestigationContext,
    InvestigationResult,
    SpanRef,
    VerifiedFact,
    VerifiedLink,
    compute_facts_digest,
)

_REF_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")

_FIELD_ZH: dict[str, str] = {
    "lots": "数量",
    "quantity": "数量",
    "price": "价格",
    "account": "账户",
    "series": "合约",
    "side": "方向",
    "status": "状态",
    "row_count": "返回行数",
    "result_row": "结果行",
    "blocker": "阻塞项",
    "ack": "受理状态",
}

_KIND_ZH: dict[str, str] = {
    "novation": "Novation 记录",
    "selection": "选中腿",
    "request": "转出申请",
    "acknowledgement": "受理回执",
    "decision": "接收决定回执",
    "expiry": "收市过期查询",
    "readback": "结果查询读回",
    "assertion": "测试断言",
    "batch_status": "批处理状态",
    "batch_blockers": "批处理阻塞项",
    "plan": "计划/指令",
    "counterevidence": "反证",
}

_ROLE_ZH: dict[str, str] = {
    "expected": "预期",
    "expected_origin": "预期来源",
    "actual": "断言实测",
    "readback": "独立读回",
    "observed": "观察值",
    "rule_derived": "规则推导",
}


def to_api_code(raw: str) -> str:
    """Sanitize a diagnostic/reason token into API v1 ``Code`` (``^[a-z0-9_]{1,80}$``)."""
    cleaned = re.sub(r"[^a-z0-9_]+", "_", raw.strip().lower())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return (cleaned or "other")[:80]


def _clamp_summary(text: str, limit: int = 512) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def _format_evidence_refs(
    spans: list[SpanRef],
    ref_map: dict[str, str],
    rule_ids: list[str] | None = None,
    *,
    pack_version: str | None = None,
    pack_digest: str | None = None,
) -> list[str]:
    refs: list[str] = []
    for sp in spans:
        base = ref_map.get(sp.ref, sp.ref)
        formatted = f"{base}:cp:{sp.start}-{sp.end}"
        if _REF_PATTERN.fullmatch(formatted) and formatted not in refs:
            refs.append(formatted)
    if rule_ids and pack_version and pack_digest:
        for rid in rule_ids:
            rule_ref = f"rule:{rid}:{pack_version}:{pack_digest}"
            if _REF_PATTERN.fullmatch(rule_ref) and rule_ref not in refs:
                refs.append(rule_ref)
    return refs


def withdraw_denied_owners(
    result: InvestigationResult,
    context: InvestigationContext,
    denied_owners: set[int],
) -> InvestigationResult:
    """Cascade-withdraw facts, links, discrepancies, conflicts, gaps, and hypotheses for denied owners."""
    if not denied_owners:
        return result

    denied_refs = {f.ref for f in context.fragments if f.item_id is not None and f.item_id in denied_owners}
    denied_prefixes = tuple(f"item:{owner}:" for owner in denied_owners)
    denied_exact_items = {f"item:{owner}" for owner in denied_owners}

    def spans_allowed(spans: list[SpanRef]) -> bool:
        return all(sp.ref not in denied_refs for sp in spans)

    def ref_str_allowed(ref_str: str) -> bool:
        if ref_str in denied_exact_items:
            return False
        return not any(ref_str.startswith(pref) for pref in denied_prefixes)

    kept_facts = [f for f in result.facts if spans_allowed(f.evidence)]
    kept_conflicts = [c for c in result.conflicts if spans_allowed(c.evidence)]
    kept_links = [lk for lk in result.links if spans_allowed(lk.evidence)]
    kept_discs = [d for d in result.discrepancies if spans_allowed(d.evidence)]
    kept_gaps = [g for g in result.gaps if spans_allowed(g.evidence)]

    surviving_fact_ids = {f.fact_id for f in kept_facts} | {c.fact_id for c in kept_conflicts}
    kept_hyps: list[HypothesisItem] = []
    for hyp in result.hypotheses:
        if not set(hyp.supporting_fact_ids).issubset(surviving_fact_ids):
            continue
        if not set(hyp.contrary_fact_ids).issubset(surviving_fact_ids):
            continue
        if hyp.evidence_refs and not all(ref_str_allowed(r) for r in hyp.evidence_refs):
            continue
        kept_hyps.append(hyp)

    new_digest = compute_facts_digest(
        kept_facts,
        kept_links,
        kept_discs,
        kept_conflicts,
        kept_gaps,
        context.ref_map(),
    )
    limits = list(dict.fromkeys([*result.limitations, "comparison_withheld"]))
    outcome = "DENIED" if (not kept_facts and not kept_conflicts and not kept_discs) else "PARTIAL"
    next_chk = result.next_check if (kept_facts or kept_discs or kept_gaps) else "原次部分或全部日志已撤权，待恢复授权后复核。"

    return result.model_copy(
        update={
            "facts": kept_facts,
            "links": kept_links,
            "discrepancies": kept_discs,
            "conflicts": kept_conflicts,
            "gaps": kept_gaps,
            "hypotheses": kept_hyps,
            "limitations": limits,
            "outcome": outcome,
            "next_check": next_chk,
            "facts_digest": new_digest,
        }
    )


def _observed_value_label(
    disc: Discrepancy,
    facts: list[VerifiedFact] | None = None,
) -> str:
    """Distinguish acknowledgement / decision receipt from independent query readbacks.

    An acknowledgement (e.g. ``Submit accepted for processing, PENDING``) is NEVER an
    independent query readback (GU2R-01 / T2-03), whereas result readbacks and
    end-of-day expiry queries keep ``独立查询读回``.
    """
    if disc.field == "status":
        role_hints = {sp.role_hint for sp in disc.evidence if sp.role_hint}
        if "acknowledgement" in role_hints:
            return "受理响应状态"
        if "decision_receipt" in role_hints:
            return "接收回执状态"
        if "expiry_query" in role_hints:
            return "独立查询读回"
        if facts:
            disc_coords = {(sp.ref, sp.start, sp.end) for sp in disc.evidence}
            matched_kinds = {
                f.kind
                for f in facts
                if f.status in ("accepted", "local_only")
                and any((sp.ref, sp.start, sp.end) in disc_coords for sp in f.evidence)
            }
            if "acknowledgement" in matched_kinds and not (matched_kinds & {"readback", "expiry", "decision"}):
                return "受理响应状态"
            if "decision" in matched_kinds and not (matched_kinds & {"readback", "expiry"}):
                return "接收回执状态"
    return "独立查询读回"


def _render_discrepancy_summary(
    disc: Discrepancy,
    *,
    facts: list[VerifiedFact] | None = None,
) -> str:
    field_zh = _FIELD_ZH.get(disc.field, disc.field)
    unit_suffix = f" {disc.unit}" if disc.unit else ""

    if disc.status == "mismatch":
        header = f"目标 {disc.target_object} {field_zh}差异："
        parts: list[str] = []
        if disc.readback_value is not None:
            obs_label = _observed_value_label(disc, facts=facts)
            parts.append(f"{obs_label} {disc.readback_value}{unit_suffix}")
        if disc.expected_value is not None:
            if disc.expected_origin and disc.expected_origin.startswith("适用合同推导"):
                parts.append(f"适用合同预期 {disc.expected_value}{unit_suffix}（{disc.expected_origin}）")
            elif disc.expected_origin:
                parts.append(f"测试预期 {disc.expected_value}{unit_suffix}（来源：{disc.expected_origin}）")
            else:
                origin_note = "（预期来源未明）" if disc.field != "status" else ""
                parts.append(f"测试预期 {disc.expected_value}{unit_suffix}{origin_note}")
        if disc.difference is not None:
            parts.append(f"相差 {disc.difference}{unit_suffix}")
        if disc.assertion_actual is not None:
            parts.append(f"断言实测 {disc.assertion_actual}{unit_suffix}")
        if disc.first_visible_at:
            parts.append(f"首次可见于 {disc.first_visible_at}")
        parts.append("无法确认变化发生在哪一步")
        return _clamp_summary(header + "，".join(parts) + "。")

    if disc.status == "expectation_mismatch":
        header = f"目标 {disc.target_object} {field_zh}测试预期不符："
        parts = [
            f"独立读回 {disc.readback_value}{unit_suffix} 与原腿/适用合同一致",
            f"测试预期 {disc.expected_value}{unit_suffix} 与来源冲突",
        ]
        if disc.difference is not None:
            parts.append(f"差值 {disc.difference}{unit_suffix}")
        parts.append("不能直接归因系统缺陷")
        return _clamp_summary(header + "，".join(parts) + "。")

    if disc.status == "assertion_only":
        header = f"目标 {disc.target_object} {field_zh}仅见于测试断言（独立读回未获核实）："
        parts = []
        if disc.expected_value is not None:
            origin = f"（来源：{disc.expected_origin}）" if disc.expected_origin else ""
            parts.append(f"预期 {disc.expected_value}{unit_suffix}{origin}")
        else:
            parts.append("预期未明")
        if disc.assertion_actual is not None:
            parts.append(f"断言实测 {disc.assertion_actual}{unit_suffix}")
        else:
            parts.append("断言未记录实测值")
        parts.append("不可将断言充当独立读回")
        return _clamp_summary(header + "，".join(parts) + "。")

    if disc.status == "ambiguous_target":
        return _clamp_summary(
            f"目标 {disc.target_object} 存在多条候选结果行（{disc.readback_value or '多解'}），"
            "缺少唯一绑定键，已保留局部读数并停止强行计算差值。"
        )

    if disc.status == "missing_result":
        return _clamp_summary(
            f"目标 {disc.target_object} 独立结果查询返回 0 行（缺少目标结果记录）。"
        )

    if disc.status == "incompatible_unit":
        exp_txt = disc.expected_value if disc.expected_value is not None else "?"
        rb_txt = disc.readback_value if disc.readback_value is not None else "?"
        return _clamp_summary(
            f"目标 {disc.target_object} {field_zh}单位或口径不兼容（{disc.unit or '未知'}），"
            f"预期 {exp_txt} 与读回 {rb_txt} 停止差值计算。"
        )

    if disc.status == "conflict":
        rb_txt = disc.readback_value if disc.readback_value is not None else "?"
        act_txt = disc.assertion_actual if disc.assertion_actual is not None else "?"
        src_label = (
            "接收回执"
            if disc.field == "status" and any(sp.role_hint == "decision_receipt" for sp in disc.evidence)
            else "独立读回"
        )
        return _clamp_summary(
            f"目标 {disc.target_object} {field_zh}存在冲突："
            f"{src_label} {rb_txt} 与断言/另一读回 {act_txt} 不一致，"
            "已撤回单一差值结论。"
        )

    # match
    rb_txt = f"{disc.readback_value}{unit_suffix}" if disc.readback_value is not None else "未知"
    exp_txt = f"{disc.expected_value}{unit_suffix}" if disc.expected_value is not None else "未知"
    return _clamp_summary(
        f"目标 {disc.target_object} {field_zh}一致：独立读回 {rb_txt}，"
        f"与预期 {exp_txt} 相符。"
    )


def _render_conflict_summary(conflict: VerifiedFact) -> str:
    time_part = f"{conflict.event_time} " if conflict.event_time else ""
    chk_part = f"第 {conflict.check_number} 轮 " if conflict.check_number is not None else ""
    if conflict.reason == "TERMINAL_CONFLICT":
        return _clamp_summary(
            f"{conflict.subject} 终态冲突：同时观察到 {conflict.value}，已撤回单一终态结论，须核对两条来源。"
        )
    if conflict.reason == "CHRONOLOGICAL_INVERSION":
        return _clamp_summary(
            f"{conflict.subject} 时序逆转：{conflict.value}，无法确认为有效完成。"
        )
    if conflict.reason == "EMPTY_WHILE_WAITING":
        return _clamp_summary(
            f"{conflict.subject} {chk_part}状态冲突：处于 WAITING 但 blockers 返回 none。"
        )
    if conflict.reason == "STATUS_CONFLICT":
        return _clamp_summary(
            f"{conflict.subject} {chk_part}状态冲突：同轮次观察到 {conflict.value}，须核对来源。"
        )
    field_zh = _FIELD_ZH.get(conflict.details.get("field", ""), conflict.details.get("field", "字段"))
    return _clamp_summary(
        f"{time_part}{conflict.subject} {field_zh}读值冲突：{conflict.value}，已保留双方引文并撤回单一结论。"
    )


def _render_fact_summary(fact: VerifiedFact) -> str:
    prefix_parts: list[str] = []
    if fact.business_date:
        prefix_parts.append(f"业务日 {fact.business_date}")
    if fact.expiry_date:
        prefix_parts.append(f"到期日 {fact.expiry_date}")
    if fact.event_time:
        prefix_parts.append(fact.event_time)
    if fact.observed_at and fact.observed_at != fact.event_time:
        prefix_parts.append(f"观察于 {fact.observed_at}")

    subj = fact.subject
    if fact.revision:
        subj = f"{subj} 第 {fact.revision} 版"
    if fact.check_number is not None:
        subj = f"{subj} 第 {fact.check_number} 轮"

    kind_zh = _KIND_ZH.get(fact.kind, fact.kind)
    role_zh = _ROLE_ZH.get(fact.role, fact.role)
    field_name = fact.details.get("field", "")
    field_zh = _FIELD_ZH.get(field_name, field_name)
    unit_suffix = f" {fact.unit}" if fact.unit else ""

    scope_tag = "局部观察（未唯一绑定）：" if fact.status == "local_only" else ""
    rcv = fact.details.get("receiver")
    rcv_note = f"（接收方 {rcv}）" if rcv and fact.kind in ("decision", "request") else ""

    time_str = " ".join(prefix_parts)
    if time_str:
        time_str += " "

    if field_name and field_name != "event":
        body = f"{scope_tag}{time_str}{subj} {kind_zh}{rcv_note} {field_zh}（{role_zh}）= {fact.value}{unit_suffix}。"
    else:
        body = f"{scope_tag}{time_str}{subj} {kind_zh}{rcv_note}：{fact.value}。"
    return _clamp_summary(body)


def _render_link_summary(link: VerifiedLink) -> str:
    rel_zh = {
        "selected_leg": "选中原腿",
        "request_for_leg": "申请对应原腿",
        "receipt_for_request": "回执对应申请",
        "result_for_request": "结果对应申请",
        "result_revision_of": "结果修订来源",
        "assertion_for_result": "断言对应结果",
        "assertion_for_request": "断言对应申请",
        "expectation_from_leg": "预期源自原腿",
        "blocker_for_check": "阻塞项对应轮次",
    }.get(link.relation, link.relation)
    if link.status == "accepted":
        return _clamp_summary(f"已核验关联（{rel_zh}）：{link.from_id} → {link.to_id}。")
    alts = f"（候选：{', '.join(link.alternatives[:4])}）" if link.alternatives else ""
    return _clamp_summary(f"未唯一绑定关联（{rel_zh}，{link.reason}）：{link.from_id} → {link.to_id}{alts}。")


def _render_hypothesis_summary(hyp: HypothesisItem) -> str:
    text = (
        f"可选假设：{hyp.summary.rstrip('。.')}。"
        f"未知前提：{hyp.unresolved_assumption.rstrip('。.')}。"
        f"可区分核查：{hyp.discriminating_check.rstrip('。.')}。"
    )
    return _clamp_summary(text)


def project_to_business(
    result: InvestigationResult,
    context: InvestigationContext,
    *,
    pack_version: str | None = None,
    pack_digest: str | None = None,
    denied_owners: set[int] | None = None,
) -> dict[str, Any]:
    """Project an ``InvestigationResult`` into the service ``result['business']`` dict.

    Strict API Report v1 compatibility:
    - All verified facts, discrepancies, conflicts, links, and gaps -> ``facts``
    - Verified R-E hypotheses ONLY -> ``hypotheses`` (NEVER into ``facts``!)
    - Every ``Claim`` satisfies ``Claim.model_validate`` lexical/length rules.
    """
    if denied_owners:
        result = withdraw_denied_owners(result, context, denied_owners)

    ref_map = context.ref_map()
    fallback_anchor = ref_map.get("scenario", "scenario")
    fact_claims: list[dict[str, Any]] = []
    claim_seq = 0

    def add_fact_claim(kind: str, summary: str, refs: list[str], prefix: str = "m32r") -> None:
        nonlocal claim_seq
        if not refs:
            return
        claim_seq += 1
        fact_claims.append(
            dict(
                claim_id=f"{prefix}:{claim_seq}",
                kind=to_api_code(kind),
                summary=_clamp_summary(summary),
                evidence_refs=refs,
            )
        )

    # 1. Discrepancies first (highest QA visibility!)
    for disc in result.discrepancies:
        refs = _format_evidence_refs(
            disc.evidence, ref_map, disc.rule_ids, pack_version=pack_version, pack_digest=pack_digest
        )
        kind = "discrepancy" if disc.status == "mismatch" else disc.status
        add_fact_claim(
            kind,
            _render_discrepancy_summary(disc, facts=result.facts),
            refs,
            prefix="disc",
        )

    # 2. Explicit conflicts (deduplicate deterministic + model agreement on the same
    # physical conflict while preserving the full union of evidence and rule refs)
    seen_conflict_claims: dict[str, dict[str, Any]] = {}
    for conflict in result.conflicts:
        refs = _format_evidence_refs(
            conflict.evidence, ref_map, conflict.rule_ids, pack_version=pack_version, pack_digest=pack_digest
        )
        if not refs:
            continue
        summary = _clamp_summary(_render_conflict_summary(conflict))
        existing = seen_conflict_claims.get(summary)
        if existing is not None:
            existing["evidence_refs"] = list(dict.fromkeys([*existing["evidence_refs"], *refs]))
            continue
        add_fact_claim("conflict", summary, refs, prefix="conflict")
        seen_conflict_claims[summary] = fact_claims[-1]

    # 3. Accepted & local_only verified facts (preserving subject, time, revision, dates, check_number)
    for fact in result.facts:
        if fact.status not in ("accepted", "local_only"):
            continue
        refs = _format_evidence_refs(
            fact.evidence, ref_map, fact.rule_ids, pack_version=pack_version, pack_digest=pack_digest
        )
        kind = "local_only" if fact.status == "local_only" else fact.role
        add_fact_claim(kind, _render_fact_summary(fact), refs, prefix="fact")

    # 4. Key verified cross-object links (especially novel model links & ambiguity boundaries!)
    for link in result.links:
        if link.status not in ("accepted", "local_only"):
            continue
        if link.origin == "model" or link.status == "local_only" or link.relation in (
            "receipt_for_request",
            "result_for_request",
            "result_revision_of",
        ):
            refs = _format_evidence_refs(
                link.evidence, ref_map, link.rule_ids, pack_version=pack_version, pack_digest=pack_digest
            )
            add_fact_claim("verified_link", _render_link_summary(link), refs, prefix="link")

    # 5. Gaps
    for gap in result.gaps:
        refs = _format_evidence_refs(
            gap.evidence, ref_map, gap.rule_ids, pack_version=pack_version, pack_digest=pack_digest
        )
        if not refs and _REF_PATTERN.fullmatch(fallback_anchor):
            refs = [fallback_anchor]
        add_fact_claim("gap", f"证据缺口（{gap.kind}）：{gap.detail}", refs, prefix="gap")

    # 6. Hypotheses STRICTLY into business["hypotheses"] (NEVER into facts!)
    hypothesis_claims: list[dict[str, Any]] = []
    for idx, hyp in enumerate(result.hypotheses, start=1):
        if hyp.status != "accepted":
            continue
        valid_refs = [r for r in hyp.evidence_refs if _REF_PATTERN.fullmatch(r)]
        if not valid_refs:
            continue
        hypothesis_claims.append(
            dict(
                claim_id=f"hypothesis:{idx}",
                kind="hypothesis",
                summary=_render_hypothesis_summary(hyp),
                evidence_refs=list(dict.fromkeys(valid_refs)),
            )
        )

    omissions = [to_api_code(x) for x in context.omissions]
    gap_codes = [to_api_code(g.kind) for g in result.gaps]
    lim_codes = [to_api_code(x) for x in result.limitations]
    all_omissions = list(dict.fromkeys(omissions + lim_codes))

    next_check_list = [result.next_check[:512]] if result.next_check else []

    payload: dict[str, Any] = dict(
        facts=fact_claims,
        context_digest=context.visible_digest(),
        profile=result.arm,
        omissions=all_omissions,
        coverage=context.coverage,
        reason=None,
        fallback=result.fallback,
        gaps=list(dict.fromkeys(gap_codes)),
        next_check=next_check_list,
        decisions=result.decisions,
        facts_digest=result.facts_digest,
        outcome=result.outcome,
        model_meta=dict(result.model_meta),
    )
    if hypothesis_claims:
        payload["hypotheses"] = hypothesis_claims
    return payload


def format_qa_summary(result: InvestigationResult) -> str:
    """Format a concise Chinese QA briefing for human review and offline proof pages."""
    lines: list[str] = [result.target_summary]
    if result.object_chain:
        lines.append("对象链：" + "；".join(result.object_chain))
    if result.first_visible_discrepancy:
        lines.append(f"首个可见差异：{result.first_visible_discrepancy}")
    for disc in result.discrepancies:
        lines.append(f"- {_render_discrepancy_summary(disc, facts=result.facts)}")
    seen_conf_lines: set[str] = set()
    for conf in result.conflicts:
        conf_line = f"- [冲突] {_render_conflict_summary(conf)}"
        if conf_line not in seen_conf_lines:
            seen_conf_lines.add(conf_line)
            lines.append(conf_line)
    for gap in result.gaps:
        lines.append(f"- [缺口] {gap.detail}")
    for hyp in result.hypotheses:
        lines.append(f"- [可选假设] {_render_hypothesis_summary(hyp)}")
    if result.next_check:
        lines.append(f"下一步核查：{result.next_check}")
    lines.append(f"停止状态：{result.outcome}")
    return "\n".join(lines)
