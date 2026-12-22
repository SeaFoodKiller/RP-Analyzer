"""Audited, resumable 7-arm study driver for M3.2-R dev and 544-key confirmation runs.

Enforces strict separation and preregistered invariants:
- Single metered ``GeminiDispatcher`` (SQLite WAL, zero implicit retries, 429 cooldown/halt)
- Exact B/C parity (interleaved dispatch order per ``(input, rep)``, identical prompt/schema/config)
- Read-only exact replay of R-B -> R-D0 and R-C -> R-D (identical ``call_id`` & ``raw_sha256``, ``calls=0``)
- Frozen-facts R-E gated on ``R-D status == 'OK'`` with bit-identical ``facts_sha256`` lock
- Isolated PostgreSQL 18.6 store per arm via ``pg32r``, real FastAPI + worker + 2 authorized GETs
- Read-only historical ``08c0b4c`` checkout for R-A via subprocess ``run_historical_ra.py``
- Emits exact ``results.csv`` schema verified by ``$KIT/tools/study.py audit``
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import random
import re
import secrets
import subprocess
import sys
import time
from typing import Any

from rp_analyzer_agent.domains.clearing import give_up_pack
from rp_analyzer_agent.m32r.context import classify_fragment_kind, detect_table_header
from rp_analyzer_agent.m32r.contracts import (
    ContextFragment,
    InvestigationContext,
    ProposalBundle,
    canonical_digest,
    normalize_newlines,
)
from rp_analyzer_agent.m32r.provider import (
    DispatchHaltedError,
    GeminiDispatcher,
    _packet_checksum,
    load_gemini_profile,
)
from rp_analyzer_agent.m32r.workflow import (
    build_frozen_facts_payload,
    rules_payload_for_arm,
    run_investigation,
)
from rp_analyzer_quality.m32r.harness.replay_server import (
    DEFAULT_PROJECT,
    DEFAULT_READER,
    build_multipage_wire,
    make_attempt,
    replay_server,
)
from rp_analyzer_quality.m32r.harness.service_runner import (
    DEFAULT_LAB_DIR,
    build_service_config,
    ephemeral_pg_store,
    run_service_trial,
    truncate_service_tables,
    write_registry,
)

PACK_DIGEST = give_up_pack.PACK_DIGEST
RESULT_COLUMNS = [
    "event",
    "input",
    "variant",
    "visible_sha256",
    "arm",
    "rep",
    "status",
    "calls",
    "call_id",
    "raw_sha256",
    "source_facts_sha256",
    "facts_sha256",
    "report_sha256",
    "readbacks",
    "reason",
]


def _sanitize_reason(raw: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_.-]+", "_", raw.strip()).strip("_.-")
    if not cleaned or not re.match(r"^[a-zA-Z0-9]", cleaned):
        cleaned = "r_" + cleaned
    return cleaned[:95]


def _context_from_wire(attempt, wire: dict) -> InvestigationContext:
    rows = []
    for path, body in wire.items():
        if "/log?" not in path:
            continue
        page_num = int(path.split("page.page=")[1].split("&")[0])
        for row in body["content"]:
            rows.append((row["time"], row["id"], page_num, row["itemId"], normalize_newlines(row["message"])))
    rows.sort(key=lambda r: (r[0], r[1]))
    frags = []
    for idx, (ts, lid, page_num, owner, text) in enumerate(rows, start=1):
        has_hdr = detect_table_header(text)
        frags.append(
            ContextFragment(
                ref=f"s{idx}",
                kind=classify_fragment_kind(text, has_table_header=has_hdr),
                text=text,
                source_ref=f"item:{owner}:page:{page_num}:log:{lid}",
                item_id=owner,
                page=page_num,
                log_id=lid,
                ingested_at=ts,
                has_table_header=has_hdr,
            )
        )
    return InvestigationContext(
        scenario=attempt.scenario_name,
        attempt_id=str(attempt.failed_item_id),
        coverage="complete",
        fragments=frags,
        omissions=[],
        pages_read=sorted({r[2] for r in rows}),
        complete_pages=True,
    )


def _safe_truncate(db) -> None:
    exists = db.execute("SELECT to_regclass('bindings') AS rel").fetchone()
    if exists and exists["rel"] is not None:
        truncate_service_tables(db)


def _find_input_file(inputs_dir: Path, input_id: str) -> Path:
    candidates = [
        inputs_dir / f"{input_id}.json",
        inputs_dir / "inputs" / f"{input_id}.json",
        inputs_dir / "cases" / f"{input_id}.json",
    ]
    for p in candidates:
        if p.is_file():
            return p
    matches = list(inputs_dir.rglob(f"{input_id}.json"))
    if len(matches) == 1:
        return matches[0]
    raise FileNotFoundError(f"Could not uniquely locate input JSON for {input_id} under {inputs_dir}")


def _run_arm_pg_batch(
    *,
    arm: str,
    keys: list[dict[str, str]],
    attempt_map: dict[str, tuple[Any, dict, InvestigationContext]],
    packet_map: dict[tuple[str, str, str], dict[str, Any]],
    explain_map: dict[tuple[str, str, str], dict[str, Any]],
    out_dir: Path,
    lab_dir: Path,
) -> dict[tuple[str, str, str], dict[str, Any]]:
    """Execute all keys for ONE arm inside its own dedicated isolated PG 18.6 store."""
    trials_dir = out_dir / "trials"
    trials_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    arm_work = out_dir / "service_work" / arm
    arm_work.mkdir(mode=0o700, parents=True, exist_ok=True)
    rp_token = secrets.token_hex(24)

    arm_trials: dict[tuple[str, str, str], dict[str, Any]] = {}
    store_name = f"m32r-{arm.lower().replace('-', '')}-{secrets.token_hex(3)}"
    with ephemeral_pg_store(store_name, lab_dir=lab_dir) as (_, pg_env, db), replay_server(rp_token) as (origin, controller):
        registry, secrets_env = build_service_config(
            origin=origin,
            rp_project=DEFAULT_PROJECT,
            reader_id=DEFAULT_READER,
            lab_mode="replay_service",
            environment="m32r",
            m32r_arm=arm,
            domain_digest=PACK_DIGEST,
            rp_token=rp_token,
        )
        reg_path = arm_work / "registry.json"
        write_registry(reg_path, registry)

        for row in keys:
            inp_id, rep = row["input"], str(row["rep"])
            key_tuple = (inp_id, arm, rep)
            trial_path = trials_dir / f"{inp_id}__{arm}__{rep}.json"

            # Reuse already-sealed first-pass trial if resuming after interruption (never overwrite!)
            if trial_path.is_file():
                arm_trials[key_tuple] = json.loads(trial_path.read_text(encoding="utf-8"))
                continue

            attempt, wire, ctx_wire = attempt_map[inp_id]
            controller.load_wire(wire)
            _safe_truncate(db)

            extra_env: dict[str, str] = {}
            pkt_info = packet_map.get(key_tuple)
            exp_info = explain_map.get(key_tuple)
            if pkt_info and pkt_info.get("packet_path"):
                extra_env["M32R_REPLAY_PACKET"] = str(pkt_info["packet_path"])
            if exp_info and exp_info.get("packet_path"):
                extra_env["M32R_REPLAY_EXPLANATION_PACKET"] = str(exp_info["packet_path"])

            t0 = time.monotonic()
            trial = run_service_trial(
                db,
                attempt,
                registry_path=reg_path,
                env_vars=pg_env | secrets_env | extra_env,
                trial_dir=arm_work / f"{inp_id}_r{rep}",
                verify_complete=True,
            )
            service_ms = int((time.monotonic() - t0) * 1000)

            business = trial.get("business") or {}
            published = trial.get("published")
            readback = trial.get("readback")
            committed = trial.get("state") == "committed" and readback is not None and published == readback
            facts_sha = business.get("facts_digest", "") if committed else ""
            report_sha = canonical_digest(readback) if committed else ""
            readbacks = 2 if (committed and trial.get("audit_report_ok", 0) >= 2) else 0

            # Compute status, calls, call_id, raw_sha256, source_facts_sha256, reason per study.py audit
            calls = 0
            call_id = ""
            raw_sha = ""
            source_facts_sha = ""
            status = "OK"
            reason = ""
            model_ms = 0
            usage: dict[str, Any] = {}

            if arm == "R-S":
                if not committed:
                    status = "NO_REPORT"
                    reason = _sanitize_reason(f"service_{trial.get('reason') or trial.get('state')}")
            elif arm in ("R-B", "R-C"):
                rec = (pkt_info or {}).get("receipt") or {}
                calls = int(rec.get("calls", 0))
                call_id = str(rec.get("call_id", "")) if calls else ""
                raw_sha = str(rec.get("raw_sha256") or "") if calls else ""
                model_ms = int(rec.get("model_ms", 0))
                usage = {
                    k: rec.get(k)
                    for k in ("input_tokens", "output_tokens", "thinking_tokens", "cached_tokens", "total_tokens", "model_version")
                }
                if not committed:
                    status = "NO_REPORT"
                    reason = _sanitize_reason(f"service_{trial.get('reason') or trial.get('state')}")
                elif business.get("fallback") or rec.get("outcome") not in ("OK", "PARTIAL") or not raw_sha:
                    status = "FALLBACK"
                    reason = _sanitize_reason(f"provider_{rec.get('reason') or rec.get('outcome') or 'fallback'}")
            elif arm in ("R-D0", "R-D"):
                rec = (pkt_info or {}).get("receipt") or {}
                parent_status = (pkt_info or {}).get("parent_status", "OK")
                calls = 0
                call_id = str(rec.get("call_id") or "")
                raw_sha = str(rec.get("raw_sha256") or "")
                if not committed:
                    status = "NO_REPORT"
                    reason = _sanitize_reason(f"service_{trial.get('reason') or trial.get('state')}")
                elif business.get("fallback") or parent_status != "OK" or not (call_id and raw_sha):
                    status = "FALLBACK"
                    reason = _sanitize_reason(f"replay_{rec.get('reason') or 'parent_fallback'}")
            elif arm == "R-E":
                rec = (exp_info or {}).get("receipt") or {}
                source_facts_sha = str((exp_info or {}).get("source_facts_sha256", ""))
                calls = int(rec.get("calls", 0))
                call_id = str(rec.get("call_id", "")) if calls else ""
                raw_sha = str(rec.get("raw_sha256") or "") if calls else ""
                model_ms = int(rec.get("model_ms", 0))
                usage = {
                    k: rec.get(k)
                    for k in ("input_tokens", "output_tokens", "thinking_tokens", "cached_tokens", "total_tokens", "model_version")
                }
                if not committed:
                    status = "NO_REPORT"
                    reason = _sanitize_reason(f"service_{trial.get('reason') or trial.get('state')}")
                elif facts_sha != source_facts_sha:
                    status = "ERROR"
                    reason = "facts_digest_drift"
                elif business.get("fallback") or rec.get("outcome") not in ("OK", "PARTIAL") or not raw_sha:
                    status = "FALLBACK"
                    reason = _sanitize_reason(f"explain_{rec.get('reason') or rec.get('outcome') or 'fallback'}")

            trial_record = {
                "event": row["event"],
                "input": inp_id,
                "variant": row["variant"],
                "visible_sha256": row["visible_sha256"],
                "wire_visible_digest": ctx_wire.visible_digest(),
                "arm": arm,
                "rep": int(rep),
                "status": status,
                "reason": reason,
                "calls": calls,
                "call_id": call_id,
                "raw_sha256": raw_sha,
                "source_facts_sha256": source_facts_sha,
                "facts_sha256": facts_sha,
                "report_sha256": report_sha,
                "readbacks": readbacks,
                "report_version": trial.get("report_version"),
                "execution": trial.get("execution"),
                "published": published,
                "readback": readback,
                "business": business,
                "visible": trial.get("visible"),
                "spool": trial.get("spool"),
                "multipage": trial.get("multipage"),
                "seen_items": {str(attempt.failed_item_id): None},
                "audit_report_ok": trial.get("audit_report_ok", 0),
                "view_checks": trial.get("view_checks", 0),
                "service_ms": service_ms,
                "model_ms": model_ms,
                "e2e_ms": service_ms + model_ms,
                "usage": usage,
                "trace_dir": trial.get("trace_dir"),
            }
            tmp = trial_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(trial_record, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
            tmp.replace(trial_path)
            arm_trials[key_tuple] = trial_record

    return arm_trials


def run_study(
    *,
    inventory_path: Path,
    plan_path: Path,
    inputs_dir: Path,
    hist_root: Path,
    work_root: Path,
    env_file: Path,
    out_dir: Path,
    kit_root: Path,
    lab_dir: Path = DEFAULT_LAB_DIR,
    concurrency: int = 6,
    seed: int = 3202,
    skip_live_gemini: bool = False,
) -> dict[str, Any]:
    out_dir = out_dir.resolve()
    out_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    provider_dir = out_dir / "provider"
    packets_dir = provider_dir / "packets"
    provider_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    packets_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    with inventory_path.open(encoding="utf-8-sig", newline="") as f:
        inventory_rows = list(csv.DictReader(f))
    with plan_path.open(encoding="utf-8-sig", newline="") as f:
        plan_rows = list(csv.DictReader(f))

    # Build deterministic ReplayAttempt + wire + exact InvestigationContext for every inventory input
    attempt_map: dict[str, tuple[Any, dict, InvestigationContext]] = {}
    ra_inputs_manifest: list[dict[str, Any]] = []
    for inv in inventory_rows:
        inp_id = inv["input"]
        inp_path = _find_input_file(inputs_dir, inp_id)
        raw_ctx = json.loads(inp_path.read_text(encoding="utf-8"))
        lines = [f["text"] for f in raw_ctx["fragments"]]
        scenario = raw_ctx["scenario"]
        attempt = make_attempt(inp_id, lines, scenario_name=scenario, environment="m32r")
        wire = build_multipage_wire(attempt)
        ctx_wire = _context_from_wire(attempt, wire)
        attempt_map[inp_id] = (attempt, wire, ctx_wire)
        ra_inputs_manifest.append(inv | {"path": str(inp_path)})

    # ------------------------------------------------------------------
    # Stage 1: R-A on pinned read-only historical checkout 08c0b4c
    # ------------------------------------------------------------------
    ra_rows = [r for r in plan_rows if r["arm"] == "R-A"]
    all_trials: dict[tuple[str, str, str], dict[str, Any]] = {}
    if ra_rows:
        ra_trials_missing = [r for r in ra_rows if not (out_dir / "trials" / f"{r['input']}__R-A__1.json").is_file()]
        if ra_trials_missing:
            ra_manifest_path = out_dir / "ra_inputs_manifest.json"
            ra_manifest_path.write_text(json.dumps(ra_inputs_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"[STAGE 1/6] Running R-A ({len(ra_rows)} keys) on frozen historical 08c0b4c...", flush=True)
            proc = subprocess.run(
                [
                    str(hist_root / ".venv/bin/python"),
                    "-B",
                    str(work_root / "test/rp_analyzer_quality/m32r/harness/run_historical_ra.py"),
                    "--hist-root", str(hist_root),
                    "--work-root", str(work_root),
                    "--inputs-json", str(ra_manifest_path),
                    "--out-dir", str(out_dir),
                    "--lab-dir", str(lab_dir),
                ],
                capture_output=True,
                text=True,
                check=True,
                timeout=600,
            )
            print(f"[STAGE 1/6] R-A done: {proc.stdout.strip()}", flush=True)
        for r in ra_rows:
            tp = out_dir / "trials" / f"{r['input']}__R-A__1.json"
            all_trials[(r["input"], "R-A", "1")] = json.loads(tp.read_text(encoding="utf-8"))

    # ------------------------------------------------------------------
    # Stage 2: R-S on frozen T (isolated PG 18.6, calls=0)
    # ------------------------------------------------------------------
    rs_rows = [r for r in plan_rows if r["arm"] == "R-S"]
    if rs_rows:
        print(f"[STAGE 2/6] Running R-S ({len(rs_rows)} keys) on frozen T in isolated PG 18.6...", flush=True)
        rs_trials = _run_arm_pg_batch(
            arm="R-S",
            keys=rs_rows,
            attempt_map=attempt_map,
            packet_map={},
            explain_map={},
            out_dir=out_dir,
            lab_dir=lab_dir,
        )
        all_trials.update(rs_trials)
        print(f"[STAGE 2/6] R-S done: OK={sum(1 for t in rs_trials.values() if t['status'] == 'OK')}/{len(rs_trials)}", flush=True)

    # ------------------------------------------------------------------
    # Stage 3: Interleaved real Gemini R-B (96) & R-C (96) dispatch
    # ------------------------------------------------------------------
    model_name, api_key = load_gemini_profile(env_file)
    disp = GeminiDispatcher(
        provider_dir / "ledger.sqlite",
        api_key=api_key,
        model=model_name,
        timeout_seconds=120,
        allowed_model_versions={model_name},
        scope="m32r-confirm",
    )
    rules_b = rules_payload_for_arm("R-B", PACK_DIGEST)
    rules_c = rules_payload_for_arm("R-C", PACK_DIGEST)

    bc_rows = [r for r in plan_rows if r["arm"] in ("R-B", "R-C")]
    # Interleave B/C per (input, rep) with deterministic seed 3202
    rng = random.Random(seed)
    by_slot: dict[tuple[str, str], list[dict[str, str]]] = {}
    for r in bc_rows:
        by_slot.setdefault((r["input"], str(r["rep"])), []).append(r)
    ordered_bc: list[dict[str, str]] = []
    for slot_key in sorted(by_slot):
        pair = list(by_slot[slot_key])
        if rng.random() < 0.5:
            pair.reverse()
        ordered_bc.extend(pair)

    extract_packet_map: dict[tuple[str, str, str], dict[str, Any]] = {}
    if ordered_bc and not skip_live_gemini:
        print(f"[STAGE 3/6] Dispatching interleaved R-B/R-C ({len(ordered_bc)} real Gemini calls, model={model_name}, concurrency={concurrency})...", flush=True)

        def dispatch_one_bc(row: dict[str, str]) -> tuple[tuple[str, str, str], dict[str, Any]]:
            inp_id, arm, rep = row["input"], row["arm"], str(row["rep"])
            skey = f"m32r-20261221:{inp_id}:{arm}:r{rep}"
            pkt_path = packets_dir / f"{inp_id}__{arm}__{rep}.json"
            rec_path = packets_dir / f"{inp_id}__{arm}__{rep}.receipt.json"
            if rec_path.is_file():
                rec_data = json.loads(rec_path.read_text(encoding="utf-8"))
                return (inp_id, arm, rep), {
                    "receipt": rec_data,
                    "packet_path": pkt_path if pkt_path.is_file() else None,
                }

            _, _, ctx_wire = attempt_map[inp_id]
            rules_pay = rules_c if arm == "R-C" else rules_b

            # Respect 429 cooldown gently if another thread hit rate limit (never retry a sent key!)
            for _ in range(5):
                try:
                    outcome = disp.dispatch_extraction(
                        study_key=skey,
                        context=ctx_wire,
                        rules_payload=rules_pay,
                        eligible=lambda: True,
                    )
                    break
                except DispatchHaltedError as halt_exc:
                    if halt_exc.reason == "rate_limited" and halt_exc.retry_after:
                        wait_s = min(max(int(halt_exc.retry_after), 5), 60)
                        print(f"[429 COOLDOWN] Waiting {wait_s}s before resuming unsent key {skey}...", flush=True)
                        time.sleep(wait_s)
                        disp.clear_halt()
                        continue
                    raise
            else:
                raise RuntimeError(f"Repeated 429 halts for unsent key {skey}")

            rec_dict = outcome.receipt.model_dump(mode="json")
            rec_path.write_text(json.dumps(rec_dict, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            saved_pkt = None
            if outcome.packet is not None:
                pkt_path.write_text(json.dumps(outcome.packet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                saved_pkt = pkt_path
            return (inp_id, arm, rep), {"receipt": rec_dict, "packet_path": saved_pkt}

        done_bc = 0
        ok_bc = 0
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futs = [pool.submit(dispatch_one_bc, r) for r in ordered_bc]
            for fut in as_completed(futs):
                k, info = fut.result()
                extract_packet_map[k] = info
                done_bc += 1
                if info["receipt"].get("outcome") in ("OK", "PARTIAL"):
                    ok_bc += 1
                if done_bc % 16 == 0 or done_bc == len(ordered_bc):
                    print(f"[STAGE 3/6] Progress: {done_bc}/{len(ordered_bc)} (OK/PARTIAL={ok_bc})", flush=True)

    # ------------------------------------------------------------------
    # Stage 4: Isolated PG 18.6 service runs for R-B, R-C, R-D0, R-D (384 keys)
    # ------------------------------------------------------------------
    for arm in ("R-B", "R-C", "R-D0", "R-D"):
        arm_rows = [r for r in plan_rows if r["arm"] == arm]
        if not arm_rows:
            continue
        arm_pkt_map: dict[tuple[str, str, str], dict[str, Any]] = {}
        for r in arm_rows:
            inp_id, rep = r["input"], str(r["rep"])
            src_arm = "R-B" if arm in ("R-B", "R-D0") else "R-C"
            src_info = dict(extract_packet_map.get((inp_id, src_arm, rep), {}))
            if arm in ("R-D0", "R-D"):
                parent_trial = all_trials.get((inp_id, src_arm, rep), {})
                src_info["parent_status"] = parent_trial.get("status", "FALLBACK")
            arm_pkt_map[(inp_id, arm, rep)] = src_info

        print(f"[STAGE 4/6] Running {arm} ({len(arm_rows)} keys) in isolated PG 18.6...", flush=True)
        arm_trials = _run_arm_pg_batch(
            arm=arm,
            keys=arm_rows,
            attempt_map=attempt_map,
            packet_map=arm_pkt_map,
            explain_map={},
            out_dir=out_dir,
            lab_dir=lab_dir,
        )
        all_trials.update(arm_trials)
        print(f"[STAGE 4/6] {arm} done: OK={sum(1 for t in arm_trials.values() if t['status'] == 'OK')}/{len(arm_trials)}", flush=True)

    # ------------------------------------------------------------------
    # Stage 5: Real Gemini R-E explanation calls (strictly gated on R-D OK) + PG service run
    # ------------------------------------------------------------------
    re_rows = [r for r in plan_rows if r["arm"] == "R-E"]
    explain_packet_map: dict[tuple[str, str, str], dict[str, Any]] = {}
    re_eligible_rows: list[dict[str, str]] = []
    re_skipped_rows: list[dict[str, str]] = []

    for r in re_rows:
        inp_id, rep = r["input"], str(r["rep"])
        parent_rd = all_trials.get((inp_id, "R-D", rep))
        if parent_rd and parent_rd.get("status") == "OK" and parent_rd.get("facts_sha256"):
            re_eligible_rows.append(r)
        else:
            re_skipped_rows.append(r)

    # Record non-OK R-D dependencies cleanly without sending R-E
    for r in re_skipped_rows:
        inp_id, rep = r["input"], str(r["rep"])
        parent_rd = all_trials.get((inp_id, "R-D", rep), {})
        parent_facts = parent_rd.get("facts_sha256", "")
        trial_path = out_dir / "trials" / f"{inp_id}__R-E__{rep}.json"
        rec_skip = {
            "event": r["event"],
            "input": inp_id,
            "variant": r["variant"],
            "visible_sha256": r["visible_sha256"],
            "arm": "R-E",
            "rep": int(rep),
            "status": "NO_REPORT",
            "reason": "parent_rd_not_ok",
            "calls": 0,
            "call_id": "",
            "raw_sha256": "",
            "source_facts_sha256": parent_facts,
            "facts_sha256": "",
            "report_sha256": "",
            "readbacks": 0,
            "published": None,
            "readback": None,
            "service_ms": 0,
            "model_ms": 0,
            "e2e_ms": 0,
        }
        trial_path.write_text(json.dumps(rec_skip, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        all_trials[(inp_id, "R-E", rep)] = rec_skip

    if re_eligible_rows and not skip_live_gemini:
        print(f"[STAGE 5/6] Dispatching R-E ({len(re_eligible_rows)} real Gemini explanation calls, skipped={len(re_skipped_rows)})...", flush=True)

        def dispatch_one_re(row: dict[str, str]) -> tuple[tuple[str, str, str], dict[str, Any]]:
            inp_id, rep = row["input"], str(row["rep"])
            skey = f"m32r-20261221:{inp_id}:R-E:r{rep}"
            pkt_path = packets_dir / f"{inp_id}__R-E__{rep}.json"
            rec_path = packets_dir / f"{inp_id}__R-E__{rep}.receipt.json"
            parent_rd = all_trials[(inp_id, "R-D", rep)]
            source_facts_sha = parent_rd["facts_sha256"]

            if rec_path.is_file():
                return (inp_id, "R-E", rep), {
                    "receipt": json.loads(rec_path.read_text(encoding="utf-8")),
                    "packet_path": pkt_path if pkt_path.is_file() else None,
                    "source_facts_sha256": source_facts_sha,
                }

            _, _, ctx_wire = attempt_map[inp_id]
            rc_pkt_path = extract_packet_map[(inp_id, "R-C", rep)]["packet_path"]
            rc_pkt = json.loads(Path(rc_pkt_path).read_text(encoding="utf-8"))
            bundle = ProposalBundle.model_validate(rc_pkt["proposal"])
            rd_inv = run_investigation(ctx_wire, arm="R-D", proposals=bundle, pack_digest=PACK_DIGEST)
            if rd_inv.facts_digest != source_facts_sha:
                raise RuntimeError(f"R-E frozen facts_digest mismatch for {inp_id} r{rep}: {rd_inv.facts_digest} vs {source_facts_sha}")
            frozen_payload = build_frozen_facts_payload(ctx_wire, rd_inv)

            for _ in range(5):
                try:
                    outcome = disp.dispatch_explanation(
                        study_key=skey,
                        frozen_facts_payload=frozen_payload,
                        eligible=lambda: True,
                    )
                    break
                except DispatchHaltedError as halt_exc:
                    if halt_exc.reason == "rate_limited" and halt_exc.retry_after:
                        wait_s = min(max(int(halt_exc.retry_after), 5), 60)
                        print(f"[429 COOLDOWN] Waiting {wait_s}s before resuming unsent key {skey}...", flush=True)
                        time.sleep(wait_s)
                        disp.clear_halt()
                        continue
                    raise
            else:
                raise RuntimeError(f"Repeated 429 halts for unsent key {skey}")

            rec_dict = outcome.receipt.model_dump(mode="json")
            rec_path.write_text(json.dumps(rec_dict, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            saved_pkt = None
            if outcome.packet is not None:
                exp_pkt = dict(outcome.packet)
                exp_pkt["facts_digest"] = source_facts_sha
                exp_pkt.pop("packet_checksum", None)
                exp_pkt["packet_checksum"] = _packet_checksum(exp_pkt)
                pkt_path.write_text(json.dumps(exp_pkt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                saved_pkt = pkt_path
            return (inp_id, "R-E", rep), {
                "receipt": rec_dict,
                "packet_path": saved_pkt,
                "source_facts_sha256": source_facts_sha,
            }

        done_re = 0
        ok_re = 0
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futs = [pool.submit(dispatch_one_re, r) for r in re_eligible_rows]
            for fut in as_completed(futs):
                k, info = fut.result()
                explain_packet_map[k] = info
                done_re += 1
                if info["receipt"].get("outcome") in ("OK", "PARTIAL"):
                    ok_re += 1
                if done_re % 16 == 0 or done_re == len(re_eligible_rows):
                    print(f"[STAGE 5/6] R-E dispatch progress: {done_re}/{len(re_eligible_rows)} (OK={ok_re})", flush=True)

        re_parent_pkts = {
            (r["input"], "R-E", str(r["rep"])): extract_packet_map[(r["input"], "R-C", str(r["rep"]))]
            for r in re_eligible_rows
        }
        print(f"[STAGE 5/6] Running R-E ({len(re_eligible_rows)} keys) in isolated PG 18.6...", flush=True)
        re_trials = _run_arm_pg_batch(
            arm="R-E",
            keys=re_eligible_rows,
            attempt_map=attempt_map,
            packet_map=re_parent_pkts,
            explain_map=explain_packet_map,
            out_dir=out_dir,
            lab_dir=lab_dir,
        )
        all_trials.update(re_trials)
        print(f"[STAGE 5/6] R-E done: OK={sum(1 for t in re_trials.values() if t['status'] == 'OK')}/{len(re_trials)}", flush=True)

    # ------------------------------------------------------------------
    # Stage 6: Write sealed results.csv & run study.py audit
    # ------------------------------------------------------------------
    results_csv = out_dir / "results.csv"
    with results_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=RESULT_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for r in plan_rows:
            t = all_trials[(r["input"], r["arm"], str(r["rep"]))]
            writer.writerow(
                {
                    "event": r["event"],
                    "input": r["input"],
                    "variant": r["variant"],
                    "visible_sha256": r["visible_sha256"],
                    "arm": r["arm"],
                    "rep": str(r["rep"]),
                    "status": t["status"],
                    "calls": str(t["calls"]),
                    "call_id": t["call_id"],
                    "raw_sha256": t["raw_sha256"],
                    "source_facts_sha256": t["source_facts_sha256"],
                    "facts_sha256": t["facts_sha256"],
                    "report_sha256": t["report_sha256"],
                    "readbacks": str(t["readbacks"]),
                    "reason": t["reason"],
                }
            )

    audit_proc = subprocess.run(
        [
            sys.executable,
            "-B",
            str(kit_root / "tools/study.py"),
            "audit",
            "--inventory", str(inventory_path),
            "--plan", str(plan_path),
            "--results", str(results_csv),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    print(f"[STAGE 6/6] study.py audit rc={audit_proc.returncode}: {audit_proc.stdout.strip()} {audit_proc.stderr.strip()}", flush=True)
    summary = {
        "results_csv": str(results_csv),
        "results_sha256": sha256(results_csv.read_bytes()).hexdigest(),
        "audit_returncode": audit_proc.returncode,
        "audit_stdout": audit_proc.stdout.strip(),
        "audit_stderr": audit_proc.stderr.strip(),
        "total_keys": len(plan_rows),
        "model": model_name,
    }
    (out_dir / "study_run_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inventory", type=Path, required=True)
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--inputs-dir", type=Path, required=True)
    p.add_argument("--hist-root", type=Path, required=True)
    p.add_argument("--work-root", type=Path, required=True)
    p.add_argument("--env-file", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--kit-root", type=Path, required=True)
    p.add_argument("--concurrency", type=int, default=6)
    p.add_argument("--seed", type=int, default=3202)
    args = p.parse_args()
    res = run_study(
        inventory_path=args.inventory,
        plan_path=args.plan,
        inputs_dir=args.inputs_dir,
        hist_root=args.hist_root,
        work_root=args.work_root,
        env_file=args.env_file,
        out_dir=args.out_dir,
        kit_root=args.kit_root,
        concurrency=args.concurrency,
        seed=args.seed,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
