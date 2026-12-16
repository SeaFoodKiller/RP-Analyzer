"""Record direct RP review and publication controls. No SQL, model or external service."""

import argparse
from copy import deepcopy
from functools import partial
import json
from pathlib import Path
import sys

from langgraph.checkpoint.memory import InMemorySaver

from rp_analyzer_agent.adapters.reportportal import RPSource, run
from rp_analyzer_agent.adapters.reportportal.access import Unreadable
from rp_analyzer_agent.adapters.reportportal.durable import DurableReader
from rp_analyzer_agent.contracts import Investigation
from rp_analyzer_agent.investigation import build_graph, initial_state, revalidate_progress, revalidate_report

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from test.rp_analyzer_quality.evals.datasets.dev.m22.fix02 import verify
from test.rp_analyzer_quality.evals.datasets.dev.m22.inputs import USERS
from test.rp_analyzer_quality.evals.test_m22_fix01_binding import evidence
from test.rp_analyzer_quality.evals.test_m22_recovery_reader import FakeLedger


class DirectInvestigation:
    """Fork a real graph into a new reader, sharing only the simulated origin and its ledger."""

    def __init__(self, case: dict):
        self.case = deepcopy(case)
        self.ledger = FakeLedger()
        self.paths = []
        self.first = self.reader()

    def reader(self) -> RPSource:
        def get(path, timeout):
            self.paths.append(path)
            return deepcopy(self.case["responses"][path])

        return RPSource(self.case["target"], transport=get, http_limit=self.ledger.limit, seconds=30,
                        investigation_id="review", reader_factory=partial(DurableReader, ledger=self.ledger))

    def after_review(self, count: int, budget: int = 3) -> dict:
        limits = self.first.limits | dict(actions=budget, reads=budget)
        saver = InMemorySaver()
        config = {"configurable": {"thread_id": "first"}}
        graph = build_graph(self.first.request, evidence_source=self.first, limits=limits, checkpointer=saver)
        for index in range(count):
            graph.invoke(None if index else initial_state(self.first.request, limits), config,
                         interrupt_after=["review_findings"], durability="sync")
        if graph.get_state(config).next != ("choose_check",):
            raise RuntimeError("Wrong interruption point")
        self.saved = saver.get_tuple(config)
        state = self.saved.checkpoint["channel_values"]
        if len(state["steps"]) != count or state["decisions"][0]["claimId"] != "attempt_failed":
            raise RuntimeError("Missing reviewed inventory")
        return state

    def resume(self, state: dict) -> Investigation:
        self.active = self.reader()
        self.active.recheck_resume_access()
        self.active.restore(state["reader_state"])
        if "report" in state:
            self.active.recheck_publication_access()
            return revalidate_report(state, source=self.active)
        revalidate_progress(state, source=self.active)
        saver = InMemorySaver()
        config = {"configurable": {"thread_id": "resumed", "checkpoint_ns": ""}}
        saver.put(config, self.saved.checkpoint, self.saved.metadata, self.saved.checkpoint["channel_versions"])
        graph = build_graph(self.active.request, evidence_source=self.active, limits=state["limits"], checkpointer=saver)
        return graph.invoke(None, config, durability="sync")


def inject(state: dict, trial: DirectInvestigation, change: str, inputs: dict) -> None:
    changes = inputs["changes"]
    if change == "wrong":
        state["decisions"][0]["claimId"] = changes[change]["value"]
    elif change == "empty":
        state["decisions"].clear()
    elif change == "drop_pending":
        pending = state["reader_state"]["pending"]
        pending.remove(next(row for row in pending if row["id"] == changes[change]["remove_id"]))
    elif change == "denied":
        trial.case["responses"][USERS] = changes[change]["resume_identity"]
    elif change == "stats":
        edit = changes[change]
        evidence(state, edit["ref"])[edit["field"]] = edit["value"]
    elif change == "missing":
        edit = changes[change]
        del evidence(state, edit["ref"])[edit["remove"]]
    elif change in inputs["captured_at"]:
        evidence(state, "logs:101")["capturedAt"] = inputs["captured_at"][change]
    elif change not in ("intact", "budget"):
        raise ValueError("Unknown direct control")


def observation(state: dict) -> dict:
    visible = {key: state[key] for key in Investigation.__required_keys__}
    if "report" in state:
        visible["report"] = state["report"]
    pending = [{"id": row["id"]} for row in state["reader_state"]["pending"]]
    return deepcopy(visible | {"reader_state": {"pending": pending}})


def observe(script: dict, inputs: dict) -> dict:
    trial = DirectInvestigation(inputs["sources"][script["source"]])
    phase, change = script["checkpoint"], script["change"]
    if phase == "publish":
        state = run(trial.first)["investigation"] | {"reader_state": trial.first.snapshot()}
    else:
        count = {"review_items": 1, "review_a": 2, "review_b": 3}[phase]
        budget = inputs["changes"]["budget"] if change == "budget" else inputs["budget"]
        state = trial.after_review(count, budget["actions"])
    row = script | dict(before=observation(state), resume_offset=len(trial.paths), paths=trial.paths,
                        attempts=trial.ledger.attempts, direct=None, after=None, again=None,
                        next_node="publish" if phase == "publish" else "choose_check")
    inject(state, trial, change, inputs)
    row["injected"] = observation(state)
    if phase == "publish":
        row["direct"] = revalidate_report(deepcopy(state), source=trial.first)
    try:
        result = trial.resume(state)
    except Unreadable as error:
        return row | {"status": error.reason}
    except ValueError:
        return row | {"status": "incompatible"}
    row["after"] = deepcopy(result)
    row["again"] = revalidate_report(result, source=trial.active)
    return row | {"status": "reviewed"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        inputs = verify(args.inputs)
    except (OSError, ValueError):
        print("DATA_BLOCKED")
        return 2
    failed = []
    with args.out.open("x") as out:
        for script in inputs["direct"]:
            try:
                row = observe(script, inputs)
            except Exception as error:
                row = script | dict(status="error", error=type(error).__name__)
            print(json.dumps(row, sort_keys=True), file=out, flush=True)
            expected = {"drop_pending": "incompatible", "denied": "denied"}.get(script["change"], "reviewed")
            if row["status"] != expected:
                failed.append(script["key"])
            print(script["key"], row["status"], "driver_ok" if row["status"] == expected else "driver_error")
    print(json.dumps(dict(planned=len(inputs["direct"]), driver_errors=failed, scored=0)))
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
