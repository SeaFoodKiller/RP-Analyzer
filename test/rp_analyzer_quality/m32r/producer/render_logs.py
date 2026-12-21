"""Render business-readable 4-step Give-Up and CCD logs from real MCS receipts.

All visible fragments are validated against the frozen ``InvestigationContext``
contract and scanned by ``scan_visible_leaks`` to guarantee zero leakage of
variant names, event IDs, provenance tags, or evaluation labels.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any

from rp_analyzer_agent.m32r.contracts import ContextFragment, InvestigationContext, canonical_digest

from .scenarios import ScenarioCase

LEAK_PATTERN = re.compile(
    r"(?:"
    r"\b(?:main|reword|remove|removed|target|neighbor|rich|limited)\b"
    r"|\b(?:E0[1-9]|E1[0-6]|I0[1-9][AB]|I1[0-6][AB]|J03|J19)\b"
    r"|\bdev-0\d\b"
    r"|\b(?:R-A|R-S|R-B|R-C|R-D0|R-D|R-E)\b"
    r"|\b(?:confirm|confirmation|pilot|control|dev|gold|answer|fault|inject|injected|injection|"
    r"synthetic|handcrafted|mcs_native|source_kind|variant|arm|run_ref|source_group|"
    r"removed_refs|fixture|grader|eval|benchmark|m32r|m32)\b"
    r")",
    re.IGNORECASE,
)

PAGE_SIZE = 20


@dataclass(frozen=True)
class RenderedArtifact:
    """Validated visible InvestigationContext paired with private provenance traces."""

    context: InvestigationContext
    visible_sha256: str
    source_trace: dict[str, list[str]]
    assertion_summary: dict[str, Any]
    mcs_ground_truth: dict[str, Any]
    removed_evidence: list[str]


def scan_visible_leaks(payload: dict[str, Any]) -> list[str]:
    """Return every prohibited metadata/variant/label leak found in a visible payload."""
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return sorted({match.group(0) for match in LEAK_PATTERN.finditer(serialized)})


def _side_label(sign: int) -> str:
    return "BUY" if sign > 0 else "SELL"


def _leg_rev(leg: dict[str, Any]) -> int:
    return int(leg.get("revision", 1))


def _price_unit(series_row: dict[str, Any]) -> str:
    route = series_row["route"]
    if route in ("IF", "IO", "FO", "IR"):
        return "points"
    if route in ("SO", "SF"):
        return "HKD"
    if route == "FX":
        return "CNH"
    return series_row.get("currency", "points")


def _time_hhmm(state: dict[str, Any]) -> str:
    return str(state.get("at", "08:00:00"))[:5]


def _format_value_unit(value: str, unit: str) -> str:
    """Format value with unit cleanly (omit redundant label units like 'account'/'status')."""
    if unit in ("account", "series", "side", "status"):
        return value
    return f"{value} {unit}"


def _cn_field_label(field: str) -> str:
    return {
        "lots": "数量",
        "price": "价格",
        "account": "账户",
        "series": "合约",
        "side": "方向",
        "status": "状态",
    }.get(field, field)


def _cn_value_unit(value: str, unit: str) -> str:
    if unit == "lots":
        return f"{value} 手"
    if unit == "points":
        return f"{value} 点"
    if unit in ("account", "series", "side", "status"):
        return value
    return f"{value} {unit}"


def _format_pipe_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = [" | ".join(headers)]
    for row in rows:
        lines.append(" | ".join(str(col) for col in row))
    return "\n".join(lines)


class _FragmentCollector:
    """Collects visible fragments with provenance paths and deterministic pagination."""

    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []
        self.source_trace: dict[str, list[str]] = {}

    def add(
        self,
        text: str,
        *,
        kind: str = "log",
        step_path: tuple[str, ...] = (),
        has_table_header: bool = False,
        sources: list[str] | None = None,
    ) -> str:
        ref = f"s{len(self.items) + 1}"
        self.items.append(
            {
                "ref": ref,
                "kind": kind,
                "text": text,
                "step_path": step_path,
                "has_table_header": has_table_header,
            }
        )
        self.source_trace[ref] = list(sources or [])
        return ref

    def to_context(self, scenario_title: str) -> InvestigationContext:
        fragments: list[ContextFragment] = []
        pages: set[int] = set()
        for idx, item in enumerate(self.items, start=1):
            page = ((idx - 1) // PAGE_SIZE) + 1
            pages.add(page)
            fragments.append(
                ContextFragment(
                    ref=item["ref"],
                    kind=item["kind"],
                    text=item["text"],
                    source_ref=f"log:{idx}",
                    page=page,
                    log_id=idx,
                    step_path=item["step_path"],
                    ingested_at=None,
                    has_table_header=item["has_table_header"],
                )
            )
        return InvestigationContext(
            scenario=scenario_title,
            attempt_id="original",
            coverage="complete",
            fragments=fragments,
            omissions=[],
            pages_read=sorted(pages),
            complete_pages=True,
        )


def _find_snapshot_for_op(receipt: dict[str, Any], op: str, **predicate: Any) -> tuple[int, dict[str, Any]]:
    for seq, cmd in enumerate(receipt["commands"], start=1):
        if cmd.get("op") != op:
            continue
        if all(cmd.get(k) == v for k, v in predicate.items()):
            return seq, receipt["snapshots"][str(seq)]
    raise KeyError(f"Command op={op} matching {predicate} not found in receipt {receipt['tape_id']}")


def _build_give_up_ground_truth(case: ScenarioCase, receipt: dict[str, Any]) -> dict[str, Any]:
    """Extract real unmodified MCS ground truth for focus request and leg."""
    final_seq = len(receipt["commands"])
    final_state = receipt["snapshots"][str(final_seq)]
    give_seq, give_state = _find_snapshot_for_op(receipt, "give", request=case.focus_request)
    give_row_at_submit = give_state["gives"][case.focus_request]
    final_give_row = final_state["gives"][case.focus_request]
    final_leg = final_state["legs"][case.focus_leg]
    pre_give_state = receipt["snapshots"][str(give_seq - 1)]
    source_leg = pre_give_state["legs"][case.focus_leg]
    series_row = final_state["series"][final_leg["series"]]

    take_seq: int | None = None
    take_state: dict[str, Any] | None = None
    for item in case.checkpoints["takes"]:
        if item["request"] == case.focus_request:
            take_seq = item["seq"]
            take_state = receipt["snapshots"][str(take_seq)]
            break

    take_leg = take_state["legs"][case.focus_leg] if take_state else final_leg

    return {
        "final_seq": final_seq,
        "business_day": final_state["day"],
        "trade_day": source_leg["day"],
        "series": final_leg["series"],
        "series_expiry": series_row["expiry"],
        "series_route": series_row["route"],
        "ccp": series_row["ccp"],
        "price_unit": _price_unit(series_row),
        "give_seq": give_seq,
        "give_time": _time_hhmm(give_state),
        "give_row_at_submit": give_row_at_submit,
        "take_seq": take_seq,
        "take_time": _time_hhmm(take_state) if take_state else None,
        "final_give_row": final_give_row,
        "source_leg": source_leg,
        "source_rev": _leg_rev(source_leg),
        "take_leg": take_leg,
        "take_rev": _leg_rev(take_leg),
        "final_leg": final_leg,
        "final_rev": _leg_rev(final_leg),
        "replacements_count": len(final_state.get("replacements", [])),
    }


def _render_novation_step(
    collector: _FragmentCollector,
    case: ScenarioCase,
    receipt: dict[str, Any],
    gt: dict[str, Any],
) -> None:
    if case.removal and case.removal.mode == "novation_origin":
        return

    style = case.render_style
    step_path = ("Novation",) if style != "bilingual_prose_split" else ("步骤一：合约更替",)

    first_trade_seq = case.checkpoints["trades"][0]["seq"]
    first_trade_state = receipt["snapshots"][str(first_trade_seq)]
    series_id = gt["series"]
    series_meta = first_trade_state["series"][series_id]
    trade_day = first_trade_state["day"]
    expiry_day = series_meta["expiry"]

    # Header / contract context fragment
    if style == "bilingual_prose_split":
        collector.add(
            f"业务日 {trade_day}（HKT），{series_meta['ccp']} {series_meta['route']} 合约 {series_id}，"
            f"合约到期日 {expiry_day}，乘数 {series_meta['multiplier']}。",
            step_path=step_path,
            sources=[f"snapshots.{first_trade_seq}.day", f"snapshots.{first_trade_seq}.series.{series_id}"],
        )
    elif style == "kv_transcript":
        collector.add(
            f"DATE:: {trade_day} HKT | CCP:: {series_meta['ccp']} | ROUTE:: {series_meta['route']} "
            f"| SERIES:: {series_id} | EXPIRY:: {expiry_day} | MULT:: {series_meta['multiplier']}",
            step_path=step_path,
            sources=[f"snapshots.{first_trade_seq}.day", f"snapshots.{first_trade_seq}.series.{series_id}"],
        )
    else:
        collector.add(
            f"Business date {trade_day} (HKT), {series_meta['ccp']} {series_meta['route']} series {series_id}, "
            f"contract expiry {expiry_day}, multiplier {series_meta['multiplier']}.",
            step_path=step_path,
            sources=[f"snapshots.{first_trade_seq}.day", f"snapshots.{first_trade_seq}.series.{series_id}"],
        )

    # Trade capture / registration & returned clearing legs
    trade_rows: list[list[Any]] = []
    trade_sources: list[str] = []
    for item in case.checkpoints["trades"]:
        seq = item["seq"]
        tid = item["trade"]
        cmd = receipt["commands"][seq - 1]
        snap = receipt["snapshots"][str(seq)]
        tr = snap["trades"][tid]
        t_str = _time_hhmm(snap)
        session = cmd.get("session", "T")
        block_tag = (
            " (block trade, pending registration)"
            if cmd.get("block")
            else " (pre-open trade, pending market open)"
            if cmd.get("preopen")
            else ""
        )
        night_tag = " (night session T+1 clearing)" if session == "N" else ""

        if style == "bilingual_prose_split":
            collector.add(
                f"{t_str} 提交合约更替成交 {tid}{block_tag}{night_tag}：买方 {cmd['buyer']} / 卖方 {cmd['seller']}，"
                f"合约 {cmd['series']}，数量 {cmd['lots']} 手，成交价 {cmd['price']} {gt['price_unit']}。",
                step_path=step_path,
                sources=[f"commands.{seq - 1}", f"snapshots.{seq}.trades.{tid}"],
            )
        elif style == "kv_transcript":
            collector.add(
                f"{t_str} NOVATION_INPUT:: trade={tid} | series={cmd['series']} | buyer={cmd['buyer']} "
                f"| seller={cmd['seller']} | lots={cmd['lots']} | price={cmd['price']} {gt['price_unit']} | session={session}",
                step_path=step_path,
                sources=[f"commands.{seq - 1}", f"snapshots.{seq}.trades.{tid}"],
            )
        else:
            collector.add(
                f"{t_str} Novation trade {tid}{block_tag}{night_tag}: buyer {cmd['buyer']}, seller {cmd['seller']}, "
                f"series {cmd['series']}, {cmd['lots']} lots at {cmd['price']} {gt['price_unit']}.",
                step_path=step_path,
                sources=[f"commands.{seq - 1}", f"snapshots.{seq}.trades.{tid}"],
            )

        # If block or pre-open trade registration happened, emit registration approval and read legs from register snapshot
        leg_snap = snap
        leg_snap_seq = seq
        for reg in case.checkpoints["registers"]:
            if reg["trade"] == tid:
                leg_snap_seq = reg["seq"]
                leg_snap = receipt["snapshots"][str(leg_snap_seq)]
                r_time = _time_hhmm(leg_snap)
                reg_label = "Block registration" if cmd.get("block") else "Pre-open registration"
                collector.add(
                    f"{r_time} {reg_label} decision for {tid}: APPROVE (margin_ok=true), status {leg_snap['trades'][tid]['status']}.",
                    step_path=step_path,
                    sources=[f"snapshots.{leg_snap_seq}.trades.{tid}"],
                )
                break

        for suffix in ("B", "S"):
            lid = f"{tid}:{suffix}"
            leg = leg_snap["legs"][lid]
            trade_rows.append(
                [
                    tid,
                    lid,
                    _leg_rev(leg),
                    leg["account"],
                    leg["series"],
                    _side_label(leg["sign"]),
                    leg["lots"],
                    leg["price"],
                ]
            )
            trade_sources.append(f"snapshots.{leg_snap_seq}.legs.{lid}")

    headers = ["trade", "leg", "rev", "account", "series", "side", "lots", "price"]
    if style == "bilingual_prose_split":
        # Deliberately split table header and data rows across two distinct fragments!
        collector.add(
            f"{_time_hhmm(first_trade_state)} 返回清算成交腿表头：\n" + " | ".join(headers),
            step_path=step_path,
            has_table_header=True,
            sources=trade_sources[:1],
        )
        rows_text = "\n".join(" | ".join(str(c) for c in r) for r in trade_rows)
        collector.add(
            rows_text,
            step_path=step_path,
            has_table_header=False,
            sources=trade_sources,
        )
    else:
        collector.add(
            f"{_time_hhmm(first_trade_state)} Returned clearing trades:\n{_format_pipe_table(headers, trade_rows)}",
            step_path=step_path,
            has_table_header=True,
            sources=trade_sources,
        )

    # Render splits if any
    for sp in case.checkpoints["splits"]:
        seq = sp["seq"]
        snap = receipt["snapshots"][str(seq)]
        t_str = _time_hhmm(snap)
        parent_id = sp["leg"]
        child_ids = [f"{parent_id}:{i}" for i in range(1, len(sp["parts"]) + 1)]
        child_rows = [
            [
                snap["legs"][cid]["trade"],
                cid,
                _leg_rev(snap["legs"][cid]),
                snap["legs"][cid]["account"],
                snap["legs"][cid]["series"],
                _side_label(snap["legs"][cid]["sign"]),
                snap["legs"][cid]["lots"],
                snap["legs"][cid]["price"],
            ]
            for cid in child_ids
        ]
        child_sources = [f"snapshots.{seq}.legs.{cid}" for cid in child_ids]
        if style == "bilingual_prose_split":
            collector.add(
                f"{t_str} 原腿 {parent_id} 拆分为 {len(child_ids)} 条子腿（{', '.join(f'{c}={p}手' for c, p in zip(child_ids, sp['parts']))}），原腿状态变为 SPLIT。",
                step_path=step_path,
                sources=[f"snapshots.{seq}.legs.{parent_id}", *child_sources],
            )
        elif style == "kv_transcript":
            parts_desc = "; ".join(f"{c}({p} lots)" for c, p in zip(child_ids, sp["parts"]))
            collector.add(
                f"{t_str} SPLIT_OUTPUT:: Split parent={parent_id} -> {parts_desc} | parent_status=SPLIT",
                step_path=step_path,
                sources=[f"snapshots.{seq}.legs.{parent_id}", *child_sources],
            )
        else:
            collector.add(
                f"{t_str} Split parent leg {parent_id} into {sp['parts']} lots (parent status SPLIT):\n"
                f"{_format_pipe_table(headers, child_rows)}",
                step_path=step_path,
                has_table_header=True,
                sources=[f"snapshots.{seq}.legs.{parent_id}", *child_sources],
            )

    # Render pre-give rectify if any (only rectifies occurring BEFORE focus give!)
    for rec in case.checkpoints["rectifies"]:
        if rec["seq"] >= gt["give_seq"]:
            continue
        seq = rec["seq"]
        snap = receipt["snapshots"][str(seq)]
        prev_snap = receipt["snapshots"][str(seq - 1)]
        leg_before = prev_snap["legs"][rec["leg"]]
        leg_after = snap["legs"][rec["leg"]]
        t_str = _time_hhmm(snap)
        if style == "bilingual_prose_split":
            collector.add(
                f"{t_str} 同参与者账户更正（Rectify）：{rec['leg']} 由 {leg_before['account']}（第 {_leg_rev(leg_before)} 版）"
                f"更正至 {leg_after['account']}（第 {_leg_rev(leg_after)} 版），量价维持 {leg_after['lots']} 手 @ {leg_after['price']} {gt['price_unit']}。",
                step_path=step_path,
                sources=[f"snapshots.{seq - 1}.legs.{rec['leg']}", f"snapshots.{seq}.legs.{rec['leg']}"],
            )
        else:
            collector.add(
                f"{t_str} Intra-participant rectify on {rec['leg']}: account {leg_before['account']} (rev {_leg_rev(leg_before)}) "
                f"-> {leg_after['account']} (rev {_leg_rev(leg_after)}), {leg_after['lots']} lots @ {leg_after['price']} {gt['price_unit']}.",
                step_path=step_path,
                sources=[f"snapshots.{seq - 1}.legs.{rec['leg']}", f"snapshots.{seq}.legs.{rec['leg']}"],
            )

    # Render APT average if any
    for avg in case.checkpoints["averages"]:
        seq = avg["seq"]
        snap = receipt["snapshots"][str(seq)]
        lid = f"{avg['group']}:AVG"
        leg = snap["legs"][lid]
        t_str = _time_hhmm(snap)
        if style == "kv_transcript":
            collector.add(
                f"{t_str} APT_COMBINED:: parents={','.join(avg['legs'])} -> leg={lid} rev {_leg_rev(leg)} "
                f"| account={leg['account']} | series={leg['series']} | {_side_label(leg['sign'])} "
                f"| {leg['lots']} lots | avg_price={leg['price']} {gt['price_unit']}",
                step_path=step_path,
                sources=[f"snapshots.{seq}.legs.{lid}"],
            )
        else:
            collector.add(
                f"{t_str} Average-price trade combined legs {', '.join(avg['legs'])} into {lid} (rev {_leg_rev(leg)}): "
                f"account {leg['account']}, {leg['series']}, {_side_label(leg['sign'])}, {leg['lots']} lots at average price {leg['price']} {gt['price_unit']}.",
                step_path=step_path,
                sources=[f"snapshots.{seq}.legs.{lid}"],
            )

    # Render day rollover if open_next_day happened before give
    for op_day in case.checkpoints["opens"]:
        if op_day["seq"] < gt["give_seq"]:
            seq = op_day["seq"]
            snap = receipt["snapshots"][str(seq)]
            collector.add(
                f"08:00 Clearing rollover opened business date {snap['day']} (HKT, book revision {snap['revision']}); "
                f"leg {case.focus_leg} status {snap['legs'][case.focus_leg]['status']}.",
                step_path=step_path,
                sources=[f"snapshots.{seq}.day", f"snapshots.{seq}.legs.{case.focus_leg}"],
            )


def _render_give_up_step(
    collector: _FragmentCollector,
    case: ScenarioCase,
    receipt: dict[str, Any],
    gt: dict[str, Any],
) -> None:
    style = case.render_style
    step_path = ("Give-Up",) if style != "bilingual_prose_split" else ("步骤二：转出申请",)
    scrub_novation = bool(case.removal and case.removal.mode == "novation_origin")

    for item in case.checkpoints["gives"]:
        seq = item["seq"]
        req_id = item["request"]
        snap = receipt["snapshots"][str(seq)]
        prev_snap = receipt["snapshots"][str(seq - 1)]
        row = snap["gives"][req_id]
        ack_res = receipt["responses"][seq - 1]["result"]
        if ack_res != row:
            raise ValueError(f"MCS give response drift for {req_id}")
        leg = prev_snap["legs"][row["leg"]]
        t_str = _time_hhmm(snap)
        rev_num = _leg_rev(leg)
        side = _side_label(leg["sign"])

        # Expectation note on focus request
        exp_clause = ""
        exp_fmt = _format_value_unit(case.expectation.expected_value, case.expectation.unit)
        if req_id == case.focus_request:
            if case.expectation.origin_kind == "source_leg" and not scrub_novation:
                exp_clause = (
                    f" Expected {case.expectation.field} from {case.expectation.origin_label}: {exp_fmt}."
                )
            elif case.expectation.origin_kind == "test_config_table":
                exp_clause = (
                    f" Test configuration table sets expected {case.expectation.field}={exp_fmt} "
                    f"(source leg {row['leg']} rev {rev_num} holds {leg['lots']} lots)."
                )

        if style == "bilingual_prose_split":
            cn_exp = ""
            if req_id == case.focus_request and case.expectation.origin_kind == "source_leg":
                cn_exp = (
                    f" 预期{_cn_field_label(case.expectation.field)}取自原腿 {row['leg']} 第 {rev_num} 版"
                    f"（{_cn_value_unit(case.expectation.expected_value, case.expectation.unit)}）。"
                )
            collector.add(
                f"{t_str} 选中清算腿 {row['leg']} 第 {rev_num} 版，由 {row['sender']} 整腿转出至 {row['to']}（方向 {side}，{leg['lots']} 手，价格 {leg['price']} {gt['price_unit']}）。"
                f"提交转出申请 {req_id}，系统受理状态为 {row['status']}（尚待接收方确认）。{cn_exp}",
                step_path=step_path,
                sources=[f"snapshots.{seq}.at", f"snapshots.{seq}.gives.{req_id}", f"responses.{seq - 1}.result"],
            )
        elif style == "kv_transcript":
            series_part = "" if scrub_novation else f" | series={leg['series']}"
            collector.add(
                f"{t_str} GIVE_SUBMIT:: request={req_id} | leg={row['leg']} rev {rev_num} "
                f"| from={row['sender']} -> to={row['to']} | side={side} | lots={leg['lots']}{series_part} "
                f"| ack=accepted for processing | status={row['status']}.{exp_clause}",
                step_path=step_path,
                sources=[f"snapshots.{seq}.at", f"snapshots.{seq}.gives.{req_id}", f"responses.{seq - 1}.result"],
            )
        else:
            req_payload: dict[str, Any] = {
                "request": req_id,
                "trade": leg["trade"],
                "leg": row["leg"],
                "rev": rev_num,
                "from": row["sender"],
                "to": row["to"],
                "lots": leg["lots"],
            }
            if leg.get("parents"):
                req_payload["parents"] = list(leg["parents"])
            collector.add(
                f"{t_str} Selected {row['leg']} rev {rev_num} ({row['sender']} -> {row['to']}, whole leg {leg['lots']} lots).{exp_clause}\n"
                f"Give-Up request {json.dumps(req_payload, ensure_ascii=False)}",
                step_path=step_path,
                sources=[f"snapshots.{seq - 1}.legs.{row['leg']}", f"commands.{seq - 1}"],
            )
            collector.add(
                f"{t_str} Give-Up response {req_id} accepted for processing, status {row['status']} (receiver decision not yet received).",
                step_path=step_path,
                sources=[f"snapshots.{seq}.at", f"snapshots.{seq}.gives.{req_id}", f"responses.{seq - 1}.result"],
            )


def _render_take_up_step(
    collector: _FragmentCollector,
    case: ScenarioCase,
    receipt: dict[str, Any],
    gt: dict[str, Any],
) -> None:
    if case.removal and case.removal.mode == "take_receipt":
        return

    style = case.render_style
    step_path = ("Take-Up",) if style != "bilingual_prose_split" else ("步骤三：接收确认",)

    # Optional plan & negation notes (e.g. dev-06)
    if case.injection and case.injection.plan_note:
        collector.add(case.injection.plan_note, step_path=step_path, sources=["injection.plan_note"])
    if case.injection and case.injection.negation_note:
        collector.add(case.injection.negation_note, step_path=step_path, sources=["injection.negation_note"])

    # Real MCS Take-Up instructions & independent GIVE_RECEIPT responses
    for item in case.checkpoints["takes"]:
        seq = item["seq"]
        req_id = item["request"]
        snap = receipt["snapshots"][str(seq)]
        row = snap["gives"][req_id]
        ack_res = receipt["responses"][seq - 1]["result"]
        if ack_res != row:
            raise ValueError(f"MCS take response drift for {req_id}")
        leg = snap["legs"][row["leg"]]
        t_str = _time_hhmm(snap)
        action = "ACCEPT" if item["accept"] else "REJECT"
        rev_after = _leg_rev(leg)

        if style == "bilingual_prose_split":
            rev_note = f"（修订升至第 {rev_after} 版）" if row["status"] == "ACCEPTED" and not (case.removal and case.removal.mode == "mapping") else ""
            collector.add(
                f"{t_str} 接收方 {row['to']} 对申请 {req_id} 下达 {action} 指令；"
                f"独立回执显示状态 {row['status']}{rev_note}。",
                step_path=step_path,
                sources=[f"snapshots.{seq}.at", f"snapshots.{seq}.gives.{req_id}", f"responses.{seq - 1}.result"],
            )
        elif style == "kv_transcript":
            rev_kv = (
                f" | result_rev={rev_after}"
                if (case.injection and case.injection.hide_rev2_show_rev3 and row["status"] == "ACCEPTED")
                else ""
            )
            collector.add(
                f"{t_str} TAKE_DECISION:: request={req_id} | receiver={row['to']} | instruction={action}\n"
                f"{t_str} GIVE_RECEIPT:: request={req_id} | receiver={row['to']} | status={row['status']}{rev_kv}",
                step_path=step_path,
                sources=[f"snapshots.{seq}.at", f"snapshots.{seq}.gives.{req_id}", f"responses.{seq - 1}.result"],
            )
        else:
            receipt_json: dict[str, Any] = {
                "request": req_id,
                "receiver": row["to"],
                "status": row["status"],
            }
            if case.injection and case.injection.hide_rev2_show_rev3 and row["status"] == "ACCEPTED":
                receipt_json["result_rev"] = rev_after
            collector.add(
                f"{t_str} Take-Up instruction for {req_id}: receiver {row['to']} submitted {action}.",
                step_path=step_path,
                sources=[f"commands.{seq - 1}", f"snapshots.{seq}.at"],
            )
            collector.add(
                f"{t_str} GIVE_RECEIPT {json.dumps(receipt_json, ensure_ascii=False)}",
                step_path=step_path,
                sources=[f"snapshots.{seq}.gives.{req_id}", f"responses.{seq - 1}.result"],
            )

    # Closing EXPIRED handling from real MCS close (if focus request expired at close)
    for cl in case.checkpoints["closes"]:
        seq = cl["seq"]
        snap = receipt["snapshots"][str(seq)]
        if case.focus_request in snap.get("gives", {}):
            row = snap["gives"][case.focus_request]
            if row["status"] == "EXPIRED":
                t_str = _time_hhmm(snap)
                leg = snap["legs"][row["leg"]]
                sink_note = ""
                if leg["account"] != row["sender"]:
                    sink_note = f" Unclaimed daily-account leg {row['leg']} swept to sink account {leg['account']} (rev {_leg_rev(leg)})."
                collector.add(
                    f"{t_str} End-of-day close processed for {case.focus_request}: status {row['status']} (no receiver acceptance prior to close).{sink_note}",
                    step_path=step_path,
                    sources=[f"snapshots.{seq}.at", f"snapshots.{seq}.gives.{case.focus_request}", f"snapshots.{seq}.legs.{row['leg']}"],
                )

    # Handcrafted mutually exclusive terminal conflict receipt (dev-06, E12 target)
    if case.injection and case.injection.conflict_receipt:
        cr = case.injection.conflict_receipt
        collector.add(
            f"{cr['time']} GIVE_RECEIPT "
            f"{json.dumps({'request': cr['request'], 'receiver': cr['receiver'], 'status': cr['status']}, ensure_ascii=False)}",
            step_path=step_path,
            sources=["injection.conflict_receipt"],
        )


def _effective_focus_row(case: ScenarioCase, gt: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build both the real MCS leg row and the visible (possibly injected) result row."""
    use_leg = gt["final_leg"] if (case.injection and case.injection.hide_rev2_show_rev3) else gt["take_leg"]
    mcs_row = {
        "trade": use_leg["trade"],
        "leg": use_leg["id"],
        "source_rev": gt["source_rev"],
        "rev": _leg_rev(use_leg),
        "account": use_leg["account"],
        "series": use_leg["series"],
        "side": _side_label(use_leg["sign"]),
        "lots": use_leg["lots"],
        "price": str(use_leg["price"]),
        "status": gt["final_give_row"]["status"],
    }
    visible_row = dict(mcs_row)
    if case.injection and case.injection.field_overrides:
        visible_row.update(case.injection.field_overrides)
    return mcs_row, visible_row


def _render_result_check_step(
    collector: _FragmentCollector,
    case: ScenarioCase,
    receipt: dict[str, Any],
    gt: dict[str, Any],
) -> dict[str, Any]:
    style = case.render_style
    step_path = ("Result Check",) if style != "bilingual_prose_split" else ("步骤四：结果复核",)
    mcs_row, visible_row = _effective_focus_row(case, gt)

    exp = case.expectation
    actual_val = str(visible_row[exp.field])
    exp_fmt = _format_value_unit(exp.expected_value, exp.unit)
    act_fmt = _format_value_unit(actual_val, exp.unit)

    passed = actual_val == exp.expected_value
    if passed != case.expect_pass:
        raise ValueError(
            f"[{case.case_id}] expect_pass={case.expect_pass} disagreed with "
            f"expected={exp.expected_value!r} vs actual={actual_val!r}"
        )

    # 1. Special removal mode: readback removed -> assertion ONLY!
    if case.removal and case.removal.mode == "readback":
        collector.add(
            f"{case.assertion_time} Assertion failed for {case.focus_request}: "
            f"{exp.field} expected {exp_fmt} (from {exp.origin_label}), actual {act_fmt}.",
            kind="assertion",
            step_path=step_path,
            sources=["assertion_only"],
        )
        return {
            "field": exp.field,
            "expected": exp.expected_value,
            "actual": actual_val,
            "mcs_actual": str(mcs_row[exp.field]),
            "unit": exp.unit,
            "passed": passed,
            "origin_kind": exp.origin_kind,
            "origin_label": exp.origin_label,
        }

    # 2. Special removal mode: mapping removed -> unlinked local row + scrubbed assertion!
    if case.removal and case.removal.mode == "mapping":
        collector.add(
            f"{case.query_time} Clearing query returned 1 row: "
            f"account {visible_row['account']} | series {visible_row['series']} | {visible_row['side']} "
            f"| {visible_row['lots']} lots | {visible_row['price']} {gt['price_unit']}.",
            step_path=step_path,
            sources=[f"snapshots.{gt['final_seq']}.legs.{case.focus_leg}"],
        )
        collector.add(
            f"{case.assertion_time} Quantity assertion failed: expected {exp_fmt}, actual {act_fmt}.",
            kind="assertion",
            step_path=step_path,
            sources=[f"snapshots.{gt['final_seq']}.legs.{case.focus_leg}"],
        )
        return {
            "field": exp.field,
            "expected": exp.expected_value,
            "actual": actual_val,
            "mcs_actual": str(mcs_row[exp.field]),
            "unit": exp.unit,
            "passed": passed,
            "origin_kind": exp.origin_kind,
            "origin_label": exp.origin_label,
        }

    # 3. Special case: unlinked downstream revision (rev 3 shown without rev 2 link)
    if case.injection and case.injection.hide_rev2_show_rev3:
        collector.add(
            f"{case.query_time} Query clearing positions for leg {visible_row['leg']} (scope: latest active row): "
            f"returned 1 row — {visible_row['leg']} rev {visible_row['rev']} | account {visible_row['account']} "
            f"| series {visible_row['series']} | {visible_row['side']} | {visible_row['lots']} lots | {visible_row['price']} {gt['price_unit']} "
            f"(no rev {gt['take_rev']} linkage to {case.focus_request} returned).",
            step_path=step_path,
            sources=[f"snapshots.{gt['final_seq']}.legs.{case.focus_leg}", "injection.hide_rev2_show_rev3"],
        )
        collector.add(
            f"{case.assertion_time} Check failed for {case.focus_request}: field {exp.field} expected {exp_fmt} "
            f"(from {exp.origin_label}), observed {act_fmt} on unlinked {visible_row['leg']} rev {visible_row['rev']} (account {visible_row['account']}).",
            kind="assertion",
            step_path=step_path,
            sources=[f"snapshots.{gt['final_seq']}.legs.{case.focus_leg}"],
        )
        return {
            "field": exp.field,
            "expected": exp.expected_value,
            "actual": actual_val,
            "mcs_actual": str(mcs_row[exp.field]),
            "unit": exp.unit,
            "passed": passed,
            "origin_kind": exp.origin_kind,
            "origin_label": exp.origin_label,
        }

    # 4. Special case: ambiguous multi-row candidates + shuffled neighbor row (dev-03)
    if case.injection and case.injection.extra_rows:
        rows_to_emit = [
            f"row_a | request {case.focus_request} | account {visible_row['account']} | series {visible_row['series']} "
            f"| {visible_row['side']} | {visible_row['lots']} lots | {visible_row['price']} {gt['price_unit']} | rev omitted",
        ]
        for idx, extra in enumerate(case.injection.extra_rows, start=1):
            rev_str = f"rev {extra['revision']}" if extra.get("revision") is not None else "rev omitted"
            leg_str = f" | leg {extra['leg']}" if extra.get("leg") else ""
            rows_to_emit.append(
                f"row_{idx + 1} | request {extra['request']}{leg_str} | account {extra['account']} | series {extra['series']} "
                f"| {extra['side']} | {extra['lots']} lots | {extra['price']} {gt['price_unit']} | {rev_str}"
            )
        if case.injection.shuffle_rows:
            rows_to_emit = list(reversed(rows_to_emit))
        collector.add(
            f"{case.query_time} Query clearing result rows (scope: {visible_row['series']} post-take rows):\n"
            + "\n".join(rows_to_emit),
            step_path=step_path,
            sources=[f"snapshots.{gt['final_seq']}.legs.{case.focus_leg}", "injection.extra_rows"],
        )
        collector.add(
            f"{case.assertion_time} Result check failed for {case.focus_request}: expected 1 uniquely mapped row with "
            f"{exp_fmt} (from {exp.origin_label}), observed multiple candidate rows including {act_fmt}.",
            kind="assertion",
            step_path=step_path,
            sources=[f"snapshots.{gt['final_seq']}.legs.{case.focus_leg}"],
        )
        return {
            "field": exp.field,
            "expected": exp.expected_value,
            "actual": actual_val,
            "mcs_actual": str(mcs_row[exp.field]),
            "unit": exp.unit,
            "passed": passed,
            "origin_kind": exp.origin_kind,
            "origin_label": exp.origin_label,
        }

    # 5. Collect neighbor rows if present (E13, E14)
    final_state = receipt["snapshots"][str(gt["final_seq"])]
    neighbor_lines: list[str] = []
    for n_req in case.neighbor_requests:
        n_give = final_state["gives"][n_req]
        n_leg = final_state["legs"][n_give["leg"]]
        neighbor_lines.append(
            f"request {n_req} | source {n_leg['id']} rev 1 -> result {n_leg['id']} rev {_leg_rev(n_leg)} "
            f"| status {n_give['status']} | account {n_leg['account']} | series {n_leg['series']} "
            f"| {_side_label(n_leg['sign'])} | {n_leg['lots']} lots | {n_leg['price']} {gt['price_unit']}"
        )
    if not neighbor_lines and case.neighbor_legs:
        for n_lid in case.neighbor_legs:
            if n_lid in final_state["legs"] and n_lid != case.focus_leg:
                n_leg = final_state["legs"][n_lid]
                if n_leg["status"] == "ACTIVE":
                    neighbor_lines.append(
                        f"adjacent leg {n_leg['id']} rev {_leg_rev(n_leg)} | account {n_leg['account']} "
                        f"| series {n_leg['series']} | {_side_label(n_leg['sign'])} | {n_leg['lots']} lots | {n_leg['price']} {gt['price_unit']}"
                    )

    # 6. Standard Result Check readback + assertion (respecting take_receipt removal & style!)
    scrub_rejected = bool(case.removal and case.removal.mode == "take_receipt")
    focus_status_str = "" if scrub_rejected else f" | give_status {visible_row['status']}"
    focus_line = (
        f"request {case.focus_request} | source {visible_row['leg']} rev {visible_row['source_rev']} "
        f"-> result {visible_row['leg']} rev {visible_row['rev']}{focus_status_str} "
        f"| account {visible_row['account']} | series {visible_row['series']} | {visible_row['side']} "
        f"| {visible_row['lots']} lots | {visible_row['price']} {gt['price_unit']}"
    )

    all_rows = [focus_line, *neighbor_lines]
    if case.injection and case.injection.shuffle_rows:
        all_rows = list(reversed(all_rows))

    if style == "bilingual_prose_split":
        collector.add(
            f"{case.query_time} 查询 {case.focus_request} 结果，返回 1 行，来源 {visible_row['leg']} 第 {visible_row['source_rev']} 版，"
            f"结果 {visible_row['leg']} 第 {visible_row['rev']} 版：\n"
            f"account {visible_row['account']} | series {visible_row['series']} | {visible_row['side']} "
            f"| {visible_row['lots']} lots | {visible_row['price']} {gt['price_unit']}",
            step_path=step_path,
            sources=[f"snapshots.{gt['final_seq']}.legs.{case.focus_leg}"],
        )
        verdict_cn = "通过" if passed else "不符"
        collector.add(
            f"{case.assertion_time} 核对 {visible_row['leg']} 第 {visible_row['rev']} 版（申请 {case.focus_request}）："
            f"{_cn_field_label(exp.field)}预期为 {_cn_value_unit(exp.expected_value, exp.unit)}（来源：{exp.origin_label}），"
            f"实测 {_cn_value_unit(actual_val, exp.unit)}，核对{verdict_cn}。",
            kind="assertion",
            step_path=step_path,
            sources=[f"snapshots.{gt['final_seq']}.legs.{case.focus_leg}"],
        )
    elif style == "kv_transcript":
        collector.add(
            f"{case.query_time} RESULT_QUERY:: scope={case.focus_request} ({visible_row['series']}) | rows={len(all_rows)}\n"
            + "\n".join(all_rows),
            step_path=step_path,
            sources=[f"snapshots.{gt['final_seq']}.legs.{case.focus_leg}"],
        )
        verdict = "passed" if passed else "failed"
        collector.add(
            f"{case.assertion_time} ASSERTION_{verdict.upper()}:: request={case.focus_request} "
            f"| leg={visible_row['leg']} rev {visible_row['rev']} | field={exp.field} "
            f"| expected={exp_fmt} (origin: {exp.origin_label}) "
            f"| actual={act_fmt}",
            kind="assertion",
            step_path=step_path,
            sources=[f"snapshots.{gt['final_seq']}.legs.{case.focus_leg}"],
        )
    else:
        collector.add(
            f"{case.query_time} Query {case.focus_request} result (scope: {visible_row['series']} clearing legs), "
            f"returned {len(all_rows)} row(s):\n" + "\n".join(all_rows),
            step_path=step_path,
            sources=[f"snapshots.{gt['final_seq']}.legs.{case.focus_leg}"],
        )
        verdict = "passed" if passed else "failed"
        collector.add(
            f"{case.assertion_time} Verification {verdict} on {visible_row['leg']} rev {visible_row['rev']} ({case.focus_request}): "
            f"field {exp.field} expected {exp_fmt} (from {exp.origin_label}), "
            f"actual {act_fmt}.",
            kind="assertion",
            step_path=step_path,
            sources=[f"snapshots.{gt['final_seq']}.legs.{case.focus_leg}"],
        )

    return {
        "field": exp.field,
        "expected": exp.expected_value,
        "actual": actual_val,
        "mcs_actual": str(mcs_row[exp.field]),
        "unit": exp.unit,
        "passed": passed,
        "origin_kind": exp.origin_kind,
        "origin_label": exp.origin_label,
    }


def _render_ccd_case(case: ScenarioCase, receipt: dict[str, Any]) -> RenderedArtifact:
    collector = _FragmentCollector()
    checks = case.checkpoints["checks"]
    first_check_seq = checks[0]["seq"]
    first_snap = receipt["snapshots"][str(first_check_seq)]
    focus_scope = case.ccd_focus_scope or case.focus_request
    cycle = case.ccd_cycle or "C7"

    collector.add(
        f"业务日 {first_snap['day']} HKT | CCD {cycle} revision {first_snap['revision']} | 监测范围 {focus_scope}",
        step_path=("CCD Readiness",),
        sources=[f"snapshots.{first_check_seq}.day", f"snapshots.{first_check_seq}.revision"],
    )

    # Render pause notices + check polls directly from real MCS snapshots
    pause_by_seq = {p["seq"]: p["scope"] for p in case.checkpoints["pauses"]}
    last_focus_row: dict[str, Any] = {}
    last_focus_seq = first_check_seq

    # Group consecutive same-second checks when merged IF/FO lines requested
    i = 0
    while i < len(checks):
        ch = checks[i]
        seq = ch["seq"]
        snap = receipt["snapshots"][str(seq)]
        scope = ch["scope"]
        row = snap["tasks"][scope]
        ack_res = receipt["responses"][seq - 1]["result"]
        if ack_res != row:
            raise ValueError(f"MCS task response drift at seq={seq}")

        # Emit pause notice if scope was paused immediately before this check
        if (seq - 1) in pause_by_seq and pause_by_seq[seq - 1] == scope:
            p_snap = receipt["snapshots"][str(seq - 1)]
            collector.add(
                f"{_time_hhmm(p_snap)} Scope {scope} paused in clearing cycle {cycle}.",
                step_path=("CCD Readiness",),
                sources=[f"snapshots.{seq - 1}.paused"],
            )

        t_str = _time_hhmm(snap)
        blockers_str = ", ".join(row["blockers"]) or "none"

        # If merged IF/FO lines requested and next check is at the exact same timestamp
        if (
            case.ccd_merged_scopes
            and i + 1 < len(checks)
            and _time_hhmm(receipt["snapshots"][str(checks[i + 1]["seq"])]) == t_str
            and {scope, checks[i + 1]["scope"]} == {focus_scope, case.ccd_aux_scopes[0]}
        ):
            nxt = checks[i + 1]
            n_seq = nxt["seq"]
            n_snap = receipt["snapshots"][str(n_seq)]
            n_scope = nxt["scope"]
            n_row = n_snap["tasks"][n_scope]
            n_blockers = ", ".join(n_row["blockers"]) or "none"
            collector.add(
                f"{t_str} {cycle} merged poll: {scope} check #{row['attempt']} returned {row['status']} "
                f"(blockers: {blockers_str}); {n_scope} check #{n_row['attempt']} returned {n_row['status']} "
                f"(blockers: {n_blockers}).",
                step_path=("CCD Readiness",),
                sources=[f"snapshots.{seq}.tasks.{scope}", f"snapshots.{n_seq}.tasks.{n_scope}"],
            )
            if scope == focus_scope:
                last_focus_row, last_focus_seq = row, seq
            if n_scope == focus_scope:
                last_focus_row, last_focus_seq = n_row, n_seq
            i += 2
            continue

        collector.add(
            f"{t_str} {cycle} / {scope} check #{row['attempt']} returned {row['status']} (blockers: {blockers_str}).",
            step_path=("CCD Readiness",),
            sources=[f"snapshots.{seq}.at", f"snapshots.{seq}.tasks.{scope}", f"responses.{seq - 1}.result"],
        )
        if scope == focus_scope:
            last_focus_row, last_focus_seq = row, seq
        i += 1

    actual_status = last_focus_row["status"]
    passed = actual_status == case.expectation.expected_value
    if passed != case.expect_pass:
        raise ValueError(f"[{case.case_id}] CCD assertion mismatch")

    final_snap = receipt["snapshots"][str(last_focus_seq)]
    collector.add(
        f"{_time_hhmm(final_snap)} {focus_scope} check #{last_focus_row['attempt']} "
        f"{'passed' if passed else 'failed'} — expected {case.expectation.expected_value} "
        f"(from {case.expectation.origin_label}), actual {actual_status}.",
        kind="assertion",
        step_path=("CCD Readiness",),
        sources=[f"snapshots.{last_focus_seq}.tasks.{focus_scope}"],
    )

    context = collector.to_context(case.scenario_title)
    payload = context.model_visible_payload()
    leaks = scan_visible_leaks(payload)
    if leaks:
        raise ValueError(f"[{case.case_id}] Visible leak detected: {leaks}")

    return RenderedArtifact(
        context=context,
        visible_sha256=context.visible_digest(),
        source_trace=collector.source_trace,
        assertion_summary={
            "field": "status",
            "expected": case.expectation.expected_value,
            "actual": actual_status,
            "mcs_actual": actual_status,
            "unit": "status",
            "passed": passed,
            "origin_kind": case.expectation.origin_kind,
            "origin_label": case.expectation.origin_label,
        },
        mcs_ground_truth={
            "cycle": cycle,
            "focus_scope": focus_scope,
            "final_status": actual_status,
            "final_attempt": last_focus_row["attempt"],
            "final_blockers": last_focus_row["blockers"],
            "all_tasks": final_snap["tasks"],
        },
        removed_evidence=[],
    )


def render_scenario(case: ScenarioCase, receipt: dict[str, Any]) -> RenderedArtifact:
    """Render one validated, leak-free InvestigationContext from a real MCS receipt."""
    if case.render_style == "ccd_batch":
        return _render_ccd_case(case, receipt)

    collector = _FragmentCollector()
    gt = _build_give_up_ground_truth(case, receipt)

    _render_novation_step(collector, case, receipt, gt)
    _render_give_up_step(collector, case, receipt, gt)
    _render_take_up_step(collector, case, receipt, gt)

    # For multipage_21 / multipage_41, insert realistic diagnostic heartbeats BEFORE
    # the final Result Check & assertion so critical evidence lands on the final page!
    if case.render_style in ("multipage_21", "multipage_41"):
        desired_total = 21 if case.render_style == "multipage_21" else 41
        # Result check emits 2 fragments (readback + assertion); pad so assertion lands
        # on the final page (index 21 -> page 2, index 41 -> page 3).
        pad_needed = desired_total - len(collector.items) - 2
        if pad_needed < 1:
            raise ValueError(f"Insufficient padding room for {case.render_style}")
        for idx in range(1, pad_needed + 1):
            minute = 16 + (idx % 40)
            collector.add(
                f"09:{minute:02d} Clearing queue heartbeat #{idx:02d}: book {gt['series']} active, pending queue depth 0.",
                step_path=("Clearing Monitor",),
                sources=[f"snapshots.{gt['final_seq']}.day"],
            )

    assertion_summary = _render_result_check_step(collector, case, receipt, gt)

    if case.render_style == "multipage_21" and len(collector.items) != 21:
        raise ValueError(f"Expected 21 fragments, got {len(collector.items)}")
    if case.render_style == "multipage_41" and len(collector.items) != 41:
        raise ValueError(f"Expected 41 fragments, got {len(collector.items)}")

    context = collector.to_context(case.scenario_title)
    payload = context.model_visible_payload()

    leaks = scan_visible_leaks(payload)
    if leaks:
        raise ValueError(f"[{case.case_id}] Visible leak detected: {leaks}")

    if case.removal:
        serialized_lower = json.dumps(payload, ensure_ascii=False).lower()
        for forbidden in case.removal.forbidden_substrings:
            if forbidden.lower() in serialized_lower:
                raise ValueError(
                    f"[{case.case_id}] Removed evidence leaked forbidden substring {forbidden!r}"
                )

    return RenderedArtifact(
        context=context,
        visible_sha256=context.visible_digest(),
        source_trace=collector.source_trace,
        assertion_summary=assertion_summary,
        mcs_ground_truth={
            "business_day": gt["business_day"],
            "trade_day": gt["trade_day"],
            "series": gt["series"],
            "series_expiry": gt["series_expiry"],
            "series_route": gt["series_route"],
            "ccp": gt["ccp"],
            "focus_request": case.focus_request,
            "focus_leg": case.focus_leg,
            "source_rev": gt["source_rev"],
            "take_rev": gt["take_rev"],
            "final_rev": gt["final_rev"],
            "final_give_status": gt["final_give_row"]["status"],
            "mcs_final_leg": gt["final_leg"],
            "mcs_take_leg": gt["take_leg"],
        },
        removed_evidence=[case.removal.description] if case.removal else [],
    )
