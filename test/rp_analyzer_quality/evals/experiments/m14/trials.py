"""Run a fresh investigation per assignment. Keep scoring out of this process."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from hashlib import sha256
from itertools import batched
import json
import os
from pathlib import Path
import random
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic

from ...isolated import isolated_command, preflight, run_candidate
from ...ledger import semantic_record
from ...offline import prepare_candidate, LOCK, digest
from ...runner import candidate_revision
from ...source import OfflineSource
from . import inputs, teaching
from .budget import PROFILES, Reservations, require_mock, run_path, study_root
from .navigation import navigate
from .sender import MockSender
from .view import CapturedSource, Ineligible, build_view

type Key = tuple[int, int, str]
ORDER_SEED = 1404


def assignments(mode: str) -> list[Key]:
    if mode == "baseline":
        return [(case, 1, "A") for case in range(1, 17)]
    require_mock(mode)
    blocks = [(case, rep) for case in range(1, 17) for rep in range(1, 4)]
    random.Random(ORDER_SEED).shuffle(blocks)
    arms = ["A", *PROFILES]
    plan = []
    for index, (case, rep) in enumerate(blocks):
        rotate = index % len(arms)
        plan.extend((case, rep, arm) for arm in arms[rotate:] + arms[:rotate])
    return plan


def fingerprint(value) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(data.encode()).hexdigest()


def select_in_isolation(python: Path, view: dict, deadline: float) -> str | None:
    code = Path(__file__).with_name("selection.py").read_text()
    command = isolated_command(python, code + "\nimport json\nprint(json.dumps(select(json.loads(input()))))")
    if deadline <= monotonic():
        raise TimeoutError
    chosen = subprocess.run(command, env={}, cwd=python.parent.parent, capture_output=True,
                            input=json.dumps(view) + "\n", text=True, check=True,
                            timeout=deadline - monotonic())
    return json.loads(chosen.stdout)


def investigate_once(python: Path, row: dict, key: Key) -> tuple:
    """Only the source owner sees the fixture. Neither worker receives the trial key."""
    case, rep, _ = key
    source = CapturedSource(OfflineSource(row))
    start = monotonic()
    deadline = start + source.limits["seconds"]
    record = dict(reads=source.calls)
    try:
        result = run_candidate(python, source)
        record.update(result=result, core_sha256=fingerprint(semantic_record(result)),
                      reads_sha256=fingerprint(source.calls))
        secret = sha256(f"m14-v1/{case}/{rep}".encode()).digest()
        view, mapping = build_view(source, result, row["question"], secret)
        record.update(mapping=mapping, view_sha256=fingerprint(view))
        record["baseline"] = select_in_isolation(python, view, deadline)
        return record, source, view, start, deadline
    except (TimeoutError, subprocess.TimeoutExpired):
        record.update(state="timeout", failure="deadline")
    except Ineligible as error:
        record.update(state="blocked", failure=str(error))
    except (OSError, ValueError, subprocess.SubprocessError):
        record.update(state="failed", failure="worker")
    return record, source, None, start, deadline


def recommend(key: Key, investigation: tuple, sender: MockSender | None) -> dict:
    record, source, view, start, deadline = investigation
    if view is not None:
        def request(common_view, cutoff):
            return sender.submit(key, common_view, cutoff, source.authorized)

        navigation = navigate(view, record["baseline"], record["result"], deadline,
                              source.authorized, None if key[2] == "A" else request)
        navigation.pop("baseline")
        record.update(navigation=navigation, proposal=navigation.pop("proposal"))
        record["state"] = "completed"
        if navigation["origin"] == "withheld":
            record["state"] = "timeout" if navigation["reason"] == "deadline" else "blocked"
    record["ms"] = int((monotonic() - start) * 1000)
    return record


def demo() -> list[dict]:
    with TemporaryDirectory() as scratch:
        python, _ = prepare_candidate(Path(scratch).resolve())
        preflight(python, Path(__file__).with_name("PLAN.md"))
        summaries = []
        for row, expected in zip(teaching.examples(), (520, None), strict=True):
            key = (0, 1, "A")
            trial = recommend(key, investigate_once(python, row, key), None)
            chosen = trial["mapping"].get(trial["navigation"]["pointer"])
            if chosen != expected or trial["navigation"]["origin"] != "A":
                raise ValueError("teaching contrast failed")
            summaries.append(dict(worker_log=chosen, facts=trial["result"]["report"]["facts"]))
        return summaries


def evaluate(run: str, mode: str) -> Path:
    plan = assignments(mode)
    candidate = candidate_revision()
    rows = {row["case_no"]: row for row in inputs.load(study_root() / "inputs.json")}
    folder = run_path(run)
    folder.mkdir(mode=0o700, exist_ok=False)
    with ExitStack() as resources:
        scratch = resources.enter_context(TemporaryDirectory())
        python, wheel = prepare_candidate(Path(scratch).resolve())
        preflight(python, Path(__file__).with_name("score.py"))
        identity = dict(candidate=candidate, run=run, mode=mode, suite=inputs.VERSION)
        manifest = dict(**identity, wheel=wheel, lock=digest(LOCK), inputs=inputs.SHA256,
                        seed=ORDER_SEED, order=plan, order_sha256=fingerprint(plan))
        (folder / "plan.json").write_text(json.dumps(manifest, sort_keys=True) + "\n")
        sender = None
        if mode == "mock":
            book = resources.enter_context(closing(Reservations(folder, mode)))
            sender = resources.enter_context(closing(MockSender(python, book)))
        ledger = resources.enter_context((folder / "trials.jsonl").open("x"))
        workers = resources.enter_context(ThreadPoolExecutor(max_workers=5))
        # Schedule one block at a time. Consume and dispatch in the frozen rotation,
        # including time spent waiting for earlier members in each absolute deadline.
        for block in batched(plan, 5 if mode == "mock" else 4):
            jobs = [workers.submit(investigate_once, python, rows[key[0]], key) for key in block]
            for key, job in zip(block, jobs, strict=True):
                case, rep, arm = key
                trial = recommend(key, job.result(), sender)
                trial.update(**identity, case_no=case, rep=rep, arm=arm)
                ledger.write(json.dumps(trial, sort_keys=True, allow_nan=False) + "\n")
                ledger.flush()
                os.fsync(ledger.fileno())
        if candidate_revision() != candidate:
            raise ValueError("candidate changed during run")
    return folder
