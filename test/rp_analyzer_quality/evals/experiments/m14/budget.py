"""One run namespace per repository. Retain every reservation, including unknown delivery."""

from collections import Counter
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
from threading import Lock


PROFILES = {
    "B1": ("gemini-3.8-flash", "LOW"),
    "B2": ("gemini-3.8-flash", "MEDIUM"),
    "B3": ("gemini-3.8-flash", "HIGH"),
    "B4": ("gemini-3.5-flash-lite", "MINIMAL"),
}
# Nano-USD per token. Reserve the entire output allowance, including thinking, once.
CEILING = 12_000_000_000
PLANNED_INPUT = 4096
MAX_OUTPUT = 16384


def full_reservation(arm: str) -> int:
    if arm not in PROFILES:
        raise ValueError("unknown arm")
    prompt, output = (300, 2500) if arm == "B4" else (750, 3750)
    return PLANNED_INPUT * prompt + MAX_OUTPUT * output


def study_root() -> Path:
    """One public study directory across linked checkouts, regardless of HEAD."""
    common = subprocess.check_output(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], text=True,
    ).strip()
    anchor = Path(common).resolve(strict=True)
    if not (anchor / "objects").is_dir():
        raise ValueError("shared Git directory unavailable")
    return anchor / "rp-analyzer" / "m14-public"


def run_path(name: str) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", name):
        raise ValueError("invalid run identifier")
    return study_root() / name


def require_mock(mode: str) -> None:
    if mode != "mock":
        raise PermissionError("LIVE_NOT_RUN: no approved sender or budget")


def valid_key(case: int, rep: int, arm: str) -> bool:
    return (type(case) is int and 1 <= case <= 16 and type(rep) is int and 1 <= rep <= 3
            and arm in PROFILES)


class Reservations:
    """Serialize one sender across threads. A second process cannot claim an active book."""

    def __init__(self, folder: Path, mode: str, *, ceiling: int = CEILING):
        require_mock(mode)
        self.ceiling = min(ceiling, CEILING)
        self.sender = Lock()
        self.file = (folder / "reservations.jsonl").open("a+", encoding="ascii")
        try:
            fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.keys: set[tuple] = set()
            self.counts = Counter()
            self.held = 0
            self.stopped: set[str] = set()
            self.pending = folder / "pending-send"
            self.stops = folder / "stops.jsonl"
            self.file.seek(0)
            for line in self.file:
                case, rep, arm, cost = json.loads(line)
                if not line.endswith("\n") or cost != full_reservation(arm):
                    raise ValueError("ambiguous reservation")
                self._charge(case, rep, arm)
            if self.stops.exists():
                for line in self.stops.read_text().splitlines():
                    if line not in PROFILES:
                        raise ValueError("invalid stop record")
                    self.stopped.add(line)
            if self.pending.exists():
                self.stopped.update(PROFILES)
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        self.file.close()

    def _charge(self, case: int, rep: int, arm: str) -> None:
        key = (case, rep, arm)
        if not valid_key(*key) or key in self.keys or arm in self.stopped:
            raise PermissionError("unassigned, stopped or already charged")
        if (self.counts[arm] >= 48 or len(self.keys) >= 192
                or self.held + full_reservation(arm) > self.ceiling):
            raise PermissionError("reservation exceeds limit")
        self.held += full_reservation(arm)
        self.keys.add(key)
        self.counts[arm] += 1

    def reserve(self, case: int, rep: int, arm: str) -> None:
        """Call under sender lock. No release on timeout, malformed usage or crash."""
        self._charge(case, rep, arm)
        record = [case, rep, arm, full_reservation(arm)]
        try:
            self.file.write(json.dumps(record) + "\n")
            self.file.flush()
            os.fsync(self.file.fileno())
        except OSError:
            self.stopped.update(PROFILES)
            raise

    def dispatching(self) -> None:
        """A crash before the receipt reaches us leaves a global hold."""
        with self.pending.open("x") as marker:
            marker.write("unconfirmed\n")
            marker.flush()
            os.fsync(marker.fileno())

    def received(self, stop: tuple[str, ...] = ()) -> None:
        """Finish a dispatch only after durable stop decisions have been recorded."""
        if stop:
            self.stopped.update(stop)
            with self.stops.open("a") as log:
                for arm in stop:
                    log.write(arm + "\n")
                log.flush()
                os.fsync(log.fileno())
        self.pending.unlink()
