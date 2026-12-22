"""Independent Producer admission, cold-replay audit, leak scanning, and freeze builder.

Verifies Producer's confirmation pack before any scored run:
1. Cold-start replay equality between ``first/`` and ``cold/`` (with distinct run metadata).
2. Exact 16 independent events x 2 variants (``main`` + 4 each of ``reword``, ``remove``,
   ``target``, ``neighbor`` = 32 inputs, 32 distinct ``visible_sha256`` digests).
3. Zero business-fingerprint overlap with the historical 12 M3.2 events, dev examples,
   and kit teaching examples, plus intra-set independence across the 16 events.
4. Zero metadata, variant, arm, rule-label, or answer leakage in visible fragments or IDs.
5. Writes ``inventory.csv``, invokes ``study.py plan`` to produce the 544-key ``plan.csv``,
   and seals ``freeze_manifest.json`` with SHA-256 digests.
"""

from __future__ import annotations

from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

from .grade import grader_hash
from .schema import (
    PAIRED_VARIANTS,
    VARIANT_TYPES,
    Record,
    canonical_digest,
    canonical_json_bytes,
    is_sha256,
    is_valid_identifier,
    normalize_newlines,
    normalize_text,
    require,
    sha256_hex,
)

PINNED_MCS_SHA = "3e7fe9fe614fe2e626ae763e67066646aaaccd67"

INVENTORY_COLUMNS = ("event", "input", "variant", "visible_sha256")
ALLOWED_VISIBLE_TOP_KEYS = frozenset(
    {"attempt_id", "cutoff", "scenario", "coverage", "omissions", "fragments", "pages_read", "complete_pages"}
)
ALLOWED_FRAGMENT_KEYS = frozenset(
    {"ref", "kind", "text", "source_ref", "item_id", "page", "log_id", "step_path", "ingested_at", "has_table_header"}
)

# Forbidden evaluation/harness/answer leakage markers in visible text or scenario titles.
VISIBLE_LEAK_PATTERN = re.compile(
    r"(?i)(?:"
    r"\b(?:J03|J19|GU-\d+|CCD-\d+|P2-[1-6]|"
    r"R-A|R-S|R-B|R-C|R-D0|R-D|R-E|"
    r"reword|remove_variant|target_variant|neighbor_variant|main_variant|"
    r"confirm_set|confirmation_set|gold_answer|gold_label|gold_ref|gold_standard|"
    r"ground_truth|rubric|oracle|pilot|fixture|injected|tampered|synthetic_fault|"
    r"counterexample|answer_key|study_id|eval32r|m32r-2026\d+)\b|"
    r"\bgold\s+(?:answer|label|reference|standard)\b|"
    r"(?:variant|arm|split|label)\s*[:=]\s*[A-Za-z0-9_-]+"
    r")"
)

# Anonymous event/input identifiers must not encode variant names, families, or outcomes.
ID_LEAK_PATTERN = re.compile(
    r"(?i)(?:^|[_.-])(?:main|reword|remove|target|neighbor|rich|limited|"
    r"j03|j19|pass|fail|passed|failed|accepted|rejected|expired|mismatch|"
    r"wrong|gap|conflict|gold|answer|confirm|pilot|dev)(?:$|[_.-])"
)


def read_json(path: Path) -> Any:
    return json.loads(path.read_bytes())


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        rows = list(reader)
    for idx, row in enumerate(rows, 2):
        require(None not in row and None not in row.values(), f"{path} row {idx} column count mismatch")
    return rows


def canonical_visible_payload(visible: Record) -> Record:
    """Build the exact anonymized visible payload hashed for ``visible_sha256``."""
    extra_top = set(visible.keys()) - ALLOWED_VISIBLE_TOP_KEYS
    require(not extra_top, f"unexpected visible metadata keys: {sorted(extra_top)}")
    fragments = visible.get("fragments")
    require(isinstance(fragments, list) and len(fragments) > 0, "visible.fragments must be a non-empty list")

    norm_fragments: list[Record] = []
    seen_refs: set[str] = set()
    for frag in fragments:
        require(isinstance(frag, dict), "fragment must be an object")
        extra_frag = set(frag.keys()) - ALLOWED_FRAGMENT_KEYS
        require(not extra_frag, f"unexpected fragment metadata keys: {sorted(extra_frag)}")
        ref = frag.get("ref")
        kind = frag.get("kind", "log")
        text = frag.get("text")
        require(isinstance(ref, str) and ref and ref not in seen_refs, f"invalid or duplicate fragment ref: {ref!r}")
        require(isinstance(text, str) and text.strip(), f"empty fragment text on {ref}")
        seen_refs.add(ref)

        item: Record = dict(ref=ref, kind=kind, text=normalize_newlines(text))
        if frag.get("step_path"):
            item["step_path"] = list(frag["step_path"])
        if frag.get("ingested_at"):
            item["ingested_at"] = str(frag["ingested_at"])
        norm_fragments.append(item)

    return dict(
        scenario=normalize_newlines(str(visible.get("scenario") or "Investigation")),
        coverage=str(visible.get("coverage") or "complete"),
        omissions=list(visible.get("omissions") or []),
        fragments=norm_fragments,
    )


def compute_visible_sha256(visible: Record) -> str:
    return canonical_digest(canonical_visible_payload(visible))


def scan_visible_for_leaks(
    visible: Record,
    *,
    event_id: str | None = None,
    input_id: str | None = None,
) -> list[str]:
    """Scan IDs, scenario title, step paths, and every fragment for metadata/answer leaks."""
    findings: list[str] = []

    if event_id is not None:
        if not is_valid_identifier(event_id):
            findings.append(f"invalid event_id syntax: {event_id!r}")
        elif ID_LEAK_PATTERN.search(event_id):
            findings.append(f"non-anonymous event_id leaks variant/outcome: {event_id!r}")

    if input_id is not None:
        if not is_valid_identifier(input_id):
            findings.append(f"invalid input_id syntax: {input_id!r}")
        elif ID_LEAK_PATTERN.search(input_id):
            findings.append(f"non-anonymous input_id leaks variant/outcome: {input_id!r}")

    extra_top = set(visible.keys()) - ALLOWED_VISIBLE_TOP_KEYS
    if extra_top:
        findings.append(f"forbidden top-level visible metadata keys: {sorted(extra_top)}")

    scenario = str(visible.get("scenario") or "")
    match = VISIBLE_LEAK_PATTERN.search(scenario)
    if match:
        findings.append(f"scenario leaks evaluation token {match.group(0)!r}")

    for idx, frag in enumerate(visible.get("fragments", []), 1):
        if not isinstance(frag, dict):
            findings.append(f"fragment #{idx} is not an object")
            continue
        extra_frag = set(frag.keys()) - ALLOWED_FRAGMENT_KEYS
        if extra_frag:
            findings.append(f"fragment #{idx} has forbidden metadata keys: {sorted(extra_frag)}")
        for field_name in ("ref", "kind", "text"):
            val = str(frag.get(field_name) or "")
            m = VISIBLE_LEAK_PATTERN.search(val)
            if m:
                findings.append(f"fragment #{idx} ({frag.get('ref')}) {field_name} leaks {m.group(0)!r}")
        for step in frag.get("step_path") or []:
            m = VISIBLE_LEAK_PATTERN.search(str(step))
            if m:
                findings.append(f"fragment #{idx} step_path leaks {m.group(0)!r}")
    return findings


def compute_business_fingerprint(record: Record) -> tuple[str, str]:
    """Compute (detailed_fingerprint, structural_shape_fingerprint) stripping cosmetic tokens.

    Works on BOTH:
    - MCS command/response/snapshot receipts (compatible with legacy M3.2 12 events), AND
    - M3.2-R event descriptor receipts (operations, object topology, failure mechanism, fields).

    Replacing trade names, request IDs, timestamps, or numeric amounts alone does
    NOT create a distinct structural fingerprint; distinct operation sequences,
    object topologies, discrepancy fields, and failure mechanisms do.
    """
    if "commands" in record and "responses" in record:
        shape: list[Any] = []
        actions: list[Any] = []
        req_map: dict[str, int] = {}
        commands = record["commands"]
        snapshots = record.get("snapshots") or {}
        final_snap = snapshots.get(str(len(commands))) or {}
        gives = final_snap.get("gives", {})

        for cmd, reply in zip(commands, record["responses"], strict=True):
            op = cmd["op"]
            if op in ("init", "clock", "account", "series"):
                continue
            result = reply.get("result") or {}
            outcome: list[Any] = [op, reply.get("code")]
            params: dict[str, Any] = {
                k: cmd[k]
                for k in ("lots", "qty", "price", "parts", "value", "accept", "dependencies", "buy_flag", "sell_flag")
                if k in cmd
            }
            if op in ("give", "take"):
                req_id = cmd["request"]
                params["request"] = req_map.setdefault(req_id, len(req_map))
                if "leg" in cmd:
                    params["leg"] = str(cmd["leg"]).split(":")[1:]
                outcome.extend([result.get("status"), (gives.get(req_id) or {}).get("status")])
            if op == "check":
                outcome.extend([cmd.get("scope"), result.get("status"), sorted(result.get("blockers", []))])
            shape.append(outcome)
            actions.append([outcome, params])

        # Incorporate M3.2-R field-level discrepancy mechanism if present (without leaking cosmetic names).
        if "mechanism" in record or "discrepancy_profile" in record:
            mech = record.get("discrepancy_profile") or record.get("mechanism")
            actions.append(["mechanism", mech])
            shape.append(["mechanism", mech])
        return canonical_digest(actions), canonical_digest(shape)

    # Fallback for descriptor-only event receipts (strip cosmetic identifiers & timestamps).
    descriptor = record.get("event_signature") or record
    normalized_ops = [
        [
            str(step.get("op") or step.get("kind") or "").lower(),
            str(step.get("outcome") or step.get("status") or "").lower(),
            sorted(str(f).lower() for f in (step.get("fields") or [])),
        ]
        for step in (descriptor.get("steps") or descriptor.get("operations") or [])
        if isinstance(step, dict)
    ]
    detailed = dict(
        ops=normalized_ops,
        object_topology=descriptor.get("object_topology"),
        failure_mechanism=descriptor.get("failure_mechanism"),
        target_field=descriptor.get("target_field"),
        expectation_origin=descriptor.get("expectation_origin"),
        distractors=sorted(descriptor.get("distractors") or []),
        provenance=descriptor.get("provenance"),
    )
    structural = dict(
        ops=normalized_ops,
        failure_mechanism=descriptor.get("failure_mechanism"),
        target_field=descriptor.get("target_field"),
    )
    return canonical_digest(detailed), canonical_digest(structural)


def _text_shingles(visible: Record, k: int = 3) -> set[str]:
    """Compute anonymized token k-shingles for near-duplicate screening across distinct events."""
    joined = " ".join(normalize_text(f["text"]) for f in visible.get("fragments", []))
    # Mask numbers, dates, times, and short uppercase/alphanumeric IDs so cosmetic renames look identical.
    masked = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", "<DATE>", joined)
    masked = re.sub(r"\b\d{1,2}:\d{2}(?::\d{2})?\b", "<TIME>", masked)
    masked = re.sub(r"\b[a-z]{1,3}\d+\b", "<ID>", masked)
    masked = re.sub(r"\b\d+(?:\.\d+)?\b", "<NUM>", masked)
    tokens = re.findall(r"<\w+>|[a-z0-9_]+|[\u4e00-\u9fff]", masked)
    if len(tokens) < k:
        return set(tokens)
    return {" ".join(tokens[i : i + k]) for i in range(len(tokens) - k + 1)}


def _shingle_jaccard(a: set[str], b: set[str]) -> float:
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def verify_cold_receipt_pair(first_receipt: Record, cold_receipt: Record, event_id: str) -> None:
    """Verify cold-start replay matches deterministic business state while proving a fresh run."""
    for key in ("commands", "responses", "snapshots", "assertion", "sources", "removed_refs", "event_signature"):
        if key in first_receipt or key in cold_receipt:
            require(
                canonical_json_bytes(first_receipt.get(key)) == canonical_json_bytes(cold_receipt.get(key)),
                f"cold replay drift on event {event_id} field {key}",
            )

    if "mcs_sha" in first_receipt or "mcs_sha" in cold_receipt:
        require(
            first_receipt.get("mcs_sha") == cold_receipt.get("mcs_sha") == PINNED_MCS_SHA,
            f"unexpected mcs_sha on event {event_id}",
        )

    # Confirm cold copy came from a fresh execution rather than a copied folder.
    fresh_markers = [
        (first_receipt.get("instance"), cold_receipt.get("instance")),
        (first_receipt.get("instance_sha256"), cold_receipt.get("instance_sha256")),
        (first_receipt.get("run_ref"), cold_receipt.get("run_ref")),
        (first_receipt.get("created_at"), cold_receipt.get("created_at")),
        (
            (first_receipt.get("history") or [{}])[0].get("created"),
            (cold_receipt.get("history") or [{}])[0].get("created"),
        ),
    ]
    comparable = [(a, b) for a, b in fresh_markers if a is not None and b is not None]
    require(bool(comparable), f"event {event_id} receipt lacks fresh-run instance/timestamp metadata")
    require(
        any(a != b for a, b in comparable),
        f"cold replay reused identical run metadata on event {event_id}",
    )


def _load_pack_inputs(pack_dir: Path) -> tuple[list[dict[str, str]], dict[str, Record]]:
    """Load Producer's ``inputs.csv`` (or ``inventory.csv``) and visible JSON files."""
    csv_path = pack_dir / "inputs.csv"
    if not csv_path.exists():
        csv_path = pack_dir / "inventory.csv"
    require(csv_path.exists(), f"missing inputs.csv / inventory.csv in {pack_dir}")
    rows = read_csv_rows(csv_path)
    inputs_data: dict[str, Record] = {}

    for row in rows:
        inp = row.get("input") or row.get("example")
        require(bool(inp), f"missing input/example column in {csv_path}")
        input_path = pack_dir / "inputs" / f"{inp}.json"
        require(input_path.exists(), f"missing visible input file {input_path}")
        raw_bytes = input_path.read_bytes()
        if row.get("input_sha256"):
            require(sha256_hex(raw_bytes) == row["input_sha256"], f"file digest mismatch for {input_path}")
        data = json.loads(raw_bytes)
        if row.get("visible_sha256"):
            require(
                compute_visible_sha256(data) == row["visible_sha256"],
                f"visible_sha256 mismatch for {input_path}",
            )
        inputs_data[inp] = data
    return rows, inputs_data


def run_study_py_plan(study_py: Path, inventory_csv: Path, plan_csv: Path) -> Record:
    """Invoke ``$KIT/tools/study.py plan`` and assert 544 keys & 288 model slots."""
    require(study_py.exists(), f"study.py not found at {study_py}")
    require(not plan_csv.exists(), f"refusing to overwrite existing plan: {plan_csv}")
    proc = subprocess.run(
        [sys.executable, "-B", str(study_py), "plan", "--inventory", str(inventory_csv), "--output", str(plan_csv)],
        capture_output=True,
        text=True,
        check=False,
    )
    require(proc.returncode == 0, f"study.py plan failed (rc={proc.returncode}): {proc.stderr.strip()}")
    summary = json.loads(proc.stdout.strip())
    require(summary.get("keys") == 544 and summary.get("model_slots") == 288, f"unexpected plan summary: {summary}")
    return summary


def reconcile_results_with_study_py(
    study_py: Path,
    inventory_csv: Path,
    plan_csv: Path,
    results_csv: Path,
) -> Record:
    """Invoke ``$KIT/tools/study.py audit`` and return ``{exit_code, summary, stderr}``."""
    require(study_py.exists(), f"study.py not found at {study_py}")
    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            str(study_py),
            "audit",
            "--inventory",
            str(inventory_csv),
            "--plan",
            str(plan_csv),
            "--results",
            str(results_csv),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    summary = json.loads(proc.stdout.strip()) if proc.stdout.strip() else None
    return dict(
        exit_code=proc.returncode,
        valid_structure=proc.returncode in (0, 1),
        all_ok=proc.returncode == 0,
        summary=summary,
        stderr=proc.stderr.strip(),
    )


def admit_confirmation_pack(
    producer_root: Path,
    eval_private_dir: Path,
    study_py: Path,
    *,
    study_id: str,
    historical_receipts: list[Record] | None = None,
    dev_receipts: list[Record] | None = None,
    references_path: Path | None = None,
    near_duplicate_threshold: float = 0.92,
) -> Record:
    """Independently verify Producer's confirmation pack, generate inventory & 544-key plan, and seal digests."""
    first_dir = producer_root / "first"
    cold_dir = producer_root / "cold"
    require(first_dir.is_dir() and cold_dir.is_dir(), f"expected first/ and cold/ under {producer_root}")

    first_rows, first_inputs = _load_pack_inputs(first_dir)
    cold_rows, cold_inputs = _load_pack_inputs(cold_dir)

    require(len(first_rows) == 32, f"confirmation pack must have exactly 32 inputs, got {len(first_rows)}")
    require(len(cold_rows) == 32, f"cold pack must have exactly 32 inputs, got {len(cold_rows)}")

    # 1. Verify exact cold-replay equality of all visible inputs and rows.
    first_index = {str(r.get("input") or r.get("example")): r for r in first_rows}
    cold_index = {str(r.get("input") or r.get("example")): r for r in cold_rows}
    require(first_index.keys() == cold_index.keys(), "first/ and cold/ input keys differ")

    inventory_rows: list[dict[str, str]] = []
    by_event: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
    visible_digests: dict[str, str] = {}
    shingles_by_main_event: dict[str, set[str]] = {}
    all_leaks: dict[str, list[str]] = {}

    for input_id in sorted(first_index.keys()):
        f_row = first_index[input_id]
        c_row = cold_index[input_id]
        event_id = str(f_row["event"])
        variant = str(f_row["variant"])
        require(
            str(c_row["event"]) == event_id and str(c_row["variant"]) == variant,
            f"cold metadata drift on input {input_id}",
        )
        require(variant in VARIANT_TYPES, f"unknown variant {variant!r} on input {input_id}")

        f_vis = canonical_visible_payload(first_inputs[input_id])
        c_vis = canonical_visible_payload(cold_inputs[input_id])
        require(canonical_json_bytes(f_vis) == canonical_json_bytes(c_vis), f"cold visible payload drift on {input_id}")

        # Scan for any metadata, variant, arm, rule-label, or answer leakage.
        leaks = scan_visible_for_leaks(first_inputs[input_id], event_id=event_id, input_id=input_id)
        if leaks:
            all_leaks[input_id] = leaks

        v_sha = canonical_digest(f_vis)
        require(is_sha256(v_sha), "invalid visible_sha256")
        visible_digests[input_id] = v_sha

        require(variant not in by_event[event_id], f"duplicate variant {variant} on event {event_id}")
        inv_row = dict(event=event_id, input=input_id, variant=variant, visible_sha256=v_sha)
        by_event[event_id][variant] = inv_row
        inventory_rows.append(inv_row)

        if variant == "main":
            shingles_by_main_event[event_id] = _text_shingles(f_vis)

    require(not all_leaks, f"visible input leakage detected: {json.dumps(all_leaks, ensure_ascii=False)}")

    # 2. Verify exact 16 events x 2 variants (main + 4 each of reword/remove/target/neighbor).
    require(len(by_event) == 16, f"expected 16 independent events, got {len(by_event)}")
    require(len(set(visible_digests.values())) == 32, "duplicate visible_sha256 across 32 confirmation inputs")

    variant_counts: Counter[str] = Counter()
    for event_id, variants in sorted(by_event.items()):
        require(len(variants) == 2 and "main" in variants, f"event {event_id} must have main + 1 paired variant")
        for v in variants:
            variant_counts[v] += 1
        paired_variant = next(v for v in variants if v != "main")
        main_inp = variants["main"]["input"]
        var_inp = variants[paired_variant]["input"]
        require(
            visible_digests[main_inp] != visible_digests[var_inp],
            f"event {event_id} variant {paired_variant} identical to main",
        )

    expected_counts = Counter(main=16, reword=4, remove=4, target=4, neighbor=4)
    require(variant_counts == expected_counts, f"variant counts {dict(variant_counts)} != {dict(expected_counts)}")

    # 3. Verify cold receipts, remove-variant deletion discipline, and business-fingerprint independence.
    prior_detailed: set[str] = set()
    prior_structural: set[str] = set()
    for prior in (historical_receipts or []) + (dev_receipts or []):
        det, shp = compute_business_fingerprint(prior)
        prior_detailed.add(det)
        prior_structural.add(shp)

    event_detailed: dict[str, str] = {}
    event_structural: dict[str, str] = {}
    provenance_counts: Counter[str] = Counter()
    cold_receipts_checked = 0

    first_receipts_dir = first_dir / "receipts"
    cold_receipts_dir = cold_dir / "receipts"
    require(
        first_receipts_dir.is_dir() and cold_receipts_dir.is_dir(),
        "Producer pack must include first/receipts/ and cold/receipts/ for cold-replay and fingerprint verification",
    )

    # Also incorporate Producer's first/dev_receipts/ automatically when present.
    dev_receipts_dir = first_dir / "dev_receipts"
    if dev_receipts_dir.is_dir():
        for dev_path in sorted(dev_receipts_dir.glob("*.json")):
            det, shp = compute_business_fingerprint(read_json(dev_path))
            prior_detailed.add(det)
            prior_structural.add(shp)

    for event_id in sorted(by_event.keys()):
        f_rec_path = first_receipts_dir / f"{event_id}.json"
        c_rec_path = cold_receipts_dir / f"{event_id}.json"
        if not f_rec_path.exists():
            f_rec_path = first_receipts_dir / f"{event_id}_main.json"
            c_rec_path = cold_receipts_dir / f"{event_id}_main.json"
        require(f_rec_path.exists() and c_rec_path.exists(), f"missing first/cold receipt for event {event_id}")
        f_rec = read_json(f_rec_path)
        c_rec = read_json(c_rec_path)
        verify_cold_receipt_pair(f_rec, c_rec, event_id)
        cold_receipts_checked += 1

        # If a paired variant has its own MCS command tape (e.g., <event>_neighbor.json), verify cold parity too.
        for paired_v in PAIRED_VARIANTS:
            f_var_rec = first_receipts_dir / f"{event_id}_{paired_v}.json"
            c_var_rec = cold_receipts_dir / f"{event_id}_{paired_v}.json"
            if f_var_rec.exists() or c_var_rec.exists():
                require(f_var_rec.exists() and c_var_rec.exists(), f"missing paired cold receipt for {event_id}_{paired_v}")
                verify_cold_receipt_pair(read_json(f_var_rec), read_json(c_var_rec), f"{event_id}_{paired_v}")
                cold_receipts_checked += 1

        # If pass-control receipts exist, verify their cold-replay parity as well.
        f_ctrl_path = first_dir / "controls" / f"{event_id}.json"
        c_ctrl_path = cold_dir / "controls" / f"{event_id}.json"
        if f_ctrl_path.exists() or c_ctrl_path.exists():
            require(f_ctrl_path.exists() and c_ctrl_path.exists(), f"missing paired cold control for {event_id}")
            verify_cold_receipt_pair(read_json(f_ctrl_path), read_json(c_ctrl_path), f"{event_id}:control")

        provenance = str(f_rec.get("provenance") or "unspecified")
        provenance_counts[provenance] += 1

        # For `remove` variants, if `removed_refs` is declared, verify selective deletion without editing other lines.
        if "remove" in by_event[event_id] and f_rec.get("removed_refs"):
            removed = set(f_rec["removed_refs"])
            main_frags = first_inputs[by_event[event_id]["main"]["input"]]["fragments"]
            rem_frags = first_inputs[by_event[event_id]["remove"]["input"]]["fragments"]
            main_refs = {f["ref"] for f in main_frags}
            require(removed and removed < main_refs, f"event {event_id} remove variant lacks selective removed_refs")
            kept_texts = [normalize_newlines(f["text"]) for f in main_frags if f["ref"] not in removed]
            rem_texts = [normalize_newlines(f["text"]) for f in rem_frags]
            require(kept_texts == rem_texts, f"event {event_id} remove variant altered non-removed fragments")

        det, shp = compute_business_fingerprint(f_rec)
        require(det not in prior_detailed, f"event {event_id} overlaps historical/dev detailed fingerprint")
        require(det not in event_detailed.values(), f"event {event_id} duplicates another confirmation event fingerprint")
        event_detailed[event_id] = det
        event_structural[event_id] = shp

    # Near-duplicate screening across distinct main events.
    near_duplicates: list[Record] = []
    event_ids = sorted(shingles_by_main_event.keys())
    for idx_a, ev_a in enumerate(event_ids):
        for ev_b in event_ids[idx_a + 1 :]:
            sim = _shingle_jaccard(shingles_by_main_event[ev_a], shingles_by_main_event[ev_b])
            if sim >= near_duplicate_threshold:
                near_duplicates.append(dict(event_a=ev_a, event_b=ev_b, jaccard=round(sim, 4)))
    require(not near_duplicates, f"near-duplicate distinct confirmation events detected: {near_duplicates}")

    # 4. Write inventory.csv and invoke study.py plan to generate 544-key plan.csv.
    eval_private_dir.mkdir(parents=True, exist_ok=True)
    inventory_csv = eval_private_dir / "inventory.csv"
    plan_csv = eval_private_dir / "plan.csv"
    require(not inventory_csv.exists(), f"refusing to overwrite frozen inventory: {inventory_csv}")
    require(not plan_csv.exists(), f"refusing to overwrite frozen plan: {plan_csv}")

    sorted_inv = sorted(inventory_rows, key=lambda r: (r["event"], r["variant"], r["input"]))
    with inventory_csv.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(INVENTORY_COLUMNS), lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted_inv)

    plan_summary = run_study_py_plan(study_py, inventory_csv, plan_csv)

    # 5. Seal freeze_manifest.json with all cryptographic digests.
    manifest: Record = dict(
        study_id=study_id,
        frozen_at_utc=datetime.now(timezone.utc).isoformat(),
        counts=dict(
            events=16,
            inputs=32,
            variants=dict(variant_counts),
            keys=plan_summary["keys"],
            model_slots=plan_summary["model_slots"],
            cold_receipts_verified=cold_receipts_checked,
        ),
        provenance_counts=dict(provenance_counts),
        fingerprints=dict(
            distinct_detailed=len(set(event_detailed.values())),
            distinct_structural=len(set(event_structural.values())),
            historical_and_dev_checked=len(prior_detailed),
            overlap_detailed=len(set(event_detailed.values()) & prior_detailed),
            overlap_structural=len(set(event_structural.values()) & prior_structural),
            by_event=event_detailed,
        ),
        leak_scan=dict(inputs_scanned=32, leaks_found=0),
        digests=dict(
            inventory_sha256=sha256_hex(inventory_csv.read_bytes()),
            plan_sha256=sha256_hex(plan_csv.read_bytes()),
            grader_sha256=grader_hash(),
            study_py_sha256=sha256_hex(study_py.read_bytes()),
            references_sha256=sha256_hex(references_path.read_bytes()) if references_path and references_path.exists() else None,
        ),
    )
    manifest_path = eval_private_dir / "freeze_manifest.json"
    require(not manifest_path.exists(), f"refusing to overwrite freeze manifest: {manifest_path}")
    manifest_path.write_bytes(canonical_json_bytes(manifest))
    return manifest
