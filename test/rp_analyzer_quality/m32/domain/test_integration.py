"""Public contract tests through the same analysis and safe projection as the worker."""
from dataclasses import replace
from types import SimpleNamespace
import json

import pytest

from rp_analyzer_agent.domains.clearing import lab, rebuild
from rp_analyzer_agent.service.config import Project
from rp_analyzer_agent.service.lab_analysis import analysis, display
from rp_analyzer_agent.service.lab_fixture import propose
from rp_analyzer_agent.understanding.contract import Fragment, Visible

TRANSFER = "2026-09-11 IF trade give-up"
REQUEST = "08:00 G6 leg M5:B:1 | A to C. Submit accepted for processing, PENDING."
CHECK = "09:00 G6 check failed — expected ACCEPTED, actual PENDING."
ACK = "09:12 GIVE_RECEIPT for G6 — receiver C returned ACCEPTED."
CLOSE = "20:31 GIVE_EXPIRED — G6."
CYCLE = "2026-09-14 CCD C9 revision 4 | Target IF"
WAITING = "17:14 IF check #7 returned WAITING."
CAUSE = "C9 / IF check #7 — blockers: TIME, FO:CHECKING_FAILED"


def visible(*lines):
    return Visible(scenario="Check status",coverage="complete",fragments=[
        Fragment(ref=f"s{index}",kind="log",text=line) for index,line in enumerate(lines,1)])


def inspect(*lines, digest=lab.PACK_DIGEST, fixture=False):
    return analysis(visible(*lines),SimpleNamespace(project="lab",domain_digest=digest,fixture_mode=fixture),
                    "attempt","unique")


def test_fixture_cannot_change_verified_claims():
    v = visible(TRANSFER,REQUEST,CHECK)
    engine = rebuild.Investigation(lab.LabProfile("lab",lab.PACK_DIGEST,True),
                                  rebuild.context_for("lab","one","run",v),v)
    frozen = list(engine.run())
    for item in (dict(finishReason="MAX_TOKENS"),{},dict(finishReason="SAFETY"),
                 dict(finishReason="STOP",content=dict(role="model",parts=[dict(text="{}")]))):
        assert not propose(v,engine,lambda _:dict(candidates=[item]))
    def forged(payload):
        assert set(payload) == {"visible","selected"}
        fact = dict(role="observed",subject="G6",value="ACCEPTED",unit="",phase="09:00",
                    evidence=[dict(ref="s3",quote=CHECK)])
        return dict(candidates=[dict(finishReason="STOP",content=dict(
            role="model",parts=[dict(text=json.dumps(dict(facts=[fact])))]))])
    assert not propose(v,engine,forged)
    assert frozen == engine.facts
    plain = inspect(TRANSFER,REQUEST,CHECK)
    control = inspect(TRANSFER,REQUEST,CHECK,fixture=True)
    assert control[:3] == plain[:3] and control[3][-1]["reason"] == "NO_DECISION"


def test_project_requires_positive_binding():
    values = dict(project="lab",reader_id="reader",instance="local",rp_project="rp",
                  origin="http://127.0.0.1:23456",credential_ref="LAB_READER",binding_id="binding",
                  environment="m32",lab_mode="replay_service",log_profile="A",domain_digest=lab.PACK_DIGEST)
    assert Project(**values).scope()["domain_digest"] == lab.PACK_DIGEST
    for changes in (dict(log_profile="C"),dict(environment="prod"),dict(lab_mode=None),
                    dict(lab_mode="live_service",fixture_mode=True),dict(fixture_mode=True,domain_digest=None)):
        with pytest.raises(ValueError):
            Project(**(values|changes))
    old = Project(**(values|dict(log_profile="off",domain_digest=None,lab_mode=None)))
    assert not {"fixture_mode","domain_digest","lab_mode","log_profile"} & old.scope().keys()


def test_approval_and_revision_do_not_drift(monkeypatch):
    subject = (TRANSFER,REQUEST,CHECK,ACK)
    assert any(r.get("rule")=="GU-02" for r in inspect(*subject)[0])
    assert not any(r.get("rule") for r in inspect(*subject,digest="0"*64)[0])
    decisions = dict(lab.LAB_REVIEWS[lab.PACK_DIGEST])
    monkeypatch.setattr(lab,"LAB_REVIEWS",{lab.PACK_DIGEST:decisions})
    decisions["GU-02"] = ("review","WITHDRAWN")
    assert not any(r.get("rule")=="GU-02" for r in inspect(*subject)[0])


def test_time_and_terminal():
    rows,actions,_,decisions=inspect(TRANSFER,REQUEST,CHECK,CLOSE)
    assert ("09:00","PENDING") in {(r["phase"],r["value"]) for r in rows}
    assert ("20:31","EXPIRED") in {(r["phase"],r["value"]) for r in rows}
    assert not any("receiving" in a for a in actions)
    rows,actions,_,decisions=inspect(TRANSFER,REQUEST,CHECK,ACK,CLOSE)
    clash,=[r for r in rows if r["role"]=="conflict"]
    assert {e["ref"] for e in clash["evidence"]} == {"s4","s5"}
    assert any("conflicting" in a for a in actions)


def test_same_party_not_same_request():
    rows,actions,_,decisions=inspect(TRANSFER,REQUEST,REQUEST.replace("G6","G7"),CHECK,ACK.replace("G6","G7"))
    assert any(d["reason"]=="OTHER_REQUEST" and d["subject"]=="G6" for d in decisions)
    assert any("G6 receiving" in a for a in actions)
    assert any(r["subject"]=="G7" and r["role"]=="confirmed" for r in rows)
    assert not any(r["subject"]=="G6" and r["role"]=="confirmed" for r in rows)
    assert not any(r["role"]=="confirmed" for r in inspect(TRANSFER,REQUEST,ACK.replace("receiver C","receiver D"))[0])


def test_same_clock_is_not_a_join_key():
    rows,actions,_,decisions=inspect(CYCLE,WAITING,"17:14 FO check #4 returned CHECKING_FAILED.",
                                     CAUSE.replace("#7","#6"))
    assert any("IF check #7 blockers" in a for a in actions)
    assert any(d["reason"]=="OTHER_TARGET_OR_ROUND" for d in decisions)
    assert not any(r["subject"]=="IF" and r["value"]=="CHECKING_FAILED" for r in rows)
    rows,actions,_,_=inspect(CYCLE,WAITING,CAUSE)
    assert not actions and {r["value"] for r in rows if r["role"]=="blocked_by"} == {"TIME","FO:CHECKING_FAILED"}


def test_mixed_check_with_unqualified_upstream():
    rows,actions,_,_=inspect(CYCLE,"17:14 IF check #7 WAITING | FO CHECKING_FAILED")
    assert any(r["subject"]=="FO" and r["value"]=="CHECKING_FAILED" and "#7" not in r["phase"] for r in rows)
    assert any("IF check #7 blockers" in a for a in actions)


def test_long_values_get_explicit_gap():
    for value in ("X"*65,"a b c d e f g h"):
        omissions=[]
        facts = display([dict(subject="IF",role="observed",value=value,unit="",phase="check #9",
                             evidence=[dict(ref="s1",start=0,end=90)])],{"s1":"item:9:page:2:log:33"},omissions)
        assert facts[0]["kind"] == "gap" and value not in facts[0]["summary"] and omissions
        assert facts[0]["evidence_refs"] == ["item:9:page:2:log:33:cp:0-90"]


def test_explicit_none_is_not_missing():
    message = "17:14 IF check #7 returned COMPLETED."
    rows = inspect(CYCLE,message,"C9 / IF check #7 — blockers: none")[0]
    assert any(r["value"]=="none" and r["role"]=="blocked_by" for r in rows)
    assert not any(r["role"]=="blocked_by" for r in inspect(CYCLE,message)[0])
    rows = inspect(CYCLE,WAITING,"C9 / IF check #7 — blockers: none")[0]
    assert any(r["value"]=="EMPTY_WHILE_WAITING" and r["role"]=="conflict" for r in rows)
