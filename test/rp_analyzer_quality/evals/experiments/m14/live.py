"""M1-CLOSE-02 only. The offline study and historical releases grant no live permission."""

import argparse
from collections import Counter
from contextlib import closing
import fcntl
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep

from ...isolated import isolated_command, preflight
from ...offline import LOCK, ROOT, digest, prepare_candidate
from ...runner import candidate_revision
from . import inputs, trials
from .__main__ import deny_network
from .admission import REFERENCE_SHA, strict_json
from .audit import summary
from .budget import PROFILES, study_root
from .canary_policy import private_file
from .live_score import evaluator_digest, sender_digest
from .sender import MockSender

HERE = Path(__file__).parent
STUDY = "M1-CLOSE-02"
RUN = "live-m1-close-02"
ORDER = trials.assignments("mock")  # Only the rotation is shared.
LIMITS = dict(seconds=30, actions=8, reads=16)
SENDER = ROOT / "labs/m1_closure/sender.py"


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ValueError(reason)


def append(path: Path, record: dict) -> None:
    with path.open("ab") as stream:
        stream.write(json.dumps(record, allow_nan=False, sort_keys=True).encode() + b"\n")
        stream.flush()
        os.fsync(stream.fileno())


def records(path: Path) -> list[dict]:
    if not path.exists():
        return []
    raw = path.read_bytes()
    require(not raw or raw.endswith(b"\n"), "interrupted write")
    return [strict_json(line) for line in raw.splitlines()]


def execution_plan(root: Path) -> dict:
    candidate = candidate_revision()
    hashes, wheels = {}, set()
    for field, label in (("baseline", "base"), ("mock", "mock")):
        folder = root / (label + "-m1-close-02")
        plan = strict_json((folder / "plan.json").read_bytes())
        require(plan["candidate"] == candidate and plan["mode"] == field
                and summary(folder)["status"] == "RECONCILED", "offline prerequisite")
        hashes[field] = digest(folder / "trials.jsonl")
        wheels.add(plan["wheel"])
    wheel, = wheels
    return dict(run=RUN, mode="live", suite=inputs.VERSION, candidate=candidate, wheel=wheel,
                lock=digest(LOCK), inputs=inputs.SHA256, reference=REFERENCE_SHA,
                seed=trials.ORDER_SEED, order=ORDER, order_sha256=trials.fingerprint(ORDER),
                study=STUDY, profiles=PROFILES, sdk="3.6.1", prompt="m14-v1", max_output=16384,
                sender=sender_digest(), evaluator=evaluator_digest(), executor="delivery-lead",
                research_exception=True, **LIMITS, **hashes)


def released(folder: Path, manifest: str) -> None:
    """Separate, exact-plan records from the reviewer and the authorized executor."""
    require(folder.name == RUN and digest(folder / "plan.json") == manifest, "unbound plan")
    common = dict(study=STUDY, manifest=manifest)
    for name in ("admission", "release"):
        path = folder / (name + ".json")
        private_file(path)
        decision = strict_json(path.read_bytes())
        if name == "admission":
            wins = decision["baseline"]
            require(type(wins) is int and 0 <= wins < 16, "NO_HEADROOM")
            expected = dict(**common, reviewer="m14_eval", admitted=True, baseline=wins)
        else:
            expected = dict(**common, executor="delivery-lead", run=RUN, owner_authorized=True)
        require(trials.fingerprint(decision) == trials.fingerprint(expected), "release mismatch")


def key_of(t: dict) -> tuple:
    return t["case_no"], t["rep"], t["arm"]


def same_investigation(actual: dict, admitted: dict) -> bool:
    # Physical calls are tuples before JSON persistence and arrays on disk.
    return (trials.fingerprint(actual["reads"]) == admitted["reads_sha256"]
            and all(actual.get(field) == admitted[field] for field in
                    ("view_sha256", "mapping", "core_sha256", "reads_sha256", "baseline")))


class Journal:
    """The exclusive lock covers recovery, fresh investigations, dispatch and durable display."""

    def __init__(self, folder: Path, manifest: str):
        self.folder, self.manifest = folder, manifest
        self.queue = list(ORDER)
        self.pending = None
        self.stopped = set()
        self.counts = {arm: Counter() for arm in ["A", *PROFILES]}
        self.outages = 0
        self.delay = 0
        self.lock = (folder / "reservations.jsonl").open("a")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.recover()
        except Exception:
            self.close()
            raise

    def close(self):
        self.lock.close()

    def recover(self) -> None:
        holds = iter(records(self.folder / "reservations.jsonl"))
        receipts = iter(records(self.folder / "receipts.jsonl"))
        for trial in records(self.folder / "trials.jsonl"):
            key = key_of(trial)
            require(self.queue and key == self.queue[0], "assignment drift")
            if key[2] != "A":
                hold = next(holds, {})
                receipt = next(receipts, {})
                require(hold.get("manifest") == self.manifest and hold.get("key") == list(key)
                        and hold["request_sha256"] == trial["proposal"]["request_sha256"]
                        and receipt == dict(key=list(key), proposal=trial["proposal"],
                                            transport=trial["transport"]), "uncertain delivery")
            self.advance(trial)
        require(next(holds, None) is None and next(receipts, None) is None, "pending dispatch")

    def reserve(self, key: tuple, proof: dict) -> None:
        require(self.pending is None and self.queue and self.queue[0] == key
                and key[2] in PROFILES, "unassigned or repeated key")
        append(self.folder / "reservations.jsonl", dict(key=key, manifest=self.manifest, **proof))
        self.pending = key

    def advance(self, trial: dict) -> None:
        key = key_of(trial)
        require(self.queue.pop(0) == key and trial["state"] == "completed", "incomplete trial")
        self.pending = None
        arm = key[2]
        counts = self.counts[arm]
        counts["terminal"] += 1
        if arm == "A":
            return
        p, network = trial["proposal"], trial["transport"]
        require(p["live_sends"] == 1 and p["mock_sends"] == 0, "unproven dispatch")
        http = network["http_status"]
        counts.update(sent=1, http=int(http is not None), valid=int(p["status"] == "OK" and
                      trial["navigation"]["reference"] == "passed"),
                      fallback=int(trial["navigation"]["origin"] == "fallback"))
        self.delay = network["retry_after"] or 0
        if p["status"] == "IDENTITY" or (http == 200 and p["returned_model"] != PROFILES[arm][0]):
            self.stopped.add(arm)
            self.queue = [k for k in self.queue if k[2] != arm]
        self.outages = self.outages + 1 if http in (502, 503, 504) or network["stage"] == "connection" else 0
        require(http not in (401, 403) and network["stage"] != "delivery_unknown"
                and self.outages < 3, "global dispatch stop")

    def progress(self) -> None:
        print(json.dumps({arm: dict(planned=48, **counts) for arm, counts in self.counts.items()}), flush=True)


def sender_command(python: Path, *, connected: bool) -> list[str]:
    files = [HERE / "provider.py", HERE / "canary_policy.py", SENDER, HERE / "live_sender.py"]
    program = "\n".join(f.read_text() for f in files)
    command = isolated_command(python, program + "\nserve(None)")
    if connected:
        home = Path(pwd.getpwuid(os.getuid()).pw_dir)
        source = json.dumps(str(home / ".codex/worktrees/dev/rp-analyzer-agent/.env.example"))
        require(command[2].count("(deny network*)") == 1, "sandbox mismatch")
        allow = f'(allow file-read* (literal {source})) (allow network-outbound (remote tcp "*:443"))'
        allow += ' (allow network-outbound (literal "/private/var/run/mDNSResponder"))'
        command[2] = command[2].replace("(deny network*)", allow)
        command[-1] = program + f"\nserve(Path({source}))"
    return command


class Sender:
    """No credential in this coordinator. Reserve the exact SDK wire before giving permission."""

    exchange = MockSender.exchange
    close = MockSender.close

    def __init__(self, python: Path, journal: Journal, admitted: dict, *, connected: bool = False):
        self.journal, self.admitted, self.connected = journal, admitted, connected
        if connected:
            released(journal.folder, journal.manifest)
        self.child = subprocess.Popen(sender_command(python, connected=connected), env={}, text=True,
                                      cwd=python.parent.parent, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL)
        try:
            require(self.exchange(None, monotonic() + 30) == "ready", "sender unavailable")
        except Exception:
            self.close()
            raise

    def submit(self, key: tuple, view: dict, deadline: float, permitted) -> dict:
        admitted = self.admitted[key]
        require(permitted() and trials.fingerprint(view) == admitted["view_sha256"], "view drift")
        wire = admitted["proposal"]
        proof = json.loads(self.exchange([key[2], view, deadline], deadline))
        require(set(proof) == {"request_sha256", "config_sha256", "view_sha256", "wire_bytes"}
                and proof["view_sha256"] == admitted["view_sha256"]
                and proof["request_sha256"] == wire["request_sha256"]
                and proof["config_sha256"] == wire["config_sha256"], "wire drift")
        book = self.journal
        if self.connected:
            released(book.folder, book.manifest)
        require(permitted() and monotonic() < deadline, "revoked before reservation")
        book.reserve(key, proof)
        require(permitted() and monotonic() < deadline, "revoked before dispatch")
        reply = json.loads(self.exchange({"permit": proof["request_sha256"]}, deadline))
        append(book.folder / "receipts.jsonl", dict(key=key, **reply))
        self.transport = reply["transport"]
        return reply["proposal"]


def investigate(python: Path, plan: dict, rows: dict, admitted: dict, book: Journal) -> None:
    identity = {name: plan[name] for name in ("candidate", "run", "mode", "suite")}
    with closing(Sender(python, book, admitted, connected=True)) as sender:
        while book.queue:
            if book.delay:
                sleep(book.delay)
                book.delay = 0
            key = book.queue[0]
            case, rep, arm = key
            released(book.folder, book.manifest)
            investigation = trials.investigate_once(python, rows[case], key)
            record, source, view, _, _ = investigation
            require(view is not None and source.limits == LIMITS and source.authorized()
                    and same_investigation(record, admitted[key]), "unauthorized or changed evidence")
            sender.transport = None
            trial = trials.recommend(key, investigation, sender)
            trial.update(**identity, case_no=case, rep=rep, arm=arm, transport=sender.transport)
            append(book.folder / "trials.jsonl", trial)
            book.advance(trial)
            if len(book.queue) % 10 == 0:
                book.progress()


def main() -> None:
    sys.addaudithook(deny_network)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "execute"])
    parser.add_argument("--manifest")
    args = parser.parse_args()
    root = study_root()
    folder = root / RUN
    rows = {row["case_no"]: row for row in inputs.load(root / "inputs.json")}
    plan = execution_plan(root)
    if args.action == "prepare":
        folder.mkdir(mode=0o700, exist_ok=False)
        append(folder / "plan.json", plan)
        print(digest(folder / "plan.json"))
        return
    released(folder, args.manifest)
    require((folder / "plan.json").read_bytes() == (json.dumps(plan, sort_keys=True) + "\n").encode(),
            "manifest drift")
    path = root / "mock-m1-close-02/trials.jsonl"
    admitted = {key_of(row): row for row in records(path)}
    require(digest(path) == plan["mock"] and list(admitted) == ORDER, "mock binding")
    with closing(Journal(folder, args.manifest)) as book, TemporaryDirectory() as scratch:
        require(book.queue, "already consumed")
        python, wheel = prepare_candidate(Path(scratch).resolve())
        require(wheel == plan["wheel"] and execution_plan(root) == plan, "build drift")
        preflight(python, HERE / "live_score.py")
        investigate(python, plan, rows, admitted, book)
        require(not book.stopped and execution_plan(root) == plan, "incomplete or changed study")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # No provider data, local paths or error payloads in diagnostics.
        line = error.__traceback__
        while line.tb_next and line.tb_next.tb_frame.f_code.co_filename == __file__:
            line = line.tb_next
        raise SystemExit(f"STOP {type(error).__name__} at live.py line {line.tb_lineno}")
