"""Independent tests for the M3.2-R Test Data Producer, cold replay, and live driver."""

from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from rp_analyzer_agent.m32r.contracts import InvestigationContext

from rp_analyzer_quality.m32r.producer.build import DEFAULT_PRIVATE_OUT, DEFAULT_PUBLIC_OUT
from rp_analyzer_quality.m32r.producer.cold_replay import (
    business_fingerprint,
    verify_cold_replay,
)
from rp_analyzer_quality.m32r.producer.mcs_runner import (
    DEFAULT_MCS_ROOT,
    MCS_SHA,
    ManagedMcsInstance,
)
from rp_analyzer_quality.m32r.producer.render_logs import scan_visible_leaks
from rp_analyzer_quality.m32r.producer.scenarios import (
    confirmation_scenarios,
    public_dev_scenarios,
)

STUDY_TOOL = Path(
    "/Users/nick/.gemini/antigravity/brain/c6fd1e72-2001-436f-ab75-d98cd3105ee1"
    "/scratch/m32r-kit/tools/study.py"
)


def test_confirmation_inventory_has_16_events_32_inputs_and_exact_variant_quota() -> None:
    cases = confirmation_scenarios()
    assert len(cases) == 32
    assert len({c.case_id for c in cases}) == 32
    assert {c.event_id for c in cases} == {f"E{i:02d}" for i in range(1, 17)}
    assert Counter(c.variant for c in cases) == Counter(
        main=16, reword=4, remove=4, target=4, neighbor=4
    )
    assert all(not c.expect_pass for c in cases), "Every confirmation input must be a failed attempt"
    assert {"mcs_native", "synthetic_injection", "handcrafted_control"} <= {
        c.source_kind for c in cases
    }
    by_event = defaultdict(list)
    for case in cases:
        by_event[case.event_id].append(case.variant)
    assert all(len(v) == 2 and v.count("main") == 1 for v in by_event.values())


def test_public_dev_inventory_covers_all_required_themes() -> None:
    cases = {c.case_id: c for c in public_dev_scenarios()}
    required = {
        "dev-01-qty-mismatch",
        "dev-01-success-control",
        "dev-01-remove-mapping",
        "dev-01-remove-readback",
        "dev-02-wrong-expectation",
        "dev-03-multi-row-neighbor",
        "dev-04-reword-prose",
        "dev-05-bad-receiver-rev",
        "dev-06-expiry-conflict",
        "dev-07-ccd-regression",
        "dev-08-multipage-21",
        "dev-08-multipage-41",
    }
    assert required <= set(cases)
    assert cases["dev-01-success-control"].expect_pass is True
    assert all(not cases[k].expect_pass for k in required if k != "dev-01-success-control")


@pytest.mark.parametrize(
    "bad_token",
    [
        "main",
        "reword",
        "remove",
        "target",
        "neighbor",
        "E01",
        "E16",
        "I01A",
        "I16B",
        "J03",
        "J19",
        "dev-01",
        "R-D",
        "fault",
        "gold",
        "answer",
        "injected",
        "synthetic",
        "handcrafted",
        "mcs_native",
        "fixture",
        "run_ref",
    ],
)
def test_visible_leak_scanner_catches_prohibited_metadata_tokens(bad_token: str) -> None:
    payload = {
        "scenario": "Post-trade settlement verification",
        "fragments": [{"ref": "s1", "kind": "log", "text": f"Observed {bad_token} entry"}],
    }
    leaks = scan_visible_leaks(payload)
    assert leaks, f"Leak scanner missed prohibited token {bad_token!r}"


def test_visible_leak_scanner_accepts_clean_clearing_log() -> None:
    payload = {
        "scenario": "Post-trade futures transfer quantity check",
        "fragments": [
            {
                "ref": "s1",
                "kind": "log",
                "text": "08:05 Selected TR101:B rev 1 (BRK1 -> BRK2, 9 lots); status PENDING.",
            },
            {
                "ref": "s2",
                "kind": "assertion",
                "text": "10:11 Verification failed on TR101:B rev 2 (GU101): expected 9 lots, actual 11 lots.",
            },
        ],
    }
    assert scan_visible_leaks(payload) == []


def test_business_fingerprint_ignores_renaming_and_separates_real_topology() -> None:
    receipt_path = DEFAULT_PRIVATE_OUT / "first" / "receipts" / "E01.json"
    if not receipt_path.exists():
        pytest.skip("Run full build before verifying receipts")

    original = json.loads(receipt_path.read_bytes())
    renamed = deepcopy(original)
    renamed["run_ref"] = "renamed-run-999"
    renamed["instance_sha256"] = "0" * 64
    for cmd in renamed["commands"]:
        if cmd.get("op") == "trade":
            cmd["trade"] = "RENAMED_T"
        elif cmd.get("op") == "give":
            cmd["request"] = "RENAMED_G"
            cmd["leg"] = "RENAMED_T:B"
        elif cmd.get("op") == "take":
            cmd["request"] = "RENAMED_G"
    for snap in renamed["snapshots"].values():
        if "TR101" in snap.get("trades", {}):
            snap["trades"]["RENAMED_T"] = snap["trades"].pop("TR101")
        if "TR101:B" in snap.get("legs", {}):
            snap["legs"]["RENAMED_T:B"] = snap["legs"].pop("TR101:B")
        if "GU101" in snap.get("gives", {}):
            row = snap["gives"].pop("GU101")
            row["request"] = "RENAMED_G"
            row["leg"] = "RENAMED_T:B"
            snap["gives"]["RENAMED_G"] = row

    # Purely renaming IDs/run_ref/instance MUST NOT create a new business fingerprint.
    assert business_fingerprint(original) == business_fingerprint(renamed)

    # Different MCS operation topology (E02 split sell-leg) MUST produce a different fingerprint.
    e02 = json.loads((DEFAULT_PRIVATE_OUT / "first" / "receipts" / "E02.json").read_bytes())
    assert business_fingerprint(original) != business_fingerprint(e02)


def test_cold_replay_verifier_passes_and_catches_tampering(tmp_path: Path) -> None:
    first_dir = DEFAULT_PRIVATE_OUT / "first"
    cold_dir = DEFAULT_PRIVATE_OUT / "cold"
    if not (first_dir.exists() and cold_dir.exists()):
        pytest.skip("Run full build before running cold replay verification")

    report = verify_cold_replay(first_dir, cold_dir)
    assert report["status"] == "PASS"
    assert report["mcs_sha"] == MCS_SHA
    assert report["databases_verified"] == 2
    assert report["first_instance_sha256"] != report["cold_instance_sha256"]
    assert report["confirmation_events"] == 16
    assert report["confirmation_inputs"] == 32
    assert report["confirmation_unique_fingerprints"] == 16
    assert report["zero_overlap_dev"] is True
    assert report["zero_overlap_historical_m32"] is True
    assert report["zero_visible_leaks"] is True

    # Counterexample 1: reusing the same MCS database instance must be rejected.
    tampered_cold = tmp_path / "cold_same_db"
    shutil.copytree(cold_dir, tampered_cold)
    r_first = json.loads((first_dir / "receipts" / "E01.json").read_bytes())
    e01_cold_path = tampered_cold / "receipts" / "E01.json"
    r_cold = json.loads(e01_cold_path.read_bytes())
    r_cold["instance_sha256"] = r_first["instance_sha256"]
    e01_cold_path.write_text(json.dumps(r_cold), encoding="utf-8")
    with pytest.raises(ValueError, match="Database reused"):
        verify_cold_replay(first_dir, tampered_cold)

    # Counterexample 2: snapshot drift between first and cold must be rejected.
    tampered_drift = tmp_path / "cold_drift"
    shutil.copytree(cold_dir, tampered_drift)
    drift_path = tampered_drift / "receipts" / "E01.json"
    r_drift = json.loads(drift_path.read_bytes())
    r_drift["snapshots"]["1"]["at"] = "09:59:59"
    drift_path.write_text(json.dumps(r_drift), encoding="utf-8")
    with pytest.raises(ValueError, match="Cold replay state drift"):
        verify_cold_replay(first_dir, tampered_drift)


def test_frozen_outputs_match_study_plan_and_public_dev_contracts(tmp_path: Path) -> None:
    inv_csv = DEFAULT_PRIVATE_OUT / "inventory.csv"
    if not inv_csv.exists():
        pytest.skip("Run full build before validating exported packs")

    # 1. Official study.py plan accepts our inventory.csv cleanly (544 keys, 288 model slots).
    if STUDY_TOOL.exists():
        plan_out = tmp_path / "plan.csv"
        proc = subprocess.run(
            [sys.executable, "-B", str(STUDY_TOOL), "plan", "--inventory", str(inv_csv), "--output", str(plan_out)],
            capture_output=True,
            text=True,
            check=True,
        )
        summary = json.loads(proc.stdout)
        assert summary == {"keys": 544, "model_slots": 288}

    # 2. Public dev pack has all 12 valid InvestigationContext JSONs + manifest + executable drive.py.
    pub_manifest = json.loads((DEFAULT_PUBLIC_OUT / "manifest.json").read_text(encoding="utf-8"))
    assert pub_manifest["case_count"] == 12
    assert (DEFAULT_PUBLIC_OUT / "drive.py").is_file()
    for entry in pub_manifest["cases"]:
        case_path = DEFAULT_PUBLIC_OUT / entry["file"]
        ctx = InvestigationContext.model_validate_json(case_path.read_bytes())
        assert ctx.visible_digest() == entry["visible_sha256"]
        assert scan_visible_leaks(ctx.model_visible_payload()) == []
        if entry["case_id"] == "dev-08-multipage-21":
            assert len(ctx.fragments) == 21
            assert ctx.pages_read == [1, 2]
            assert ctx.fragments[-1].page == 2
            assert ctx.fragments[-1].kind == "assertion"
        elif entry["case_id"] == "dev-08-multipage-41":
            assert len(ctx.fragments) == 41
            assert ctx.pages_read == [1, 2, 3]
            assert ctx.fragments[-1].page == 3
            assert ctx.fragments[-1].kind == "assertion"

    # 3. Private provenance has complete pair diff table & no duplicate leaks in remove pairs.
    provenance = json.loads((DEFAULT_PRIVATE_OUT / "provenance.json").read_text(encoding="utf-8"))
    assert len(provenance["pair_diff_table"]) == 16
    assert provenance["confirmation_variant_counts"] == {
        "main": 16,
        "reword": 4,
        "remove": 4,
        "target": 4,
        "neighbor": 4,
    }
    for row in provenance["pair_diff_table"]:
        assert row["main_visible_sha256"] != row["variant_visible_sha256"]
        if row["pair_type"] == "reword":
            assert row["shared_mcs_tape"] is True
            assert row["main_assertion"] == row["variant_assertion"]
        elif row["pair_type"] == "remove":
            var_meta = provenance["confirmation_cases"][row["variant_input"]]
            assert var_meta["removal"] is not None
            raw_visible = (DEFAULT_PRIVATE_OUT / "first" / "inputs" / f"{row['variant_input']}.json").read_text(
                encoding="utf-8"
            ).lower()
            for forbidden in var_meta["removal"]["forbidden_substrings"]:
                assert forbidden.lower() not in raw_visible


def test_live_drive_py_four_step_cucumber_protocol_against_real_mcs(tmp_path: Path) -> None:
    """Verify lab/public_dev/drive.py runs all 4 Cucumber steps on real MCS 3e7fe9f."""
    drive_script = DEFAULT_PUBLIC_OUT / "drive.py"
    if not drive_script.exists():
        drive_script = Path(__file__).with_name("drive.py")
    mcs_python = DEFAULT_MCS_ROOT / ".venv" / "bin" / "python"
    if not mcs_python.exists():
        pytest.skip("MCS venv not present")

    with ManagedMcsInstance(mcs_root=DEFAULT_MCS_ROOT, port=18936, label="drive") as conn:
        env = {
            "PATH": "/usr/bin:/bin",
            "MCS_ROOT": str(conn.mcs_root),
            "MCS_HOME": str(conn.mcs_home),
            "MCS_PORT": "18936",
            "MCS_URL": conn.base_url,
            "NO_PROXY": "127.0.0.1,localhost",
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }

        def run_driver(case_name: str, receipt_name: str, control: bool = False) -> tuple[list[dict], dict]:
            receipt_file = tmp_path / receipt_name
            cmd = [str(mcs_python), "-B", str(drive_script), case_name, "--receipt", str(receipt_file)]
            if control:
                cmd.append("--control")
            proc = subprocess.run(
                cmd,
                input="next\nnext\nnext\nnext\n",
                env=env,
                capture_output=True,
                text=True,
                check=True,
            )
            lines = [json.loads(line) for line in proc.stdout.strip().splitlines()]
            assert len(lines) == 4
            return lines, json.loads(receipt_file.read_bytes())

        # 1. Complete 4-step Give-Up mismatch failure
        steps_fail, rcpt_fail = run_driver("GU_MISMATCH", "mismatch.json")
        assert steps_fail[3]["expected"] == "6"
        assert steps_fail[3]["actual"] == "7"
        assert steps_fail[3]["unit"] == "lots"
        assert "rev 2" in steps_fail[3]["fragments"][0]["text"]
        assert scan_visible_leaks({"fragments": rcpt_fail["fragments"]}) == []

        # 2. Evidence-removed variant of the same flow (mapping removed)
        steps_rem, rcpt_rem = run_driver("GU_REMOVED", "removed.json")
        assert steps_rem[3]["expected"] == "6"
        assert steps_rem[3]["actual"] == "7"
        assert "rev 2" not in steps_rem[3]["fragments"][0]["text"]
        assert "source T17:B" not in steps_rem[3]["fragments"][0]["text"]
        assert scan_visible_leaks({"fragments": rcpt_rem["fragments"]}) == []

        # 3. Passing control run on fresh run_ref
        steps_ctrl, rcpt_ctrl = run_driver("GU_MISMATCH", "control.json", control=True)
        assert steps_ctrl[3]["expected"] == "6"
        assert steps_ctrl[3]["actual"] == "6"
        assert rcpt_ctrl["run_ref"] != rcpt_fail["run_ref"]
        assert scan_visible_leaks({"fragments": rcpt_ctrl["fragments"]}) == []
