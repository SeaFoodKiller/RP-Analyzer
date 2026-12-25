"""Targeted T2 Implementation A unit & counterexample tests (T2-01, T2-02, T2-03).

Covers:
- T2-01: Trusted-field projection on VerifiedEventRecord (accepted_facts,
  rejected_fields, trusted_field_facts), sibling-field retention, rejected-field
  isolation across multiple bad values, and audit decision lineage fields.
- T2-02: Independent relationship proof (anti-concatenation for result_for_request
  and receipt_for_request), same-receiver/same-second/same-lots isolation,
  duplicate rows, revision mismatch, contradictory mappings, and R-S explicit
  result-mapping extraction + same-account cross-request separation.
- T2-03: Strict source-role separation (opening rollover rejected as readback,
  assertion/take-up rejected as readback/decision, explicit expectation origin
  grounding), D04 actual=PENDING preservation, and price unit hygiene (CNH/HKD/
  unstated vs points, 0 vs None, equal decimals with different precision).
"""

from __future__ import annotations

from rp_analyzer_agent.m32r.contracts import (
    ContextFragment,
    FieldObservation,
    InvestigationContext,
    ProposalBundle,
    ProposedEvent,
    ProposedLink,
    SpanRef,
)
from rp_analyzer_agent.m32r.simple import extract_structured
from rp_analyzer_agent.m32r.verify import (
    CURRENCY_FAMILIES,
    unit_family,
    units_compatible,
    verify_proposals,
)

HEADER = "trade | leg | rev | account | series | side | lots | price"


def _make_context(lines: list[str], *, scenario: str = "Give-Up verification") -> InvestigationContext:
    fragments: list[ContextFragment] = []
    for idx, text in enumerate(lines, start=1):
        kind = "assertion" if any(k in text.lower() for k in ("expected", "actual", "应为", "实测")) else "log"
        fragments.append(
            ContextFragment(
                ref=f"s{idx}",
                kind=kind,
                text=text,
                source_ref=f"item:2:page:1:log:{idx}",
                item_id=2,
                page=1,
                log_id=idx,
            )
        )
    return InvestigationContext(
        scenario=scenario,
        attempt_id="2",
        coverage="complete",
        fragments=fragments,
        pages_read=[1],
        complete_pages=True,
    )


def _full_span(lines: list[str], index_1based: int, role_hint: str = "") -> SpanRef:
    return SpanRef(ref=f"s{index_1based}", start=0, end=len(lines[index_1based - 1]), role_hint=role_hint)


# ===========================================================================
# T2-01: Trusted-field projection, rejection persistence & decision lineage
# ===========================================================================


def test_t2_01_rejected_lots_999_and_888_excluded_from_trusted_fields_while_siblings_survive():
    """Rejected lots (999 or 888) must stay out of trusted_field_facts, facts, and conflicts,
    while valid sibling fields on the exact same readback event survive."""
    lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        "09:12 对手方 B 书面确认同意承接申请 G1。",
        "10:10 清算产出明细如下（对应先前转出申请 G1 的继任记录）",
        HEADER,
        "T17   | L   | 2   | B       | SIM-IF | BUY  | 7    | 125",
        "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。",
    ]
    ctx = _make_context(lines)
    det = extract_structured(ctx)

    def build_model_readback(lots_val: str) -> ProposalBundle:
        return ProposalBundle(
            events=[
                ProposedEvent(
                    event_id="m_rb_1",
                    kind="readback",
                    event_time="10:10",
                    revision="2",
                    object_ids={"request_id": "G1", "trade": "T17", "leg": "L", "account": "B", "series": "SIM-IF"},
                    fields=[
                        FieldObservation(name="account", value="B", role="readback"),
                        FieldObservation(name="series", value="SIM-IF", role="readback"),
                        FieldObservation(name="side", value="BUY", role="readback"),
                        FieldObservation(name="lots", value=lots_val, unit="lots", role="readback"),
                        FieldObservation(name="price", value="125", role="readback"),
                    ],
                    evidence=[
                        _full_span(lines, 5, "context"),
                        _full_span(lines, 6, "header"),
                        _full_span(lines, 7, "row"),
                    ],
                )
            ],
            links=[
                ProposedLink(
                    link_id="m_lk_res",
                    from_event="m_rb_1",
                    to_event="G1",
                    relation="result_for_request",
                    evidence=[_full_span(lines, 5), _full_span(lines, 7)],
                )
            ],
        )

    # Positive control: valid lots=7 is accepted into trusted_field_facts
    ok = verify_proposals(ctx, deterministic_bundle=det, model_bundle=build_model_readback("7"))
    rec_ok = ok.events["m_rb_1"]
    trusted_ok = rec_ok.trusted_field_facts()
    assert trusted_ok["lots"][0].value == "7"
    assert rec_ok.rejected_fields == {}

    # Counterexamples: bad values 999 and 888 produce identical trusted projection
    trusted_snapshots: list[dict[str, list[str]]] = []
    for bad_val in ("999", "888"):
        res = verify_proposals(ctx, deterministic_bundle=det, model_bundle=build_model_readback(bad_val))
        rec = res.events["m_rb_1"]
        trusted = rec.trusted_field_facts()

        assert "lots" not in trusted
        assert rec.rejected_fields == {"lots": "COLUMN_MISMATCH"}
        assert trusted["account"][0].value == "B"
        assert trusted["series"][0].value == "SIM-IF"
        assert trusted["side"][0].value == "BUY"
        assert trusted["price"][0].value == "125"
        assert all(f.value != bad_val for f in res.facts)
        assert all(bad_val not in c.value for c in res.conflicts)
        assert all(f.details.get("field") and f.details.get("event_id") for f in rec.accepted_facts)

        lots_decisions = [
            d for d in res.decisions
            if d.get("stage") == "field" and d.get("origin") == "model" and d.get("field") == "lots"
        ]
        assert len(lots_decisions) == 1
        dec = lots_decisions[0]
        assert dec["candidate_id"] == "m_rb_1:lots"
        assert dec["event_id"] == "m_rb_1"
        assert dec["grade"] == "rejected"
        assert dec["reason"] == "COLUMN_MISMATCH"
        assert dec["value"] == bad_val

        trusted_snapshots.append({k: [vf.value for vf in v] for k, v in sorted(trusted.items())})

    assert trusted_snapshots[0] == trusted_snapshots[1]


def test_t2_01_prose_ungrounded_wrong_value_and_duplicate_linking_never_create_false_conflict():
    """Ungrounded bad model lots (888) on non-table readback is rejected without conflicting
    with deterministic lots=7, while duplicate sibling fields link accepted facts cleanly."""
    lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF。",
        HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points",
    ]
    ctx = _make_context(lines)
    det = extract_structured(ctx)

    model = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_rb_dup_and_bad",
                kind="readback",
                event_time="10:10",
                revision="2",
                object_ids={"request_id": "G1", "trade": "T17", "leg": "L", "account": "B"},
                fields=[
                    FieldObservation(name="account", value="B", role="readback"),
                    FieldObservation(name="lots", value="888", unit="lots", role="readback"),
                ],
                evidence=[_full_span(lines, 5)],
            )
        ]
    )
    res = verify_proposals(ctx, deterministic_bundle=det, model_bundle=model)
    assert res.conflicts == []
    assert all("888" not in f.value for f in res.facts)
    bad_field_dec = [
        d for d in res.decisions
        if d.get("stage") == "field" and d.get("candidate_id") == "m_rb_dup_and_bad:lots"
    ]
    assert len(bad_field_dec) == 1
    assert bad_field_dec[0]["grade"] == "rejected"
    assert bad_field_dec[0]["reason"] == "UNGROUNDED_VALUE"

    # When duplicate event is kept separately (e.g. different event_time), duplicate field links accepted fact
    model_sep = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_rb_separate",
                kind="readback",
                revision="2",
                object_ids={"request_id": "G1", "trade": "T17", "leg": "L", "account": "B"},
                fields=[
                    FieldObservation(name="account", value="B", role="readback"),
                    FieldObservation(name="lots", value="888", unit="lots", role="readback"),
                ],
                evidence=[_full_span(lines, 5)],
            )
        ]
    )
    res_sep = verify_proposals(ctx, deterministic_bundle=det, model_bundle=model_sep)
    rec_sep = res_sep.events["m_rb_separate"]
    assert rec_sep.rejected_fields == {"lots": "UNGROUNDED_VALUE"}
    assert "lots" not in rec_sep.trusted_field_facts()
    assert rec_sep.trusted_field_facts()["account"][0].value == "B"


def test_t2_01_decision_lineage_and_conflict_exclusion_from_accepted_facts():
    """Every decision carries T2-07 lineage keys; grounded conflict never enters accepted_facts."""
    lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF。",
        HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points",
        "10:10 备用回报副本显示 T17/L 第 2 版数量为 8 手。",
    ]
    ctx = _make_context(lines)
    det = extract_structured(ctx)
    model = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_conflict",
                kind="readback",
                event_time="10:10",
                revision="2",
                object_ids={"trade": "T17", "leg": "L"},
                fields=[FieldObservation(name="lots", value="8", unit="手", role="readback")],
                evidence=[_full_span(lines, 5)],
            )
        ]
    )
    res = verify_proposals(ctx, deterministic_bundle=det, model_bundle=model)
    assert any(c.reason == "VALUE_CONFLICT" and "7" in c.value and "8" in c.value for c in res.conflicts)
    assert "lots" not in res.events["m_conflict"].trusted_field_facts()

    for dec in res.decisions:
        for req_key in ("candidate_id", "event_id", "origin", "grade", "reason", "value"):
            assert req_key in dec, f"Missing {req_key} in decision: {dec}"
        if dec.get("stage") == "field":
            assert "field" in dec
            assert ":" in dec["candidate_id"]


# ===========================================================================
# T2-02: Independent relationship proof & cross-request isolation
# ===========================================================================


def test_t2_02_unmapped_result_cannot_bind_via_concatenated_request_span_when_two_requests_share_receiver_time_lots():
    """Two requests G1/G2 share receiver B, timestamp 09:12, and 6 lots.
    Concatenating G1's request span with an unmapped result row MUST NOT prove result_for_request."""
    lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF。",
        HEADER + "\nT17 | T17:B | 1 | A | SIM-IF | BUY | 6 | 125\nT18 | T18:B | 1 | C | SIM-IF | BUY | 6 | 125",
        '09:12 Give-Up request {"request":"G1","trade":"T17","leg":"T17:B","rev":1,"from":"A","to":"B","lots":6}',
        '09:12 Give-Up request {"request":"G2","trade":"T18","leg":"T18:B","rev":1,"from":"C","to":"B","lots":6}',
        "10:10 Clearing query returned 1 row: account B | series SIM-IF | BUY | 6 lots | 125 points.",
    ]
    ctx = _make_context(lines)
    det = extract_structured(ctx)

    # Attack 1: Model link concatenates request fragment s3 (contains G1) + unmapped row s5
    concat_link_bundle = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_rb_unmapped",
                kind="readback",
                event_time="10:10",
                object_ids={"account": "B", "series": "SIM-IF"},
                fields=[
                    FieldObservation(name="account", value="B", role="readback"),
                    FieldObservation(name="lots", value="6", unit="lots", role="readback"),
                ],
                evidence=[_full_span(lines, 5)],
            )
        ],
        links=[
            ProposedLink(
                link_id="m_lk_concat",
                from_event="m_rb_unmapped",
                to_event="G1",
                relation="result_for_request",
                evidence=[_full_span(lines, 3), _full_span(lines, 5)],
            )
        ],
    )
    res_concat = verify_proposals(ctx, deterministic_bundle=det, model_bundle=concat_link_bundle)
    lk_concat = next(lk for lk in res_concat.links if lk.link_id == "m_lk_concat")
    assert lk_concat.status in ("local_only", "rejected")
    assert lk_concat.reason == "MISSING_MAPPING"
    assert lk_concat.missing_keys
    assert len(lk_concat.alternatives) == 2
    # Local reading (6 lots) is preserved as local_only
    assert any(f.kind == "readback" and f.value == "6" and f.status == "local_only" for f in res_concat.facts)

    # Attack 2: Model embeds request fragment s3 into readback event evidence to smuggle request_id="G1"
    smuggle_event_bundle = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_rb_smuggle",
                kind="readback",
                event_time="10:10",
                object_ids={"request_id": "G1", "account": "B"},
                fields=[FieldObservation(name="lots", value="6", unit="lots", role="readback")],
                evidence=[_full_span(lines, 3, "context"), _full_span(lines, 5, "row")],
            )
        ],
        links=[
            ProposedLink(
                link_id="m_lk_smuggle",
                from_event="m_rb_smuggle",
                to_event="G1",
                relation="result_for_request",
                evidence=[_full_span(lines, 3), _full_span(lines, 5)],
            )
        ],
    )
    res_smuggle = verify_proposals(ctx, deterministic_bundle=det, model_bundle=smuggle_event_bundle)
    assert not any(lk.relation == "result_for_request" and lk.status == "accepted" for lk in res_smuggle.links)


def test_t2_02_receipt_without_request_id_cannot_bind_by_concatenated_spans_when_two_requests_share_receiver():
    """Decision receipt omitting request_id cannot bind to G1 even if link cites G1's request span."""
    lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF。",
        '09:12 Give-Up request {"request":"G1","trade":"T17","leg":"T17:B","rev":1,"from":"A","to":"B","lots":6}',
        '09:12 Give-Up request {"request":"G2","trade":"T18","leg":"T18:B","rev":1,"from":"C","to":"B","lots":6}',
        '09:12 Decision receipt {"receiver":"B","status":"ACCEPTED"}',
    ]
    ctx = _make_context(lines)
    det = extract_structured(ctx)
    model = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_dec_unmapped",
                kind="decision",
                event_time="09:12",
                object_ids={"receiver": "B"},
                fields=[FieldObservation(name="status", value="ACCEPTED", role="observed")],
                evidence=[_full_span(lines, 4)],
            )
        ],
        links=[
            ProposedLink(
                link_id="m_lk_rcp_concat",
                from_event="m_dec_unmapped",
                to_event="G1",
                relation="receipt_for_request",
                evidence=[_full_span(lines, 2), _full_span(lines, 4)],
            )
        ],
    )
    res = verify_proposals(ctx, deterministic_bundle=det, model_bundle=model)
    lk = next(x for x in res.links if x.link_id == "m_lk_rcp_concat")
    assert lk.status == "local_only"
    assert lk.reason == "MISSING_MAPPING"
    assert "request_id" in lk.missing_keys
    assert len(lk.alternatives) == 2

    # Positive control: receipt explicitly names G1 -> accepted
    lines_ok = list(lines)
    lines_ok[3] = '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}'
    ctx_ok = _make_context(lines_ok)
    res_ok = verify_proposals(ctx_ok, deterministic_bundle=extract_structured(ctx_ok))
    assert any(x.relation == "receipt_for_request" and x.status == "accepted" for x in res_ok.links)


def test_t2_02_duplicate_identical_rows_different_revisions_and_contradictory_mapping():
    """Verify duplicate identical rows -> AMBIGUOUS_TARGET, same request different revisions ->
    AMBIGUOUS_TARGET, and contradictory request/source mapping -> rejected."""
    base = [
        "业务日 2026-09-11，IF 合约 SIM-IF。",
        HEADER + "\nT17 | T17:B | 1 | A | SIM-IF | BUY | 6 | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"T17:B","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED"}',
    ]

    # (a) Duplicate physical rows with IDENTICAL field values (both 6 lots)
    dup_identical = [
        *base,
        (
            "10:10 Query G1 result (scope: SIM-IF clearing legs), returned 2 row(s):\n"
            "request G1 | source T17:B rev 1 -> result T17:B rev 2 | account B | series SIM-IF | BUY | 6 lots | 125 points\n"
            "request G1 | source T17:B rev 1 -> result T17:B rev 2 | account B | series SIM-IF | BUY | 6 lots | 125 points"
        ),
    ]
    ctx_dup = _make_context(dup_identical)
    res_dup = verify_proposals(ctx_dup, deterministic_bundle=extract_structured(ctx_dup))
    res_links_dup = [lk for lk in res_dup.links if lk.relation == "result_for_request"]
    assert res_links_dup
    assert all(lk.status == "local_only" and lk.reason == "AMBIGUOUS_TARGET" for lk in res_links_dup)
    assert any(len(lk.alternatives) == 2 and "unique_result_row" in lk.missing_keys for lk in res_links_dup)

    # (b) Same request G1 returning two different revisions (rev 2 and rev 3) without pinned receipt rev
    diff_revs = [
        *base,
        (
            "10:10 Query G1 result (scope: SIM-IF clearing legs), returned 2 row(s):\n"
            "request G1 | source T17:B rev 1 -> result T17:B rev 2 | account B | series SIM-IF | BUY | 6 lots | 125 points\n"
            "request G1 | source T17:B rev 1 -> result T17:B rev 3 | account B | series SIM-IF | BUY | 7 lots | 125 points"
        ),
    ]
    ctx_revs = _make_context(diff_revs)
    res_revs = verify_proposals(ctx_revs, deterministic_bundle=extract_structured(ctx_revs))
    assert not any(lk.relation == "result_for_request" and lk.status == "accepted" for lk in res_revs.links)
    assert any(lk.relation == "result_for_request" and lk.reason == "AMBIGUOUS_TARGET" for lk in res_revs.links)

    # (c) Contradictory mapping: claims request=G1 (trade T17:B) while source=T99:B!
    contradictory = [
        *base,
        (
            "10:10 Query G1 result (scope: SIM-IF clearing legs), returned 1 row(s):\n"
            "request G1 | source T99:B rev 1 -> result T17:B rev 2 | account B | series SIM-IF | BUY | 7 lots | 125 points"
        ),
    ]
    ctx_bad = _make_context(contradictory)
    res_bad = verify_proposals(ctx_bad, deterministic_bundle=extract_structured(ctx_bad))
    assert not any(lk.relation == "result_for_request" and lk.status == "accepted" for lk in res_bad.links)
    assert any(
        lk.relation == "result_for_request" and lk.status in ("rejected", "conflict")
        for lk in res_bad.links
    )


def test_t2_02_rs_explicit_mapping_and_same_account_cross_request_isolation_under_swap_and_g2_mutation():
    """R-S parses `request <REQ> | source <LEG> rev 1 -> result <LEG> rev 2` (inline and table),
    keeps two same-account requests cleanly isolated without false conflicts, and is invariant
    to row-order swaps and G2-only edits."""
    def run_pair(*, swap_rows: bool = False, g2_price: str = "130", g2_lots: str = "6") -> tuple:
        row_g1 = "request GU101 | source TR101:B rev 1 -> result TR101:B rev 2 | give_status ACCEPTED | account B | series SIM-IF | BUY | 7 lots | 125 points"
        row_g2 = f"request GU102 | source TR102:B rev 1 -> result TR102:B rev 2 | status ACCEPTED | account B | series SIM-IF | BUY | {g2_lots} lots | {g2_price} points"
        rows = [row_g2, row_g1] if swap_rows else [row_g1, row_g2]
        lines = [
            "Business date 2026-09-11 (HKT), HKCC IF series SIM-IF, contract expiry 2026-10-29.",
            (
                "08:01 Returned clearing trades:\n"
                + HEADER
                + "\nTR101 | TR101:B | 1 | A | SIM-IF | BUY | 6 | 125"
                + "\nTR102 | TR102:B | 1 | C | SIM-IF | BUY | 6 | 130"
            ),
            '08:05 Give-Up request {"request":"GU101","trade":"TR101","leg":"TR101:B","rev":1,"from":"A","to":"B"}',
            '08:05 Give-Up request {"request":"GU102","trade":"TR102","leg":"TR102:B","rev":1,"from":"C","to":"B"}',
            '09:12 GIVE_RECEIPT {"request":"GU101","receiver":"B","status":"ACCEPTED"}',
            '09:12 GIVE_RECEIPT {"request":"GU102","receiver":"B","status":"ACCEPTED"}',
            "10:10 Query GU101 result (scope: SIM-IF clearing legs), returned 2 row(s):\n" + "\n".join(rows),
        ]
        ctx = _make_context(lines)
        det = extract_structured(ctx)
        res = verify_proposals(ctx, deterministic_bundle=det)
        g1_rb_facts = sorted(
            (f.details.get("field"), f.value, f.status)
            for f in res.facts
            if f.kind == "readback" and f.details.get("request_id") == "GU101"
        )
        g2_rb_facts = sorted(
            (f.details.get("field"), f.value, f.status)
            for f in res.facts
            if f.kind == "readback" and f.details.get("request_id") == "GU102"
        )
        return res, g1_rb_facts, g2_rb_facts

    res_a, g1_a, g2_a = run_pair(swap_rows=False, g2_price="130", g2_lots="6")
    res_b, g1_b, _ = run_pair(swap_rows=True, g2_price="130", g2_lots="6")
    res_c, g1_c, g2_c = run_pair(swap_rows=True, g2_price="999", g2_lots="42")

    assert res_a.conflicts == []
    assert res_b.conflicts == []
    assert res_c.conflicts == []
    assert ("lots", "7", "accepted") in g1_a
    assert ("price", "125", "accepted") in g1_a
    assert ("lots", "6", "accepted") in g2_a
    assert ("price", "130", "accepted") in g2_a
    assert ("lots", "42", "accepted") in g2_c
    assert ("price", "999", "accepted") in g2_c
    assert g1_a == g1_b == g1_c

    # Both requests have accepted result_for_request and result_revision_of links
    accepted_res_links = [lk for lk in res_a.links if lk.relation == "result_for_request" and lk.status == "accepted"]
    accepted_rev_links = [lk for lk in res_a.links if lk.relation == "result_revision_of" and lk.status == "accepted"]
    assert len(accepted_res_links) == 2
    assert len(accepted_rev_links) == 2

    # Mapping header line followed by a pipe table also yields verified readback + result_for_request
    table_lines = [
        "Business date 2026-09-11 (HKT), HKCC IF series SIM-IF.",
        HEADER + "\nT17 | T17:B | 1 | A | SIM-IF | BUY | 6 | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"T17:B","rev":1,"from":"A","to":"B"}',
        "10:10 request G1 | source T17:B rev 1 -> result T17:B rev 2\n"
        + HEADER
        + "\nT17 | T17:B | 2 | B | SIM-IF | BUY | 7 | 125",
    ]
    ctx_tbl = _make_context(table_lines)
    res_tbl = verify_proposals(ctx_tbl, deterministic_bundle=extract_structured(ctx_tbl))
    assert any(lk.relation == "result_for_request" and lk.status == "accepted" for lk in res_tbl.links)
    assert any(f.kind == "readback" and f.details.get("field") == "lots" and f.value == "7" and f.status == "accepted" for f in res_tbl.facts)


# ===========================================================================
# T2-03: Source roles, rollover guard, expectation origin, D04 & unit hygiene
# ===========================================================================


def test_t2_03_opening_rollover_rejected_as_readback_but_allowed_as_observed_novation():
    """Opening rollover lines with revision 2 / ACTIVE / account B / lots 7 must never become
    readback in simple.py or verify.py, while remaining valid as observed novation records."""
    rollover_variants = [
        "08:00 Clearing rollover opened business date 2026-09-12 (HKT, book revision 2); leg T17:B status ACTIVE account B 7 lots.",
        "08:00 book revision 2 ACTIVE leg T17:B account B 7 lots",
        "08:00 换日开盘簿记：T17:B 第 2 版 ACTIVE 账户 B 7 手。",
    ]
    for rollover_line in rollover_variants:
        lines = [
            "Business date 2026-09-11 (HKT), HKCC IF series SIM-IF.",
            HEADER + "\nT17 | T17:B | 1 | A | SIM-IF | BUY | 6 | 125",
            rollover_line,
            '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"T17:B","rev":1,"from":"A","to":"B"}',
            "10:11 Assertion failed for G1: lots expected 6 lots, actual 7 lots.",
        ]
        ctx = _make_context(lines)
        det = extract_structured(ctx)
        assert not any(ev.kind == "readback" for ev in det.events), f"simple.py extracted rollover as readback: {rollover_line}"

        # Model proposing rollover line as kind="readback" MUST be rejected with OPENING_RECORD_NOT_READBACK
        bad_model = ProposalBundle(
            events=[
                ProposedEvent(
                    event_id="m_fake_rb",
                    kind="readback",
                    event_time="08:00",
                    revision="2",
                    object_ids={"trade": "T17", "leg": "T17:B", "account": "B"},
                    fields=[FieldObservation(name="lots", value="7", unit="lots", role="readback")],
                    evidence=[_full_span(lines, 3)],
                )
            ]
        )
        res_bad = verify_proposals(ctx, deterministic_bundle=det, model_bundle=bad_model)
        assert "m_fake_rb" not in res_bad.events
        assert any(
            d["candidate_id"] == "m_fake_rb"
            and d["grade"] == "rejected"
            and d["reason"] == "OPENING_RECORD_NOT_READBACK"
            for d in res_bad.decisions
        )

        # Contrast: proposing same rollover line as kind="novation" with role="observed" IS allowed
        ok_model = ProposalBundle(
            events=[
                ProposedEvent(
                    event_id="m_open_obs",
                    kind="novation",
                    event_time="08:00",
                    revision="2",
                    object_ids={"trade": "T17", "leg": "T17:B", "account": "B"},
                    fields=[FieldObservation(name="lots", value="7", unit="lots", role="observed", source_role="opening_rollover")],
                    evidence=[_full_span(lines, 3)],
                )
            ]
        )
        res_ok = verify_proposals(ctx, deterministic_bundle=det, model_bundle=ok_model)
        assert "m_open_obs" in res_ok.events
        assert res_ok.events["m_open_obs"].trusted_field_facts()["lots"][0].value == "7"


def test_t2_03_assertion_and_takeup_instruction_rejected_as_readback_or_decision():
    """Assertion-only lines cannot pass as readback or decision; Take-Up instruction cannot pass as decision."""
    lines = [
        "Business date 2026-09-11 (HKT), HKCC IF series SIM-IF.",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"T17:B","rev":1,"from":"A","to":"B"}',
        "09:12 Take-Up instruction for G1: receiver B submitted ACCEPT.",
        "10:11 Verification failed on T17:B rev 2 (G1): field lots expected 6 lots, actual 7 lots.",
        "15:30 G1 check failed — expected PENDING, actual ACCEPTED.",
    ]
    ctx = _make_context(lines)
    bad = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_assert_as_rb",
                kind="readback",
                event_time="10:11",
                revision="2",
                object_ids={"request_id": "G1", "trade": "T17", "leg": "T17:B"},
                fields=[FieldObservation(name="lots", value="7", unit="lots", role="readback")],
                evidence=[_full_span(lines, 4)],
            ),
            ProposedEvent(
                event_id="m_takeup_as_dec",
                kind="decision",
                event_time="09:12",
                object_ids={"request_id": "G1", "receiver": "B"},
                fields=[FieldObservation(name="status", value="ACCEPTED", role="observed")],
                evidence=[_full_span(lines, 3)],
            ),
            ProposedEvent(
                event_id="m_assert_as_dec",
                kind="decision",
                event_time="15:30",
                object_ids={"request_id": "G1"},
                fields=[FieldObservation(name="status", value="ACCEPTED", role="observed")],
                evidence=[_full_span(lines, 5)],
            ),
        ]
    )
    res = verify_proposals(ctx, deterministic_bundle=extract_structured(ctx), model_bundle=bad)
    for cid in ("m_assert_as_rb", "m_takeup_as_dec", "m_assert_as_dec"):
        assert cid not in res.events
        assert any(d["candidate_id"] == cid and d["grade"] == "rejected" for d in res.decisions)


def test_t2_03_expectation_origin_requires_explicit_derivation_statement():
    """expected_origin must be rejected when inferred merely from novation table or equal numbers,
    and accepted only when the log explicitly states expectation origin."""
    lines_no_origin = [
        "业务日 2026-09-11，IF 合约 SIM-IF。",
        HEADER + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125",
        "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手。",
    ]
    ctx_no = _make_context(lines_no_origin)
    det_no = extract_structured(ctx_no)
    assert not any(f.role == "expected_origin" for ev in det_no.events for f in ev.fields)

    model_fake_origin = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_fake_origin_nov",
                kind="novation",
                revision="1",
                object_ids={"trade": "T17", "leg": "L"},
                fields=[FieldObservation(name="lots", value="6", unit="lots", role="expected_origin")],
                evidence=[_full_span(lines_no_origin, 2)],
            ),
            ProposedEvent(
                event_id="m_fake_origin_ast",
                kind="assertion",
                event_time="10:11",
                revision="2",
                object_ids={"trade": "T17", "leg": "L"},
                fields=[FieldObservation(name="lots", value="6", unit="手", role="expected_origin")],
                evidence=[_full_span(lines_no_origin, 3)],
            ),
        ]
    )
    res_no = verify_proposals(ctx_no, deterministic_bundle=det_no, model_bundle=model_fake_origin)
    assert not any(f.role == "expected_origin" for f in res_no.facts)
    assert any(
        d["candidate_id"] == "m_fake_origin_nov:lots" and d["grade"] == "rejected"
        for d in res_no.decisions
    )
    assert any(
        d["candidate_id"] == "m_fake_origin_ast:lots" and d["grade"] == "rejected"
        for d in res_no.decisions
    )

    # Positive control: explicit expectation derivation statement
    lines_with_origin = [
        "业务日 2026-09-11，IF 合约 SIM-IF。",
        "08:05 Selected T17:B rev 1 (A -> B, whole leg 6 lots). Expected lots from source leg T17:B rev 1: 6 lots.",
        "08:04 选中 T17/L 第 1 版，由 A 整腿转给 B。预期数量取自原腿 6 手。",
    ]
    ctx_yes = _make_context(lines_with_origin)
    res_yes = verify_proposals(ctx_yes, deterministic_bundle=extract_structured(ctx_yes))
    eo_facts = [f for f in res_yes.facts if f.role == "expected_origin" and f.status == "accepted"]
    assert len(eo_facts) == 2
    assert all(f.value == "6" for f in eo_facts)


def test_t2_03_d04_closing_expiry_and_assertion_actual_pending_both_preserved():
    """D04: 15:30 G1 assertion preserves BOTH expected=ACCEPTED and actual=PENDING across
    English/Chinese variants alongside close_返回 and close_结果 EXPIRED observations."""
    hdr = "业务日 2026-09-11 HKT | IF 成交转出 Trade Give-Up | 成交 M6"
    reg = "08:00 G1 leg M6:B:1 | A to B. Submit accepted for processing, PENDING."

    assertions = [
        "15:30 G1 check failed — expected ACCEPTED, actual PENDING.",
        "15:30 G1 expected ACCEPTED; actual PENDING.",
        "15:30 G1 预期 ACCEPTED、实际 PENDING。",
        "15:30 G1 核对失败：预期 ACCEPTED，实测 PENDING。",
    ]
    closings = [
        "20:31 收市后 G1 的期末查询返回 EXPIRED。",
        "20:31 收市后 G1 的期末查询结果 EXPIRED。",
    ]

    for ast_line in assertions:
        for close_line in closings:
            ctx = _make_context([hdr, reg, ast_line, close_line])
            det = extract_structured(ctx)
            res = verify_proposals(ctx, deterministic_bundle=det)
            ast_facts = [(f.role, f.value, f.event_time) for f in res.facts if f.kind == "assertion" and f.status == "accepted"]
            assert ("expected", "ACCEPTED", "15:30") in ast_facts, f"Missing expected=ACCEPTED for {ast_line}"
            assert ("actual", "PENDING", "15:30") in ast_facts, f"Missing actual=PENDING for {ast_line}"
            exp_facts = [f for f in res.facts if f.kind == "expiry" and f.value == "EXPIRED"]
            assert len(exp_facts) == 1 and exp_facts[0].role == "observed"


def test_t2_03_price_unit_hygiene_cnh_hkd_unstated_vs_points_zero_and_decimal_precision():
    """Table price cells without stated units stay unit=None (no fake points), avoiding false
    conflicts against ISO currencies (CNH/HKD/USD/EUR); points never match currencies;
    0 != None; 7.25 == 7.250."""
    assert CURRENCY_FAMILIES["cnh"] == "currency:CNH"
    assert unit_family("CNH") == "currency:CNH"
    for cur in ("USD", "HKD", "CNY", "CNH", "EUR", "GBP", "JPY"):
        assert not units_compatible("points", cur)
        assert not units_compatible(cur, "points")
    assert not units_compatible("CNY", "CNH")
    assert not units_compatible("HKD", "USD")
    assert units_compatible(None, "CNH")
    assert units_compatible(None, "HKD")
    assert units_compatible(None, "points")

    lines = [
        "Business date 2026-09-11 (HKT), FX series FX-CNH-NOV.",
        (
            "08:01 Returned clearing trades:\n"
            + HEADER
            + "\nTR707 | TR707:B | 1 | A | FX-CNH-NOV | BUY | 4 | 7.1850"
            + "\nTR708 | TR708:B | 1 | A | FX-CNH-NOV | BUY | 0 | -"
        ),
        "08:01 Novation trade TR707: buyer A, seller S, series FX-CNH-NOV, 4 lots at 7.185 CNH.",
        '08:05 Give-Up request {"request":"GU707","trade":"TR707","leg":"TR707:B","rev":1,"from":"A","to":"B"}',
        "10:10 Query GU707 result (scope: FX-CNH-NOV clearing legs), returned 1 row(s):\n"
        "request GU707 | source TR707:B rev 1 -> result TR707:B rev 2 | account B | series FX-CNH-NOV | BUY | 4 lots | 7.250 CNH",
    ]
    ctx = _make_context(lines)
    det = extract_structured(ctx)

    # Table cell without unit MUST NOT fabricate unit="points"
    tr707_tbl = next(ev for ev in det.events if ev.kind == "novation" and ev.object_ids.get("leg") == "TR707:B")
    tbl_price = next(f for f in tr707_tbl.fields if f.name == "price")
    assert tbl_price.unit is None

    # 0 is preserved on TR708 lots, while missing "-" on TR708 price is NOT emitted as "0"
    tr708_tbl = next(ev for ev in det.events if ev.kind == "novation" and ev.object_ids.get("leg") == "TR708:B")
    assert any(f.name == "lots" and f.value == "0" for f in tr708_tbl.fields)
    assert not any(f.name == "price" for f in tr708_tbl.fields)

    # Model proposing 7.185 CNH on same TR707:B rev 1 slot produces NO false conflict (7.1850 == 7.185, None compat CNH)
    # Model proposing 7.25 CNH on TR707:B rev 2 slot matches 7.250 CNH as duplicate (no false conflict)
    model = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_nov_cnh",
                kind="novation",
                event_time="08:01",
                revision="1",
                object_ids={"trade": "TR707", "leg": "TR707:B"},
                fields=[FieldObservation(name="price", value="7.185", unit="CNH", role="observed")],
                evidence=[_full_span(lines, 2), _full_span(lines, 3)],
            ),
            ProposedEvent(
                event_id="m_rb_cnh_prec",
                kind="readback",
                event_time="10:10",
                revision="2",
                object_ids={"request_id": "GU707", "trade": "TR707", "leg": "TR707:B"},
                fields=[FieldObservation(name="price", value="7.25", unit="CNH", role="readback")],
                evidence=[_full_span(lines, 5)],
            ),
            ProposedEvent(
                event_id="m_none_val",
                kind="readback",
                event_time="10:10",
                revision="2",
                object_ids={"request_id": "GU707", "trade": "TR707", "leg": "TR707:B"},
                fields=[FieldObservation(name="price", value=None, unit="CNH", role="readback")],
                evidence=[_full_span(lines, 5)],
            ),
        ]
    )
    res = verify_proposals(ctx, deterministic_bundle=det, model_bundle=model)
    assert res.conflicts == []
    assert any(f.kind == "readback" and f.details.get("field") == "price" and f.value == "7.25" and f.unit == "CNH" for f in res.facts)
    assert any(
        d["candidate_id"] == "m_none_val:price" and d["grade"] == "rejected"
        for d in res.decisions
    )


def test_t2_01_unlinked_readback_downgrades_accepted_facts_to_local_only_in_sync():
    """Phase-4 local_only downgrade updates both outcome.facts and rec.accepted_facts in lockstep."""
    lines = [
        "业务日 2026-09-11，IF 合约 SIM-IF。",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"T17:B","rev":1,"from":"A","to":"B"}',
        "10:10 Clearing query returned 1 row: account B | series SIM-IF | BUY | 7 lots | 125 points.",
    ]
    ctx = _make_context(lines)
    res = verify_proposals(ctx, deterministic_bundle=extract_structured(ctx))
    rb_recs = [rec for rec in res.events.values() if rec.event.kind == "readback"]
    assert len(rb_recs) == 1
    trusted = rb_recs[0].trusted_field_facts()
    assert trusted["lots"][0].value == "7"
    assert trusted["lots"][0].status == "local_only"
    assert all(f.status == "local_only" for f in rb_recs[0].accepted_facts)


def test_t2_02_receipt_pinned_rev2_accepts_rev2_and_rejects_unlinked_rev3():
    """When receipt pins result_rev=2, rev 2 binds cleanly while unlinked rev 3 is rejected as REVISION_MISMATCH."""
    lines = [
        "Business date 2026-09-11 (HKT), HKCC IF series SIM-IF.",
        HEADER + "\nT17 | T17:B | 1 | A | SIM-IF | BUY | 6 | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"T17:B","rev":1,"from":"A","to":"B"}',
        '09:12 GIVE_RECEIPT {"request":"G1","receiver":"B","status":"ACCEPTED","result_rev":2}',
        (
            "10:10 Query G1 result (scope: SIM-IF clearing legs), returned 2 row(s):\n"
            "request G1 | source T17:B rev 1 -> result T17:B rev 2 | account B | series SIM-IF | BUY | 7 lots | 125 points\n"
            "request G1 | source T17:B rev 1 -> result T17:B rev 3 | account B | series SIM-IF | BUY | 9 lots | 125 points"
        ),
    ]
    ctx = _make_context(lines)
    res = verify_proposals(ctx, deterministic_bundle=extract_structured(ctx))
    res_links = [lk for lk in res.links if lk.relation == "result_for_request"]
    by_rev = {res.events[lk.from_id].event.revision: (lk.status, lk.reason) for lk in res_links}
    assert by_rev["2"] == ("accepted", "VERIFIED")
    assert by_rev["3"] == ("rejected", "REVISION_MISMATCH")


def test_t2_02_contradictory_mapping_rejected_even_if_model_omits_source_ids():
    """Even if a model omits source_trade/source_leg from object_ids, contradictory source text
    on the result span (request G1 with source T99:B) is still rejected as CONTRADICTORY_MAPPING."""
    lines = [
        "Business date 2026-09-11 (HKT), HKCC IF series SIM-IF.",
        HEADER + "\nT17 | T17:B | 1 | A | SIM-IF | BUY | 6 | 125",
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"T17:B","rev":1,"from":"A","to":"B"}',
        "10:10 request G1 | source T99:B rev 1 -> result T17:B rev 2 | account B | series SIM-IF | BUY | 7 lots | 125 points",
    ]
    ctx = _make_context(lines)
    # Feed only request deterministically, and let model propose readback omitting source_trade/source_leg
    det = extract_structured(ctx)
    det_no_rb = ProposalBundle(
        events=[e for e in det.events if e.kind != "readback"],
        links=[lk for lk in det.links if lk.relation not in ("result_for_request", "result_revision_of")],
    )
    model = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_rb_hide_src",
                kind="readback",
                event_time="10:10",
                revision="2",
                object_ids={"request_id": "G1", "trade": "T17", "leg": "T17:B", "account": "B"},
                fields=[FieldObservation(name="lots", value="7", unit="lots", role="readback")],
                evidence=[_full_span(lines, 4)],
            )
        ],
        links=[
            ProposedLink(
                link_id="m_lk_hide_src",
                from_event="m_rb_hide_src",
                to_event="G1",
                relation="result_for_request",
                evidence=[_full_span(lines, 4)],
            )
        ],
    )
    res = verify_proposals(ctx, deterministic_bundle=det_no_rb, model_bundle=model)
    lk = next(x for x in res.links if x.link_id == "m_lk_hide_src")
    assert lk.status == "rejected"
    assert lk.reason == "CONTRADICTORY_MAPPING"


def test_t2_03_source_role_constants_and_literal_price_units_preserved():
    """Verify contracts.NON_READBACK_SOURCE_ROLES blocks opening_rollover and literal price units
    (points, USD, HKD, CNY, CNH, EUR) are preserved verbatim while unstated stays None."""
    from rp_analyzer_agent.m32r.contracts import NON_READBACK_SOURCE_ROLES

    assert "opening_rollover" in NON_READBACK_SOURCE_ROLES
    assert "assertion_actual" in NON_READBACK_SOURCE_ROLES
    assert "independent_readback" not in NON_READBACK_SOURCE_ROLES

    unit_rows = "\n".join(
        [
            "T1 | T1:B | 1 | A | SIM-IF | BUY | 1 | 100 points",
            "T2 | T2:B | 1 | A | SIM-US | BUY | 1 | 100 USD",
            "T3 | T3:B | 1 | A | SIM-HK | BUY | 1 | 54.2 HKD",
            "T4 | T4:B | 1 | A | SIM-CN | BUY | 1 | 7.20 CNY",
            "T5 | T5:B | 1 | A | SIM-FX | BUY | 1 | 7.185 CNH",
            "T6 | T6:B | 1 | A | SIM-EU | BUY | 1 | 95.5 EUR",
            "T7 | T7:B | 1 | A | SIM-XX | BUY | 1 | 88.25",
        ]
    )
    ctx = _make_context([HEADER + "\n" + unit_rows])
    det = extract_structured(ctx)
    by_trade = {
        ev.object_ids["trade"]: next(f.unit for f in ev.fields if f.name == "price")
        for ev in det.events
        if ev.kind == "novation" and "trade" in ev.object_ids
    }
    assert by_trade == {
        "T1": "points",
        "T2": "USD",
        "T3": "HKD",
        "T4": "CNY",
        "T5": "CNH",
        "T6": "EUR",
        "T7": None,
    }


def test_t2_02_result_revision_of_enforces_pinned_receipt_revision_without_affecting_matching_or_unrelated_legs():
    """B6 regression: result_revision_of must reject unlinked rev 3 as REVISION_MISMATCH when a
    Decision receipt pins rev 2 (both with and without request_id on the readback), while
    accepting matching rev 2 and leaving unrelated trade/leg requests unaffected."""
    base = [
        "业务日 2026-09-11，IF 合约 SIM-IF，合约到期日 2026-10-29。",
        (
            "08:02 返回 clearing trades\n"
            + HEADER
            + "\nT17   | L   | 1   | A       | SIM-IF | BUY  | 6    | 125"
            + "\nT18   | L   | 1   | C       | SIM-IF | BUY  | 4    | 125"
        ),
        '08:05 Give-Up request {"request":"G1","trade":"T17","leg":"L","rev":1,"from":"A","to":"B"}',
        '09:12 Decision receipt {"request":"G1","receiver":"B","status":"ACCEPTED","rev":2}',
    ]

    # 1a. Mismatched rev 3 WITH request_id G1 -> BOTH result_for_request and result_revision_of rejected
    lines_rev3 = [
        *base,
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 3。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points",
    ]
    ctx_rev3 = _make_context(lines_rev3)
    res_rev3 = verify_proposals(ctx_rev3, deterministic_bundle=extract_structured(ctx_rev3))
    res_links_3 = {lk.relation: (lk.status, lk.reason) for lk in res_rev3.links if lk.relation in ("result_for_request", "result_revision_of")}
    assert res_links_3["result_for_request"] == ("rejected", "REVISION_MISMATCH")
    assert res_links_3["result_revision_of"] == ("rejected", "REVISION_MISMATCH")
    assert all(
        f.status == "local_only" and f.reason == "REVISION_MISMATCH"
        for f in res_rev3.facts
        if f.kind == "readback"
    )

    # 1b. Mismatched rev 3 WITHOUT request_id on readback (only `来源 T17/L rev 1`) -> result_revision_of STILL rejected!
    lines_rev3_no_req = [
        *base,
        "10:10 查询结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 3。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points",
    ]
    ctx_rev3_no_req = _make_context(lines_rev3_no_req)
    res_rev3_no_req = verify_proposals(ctx_rev3_no_req, deterministic_bundle=extract_structured(ctx_rev3_no_req))
    rev_links_no_req = [lk for lk in res_rev3_no_req.links if lk.relation == "result_revision_of"]
    assert len(rev_links_no_req) == 1
    assert rev_links_no_req[0].status == "rejected"
    assert rev_links_no_req[0].reason == "REVISION_MISMATCH"

    # 2. Positive contrast: matching rev 2 restores accepted on BOTH result_for_request and result_revision_of
    lines_rev2 = [
        *base,
        "10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。\n"
        "        account B | series SIM-IF | BUY | 7 lots | 125 points",
    ]
    ctx_rev2 = _make_context(lines_rev2)
    res_rev2 = verify_proposals(ctx_rev2, deterministic_bundle=extract_structured(ctx_rev2))
    res_links_2 = {lk.relation: (lk.status, lk.reason) for lk in res_rev2.links if lk.relation in ("result_for_request", "result_revision_of")}
    assert res_links_2["result_for_request"] == ("accepted", "VERIFIED")
    assert res_links_2["result_revision_of"] == ("accepted", "VERIFIED")

    # 3. Unrelated request G2 on T18/L (no receipt rev pinned) returning rev 3 is NOT blocked by G1's rev 2 receipt!
    lines_unrelated = [
        *base,
        '08:06 Give-Up request {"request":"G2","trade":"T18","leg":"L","rev":1,"from":"C","to":"D"}',
        '09:15 Decision receipt {"request":"G2","receiver":"D","status":"ACCEPTED"}',
        "10:12 查询 G2 结果，返回 1 行，来源 T18/L rev 1，结果 T18/L rev 3。\n"
        "        account D | series SIM-IF | BUY | 4 lots | 125 points",
    ]
    ctx_unrel = _make_context(lines_unrelated)
    res_unrel = verify_proposals(ctx_unrel, deterministic_bundle=extract_structured(ctx_unrel))
    g2_links = {
        lk.relation: lk.status
        for lk in res_unrel.links
        if lk.relation in ("result_for_request", "result_revision_of")
        and res_unrel.events[lk.from_id].event.object_ids.get("request_id") == "G2"
    }
    assert g2_links == {"result_for_request": "accepted", "result_revision_of": "accepted"}


# ===========================================================================
# Phase 2 Eval Regressions: D1 (multi-clause assertions), D2 (Chinese origin),
# and D4 (expected-before-field Chinese assertion paraphrases)
# ===========================================================================


def _run_t2_pack_case(case_id: str):
    """Run one frozen synthetic T2 pack case end-to-end offline (0 live calls)."""
    from rp_analyzer_agent.m32r.provider import parse_extraction_envelope
    from rp_analyzer_agent.m32r.render import project_to_business
    from rp_analyzer_agent.m32r.workflow import run_investigation
    from rp_analyzer_quality.m32r.producer.t2_pack import (
        build_t2_case_specs,
        materialize_t2_case,
    )

    spec = next(s for s in build_t2_case_specs() if s.case_id == case_id)
    mc = materialize_t2_case(spec)
    proposals = None
    if spec.model_extract_envelope is not None:
        _out, _reason, proposals, _unres = parse_extraction_envelope(
            spec.model_extract_envelope,
            mc.context,
        )
    arm = "R-D" if proposals is not None else "R-S"
    result = run_investigation(
        mc.context,
        arm=arm,
        proposals=proposals,
        pack_digest=spec.pack_digest_ref,
    )
    projected = project_to_business(result, mc.context)
    return mc.context, proposals, result, projected


def test_d1_multi_clause_chinese_and_english_assertions_extract_and_verify_all_fields():
    """D1: Multi-clause Chinese/English assertion lines must extract and verify EVERY failing
    field (preserving clause spans and anti-swap/anti-cross-field guards) rather than dropping
    the second clause and returning silent COMPLETE."""
    zh_line = "10:11 核对 T17/L rev 2，数量应为 6 手，实测 7 手；价格应为 125 点，实测 130 点。"
    en_line = "10:11 Assertion failed for G1 (T17/L rev 2): lots expected 6 lots, actual 7 lots; price expected 125 points, actual 130 points."

    for line in (zh_line, en_line):
        ctx = _make_context([line])
        det = extract_structured(ctx)
        ast_evs = [e for e in det.events if e.kind == "assertion"]
        assert len(ast_evs) == 1
        extracted = {(f.name, f.role): f.value for f in ast_evs[0].fields}
        assert extracted == {
            ("lots", "expected"): "6",
            ("lots", "actual"): "7",
            ("price", "expected"): "125",
            ("price", "actual"): "130",
        }
        ver = verify_proposals(ctx, deterministic_bundle=det)
        ver_ast = next(r for r in ver.events.values() if r.event.kind == "assertion")
        accepted = {(f.details["field"], f.role): f.value for f in ver_ast.accepted_facts}
        assert accepted == {
            ("lots", "expected"): "6",
            ("lots", "actual"): "7",
            ("price", "expected"): "125",
            ("price", "actual"): "130",
        }
        assert ver_ast.rejected_fields == {}

    # Counterexample: model citing the full multi-clause line with swapped price (expected=130)
    # or stolen cross-field value (lots expected=125) must be REJECTED, while valid price survives.
    ctx_zh = _make_context([zh_line])
    full_sp = _full_span([zh_line], 1)
    bad_model = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_ast_bad",
                kind="assertion",
                event_time="10:11",
                revision="2",
                object_ids={"trade": "T17", "leg": "L"},
                fields=[
                    FieldObservation(name="lots", value="125", unit="手", role="expected", evidence=[full_sp]),
                    FieldObservation(name="price", value="130", unit="点", role="expected", evidence=[full_sp]),
                    FieldObservation(name="price", value="130", unit="点", role="actual", evidence=[full_sp]),
                ],
                evidence=[full_sp],
            )
        ],
        links=[],
    )
    ver_bad = verify_proposals(ctx_zh, deterministic_bundle=ProposalBundle(), model_bundle=bad_model)
    bad_decisions = [
        (d.get("field"), d.get("role"), d.get("grade"), d.get("reason"))
        for d in ver_bad.decisions
        if d.get("event_id") == "m_ast_bad" and d.get("stage") == "field"
    ]
    assert ("lots", "expected", "rejected", "UNGROUNDED_VALUE") in bad_decisions
    assert ("price", "expected", "rejected", "UNGROUNDED_VALUE") in bad_decisions
    assert ("price", "actual", "accepted", "VERIFIED") in bad_decisions

    # End-to-end T2 pack case `t2_01_two_fields_one_resolved`: lots resolved (+1), price surfaced as gap
    _ctx, _props, res, proj = _run_t2_pack_case("t2_01_two_fields_one_resolved")
    assert proj["outcome"] != "COMPLETE"
    assert any(g.kind == "unverified_readback_field" and "price" in g.detail for g in res.gaps)
    by_field = {d.field: d for d in res.discrepancies}
    assert set(by_field) == {"lots", "price"}
    assert by_field["lots"].difference == "+1"
    assert by_field["lots"].status == "mismatch"
    assert by_field["price"].status == "assertion_only"
    assert by_field["price"].expected_value == "125"
    assert by_field["price"].assertion_actual == "130"
    assert by_field["price"].readback_value is None


def test_d2_explicit_chinese_expectation_origin_accepted_while_ungrounded_remains_rejected():
    """D2: Explicit Chinese parameter-table and selected-leg expectation origins must pass
    verification, while ungrounded assertions, query source mappings, and numerical equality
    alone must remain rejected / origin=None."""
    # 1. Positive control: parameter-table origin in `t2_03_expectation_6_8_7_explicit_origin`
    ctx_exp, props_exp, res_exp, proj_exp = _run_t2_pack_case("t2_03_expectation_6_8_7_explicit_origin")
    assert not any(
        d.get("reason") == "UNGROUNDED_EXPECTATION_ORIGIN"
        for d in res_exp.decisions
    )
    lots_exp = next(d for d in res_exp.discrepancies if d.field == "lots")
    assert lots_exp.difference == "-1"
    assert lots_exp.expected_origin is not None
    exp_summaries = [item["summary"] for item in proj_exp["facts"]]
    assert all("预期来源未明" not in s for s in exp_summaries)
    assert any("日志明示预期来源" in s for s in exp_summaries)
    # Parameter-table setup line (s6) must NOT be misparsed as an assertion event by simple.py
    det_exp = extract_structured(ctx_exp)
    det_ast_refs = {sp.ref for ev in det_exp.events if ev.kind == "assertion" for sp in ev.evidence}
    assert "s6" not in det_ast_refs
    assert "s7" in det_ast_refs

    # 2. Positive controls: selected-leg Chinese origin (`预期数量取原腿...`) in valid_plus_one & if_in_scope
    for cid in ("t2_01_valid_plus_one", "t2_04_if_in_scope"):
        _ctx, _props, res_pos, proj_pos = _run_t2_pack_case(cid)
        assert not any(
            d.get("reason") == "UNGROUNDED_EXPECTATION_ORIGIN"
            for d in res_pos.decisions
        ), f"Over-rejected explicit origin in {cid}"
        lots_pos = next(d for d in res_pos.discrepancies if d.field == "lots")
        assert lots_pos.difference == "+1"
        assert lots_pos.expected_origin is not None
        assert "T17/L" in lots_pos.expected_origin
        assert all("预期来源未明" not in item["summary"] for item in proj_pos["facts"])

    # 3. Paired negative controls: unknown origin & numerical equality without origin text MUST keep origin=None
    for neg_cid, expected_diff in (
        ("t2_03_expectation_6_8_7_unknown_origin", "-1"),
        ("t2_03_expectation_6_6_7_no_origin_proof", "+1"),
    ):
        _ctx, _props, res_neg, proj_neg = _run_t2_pack_case(neg_cid)
        lots_neg = next(d for d in res_neg.discrepancies if d.field == "lots")
        assert lots_neg.difference == expected_diff
        assert lots_neg.expected_origin is None
        assert any("预期来源未明" in item["summary"] for item in proj_neg["facts"])

    # 4. Direct verifier negative counterexamples: none of these may pass as role='expected_origin'
    ungrounded_cases = [
        ("10:11 核对 T17/L rev 2，数量应为 8 手，实测 7 手。", "10:11", {"trade": "T17", "leg": "L"}, "8"),
        ("10:10 查询 G1 结果，返回 1 行，来源 T17/L rev 1，结果 T17/L rev 2。", "10:10", {"request_id": "G1"}, "1"),
        ("10:10 为 G1 设定预期数量 8 手。", "10:10", {"request_id": "G1"}, "8"),
        ("10:11 Assertion failed for G1: expected 8, actual 7.", "10:11", {"request_id": "G1"}, "8"),
    ]
    ungrounded_lines = [line for line, _, _, _ in ungrounded_cases]
    ctx_neg = _make_context(ungrounded_lines)
    for idx, (line, ev_time, obj_ids, val) in enumerate(ungrounded_cases, start=1):
        sp = _full_span(ungrounded_lines, idx)
        fake_origin = ProposalBundle(
            events=[
                ProposedEvent(
                    event_id=f"m_fake_origin_{idx}",
                    kind="assertion",
                    event_time=ev_time,
                    object_ids=obj_ids,
                    fields=[
                        FieldObservation(
                            name="lots",
                            value=val,
                            unit="lots",
                            role="expected_origin",
                            evidence=[sp],
                        )
                    ],
                    evidence=[sp],
                )
            ],
            links=[],
        )
        ver_neg = verify_proposals(ctx_neg, deterministic_bundle=ProposalBundle(), model_bundle=fake_origin)
        assert any(
            d.get("event_id") == f"m_fake_origin_{idx}"
            and d.get("stage") == "field"
            and d.get("grade") == "rejected"
            and d.get("reason") == "UNGROUNDED_EXPECTATION_ORIGIN"
            for d in ver_neg.decisions
        ), f"Ungrounded line not rejected for UNGROUNDED_EXPECTATION_ORIGIN: {line!r} -> {ver_neg.decisions}"


def test_d4_expected_before_field_chinese_paraphrase_extracted_without_matching_origin_setup():
    """D4: Expected-before-field Chinese assertion phrasings (`预期手数 6 手，实测 7 手` /
    `预期数量 ...，实测 ...` / `预期价格 ...，实测 ...`) must be extracted and verified cleanly,
    while expectation-origin setup lines without `实测` must NEVER be parsed as assertions."""
    paraphrase_lines = [
        "10:11 复核核对 T17/L 第 2 版，预期手数 6 手，实测 7 手。",
        "10:12 核对 T17/L rev 2，预期数量 6 手，实测 7 手；预期价格 125 点，实测 130 点。",
        "10:10 核对参数表为 G1 设定预期数量 8 手（来源：参数项 CASE_QTY_EXPECT=8）。",
    ]
    ctx = _make_context(paraphrase_lines)
    det = extract_structured(ctx)
    ast_evs = [e for e in det.events if e.kind == "assertion"]
    assert len(ast_evs) == 2

    # Line 1: expected-before-field `预期手数 6 手，实测 7 手`
    ast1_fields = {(f.name, f.role): f.value for f in ast_evs[0].fields}
    assert ast1_fields == {("lots", "expected"): "6", ("lots", "actual"): "7"}
    # Line 2: multi-clause expected-before-field `预期数量` + `预期价格`
    ast2_fields = {(f.name, f.role): f.value for f in ast_evs[1].fields}
    assert ast2_fields == {
        ("lots", "expected"): "6",
        ("lots", "actual"): "7",
        ("price", "expected"): "125",
        ("price", "actual"): "130",
    }
    # Line 3 (parameter-table setup without `实测`) must NOT appear as an assertion
    assert all(sp.ref != "s3" for ev in ast_evs for sp in ev.evidence)

    # Verify both assertion events pass verification and reject swapped role values
    ver = verify_proposals(ctx, deterministic_bundle=det)
    ver_asts = [r for r in ver.events.values() if r.event.kind == "assertion"]
    assert len(ver_asts) == 2
    assert all(r.rejected_fields == {} for r in ver_asts)

    swapped_model = ProposalBundle(
        events=[
            ProposedEvent(
                event_id="m_swap_zh",
                kind="assertion",
                event_time="10:11",
                revision="2",
                object_ids={"trade": "T17", "leg": "L"},
                fields=[
                    FieldObservation(name="lots", value="7", unit="手", role="expected", evidence=[_full_span(paraphrase_lines, 1)]),
                ],
                evidence=[_full_span(paraphrase_lines, 1)],
            )
        ],
        links=[],
    )
    ver_swap = verify_proposals(ctx, deterministic_bundle=ProposalBundle(), model_bundle=swapped_model)
    assert any(
        d.get("event_id") == "m_swap_zh" and d.get("grade") == "rejected" and d.get("reason") == "UNGROUNDED_VALUE"
        for d in ver_swap.decisions
    )

    # End-to-end T2 pack case `t2_05_reword_paraphrase_split_header`
    _ctx_r, _props_r, res_r, proj_r = _run_t2_pack_case("t2_05_reword_paraphrase_split_header")
    assert proj_r["outcome"] == "COMPLETE"
    lots_r = next(d for d in res_r.discrepancies if d.field == "lots")
    assert lots_r.expected_value == "6"
    assert lots_r.readback_value == "7"
    assert lots_r.assertion_actual == "7"
    assert lots_r.difference == "+1"
    assert lots_r.status == "mismatch"
    assert lots_r.expected_origin is not None
    assert "T17/L" in lots_r.expected_origin



