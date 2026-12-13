"""Guarded transport and journal. The offline study and historical releases grant no live permission."""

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


def execution_plan(root: Path, *, series: str = 'm1-close-02') -> dict:
    candidate = candidate_revision()
    hashes, wheels = {}, set()
    for field, label in (("baseline", "base"), ("mock", "mock")):
        folder = root / (label + "-" + series)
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


def released(folder: Path, manifest: str, *, run: str = RUN, study: str = STUDY) -> None:
    """Separate, exact-plan records from the reviewer and the authorized executor."""
    require(folder.name == run and digest(folder / "plan.json") == manifest, "unbound plan")
    common = dict(study=study, manifest=manifest)
    for name in ("admission", "release"):
        path = folder / (name + ".json")
        private_file(path)
        decision = strict_json(path.read_bytes())
        if name == "admission":
            wins = decision["baseline"]
            require(type(wins) is int and 0 <= wins < 16, "NO_HEADROOM")
            expected = dict(**common, reviewer="m14_eval", admitted=True, baseline=wins)
        else:
            expected = dict(**common, executor="delivery-lead", run=run, owner_authorized=True)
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

    def __init__(self, folder: Path, manifest: str, *, suffix: list | None = None, dry: bool = False):
        self.folder, self.manifest = folder, manifest
        self.suffix = suffix is not None
        self.dry = dry
        self.queue = list(ORDER if suffix is None else suffix)
        self.planned = Counter(k[2] for k in self.queue)
        self.started, self.permitted = set(), set()
        self.stop_reason = None
        self.pending = None
        self.stopped = set()
        self.counts = {arm: Counter() for arm in ["A", *PROFILES]}
        self.outages = 0
        self.delay = 0
        reservation = folder / "reservations.jsonl"
        self.lock = reservation.open("rb" if reservation.exists() else "a")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.recover()
        except Exception:
            self.close()
            raise

    def close(self):
        self.lock.close()

    def halt(self, reason: str) -> None:
        """Keep the first delivery stop. An authorized fallback does not lift it."""
        if self.stop_reason is None:
            self.stop_reason = reason
        self.stopped.update(PROFILES)
        self.queue.clear()

    def start(self, key: tuple) -> None:
        require(self.queue and key == self.queue[0] and key not in self.started, "duplicate start")
        append(self.folder / "starts.jsonl", dict(key=key, manifest=self.manifest))
        self.started.add(key)

    def record_permit(self, key: tuple, request: str) -> None:
        require(self.pending == key and key not in self.permitted, "duplicate permit")
        append(self.folder / "permits.jsonl", dict(key=key, manifest=self.manifest, request_sha256=request))
        self.permitted.add(key)

    def record_unsent(self, key: tuple, reason: str) -> dict:
        require(key not in self.permitted, "permit already consumed")
        append(self.folder / "not_sent.jsonl", dict(key=key, manifest=self.manifest, reason=reason))
        return dict(status="BLOCKED", reason=reason, live_sends=0, mock_sends=0, usage=None)

    def _index(self, name: str) -> dict:
        entries = records(self.folder / (name + ".jsonl"))
        indexed = {tuple(row.get("key", [])): row for row in entries}
        require(len(indexed) == len(entries) and list(indexed) == [k for k in self.queue if k in indexed],
                "duplicate, unassigned or out of order " + name)
        if name != "receipts":
            require(all(row.get("manifest") == self.manifest for row in entries), "changed plan")
        return indexed

    def recover(self) -> None:
        """Reconcile append-only evidence. A reservation alone never proves zero dispatches."""
        holds = self._index("reservations")
        receipts = self._index("receipts")
        permits = self._index("permits")
        starts = self._index("starts")
        unsent = self._index("not_sent")
        self.started.update(starts)
        self.permitted.update(permits)
        if self.suffix:
            require(set(holds) <= self.started and set(receipts) <= self.permitted,
                    "missing start or permit")
        require(self.permitted <= set(holds) and not self.permitted.intersection(unsent),
                "unbound permit")
        for key, permit in permits.items():
            require(permit.get("request_sha256") and
                    permit["request_sha256"] == holds[key].get("request_sha256"), "permit drift")
        finished = set()
        for trial in records(self.folder / "trials.jsonl"):
            key = key_of(trial)
            require(key not in finished and (not self.suffix or key in starts), "invalid terminal")
            finished.add(key)
            if self.stop_reason and key[2] == "A":
                # The historical offline A suffix does not resume the model study.
                self.counts["A"]["terminal"] += 1
                continue
            require(self.queue and key == self.queue[0], "assignment drift")
            if key[2] != "A":
                receipt = receipts.get(key)
                if key in unsent:
                    require(receipt is None and (trial.get("proposal") or {}).get("reason")
                            == unsent[key].get("reason"), "conflicting delivery")
                elif not receipt:
                    # Preserve a displayed fallback without inferring any transport fields.
                    self.advance(trial | dict(transport=None, proposal={"status": "DELIVERY_UNKNOWN"}))
                    continue
                else:
                    request = (trial.get("proposal") or {}).get("request_sha256")
                    if not (request and request == holds.get(key, {}).get("request_sha256")
                            and receipt == dict(key=list(key), proposal=trial.get("proposal"),
                                                transport=trial.get("transport"))):
                        self.halt("RECEIPT_MISMATCH")
                        return
            self.advance(trial)

        unfinished = (set(starts) | set(holds) | set(receipts) | set(unsent)) - finished
        if not unfinished:
            return
        require(len(unfinished) == 1 and self.queue and self.queue[0] in unfinished,
                "unresolved prior dispatch")
        key, = unfinished
        hold, reply = holds.get(key, {}), receipts.get(key)
        if reply:
            # A sender receipt can establish an attempted request but never a displayed answer.
            proposal = reply.get("proposal") or {}
            request = hold.get("request_sha256")
            if (request and proposal.get("request_sha256") == request
                    and proposal.get("config_sha256") == hold.get("config_sha256")
                    and proposal.get("model") == PROFILES[key[2]][0]
                    and proposal.get("level") == PROFILES[key[2]][1]
                    and proposal.get("prompt_version") == "m14-v1"
                    and self.account_delivery(key[2], proposal, reply.get("transport"))):
                self.halt("RECEIPT_ONLY")
            else:
                self.halt("RECEIPT_MISMATCH")
        elif key in unsent or (key in starts and key not in permits):
            self.counts[key[2]]["unsent"] += 1
            self.halt("NOT_SENT")
        elif not hold.get("request_sha256"):
            raise ValueError("ambiguous legacy reservation without wire proof")
        else:
            self.counts[key[2]]["unknown"] += 1
            self.halt("DELIVERY_UNKNOWN")

    def reserve(self, key: tuple, proof: dict) -> None:
        require(self.pending is None and self.queue and self.queue[0] == key
                and key[2] in PROFILES and (not self.suffix or key in self.started),
                "unassigned or repeated key")
        append(self.folder / "reservations.jsonl", dict(key=key, manifest=self.manifest, **proof))
        self.pending = key

    def account_delivery(self, arm: str, p: dict, network: dict | None) -> bool:
        counts = self.counts[arm]
        if network is None or network.get("stage") == "delivery_unknown":
            counts["unknown"] += 1
            self.halt("DELIVERY_UNKNOWN")
            return False
        sends = p.get("live_sends"), p.get("mock_sends")
        if sends == (0, 0):
            counts["unsent"] += 1
            self.halt("NOT_SENT")
            return False
        if sends != ((0, 1) if self.dry else (1, 0)):
            self.halt("UNVERIFIED_DISPATCH")
            return False
        http = network.get("http_status")
        counts.update(sent=1, http=int(http is not None))
        self.delay = network.get("retry_after") or 0
        outage = http in (502, 503, 504) or network.get("stage") == "connection"
        self.outages = self.outages + 1 if outage else 0
        if http in (401, 403):
            self.halt("CREDENTIAL_REJECTED")
        elif self.outages >= 3:
            self.halt("SERVICE_UNAVAILABLE")
        elif p.get("status") == "IDENTITY" or (http == 200 and p.get("returned_model") != PROFILES[arm][0]):
            self.stopped.add(arm)
            self.queue = [k for k in self.queue if k[2] != arm]
        return True

    def advance(self, trial: dict) -> None:
        key = key_of(trial)
        require(self.queue and self.queue[0] == key, "out of order terminal")
        self.queue.pop(0)
        self.pending = None
        arm = key[2]
        counts = self.counts[arm]
        counts["terminal"] += 1
        if arm != "A":
            p, nav = trial.get("proposal") or {}, trial.get("navigation") or {}
            counts.update(valid=int(p.get("status") == "OK" and nav.get("reference") == "passed"),
                          fallback=int(nav.get("origin") == "fallback"))
            if p.get("status") == "BLOCKED" and p.get("live_sends") == p.get("mock_sends") == 0:
                counts["unsent"] += 1
                self.halt("NOT_SENT")
            else:
                self.account_delivery(arm, p, trial.get("transport"))
        if trial["state"] != "completed":
            self.halt("INCOMPLETE_INVESTIGATION")

    def progress(self) -> None:
        print(json.dumps({arm: dict(planned=self.planned[arm], **counts) for arm, counts in self.counts.items()}), flush=True)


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
            self.verify_release()
        self.child = subprocess.Popen(sender_command(python, connected=connected), env={}, text=True,
                                      cwd=python.parent.parent, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL)
        try:
            require(self.exchange(None, monotonic() + 30) == "ready", "sender unavailable")
        except Exception:
            self.close()
            raise

    def verify_release(self) -> None:
        released(self.journal.folder, self.journal.manifest)

    def submit(self, key: tuple, view: dict, deadline: float, permitted) -> dict:
        book, admitted = self.journal, self.admitted[key]
        require(trials.fingerprint(view) == admitted["view_sha256"], "view drift")
        if not permitted():
            return book.record_unsent(key, "REVOKED")
        wire = admitted["proposal"]
        try:
            proof = json.loads(self.exchange([key[2], view, deadline], deadline))
        except (OSError, ValueError):
            return book.record_unsent(key, "DEADLINE" if monotonic() >= deadline else "SENDER_UNAVAILABLE")
        if not (isinstance(proof, dict)
                and set(proof) == {"request_sha256", "config_sha256", "view_sha256", "wire_bytes"}
                and proof["view_sha256"] == admitted["view_sha256"]
                and proof["request_sha256"] == wire["request_sha256"]
                and proof["config_sha256"] == wire["config_sha256"]):
            return book.record_unsent(key, "WIRE_DRIFT")
        if self.connected:
            self.verify_release()
        if monotonic() >= deadline:
            return book.record_unsent(key, "DEADLINE")
        book.reserve(key, proof)
        if not permitted() or monotonic() >= deadline:
            return book.record_unsent(key, "DEADLINE" if monotonic() >= deadline else "REVOKED")

        # Sync intent first. A lost pipe after this point cannot prove a zero or a send.
        book.record_permit(key, proof["request_sha256"])
        try:
            reply = strict_json(self.exchange({"permit": proof["request_sha256"]}, deadline).encode())
            require(isinstance(reply, dict) and isinstance(reply.get("proposal"), dict)
                    and isinstance(reply.get("transport"), dict)
                    and reply["proposal"].get("request_sha256") == proof["request_sha256"]
                    and reply["proposal"].get("config_sha256") == proof["config_sha256"]
                    and (reply["proposal"].get("model"), reply["proposal"].get("level")) == PROFILES[key[2]],
                    "unbound receipt")
        except (ValueError, OSError):
            self.transport = None
            return dict(status="DELIVERY_UNKNOWN", reason="DELIVERY_UNKNOWN", live_sends=None,
                        mock_sends=0, usage=None, request_sha256=proof["request_sha256"])
        append(book.folder / "receipts.jsonl", dict(key=key, **reply))
        self.transport = reply["transport"]
        return reply["proposal"]


def investigate(python: Path, plan: dict, rows: dict, admitted: dict, book: Journal,
                *, sender_type=Sender) -> None:
    identity = {name: plan[name] for name in ("candidate", "run", "mode", "suite")}
    with closing(sender_type(python, book, admitted, connected=not book.dry)) as sender:
        while book.queue:
            if book.delay:
                sleep(book.delay)
                book.delay = 0
            key = book.queue[0]
            case, rep, arm = key
            if not book.dry:
                sender.verify_release()
            if book.suffix:
                book.start(key)
            investigation = trials.investigate_once(python, rows[case], key)
            record, source, view, _, _ = investigation
            require(view is not None and source.limits == LIMITS and source.authorized()
                    and same_investigation(record, admitted[key]), "unauthorized or changed evidence")
            sender.transport = None
            trial = trials.recommend(key, investigation, sender)
            trial.update(**identity, case_no=case, rep=rep, arm=arm, transport=sender.transport)
            append(book.folder / "trials.jsonl", trial)
            book.advance(trial)
            if book.stop_reason:
                print("GLOBAL STOP", book.stop_reason, flush=True)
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
