"""Executable Give-Up and CCD business checks with exact Decimal field localization.

Separates five distinct evidence roles on every checked field:
1. ``test_expectation`` (what the test asserted it expected)
2. ``expectation_origin`` (where that expectation came from, e.g. source leg)
3. ``rule_derivation`` (what the applicable LAB contract derives from source leg)
4. ``independent_readback`` (what an independent result query returned)
5. ``assertion_actual`` (what the test assertion logged as actual)

Never treats an assertion alone as an independent readback, never guesses among
ambiguous or unlinked result rows, and never runs arithmetic across incompatible
units or currencies.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from .contracts import (
    Discrepancy,
    GapItem,
    InvestigationContext,
    SpanRef,
    VerifiedFact,
    VerifiedLink,
)
from .verify import (
    TERMINAL_STATUSES,
    VerificationOutcome,
    VerifiedEventRecord,
    _canonical_field_name,
    _normalize_field_value,
    parse_decimal,
    units_compatible,
)

CHECKED_TRADE_FIELDS = ("account", "series", "side", "lots", "price", "status")
NUMERIC_FIELDS = frozenset({"lots", "price", "amount"})


@dataclass
class DomainCheckResult:
    target_summary: str
    object_chain: list[str] = field(default_factory=list)
    first_visible_discrepancy: str | None = None
    discrepancies: list[Discrepancy] = field(default_factory=list)
    gaps: list[GapItem] = field(default_factory=list)
    extra_conflicts: list[VerifiedFact] = field(default_factory=list)
    next_checks: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    outcome: str = "COMPLETE"
    rule_ids_applied: list[str] = field(default_factory=list)


def _format_signed_decimal(delta: Decimal) -> str:
    norm = delta.normalize()
    text = format(norm, "f")
    if text == "-0":
        text = "0"
    if delta > 0 and not text.startswith("+"):
        return f"+{text}"
    return text


def _visible_products(verified: VerificationOutcome) -> set[str]:
    """Collect clearing products/series literally present in verified observations."""
    products: set[str] = set()
    for rec in verified.events.values():
        if series := rec.event.object_ids.get("series"):
            products.add(series.upper())
            if "-" in series:
                for tok in series.upper().split("-"):
                    if tok and tok != "SIM":
                        products.add(tok)
        if target := rec.event.object_ids.get("target"):
            products.add(target.upper())
    return products


def _select_rule_ids(
    pack_rules: Any,
    category: str,
    *,
    products: set[str] | None = None,
) -> list[str]:
    """Softly resolve applicable rule IDs from an active domain pack (dict or rule list)."""
    if not pack_rules:
        return []
    if isinstance(pack_rules, dict):
        # Support optional scope gate `{"applicable_products": [...], "give_up_result": [...]}`
        allowed_products = pack_rules.get("applicable_products")
        if allowed_products and products:
            allowed_upper = {str(p).upper() for p in allowed_products}
            if not (products & allowed_upper):
                return []
        raw = pack_rules.get(category) or pack_rules.get("default") or []
        return [str(r) for r in raw if r]
    ids: list[str] = []
    if isinstance(pack_rules, (list, tuple)):
        for rule in pack_rules:
            r_id = rule.get("id") if isinstance(rule, dict) else getattr(rule, "id", None)
            cats = (
                rule.get("categories") or rule.get("events") or rule.get("applies_to")
                if isinstance(rule, dict)
                else getattr(rule, "categories", None) or getattr(rule, "events", None) or getattr(rule, "applies_to", None)
            )
            rule_prods = (
                rule.get("products") or rule.get("applicable_products")
                if isinstance(rule, dict)
                else getattr(rule, "products", None) or getattr(rule, "applicable_products", None)
            )
            if rule_prods and products:
                allowed_upper = {str(p).upper() for p in rule_prods}
                if not (products & allowed_upper):
                    continue
            if r_id and cats and category in cats:
                ids.append(str(r_id))
    return sorted(set(ids))


def _annotate_fact_rules(
    verified: VerificationOutcome,
    pack_rules: Any,
    products: set[str],
    result: DomainCheckResult,
) -> None:
    """Attach applicable pack rule IDs to verified lifecycle and CCD observation facts."""
    if not pack_rules:
        return
    category_by_kind = {
        "expiry": "give_up_expiry",
        "decision": "give_up_receipt",
        "batch_status": "ccd_status",
        "batch_blockers": "ccd_blockers",
    }
    updated: list[VerifiedFact] = []
    for fact in verified.facts:
        cat = category_by_kind.get(fact.kind)
        if cat and fact.status == "accepted" and not fact.rule_ids:
            rids = _select_rule_ids(pack_rules, cat, products=products)
            if rids:
                fact = fact.model_copy(update={"rule_ids": rids})
                result.rule_ids_applied.extend(rids)
        updated.append(fact)
    verified.facts = updated


def _event_field_map(
    rec: VerifiedEventRecord,
    *,
    role_filter: set[str] | None = None,
) -> dict[str, tuple[str, str | None, list[SpanRef]]]:
    """Map canonical field name -> (normalized_value, unit, spans) for one event."""
    out: dict[str, tuple[str, str | None, list[SpanRef]]] = {}
    for obs in rec.event.fields:
        if obs.value is None:
            continue
        if role_filter is not None and obs.role not in role_filter:
            continue
        cname = _canonical_field_name(obs.name)
        val = _normalize_field_value(cname, obs.value)
        spans = list(obs.evidence) if obs.evidence else list(rec.event.evidence)
        out[cname] = (val, obs.unit, spans)
    return out


def _leg_display_label(rec: VerifiedEventRecord) -> str:
    ids = rec.event.object_ids
    if ct := ids.get("clearing_trade"):
        if rev := rec.event.revision:
            return f"{ct} rev {rev}"
        return ct
    if ids.get("trade") and ids.get("leg"):
        base = ids["leg"] if ":" in ids["leg"] else f"{ids['trade']}/{ids['leg']}"
    else:
        base = ids.get("leg") or ids.get("trade") or ids.get("request_id") or rec.event_id
    if rev := rec.event.revision:
        return f"{base} rev {rev}"
    return base


def _values_equal(field_name: str, left: str, right: str) -> bool:
    if field_name in NUMERIC_FIELDS:
        dl, dr = parse_decimal(left), parse_decimal(right)
        if dl is not None and dr is not None:
            return dl == dr
    return left.strip().casefold() == right.strip().casefold()


def _field_slot_is_conflicted(
    rec: VerifiedEventRecord,
    field_name: str,
    verified: VerificationOutcome,
) -> bool:
    for c in verified.conflicts:
        if c.details.get("field") == field_name:
            if c.details.get("event_id") == rec.event_id:
                return True
            if c.revision and rec.event.revision and c.revision == rec.event.revision:
                # Same subject + revision + field conflicted
                subj = _leg_display_label(rec).split(" rev ")[0]
                if c.subject == subj or c.subject == rec.event.object_ids.get("request_id"):
                    return True
    return False


def _run_give_up_checks(
    context: InvestigationContext,
    verified: VerificationOutcome,
    pack_rules: Any,
    result: DomainCheckResult,
    *,
    products: set[str] | None = None,
) -> None:
    """Execute Give-Up lifecycle, confirmation, readback binding, and field comparison checks."""
    disc_seq = 0
    gap_seq = 0
    conflict_seq = 0

    def next_disc_id() -> str:
        nonlocal disc_seq
        disc_seq += 1
        return f"disc:{disc_seq}"

    def next_gap_id() -> str:
        nonlocal gap_seq
        gap_seq += 1
        return f"gap:{gap_seq}"

    def next_conflict_id() -> str:
        nonlocal conflict_seq
        conflict_seq += 1
        return f"domain_conflict:{conflict_seq}"

    requests = [rec for rec in verified.events.values() if rec.event.kind == "request"]
    accepted_links = [lk for lk in verified.links if lk.status == "accepted"]

    # Handle standalone request-scoped terminal conflicts (e.g. snapshots without request registration)
    req_ids_with_registration = {
        r.event.object_ids.get("request_id") for r in requests if r.event.object_ids.get("request_id")
    }
    for conf in verified.conflicts:
        if conf.reason == "TERMINAL_CONFLICT" and conf.subject not in req_ids_with_registration:
            result.next_checks.append(
                f"核对 {conf.subject} 相互冲突的终态记录（{conf.value}），确认唯一权威状态。"
            )
            result.limitations.append("terminal_status_conflict")

    # Group requests by request_id (each request lifecycle stays strictly isolated!)
    by_req_id: dict[str, list[VerifiedEventRecord]] = {}
    for req in requests:
        rid = req.event.object_ids.get("request_id") or req.event_id
        by_req_id.setdefault(rid, []).append(req)

    # Identify all local_only readbacks in the context (for unlinked-result reporting)
    bound_readback_ids = {
        lk.from_id
        for lk in accepted_links
        if lk.relation in ("result_for_request", "result_revision_of")
    }
    unbound_readbacks = [
        rec
        for rec in verified.events.values()
        if rec.event.kind == "readback"
        and rec.event_id not in bound_readback_ids
        and not any(f.name == "row_count" and f.value == "0" for f in rec.event.fields)
    ]

    for req_id, req_list in by_req_id.items():
        req_rec = req_list[0]
        req_event_ids = {r.event_id for r in req_list}

        # 1. Traverse accepted links for this specific request ONLY
        sel_recs: list[VerifiedEventRecord] = []
        nov_recs: list[VerifiedEventRecord] = []
        dec_recs: list[VerifiedEventRecord] = []
        exp_recs: list[VerifiedEventRecord] = []
        rb_recs: list[VerifiedEventRecord] = []
        ast_recs: list[VerifiedEventRecord] = []

        for lk in accepted_links:
            if lk.relation == "request_for_leg" and lk.from_id in req_event_ids:
                dst = verified.events.get(lk.to_id)
                if dst:
                    if dst.event.kind == "selection":
                        sel_recs.append(dst)
                    elif dst.event.kind == "novation":
                        nov_recs.append(dst)
            elif lk.relation == "receipt_for_request" and lk.to_id in req_event_ids:
                src = verified.events.get(lk.from_id)
                if src:
                    if src.event.kind == "decision":
                        dec_recs.append(src)
                    elif src.event.kind == "expiry":
                        exp_recs.append(src)
            elif lk.relation == "result_for_request" and lk.to_id in req_event_ids:
                src = verified.events.get(lk.from_id)
                if src and src not in rb_recs:
                    rb_recs.append(src)
            elif lk.relation == "assertion_for_request" and lk.to_id in req_event_ids:
                src = verified.events.get(lk.from_id)
                if src and src not in ast_recs:
                    ast_recs.append(src)

        # If an accepted decision/expiry event explicitly names this request_id and was
        # never rejected by receipt_for_request checks (e.g. receiver/chronology OK),
        # recognize it even when the model used another relation label on the link.
        bad_rcp_from = {
            lk.from_id
            for lk in verified.links
            if lk.relation == "receipt_for_request" and lk.status in ("rejected", "conflict", "local_only")
        }
        req_rcv = req_rec.event.object_ids.get("receiver")
        for ev_rec in verified.events.values():
            if ev_rec.status != "accepted" or ev_rec.event_id in bad_rcp_from:
                continue
            if ev_rec.event.object_ids.get("request_id") != req_id:
                continue
            ev_rcv = ev_rec.event.object_ids.get("receiver")
            if ev_rcv and req_rcv and ev_rcv != req_rcv:
                continue
            if ev_rec.event.kind == "decision" and ev_rec not in dec_recs:
                dec_recs.append(ev_rec)
            elif ev_rec.event.kind == "expiry" and ev_rec not in exp_recs:
                exp_recs.append(ev_rec)

        # Follow selection -> novation (`selected_leg`)
        sel_ids = {s.event_id for s in sel_recs}
        for lk in accepted_links:
            if lk.relation == "selected_leg":
                if lk.from_id in sel_ids:
                    dst = verified.events.get(lk.to_id)
                    if dst and dst.event.kind == "novation" and dst not in nov_recs:
                        nov_recs.append(dst)
                elif lk.to_id in sel_ids:
                    src = verified.events.get(lk.from_id)
                    if src and src.event.kind == "novation" and src not in nov_recs:
                        nov_recs.append(src)

        # Follow result -> assertion (`assertion_for_result`)
        rb_ids = {r.event_id for r in rb_recs}
        for lk in accepted_links:
            if lk.relation == "assertion_for_result" and lk.to_id in rb_ids:
                src = verified.events.get(lk.from_id)
                if src and src not in ast_recs:
                    ast_recs.append(src)

        # Also check `result_revision_of` pointing to this request's source novation/selection
        # ONLY if the readback did NOT specify a DIFFERENT request_id!
        source_ids = {r.event_id for r in nov_recs + sel_recs}
        for lk in accepted_links:
            if lk.relation == "result_revision_of" and lk.to_id in source_ids:
                src = verified.events.get(lk.from_id)
                if src and src not in rb_recs:
                    rb_req = src.event.object_ids.get("request_id")
                    if not rb_req or rb_req == req_id:
                        rb_recs.append(src)
                        rb_ids.add(src.event_id)
                        for lk2 in accepted_links:
                            if lk2.relation == "assertion_for_result" and lk2.to_id == src.event_id:
                                a2 = verified.events.get(lk2.from_id)
                                if a2 and a2 not in ast_recs:
                                    ast_recs.append(a2)

        # Build concise object chain for this request
        chain_parts: list[str] = []
        if nov_recs:
            chain_parts.append(f"原腿 {_leg_display_label(nov_recs[0])}")
        elif sel_recs:
            chain_parts.append(f"选中腿 {_leg_display_label(sel_recs[0])}")
        sender = req_rec.event.object_ids.get("sender", "?")
        receiver = req_rec.event.object_ids.get("receiver", "?")
        chain_parts.append(f"转出申请 {req_id} ({sender}→{receiver})")
        if dec_recs:
            st = _event_field_map(dec_recs[0]).get("status", ("", None, []))[0]
            chain_parts.append(f"回执 {st}")
        elif exp_recs:
            chain_parts.append("收市过期 EXPIRED")
        if len(rb_recs) == 1:
            chain_parts.append(f"结果行 {_leg_display_label(rb_recs[0])}")
        result.object_chain.append(" → ".join(chain_parts))

        # 2. Lifecycle Confirmation & Conflict Checks (F03, D04)
        req_conflicts = [
            c
            for c in verified.conflicts
            if c.subject == req_id and c.reason in ("TERMINAL_CONFLICT", "CHRONOLOGICAL_INVERSION")
        ]
        rejected_rcp_links = [
            lk
            for lk in verified.links
            if lk.relation == "receipt_for_request"
            and lk.to_id in req_event_ids
            and lk.status in ("rejected", "conflict", "local_only")
        ]
        if req_conflicts:
            result.next_checks.append(
                f"核对 {req_id} 的冲突记录（{req_conflicts[0].reason}），确认唯一有效的终态与时序。"
            )
            result.limitations.append(req_conflicts[0].reason.lower())
        elif exp_recs:
            # Explicit EXPIRED at closing -> NO receiving_confirmation gap! (F03 & D04)
            rules = _select_rule_ids(pack_rules, "give_up_expiry", products=products)
            result.rule_ids_applied.extend(rules)
        elif not dec_recs:
            # Missing independent receiving confirmation (even if assertion claims ACCEPTED/REJECTED! D04)
            gap_reason = "NO_RECEIPT"
            detail = f"{req_id} 仅有受理/申请记录，缺少独立的接收方确认回执或收市过期观察。"
            ev_spans = list(req_rec.event.evidence)
            if rejected_rcp_links:
                gap_reason = rejected_rcp_links[0].reason
                ev_spans = list(dict.fromkeys([*ev_spans, *rejected_rcp_links[0].evidence]))[:16]
                if gap_reason == "RECEIVER_MISMATCH":
                    detail = f"{req_id} 存在接收方不匹配的回执记录（预期接收方 {receiver}），已拒绝归属并保留局部观察。"
                elif gap_reason == "OTHER_REQUEST":
                    detail = f"{req_id} 缺少本申请对应的接收回执（其他申请回执不可替代）。"
                elif gap_reason == "AMBIGUOUS_REQUEST":
                    detail = f"{req_id} 存在多条冲突登记，无法唯一归属回执。"
            rules = _select_rule_ids(pack_rules, "give_up_receipt", products=products)
            result.rule_ids_applied.extend(rules)
            result.gaps.append(
                GapItem(
                    gap_id=next_gap_id(),
                    kind="receiving_confirmation",
                    target=req_id,
                    detail=detail,
                    reason=gap_reason,
                    next_check=f"核对 {req_id} 对应的接收方（{receiver}）确认回执（Decision receipt / GIVE_RECEIPT）或收市过期查询记录。",
                    evidence=ev_spans[:16],
                    rule_ids=rules,
                )
            )
            result.next_checks.append(
                f"核对 {req_id} 对应的接收方（{receiver}）确认回执或收市过期查询记录。"
            )

        # 3. Result Readback & Binding Quality Checks (missing / ambiguous / revision mismatch / unbound)
        failed_result_links = [
            lk
            for lk in verified.links
            if lk.relation in ("result_for_request", "result_revision_of")
            and (lk.to_id in req_event_ids or lk.to_id in source_ids)
            and lk.status in ("rejected", "local_only")
        ]
        empty_rbs = [
            r for r in rb_recs if any(f.name == "row_count" and f.value == "0" for f in r.event.fields)
        ]
        raw_non_empty_rbs = [r for r in rb_recs if r not in empty_rbs]
        # Collapse deterministic + model duplicate readbacks pointing to the exact same overlapping log row
        non_empty_rbs: list[VerifiedEventRecord] = []
        for rec in raw_non_empty_rbs:
            rec_fmap = _event_field_map(rec)
            merged = False
            for existing in non_empty_rbs:
                ex_fmap = _event_field_map(existing)
                spans_overlap = any(
                    a.ref == b.ref and not (a.end <= b.start or b.end <= a.start)
                    for a in rec.event.evidence
                    for b in existing.event.evidence
                )
                shared = set(rec_fmap) & set(ex_fmap)
                if spans_overlap and shared and all(rec_fmap[k][0] == ex_fmap[k][0] for k in shared):
                    merged = True
                    break
            if not merged:
                non_empty_rbs.append(rec)

        # Case 3a: Explicit 0 rows returned
        if empty_rbs and not non_empty_rbs:
            rules = _select_rule_ids(pack_rules, "give_up_result", products=products)
            result.rule_ids_applied.extend(rules)
            result.discrepancies.append(
                Discrepancy(
                    discrepancy_id=next_disc_id(),
                    target_object=req_id,
                    field="row_count",
                    expected_value="1",
                    expected_origin=f"申请 {req_id} 预期产生 1 条结果行",
                    readback_value="0",
                    status="missing_result",
                    first_visible_at=f"{empty_rbs[0].event.event_time or ''} 独立结果查询返回 0 行".strip(),
                    evidence=list(empty_rbs[0].event.evidence)[:16],
                    rule_ids=rules,
                )
            )
            result.gaps.append(
                GapItem(
                    gap_id=next_gap_id(),
                    kind="missing_result",
                    target=req_id,
                    detail=f"{req_id} 独立结果查询返回 0 行，缺少目标结果记录。",
                    reason="NO_RESULT_ROWS",
                    next_check=f"核对 {req_id} 查询范围、时间窗口及目标清算交易是否已生成。",
                    evidence=list(empty_rbs[0].event.evidence)[:16],
                    rule_ids=rules,
                )
            )
            result.next_checks.append(f"核对 {req_id} 查询范围及目标结果行是否生成。")
            continue

        # Case 3b: Ambiguous multiple candidate rows or failed revision/mapping link
        ambig_links = [lk for lk in failed_result_links if lk.reason == "AMBIGUOUS_TARGET"]
        rev_mismatch_links = [lk for lk in failed_result_links if lk.reason == "REVISION_MISMATCH"]

        if ambig_links or len(non_empty_rbs) > 1:
            spans = list(
                dict.fromkeys(
                    [s for lk in ambig_links for s in lk.evidence]
                    + [s for r in non_empty_rbs for s in r.event.evidence]
                )
            )[:16] or list(req_rec.event.evidence)
            row_count = len(ambig_links[0].alternatives) if ambig_links and ambig_links[0].alternatives else len(non_empty_rbs)
            rules = _select_rule_ids(pack_rules, "give_up_result", products=products)
            result.rule_ids_applied.extend(rules)
            result.discrepancies.append(
                Discrepancy(
                    discrepancy_id=next_disc_id(),
                    target_object=req_id,
                    field="result_row",
                    expected_value="unique_row",
                    readback_value=f"{row_count} candidate rows",
                    status="ambiguous_target",
                    first_visible_at="结果查询返回多个候选行（缺少唯一绑定键）",
                    evidence=spans,
                    rule_ids=rules,
                )
            )
            result.gaps.append(
                GapItem(
                    gap_id=next_gap_id(),
                    kind="ambiguous_result",
                    target=req_id,
                    detail=f"{req_id} 存在 {row_count} 条候选结果行，缺少唯一主键区分，已保留局部读数并停止差值计算。",
                    reason="AMBIGUOUS_TARGET",
                    next_check=f"补充 {req_id} 结果行的唯一主键或修订映射关系，区分多条候选记录。",
                    evidence=spans,
                    rule_ids=rules,
                )
            )
            result.next_checks.append(f"补充 {req_id} 结果行的唯一映射键，区分多条候选记录。")
            result.limitations.append("ambiguous_result_target")
            continue

        if rev_mismatch_links and not non_empty_rbs:
            spans = list(dict.fromkeys([*req_rec.event.evidence, *rev_mismatch_links[0].evidence]))[:16]
            result.gaps.append(
                GapItem(
                    gap_id=next_gap_id(),
                    kind="unbound_result",
                    target=req_id,
                    detail=f"{req_id} 回执/映射对应的修订版本与查询读回修订不一致，已保留局部读数，不发布唯一绑定。",
                    reason="REVISION_MISMATCH",
                    next_check=f"核对 {req_id} 回执修订与后续修订链，确认读回记录是否对应本次转出。",
                    evidence=spans,
                )
            )
            result.next_checks.append(f"核对 {req_id} 回执修订与读回修订的演变链。")
            result.limitations.append("result_revision_mismatch")
            continue

        # Find assertions belonging to this request's trade/leg even when readback was removed or unbound!
        req_trade = req_rec.event.object_ids.get("trade")
        req_leg = req_rec.event.object_ids.get("leg")
        for rec in verified.events.values():
            if rec.event.kind != "assertion" or rec in ast_recs:
                continue
            if rec.event.object_ids.get("target"):
                continue
            a_req = rec.event.object_ids.get("request_id")
            if a_req and a_req != req_id:
                continue
            if a_req == req_id:
                ast_recs.append(rec)
            elif not a_req and req_leg and rec.event.object_ids.get("leg") == req_leg and (
                not req_trade or not rec.event.object_ids.get("trade") or rec.event.object_ids.get("trade") == req_trade
            ):
                ast_recs.append(rec)

        # Case 3c: Unbound local readbacks exist (e.g. "删除映射") -> do NOT force bind!
        if not non_empty_rbs and unbound_readbacks:
            relevant_unbound = [
                r
                for r in unbound_readbacks
                if (not r.event.object_ids.get("request_id") or r.event.object_ids.get("request_id") == req_id)
                and (not req_trade or not r.event.object_ids.get("trade") or r.event.object_ids.get("trade") == req_trade)
                and (not req_leg or not r.event.object_ids.get("leg") or r.event.object_ids.get("leg") == req_leg)
            ]
            if relevant_unbound:
                spans = list(dict.fromkeys([*req_rec.event.evidence, *relevant_unbound[0].event.evidence]))[:16]
                result.gaps.append(
                    GapItem(
                        gap_id=next_gap_id(),
                        kind="unbound_result",
                        target=req_id,
                        detail=f"存在局部结果读回记录，但缺少指向 {req_id} 或原腿的显式映射，已保留局部读数且不作唯一归属。",
                        reason="UNBOUND_RESULT_ROW",
                        next_check=f"补充 {req_id} 到目标结果行的显式映射（申请号或来源修订），再核对字段差异。",
                        evidence=spans,
                    )
                )
                result.next_checks.append(f"补充 {req_id} 到结果行的显式映射后再核对字段。")
                result.limitations.append("result_mapping_missing")
                continue

        # Case 3d: No independent readback at all, ONLY assertion(s) exist (P2-4 "删除查询")
        if not non_empty_rbs:
            non_status_assertions = [
                a for a in ast_recs if any(_canonical_field_name(f.name) != "status" for f in a.event.fields)
            ]
            if non_status_assertions:
                ast = non_status_assertions[0]
                exp_map = _event_field_map(ast, role_filter={"expected"})
                act_map = _event_field_map(ast, role_filter={"actual"})
                target_label = _leg_display_label(ast) if ast.event.object_ids.get("leg") or ast.event.object_ids.get("clearing_trade") else req_id
                source_origin = _describe_source_origin(nov_recs, sel_recs)
                for fname in CHECKED_TRADE_FIELDS:
                    if fname == "status":
                        continue
                    if fname not in exp_map and fname not in act_map:
                        continue
                    e_val, e_unit, e_spans = exp_map.get(fname, (None, None, []))
                    a_val, a_unit, a_spans = act_map.get(fname, (None, None, []))
                    spans = list(dict.fromkeys([*e_spans, *a_spans]))[:16] or list(ast.event.evidence)
                    time_prefix = f"{ast.event.event_time} " if ast.event.event_time else ""
                    first_vis = f"{time_prefix}仅见于测试断言（缺少独立结果查询读回）"
                    result.discrepancies.append(
                        Discrepancy(
                            discrepancy_id=next_disc_id(),
                            target_object=target_label,
                            field=fname,
                            expected_value=e_val,
                            expected_origin=source_origin.get(fname),
                            readback_value=None,
                            assertion_actual=a_val,
                            unit=a_unit or e_unit,
                            difference=None,
                            first_visible_at=first_vis,
                            status="assertion_only",
                            evidence=spans,
                            rule_ids=_select_rule_ids(pack_rules, "give_up_result", products=products),
                        )
                    )
                    if result.first_visible_discrepancy is None:
                        result.first_visible_discrepancy = first_vis
                result.gaps.append(
                    GapItem(
                        gap_id=next_gap_id(),
                        kind="missing_readback",
                        target=target_label,
                        detail=f"{target_label} 仅存在测试断言记录，缺少独立结果查询读回，不能将断言实际值充当独立读回。",
                        reason="ASSERTION_ONLY_NO_READBACK",
                        next_check=f"补充 {req_id} 对应的独立结果查询读回，核实断言实际值是否与清算结果一致。",
                        evidence=list(ast.event.evidence)[:16],
                    )
                )
                result.next_checks.append(f"补充 {req_id} 对应的独立结果查询读回。")
                result.limitations.append("assertion_only_no_readback")
            continue

        # --------------------------------------------------------------
        # Case 3e: Unique bound independent readback row (`len(non_empty_rbs) == 1`)
        # --------------------------------------------------------------
        rb = non_empty_rbs[0]
        rb_fields = _event_field_map(rb)
        target_label = _leg_display_label(rb)

        # Build source leg & rule-derived expectations (separate from test assertion!)
        src_fields: dict[str, tuple[str, str | None, list[SpanRef]]] = {}
        if nov_recs:
            src_fields.update(_event_field_map(nov_recs[0]))
        if sel_recs:
            for k, v in _event_field_map(sel_recs[0], role_filter={"observed"}).items():
                src_fields.setdefault(k, v)
        sel_exp_origin = _event_field_map(sel_recs[0], role_filter={"expected_origin"}) if sel_recs else {}

        # Rule derivation for whole-leg Give-Up: series, side, lots, price preserved from source leg; account -> receiver
        rule_derived: dict[str, tuple[str, str | None]] = {}
        for preserved_field in ("series", "side", "lots", "price"):
            if preserved_field in src_fields:
                rule_derived[preserved_field] = (src_fields[preserved_field][0], src_fields[preserved_field][1])
        if receiver and receiver != "?":
            rule_derived["account"] = (receiver, None)

        source_origin = _describe_source_origin(nov_recs, sel_recs, req_id=req_id, receiver=receiver)

        # Aggregate test assertions bound to this result/request
        ast_expected: dict[str, tuple[str, str | None, list[SpanRef], str | None]] = {}
        ast_actual: dict[str, tuple[str, str | None, list[SpanRef], str | None]] = {}
        for ast in ast_recs:
            for k, (v, u, sp) in _event_field_map(ast, role_filter={"expected"}).items():
                ast_expected[k] = (v, u, sp, ast.event.event_time)
            for k, (v, u, sp) in _event_field_map(ast, role_filter={"actual"}).items():
                ast_actual[k] = (v, u, sp, ast.event.event_time)

        result_rules = _select_rule_ids(pack_rules, "give_up_result", products=products)
        expect_rules = _select_rule_ids(pack_rules, "give_up_expectation", products=products)

        for fname in CHECKED_TRADE_FIELDS:
            if fname == "status":
                continue
            has_rb = fname in rb_fields
            has_ast = fname in ast_expected or fname in ast_actual
            if not has_rb and not has_ast:
                continue

            # Check if this field slot already has a grounded value conflict in verify.py (P2-3)
            if _field_slot_is_conflicted(rb, fname, verified):
                conf_matches = [c for c in verified.conflicts if c.details.get("field") == fname]
                spans = list(dict.fromkeys([s for c in conf_matches for s in c.evidence]))[:16] or list(rb.event.evidence)
                result.discrepancies.append(
                    Discrepancy(
                        discrepancy_id=next_disc_id(),
                        target_object=target_label,
                        field=fname,
                        expected_value=ast_expected[fname][0] if fname in ast_expected else None,
                        expected_origin=source_origin.get(fname),
                        readback_value=rb_fields[fname][0] if has_rb else None,
                        assertion_actual=ast_actual[fname][0] if fname in ast_actual else None,
                        unit=rb_fields[fname][1] if has_rb else None,
                        difference=None,
                        first_visible_at="同一位置存在冲突的独立读回值，已撤回单一差值结论",
                        status="conflict",
                        evidence=spans,
                        rule_ids=result_rules,
                    )
                )
                result.next_checks.append(f"核对 {target_label} 字段 {fname} 的多条冲突读回记录。")
                continue

            rb_val, rb_unit, rb_spans = rb_fields.get(fname, (None, None, []))
            a_val, a_unit, a_spans, a_time = ast_actual.get(fname, (None, None, [], None))

            # Determine test expectation vs source/rule expectation
            if fname in ast_expected:
                e_val, e_unit, e_spans, e_time = ast_expected[fname]
                exp_origin_text = source_origin.get(fname) or "测试断言预期"
            elif fname in sel_exp_origin:
                e_val, e_unit, e_spans = sel_exp_origin[fname]
                e_time = sel_recs[0].event.event_time
                exp_origin_text = source_origin.get(fname) or "选中腿预期来源"
            elif fname in rule_derived:
                e_val, e_unit = rule_derived[fname]
                e_spans = src_fields[fname][2] if fname in src_fields else list(req_rec.event.evidence)
                e_time = None
                exp_origin_text = source_origin.get(fname) or "适用合同/原腿推导"
            else:
                e_val, e_unit, e_spans, e_time = None, None, [], None
                exp_origin_text = None

            merged_spans = list(dict.fromkeys([*rb_spans, *e_spans, *a_spans]))[:16]
            if not merged_spans:
                merged_spans = list(rb.event.evidence)[:16]

            # 3e-1: Independent readback vs Assertion actual CONFLICT (`assertion_only_change` probe!)
            if rb_val is not None and a_val is not None:
                if not units_compatible(rb_unit, a_unit):
                    result.discrepancies.append(
                        Discrepancy(
                            discrepancy_id=next_disc_id(),
                            target_object=target_label,
                            field=fname,
                            expected_value=e_val,
                            expected_origin=exp_origin_text,
                            readback_value=rb_val,
                            assertion_actual=a_val,
                            unit=f"{rb_unit} vs {a_unit}",
                            difference=None,
                            first_visible_at="读回与断言单位不兼容，停止计算",
                            status="incompatible_unit",
                            evidence=merged_spans,
                            rule_ids=result_rules,
                        )
                    )
                    continue
                if not _values_equal(fname, rb_val, a_val):
                    rb_t = rb.event.event_time or ""
                    a_t = a_time or ""
                    first_vis = f"{a_t} 断言实际值（{a_val}）与 {rb_t} 独立查询读回（{rb_val}）冲突".strip()
                    result.discrepancies.append(
                        Discrepancy(
                            discrepancy_id=next_disc_id(),
                            target_object=target_label,
                            field=fname,
                            expected_value=e_val,
                            expected_origin=exp_origin_text,
                            readback_value=rb_val,
                            assertion_actual=a_val,
                            unit=rb_unit or a_unit,
                            difference=None,
                            first_visible_at=first_vis,
                            status="conflict",
                            evidence=merged_spans,
                            rule_ids=result_rules,
                        )
                    )
                    result.extra_conflicts.append(
                        VerifiedFact(
                            fact_id=next_conflict_id(),
                            kind="conflict",
                            subject=target_label,
                            role="conflict",
                            value=f"readback {rb_val} vs assertion {a_val}",
                            unit=rb_unit or a_unit,
                            phase=a_t or rb_t or None,
                            event_time=a_t or rb_t or None,
                            business_date=rb.event.business_date,
                            revision=rb.event.revision,
                            status="conflict",
                            reason="VALUE_CONFLICT",
                            evidence=merged_spans,
                            origin="derived",
                            details={"field": fname, "readback": rb_val, "assertion_actual": a_val},
                        )
                    )
                    if result.first_visible_discrepancy is None:
                        result.first_visible_discrepancy = first_vis
                    result.next_checks.append(
                        f"核对 {target_label} 字段 {fname}：独立查询读回为 {rb_val}，而断言记录为 {a_val}，需确认断言是否读错了来源或快照。"
                    )
                    continue

            if rb_val is None or e_val is None:
                continue

            # 3e-2: Unit / Currency Compatibility Check (STOP arithmetic if incompatible!)
            if fname in NUMERIC_FIELDS and not units_compatible(rb_unit, e_unit):
                result.discrepancies.append(
                    Discrepancy(
                        discrepancy_id=next_disc_id(),
                        target_object=target_label,
                        field=fname,
                        expected_value=e_val,
                        expected_origin=exp_origin_text,
                        readback_value=rb_val,
                        assertion_actual=a_val,
                        unit=f"{e_unit} vs {rb_unit}",
                        difference=None,
                        first_visible_at="单位/币种口径不兼容，停止差值计算",
                        status="incompatible_unit",
                        evidence=merged_spans,
                        rule_ids=result_rules,
                    )
                )
                result.next_checks.append(f"核对 {target_label} 字段 {fname} 的计量单位或币种口径（{e_unit} 与 {rb_unit} 不兼容）。")
                result.limitations.append("incompatible_unit")
                continue

            # 3e-3: Exact Comparison & Decimal Arithmetic
            diff_str: str | None = None
            if fname in NUMERIC_FIELDS:
                d_rb, d_exp = parse_decimal(rb_val), parse_decimal(e_val)
                if d_rb is not None and d_exp is not None:
                    diff_str = _format_signed_decimal(d_rb - d_exp)

            if _values_equal(fname, rb_val, e_val):
                # Record match only for fields that were asserted or key lots/account fields
                if has_ast:
                    result.discrepancies.append(
                        Discrepancy(
                            discrepancy_id=next_disc_id(),
                            target_object=target_label,
                            field=fname,
                            expected_value=e_val,
                            expected_origin=exp_origin_text,
                            readback_value=rb_val,
                            assertion_actual=a_val,
                            unit=rb_unit or e_unit,
                            difference=diff_str,
                            status="match",
                            evidence=merged_spans,
                            rule_ids=result_rules,
                        )
                    )
                continue

            # Values differ! Distinguish WRONG TEST EXPECTATION vs GENUINE RESULT MISMATCH!
            rule_val_pair = rule_derived.get(fname)
            if (
                rule_val_pair is not None
                and _values_equal(fname, rb_val, rule_val_pair[0])
                and not _values_equal(fname, e_val, rule_val_pair[0])
            ):
                # Independent readback AND source leg/applicable contract AGREE, while test expectation disagrees!
                applied = sorted(set(result_rules + expect_rules))
                result.rule_ids_applied.extend(applied)
                origin_conflict = (
                    f"测试预期 {e_val} 与原腿/适用合同推导（{rule_val_pair[0]}）不一致"
                    + (f"（{source_origin[fname]}）" if fname in source_origin else "")
                )
                t_label = f"{a_time or rb.event.event_time or ''} 测试预期与独立读回/适用合同不一致".strip()
                result.discrepancies.append(
                    Discrepancy(
                        discrepancy_id=next_disc_id(),
                        target_object=target_label,
                        field=fname,
                        expected_value=e_val,
                        expected_origin=origin_conflict,
                        readback_value=rb_val,
                        assertion_actual=a_val,
                        unit=rb_unit or e_unit,
                        difference=diff_str,
                        first_visible_at=t_label,
                        status="expectation_mismatch",
                        evidence=merged_spans,
                        rule_ids=applied,
                    )
                )
                if result.first_visible_discrepancy is None:
                    result.first_visible_discrepancy = t_label
                result.next_checks.append(
                    f"核对 {target_label} 字段 {fname} 的测试预期构造来源与合同适用性（独立读回 {rb_val} 与原腿/适用合同一致，测试预期 {e_val} 不符，不能直接归因系统缺陷）。"
                )
                continue

            # Genuine field discrepancy (first visible in independent result readback!)
            result.rule_ids_applied.extend(result_rules)
            rb_time = rb.event.event_time
            first_vis = f"{rb_time} 独立结果查询" if rb_time else "独立结果查询"
            result.discrepancies.append(
                Discrepancy(
                    discrepancy_id=next_disc_id(),
                    target_object=target_label,
                    field=fname,
                    expected_value=e_val,
                    expected_origin=exp_origin_text,
                    readback_value=rb_val,
                    assertion_actual=a_val,
                    unit=rb_unit or e_unit,
                    difference=diff_str,
                    first_visible_at=first_vis,
                    status="mismatch",
                    evidence=merged_spans,
                    rule_ids=result_rules,
                )
            )
            if result.first_visible_discrepancy is None:
                result.first_visible_discrepancy = f"差异首次见于 {first_vis}（无法确认变化发生在哪一步）"
            result.next_checks.append(
                f"核对 {req_id} 对应的交易修订记录与测试预期来源（{target_label} 字段 {fname} 读回 {rb_val}，预期 {e_val}"
                + (f"，相差 {diff_str}" if diff_str else "")
                + "）。"
            )


def _describe_source_origin(
    nov_recs: list[VerifiedEventRecord],
    sel_recs: list[VerifiedEventRecord],
    *,
    req_id: str | None = None,
    receiver: str | None = None,
) -> dict[str, str]:
    origins: dict[str, str] = {}
    if nov_recs:
        lbl = _leg_display_label(nov_recs[0])
        for fname, (val, unit, _) in _event_field_map(nov_recs[0]).items():
            origins[fname] = f"原腿 {lbl} = {val}" + (f" {unit}" if unit else "")
    if sel_recs:
        lbl = _leg_display_label(sel_recs[0])
        for fname, (val, unit, _) in _event_field_map(sel_recs[0], role_filter={"expected_origin"}).items():
            origins[fname] = f"选中腿 {lbl} 预期来源 = {val}" + (f" {unit}" if unit else "")
    if req_id and receiver and receiver != "?":
        origins["account"] = f"申请 {req_id} 转出目标接收方 = {receiver}"
    return origins


def _run_ccd_checks(
    verified: VerificationOutcome,
    pack_rules: Any,
    result: DomainCheckResult,
    *,
    products: set[str] | None = None,
) -> None:
    """Execute CCD batch readiness checks (fixes D05: SUSPENDED/CANCELLED, merged rows, same-second rounds)."""
    batch_stats = [r for r in verified.events.values() if r.event.kind == "batch_status"]
    batch_blks = [r for r in verified.events.values() if r.event.kind == "batch_blockers"]
    ccd_asserts = [
        r for r in verified.events.values() if r.event.kind == "assertion" and r.event.object_ids.get("target")
    ]
    if not (batch_stats or batch_blks or ccd_asserts):
        return

    accepted_links = [lk for lk in verified.links if lk.status == "accepted"]
    ccd_status_rules = _select_rule_ids(pack_rules, "ccd_status", products=products)
    ccd_blk_rules = _select_rule_ids(pack_rules, "ccd_blockers", products=products)

    # Map (cycle, target, check_number) -> observed status events & linked blockers
    obs_by_key: dict[tuple[str, str, int | None], list[VerifiedEventRecord]] = {}
    for rec in batch_stats:
        key = (rec.event.object_ids.get("cycle", ""), rec.event.object_ids.get("target", ""), rec.event.check_number)
        obs_by_key.setdefault(key, []).append(rec)

    gap_idx = len(result.gaps)
    disc_idx = len(result.discrepancies)
    conf_idx = len(result.extra_conflicts)

    # 1. Check WAITING checks for bound blockers & EMPTY_WHILE_WAITING conflict
    for (cycle, target, chk), recs in obs_by_key.items():
        if not target or chk is None:
            continue
        statuses = {
            _event_field_map(r).get("status", ("", None, []))[0]
            for r in recs
        }
        statuses.discard("")
        if len(statuses) > 1:
            result.next_checks.append(f"核对 {target} 第 {chk} 轮检查冲突的状态记录（{' vs '.join(sorted(statuses))}）。")
            continue
        status = next(iter(statuses), "")
        rec_ids = {r.event_id for r in recs}
        bound_blks = [
            verified.events[lk.from_id]
            for lk in accepted_links
            if lk.relation == "blocker_for_check" and lk.to_id in rec_ids and lk.from_id in verified.events
        ]
        blk_values = [
            obs.value
            for b in bound_blks
            for obs in b.event.fields
            if obs.value is not None
        ]
        if status == "WAITING":
            if not bound_blks:
                gap_idx += 1
                result.rule_ids_applied.extend(ccd_blk_rules)
                result.gaps.append(
                    GapItem(
                        gap_id=f"gap:{gap_idx}",
                        kind="blockers",
                        target=f"{target} check #{chk}",
                        detail=f"{target} 第 {chk} 轮检查处于 WAITING，但缺少同轮次的 blockers 明细。",
                        reason="BLOCKERS_UNKNOWN",
                        next_check=f"核对 {cycle or 'CCD'} {target} 第 {chk} 轮检查对应的 blockers 列表。",
                        evidence=list(recs[0].event.evidence)[:16],
                        rule_ids=ccd_blk_rules,
                    )
                )
                result.next_checks.append(f"核对 {target} check #{chk} blockers 明细。")
            elif blk_values == ["none"]:
                conf_idx += 1
                spans = list(dict.fromkeys([*recs[0].event.evidence, *bound_blks[0].event.evidence]))[:16]
                result.extra_conflicts.append(
                    VerifiedFact(
                        fact_id=f"domain_conflict:{conf_idx}",
                        kind="conflict",
                        subject=target,
                        role="conflict",
                        value="EMPTY_WHILE_WAITING",
                        phase=f"check #{chk}",
                        check_number=chk,
                        business_date=recs[0].event.business_date,
                        status="conflict",
                        reason="EMPTY_WHILE_WAITING",
                        evidence=spans,
                        origin="derived",
                        details={"field": "blockers", "cycle": cycle},
                    )
                )
                result.next_checks.append(f"核对 {target} 第 {chk} 轮检查：状态为 WAITING 但 blockers 返回 none，存在冲突。")

    # 2. Check CCD assertions (including SUSPENDED, CANCELLED, FAILED, CHECKING_FAILED, WAITING, etc.)
    for ast in ccd_asserts:
        cycle = ast.event.object_ids.get("cycle", "")
        target = ast.event.object_ids.get("target", "")
        chk = ast.event.check_number
        exp_map = _event_field_map(ast, role_filter={"expected"})
        act_map = _event_field_map(ast, role_filter={"actual"})
        e_val = exp_map.get("status", (None, None, []))[0]
        a_val = act_map.get("status", (None, None, []))[0]
        if not e_val and not a_val:
            continue

        matching_obs = obs_by_key.get((cycle, target, chk), [])
        obs_val = None
        obs_spans: list[SpanRef] = []
        obs_time = None
        if matching_obs:
            obs_val = _event_field_map(matching_obs[0]).get("status", (None, None, []))[0]
            obs_spans = list(matching_obs[0].event.evidence)
            obs_time = matching_obs[0].event.event_time

        label = f"{target} check #{chk}" if chk is not None else target
        spans = list(dict.fromkeys([*obs_spans, *ast.event.evidence]))[:16]
        if obs_val and a_val and obs_val != a_val:
            status = "conflict"
            first_vis = f"{ast.event.event_time or ''} 断言实际状态（{a_val}）与独立观察（{obs_val}）冲突".strip()
        elif obs_val and e_val and obs_val != e_val:
            status = "mismatch"
            first_vis = f"{obs_time or ast.event.event_time or ''} 观察状态 {obs_val} 与预期 {e_val} 不符".strip()
        elif not obs_val and e_val and a_val and e_val != a_val:
            status = "assertion_only"
            first_vis = f"{ast.event.event_time or ''} 仅见于断言（预期 {e_val}，实测 {a_val}）".strip()
        else:
            status = "match"
            first_vis = None

        disc_idx += 1
        result.rule_ids_applied.extend(ccd_status_rules)
        result.discrepancies.append(
            Discrepancy(
                discrepancy_id=f"disc:{disc_idx}",
                target_object=label,
                field="status",
                expected_value=e_val,
                readback_value=obs_val,
                assertion_actual=a_val,
                first_visible_at=first_vis,
                status=status,
                evidence=spans,
                rule_ids=ccd_status_rules,
            )
        )
        if first_vis and status != "match" and result.first_visible_discrepancy is None:
            result.first_visible_discrepancy = first_vis
        if status != "match":
            result.next_checks.append(f"核对 {label} 状态（预期 {e_val}，实测 {a_val or obs_val}）及上游依赖检查记录。")

    # Record CCD object chain
    if not result.object_chain:
        parts = []
        for (cycle, target, chk), recs in obs_by_key.items():
            st = _event_field_map(recs[0]).get("status", ("", None, []))[0]
            parts.append(f"{cycle + ' ' if cycle else ''}{target}" + (f" #{chk}" if chk else "") + f"={st}")
        if parts:
            result.object_chain.append(" | ".join(parts[:6]))


def run_domain_checks(
    context: InvestigationContext,
    verified: VerificationOutcome,
    *,
    pack_rules: Any = None,
    pack_digest: str | None = None,
    pack_version: str | None = None,
) -> DomainCheckResult:
    """Run all applicable Give-Up and CCD executable domain checks on verified observations."""
    target_summary = f"调查目标：{context.scenario[:240]}"
    result = DomainCheckResult(target_summary=target_summary)

    products = _visible_products(verified)
    _annotate_fact_rules(verified, pack_rules, products, result)
    _run_give_up_checks(context, verified, pack_rules, result, products=products)
    _run_ccd_checks(verified, pack_rules, result, products=products)

    # Deduplicate next_checks, limitations, and rule_ids_applied
    result.next_checks = list(dict.fromkeys(result.next_checks))
    result.limitations = list(dict.fromkeys(result.limitations))
    result.rule_ids_applied = sorted(set(result.rule_ids_applied))

    # Determine overall outcome cleanly
    all_conflicts = list(verified.conflicts) + list(result.extra_conflicts)
    if context.coverage == "denied":
        result.outcome = "DENIED"
    elif context.coverage in ("changed", "invalid"):
        result.outcome = "INVALID"
        code = "source_changed" if context.coverage == "changed" else "invalid_coverage"
        if code not in result.limitations:
            result.limitations.append(code)
    elif context.coverage in ("partial", "empty", "timeout", "unavailable"):
        result.outcome = "PARTIAL" if context.coverage == "partial" else "EVIDENCE_GAP"
    elif all_conflicts or any(d.status == "conflict" for d in result.discrepancies):
        result.outcome = "CONFLICT"
    elif result.gaps or any(d.status in ("assertion_only", "ambiguous_target", "missing_result") for d in result.discrepancies):
        result.outcome = "EVIDENCE_GAP"
    else:
        result.outcome = "COMPLETE"

    return result
