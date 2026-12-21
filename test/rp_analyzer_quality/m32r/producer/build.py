"""Build M3.2-R public dev pack and private unseen confirmation pack with cold-start replay.

Drives real pinned MCS 3e7fe9fe614fe2e626ae763e67066646aaaccd67 from two completely
independent empty PostgreSQL databases (`first` and `cold`), verifies 100% deterministic
business-state and visible-input reproducibility, scans for zero metadata/answer leaks,
and writes:
  - Public dev & control pack -> `--public-out` (default `$RUN/lab/public_dev`)
  - Private unseen confirmation pack + cold replay receipts -> `--private-out` (default `$RUN/private/producer`)
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import asdict
import json
import os
from pathlib import Path
import shutil
from typing import Any

from .cold_replay import INVENTORY_COLUMNS, business_fingerprint, verify_cold_replay
from .mcs_runner import (
    DEFAULT_MCS_PORT,
    DEFAULT_MCS_ROOT,
    MCS_SHA,
    ManagedMcsInstance,
    canonical_json_bytes,
    canonical_sha256,
    execute_command_tape,
)
from .render_logs import RenderedArtifact, render_scenario
from .scenarios import ScenarioCase, confirmation_scenarios, public_dev_scenarios

DEFAULT_PUBLIC_OUT = Path("/Users/nick/rpa-m32r.Cy2dWPRX/lab/public_dev")
DEFAULT_PRIVATE_OUT = Path("/Users/nick/rpa-m32r.Cy2dWPRX/private/producer")


def _write_json(path: Path, payload: Any, *, pretty: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if pretty:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    else:
        path.write_bytes(canonical_json_bytes(payload))


def _execute_split_once(
    out_dir: Path,
    dev_cases: list[ScenarioCase],
    confirm_cases: list[ScenarioCase],
    *,
    mcs_root: Path,
    port: int,
    label: str,
) -> tuple[dict[str, dict[str, Any]], dict[str, RenderedArtifact], dict[str, RenderedArtifact]]:
    """Run all dev and confirmation tapes against one fresh empty MCS instance."""
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, mode=0o700)
    for sub in ("inputs", "receipts", "dev_inputs", "dev_receipts"):
        (out_dir / sub).mkdir(mode=0o700)

    receipts_by_tape: dict[str, dict[str, Any]] = {}
    dev_rendered: dict[str, RenderedArtifact] = {}
    confirm_rendered: dict[str, RenderedArtifact] = {}

    with ManagedMcsInstance(mcs_root=mcs_root, port=port, label=label) as conn:
        # Execute every unique dev tape once
        for case in dev_cases:
            if case.tape_id not in receipts_by_tape:
                receipt = execute_command_tape(conn, case.tape_id, case.commands)
                receipts_by_tape[case.tape_id] = receipt
                _write_json(out_dir / "dev_receipts" / f"{case.tape_id}.json", receipt)

            rendered = render_scenario(case, receipts_by_tape[case.tape_id])
            dev_rendered[case.case_id] = rendered
            _write_json(out_dir / "dev_inputs" / f"{case.case_id}.json", rendered.context.model_dump(mode="json"))

        # Execute every unique confirmation tape once
        inventory_rows: list[dict[str, str]] = []
        for case in confirm_cases:
            if case.tape_id not in receipts_by_tape:
                receipt = execute_command_tape(conn, case.tape_id, case.commands)
                receipts_by_tape[case.tape_id] = receipt
                _write_json(out_dir / "receipts" / f"{case.tape_id}.json", receipt)

            rendered = render_scenario(case, receipts_by_tape[case.tape_id])
            confirm_rendered[case.case_id] = rendered
            _write_json(out_dir / "inputs" / f"{case.case_id}.json", rendered.context.model_dump(mode="json"))
            inventory_rows.append(
                {
                    "event": case.event_id,
                    "input": case.case_id,
                    "variant": case.variant,
                    "visible_sha256": rendered.visible_sha256,
                }
            )

    inventory_rows.sort(key=lambda r: (r["event"], r["input"]))
    with (out_dir / "inventory.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=INVENTORY_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(inventory_rows)

    return receipts_by_tape, dev_rendered, confirm_rendered


def _build_provenance_payload(
    dev_cases: list[ScenarioCase],
    confirm_cases: list[ScenarioCase],
    receipts: dict[str, dict[str, Any]],
    dev_rendered: dict[str, RenderedArtifact],
    confirm_rendered: dict[str, RenderedArtifact],
) -> dict[str, Any]:
    """Assemble private provenance map, real MCS snapshot summaries, and pair diff tables."""

    def _case_entry(case: ScenarioCase, rendered: RenderedArtifact) -> dict[str, Any]:
        receipt = receipts[case.tape_id]
        return {
            "case_id": case.case_id,
            "event_id": case.event_id,
            "variant": case.variant,
            "split": case.split,
            "source_kind": case.source_kind,
            "tape_id": case.tape_id,
            "visible_sha256": rendered.visible_sha256,
            "business_fingerprint": business_fingerprint(receipt),
            "command_source_group": receipt["source_group"],
            "command_count": len(receipt["commands"]),
            "render_style": case.render_style,
            "focus_request": case.focus_request,
            "focus_leg": case.focus_leg,
            "expectation": asdict(case.expectation),
            "injection": asdict(case.injection) if case.injection else None,
            "removal": asdict(case.removal) if case.removal else None,
            "expect_pass": case.expect_pass,
            "assertion_summary": rendered.assertion_summary,
            "mcs_ground_truth": rendered.mcs_ground_truth,
            "source_trace": rendered.source_trace,
            "pair_diff_summary": case.pair_diff_summary,
        }

    # Build explicit per-event pair diff tables for the Evaluator
    by_event: dict[str, list[ScenarioCase]] = defaultdict(list)
    for case in confirm_cases:
        by_event[case.event_id].append(case)

    pair_diff_table: list[dict[str, Any]] = []
    for event_id in sorted(by_event):
        pair = by_event[event_id]
        main_case = next(c for c in pair if c.variant == "main")
        var_case = next(c for c in pair if c.variant != "main")
        main_ren = confirm_rendered[main_case.case_id]
        var_ren = confirm_rendered[var_case.case_id]
        pair_diff_table.append(
            {
                "event": event_id,
                "pair_type": var_case.variant,
                "main_input": main_case.case_id,
                "variant_input": var_case.case_id,
                "main_source_kind": main_case.source_kind,
                "variant_source_kind": var_case.source_kind,
                "main_visible_sha256": main_ren.visible_sha256,
                "variant_visible_sha256": var_ren.visible_sha256,
                "shared_mcs_tape": main_case.tape_id == var_case.tape_id,
                "main_fragments": len(main_ren.context.fragments),
                "variant_fragments": len(var_ren.context.fragments),
                "main_assertion": main_ren.assertion_summary,
                "variant_assertion": var_ren.assertion_summary,
                "diff_summary": var_case.pair_diff_summary,
            }
        )

    return {
        "mcs_sha": MCS_SHA,
        "confirmation_source_kind_counts": dict(Counter(c.source_kind for c in confirm_cases)),
        "dev_source_kind_counts": dict(Counter(c.source_kind for c in dev_cases)),
        "confirmation_variant_counts": dict(Counter(c.variant for c in confirm_cases)),
        "pair_diff_table": pair_diff_table,
        "confirmation_cases": {c.case_id: _case_entry(c, confirm_rendered[c.case_id]) for c in confirm_cases},
        "public_dev_cases": {c.case_id: _case_entry(c, dev_rendered[c.case_id]) for c in dev_cases},
    }


def build_all(
    *,
    mcs_root: Path = DEFAULT_MCS_ROOT,
    port: int = DEFAULT_MCS_PORT,
    public_out: Path = DEFAULT_PUBLIC_OUT,
    private_out: Path = DEFAULT_PRIVATE_OUT,
) -> dict[str, Any]:
    """Execute full first + cold build, verify cold-start replay, and export packs."""
    os.umask(0o077)
    dev_cases = public_dev_scenarios()
    confirm_cases = confirmation_scenarios()

    private_out.mkdir(parents=True, exist_ok=True)
    os.chmod(private_out, 0o700)

    first_dir = private_out / "first"
    cold_dir = private_out / "cold"

    receipts_first, dev_rendered, confirm_rendered = _execute_split_once(
        first_dir,
        dev_cases,
        confirm_cases,
        mcs_root=mcs_root,
        port=port,
        label="first",
    )
    _execute_split_once(
        cold_dir,
        dev_cases,
        confirm_cases,
        mcs_root=mcs_root,
        port=port,
        label="cold",
    )

    replay_report = verify_cold_replay(first_dir, cold_dir)

    # Export private confirmation pack top-level artifacts (Evaluator ONLY)
    shutil.copyfile(first_dir / "inventory.csv", private_out / "inventory.csv")
    _write_json(private_out / "cold_replay_report.json", replay_report, pretty=True)

    provenance = _build_provenance_payload(
        dev_cases, confirm_cases, receipts_first, dev_rendered, confirm_rendered
    )
    _write_json(private_out / "provenance.json", provenance, pretty=True)

    private_manifest = {
        "study_id": "m32r-20261221",
        "mcs_sha": MCS_SHA,
        "inventory_csv": str(private_out / "inventory.csv"),
        "inventory_sha256": replay_report["inventory_sha256"],
        "events": 16,
        "inputs": 32,
        "variant_counts": dict(Counter(c.variant for c in confirm_cases)),
        "source_kind_counts": dict(Counter(c.source_kind for c in confirm_cases)),
        "cold_replay_status": replay_report["status"],
        "inputs_dir_first": str(first_dir / "inputs"),
        "inputs_dir_cold": str(cold_dir / "inputs"),
        "entries": [
            {
                "event": c.event_id,
                "input": c.case_id,
                "variant": c.variant,
                "source_kind": c.source_kind,
                "visible_sha256": confirm_rendered[c.case_id].visible_sha256,
            }
            for c in sorted(confirm_cases, key=lambda x: (x.event_id, x.case_id))
        ],
    }
    _write_json(private_out / "manifest.json", private_manifest, pretty=True)

    # Export public dev & control pack (visible to Impl / Head)
    public_out.mkdir(parents=True, exist_ok=True)
    cases_dir = public_out / "cases"
    if cases_dir.exists():
        shutil.rmtree(cases_dir)
    cases_dir.mkdir(parents=True, exist_ok=True)

    public_entries: list[dict[str, Any]] = []
    for case in dev_cases:
        rendered = dev_rendered[case.case_id]
        case_file = cases_dir / f"{case.case_id}.json"
        _write_json(case_file, rendered.context.model_dump(mode="json"), pretty=True)
        public_entries.append(
            {
                "case_id": case.case_id,
                "event_id": case.event_id,
                "source_kind": case.source_kind,
                "render_style": case.render_style,
                "expect_pass": case.expect_pass,
                "fragments_count": len(rendered.context.fragments),
                "pages_read": list(rendered.context.pages_read),
                "visible_sha256": rendered.visible_sha256,
                "file": f"cases/{case.case_id}.json",
                "summary": case.summary,
            }
        )

    drive_src = Path(__file__).with_name("drive.py")
    drive_dst = public_out / "drive.py"
    shutil.copyfile(drive_src, drive_dst)
    os.chmod(drive_dst, 0o755)

    public_manifest = {
        "study_id": "m32r-20261221",
        "mcs_sha": MCS_SHA,
        "note": "Public development & control pack ONLY. Strictly disjoint from unseen confirmation events.",
        "case_count": len(public_entries),
        "source_kind_counts": dict(Counter(c.source_kind for c in dev_cases)),
        "drive_script": "drive.py",
        "drive_cases": ["GU_MISMATCH", "GU_REMOVED", "GU_EXPECTATION"],
        "cases": public_entries,
    }
    _write_json(public_out / "manifest.json", public_manifest, pretty=True)

    return {
        "replay_report": replay_report,
        "public_manifest": public_manifest,
        "private_manifest": private_manifest,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mcs-root", type=Path, default=DEFAULT_MCS_ROOT)
    parser.add_argument("--port", type=int, default=DEFAULT_MCS_PORT)
    parser.add_argument("--public-out", type=Path, default=DEFAULT_PUBLIC_OUT)
    parser.add_argument("--private-out", type=Path, default=DEFAULT_PRIVATE_OUT)
    args = parser.parse_args(argv)

    summary = build_all(
        mcs_root=args.mcs_root,
        port=args.port,
        public_out=args.public_out,
        private_out=args.private_out,
    )
    print(json.dumps(summary["replay_report"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
