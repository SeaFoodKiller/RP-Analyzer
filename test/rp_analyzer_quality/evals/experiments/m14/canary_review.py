"""Independent, read-only review of one public non-monetary Canary. No network or sender."""

import argparse
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

from ...datasets.dev.closure import produce
from .admission import ROOT, canonical, digest, inspect_subject, require, strict_json
from .score import (ARMS, DISPLAY_FIELDS, MOCK_FIELDS, TRIAL_FIELDS, Grade, assess,
                    compare_request, verify_evidence)

INPUT = "861d4ae800cbba6a57c21dc78a09fd2029c1930b265ad1f1aaf114e6c6b11a18"
REFERENCE = "7d9d3bc3914acffbba359509eb928d3407e20efc5c66eddb03a1ed83462da39a"
TRIAL = TRIAL_FIELDS - {"case_no", "rep", "arm", "mode", "run", "suite", "candidate"}
RECEIPT = {"technical", "trial", "candidate", "wheel", "mode", "manifest_sha256"}


def admit_canary(key: Path) -> tuple[dict, list[int]]:
    row = produce.canary()
    require(digest(row) == INPUT and not key.resolve().is_relative_to(ROOT)
            and not key.is_symlink() and not key.stat().st_mode & 0o077, "Canary custody")
    source_ids = {log["id"] for log in inspect_subject(row)}
    raw = key.read_bytes()
    require(sha256(raw).hexdigest() == REFERENCE, "Canary reference digest")
    ref = strict_json(raw)
    require(ref["version"] == "M1-CLOSE-01-Canary" and ref["input"] == INPUT
            and len(ref["accepted"]) == 1 and set(ref["accepted"]) <= source_ids, "Canary reference")
    return row | {"case_no": 17}, ref["accepted"]


def disposition(trial: dict, arm: str, mapping: dict, allowed: list[int]) -> tuple[str, str, Grade]:
    """Score an accountable technical failure separately from the strict all-OK matrix."""
    nav, p = trial["navigation"], trial["proposal"]
    require(set(nav) == DISPLAY_FIELDS and type(nav["proposal_actions"]) is int
            and nav["proposal_actions"] == 1 and trial["result"]["remaining"]["actions"] >= 1,
            "proposal budget")
    require(type(trial["ms"]) is int and trial["ms"] >= 0, "elapsed")
    origin, pointer = nav["origin"], nav["pointer"]
    status = p["status"]
    require(status == p.get("reason", status), "conflicting status")
    choice = p.get("log_ref")
    attributed = p.get("returned_model") == ARMS[arm][0]
    checked = p.get("schema_checked") is True
    valid = checked and p.get("schema_valid") is True
    resolvable = choice is None or choice in mapping
    if status == "OK":
        require(attributed and valid and p.get("finish_reason", "STOP") == "STOP", "unverified reply")
    else:
        require(choice is None and status in {
            "TIMEOUT", "DELIVERY_UNKNOWN", "TRANSPORT", "REFUSED", "IDENTITY", "INVALID",
            "INCOMPLETE", "MULTIPLE", "REDIRECT", "BLOCKED", "REVOKED", "ATTRIBUTION",
        }, "unexpected failure")
        if status == "IDENTITY":
            require(not attributed, "identity contradiction")
        if status == "INVALID":
            require(checked and p["schema_valid"] is False, "schema contradiction")
    if origin == "withheld":
        require(pointer is None and nav["reason"] in ("revoked", "deadline")
                and trial["state"] in ("blocked", "timeout"), "exposed after loss of access")
        return "WITHHELD", "SUPPRESSED", Grade()
    require(trial["state"] == "completed" and trial["ms"] < trial["result"]["limits"]["seconds"] * 1000,
            "expired display")
    late = nav["reason"] == "TIMEOUT" and trial["ms"] >= 1000 * (trial["result"]["limits"]["seconds"] - 1)
    if status == "OK" and resolvable and not late:
        require(origin == "model" and pointer == choice and nav["reference"] == "passed"
                and nav["reason"] == "OK", "display drift")
        outcome = assess(mapping.get(choice), allowed, origin)
        content = ("CORRECT_NULL" if outcome.correct_null else "UNNECESSARY_NULL"
                   if outcome.unnecessary_null else "RELEVANT" if outcome.success else "IRRELEVANT")
        return "OK", content, outcome
    failed_handle = status == "OK" and not late
    reason = "TIMEOUT" if late else "unknown_handle" if failed_handle else status
    require(origin == "fallback" and pointer == trial["baseline"] and status != "REVOKED"
            and nav["reason"] == reason
            and nav["reference"] == ("failed" if failed_handle else "unchecked"), "false fallback")
    content = "UNKNOWN_HANDLE" if failed_handle else "UNASSESSED"
    return "FAILED", content, assess(mapping.get(pointer), allowed, origin)


def measured_usage(usage: object) -> dict | None:
    fields = {"input", "candidate", "thought", "total"}
    if not isinstance(usage, dict) or set(usage) != fields:
        return None
    if not all(type(n) is int and n >= 0 for n in usage.values()):
        return None
    output = usage["candidate"] + usage["thought"]
    return usage if usage["input"] <= 4096 and output <= 16384 and usage["input"] + output == usage["total"] else None


def review(receipt: dict, row: dict, allowed: list[int], expected: dict) -> dict:
    """Check trial binding and provider accountability without printing any response or handle."""
    require(set(receipt) == RECEIPT and all(receipt[k] == v for k, v in expected.items()), "wrong run")
    trial = receipt["trial"]
    require(set(trial) == TRIAL, "trial fields")
    view, mapping, hashes = verify_evidence(trial, row, 1)
    p = trial["proposal"]
    if receipt["mode"] == "live" and p.get("status") == "DELIVERY_UNKNOWN":
        require(canonical(p) == canonical(dict(status="DELIVERY_UNKNOWN", reserved=True,
                                               live_sends=None, mock_sends=0)), "ambiguous charge")
        technical, content, outcome = disposition(trial, "B1", mapping, allowed)
        require(technical == receipt["technical"], "unknown delivery disposition")
        return dict(mode="live", mock_sends=0, live_sends=None, technical=technical, delivery_unknown=True,
                    content=content, task=outcome.success, direct=False, fallback=outcome.fallback, usage=None,
                    planning_estimate_usd=None, retain_full_reservation=True)
    require(set(p) == MOCK_FIELDS | {"finish_reason"} and p["finish_reason"] in {
        None, "STOP", "MAX_TOKENS", "SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "OTHER", "UNKNOWN"
    }, "proposal fields")
    counts = canonical([p["mock_sends"], p["live_sends"]])
    mock = receipt["mode"] == "mock"
    if mock:
        require(counts == b"[1,0]" and p["usage"] is None, "unexpected mock send or usage")
        choices = [*mapping, None]
        require(p["status"] == "OK" and p["log_ref"] == choices[int(hashes["view_sha256"], 16) % len(choices)],
                "mock reply drift")
    else:
        require(receipt["mode"] == "live" and counts in (b"[0,0]", b"[0,1]"), "unexpected sends")
    if counts == b"[0,0]":
        require(p["status"] != "OK" and p["usage"] is None, "unfunded success")
    else:
        compare_request("B1", view, p)
    technical, content, outcome = disposition(trial, "B1", mapping, allowed)
    require(technical == receipt["technical"], "technical contradiction")
    usage = measured_usage(p["usage"])
    estimate = None
    if not mock and usage:
        # Task planning rates, USD per million. The approved full hold remains independent.
        estimate = str((usage["input"] * Decimal("0.75")
                        + (usage["candidate"] + usage["thought"]) * Decimal("3.75")) / 1_000_000)
    return dict(mode=receipt["mode"], mock_sends=p["mock_sends"], live_sends=p["live_sends"],
                technical=technical, content=content, task=outcome.success, direct=outcome.direct,
                fallback=outcome.fallback, usage=usage, planning_estimate_usd=estimate,
                retain_full_reservation=not mock and (usage is None or technical != "OK"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("key", "receipt"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("candidate", "wheel", "manifest"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--mode", choices=("mock", "live"), required=True)
    args = parser.parse_args()
    try:
        row, allowed = admit_canary(args.key)
    except (KeyError, ValueError, TypeError, OSError):
        print("DATA_BLOCKED")
        return 2
    try:
        require(re.fullmatch(r"[0-9a-f]{40}", args.candidate)
                and all(re.fullmatch(r"[0-9a-f]{64}", h) for h in (args.wheel, args.manifest)), "pins")
        expected = dict(mode=args.mode, candidate=args.candidate, wheel=args.wheel, manifest_sha256=args.manifest)
        print(json.dumps(review(strict_json(args.receipt.read_bytes()), row, allowed, expected)))
        return 0
    except (KeyError, IndexError, TypeError, OSError, ValueError, AttributeError):
        print("INCONCLUSIVE")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
