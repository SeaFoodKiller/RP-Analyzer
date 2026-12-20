"""Reconcile physical dispatches with private trial projections, without sending anything."""
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3

from .grading import Record, require
from .inventory import Case, Key, encode, expected_trials, read_json, unique_fields


def fingerprint(value: object) -> str:
    return sha256(encode(value)).hexdigest()


def check_selection(root: Path, cases: dict[str, Case], selected: dict[str, str]) -> dict[str, Record]:
    """Verify the bounded study population. Only an irrelevant heartbeat may be clipped."""
    mappings = {}
    require(cases.keys() == selected.keys(), "incomplete selection map")
    for key, case in cases.items():
        visible = read_json(root / f"admitted/inputs/{key}.json")
        fragments = visible["fragments"]
        mappings[key] = {ref: [ref, 0] for ref in case.texts}
        require(len(fragments) < 125 and sum(len(f["text"]) for f in fragments) < 24_000,
                "study context exceeds prechecked scope")
        long = [f for f in fragments if len(f["text"]) > 2400]
        if not long:
            require(selected[key] == case.info["input_sha256"], "changed evidence selection")
            continue
        require(len(long) == 1 and all(re.fullmatch(r"printer \d+ heartbeat ok", line)
                                     for line in long[0]["text"].splitlines()), "material clipping")
        source = long[0]
        index = fragments.index(source)
        del mappings[key][source["ref"]]
        for offset, start in ((1, 0), (2, len(source["text"]) - 1200)):
            mappings[key][f"clip{len(fragments) + offset}"] = [source["ref"], start]
        visible["coverage"] = "partial"
        fragments[index:index+1] = [
            dict(source, ref=f"clip{len(fragments) + offset}", text=part)
            for offset, part in ((1, source["text"][:1200]), (2, source["text"][-1200:]))
        ]
        require(selected[key] == fingerprint(visible), "unexpected clipped bytes")
    return mappings


def original_location(citation: Record, mapping: Record) -> Record:
    ref, offset = mapping.get(citation["ref"], [citation["ref"], 0])
    if citation["start"] == -1:
        offset = 0
    return dict(citation, ref=ref, start=citation["start"] + offset, end=citation["end"] + offset)


def check_physical(send: Record, row: Record, pin: str) -> None:
    """Each model trial in this study uses one physical dispatch and no paid retries."""
    require(send["config"] == pin and send["proof"] == row["proof"] and row["calls"] == 1,
            "wrong physical binding")
    require(send["input_digest"] == row["selection_sha256"]
            and send["payload_digest"] == row["request_sha256"], "wrong payload")
    if send["state"] == "sent" and not send["receipt"]:
        require(row["outcome"] == "UNKNOWN" and row["model_revision"] == "UNOBSERVED"
                and not row["raw"] and not row["verified"], "unconfirmed send credited")
        return
    require(send["state"] == "complete" and send["receipt"], "no completed receipt")
    receipt = json.loads(send["receipt"], object_pairs_hook=unique_fields)
    bound = [row["proof"], pin, send["input_digest"], send["payload_digest"], receipt]
    require(fingerprint(bound) == send["checksum"], "bad physical checksum")
    require(all(receipt[k] == row[k] for k in (
        "calls", "request_sha256", "model_revision", "model_ms", "input_tokens",
        "output_tokens", "thinking_tokens", "cached_tokens", "total_tokens", "cost_usd",
    )), "physical result differs from trial")
    raw = [dict(f, evidence=[original_location(s, row["selection_map"]) for s in f["evidence"]])
           for f in receipt["raw"]]
    require(raw == row["raw"], "changed raw candidate")
    require(receipt["outcome"] == row["outcome"]
            or (receipt["outcome"] == "OK" and row["outcome"] == "PARTIAL"),
            "physical outcome changed")


def audit_dispatches(study: Path, rows: dict[Key, Record], pin: str,
                     selected: dict[str, str], mappings: dict[str, Record]) -> Record:
    keys = {fingerprint([pin, *k]): k for k in expected_trials()}
    ledger = (study / "trials.db").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(ledger, uri=True)) as db:
        db.row_factory = sqlite3.Row
        observations = [dict(r) for r in db.execute("SELECT * FROM sends")]
    sends = {r["proof"]: r for r in observations}
    require(len(sends) == len(observations) and sends.keys() <= keys.keys(), "unexpected dispatch")
    for proof, send in sends.items():
        case, arm, _ = keys[proof]
        require(arm != "A" and send["config"] == pin and send["input_digest"] == selected[case],
                "wrong target or deterministic dispatch")
    for key, row in rows.items():
        proof = row["proof"]
        require(keys.get(proof) == key, "proof key mismatch")
        require(row["selection_sha256"] == selected[key[0]], "wrong selected input")
        require(row["selection_map"] == mappings[key[0]], "wrong original mapping")
        if key[1] != "A":
            require(proof in sends, "missing dispatch")
            check_physical(sends[proof], row, pin)
    return dict(states=dict(Counter(s["state"] for s in observations)),
                unreconciled=[keys[p] for p in sends if keys[p] not in rows],
                recorded_calls=sum(r["calls"] for r in rows.values()))
