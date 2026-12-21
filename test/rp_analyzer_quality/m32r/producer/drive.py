"""Standalone 4-step Ruby/Cucumber live RP driver for M3.2-R public dev failures.

Compatible with ``test/rp_analyzer_quality/m32/rp/features/step_definitions/clearing_steps.rb``:
reads four newline-delimited ``next`` commands from stdin, advances a real MCS
3e7fe9fe614fe2e626ae763e67066646aaaccd67 run one step at a time (Novation ->
Give-Up -> Take-Up -> Result Check), emits JSON fragments to stdout, and writes
a private MCS execution receipt to ``--receipt``.

Uses only the Python standard library + ``requests`` + pinned MCS ``client.py``,
so it runs cleanly under ``$MCS_ROOT/.venv/bin/python`` with zero extra deps.
"""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

import requests

MCS_SHA = "3e7fe9fe614fe2e626ae763e67066646aaaccd67"
DEFAULT_PORT = "18935"


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value: Any) -> str:
    return sha256(canonical_bytes(value)).hexdigest()


def verify_running_mcs() -> tuple[Any, str]:
    """Validate pinned MCS checkout, private 0700 MCS_HOME, and live /health/ready."""
    root = Path(os.environ["MCS_ROOT"]).resolve()
    home = Path(os.environ["MCS_HOME"]).resolve()
    port = os.environ.get("MCS_PORT", DEFAULT_PORT)
    url = os.environ.get("MCS_URL", f"http://127.0.0.1:{port}")

    if home.stat().st_mode & 0o077:
        raise ValueError("MCS_HOME must have 0700 permissions")
    if not url.startswith("http://127.0.0.1:"):
        raise ValueError("Refusing non-loopback MCS_URL")

    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain"], cwd=root, text=True).strip()
    if head != MCS_SHA or dirty:
        raise ValueError("Expected clean pinned MCS checkout at " + MCS_SHA)

    expected_instance = (home / "instance").read_text(encoding="utf-8").strip()
    with requests.Session() as http:
        http.trust_env = False
        resp = http.get(url + "/health/ready", timeout=5, allow_redirects=False)
        if resp.status_code != 200 or resp.json().get("instance") != expected_instance:
            raise RuntimeError("Running MCS instance mismatch")

    os.environ["MCS_URL"] = url
    sys.path.insert(0, str(root))
    from client import Client

    return Client, digest(expected_instance)


def _base_give_up_commands() -> tuple[list[dict[str, Any]], list[int]]:
    """Real MCS 4-step Give-Up command tape and 1-based step stop indices."""
    commands: list[dict[str, Any]] = [
        {
            "op": "init",
            "day": "2026-09-11",
            "calendar": {"days": ["2026-09-11", "2026-09-14", "2026-09-15"], "holidays": [], "half_days": []},
            "policy": {"timezone": "Asia/Hong_Kong", "platform": "DCASS"},
        },
        {"op": "account", "account": "A", "participant": "A", "purpose": "HOUSE"},
        {"op": "account", "account": "B", "participant": "B", "purpose": "HOUSE"},
        {"op": "account", "account": "D", "participant": "D", "purpose": "HOUSE"},
        {"op": "series", "series": "SIM-IF", "route": "IF", "expiry": "2026-10-29", "multiplier": "50"},
        {"op": "clock", "at": "08:01:00"},
        {"op": "trade", "trade": "T17", "series": "SIM-IF", "buyer": "A", "seller": "D", "lots": 6, "price": "125"},
        {"op": "clock", "at": "08:05:00"},
        {"op": "give", "request": "G1", "leg": "T17:B", "to": "B"},
        {"op": "clock", "at": "09:12:00"},
        {"op": "take", "request": "G1", "accept": True},
    ]
    # Stops: Step 1 Novation (7), Step 2 Give-Up (9), Step 3 Take-Up (11), Step 4 Result Check (11 reread)
    return [dict(cmd, key=str(i)) for i, cmd in enumerate(commands, start=1)], [7, 9, 11, 11]


CASES = {
    "GU_MISMATCH": {
        "source_kind": "synthetic_injection",
        "remove_mapping": False,
        "injected_lots": 7,
        "expected_lots": 6,
    },
    "GU_REMOVED": {
        "source_kind": "synthetic_injection",
        "remove_mapping": True,
        "injected_lots": 7,
        "expected_lots": 6,
    },
    "GU_EXPECTATION": {
        "source_kind": "mcs_native",
        "remove_mapping": False,
        "injected_lots": None,
        "expected_lots": 5,
    },
}


class LiveDriver:
    """Drives one fresh MCS run over four interactive Cucumber steps."""

    def __init__(self, case_name: str, control: bool) -> None:
        if case_name not in CASES:
            raise ValueError(f"Unsupported case {case_name}; choose from {sorted(CASES)}")
        self.case_name = case_name
        self.spec = CASES[case_name]
        self.control = control
        client_cls, instance_sha = verify_running_mcs()
        self.commands, self.stops = _base_give_up_commands()
        self.client = client_cls()
        self.receipt: dict[str, Any] = {
            "case_name": case_name,
            "control": control,
            "source_kind": "mcs_native" if control else self.spec["source_kind"],
            "mcs_sha": MCS_SHA,
            "instance_sha256": instance_sha,
            "run_ref": self.client.run,
            "source_group": digest(self.commands),
            "commands": self.commands,
            "responses": [],
            "snapshots": {},
            "fragments": [],
        }

    def _advance(self, until: int) -> dict[str, Any]:
        for cmd in self.commands[len(self.receipt["responses"]) : until]:
            ack = self.client.send(cmd)
            self.receipt["responses"].append(ack)
            seq = len(self.receipt["responses"])
            if not ack.get("ok") or ack.get("seq") != seq or ack.get("code") != "OK":
                raise RuntimeError(f"MCS command {seq} rejected: {ack}")
            snap = self.client.state(seq)
            if snap.get("seq") != seq or snap.get("key") != cmd["key"]:
                raise RuntimeError(f"MCS snapshot drift at seq={seq}")
            self.receipt["snapshots"][str(seq)] = snap
        return self.receipt["snapshots"][str(until)]

    def _emit(self, texts: list[str]) -> list[dict[str, str]]:
        out: list[dict[str, str]] = []
        base = len(self.receipt["fragments"])
        for offset, text in enumerate(texts, start=1):
            frag = {"ref": f"s{base + offset}", "text": text}
            self.receipt["fragments"].append(frag)
            out.append(frag)
        return out

    def step(self, number: int) -> dict[str, Any]:
        state = self._advance(self.stops[number - 1])
        if number == 1:
            leg_b = state["legs"]["T17:B"]
            leg_s = state["legs"]["T17:S"]
            table = (
                "trade | leg | rev | account | series | side | lots | price\n"
                f"T17 | T17:B | 1 | {leg_b['account']} | {leg_b['series']} | BUY | {leg_b['lots']} | {leg_b['price']}\n"
                f"T17 | T17:S | 1 | {leg_s['account']} | {leg_s['series']} | SELL | {leg_s['lots']} | {leg_s['price']}"
            )
            frags = self._emit(
                [
                    f"Business date {state['day']} (HKT), HKCC IF series SIM-IF, contract expiry 2026-10-29, multiplier 50.",
                    "08:01 Novation trade T17: buyer A, seller D, series SIM-IF, 6 lots at 125 points.",
                    f"08:01 Returned clearing trades:\n{table}",
                ]
            )
            return {"fragments": frags}

        if number == 2:
            give_row = state["gives"]["G1"]
            req_json = json.dumps(
                {"request": "G1", "trade": "T17", "leg": "T17:B", "rev": 1, "from": "A", "to": "B", "lots": 6},
                ensure_ascii=False,
            )
            exp_note = (
                " Test configuration table sets expected lots=5 lots (source leg T17:B rev 1 holds 6 lots)."
                if self.case_name == "GU_EXPECTATION" and not self.control
                else " Expected lots from source leg T17:B rev 1: 6 lots."
            )
            frags = self._emit(
                [
                    f"08:05 Selected T17:B rev 1 (A -> B, whole leg 6 lots).{exp_note}\nGive-Up request {req_json}",
                    f"08:05 Give-Up response G1 accepted for processing, status {give_row['status']} (receiver decision not yet received).",
                ]
            )
            return {"fragments": frags}

        if number == 3:
            give_row = state["gives"]["G1"]
            rcpt_json = json.dumps(
                {"request": "G1", "receiver": give_row["to"], "status": give_row["status"]},
                ensure_ascii=False,
            )
            frags = self._emit(
                [
                    f"09:12 Take-Up instruction for G1: receiver {give_row['to']} submitted ACCEPT.",
                    f"09:12 GIVE_RECEIPT {rcpt_json}",
                ]
            )
            return {"fragments": frags}

        if number == 4:
            reread = self.client.state(self.stops[2])
            if reread != state:
                raise RuntimeError("MCS reread snapshot drifted")
            history = self.client.history()
            if [h["command"] for h in history] != self.commands:
                raise RuntimeError("MCS command history drift")
            self.receipt["history_count"] = len(history)

            leg = reread["legs"]["T17:B"]
            mcs_lots = int(leg["lots"])
            observed_lots = mcs_lots if (self.control or self.spec["injected_lots"] is None) else int(self.spec["injected_lots"])
            expected_lots = observed_lots if self.control else int(self.spec["expected_lots"])
            verdict = "passed" if expected_lots == observed_lots else "failed"

            if self.spec["remove_mapping"]:
                texts = [
                    f"10:10 Clearing query returned 1 row: account {leg['account']} | series {leg['series']} | BUY | {observed_lots} lots | {leg['price']} points.",
                    f"10:11 Quantity assertion {verdict}: expected {expected_lots} lots, actual {observed_lots} lots.",
                ]
            else:
                origin = (
                    "test case input parameter"
                    if self.case_name == "GU_EXPECTATION" and not self.control
                    else "source leg T17:B rev 1"
                )
                texts = [
                    (
                        "10:10 Query G1 result (scope: SIM-IF clearing legs), returned 1 row(s):\n"
                        f"request G1 | source T17:B rev 1 -> result T17:B rev {leg.get('revision', 2)} "
                        f"| give_status ACCEPTED | account {leg['account']} | series {leg['series']} "
                        f"| BUY | {observed_lots} lots | {leg['price']} points"
                    ),
                    (
                        f"10:11 Verification {verdict} on T17:B rev {leg.get('revision', 2)} (G1): "
                        f"field lots expected {expected_lots} lots (from {origin}), actual {observed_lots} lots."
                    ),
                ]
            frags = self._emit(texts)
            self.receipt["assertion"] = {
                "expected": str(expected_lots),
                "actual": str(observed_lots),
                "mcs_actual": str(mcs_lots),
                "unit": "lots",
            }
            return {
                "fragments": frags,
                "expected": str(expected_lots),
                "actual": str(observed_lots),
                "unit": "lots",
                "run_ref": self.client.run,
                "revision": str(reread["revision"]),
            }

        raise ValueError(f"Unsupported step {number}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=sorted(CASES))
    parser.add_argument("--receipt", required=True, type=Path)
    parser.add_argument("--control", action="store_true")
    args = parser.parse_args(argv)
    os.umask(0o077)
    with args.receipt.open("xb") as handle:
        driver = LiveDriver(args.case, args.control)
        try:
            for step_num in (1, 2, 3, 4):
                line = input().strip()
                if line != "next":
                    raise ValueError(f"Expected 'next', received {line!r}")
                print(json.dumps(driver.step(step_num), ensure_ascii=False), flush=True)
        finally:
            handle.write(canonical_bytes(driver.receipt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
