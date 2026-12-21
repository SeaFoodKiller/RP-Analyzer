"""Reconcile each exact request with its pre-send reservation and measured identity."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median
from math import ceil

from rp_analyzer_agent.understanding import provider
from rp_analyzer_agent.understanding.contract import digest
from .dispatch import ADMITTED


def review(base: Path, group: str) -> dict:
    journal = base / "ledger"
    manifest = json.loads((journal / f"{group}.json").read_bytes())
    folder = base / "provider" / ("dev" if group == "dev" else "")
    if (digest(manifest) != (base / (group + ".freeze")).read_text().strip()
            or manifest["inventory"] != ADMITTED[group] or manifest["model"] != provider.MODEL
            or manifest["sdk"] != provider.SDK or (journal / "STOP").exists()):
        raise ValueError("configuration or stop")
    arms = {"C"} if group == "dev" else {"C", "C0"}
    repetitions = range(1, 2 if group == "dev" else 4)
    views = json.loads((base / f"{group}.json").read_bytes())
    if digest(views) != ADMITTED[group]:
        raise ValueError("scope")
    expected = {(a, i, e) for a in arms for i in repetitions for e in views}
    stats = {arm: [] for arm in arms}
    seen = set()
    for item in manifest["items"]:
        arm, rep, example = item["arm"], item["rep"], item["example"]
        expected.remove((arm, rep, example))
        reservation = json.loads((journal / group / arm / str(rep) / example).read_bytes())
        packet = json.loads((folder / arm / str(rep) / (example + ".json")).read_bytes())
        meter = packet["meter"]
        if (any(reservation[k] != v for k, v in item.items())
                or reservation["authorization"] != "owner-public-synthetic"
                or not meter["start_ns"] <= reservation["reserved_ns"] <= meter["end_ns"]
                or meter["calls"] != 1 or meter["http_status"] != 200 or meter["halt"]
                or meter["model_revision"] != provider.MODEL
                or item["visible_digest"] != digest(views[example])
                or any(item[k] != packet[k] for k in ("arm", "rep", "visible_digest", "rules_digest"))
                or any(item[k] != meter[k] for k in ("request_digest", "template_digest"))
                or meter["request_sha256"] != item["request_digest"]
                or not 0 < meter["input_tokens"] <= meter["total_tokens"]
                or (item["rules_digest"] == digest({})) != (arm == "C0")):
            raise ValueError("receipt mismatch")
        if reservation["reserved_ns"] in seen:
            raise ValueError("reservation reused")
        seen.add(reservation["reserved_ns"])
        stats[arm].append(meter)
    if (expected or len(list((journal / group).glob("*/*/*"))) != len(seen)
            or sum(len(list((folder / a).glob("*/*.json"))) for a in arms) != len(seen)):
        raise ValueError("unaccounted requests")
    result = {}
    for arm, meters in stats.items():
        durations = sorted(m["model_ms"] for m in meters)
        token_totals = {k: sum(m[k] or 0 for m in meters) for k in
                        ["input_tokens", "output_tokens", "thinking_tokens", "cached_tokens", "total_tokens"]}
        result[arm] = dict(calls=len(meters), statuses=dict(Counter(m["outcome"] for m in meters)),
                           p50_ms=median(durations), p95_ms=durations[ceil(.95 * len(durations))-1],
                           cost_usd=None, **token_totals)
    return dict(model=provider.MODEL, provider="google", sdk=provider.SDK, group=group, calls=len(seen),
                tokens=sum(a["total_tokens"] for a in result.values()), arms=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("group", choices=ADMITTED)
    args = parser.parse_args()
    print(json.dumps(review(args.base, args.group), sort_keys=True))
