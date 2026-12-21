"""Audit recorded synthetic proposal sources. This module has no provider or network client."""

from collections import Counter
from copy import deepcopy
from pathlib import Path

from ..evaluation.admission import Record, canonical, digest, read, require
from ..evaluation.study import key, latency
from .plan import sha

MODEL_ID = "gemini-3.8-flash"


def map_raw(response: Record, trial: Record) -> list:
    """Map only approved fragment names. A malformed span remains invalid for scoring."""
    fragments = trial["visible"]["fragments"]
    refs = {f"s{i}": f["ref"] for i, f in enumerate(fragments, 1)}
    refs["scenario"] = f"item:{trial['readback']['failed_item_id']}"
    facts = deepcopy(response["raw"])
    for fact in facts:
        for span in fact["evidence"]:
            span["ref"] = refs.get(span["ref"], "unresolved")
    return facts


def verify_answer(answer: Record, receipt: Record, item: Record, view: Record, trial: Record) -> Record:
    require(receipt["authorization"] == "owner-public-synthetic"
            and all(receipt[k] == v for k, v in item.items()), "invalid provider authorization")
    require((item["arm"], item["rep"]) == (answer["arm"], answer["rep"]), "wrong response source")
    require(item["visible_digest"] == answer["visible_digest"] == digest(canonical(view))
            and item["rules_digest"] == answer["rules_digest"], "provider evidence drift")
    visible = trial["visible"]
    require(view == visible | {"fragments": [f | {"ref": f"s{i}"} for i, f in enumerate(visible["fragments"], 1)]},
            "service and model evidence differ")
    require(map_raw(answer, trial) == trial["stages"]["raw"], "response changed at verifier boundary")
    meter = answer["meter"]
    require(meter["request_digest"] == item["request_digest"] and meter["template_digest"] == item["template_digest"],
            "request fingerprint mismatch")
    require(meter["calls"] == 1 and not meter["halt"], "meter uncertainty or stop condition")
    require(meter["start_ns"] < meter["end_ns"], "provider timing")
    if meter["outcome"] == "OK":
        require(meter["model_revision"] == MODEL_ID and meter["http_status"] == 200,
                "provider identity or status mismatch")
    return meter


def provider_audit(base: Path, group: str, actual: dict) -> Record:
    directory = base / "ledger"
    expected = directory / f"{group}.json"
    require(sha(expected) == (base / f"{group}.freeze").read_text().strip(), "provider plan changed")
    plan = read(expected)
    dev = group == "dev"
    source = base / f"{group}.json"
    require(plan["model"] == MODEL_ID and sha(source) == plan["inventory"], "provider inventory changed")
    views = read(source)
    design = {k for k in actual if k[1] in ("C", "C0")}
    require({key(i) for i in plan["items"]} == design and len(design) == len(plan["items"]) == (4 if dev else 144),
            "provider key mismatch")
    records, by_arm = [], {}
    for item in plan["items"]:
        example, arm, rep = key(item)
        trial = actual[example, arm, rep]
        receipt = read(directory / group / arm / str(rep) / example)
        path = base / "provider" / ("dev" if dev else "") / arm / str(rep) / f"{example}.json"
        require(sha(path) == trial["proposal_sha256"], "changed proposal receipt")
        meter = verify_answer(read(path), receipt, item, views[example], trial)
        records.append(meter)
        by_arm.setdefault(arm, []).append(meter)
    require(len({r["start_ns"] for r in records}) == len(records), "duplicate provider timestamp")
    arms = {}
    for arm, meters in by_arm.items():
        usage = {}
        for name in ("input_tokens", "output_tokens", "total_tokens", "cached_tokens", "thinking_tokens", "cost_usd"):
            known = [r[name] for r in meters if r.get(name) is not None]
            usage[name] = dict(known=len(known), total=sum(known) if known else None)
        arms[arm] = dict(requests=len(meters), statuses=Counter(r["outcome"] for r in meters),
                         latency_ms=latency([r["model_ms"] for r in meters]), usage=usage)
    return dict(model=MODEL_ID, sdk=plan["sdk"], calls=len(records), arms=arms, plan=sha(expected))
