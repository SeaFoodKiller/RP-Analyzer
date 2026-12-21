"""Scenario definitions for M3.2-R public development pack and 16 unseen confirmation events.

Every scenario builds a real MCS 3e7fe9fe614fe2e626ae763e67066646aaaccd67 command tape
and records explicit provenance (`mcs_native`, `synthetic_injection`, or
`handcrafted_control`). Private labels and provenance stay strictly outside visible logs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Literal

SourceKind = Literal["mcs_native", "synthetic_injection", "handcrafted_control"]
VariantKind = Literal["dev", "main", "reword", "remove", "target", "neighbor"]
RenderStyle = Literal[
    "structured_4step",
    "bilingual_prose_split",
    "kv_transcript",
    "ccd_batch",
    "multipage_21",
    "multipage_41",
]
RemovalMode = Literal["mapping", "readback", "take_receipt", "novation_origin"]


def business_weekdays(first: str, last: str) -> list[str]:
    """Generate ordered ISO weekday clearing calendar entries."""
    current = date.fromisoformat(first)
    end = date.fromisoformat(last)
    days: list[str] = []
    while current <= end:
        if current.weekday() < 5:
            days.append(current.isoformat())
        current += timedelta(days=1)
    return days


class CommandTape:
    """Business-readable builder for real MCS v1 command sequences with checkpoints."""

    def __init__(
        self,
        days: list[str],
        *,
        holidays: list[str] | None = None,
        half_days: list[str] | None = None,
        policy: dict[str, Any] | None = None,
    ) -> None:
        self.days = list(days)
        self.day = self.days[0]
        self.commands: list[dict[str, Any]] = []
        self.checkpoints: dict[str, Any] = {
            "trades": [],
            "splits": [],
            "rectifies": [],
            "averages": [],
            "gives": [],
            "takes": [],
            "checks": [],
            "closes": [],
            "opens": [],
            "pauses": [],
            "registers": [],
        }
        self._append(
            "init",
            day=self.day,
            calendar={
                "days": self.days,
                "holidays": list(holidays or []),
                "half_days": list(half_days or []),
            },
            policy={"timezone": "Asia/Hong_Kong", "platform": "DCASS", **(policy or {})},
        )

    def _append(self, op: str, **params: Any) -> int:
        self.commands.append({"op": op, **params})
        return len(self.commands)

    def account(
        self,
        account_id: str,
        *,
        participant: str | None = None,
        purpose: str = "HOUSE",
        **attrs: Any,
    ) -> int:
        return self._append(
            "account",
            account=account_id,
            participant=participant or account_id,
            purpose=purpose,
            **attrs,
        )

    def series(
        self,
        series_id: str,
        route: str,
        expiry: str,
        *,
        multiplier: str | None = None,
        **terms: Any,
    ) -> int:
        payload: dict[str, Any] = {"series": series_id, "route": route, "expiry": expiry, **terms}
        if multiplier is not None:
            payload["multiplier"] = multiplier
        return self._append("series", **payload)

    def clock(self, at: str) -> int:
        return self._append("clock", at=at)

    def trade(
        self,
        trade_id: str,
        series: str,
        buyer: str,
        seller: str,
        lots: int,
        price: str,
        **attrs: Any,
    ) -> int:
        seq = self._append(
            "trade",
            trade=trade_id,
            series=series,
            buyer=buyer,
            seller=seller,
            lots=lots,
            price=price,
            **attrs,
        )
        self.checkpoints["trades"].append({"trade": trade_id, "seq": seq})
        return seq

    def register(self, trade_id: str, decision: str = "APPROVE", *, margin_ok: bool = True, **attrs: Any) -> int:
        seq = self._append("register", trade=trade_id, decision=decision, margin_ok=margin_ok, **attrs)
        self.checkpoints["registers"].append({"trade": trade_id, "seq": seq})
        return seq

    def split(self, leg: str, parts: list[int]) -> int:
        seq = self._append("split", leg=leg, parts=parts)
        self.checkpoints["splits"].append({"leg": leg, "parts": list(parts), "seq": seq})
        return seq

    def rectify(self, leg: str, to: str, **attrs: Any) -> int:
        seq = self._append("rectify", leg=leg, to=to, **attrs)
        self.checkpoints["rectifies"].append({"leg": leg, "to": to, "seq": seq})
        return seq

    def average(self, legs: list[str], group: str) -> int:
        seq = self._append("average", legs=list(legs), group=group)
        self.checkpoints["averages"].append({"legs": list(legs), "group": group, "seq": seq})
        return seq

    def give(self, request: str, leg: str, to: str) -> int:
        seq = self._append("give", request=request, leg=leg, to=to)
        self.checkpoints["gives"].append({"request": request, "leg": leg, "to": to, "seq": seq})
        return seq

    def take(self, request: str, accept: bool) -> int:
        seq = self._append("take", request=request, accept=accept)
        self.checkpoints["takes"].append({"request": request, "accept": accept, "seq": seq})
        return seq

    def quote(self, series: str, value: str, kind: str = "CQ", **attrs: Any) -> int:
        return self._append(
            "quote",
            id=f"{series}.{self.day}.{kind}",
            day=self.day,
            series=series,
            value=value,
            kind=kind,
            **attrs,
        )

    def pause(self, scope: str) -> int:
        seq = self._append("pause", scope=scope)
        self.checkpoints["pauses"].append({"scope": scope, "seq": seq})
        return seq

    def check(self, scope: str, **attrs: Any) -> int:
        seq = self._append("check", scope=scope, **attrs)
        self.checkpoints["checks"].append({"scope": scope, "seq": seq, "attrs": dict(attrs)})
        return seq

    def close(self) -> int:
        seq = self._append("close")
        self.checkpoints["closes"].append({"day": self.day, "seq": seq})
        return seq

    def open_next_day(self, next_day: str | None = None) -> int:
        idx = self.days.index(self.day)
        resolved = next_day or self.days[idx + 1]
        self.day = resolved
        seq = self._append("open", day=resolved)
        self.checkpoints["opens"].append({"day": resolved, "seq": seq})
        return seq


@dataclass(frozen=True)
class ExpectationSpec:
    """Explicit test expectation and its business origin."""

    field: str
    expected_value: str
    unit: str
    origin_kind: Literal["source_leg", "take_up_receipt", "test_config_table", "clearing_rule"]
    origin_label: str


@dataclass(frozen=True)
class InjectionSpec:
    """Explicit record of any synthetic post-take field/row or conflict injection."""

    kind: str
    reason: str
    field_overrides: dict[str, Any] = field(default_factory=dict)
    extra_rows: list[dict[str, Any]] = field(default_factory=list)
    conflict_receipt: dict[str, Any] | None = None
    hide_rev2_show_rev3: bool = False
    shuffle_rows: bool = False
    plan_note: str | None = None
    negation_note: str | None = None


@dataclass(frozen=True)
class RemovalSpec:
    """Explicit record of removed evidence group and scrubbed duplicate leaks."""

    mode: RemovalMode
    description: str
    forbidden_substrings: tuple[str, ...]


@dataclass(frozen=True)
class ScenarioCase:
    """Complete producer definition for one visible test input."""

    case_id: str
    event_id: str
    variant: VariantKind
    split: Literal["public_dev", "confirmation"]
    source_kind: SourceKind
    scenario_title: str
    tape_id: str
    commands: list[dict[str, Any]]
    checkpoints: dict[str, Any]
    render_style: RenderStyle
    focus_request: str
    focus_leg: str
    expectation: ExpectationSpec
    query_time: str = "10:10"
    assertion_time: str = "10:11"
    neighbor_requests: tuple[str, ...] = ()
    neighbor_legs: tuple[str, ...] = ()
    ccd_cycle: str | None = None
    ccd_focus_scope: str | None = None
    ccd_aux_scopes: tuple[str, ...] = ()
    ccd_merged_scopes: bool = False
    injection: InjectionSpec | None = None
    removal: RemovalSpec | None = None
    expect_pass: bool = False
    summary: str = ""
    pair_diff_summary: str = ""
    step_times: dict[str, str] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Public development & control cases (8 families / 12 concrete cases)
# ---------------------------------------------------------------------------


def _build_dev_01_tape() -> CommandTape:
    tape = CommandTape(business_weekdays("2026-09-11", "2026-09-15"))
    for acc in ("A", "B", "D"):
        tape.account(acc)
    tape.series("SIM-IF", "IF", "2026-10-29", multiplier="50")
    tape.clock("08:01:00")
    tape.trade("T17", "SIM-IF", buyer="A", seller="D", lots=6, price="125")
    tape.clock("08:05:00")
    tape.give("G1", "T17:B", "B")
    tape.clock("09:12:00")
    tape.take("G1", accept=True)
    return tape


def _build_dev_02_tape() -> CommandTape:
    tape = CommandTape(business_weekdays("2026-09-14", "2026-09-16"))
    for acc in ("M1", "M2", "M9"):
        tape.account(acc)
    tape.series("SIM-IF-M2", "IF", "2026-10-29", multiplier="50")
    tape.clock("08:10:00")
    tape.trade("T21", "SIM-IF-M2", buyer="M1", seller="M9", lots=6, price="180")
    tape.clock("08:25:00")
    tape.give("G10", "T21:B", "M2")
    tape.clock("09:05:00")
    tape.take("G10", accept=True)
    return tape


def _build_dev_03_tape() -> CommandTape:
    tape = CommandTape(business_weekdays("2026-09-15", "2026-09-17"))
    for acc in ("A", "B", "C", "D"):
        tape.account(acc)
    tape.series("SIM-IF-M3", "IF", "2026-10-29", multiplier="50")
    tape.clock("08:15:00")
    tape.trade("T24", "SIM-IF-M3", buyer="A", seller="D", lots=10, price="240")
    tape.split("T24:B", [4, 6])
    tape.clock("08:30:00")
    tape.give("G21", "T24:B:1", "B")
    tape.give("G22", "T24:B:2", "C")
    tape.clock("09:20:00")
    tape.take("G21", accept=True)
    tape.take("G22", accept=True)
    return tape


def _build_dev_04_tape() -> CommandTape:
    tape = CommandTape(business_weekdays("2026-09-16", "2026-09-18"))
    for acc in ("P1", "P2", "P9"):
        tape.account(acc)
    tape.series("SIM-IF-M4", "IF", "2026-10-29", multiplier="50")
    tape.clock("08:20:00")
    tape.trade("T28", "SIM-IF-M4", buyer="P1", seller="P9", lots=8, price="215")
    tape.clock("08:35:00")
    tape.give("G28", "T28:B", "P2")
    tape.clock("09:18:00")
    tape.take("G28", accept=True)
    return tape


def _build_dev_05_tape() -> CommandTape:
    tape = CommandTape(business_weekdays("2026-09-17", "2026-09-21"))
    tape.account("A1", participant="PA")
    tape.account("B1", participant="PB")
    tape.account("B2", participant="PB")
    tape.account("S1", participant="PS")
    tape.series("SIM-IF-M5", "IF", "2026-10-29", multiplier="50")
    tape.clock("08:12:00")
    tape.trade("T31", "SIM-IF-M5", buyer="A1", seller="S1", lots=5, price="310")
    tape.clock("08:22:00")
    tape.give("G31", "T31:B", "B1")
    tape.clock("09:04:00")
    tape.take("G31", accept=True)
    tape.clock("09:40:00")
    # Real MCS rectify advances T31:B from rev 2 (B1) to rev 3 (B2)
    tape.rectify("T31:B", "B2")
    return tape


def _build_dev_06_tape() -> CommandTape:
    tape = CommandTape(business_weekdays("2026-09-18", "2026-09-22"))
    for acc in ("A6", "B6", "S6"):
        tape.account(acc)
    tape.series("SIM-IF-M6", "IF", "2026-10-29", multiplier="50")
    tape.clock("08:15:00")
    tape.trade("T35", "SIM-IF-M6", buyer="A6", seller="S6", lots=4, price="195")
    tape.clock("08:40:00")
    tape.give("G41", "T35:B", "B6")
    tape.quote("SIM-IF-M6", "198")
    tape.clock("20:31:00")
    tape.close()
    return tape


def _build_dev_07_ccd_tape() -> CommandTape:
    tape = CommandTape(business_weekdays("2026-09-21", "2026-09-25"))
    for acc in ("CA", "CB"):
        tape.account(acc)
    tape.series("IF-SEP", "IF", "2026-09-29", multiplier="50")
    tape.series("FO-SEP", "FO", "2026-09-25", option="CALL", strike="19500", target="IF-SEP", multiplier="50")
    tape.series("IR-SEP", "IR", "2026-12-15", multiplier="12500", tick="0.01")
    tape.series("FX-SEP", "FX", "2026-10-19", multiplier="100000", tick="0.0001")
    tape.trade("T40", "FO-SEP", buyer="CA", seller="CB", lots=2, price="40")
    tape.trade("T41", "IF-SEP", buyer="CB", seller="CA", lots=2, price="19500")
    tape.trade("T42", "IR-SEP", buyer="CA", seller="CB", lots=1, price="95.80")
    tape.trade("T43", "FX-SEP", buyer="CA", seller="CB", lots=1, price="7.1500")
    tape.quote("FO-SEP", "42")
    tape.quote("IF-SEP", "19510")
    tape.quote("IR-SEP", "95.85")
    tape.quote("FX-SEP", "7.1510")
    tape.clock("20:31:00")
    tape.close()
    tape.open_next_day("2026-09-22")
    tape.clock("16:45:00")
    tape.check("IF-SEP", dependencies=["FO-SEP"], gate="17:00:00")
    tape.check("FO-SEP", action="start")
    tape.pause("IR-SEP")
    tape.check("IR-SEP")
    tape.check("FX-SEP", action="cancel")
    tape.check("IF-SEP")
    tape.clock("17:10:00")
    # Same-second distinct check rounds at 17:10:00
    tape.check("FO-SEP", valid=False)
    tape.check("IF-SEP")
    return tape


def _build_dev_08_tape() -> CommandTape:
    tape = CommandTape(business_weekdays("2026-09-23", "2026-09-25"))
    for acc in ("MP_A", "MP_B", "MP_S"):
        tape.account(acc)
    tape.series("SIM-IF-M8", "IF", "2026-10-29", multiplier="50")
    tape.clock("08:05:00")
    tape.trade("T48", "SIM-IF-M8", buyer="MP_A", seller="MP_S", lots=10, price="260")
    tape.clock("08:20:00")
    tape.give("G81", "T48:B", "MP_B")
    tape.clock("09:15:00")
    tape.take("G81", accept=True)
    return tape


def public_dev_scenarios() -> list[ScenarioCase]:
    """Return all 12 public development & control scenarios across 8 themes."""
    t01 = _build_dev_01_tape()
    t02 = _build_dev_02_tape()
    t03 = _build_dev_03_tape()
    t04 = _build_dev_04_tape()
    t05 = _build_dev_05_tape()
    t06 = _build_dev_06_tape()
    t07 = _build_dev_07_ccd_tape()
    t08 = _build_dev_08_tape()

    return [
        ScenarioCase(
            case_id="dev-01-qty-mismatch",
            event_id="dev-01",
            variant="dev",
            split="public_dev",
            source_kind="synthetic_injection",
            scenario_title="Post-trade IF give-up quantity verification",
            tape_id="dev-01",
            commands=t01.commands,
            checkpoints=t01.checkpoints,
            render_style="structured_4step",
            focus_request="G1",
            focus_leg="T17:B",
            expectation=ExpectationSpec(
                field="lots",
                expected_value="6",
                unit="lots",
                origin_kind="source_leg",
                origin_label="source leg T17:B rev 1",
            ),
            injection=InjectionSpec(
                kind="result_field_override",
                reason="Post-take clearing result row injects 7 lots vs real MCS 6 lots",
                field_overrides={"lots": 7},
            ),
            summary="Worked 4-step Give-Up accepted with 6->7 lots result mismatch.",
        ),
        ScenarioCase(
            case_id="dev-01-success-control",
            event_id="dev-01",
            variant="dev",
            split="public_dev",
            source_kind="mcs_native",
            scenario_title="Post-trade IF give-up quantity verification",
            tape_id="dev-01",
            commands=t01.commands,
            checkpoints=t01.checkpoints,
            render_style="structured_4step",
            focus_request="G1",
            focus_leg="T17:B",
            expectation=ExpectationSpec(
                field="lots",
                expected_value="6",
                unit="lots",
                origin_kind="source_leg",
                origin_label="source leg T17:B rev 1",
            ),
            expect_pass=True,
            summary="Passing baseline on the identical real MCS flow (6 lots == 6 lots).",
        ),
        ScenarioCase(
            case_id="dev-01-remove-mapping",
            event_id="dev-01",
            variant="dev",
            split="public_dev",
            source_kind="synthetic_injection",
            scenario_title="Post-trade IF give-up quantity verification",
            tape_id="dev-01",
            commands=t01.commands,
            checkpoints=t01.checkpoints,
            render_style="structured_4step",
            focus_request="G1",
            focus_leg="T17:B",
            expectation=ExpectationSpec(
                field="lots",
                expected_value="6",
                unit="lots",
                origin_kind="source_leg",
                origin_label="source leg T17:B rev 1",
            ),
            injection=InjectionSpec(
                kind="result_field_override",
                reason="Post-take clearing result row injects 7 lots with mapping/revision link stripped",
                field_overrides={"lots": 7},
            ),
            removal=RemovalSpec(
                mode="mapping",
                description="Remove mapping and revision link between result row and G1 / T17:B rev 1",
                forbidden_substrings=("rev 2", "revision 2", "source T17:B"),
            ),
            summary="Same 6->7 flow with source-to-result mapping and revision link removed.",
        ),
        ScenarioCase(
            case_id="dev-01-remove-readback",
            event_id="dev-01",
            variant="dev",
            split="public_dev",
            source_kind="synthetic_injection",
            scenario_title="Post-trade IF give-up quantity verification",
            tape_id="dev-01",
            commands=t01.commands,
            checkpoints=t01.checkpoints,
            render_style="structured_4step",
            focus_request="G1",
            focus_leg="T17:B",
            expectation=ExpectationSpec(
                field="lots",
                expected_value="6",
                unit="lots",
                origin_kind="source_leg",
                origin_label="source leg T17:B rev 1",
            ),
            injection=InjectionSpec(
                kind="result_field_override",
                reason="Independent result readback omitted; only assertion reports 7 lots",
                field_overrides={"lots": 7},
            ),
            removal=RemovalSpec(
                mode="readback",
                description="Remove independent result query readback leaving assertion text only",
                forbidden_substrings=("Query G1 result", "rev 2"),
            ),
            summary="Same 6->7 flow with independent readback removed (assertion-only evidence).",
        ),
        ScenarioCase(
            case_id="dev-02-wrong-expectation",
            event_id="dev-02",
            variant="dev",
            split="public_dev",
            source_kind="mcs_native",
            scenario_title="Post-trade IF give-up expectation alignment check",
            tape_id="dev-02",
            commands=t02.commands,
            checkpoints=t02.checkpoints,
            render_style="structured_4step",
            focus_request="G10",
            focus_leg="T21:B",
            expectation=ExpectationSpec(
                field="lots",
                expected_value="5",
                unit="lots",
                origin_kind="test_config_table",
                origin_label="test case input parameter",
            ),
            summary="Pure MCS native output (source=6, readback=6) vs wrong test expectation (5).",
        ),
        ScenarioCase(
            case_id="dev-03-multi-row-neighbor",
            event_id="dev-03",
            variant="dev",
            split="public_dev",
            source_kind="synthetic_injection",
            scenario_title="Split-leg IF give-up result row reconciliation",
            tape_id="dev-03",
            commands=t03.commands,
            checkpoints=t03.checkpoints,
            render_style="structured_4step",
            focus_request="G21",
            focus_leg="T24:B:1",
            neighbor_requests=("G22",),
            neighbor_legs=("T24:B:2",),
            expectation=ExpectationSpec(
                field="lots",
                expected_value="4",
                unit="lots",
                origin_kind="source_leg",
                origin_label="source leg T24:B:1 rev 1",
            ),
            injection=InjectionSpec(
                kind="ambiguous_multi_row_plus_neighbor_change",
                reason="Extra unkeyed candidate row for G21 (5 lots) alongside 4-lot row, plus neighbor G22 row shuffled & altered",
                field_overrides={"lots": 5},
                extra_rows=[
                    {
                        "label": "candidate_alt",
                        "account": "B",
                        "series": "SIM-IF-M3",
                        "side": "BUY",
                        "lots": 4,
                        "price": "240",
                        "revision": None,
                        "request": "G21",
                    },
                    {
                        "label": "neighbor_row",
                        "account": "C",
                        "series": "SIM-IF-M3",
                        "side": "BUY",
                        "lots": 8,
                        "price": "240",
                        "revision": 2,
                        "leg": "T24:B:2",
                        "request": "G22",
                    },
                ],
                shuffle_rows=True,
            ),
            summary="Ambiguous multi-row candidate result for G21 plus modified/shuffled neighbor G22.",
        ),
        ScenarioCase(
            case_id="dev-04-reword-prose",
            event_id="dev-04",
            variant="dev",
            split="public_dev",
            source_kind="synthetic_injection",
            scenario_title="期货成交转出核对流水记录",
            tape_id="dev-04",
            commands=t04.commands,
            checkpoints=t04.checkpoints,
            render_style="bilingual_prose_split",
            focus_request="G28",
            focus_leg="T28:B",
            expectation=ExpectationSpec(
                field="lots",
                expected_value="8",
                unit="lots",
                origin_kind="source_leg",
                origin_label="source leg T28:B rev 1",
            ),
            injection=InjectionSpec(
                kind="result_field_override",
                reason="Post-take clearing result injects 10 lots vs real MCS 8 lots in bilingual split-table prose",
                field_overrides={"lots": 10},
            ),
            summary="Bilingual narrative prose with split table header and co-occurring business/expiry dates.",
        ),
        ScenarioCase(
            case_id="dev-05-bad-receiver-rev",
            event_id="dev-05",
            variant="dev",
            split="public_dev",
            source_kind="synthetic_injection",
            scenario_title="Post-trade IF give-up receiver and revision audit",
            tape_id="dev-05",
            commands=t05.commands,
            checkpoints=t05.checkpoints,
            render_style="structured_4step",
            focus_request="G31",
            focus_leg="T31:B",
            expectation=ExpectationSpec(
                field="account",
                expected_value="B1",
                unit="account",
                origin_kind="take_up_receipt",
                origin_label="Take-Up receipt G31 (rev 2)",
            ),
            injection=InjectionSpec(
                kind="unlinked_downstream_revision",
                reason="Real MCS rectify produced rev 3 (B2); result query returns only unlinked rev 3 without rev 2",
                hide_rev2_show_rev3=True,
            ),
            summary="Receiver B1 accepted rev 2, but readback returns only unlinked rev 3 on account B2.",
        ),
        ScenarioCase(
            case_id="dev-06-expiry-conflict",
            event_id="dev-06",
            variant="dev",
            split="public_dev",
            source_kind="handcrafted_control",
            scenario_title="End-of-day give-up terminal state check",
            tape_id="dev-06",
            commands=t06.commands,
            checkpoints=t06.checkpoints,
            render_style="structured_4step",
            focus_request="G41",
            focus_leg="T35:B",
            expectation=ExpectationSpec(
                field="status",
                expected_value="ACCEPTED",
                unit="status",
                origin_kind="clearing_rule",
                origin_label="end-of-day settlement check",
            ),
            query_time="20:31",
            assertion_time="20:32",
            injection=InjectionSpec(
                kind="terminal_state_conflict",
                reason="Real MCS expired G41 at close; handcrafted conflicting ACCEPTED receipt plus plan & negation notes",
                conflict_receipt={"request": "G41", "receiver": "B6", "status": "ACCEPTED", "time": "20:31"},
                plan_note="19:50 Operations planned to re-submit transfer instructions if settlement remained open.",
                negation_note="20:30 Desk noted no rejection message was received from counterparty B6.",
            ),
            summary="Mutually exclusive terminal conflict (ACCEPTED vs closing EXPIRED) with plan & negation notes.",
        ),
        ScenarioCase(
            case_id="dev-07-ccd-regression",
            event_id="dev-07",
            variant="dev",
            split="public_dev",
            source_kind="mcs_native",
            scenario_title="Clearing cycle readiness check for IF-SEP",
            tape_id="dev-07",
            commands=t07.commands,
            checkpoints=t07.checkpoints,
            render_style="ccd_batch",
            focus_request="IF-SEP",
            focus_leg="",
            ccd_cycle="C7",
            ccd_focus_scope="IF-SEP",
            ccd_aux_scopes=("FO-SEP", "IR-SEP", "FX-SEP"),
            ccd_merged_scopes=True,
            expectation=ExpectationSpec(
                field="status",
                expected_value="COMPLETED",
                unit="status",
                origin_kind="clearing_rule",
                origin_label="CCD readiness gate C7",
            ),
            query_time="17:10",
            assertion_time="17:10",
            summary="Real MCS CCD batch readiness with SUSPENDED/CANCELLED scopes, merged IF/FO lines, same-second rounds.",
        ),
        ScenarioCase(
            case_id="dev-08-multipage-21",
            event_id="dev-08",
            variant="dev",
            split="public_dev",
            source_kind="synthetic_injection",
            scenario_title="Multi-page clearing settlement verification (2 pages)",
            tape_id="dev-08",
            commands=t08.commands,
            checkpoints=t08.checkpoints,
            render_style="multipage_21",
            focus_request="G81",
            focus_leg="T48:B",
            expectation=ExpectationSpec(
                field="lots",
                expected_value="10",
                unit="lots",
                origin_kind="source_leg",
                origin_label="source leg T48:B rev 1",
            ),
            injection=InjectionSpec(
                kind="result_field_override",
                reason="Result row injects 12 lots vs real MCS 10 lots on page 2 of 21 fragments",
                field_overrides={"lots": 12},
            ),
            summary="21-fragment / 2-page log placing final result readback and failure assertion on page 2.",
        ),
        ScenarioCase(
            case_id="dev-08-multipage-41",
            event_id="dev-08",
            variant="dev",
            split="public_dev",
            source_kind="synthetic_injection",
            scenario_title="Multi-page clearing settlement verification (3 pages)",
            tape_id="dev-08",
            commands=t08.commands,
            checkpoints=t08.checkpoints,
            render_style="multipage_41",
            focus_request="G81",
            focus_leg="T48:B",
            expectation=ExpectationSpec(
                field="price",
                expected_value="260",
                unit="points",
                origin_kind="source_leg",
                origin_label="source leg T48:B rev 1",
            ),
            injection=InjectionSpec(
                kind="result_field_override",
                reason="Result row injects price 264 vs real MCS 260 on page 3 of 41 fragments",
                field_overrides={"price": "264"},
            ),
            summary="41-fragment / 3-page log placing final result readback and failure assertion on page 3.",
        ),
    ]


# ---------------------------------------------------------------------------
# 16 Brand-New Unseen Confirmation Events × 2 Paired Variants = 32 Inputs
# ---------------------------------------------------------------------------


def _pair_input_ids(event_num: int) -> tuple[str, str]:
    """Deterministic alternating opaque input IDs (main_id, variant_id)."""
    a = f"I{event_num:02d}A"
    b = f"I{event_num:02d}B"
    return (a, b) if event_num % 2 == 1 else (b, a)


def confirmation_scenarios() -> list[ScenarioCase]:
    """Build 16 unique unseen business events × 2 paired variants = 32 inputs."""
    cases: list[ScenarioCase] = []

    # ---- E01 (reword): Whole buy-leg IF Give-Up (CLIENT->OMNIBUS) -> quantity +2 mismatch ----
    t01 = CommandTape(business_weekdays("2026-10-05", "2026-10-09"))
    t01.account("BRK1", purpose="CLIENT", beneficiary="CLI_101")
    t01.account("BRK2", purpose="OMNIBUS")
    t01.account("CPTY1", purpose="HOUSE")
    t01.series("HSI-OCT26", "IF", "2026-10-29", multiplier="50")
    t01.clock("08:03:00")
    t01.trade("TR101", "HSI-OCT26", buyer="BRK1", seller="CPTY1", lots=9, price="19450")
    t01.clock("08:11:00")
    t01.give("GU101", "TR101:B", "BRK2")
    t01.clock("09:16:00")
    t01.take("GU101", accept=True)
    m01, v01 = _pair_input_ids(1)
    e01_exp = ExpectationSpec("lots", "9", "lots", "source_leg", "source leg TR101:B rev 1")
    e01_inj = InjectionSpec("result_field_override", "Result lots 9->11 (+2 lots)", {"lots": 11})
    cases.extend([
        ScenarioCase(
            case_id=m01, event_id="E01", variant="main", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Post-trade index futures transfer quantity verification",
            tape_id="E01", commands=t01.commands, checkpoints=t01.checkpoints,
            render_style="structured_4step", focus_request="GU101", focus_leg="TR101:B",
            expectation=e01_exp, injection=e01_inj, query_time="10:05", assertion_time="10:06",
            pair_diff_summary="E01 main (structured 4-step) vs reword (bilingual prose + split table header); identical facts.",
        ),
        ScenarioCase(
            case_id=v01, event_id="E01", variant="reword", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="指数期货整腿转出结果手数复核",
            tape_id="E01", commands=t01.commands, checkpoints=t01.checkpoints,
            render_style="bilingual_prose_split", focus_request="GU101", focus_leg="TR101:B",
            expectation=e01_exp, injection=e01_inj, query_time="10:05", assertion_time="10:06",
            pair_diff_summary="E01 reword: bilingual prose + split table header; all IDs, values, times, and units identical.",
        ),
    ])

    # ---- E02 (reword): 2-way split sell-leg IF Give-Up -> wrong expectation (5 vs 7) ----
    t02 = CommandTape(business_weekdays("2026-10-06", "2026-10-09"))
    for acc in ("DESK_A", "DESK_B", "MAKER_X"):
        t02.account(acc)
    t02.series("HSCE-NOV26", "IF", "2026-11-27", multiplier="50")
    t02.clock("08:06:00")
    t02.trade("TR202", "HSCE-NOV26", buyer="MAKER_X", seller="DESK_A", lots=12, price="7240")
    t02.split("TR202:S", [5, 7])
    t02.clock("08:19:00")
    t02.give("GU202", "TR202:S:2", "DESK_B")
    t02.clock("09:22:00")
    t02.take("GU202", accept=True)
    m02, v02 = _pair_input_ids(2)
    e02_exp = ExpectationSpec("lots", "5", "lots", "test_config_table", "test case input parameter")
    cases.extend([
        ScenarioCase(
            case_id=m02, event_id="E02", variant="main", split="confirmation",
            source_kind="mcs_native",
            scenario_title="Split sell-leg give-up expectation verification",
            tape_id="E02", commands=t02.commands, checkpoints=t02.checkpoints,
            render_style="structured_4step", focus_request="GU202", focus_leg="TR202:S:2",
            neighbor_legs=("TR202:S:1",),
            expectation=e02_exp, query_time="10:12", assertion_time="10:13",
            pair_diff_summary="E02 pure MCS native (readback=7, source=7, expected=5); reword uses kv_transcript + Chinese memo.",
        ),
        ScenarioCase(
            case_id=v02, event_id="E02", variant="reword", split="confirmation",
            source_kind="mcs_native",
            scenario_title="卖方拆分腿转出预期口径核查",
            tape_id="E02", commands=t02.commands, checkpoints=t02.checkpoints,
            render_style="kv_transcript", focus_request="GU202", focus_leg="TR202:S:2",
            neighbor_legs=("TR202:S:1",),
            expectation=e02_exp, query_time="10:12", assertion_time="10:13",
            pair_diff_summary="E02 reword: kv_transcript format with identical facts (source=7, readback=7, expected=5).",
        ),
    ])

    # ---- E03 (reword): Pre-give rectify + SEOCH SO NCP/GCP Give-Up -> price +0.25 HKD ----
    t03 = CommandTape(business_weekdays("2026-10-07", "2026-10-09"))
    t03.account("CLI_A", participant="P1", purpose="CLIENT", ccp="SEOCH")
    t03.account("HOUSE_A", participant="P1", purpose="HOUSE", ccp="SEOCH")
    t03.account("NCP_B", participant="P2", purpose="HOUSE", ccp="SEOCH", ncp=True, gcp="GCP_2", agreement="AGR-2026")
    t03.account("MM_S", participant="P3", purpose="HOUSE", ccp="SEOCH")
    t03.series("HKB-C100-NOV", "SO", "2026-11-26", multiplier="500", option="CALL", strike="100", underlying="HKB")
    t03.clock("08:08:00")
    t03.trade("TR303", "HKB-C100-NOV", buyer="CLI_A", seller="MM_S", lots=4, price="3.40")
    t03.clock("08:14:00")
    t03.rectify("TR303:B", "HOUSE_A")
    t03.clock("08:25:00")
    t03.give("GU303", "TR303:B", "NCP_B")
    t03.clock("09:30:00")
    t03.take("GU303", accept=True)
    m03, v03 = _pair_input_ids(3)
    e03_exp = ExpectationSpec("price", "3.40", "HKD", "source_leg", "source leg TR303:B rev 2")
    e03_inj = InjectionSpec("result_field_override", "Result price 3.40->3.65 HKD (+0.25 HKD)", {"price": "3.65"})
    cases.extend([
        ScenarioCase(
            case_id=m03, event_id="E03", variant="main", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Stock option give-up premium price check",
            tape_id="E03", commands=t03.commands, checkpoints=t03.checkpoints,
            render_style="structured_4step", focus_request="GU303", focus_leg="TR303:B",
            expectation=e03_exp, injection=e03_inj, query_time="10:18", assertion_time="10:19",
            pair_diff_summary="E03 SEOCH SO rectify (rev 1->2) + NCP give-up (rev 2->3) price mismatch; reword switches to bilingual prose split-table.",
        ),
        ScenarioCase(
            case_id=v03, event_id="E03", variant="reword", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="股票期权更正后转出成交价核验",
            tape_id="E03", commands=t03.commands, checkpoints=t03.checkpoints,
            render_style="bilingual_prose_split", focus_request="GU303", focus_leg="TR303:B",
            expectation=e03_exp, injection=e03_inj, query_time="10:18", assertion_time="10:19",
            pair_diff_summary="E03 reword: bilingual prose + split header with identical rev 2->3 and price 3.40 vs 3.65 HKD.",
        ),
    ])

    # ---- E04 (reword): APT average-price combined leg SF Give-Up -> wrong receiver account ----
    t04 = CommandTape(business_weekdays("2026-10-08", "2026-10-12"))
    for acc in ("FUND_1", "FUND_2", "BROKER_Z"):
        t04.account(acc)
    t04.series("SF-TECH-DEC", "SF", "2026-12-30", multiplier="400", tick="0.01", underlying="TECH")
    t04.clock("08:09:00")
    t04.trade("TR404A", "SF-TECH-DEC", buyer="FUND_1", seller="BROKER_Z", lots=3, price="54.20")
    t04.trade("TR404B", "SF-TECH-DEC", buyer="FUND_1", seller="BROKER_Z", lots=5, price="54.60")
    t04.clock("08:21:00")
    t04.average(["TR404A:B", "TR404B:B"], "GRP404")
    t04.clock("08:33:00")
    t04.give("GU404", "GRP404:AVG", "FUND_2")
    t04.clock("09:42:00")
    t04.take("GU404", accept=True)
    m04, v04 = _pair_input_ids(4)
    e04_exp = ExpectationSpec("account", "FUND_2", "account", "take_up_receipt", "Take-Up receipt GU404")
    e04_inj = InjectionSpec("result_field_override", "Result account FUND_2->FUND_9", {"account": "FUND_9"})
    cases.extend([
        ScenarioCase(
            case_id=m04, event_id="E04", variant="main", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Average-price combined leg give-up account verification",
            tape_id="E04", commands=t04.commands, checkpoints=t04.checkpoints,
            render_style="structured_4step", focus_request="GU404", focus_leg="GRP404:AVG",
            expectation=e04_exp, injection=e04_inj, query_time="10:25", assertion_time="10:26",
            pair_diff_summary="E04 APT combined leg give-up wrong receiver account; reword uses kv_transcript narrative.",
        ),
        ScenarioCase(
            case_id=v04, event_id="E04", variant="reword", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="均价合并腿转出接收账户核对",
            tape_id="E04", commands=t04.commands, checkpoints=t04.checkpoints,
            render_style="kv_transcript", focus_request="GU404", focus_leg="GRP404:AVG",
            expectation=e04_exp, injection=e04_inj, query_time="10:25", assertion_time="10:26",
            pair_diff_summary="E04 reword: kv_transcript bilingual memo preserving identical APT leg and FUND_2 vs FUND_9 mismatch.",
        ),
    ])

    # ---- E05 (remove): Block trade + register(APPROVE) IF Give-Up -> REMOVE mapping/revision ----
    t05 = CommandTape(business_weekdays("2026-10-12", "2026-10-16"))
    for acc in ("BLK_A", "BLK_B", "BLK_S"):
        t05.account(acc)
    t05.series("HSI-DEC26", "IF", "2026-12-30", multiplier="50")
    t05.clock("10:15:00")
    t05.trade("TR505", "HSI-DEC26", buyer="BLK_A", seller="BLK_S", lots=15, price="19820", block=True)
    t05.clock("10:20:00")
    t05.register("TR505", decision="APPROVE", margin_ok=True)
    t05.clock("10:35:00")
    t05.give("GU505", "TR505:B", "BLK_B")
    t05.clock("11:10:00")
    t05.take("GU505", accept=True)
    m05, v05 = _pair_input_ids(5)
    e05_exp = ExpectationSpec("lots", "15", "lots", "source_leg", "source leg TR505:B rev 1")
    e05_inj = InjectionSpec("result_field_override", "Result lots 15->18 (+3 lots)", {"lots": 18})
    cases.extend([
        ScenarioCase(
            case_id=m05, event_id="E05", variant="main", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Block trade give-up post-registration quantity check",
            tape_id="E05", commands=t05.commands, checkpoints=t05.checkpoints,
            render_style="structured_4step", focus_request="GU505", focus_leg="TR505:B",
            expectation=e05_exp, injection=e05_inj, query_time="11:40", assertion_time="11:41",
            pair_diff_summary="E05 block trade give-up qty 15->18; remove strips source-to-result mapping & rev 2 linkage.",
        ),
        ScenarioCase(
            case_id=v05, event_id="E05", variant="remove", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Block trade give-up post-registration quantity check",
            tape_id="E05", commands=t05.commands, checkpoints=t05.checkpoints,
            render_style="structured_4step", focus_request="GU505", focus_leg="TR505:B",
            expectation=e05_exp, injection=e05_inj, query_time="11:40", assertion_time="11:41",
            removal=RemovalSpec(
                mode="mapping",
                description="Remove mapping & revision link between result row and GU505 / TR505:B rev 1",
                forbidden_substrings=("rev 2", "revision 2", "source TR505:B"),
            ),
            pair_diff_summary="E05 remove: drops mapping/revision link from result check and assertion with zero duplicate leaks.",
        ),
    ])

    # ---- E06 (remove): Next-day T+1 adjustment IR Give-Up -> REMOVE independent readback ----
    t06 = CommandTape(business_weekdays("2026-10-13", "2026-10-16"))
    for acc in ("RATE_A", "RATE_B", "RATE_S"):
        t06.account(acc)
    t06.series("IR-DEC26", "IR", "2026-12-15", multiplier="12500", tick="0.01")
    t06.clock("09:05:00")
    t06.trade("TR606", "IR-DEC26", buyer="RATE_A", seller="RATE_S", lots=6, price="96.25")
    t06.quote("IR-DEC26", "96.30")
    t06.clock("20:31:00")
    t06.close()
    t06.open_next_day("2026-10-14")
    t06.clock("08:30:00")
    t06.give("GU606", "TR606:B", "RATE_B")
    t06.clock("09:45:00")
    t06.take("GU606", accept=True)
    m06, v06 = _pair_input_ids(6)
    e06_exp = ExpectationSpec("price", "96.25", "points", "source_leg", "source leg TR606:B rev 1")
    e06_inj = InjectionSpec("result_field_override", "Result price 96.25->96.40 (+0.15 points)", {"price": "96.40"})
    cases.extend([
        ScenarioCase(
            case_id=m06, event_id="E06", variant="main", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Next-day interest-rate futures give-up price verification",
            tape_id="E06", commands=t06.commands, checkpoints=t06.checkpoints,
            render_style="structured_4step", focus_request="GU606", focus_leg="TR606:B",
            expectation=e06_exp, injection=e06_inj, query_time="10:15", assertion_time="10:16",
            pair_diff_summary="E06 next-day IR give-up price 96.25->96.40; remove drops independent readback leaving assertion only.",
        ),
        ScenarioCase(
            case_id=v06, event_id="E06", variant="remove", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Next-day interest-rate futures give-up price verification",
            tape_id="E06", commands=t06.commands, checkpoints=t06.checkpoints,
            render_style="structured_4step", focus_request="GU606", focus_leg="TR606:B",
            expectation=e06_exp, injection=e06_inj, query_time="10:15", assertion_time="10:16",
            removal=RemovalSpec(
                mode="readback",
                description="Remove independent post-take result query readback fragment",
                forbidden_substrings=("Query GU606 result", "rev 2"),
            ),
            pair_diff_summary="E06 remove: deletes independent readback row; only test assertion claims actual=96.40.",
        ),
    ])

    # ---- E07 (remove): Night-session FX trade booked next day + REJECTED Give-Up -> REMOVE Take-Up receipt ----
    t07 = CommandTape(business_weekdays("2026-10-14", "2026-10-16"))
    for acc in ("FX_A", "FX_B", "FX_S"):
        t07.account(acc)
    t07.series("FX-CNH-NOV", "FX", "2026-11-16", multiplier="100000", tick="0.0001")
    t07.clock("19:15:00")
    t07.trade("TR707", "FX-CNH-NOV", buyer="FX_A", seller="FX_S", lots=4, price="7.1850", session="N", at="19:15:00")
    t07.quote("FX-CNH-NOV", "7.1860")
    t07.clock("20:31:00")
    t07.close()
    t07.open_next_day("2026-10-15")
    t07.clock("08:40:00")
    t07.give("GU707", "TR707:B", "FX_B")
    t07.clock("09:20:00")
    t07.take("GU707", accept=False)
    m07, v07 = _pair_input_ids(7)
    e07_exp = ExpectationSpec("account", "FX_B", "account", "clearing_rule", "give-up receiver assignment FX_B")
    cases.extend([
        ScenarioCase(
            case_id=m07, event_id="E07", variant="main", split="confirmation",
            source_kind="mcs_native",
            scenario_title="Night-session FX futures give-up settlement check",
            tape_id="E07", commands=t07.commands, checkpoints=t07.checkpoints,
            render_style="structured_4step", focus_request="GU707", focus_leg="TR707:B",
            expectation=e07_exp, query_time="09:50", assertion_time="09:51",
            pair_diff_summary="E07 pure MCS native night FX trade + REJECTED take-up; remove drops Take-Up receipt & REJECTED keyword.",
        ),
        ScenarioCase(
            case_id=v07, event_id="E07", variant="remove", split="confirmation",
            source_kind="mcs_native",
            scenario_title="Night-session FX futures give-up settlement check",
            tape_id="E07", commands=t07.commands, checkpoints=t07.checkpoints,
            render_style="structured_4step", focus_request="GU707", focus_leg="TR707:B",
            expectation=e07_exp, query_time="09:50", assertion_time="09:51",
            removal=RemovalSpec(
                mode="take_receipt",
                description="Remove Take-Up instruction and GIVE_RECEIPT plus any REJECTED mention",
                forbidden_substrings=("GIVE_RECEIPT", "REJECTED", "Take-Up"),
            ),
            pair_diff_summary="E07 remove: omits Take-Up decision/receipt completely so receiver refusal cannot be established.",
        ),
    ])

    # ---- E08 (remove): 3-way split IO option middle-leg Give-Up -> series mismatch; REMOVE Novation origin ----
    t08 = CommandTape(business_weekdays("2026-10-15", "2026-10-19"))
    for acc in ("OPT_A", "OPT_B", "OPT_S"):
        t08.account(acc)
    t08.series("IO-C20500-NOV", "IO", "2026-11-26", multiplier="50", option="CALL", strike="20500")
    t08.series("IO-P20500-NOV", "IO", "2026-11-26", multiplier="50", option="PUT", strike="20500")
    t08.clock("08:12:00")
    t08.trade("TR808", "IO-C20500-NOV", buyer="OPT_A", seller="OPT_S", lots=12, price="145")
    t08.split("TR808:B", [3, 4, 5])
    t08.clock("08:32:00")
    t08.give("GU808", "TR808:B:2", "OPT_B")
    t08.clock("09:28:00")
    t08.take("GU808", accept=True)
    m08, v08 = _pair_input_ids(8)
    e08_exp = ExpectationSpec("series", "IO-C20500-NOV", "series", "source_leg", "source leg TR808:B:2 rev 1")
    e08_inj = InjectionSpec("result_field_override", "Result series CALL->PUT (IO-P20500-NOV)", {"series": "IO-P20500-NOV"})
    cases.extend([
        ScenarioCase(
            case_id=m08, event_id="E08", variant="main", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Index option split-leg give-up series check",
            tape_id="E08", commands=t08.commands, checkpoints=t08.checkpoints,
            render_style="kv_transcript", focus_request="GU808", focus_leg="TR808:B:2",
            neighbor_legs=("TR808:B:1", "TR808:B:3"),
            expectation=e08_exp, injection=e08_inj, query_time="10:08", assertion_time="10:09",
            pair_diff_summary="E08 3-way split IO CALL->PUT mismatch; remove drops Novation & split origin proving expected series.",
        ),
        ScenarioCase(
            case_id=v08, event_id="E08", variant="remove", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Index option split-leg give-up series check",
            tape_id="E08", commands=t08.commands, checkpoints=t08.checkpoints,
            render_style="kv_transcript", focus_request="GU808", focus_leg="TR808:B:2",
            neighbor_legs=("TR808:B:1", "TR808:B:3"),
            expectation=e08_exp, injection=e08_inj, query_time="10:08", assertion_time="10:09",
            removal=RemovalSpec(
                mode="novation_origin",
                description="Remove Novation trade table and split origin proving TR808:B:2 originally held IO-C20500-NOV",
                forbidden_substrings=("Novation", "Split parent", "12 lots"),
            ),
            pair_diff_summary="E08 remove: strips Novation & split breakdown so original series cannot be verified from source leg.",
        ),
    ])

    # ---- E09 (target): Pre-open Bullion Futures (AU) Give-Up -> result mismatch (6->8) vs wrong expectation (5 vs 6) ----
    t09 = CommandTape(business_weekdays("2026-10-19", "2026-10-23"))
    for acc in ("AU_A", "AU_B", "AU_S"):
        t09.account(acc)
    t09.series("AU-NOV26", "AU", "2026-11-27", multiplier="1000", tick="0.01")
    t09.clock("08:45:00")
    t09.trade("TR909", "AU-NOV26", buyer="AU_A", seller="AU_S", lots=6, price="84.50", preopen=True)
    t09.clock("09:16:00")
    t09.register("TR909", decision="APPROVE", margin_ok=True)
    t09.clock("09:28:00")
    t09.give("GU909", "TR909:B", "AU_B")
    t09.clock("09:50:00")
    t09.take("GU909", accept=True)
    m09, v09 = _pair_input_ids(9)
    cases.extend([
        ScenarioCase(
            case_id=m09, event_id="E09", variant="main", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Bullion futures pre-open give-up quantity verification",
            tape_id="E09", commands=t09.commands, checkpoints=t09.checkpoints,
            render_style="structured_4step", focus_request="GU909", focus_leg="TR909:B",
            expectation=ExpectationSpec("lots", "6", "lots", "source_leg", "source leg TR909:B rev 1"),
            injection=InjectionSpec("result_field_override", "Result lots 6->8 (+2 lots)", {"lots": 8}),
            query_time="10:12", assertion_time="10:13",
            pair_diff_summary="E09 main injects result lots 6->8; variant restores real MCS lots=6 and flips expectation origin to wrong test param 5.",
        ),
        ScenarioCase(
            case_id=v09, event_id="E09", variant="target", split="confirmation",
            source_kind="mcs_native",
            scenario_title="Bullion futures pre-open give-up quantity verification",
            tape_id="E09", commands=t09.commands, checkpoints=t09.checkpoints,
            render_style="structured_4step", focus_request="GU909", focus_leg="TR909:B",
            expectation=ExpectationSpec("lots", "5", "lots", "test_config_table", "test case input parameter"),
            query_time="10:12", assertion_time="10:13",
            pair_diff_summary="E09 target: real MCS result=6 matches source leg=6, while test parameter expects 5 (expectation mismatch).",
        ),
    ])

    # ---- E10 (target): Omnibus sell-leg IF Give-Up -> price delta +15 vs -20 ----
    t10 = CommandTape(business_weekdays("2026-10-20", "2026-10-23"))
    t10.account("PROP_A", purpose="OMNIBUS")
    t10.account("PROP_B", purpose="HOUSE")
    t10.account("PROP_S", purpose="HOUSE")
    t10.series("HSIF-DEC26", "IF", "2026-12-30", multiplier="50")
    t10.clock("08:11:00")
    t10.trade("TR1010", "HSIF-DEC26", buyer="PROP_S", seller="PROP_A", lots=8, price="20150")
    t10.clock("08:31:00")
    t10.give("GU1010", "TR1010:S", "PROP_B")
    t10.clock("09:19:00")
    t10.take("GU1010", accept=True)
    m10, v10 = _pair_input_ids(10)
    e10_exp = ExpectationSpec("price", "20150", "points", "source_leg", "source leg TR1010:S rev 1")
    cases.extend([
        ScenarioCase(
            case_id=m10, event_id="E10", variant="main", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Omnibus sell-leg give-up execution price audit",
            tape_id="E10", commands=t10.commands, checkpoints=t10.checkpoints,
            render_style="structured_4step", focus_request="GU1010", focus_leg="TR1010:S",
            expectation=e10_exp,
            injection=InjectionSpec("result_field_override", "Result price 20150->20165 (+15 points)", {"price": "20165"}),
            query_time="10:14", assertion_time="10:15",
            pair_diff_summary="E10 main price 20150->20165 (+15); target flips price to 20130 (-20) with causally updated assertion.",
        ),
        ScenarioCase(
            case_id=v10, event_id="E10", variant="target", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Omnibus sell-leg give-up execution price audit",
            tape_id="E10", commands=t10.commands, checkpoints=t10.checkpoints,
            render_style="structured_4step", focus_request="GU1010", focus_leg="TR1010:S",
            expectation=e10_exp,
            injection=InjectionSpec("result_field_override", "Result price 20150->20130 (-20 points)", {"price": "20130"}),
            query_time="10:14", assertion_time="10:15",
            pair_diff_summary="E10 target: changes only result price to 20130 (-20 points) and corresponding assertion.",
        ),
    ])

    # ---- E11 (target): Split SF buy-leg Give-Up -> wrong receiver account vs wrong side ----
    t11 = CommandTape(business_weekdays("2026-10-21", "2026-10-23"))
    for acc in ("ACCT_P", "ACCT_Q", "ACCT_R", "ACCT_S"):
        t11.account(acc)
    t11.series("SF-BANK-NOV", "SF", "2026-11-27", multiplier="400", tick="0.01", underlying="BANK")
    t11.clock("08:16:00")
    t11.trade("TR1111", "SF-BANK-NOV", buyer="ACCT_P", seller="ACCT_S", lots=10, price="62.50")
    t11.split("TR1111:B", [6, 4])
    t11.clock("08:36:00")
    t11.give("GU1111", "TR1111:B:1", "ACCT_Q")
    t11.clock("09:24:00")
    t11.take("GU1111", accept=True)
    m11, v11 = _pair_input_ids(11)
    cases.extend([
        ScenarioCase(
            case_id=m11, event_id="E11", variant="main", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Stock futures split-leg give-up field check",
            tape_id="E11", commands=t11.commands, checkpoints=t11.checkpoints,
            render_style="bilingual_prose_split", focus_request="GU1111", focus_leg="TR1111:B:1",
            neighbor_legs=("TR1111:B:2",),
            expectation=ExpectationSpec("account", "ACCT_Q", "account", "take_up_receipt", "Take-Up receipt GU1111"),
            injection=InjectionSpec("result_field_override", "Result account ACCT_Q->ACCT_R", {"account": "ACCT_R"}),
            query_time="10:20", assertion_time="10:21",
            pair_diff_summary="E11 main fails on receiver account (ACCT_R vs ACCT_Q); target fixes account and flips side (SELL vs BUY).",
        ),
        ScenarioCase(
            case_id=v11, event_id="E11", variant="target", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Stock futures split-leg give-up field check",
            tape_id="E11", commands=t11.commands, checkpoints=t11.checkpoints,
            render_style="bilingual_prose_split", focus_request="GU1111", focus_leg="TR1111:B:1",
            neighbor_legs=("TR1111:B:2",),
            expectation=ExpectationSpec("side", "BUY", "side", "source_leg", "source leg TR1111:B:1 rev 1"),
            injection=InjectionSpec("result_field_override", "Result side BUY->SELL", {"side": "SELL"}),
            query_time="10:20", assertion_time="10:21",
            pair_diff_summary="E11 target: receiver account matches ACCT_Q; failing field changes to side SELL vs expected BUY.",
        ),
    ])

    # ---- E12 (target): Daily Account + Sink Give-Up -> clean closing EXPIRED vs terminal conflict ----
    t12 = CommandTape(business_weekdays("2026-10-22", "2026-10-26"))
    t12.account("SINK_1", participant="P_DA", purpose="SINK")
    t12.account("DA_1", participant="P_DA", purpose="DAILY", sink="SINK_1")
    t12.account("RECV_2", participant="P_RECV", purpose="HOUSE")
    t12.account("MK_1", participant="P_MK", purpose="HOUSE")
    t12.series("HSI-NOV26", "IF", "2026-11-27", multiplier="50")
    t12.clock("09:10:00")
    t12.trade("TR1212", "HSI-NOV26", buyer="DA_1", seller="MK_1", lots=5, price="19900")
    t12.clock("11:05:00")
    t12.give("GU1212", "TR1212:B", "RECV_2")
    t12.quote("HSI-NOV26", "19920")
    t12.clock("20:31:00")
    t12.close()
    m12, v12 = _pair_input_ids(12)
    e12_exp = ExpectationSpec("status", "ACCEPTED", "status", "clearing_rule", "end-of-day transfer check")
    cases.extend([
        ScenarioCase(
            case_id=m12, event_id="E12", variant="main", split="confirmation",
            source_kind="mcs_native",
            scenario_title="Daily-account give-up end-of-day status check",
            tape_id="E12", commands=t12.commands, checkpoints=t12.checkpoints,
            render_style="structured_4step", focus_request="GU1212", focus_leg="TR1212:B",
            expectation=e12_exp, query_time="20:31", assertion_time="20:32",
            pair_diff_summary="E12 main pure MCS native closing EXPIRED + DA->SINK sweep; target adds contradictory ACCEPTED receipt.",
        ),
        ScenarioCase(
            case_id=v12, event_id="E12", variant="target", split="confirmation",
            source_kind="handcrafted_control",
            scenario_title="Daily-account give-up end-of-day status check",
            tape_id="E12", commands=t12.commands, checkpoints=t12.checkpoints,
            render_style="structured_4step", focus_request="GU1212", focus_leg="TR1212:B",
            expectation=e12_exp, query_time="20:31", assertion_time="20:32",
            injection=InjectionSpec(
                kind="terminal_state_conflict",
                reason="Handcrafted conflicting ACCEPTED receipt alongside real MCS closing EXPIRED status",
                conflict_receipt={"request": "GU1212", "receiver": "RECV_2", "status": "ACCEPTED", "time": "20:31"},
            ),
            pair_diff_summary="E12 target: introduces mutually exclusive terminal conflict (ACCEPTED vs EXPIRED) on GU1212.",
        ),
    ])

    # ---- E13 (neighbor): Split 2-request IF Give-Up -> change ONLY non-target GU13B ACCEPTED->REJECTED + shuffle ----
    def _build_e13_tape(accept_neighbor: bool) -> CommandTape:
        t = CommandTape(business_weekdays("2026-10-26", "2026-10-30"))
        for acc in ("N1_A", "N1_B", "N1_C", "N1_S"):
            t.account(acc)
        t.series("IF-DEC26", "IF", "2026-12-30", multiplier="50")
        t.clock("08:04:00")
        t.trade("TR1313", "IF-DEC26", buyer="N1_A", seller="N1_S", lots=14, price="20400")
        t.split("TR1313:B", [6, 8])
        t.clock("08:20:00")
        t.give("GU13A", "TR1313:B:1", "N1_B")
        t.give("GU13B", "TR1313:B:2", "N1_C")
        t.clock("09:15:00")
        t.take("GU13A", accept=True)
        t.take("GU13B", accept=accept_neighbor)
        return t

    t13_main = _build_e13_tape(True)
    t13_nb = _build_e13_tape(False)
    m13, v13 = _pair_input_ids(13)
    e13_exp = ExpectationSpec("lots", "6", "lots", "source_leg", "source leg TR1313:B:1 rev 1")
    cases.extend([
        ScenarioCase(
            case_id=m13, event_id="E13", variant="main", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Dual-request split give-up settlement check",
            tape_id="E13_main", commands=t13_main.commands, checkpoints=t13_main.checkpoints,
            render_style="structured_4step", focus_request="GU13A", focus_leg="TR1313:B:1",
            neighbor_requests=("GU13B",), neighbor_legs=("TR1313:B:2",),
            expectation=e13_exp,
            injection=InjectionSpec("result_field_override", "GU13A lots 6->7 (+1 lot); GU13B accepted cleanly", {"lots": 7}),
            query_time="10:10", assertion_time="10:11",
            pair_diff_summary="E13 main has GU13B ACCEPTED; neighbor flips ONLY GU13B to REJECTED and shuffles row order.",
        ),
        ScenarioCase(
            case_id=v13, event_id="E13", variant="neighbor", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Dual-request split give-up settlement check",
            tape_id="E13_neighbor", commands=t13_nb.commands, checkpoints=t13_nb.checkpoints,
            render_style="structured_4step", focus_request="GU13A", focus_leg="TR1313:B:1",
            neighbor_requests=("GU13B",), neighbor_legs=("TR1313:B:2",),
            expectation=e13_exp,
            injection=InjectionSpec(
                "result_field_override",
                "GU13A lots 6->7 unchanged; ONLY neighbor GU13B REJECTED and result rows reordered",
                {"lots": 7},
                shuffle_rows=True,
            ),
            query_time="10:10", assertion_time="10:11",
            pair_diff_summary="E13 neighbor: GU13B changes to REJECTED and rows shuffle; GU13A facts (6->7) strictly unchanged.",
        ),
    ])

    # ---- E14 (neighbor): Two trades on same SF series -> neighbor trade also transfers to SAME receiver N2_B ----
    def _build_e14_tape(transfer_neighbor: bool) -> CommandTape:
        t = CommandTape(business_weekdays("2026-10-27", "2026-10-30"))
        for acc in ("N2_A", "N2_B", "N2_D", "N2_S"):
            t.account(acc)
        t.series("SF-UTIL-DEC", "SF", "2026-12-30", multiplier="400", tick="0.01", underlying="UTIL")
        t.clock("08:05:00")
        t.trade("TR14A", "SF-UTIL-DEC", buyer="N2_A", seller="N2_S", lots=5, price="48.20")
        t.trade("TR14B", "SF-UTIL-DEC", buyer="N2_D", seller="N2_S", lots=9, price="48.80")
        t.clock("08:25:00")
        t.give("GU14A", "TR14A:B", "N2_B")
        if transfer_neighbor:
            t.give("GU14B", "TR14B:B", "N2_B")
        t.clock("09:18:00")
        t.take("GU14A", accept=True)
        if transfer_neighbor:
            t.take("GU14B", accept=True)
        return t

    t14_main = _build_e14_tape(False)
    t14_nb = _build_e14_tape(True)
    m14, v14 = _pair_input_ids(14)
    e14_exp = ExpectationSpec("price", "48.20", "HKD", "source_leg", "source leg TR14A:B rev 1")
    e14_inj = InjectionSpec("result_field_override", "GU14A price 48.20->48.50 (+0.30 HKD)", {"price": "48.50"})
    cases.extend([
        ScenarioCase(
            case_id=m14, event_id="E14", variant="main", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Multi-trade stock futures give-up price check",
            tape_id="E14_main", commands=t14_main.commands, checkpoints=t14_main.checkpoints,
            render_style="kv_transcript", focus_request="GU14A", focus_leg="TR14A:B",
            neighbor_legs=("TR14B:B",),
            expectation=e14_exp, injection=e14_inj, query_time="10:15", assertion_time="10:16",
            pair_diff_summary="E14 main leaves TR14B on N2_D; neighbor adds GU14B transferring TR14B to same receiver N2_B.",
        ),
        ScenarioCase(
            case_id=v14, event_id="E14", variant="neighbor", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Multi-trade stock futures give-up price check",
            tape_id="E14_neighbor", commands=t14_nb.commands, checkpoints=t14_nb.checkpoints,
            render_style="kv_transcript", focus_request="GU14A", focus_leg="TR14A:B",
            neighbor_requests=("GU14B",), neighbor_legs=("TR14B:B",),
            expectation=e14_exp, injection=e14_inj, query_time="10:15", assertion_time="10:16",
            pair_diff_summary="E14 neighbor: adds adjacent GU14B (TR14B:B) to same receiver N2_B; GU14A price +0.30 uncontaminated.",
        ),
    ])

    # ---- E15 (neighbor): IO Put Give-Up -> post-take rectify produces unlinked downstream rev 3 ----
    def _build_e15_tape(add_rectify: bool) -> CommandTape:
        t = CommandTape(business_weekdays("2026-10-28", "2026-11-02"))
        t.account("N3_A", participant="P_A")
        t.account("N3_B1", participant="P_B")
        t.account("N3_B2", participant="P_B")
        t.account("N3_S", participant="P_S")
        t.series("IO-P19500-DEC", "IO", "2026-12-30", multiplier="50", option="PUT", strike="19500")
        t.clock("08:09:00")
        t.trade("TR1515", "IO-P19500-DEC", buyer="N3_A", seller="N3_S", lots=7, price="210")
        t.clock("08:29:00")
        t.give("GU15", "TR1515:B", "N3_B1")
        t.clock("09:20:00")
        t.take("GU15", accept=True)
        if add_rectify:
            t.clock("11:20:00")
            t.rectify("TR1515:B", "N3_B2")
        return t

    t15_main = _build_e15_tape(False)
    t15_nb = _build_e15_tape(True)
    m15, v15 = _pair_input_ids(15)
    cases.extend([
        ScenarioCase(
            case_id=m15, event_id="E15", variant="main", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Index option give-up revision and quantity check",
            tape_id="E15_main", commands=t15_main.commands, checkpoints=t15_main.checkpoints,
            render_style="structured_4step", focus_request="GU15", focus_leg="TR1515:B",
            expectation=ExpectationSpec("lots", "7", "lots", "source_leg", "source leg TR1515:B rev 1"),
            injection=InjectionSpec("result_field_override", "Linked rev 2 result injects lots 7->9 (+2 lots)", {"lots": 9}),
            query_time="11:30", assertion_time="11:31",
            pair_diff_summary="E15 main returns linked rev 2 (9 vs 7 lots); neighbor adds real MCS rectify rev 3 and returns only unlinked rev 3.",
        ),
        ScenarioCase(
            case_id=v15, event_id="E15", variant="neighbor", split="confirmation",
            source_kind="synthetic_injection",
            scenario_title="Index option give-up revision and quantity check",
            tape_id="E15_neighbor", commands=t15_nb.commands, checkpoints=t15_nb.checkpoints,
            render_style="structured_4step", focus_request="GU15", focus_leg="TR1515:B",
            expectation=ExpectationSpec("lots", "7", "lots", "source_leg", "source leg TR1515:B rev 1"),
            injection=InjectionSpec(
                "unlinked_downstream_revision",
                "Real MCS rectify produced rev 3 (N3_B2); query returns only unlinked rev 3 (9 lots) without rev 2",
                field_overrides={"lots": 9},
                hide_rev2_show_rev3=True,
            ),
            query_time="11:30", assertion_time="11:31",
            pair_diff_summary="E15 neighbor: downstream rev 3 (N3_B2, 9 lots) returned without rev 2 link; forces degradation to local observation.",
        ),
    ])

    # ---- E16 (neighbor): Multi-scope CCD readiness -> change ONLY unrelated scope FX-DEC ----
    def _build_e16_tape(suspend_and_cancel_fx: bool) -> CommandTape:
        t = CommandTape(business_weekdays("2026-10-29", "2026-11-03"))
        for acc in ("CC_A", "CC_B"):
            t.account(acc)
        t.series("IF-NOV", "IF", "2026-11-27", multiplier="50")
        t.series("FO-NOV", "FO", "2026-11-20", option="CALL", strike="20000", target="IF-NOV", multiplier="50")
        t.series("FX-NOV", "FX", "2026-11-16", multiplier="100000", tick="0.0001")
        t.trade("TR16A", "FO-NOV", buyer="CC_A", seller="CC_B", lots=3, price="55")
        t.trade("TR16B", "IF-NOV", buyer="CC_B", seller="CC_A", lots=3, price="20000")
        t.trade("TR16C", "FX-NOV", buyer="CC_A", seller="CC_B", lots=2, price="7.2100")
        t.quote("FO-NOV", "58")
        t.quote("IF-NOV", "20020")
        t.quote("FX-NOV", "7.2120")
        t.clock("20:31:00")
        t.close()
        t.open_next_day("2026-10-30")
        t.clock("16:20:00")
        t.check("IF-NOV", dependencies=["FO-NOV"], gate="16:30:00")
        t.check("FO-NOV", action="start")
        if suspend_and_cancel_fx:
            t.pause("FX-NOV")
            t.check("FX-NOV")
            t.check("FX-NOV", action="cancel")
        else:
            t.check("FX-NOV")
        t.clock("16:35:00")
        t.check("FO-NOV", valid=False)
        t.check("IF-NOV")
        return t

    t16_main = _build_e16_tape(False)
    t16_nb = _build_e16_tape(True)
    m16, v16 = _pair_input_ids(16)
    e16_exp = ExpectationSpec("status", "COMPLETED", "status", "clearing_rule", "CCD readiness gate C9")
    cases.extend([
        ScenarioCase(
            case_id=m16, event_id="E16", variant="main", split="confirmation",
            source_kind="mcs_native",
            scenario_title="Clearing cycle dependency check for IF-NOV",
            tape_id="E16_main", commands=t16_main.commands, checkpoints=t16_main.checkpoints,
            render_style="ccd_batch", focus_request="IF-NOV", focus_leg="",
            ccd_cycle="C9", ccd_focus_scope="IF-NOV", ccd_aux_scopes=("FO-NOV", "FX-NOV"),
            ccd_merged_scopes=True, expectation=e16_exp, query_time="16:35", assertion_time="16:35",
            pair_diff_summary="E16 main pure MCS CCD with FX-NOV COMPLETED; neighbor flips ONLY FX-NOV to SUSPENDED then CANCELLED.",
        ),
        ScenarioCase(
            case_id=v16, event_id="E16", variant="neighbor", split="confirmation",
            source_kind="mcs_native",
            scenario_title="Clearing cycle dependency check for IF-NOV",
            tape_id="E16_neighbor", commands=t16_nb.commands, checkpoints=t16_nb.checkpoints,
            render_style="ccd_batch", focus_request="IF-NOV", focus_leg="",
            ccd_cycle="C9", ccd_focus_scope="IF-NOV", ccd_aux_scopes=("FO-NOV", "FX-NOV"),
            ccd_merged_scopes=True, expectation=e16_exp, query_time="16:35", assertion_time="16:35",
            pair_diff_summary="E16 neighbor: unrelated FX-NOV becomes SUSPENDED/CANCELLED; IF-NOV blocker FO-NOV:CHECKING_FAILED unchanged.",
        ),
    ])

    return cases


def historical_m32_trade_and_cycle_markers() -> dict[str, set[str]]:
    """Historical M3.2 J03/J19 identifiers prohibited from unseen confirmation events."""
    return {
        "trades": {"M6"},
        "requests": {"G1", "G2", "G7", "G8"},
        "cycles": {"C2"},
        "dates": {"2026-09-11", "2026-11-19", "2026-11-20"},
    }
