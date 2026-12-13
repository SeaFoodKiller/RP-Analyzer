"""Public dataset and native experiment resources on the fixed local Phoenix service."""

import hashlib
import json
from http.client import HTTPConnection
from pathlib import Path

from ...datasets.dev.make_m1 import build
from ...datasets.dev.m20.inputs import r4_cases


INPUTS = "9e05ae7729a890124f21d33af1a835e55e134fab4e88b349cd047c0e2737bb1b"
BASE = "7460937ee9202b23707e1b276877f4de1b6af945"


def digest(value: object) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def inventory() -> dict[str, dict]:
    """Stop before starting either version if any approved case or response drifted."""
    rows = [r for r in build() if r["case_id"] in ("C02", "C03", "C04", "C05")] + r4_cases()
    if len(rows) != 7 or digest(rows) != INPUTS:
        raise ValueError("Public input inventory mismatch")
    return {digest(row)[:12]: row for row in rows}


def example(key: str, row: dict) -> dict:
    """Describe the public replay. Keep the complete inputs and identity map with quality."""
    original = row["request"]["attemptId"]
    children = [i["id"] for i in row["evidence"]["items"]
                if i.get("parent") == original and i["type"] == "STEP"]
    owners = sorted(children) or [original]
    reads = {q["itemId"]: q for q in row["evidence"]["reads"]}
    return {
        "example": key, "task": "Investigate the original failure",
        "inventory": [f"child {owners.index(i) + 1}" for i in children] or ["original"],
        "available_reads": [
            {"source": reads[i]["outcome"], "pages": reads[i]["pages"],
             "total": reads[i]["total"], "rows": len(reads[i]["logs"]) if reads[i]["outcome"] != "denied" else None}
            for i in owners
        ],
    }


def phoenix(path: str, payload: dict | None = None) -> dict:
    """Use the native REST API directly. No automatic instrumentation, redirect or retry."""
    client = HTTPConnection("127.0.0.1", 16006, timeout=10)
    try:
        if payload is None:
            client.request("GET", "/v1/" + path)
        else:
            client.request("POST", "/v1/" + path, json.dumps(payload).encode(), {"Content-Type": "application/json"})
        with client.getresponse() as response:
            if not 200 <= response.status < 300:
                raise RuntimeError(f"Phoenix HTTP {response.status}")
            return json.loads(response.read())
    finally:
        client.close()


def save(path: Path, record: object) -> None:
    with path.open("x") as f:
        json.dump(record, f, sort_keys=True, indent=2)


def dataset(folder: Path) -> dict:
    """Create once per comparison and read back the exact same revision for both arms."""
    rows = inventory()
    inputs = [example(key, row) for key, row in rows.items()]
    receipt = folder / "dataset.json"
    if receipt.exists():
        pin = json.loads(receipt.read_bytes())
        did = pin["dataset"]
    else:
        created = phoenix("datasets/upload?sync=true", {
            "action": "create", "name": "RP Analyzer M2.1 · Public evidence " + INPUTS[:8],
            "description": "Seven fixed synthetic replays. Inspect source delivery, citations and stopping decisions.",
            "inputs": inputs,
        })
        did = created["data"]["dataset_id"]
        pin = None
    latest = phoenix(f"datasets/{did}/examples")["data"]
    examples = latest["examples"]
    if len(examples) != 7 or sorted((r["input"] for r in examples), key=digest) != sorted(inputs, key=digest):
        raise ValueError("Dataset readback differs")
    result = dict(dataset=did, version=latest["version_id"], inputs=INPUTS,
                  examples={r["input"]["example"]: r["id"] for r in examples})
    if pin is None:
        save(receipt, result)
    elif result != pin:
        raise ValueError("Dataset revision changed")
    return result
