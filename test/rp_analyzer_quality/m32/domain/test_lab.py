"""Public semantic controls. Fake review applies to these unit tests only."""

from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import runpy
import tomllib

import pytest

from rp_analyzer_agent.domains.clearing import lab


PROFILE = lab.LabProfile("synthetic", lab.PACK_DIGEST, enabled=True)
TRADE = lab.LabScope("synthetic", "original", "one", "IF", "trade_give_up", authorized=True)
CCD = replace(TRADE, operation="ccd", business_date="2028-02-29")
TARGET = lab.Check(CCD, "day-end", "9", "IF", 4)
UPSTREAM = replace(TARGET, target="FO", number=2)
IDS = ("GU-01", "GU-02", "GU-03", "GU-04", "CCD-01", "CCD-02", "CCD-03", "CCD-04")


@pytest.fixture(autouse=True)
def simulated_decisions(monkeypatch):
    decisions = {key: ("unit-test-only", "LAB_REVIEWED") for key in IDS}
    monkeypatch.setattr(lab, "LAB_REVIEWS", {lab.PACK_DIGEST: decisions})
    return decisions


def fact(subject, role, value, phase="", unit=""):
    return dict(subject=subject, role=role, value=value, phase=phase, unit=unit,
                evidence=[dict(ref="log", start=0, end=16)])


def test_chinese_sheet_matches_manifest_and_names_real_checks():
    content = lab.MANIFEST.read_bytes()
    assert sha256(content).hexdigest() == lab.PACK_DIGEST
    data = tomllib.loads(content.decode())
    assert tuple(row["id"] for row in data["rules"]) == IDS
    for row in data["rules"]:
        assert callable(getattr(lab, row["validator"]))
        assert callable(globals()[row["test"]])
        assert row["sources"]
    docs = Path(__file__).resolve().parents[4] / "docs" / "domains"
    assert runpy.run_path(str(docs / "render.py"))["render"](content) == (
        docs / "MCS_LAB.zh-CN.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(("scope", "event", "ids"), [
    (TRADE, "GIVE_REQUEST", ("GU-01",)),
    (TRADE, "GIVE_RECEIPT", ("GU-02", "GU-03")),
    (TRADE, "GIVE_EXPIRED", ("GU-03",)),
    (TRADE, "REQUEST_STATUS", ("GU-01", "GU-02", "GU-03")),
    (TRADE, "POSITION", ("GU-04",)),
    (CCD, "CCD_STATUS", ("CCD-01", "CCD-04")),
    (CCD, "CCD_BLOCKERS", ("CCD-01", "CCD-02", "CCD-03", "CCD-04")),
    (CCD, "GIVE_REQUEST", ()), (TRADE, "CCD_STATUS", ()),
    (TRADE, "accepted", ()), (TRADE, "移仓", ()),
])
def test_select_only_applicable_clauses(scope, event, ids):
    selection = lab.select_rules(PROFILE, scope, event)
    assert tuple(rule.id for rule in selection.rules) == ids
    assert all(rule.sources and rule.meaning and rule.evidence for rule in selection.rules)


@pytest.mark.parametrize("changes", [
    {"project": "another"}, {"authorized": False}, {"authorized": 1},
    {"attempt": ""}, {"run": " "}, {"revision": "next"}, {"environment": "prod"},
    {"product": "FO"}, {"operation": "position_transfer"}, {"business_date": "2027-02-29"},
])
def test_other_binding_cannot_select_trade_rules(changes):
    assert not lab.select_rules(PROFILE, replace(TRADE, **changes), "GIVE_REQUEST").rules


def test_recovery_rechecks_pin_and_access_before_loading(monkeypatch, tmp_path):
    assert lab.select_rules(PROFILE, TRADE, "GIVE_REQUEST").rules
    monkeypatch.setattr(lab, "MANIFEST", tmp_path / "missing")
    for profile in (replace(PROFILE, version="0.1.0"), replace(PROFILE, digest="previous")):
        assert lab.select_rules(profile, TRADE, "GIVE_REQUEST").reason == "PACK_MISMATCH"
    assert lab.select_rules(PROFILE, replace(TRADE, authorized=False), "GIVE_REQUEST").reason == "ACCESS_DENIED"
    assert lab.select_rules(replace(PROFILE, enabled=False), TRADE, "GIVE_REQUEST").reason == "DISABLED"
    assert lab.select_rules(PROFILE, TRADE, "GIVE_REQUEST").reason == "PACK_INVALID"
    lab.MANIFEST.write_bytes(b"edited")
    assert lab.select_rules(PROFILE, TRADE, "GIVE_REQUEST").reason == "PACK_MISMATCH"


@pytest.mark.parametrize("decision", ["DRAFT", "WITHDRAWN", "DISPUTED", "unknown"])
def test_withdrawn_or_unreviewed_prerequisite_blocks_dependent_event(simulated_decisions, decision):
    simulated_decisions["GU-03"] = ("unit-test-only", decision)
    assert not lab.select_rules(PROFILE, TRADE, "GIVE_RECEIPT").rules
    assert lab.select_rules(PROFILE, TRADE, "GIVE_REQUEST").rules


def test_empty_review_and_author_self_review_cannot_admit_rules(simulated_decisions):
    simulated_decisions.clear()
    assert not lab.select_rules(PROFILE, TRADE, "GIVE_REQUEST").rules
    simulated_decisions["GU-01"] = ("domainauthor32", "LAB_REVIEWED")
    assert not lab.select_rules(PROFILE, TRADE, "GIVE_REQUEST").rules


def test_duplicate_ids_and_missing_sources_do_not_select_first_match():
    manifest = tomllib.loads(lab.MANIFEST.read_text())
    first = manifest["rules"][0]
    manifest["rules"].append(first)
    assert lab._select_reviewed(manifest, TRADE, "GIVE_REQUEST").reason == "DUPLICATE_RULE"
    manifest["rules"].pop()
    first["sources"] = []
    assert lab._select_reviewed(manifest, TRADE, "GIVE_REQUEST").reason == "SOURCE_MISSING"


def test_submission_alone_cannot_decide_status():
    submit = lab.select_rules(PROFILE, TRADE, "GIVE_REQUEST")
    assert lab.supports_fact(submit, fact("K7", "request", "accepted for processing"))
    assert lab.supports_fact(submit, fact("K7", "observed", "PENDING"))
    assert not lab.supports_fact(submit, fact("K7", "request", "accepted"))
    assert not lab.supports_fact(submit, fact("K7", "confirmed", "ACCEPTED"))
    assert not lab.supports_fact(submit, fact("K7", "observed", "PENDING") | {"evidence": []})
    receipt = lab.select_rules(PROFILE, TRADE, "GIVE_RECEIPT")
    assert not lab.supports_fact(receipt, fact("K7", "request", "take"))
    assert lab.supports_fact(receipt, fact("K7", "confirmed", "REJECTED"))
    assert not lab.supports_fact(receipt, fact("K7", "confirmed", "EXPIRED"))
    snapshot = lab.select_rules(PROFILE, TRADE, "REQUEST_STATUS")
    assert not lab.supports_fact(snapshot, fact("K7", "confirmed", "ACCEPTED"))
    assert lab.supports_fact(snapshot, fact("K7", "observed", "ACCEPTED"))


def test_short_receipt_needs_one_matching_request():
    request = lab.GiveRequest(TRADE, "K7", "L1", "IF-Z", "A", "B")
    receipt = lab.GiveRequest(TRADE, "K7")
    assert lab.match_receipt(receipt, [request, request]) == request
    assert lab.match_receipt(receipt, []) is None
    assert lab.match_receipt(receipt, [request, replace(request, leg="L2")]) is None
    for field in ("leg", "series", "sender", "receiver", "request"):
        assert lab.match_receipt(replace(receipt, **{field: "other"}), [request]) is None
    for field in ("project", "attempt", "run", "business_date"):
        other = replace(TRADE, **{field: "2028-03-01"})
        assert lab.match_receipt(replace(receipt, scope=other), [request]) is None


def test_expiry_keeps_earlier_mismatch_and_conflicting_receipts():
    observations = [fact("K7", "expected", "ACCEPTED", "09:00"),
                    fact("K7", "actual", "PENDING", "09:00"),
                    fact("K8", "confirmed", "ACCEPTED", "10:00")]
    assert lab.terminal_outcome("K7", observations) == lab.TerminalOutcome(None, False)
    observations.append(fact("K7", "observed", "EXPIRED", "20:31"))
    assert lab.terminal_outcome("K7", observations) == lab.TerminalOutcome("EXPIRED", False)
    observations[2]["subject"] = "K7"
    assert lab.terminal_outcome("K7", observations) == lab.TerminalOutcome(None, True)
    assert [(row["phase"], row["value"]) for row in observations] == [
        ("09:00", "ACCEPTED"), ("09:00", "PENDING"), ("10:00", "ACCEPTED"), ("20:31", "EXPIRED")]


def test_available_lots_do_not_prove_a_holding():
    expected = lab.Holding(TRADE, "A", "IF-Z", "long", "lots", "gross", "close", 6, "expected", "plan")
    actual = replace(expected, role="readback", reference="close", lots=7)
    assert lab.position_difference(expected, [actual]) == 1
    assert lab.position_difference(expected, [replace(actual, lots=0)]) == -6
    assert lab.position_difference(expected, [actual, replace(actual, lots=6)]) is None
    for change in (dict(account="B"), dict(series="IF-U"), dict(direction="short"), dict(unit="shares"),
                   dict(basis="reserved"), dict(basis="available", lots=6), dict(basis="positions"),
                   dict(role="plan"), dict(observed_at="open"), dict(reference="plan")):
        assert lab.position_difference(expected, [replace(actual, **change)]) is None


def test_waiting_and_failed_rows_need_an_explicit_link():
    states = [lab.TaskStatus(TARGET, "WAITING", "target"),
              lab.TaskStatus(UPSTREAM, "CHECKING_FAILED", "upstream")]
    outcome = lab.explain_check(TARGET, states, [])
    assert outcome == lab.CheckOutcome("WAITING", "MISSING")
    read = lab.BlockerRead(TARGET, "complete", ("FO:CHECKING_FAILED",), "list")
    assert lab.explain_check(TARGET, states, [read]).waiting_on == {"FO:CHECKING_FAILED"}
    processing = replace(read, items=("FO:PROCESSING",))
    assert lab.explain_check(TARGET, states[:1], [processing]).waiting_on == {"FO:PROCESSING"}
    for change in (dict(cycle="previous"), dict(revision="8"), dict(target="FO"),
                   dict(number=3), dict(scope=replace(CCD, business_date="2028-02-28"))):
        other = replace(read, check=replace(TARGET, **change))
        assert not lab.explain_check(TARGET, states, [other]).waiting_on
    assert not lab.select_rules(PROFILE, replace(CCD, business_date=""), "CCD_STATUS").rules


def test_only_same_round_blockers_count_and_coverage_survives():
    states = [lab.TaskStatus(TARGET, "WAITING", "target")]
    read = lab.BlockerRead(TARGET, "complete", ("TIME", "FO:SCHEDULED"), "list")
    assert lab.explain_check(TARGET, states, [read]).waiting_on == {"TIME", "FO:SCHEDULED"}
    assert lab.explain_check(TARGET, states, [replace(read, coverage="partial")]).coverage == "PARTIAL"
    assert lab.explain_check(TARGET, states, [replace(read, coverage="denied")]) == lab.CheckOutcome("WAITING", "DENIED")
    empty = replace(read, items=())
    assert lab.explain_check(TARGET, states, [empty]).coverage == "EMPTY_WHILE_WAITING"
    assert lab.explain_check(TARGET, [], [empty]).coverage == "EMPTY"
    assert lab.explain_check(TARGET, states, [read, empty]).coverage == "LIST_CONFLICT"
    assert lab.explain_check(TARGET, states, [replace(read, check=replace(TARGET, number=3))]).coverage == "MISSING"


def test_old_completion_does_not_clear_a_new_revision():
    fo = lab.TaskStatus(UPSTREAM, "COMPLETED", "fo")
    assert lab.dependency_revision(TARGET, fo) == "SAME_REVISION"
    for rev, result in (("8", "OTHER_REVISION"), ("", "REVISION_UNPROVEN")):
        assert lab.dependency_revision(TARGET, replace(fo, check=replace(UPSTREAM, revision=rev))) == result
    assert lab.dependency_revision(TARGET, replace(fo, reference="")) == "UNBOUND"
    read = lab.BlockerRead(TARGET, "complete", ("FO:COMPLETED",), "list")
    assert lab.explain_check(TARGET, [], [read]).listed == {"FO:COMPLETED"}


def test_blockers_never_override_explicit_target_status():
    details = [lab.BlockerRead(TARGET, "complete", ("TIME",), "list")]
    assert lab.explain_check(TARGET, [], details).status is None
    for state in ("SUSPENDED", "CANCELLED", "SCHEDULED", "CHECKING_FAILED", "FAILED"):
        rows = [lab.TaskStatus(TARGET, state, "task")]
        outcome = lab.explain_check(TARGET, rows, details)
        assert outcome.status == state and outcome.listed == {"TIME"} and not outcome.waiting_on
        rows.append(lab.TaskStatus(TARGET, "WAITING", "other"))
        assert lab.explain_check(TARGET, rows, details) == lab.CheckOutcome(None, "STATUS_CONFLICT")
    selected = lab.select_rules(PROFILE, CCD, "CCD_BLOCKERS")
    assert lab.supports_fact(selected, fact("IF", "blocked_by", "TIME", "4"))
    assert not lab.supports_fact(selected, fact("IF", "blocked_by", "FO:FAILED"))
    assert not lab.supports_fact(selected, fact("FO", "blocked_by", "FO:FAILED", "4"))
    assert not lab.supports_fact(selected, fact("IF", "observed", "WAITING", "4"))
