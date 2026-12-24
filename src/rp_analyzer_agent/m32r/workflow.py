"""Unified fixed investigation workflow for M3.2-R study arms (R-S, R-B, R-C, R-D0, R-D, R-E).

All arms share the exact same authorized context, independent verifier,
revocation withdrawal, and Chinese API Report v1 projection:
- ``R-S``: ``extract_structured`` -> ``verify_proposals`` -> ``run_domain_checks``
- ``R-B`` / ``R-C``: shared structured base + model ``proposals`` -> base verification ONLY
- ``R-D0`` / ``R-D``: shared structured base + exact ``proposals`` -> full verification + domain tools
- ``R-E``: frozen ``R-D`` result + ``explanation`` -> ``verify_explanation`` (never alters ``facts_digest``)
"""

from __future__ import annotations

from collections.abc import Callable
from importlib import import_module
import json
import os
from pathlib import Path
import re
from typing import Any

from rp_analyzer_agent.service.trace import annotate, span

from .contracts import (
    CONTRACT_VERSION,
    ContextFragment,
    ExplanationProposal,
    InvestigationContext,
    InvestigationResult,
    ProposalBundle,
    StudyArm,
    compute_facts_digest,
    normalize_newlines,
)
from .domain_tools import (
    UNREADABLE_COVERAGES,
    infer_context_clearing_scope,
    run_domain_checks,
)
from .render import project_to_business, withdraw_denied_owners
from .simple import extract_structured
from .verify import verify_explanation, verify_proposals

ProposalProvider = Callable[[InvestigationContext, StudyArm, Any], ProposalBundle | None]
ExplanationProvider = Callable[[InvestigationContext, InvestigationResult, Any], ExplanationProposal | None]

_REF_PARSE_RE = re.compile(r"^item:(\d+)(?::page:(\d+):log:(\d+))?$")


def _map_selected_give_up_rules(
    selected: Any,
    *,
    applicable_products: list[str],
) -> dict[str, Any]:
    """Translate a ``give_up_pack.PackSelection`` into executable rule categories."""
    if getattr(selected, "reason", None) != "SELECTED" or not getattr(selected, "rules", None):
        return {
            "give_up_request": [],
            "give_up_receipt": [],
            "give_up_expiry": [],
            "give_up_result": [],
            "give_up_expectation": [],
            "give_up_holding": [],
            "ccd_status": [],
            "ccd_blockers": [],
            "applicable_products": list(applicable_products),
            "_selected": selected,
            "_reason": getattr(selected, "reason", "OUT_OF_SCOPE"),
            "_in_scope": False,
        }
    active_ids = {r.id for r in selected.rules}
    return {
        "give_up_request": [r for r in ("GU2R-01",) if r in active_ids],
        "give_up_receipt": [r for r in ("GU2R-02", "GU2R-03") if r in active_ids],
        "give_up_expiry": [r for r in ("GU2R-03",) if r in active_ids],
        "give_up_result": [r for r in ("GU2R-04", "GU2R-05", "GU2R-08") if r in active_ids],
        "give_up_expectation": [r for r in ("GU2R-06", "GU2R-08") if r in active_ids],
        "give_up_holding": [r for r in ("GU2R-07",) if r in active_ids],
        "ccd_status": [],
        "ccd_blockers": [],
        "applicable_products": list(applicable_products),
        "_selected": selected,
        "_reason": "SELECTED",
        "_in_scope": True,
    }


def resolve_pack_rules(
    pack_rules: Any = None,
    pack_digest: str | None = None,
    pack_version: str | None = None,
    *,
    product: str | None = None,
    project: str = "mcs_lab",
    attempt: str = "original",
    run: str = "single",
    operation: str = "trade_give_up",
    environment: str = "MCS_LAB",
    revision: str | None = None,
    authorized: bool = True,
    allow_synthetic_contract: bool = True,
    business_date: str = "",
) -> tuple[Any, str | None, str | None]:
    """Load independently reviewed Give-Up domain rules with per-target dynamic scoping.

    Never hardcodes a clearing product to authorize out-of-scope targets. When
    ``product`` is provided, immediately evaluates ``give_up_pack.select_pack_rules``
    against that product. When ``product`` is omitted, verifies manifest integrity,
    independent review sign-off, and non-product scope constraints and attaches a
    ``_select_for_target`` callback so ``domain_tools`` evaluates each target leg's
    actual product through real ``give_up_pack.select_pack_rules``.
    """
    if authorized is not True:
        return None, pack_digest, pack_version
    if pack_rules is not None:
        return pack_rules, pack_digest, pack_version
    if not pack_digest:
        return None, None, None
    for module_name in (
        "rp_analyzer_agent.domains.clearing.give_up_pack",
        "rp_analyzer_agent.m32r.give_up_pack",
    ):
        try:
            mod = import_module(module_name)
        except ImportError:
            continue
        mod_digest = getattr(mod, "PACK_DIGEST", None)
        mod_version = getattr(mod, "PACK_VERSION", None)
        if not (mod_digest and mod_digest == pack_digest):
            continue
        if pack_version is not None and mod_version and pack_version != mod_version:
            return None, pack_digest, pack_version
        selector = getattr(mod, "select_pack_rules", None)
        scope_cls = getattr(mod, "PackScope", None)
        mcs_rev = getattr(mod, "MCS_REVISION", None)
        load_pack_fn = getattr(mod, "load_pack", None)
        if callable(selector) and scope_cls is not None and mcs_rev:
            pack_product: str | None = None
            effective_revision = mcs_rev if revision is None else revision
            if callable(load_pack_fn):
                try:
                    loaded = load_pack_fn(expected_digest=pack_digest)
                    pack_product = getattr(getattr(loaded, "meta", None), "product", None)
                except Exception:
                    return None, mod_digest, pack_version or mod_version
            applicable_products = [pack_product] if pack_product else []

            def select_for_target(
                *,
                target_product: str | None,
                target_operation: str = operation,
                target_business_date: str = business_date,
                target_authorized: bool = authorized,
                target_attempt: str = attempt,
                target_run: str = run,
                target_project: str = project,
                target_environment: str = environment,
                target_revision: str = effective_revision,
                target_allow_synthetic: bool = allow_synthetic_contract,
            ) -> dict[str, Any]:
                # Always invoke real give_up_pack.select_pack_rules with the target's actual product
                chosen_product = (target_product or "").strip().upper()
                selected = selector(
                    scope_cls(
                        project=target_project,
                        attempt=target_attempt,
                        run=target_run,
                        product=chosen_product,
                        operation=target_operation,
                        business_date=target_business_date,
                        environment=target_environment,
                        revision=target_revision,
                        authorized=target_authorized,
                        allow_synthetic_contract=target_allow_synthetic,
                    ),
                    "*",
                    expected_digest=pack_digest,
                )
                return _map_selected_give_up_rules(
                    selected,
                    applicable_products=applicable_products,
                )

            if product is not None:
                mapped = select_for_target(target_product=product)
                if not mapped.get("_in_scope"):
                    return None, mod_digest, pack_version or mod_version
                mapped["_select_for_target"] = select_for_target
                return mapped, mod_digest, pack_version or mod_version

            # Product not yet bound at call site: verify manifest, review sign-off,
            # authorization, revision, environment, and operation against manifest metadata,
            # then bind per-target dynamic selector for runtime target-leg evaluation.
            if not pack_product:
                return None, mod_digest, pack_version or mod_version
            baseline = select_for_target(target_product=pack_product)
            if not baseline.get("_in_scope"):
                return None, mod_digest, pack_version or mod_version
            baseline["_select_for_target"] = select_for_target
            return baseline, mod_digest, pack_version or mod_version

        loader = getattr(mod, "load_rules", None) or getattr(mod, "active_rules", None)
        if callable(loader):
            return loader(pack_digest), mod_digest, pack_version or mod_version
        rules = getattr(mod, "RULES", None)
        if rules is not None:
            return rules, mod_digest, pack_version or mod_version
    return None, pack_digest, pack_version


def rules_payload_for_arm(
    arm: str,
    pack_digest: str | None = None,
    *,
    context: InvestigationContext | None = None,
    target_product: str | None = None,
    pack_scope: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return the exact model-visible ``reference_clauses`` dict for an arm.

    - ``R-B`` / ``R-D0`` / ``R-S``: always empty ``{}`` (strict B/C parity baseline).
    - ``R-C`` / ``R-D`` / ``R-E``: approved rule meanings and evidence requirements
      only (from ``give_up_pack.rules_for_model``), excluding examples/tests/internals.
    - When ``context`` is supplied, omits unconfirmed rule prompts (returns ``{}``)
      whenever the attempt's clearing product or operation cannot be uniquely confirmed
      as in-scope prior to prompt generation (e.g. FX, unknown, mixed FX+IF, or CCD).
    """
    if arm not in ("R-C", "R-D", "R-E"):
        return {}
    if not pack_digest:
        try:
            mod = import_module("rp_analyzer_agent.domains.clearing.give_up_pack")
            pack_digest = getattr(mod, "PACK_DIGEST", None)
        except ImportError:
            return {}
    scope_kwargs = dict(pack_scope or {})
    if context is not None and context.coverage in UNREADABLE_COVERAGES:
        return {}
    if target_product is not None:
        scope_kwargs["product"] = target_product
    elif context is not None:
        inferred_product, inferred_operation = infer_context_clearing_scope(context)
        if inferred_operation != "trade_give_up" or inferred_product is None:
            return {}
        scope_kwargs["product"] = inferred_product
        scope_kwargs.setdefault("operation", inferred_operation)
        scope_kwargs.setdefault("attempt", context.attempt_id or "original")

    resolved, _, _ = resolve_pack_rules(pack_digest=pack_digest, **scope_kwargs)
    if not isinstance(resolved, dict) or "_selected" not in resolved or not resolved.get("_in_scope", True):
        return {}
    try:
        mod = import_module("rp_analyzer_agent.domains.clearing.give_up_pack")
        to_model = getattr(mod, "rules_for_model", None)
    except ImportError:
        return {}
    if not callable(to_model):
        return {}
    items = to_model(resolved["_selected"])
    return {
        item["id"]: {
            "version": item["version"],
            "scope": item["scope"],
            "meaning": item["meaning"],
            "evidence": item["evidence"],
        }
        for item in items
    }


def build_frozen_facts_payload(
    context: InvestigationContext,
    rd_result: InvestigationResult,
) -> dict[str, Any]:
    """Serialize frozen verified R-D outputs into the exact schema accepted by ``build_explanation_request``."""
    return {
        "facts_digest": rd_result.facts_digest,
        "target_summary": rd_result.target_summary,
        "object_chain": list(rd_result.object_chain),
        "first_visible_discrepancy": rd_result.first_visible_discrepancy,
        "facts": [
            f.model_dump(mode="json")
            for f in rd_result.facts
            if f.status in ("accepted", "local_only")
        ],
        "links": [
            lk.model_dump(mode="json")
            for lk in rd_result.links
            if lk.status in ("accepted", "local_only")
        ],
        "discrepancies": [d.model_dump(mode="json") for d in rd_result.discrepancies],
        "conflicts": [c.model_dump(mode="json") for c in rd_result.conflicts],
        "gaps": [g.model_dump(mode="json") for g in rd_result.gaps],
        "coverage": context.coverage,
        "omissions": list(context.omissions),
        "limitations": list(rd_result.limitations),
        "outcome": rd_result.outcome,
    }


def _detect_page_gaps(pages_read: list[int], *, complete_pages: bool) -> list[str]:
    """Detect non-contiguous or incomplete page sequences (e.g. 19/20/21/40/41+ pagination)."""
    notes: list[str] = []
    if pages_read:
        unique_sorted = sorted(set(pages_read))
        expected = set(range(1, unique_sorted[-1] + 1))
        for missing in sorted(expected - set(unique_sorted)):
            notes.append(f"missing_page_{missing}")
    if not complete_pages and not notes:
        notes.append("incomplete_pages")
    return notes


def build_context_from_service(
    visible: Any,
    refs: dict[str, str],
    omissions: list[str],
    *,
    attempt_id: str = "original",
    cutoff: str | None = None,
    ledger: Any = None,
) -> InvestigationContext:
    """Translate service materialized ``Visible`` fragments and ledger metadata into ``InvestigationContext``."""
    ingested_by_log_id: dict[int, str] = {}
    pages_seen: set[int] = set()
    owner_observed_logs: dict[Any, set[int]] = {}
    owner_expected_total: dict[Any, int] = {}
    if ledger is not None and hasattr(ledger, "journal"):
        for entry in ledger.journal():
            if entry.get("purpose") == "observe" and entry.get("outcome") == "ok" and entry.get("operation") == "logs":
                if isinstance(entry.get("page"), int) and entry["page"] >= 1:
                    pages_seen.add(entry["page"])
                owner = entry.get("target")
                body = entry.get("response") or {}
                page_meta = body.get("page") or {}
                total = page_meta.get("totalElements")
                if isinstance(total, int) and total >= 0:
                    owner_expected_total[owner] = max(owner_expected_total.get(owner, 0), total)
                for row in body.get("content", []):
                    lid = row.get("id")
                    ts = row.get("time")
                    if isinstance(lid, int):
                        owner_observed_logs.setdefault(owner, set()).add(lid)
                        if isinstance(ts, str):
                            ingested_by_log_id[lid] = ts

    fragments: list[ContextFragment] = []
    for frag in getattr(visible, "fragments", []):
        source_ref = refs.get(frag.ref, frag.ref)
        item_id: int | None = None
        page: int | None = None
        log_id: int | None = None
        if m := _REF_PARSE_RE.fullmatch(source_ref):
            item_id = int(m.group(1))
            if m.group(2):
                page = int(m.group(2))
                pages_seen.add(page)
            if m.group(3):
                log_id = int(m.group(3))
        norm_text = normalize_newlines(frag.text)
        has_header = bool(re.search(r"(?:trade|leg|account|lots|price|target|status)\s*[|\t]", norm_text, re.I))
        fragments.append(
            ContextFragment(
                ref=frag.ref,
                kind=frag.kind,
                text=norm_text,
                source_ref=source_ref,
                item_id=item_id,
                page=page,
                log_id=log_id,
                ingested_at=ingested_by_log_id.get(log_id) if log_id is not None else None,
                has_table_header=has_header,
            )
        )

    coverage = getattr(visible, "coverage", "complete")
    sorted_pages = sorted(pages_seen)
    complete_pages = coverage == "complete"
    merged_omissions = list(omissions)

    # Check if ledger reported more totalElements than observed across all read pages (e.g. 21 or 41 entries)
    for owner, expected_total in owner_expected_total.items():
        if len(owner_observed_logs.get(owner, set())) < expected_total:
            complete_pages = False
            if coverage == "complete":
                coverage = "partial"
            merged_omissions.append("incomplete_pages")

    for note in _detect_page_gaps(sorted_pages, complete_pages=complete_pages):
        complete_pages = False
        if coverage == "complete":
            coverage = "partial"
        if note not in merged_omissions:
            merged_omissions.append(note)

    return InvestigationContext(
        scenario=normalize_newlines(getattr(visible, "scenario", "Original failure"))[:512] or "Original failure",
        attempt_id=str(attempt_id),
        cutoff=cutoff,
        coverage=coverage,
        fragments=fragments,
        omissions=list(dict.fromkeys(merged_omissions)),
        pages_read=sorted_pages,
        complete_pages=complete_pages,
    )


def run_investigation(
    context: InvestigationContext,
    *,
    arm: StudyArm = "R-S",
    proposals: ProposalBundle | None = None,
    explanation: ExplanationProposal | None = None,
    pack_rules: Any = None,
    pack_digest: str | None = None,
    pack_version: str | None = None,
    denied_owners: set[int] | None = None,
    rd_result: InvestigationResult | None = None,
    model_meta: dict[str, Any] | None = None,
    fallback: bool = False,
    pack_scope: dict[str, Any] | None = None,
) -> InvestigationResult:
    """Execute the unified fixed M3.2-R workflow for the selected study arm."""
    if arm == "R-A":
        raise ValueError("R-A is reserved for the frozen historical checkout and does not run in M3.2-R")

    effective_scope = dict(pack_scope or {})
    effective_scope.setdefault("attempt", context.attempt_id or "original")
    if context.coverage in UNREADABLE_COVERAGES:
        effective_scope["authorized"] = False
    scope_authorized = (
        effective_scope.get("authorized", True) is True
        and context.coverage not in UNREADABLE_COVERAGES
    )

    resolved_rules, resolved_digest, resolved_version = resolve_pack_rules(
        pack_rules=pack_rules,
        pack_digest=pack_digest,
        pack_version=pack_version,
        **effective_scope,
    )

    # ------------------------------------------------------------------
    # R-E: Frozen R-D facts + verified explanation (NEVER alters facts!)
    # ------------------------------------------------------------------
    if arm == "R-E":
        base_rd = rd_result
        if base_rd is None:
            base_rd = run_investigation(
                context,
                arm="R-D",
                proposals=proposals,
                pack_rules=resolved_rules,
                pack_digest=resolved_digest,
                pack_version=resolved_version,
                denied_owners=denied_owners,
                model_meta=model_meta,
                fallback=fallback,
                pack_scope=effective_scope,
            )
        elif denied_owners:
            base_rd = withdraw_denied_owners(base_rd, context, denied_owners)

        frozen_digest = base_rd.facts_digest
        if explanation is None:
            limits = list(dict.fromkeys([*base_rd.limitations, "model_fallback"]))
            return base_rd.model_copy(
                update={
                    "arm": "R-E",
                    "hypotheses": [],
                    "fallback": True,
                    "limitations": limits,
                    "model_meta": {**base_rd.model_meta, **(model_meta or {}), "explanation_fallback": True},
                }
            )

        with span("verify_explanation", arm="R-E", count=len(explanation.hypotheses)):
            frag_item_ids = {f.ref: f.item_id for f in context.fragments}
            verified_hyps, refined_next, exp_decisions = verify_explanation(
                base_rd,
                explanation,
                context.ref_map(),
                denied_owners=denied_owners,
                frag_item_ids=frag_item_ids,
            )
            annotate(after=len(verified_hyps), decision="ACCEPT" if verified_hyps else "SKIP")

        # Hard invariant check: R-E MUST NOT alter frozen R-D facts_digest!
        recomputed = compute_facts_digest(
            base_rd.facts,
            base_rd.links,
            base_rd.discrepancies,
            base_rd.conflicts,
            base_rd.gaps,
            context.ref_map(),
        )
        if recomputed != frozen_digest:
            raise AssertionError("R-E invariant violated: frozen R-D facts_digest changed")

        return base_rd.model_copy(
            update={
                "arm": "R-E",
                "hypotheses": verified_hyps,
                "next_check": refined_next or base_rd.next_check,
                "decisions": [*base_rd.decisions, *exp_decisions],
                "model_meta": {
                    **base_rd.model_meta,
                    **(model_meta or {}),
                    "explanation_accepted": len(verified_hyps),
                    "explanation_dropped": len(explanation.hypotheses) - len(verified_hyps),
                },
            }
        )

    # ------------------------------------------------------------------
    # R-S / R-B / R-C / R-D0 / R-D: Shared deterministic base + arm logic
    # ------------------------------------------------------------------
    with span("extract", arm=arm, model_mode="off" if arm == "R-S" else "recorded"):
        det_bundle = extract_structured(context)
        annotate(count=len(det_bundle.events))

    used_fallback = bool(fallback)
    limitations: list[str] = list(context.omissions)
    active_model_bundle: ProposalBundle | None = None

    if arm in ("R-B", "R-C", "R-D0", "R-D"):
        if proposals is None:
            used_fallback = True
            if "model_fallback" not in limitations:
                limitations.append("model_fallback")
        else:
            active_model_bundle = proposals

    is_business_arm = arm in ("R-S", "R-D0", "R-D")

    with span("verify_claim", arm=arm):
        verified = verify_proposals(
            context,
            deterministic_bundle=det_bundle,
            model_bundle=active_model_bundle,
            denied_owners=denied_owners,
            check_business_rules=is_business_arm,
        )
        annotate(
            count=len(verified.facts),
            after=len([f for f in verified.facts if f.status == "accepted"]),
            decision="CONFLICT" if verified.conflicts else "ACCEPT",
        )

    if is_business_arm:
        with span("compare_fields", arm=arm):
            domain = run_domain_checks(
                context,
                verified,
                pack_rules=resolved_rules,
                pack_digest=resolved_digest,
                pack_version=resolved_version,
                scope_authorized=scope_authorized,
            )
            annotate(count=len(domain.discrepancies))
        all_conflicts = [*verified.conflicts, *domain.extra_conflicts]
        discrepancies = domain.discrepancies
        gaps = domain.gaps
        target_summary = domain.target_summary
        object_chain = domain.object_chain
        first_visible = domain.first_visible_discrepancy
        next_check = "；".join(domain.next_checks)[:512] if domain.next_checks else None
        limitations.extend(domain.limitations)
        outcome = domain.outcome
    else:
        # R-B / R-C: base evidence, identity, role, and permission verification ONLY (NO domain recalculation!)
        all_conflicts = list(verified.conflicts)
        discrepancies = []
        gaps = []
        target_summary = f"调查目标：{context.scenario[:240]}"
        object_chain = [
            f"{lk.from_id} -[{lk.relation}]-> {lk.to_id}"
            for lk in verified.links
            if lk.status == "accepted"
        ][:16]
        first_visible = None
        next_check = (
            "核对存在冲突的原始日志记录。" if all_conflicts else None
        )
        if context.coverage == "denied":
            outcome = "DENIED"
        elif context.coverage != "complete":
            outcome = "PARTIAL"
        elif all_conflicts:
            outcome = "CONFLICT"
        else:
            outcome = "COMPLETE"

    page_gaps = _detect_page_gaps(context.pages_read, complete_pages=context.complete_pages)
    if page_gaps:
        limitations.extend(page_gaps)
        if outcome == "COMPLETE":
            outcome = "PARTIAL"
    if (context.coverage != "complete" or not context.complete_pages) and "incomplete_context" not in limitations:
        limitations.append("incomplete_context")

    limitations = list(dict.fromkeys(limitations))
    facts_digest = compute_facts_digest(
        verified.facts,
        verified.links,
        discrepancies,
        all_conflicts,
        gaps,
        context.ref_map(),
    )

    combined_meta = dict(verified.model_stats)
    if model_meta:
        combined_meta.update(model_meta)
    if resolved_digest:
        combined_meta["pack_digest"] = resolved_digest
    if resolved_version:
        combined_meta["pack_version"] = resolved_version

    result = InvestigationResult(
        arm=arm,
        version=CONTRACT_VERSION,
        target_summary=target_summary,
        object_chain=object_chain,
        first_visible_discrepancy=first_visible,
        facts=verified.facts,
        links=verified.links,
        discrepancies=discrepancies,
        conflicts=all_conflicts,
        gaps=gaps,
        hypotheses=[],
        next_check=next_check,
        limitations=limitations,
        outcome=outcome,
        decisions=verified.decisions,
        facts_digest=facts_digest,
        fallback=used_fallback,
        model_meta=combined_meta,
    )

    if denied_owners:
        result = withdraw_denied_owners(result, context, denied_owners)

    return result


def attach_m32r(
    ledger: Any,
    project: Any,
    row: dict[str, Any],
    result: dict[str, Any],
    source: Any,
    visible: Any,
    refs: dict[str, str],
    omissions: list[str],
    *,
    only_local: bool = False,
    proposal_provider: ProposalProvider | None = None,
    explanation_provider: ExplanationProvider | None = None,
    pack_rules: Any = None,
    pack_version: str | None = None,
) -> InvestigationResult:
    """Service-layer bridge invoked ONLY when ``project.environment == 'm32r'``.

    Reuses already-authorized fragments from ``log_context.materialize``, never
    makes external calls when ``only_local=True`` or owners were revoked, and
    projects the verified result into ``result['business']``.
    """
    arm: StudyArm = getattr(project, "m32r_arm", None) or "R-S"
    denied_owners = set(getattr(source, "denied_owners", ()) or ())
    cutoff = (result.get("report") or {}).get("cutoff")

    with span("select_context", arm=arm, coverage=getattr(visible, "coverage", "unknown")):
        context: InvestigationContext
        if (
            ledger is not None
            and hasattr(ledger, "fragments")
            and hasattr(ledger, "journal")
            and isinstance(result, dict)
            and "request" in result
            and "evidence" in result
        ):
            from .context import build_context_from_ledger

            context, _, _ = build_context_from_ledger(ledger, result, source)
        else:
            context = build_context_from_service(
                visible,
                refs,
                omissions,
                attempt_id=str(row.get("failed_item_id", "original")),
                cutoff=cutoff,
                ledger=ledger,
            )
        annotate(visible=len(context.fragments), total=len(context.fragments), snapshot=context.visible_digest())

    proposals: ProposalBundle | None = None
    explanation: ExplanationProposal | None = None
    fallback = False
    provider_meta: dict[str, Any] = {}

    if arm in ("R-B", "R-C", "R-D0", "R-D", "R-E") and not only_local and not denied_owners:
        if proposal_provider is not None:
            try:
                proposals = proposal_provider(context, arm, project)
            except Exception:
                proposals = None
                fallback = True
        else:
            proposals, fallback, provider_meta = _try_configured_proposal_provider(context, arm, project, ledger, row)

    if arm == "R-E":
        rd_res = run_investigation(
            context,
            arm="R-D",
            proposals=proposals,
            pack_rules=pack_rules,
            pack_digest=getattr(project, "domain_digest", None),
            pack_version=pack_version,
            denied_owners=denied_owners,
            model_meta=provider_meta or None,
            fallback=fallback,
        )
        exp_meta: dict[str, Any] = {}
        if not only_local and not denied_owners:
            if explanation_provider is not None:
                try:
                    explanation = explanation_provider(context, rd_res, project)
                except Exception:
                    explanation = None
                    fallback = True
            else:
                explanation, exp_meta = _try_configured_explanation_provider(context, rd_res, project, ledger, row)
        inv_result = run_investigation(
            context,
            arm="R-E",
            rd_result=rd_res,
            explanation=explanation,
            pack_rules=pack_rules,
            pack_digest=getattr(project, "domain_digest", None),
            pack_version=pack_version,
            denied_owners=denied_owners,
            model_meta={**provider_meta, **exp_meta} or None,
            fallback=fallback,
        )
    else:
        inv_result = run_investigation(
            context,
            arm=arm,
            proposals=proposals,
            pack_rules=pack_rules,
            pack_digest=getattr(project, "domain_digest", None),
            pack_version=pack_version,
            denied_owners=denied_owners,
            model_meta=provider_meta or None,
            fallback=fallback,
        )

    with span("project", arm=arm, before=len(inv_result.facts), snapshot=context.visible_digest()):
        business = project_to_business(
            inv_result,
            context,
            pack_version=pack_version or inv_result.model_meta.get("pack_version"),
            pack_digest=getattr(project, "domain_digest", None),
            denied_owners=denied_owners,
        )
        annotate(
            after=len(business["facts"]),
            decision="WITHDRAW" if denied_owners else "KEEP",
        )

    result["business"] = business
    _write_m32r_audit(
        row=row,
        context=context,
        inv_result=inv_result,
        proposals=proposals,
        explanation=explanation,
        business=business,
    )
    return inv_result


def _write_m32r_audit(
    *,
    row: dict[str, Any],
    context: InvestigationContext,
    inv_result: InvestigationResult,
    proposals: ProposalBundle | None,
    explanation: ExplanationProposal | None,
    business: dict[str, Any],
) -> None:
    """Opt-in local synthetic lab audit spool (0700 dir only; never in default mode)."""
    directory = os.getenv("M32_AUDIT_DIR")
    execution = str(row.get("execution", ""))
    if not directory or not re.fullmatch(r"[a-f0-9]{32}", execution):
        return
    root = Path(directory)
    try:
        if not root.is_absolute() or (root.stat().st_mode & 0o077):
            return
    except OSError:
        return
    ref_map = context.ref_map()
    visible_payload = {
        "scenario": context.scenario,
        "coverage": context.coverage,
        "fragments": [
            {"ref": ref_map.get(f.ref, f.ref), "kind": f.kind, "text": f.text}
            for f in context.fragments
        ],
    }
    payload = {
        "visible": visible_payload,
        "context": context.model_dump(mode="json"),
        "visible_digest": context.visible_digest(),
        "arm": inv_result.arm,
        "facts_digest": inv_result.facts_digest,
        "outcome": inv_result.outcome,
        "fallback": inv_result.fallback,
        "model_meta": dict(inv_result.model_meta),
        "raw_proposals": proposals.model_dump(mode="json") if proposals is not None else None,
        "raw_explanation": explanation.model_dump(mode="json") if explanation is not None else None,
        "verified": {
            "target_summary": inv_result.target_summary,
            "object_chain": list(inv_result.object_chain),
            "first_visible_discrepancy": inv_result.first_visible_discrepancy,
            "facts": [f.model_dump(mode="json") for f in inv_result.facts],
            "links": [lk.model_dump(mode="json") for lk in inv_result.links],
            "discrepancies": [d.model_dump(mode="json") for d in inv_result.discrepancies],
            "conflicts": [c.model_dump(mode="json") for c in inv_result.conflicts],
            "gaps": [g.model_dump(mode="json") for g in inv_result.gaps],
            "hypotheses": [h.model_dump(mode="json") for h in inv_result.hypotheses],
            "next_check": inv_result.next_check,
            "limitations": list(inv_result.limitations),
        },
        "pre_projection": business.get("facts", []),
        "pre_projection_hypotheses": business.get("hypotheses", []),
        "decisions": inv_result.decisions,
    }
    target = root / f"{execution}.json"
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    tmp.replace(target)


def _try_configured_proposal_provider(
    context: InvestigationContext,
    arm: StudyArm,
    project: Any,
    ledger: Any,
    row: dict[str, Any],
) -> tuple[ProposalBundle | None, bool, dict[str, Any]]:
    """Softly invoke Impl-A's read-only recorded replay provider if configured."""
    try:
        mod = import_module("rp_analyzer_agent.m32r.provider")
    except ImportError:
        return None, True, {"replay_reason": "provider_missing"}
    fetcher = getattr(mod, "fetch_proposals", None)
    if not callable(fetcher):
        return None, True, {"replay_reason": "fetcher_missing"}
    try:
        fetched = fetcher(context, arm=arm, project=project, ledger=ledger, row=row)
        if isinstance(fetched, tuple) and len(fetched) == 2:
            bundle, meta = fetched
            meta_dict = dict(meta) if isinstance(meta, dict) else {}
            return bundle, bundle is None, meta_dict
        return fetched, fetched is None, {}
    except Exception as exc:
        return None, True, {"replay_error": type(exc).__name__}


def _try_configured_explanation_provider(
    context: InvestigationContext,
    rd_result: InvestigationResult,
    project: Any,
    ledger: Any,
    row: dict[str, Any],
) -> tuple[ExplanationProposal | None, dict[str, Any]]:
    """Softly invoke Impl-A's read-only recorded explanation replay provider if configured."""
    try:
        mod = import_module("rp_analyzer_agent.m32r.provider")
    except ImportError:
        return None, {"replay_reason": "provider_missing"}
    fetcher = getattr(mod, "fetch_explanation", None)
    if not callable(fetcher):
        return None, {"replay_reason": "fetcher_missing"}
    try:
        fetched = fetcher(context, rd_result=rd_result, project=project, ledger=ledger, row=row)
        if isinstance(fetched, tuple) and len(fetched) == 2:
            exp, meta = fetched
            meta_dict = dict(meta) if isinstance(meta, dict) else {}
            return exp, meta_dict
        return fetched, {}
    except Exception as exc:
        return None, {"replay_error": type(exc).__name__}
