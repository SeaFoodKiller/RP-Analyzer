"""Replay a saved anonymous score ledger into an isolated Phoenix experiment."""

import argparse
from collections import Counter
from datetime import UTC, datetime
import fcntl
import hashlib
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
from time import monotonic, sleep
from urllib.parse import quote, urlencode


OUTCOMES = {"OK", "PARTIAL", "REFUSED", "TIMEOUT", "UNKNOWN", "ERROR", "INVALID"}
SCORE_NAME = "Independent score"
PORT = 16131


def require(ok: bool, category: str) -> None:
    if not ok:
        raise ValueError(category)


def unique(pairs: list) -> dict:
    record = dict(pairs)
    require(len(record) == len(pairs), "duplicate field")
    return record


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def projections(source: Path) -> list[dict]:
    """Reject unknown fields, labels and invalid metric types before opening a connection."""
    rows = []
    for line in source.read_bytes().splitlines():
        row = json.loads(line, object_pairs_hook=unique)
        require(type(row) is dict and set(row) == {"proof", "version", "arm", "outcome", "calls", "score"},
                "projection fields")
        require(all(type(row[key]) is str and re.fullmatch("[0-9a-f]{64}", row[key]) for key in ("proof", "version")),
                "invalid digest")
        require(row["arm"] in ("A", "B", "C") and type(row["outcome"]) is str and
                row["outcome"] in OUTCOMES, "unknown code")
        require(type(row["calls"]) is int and 0 <= row["calls"] < 2**31 and
                (row["arm"] != "A" or not row["calls"]), "invalid call count")
        require(type(row["score"]) in (int, float) and 0 <= row["score"] <= 1, "invalid CODE score")
        rows.append(row)
    require(0 < len(rows) <= 544 and len({r["proof"] for r in rows}) == len(rows) and
            len({r["version"] for r in rows}) == 1, "incomplete, repeated or mixed-version ledger")
    return sorted(rows, key=lambda row: row["proof"])


def example(row: dict) -> dict:
    return {key: row[key] for key in ("proof", "version", "arm")}


def outcome(row: dict) -> dict:
    return {"outcome": row["outcome"], "calls": row["calls"], "mode": "saved"}


def context(row: dict) -> dict:
    value = digest(["m31-trace", example(row)])
    return dict(trace_id=value[:32], span_id=value[32:48])


def recorded_span(row: dict, stamp: str) -> dict:
    # This is a replay point. No duration or exception from the study is inferred.
    return dict(name="Saved clearing trial", span_kind="CHAIN", context=context(row),
                start_time=stamp, end_time=stamp, status_code="UNSET", status_message="",
                attributes=example(row) | outcome(row), events=[], parent_id=None)


def score(row: dict) -> dict:
    return dict(name=SCORE_NAME, annotator_kind="CODE", result=dict(score=row["score"]))


def exact(actual: object, expected: object, reason: str) -> None:
    require(canonical(actual) == canonical(expected), reason)


class MissingObservation(ValueError):
    """An exhaustive read found at least one missing delivery."""


class Phoenix:
    """No proxy, SDK, auto-instrumentation, retries, redirects or error-body forwarding."""

    def __init__(self, key: Path, directory: Path, mode: str):
        require(key.stat().st_mode & 0o077 == 0, "private evaluator key required")
        self.key = key.read_text().strip()
        self.directory, self.mode = directory, mode
        self.reads = self.writes = 0

    def request(self, path: str, body: dict | None = None) -> dict | list:
        conn = HTTPConnection("127.0.0.1", PORT, timeout=10)
        method = "GET" if body is None else "POST"
        try:
            conn.request(method, "/v1/" + path, None if body is None else canonical(body),
                         {"Authorization": "Bearer " + self.key, "Content-Type": "application/json"})
            response = conn.getresponse()
            if not 200 <= response.status < 300:
                raise RuntimeError(f"Phoenix {method} HTTP {response.status}")
            return json.load(response, object_pairs_hook=unique)
        finally:
            conn.close()

    def get(self, path: str) -> dict | list:
        self.reads += 1
        return self.request(path)

    def inventory(self, path: str) -> list:
        body = self.get(path)
        require(not body.get("next_cursor"), "partial Phoenix inventory")
        return body["data"]

    def write(self, path: str, body: dict) -> dict:
        """Each POST follows a successful GET inventory. An interrupted write is not retried here."""
        if self.mode != "publish":
            raise MissingObservation("missing observation")
        intent = self.directory / "dispatch.ndjson"
        identity = digest([path, body])
        with intent.open("ab") as journal:
            journal.write(canonical(dict(intent=identity)) + b"\n")
            journal.flush()
            os.fsync(journal.fileno())
            self.writes += 1
            receipt = self.request(path, body)
            journal.write(canonical(dict(accepted=identity)) + b"\n")
            journal.flush()
            os.fsync(journal.fileno())
        return receipt


def experiment(client: Phoenix, rows: list[dict]) -> tuple[dict, dict]:
    batch = digest(rows)
    name = "m31-" + batch
    datasets = client.inventory("datasets?name=" + name)
    if not datasets:
        client.write("datasets/upload?sync=true", dict(action="create", name=name, inputs=list(map(example, rows))))
        datasets = client.inventory("datasets?name=" + name)
    dataset, = datasets
    require(dataset["example_count"] == len(rows) and dataset["name"] == name and not dataset["metadata"],
            "dataset identity")
    root = "datasets/" + dataset["id"]
    contents = client.get(root + "/examples")["data"]
    identifiers = {}
    for row in contents["examples"]:
        require(not row["metadata"] and not row["output"] and not row["source"], "unexpected reference output")
        identifiers[digest(row["input"])] = row["id"]
    require(len(contents["examples"]) == len(identifiers) == len(rows) and
            set(identifiers) == {digest(example(row)) for row in rows}, "input drift")
    description = dict(batch=batch, version=rows[0]["version"], mode="saved")
    resource = root + "/experiments"
    experiments = client.inventory(resource)
    if not experiments:
        client.write(resource, dict(version_id=contents["version_id"], repetitions=1, metadata=description,
                                    name=name, description="Replay of approved projections. No inference."))
        experiments = client.inventory(resource)
    entry, = experiments
    require(entry["metadata"] == description and entry["dataset_id"] == dataset["id"] and
            entry["dataset_version_id"] == contents["version_id"] and entry["repetitions"] == 1,
            "experiment drift")
    return entry, {identifiers[digest(example(row))]: row for row in rows}


def reconcile_spans(client: Phoenix, project: str, rows: list[dict], stamp: str) -> None:
    expected = {context(row)["span_id"]: recorded_span(row, stamp) for row in rows}
    require(len(expected) == len(rows), "span identity collision")
    endpoint = project + "/spans"
    deadline = monotonic() + 15
    submitted = False
    while True:
        actual = client.inventory(endpoint + "?limit=1000")
        known = set()
        for span in actual:
            identifier = span["context"]["span_id"]
            require(identifier in expected and identifier not in known, "foreign or duplicate span")
            known.add(identifier)
            target = expected[identifier]
            for field in ("name", "context", "span_kind", "parent_id", "attributes", "status_code",
                          "status_message", "events"):
                exact(span[field], target[field], "span or exception drift")
            require(all(datetime.fromisoformat(span[k]) == datetime.fromisoformat(stamp)
                        for k in ("start_time", "end_time")), "replay timestamp drift")
        missing = [body for key, body in expected.items() if key not in known]
        if not missing:
            return
        if not submitted:
            receipt = client.write(endpoint, {"data": missing})
            require(receipt["total_received"] == receipt["total_queued"] == len(missing), "partial queue")
            submitted = True
        if monotonic() >= deadline:
            raise TimeoutError("span indexing")
        sleep(0.2)


def reconcile_annotations(client: Phoenix, project: str, rows: list[dict]) -> None:
    expected = {context(row)["span_id"]: score(row) for row in rows}
    identities = list(expected)
    notes = {}
    for start in range(0, len(identities), 50):
        query = urlencode({"span_ids": identities[start:start + 50], "limit": 1000}, doseq=True)
        for note in client.inventory(project + "/span_annotations?" + query):
            sid = note["span_id"]
            require(sid in expected and sid not in notes and note["identifier"] == "m31-code" and
                    not note["metadata"] and note["annotator_kind"] == "CODE" and note["name"] == SCORE_NAME,
                    "annotation identity")
            result = note["result"]
            require(type(result["score"]) in (float, int) and result["score"] == expected[sid]["result"]["score"]
                    and not result.get("label") and not result.get("explanation"), "span CODE score")
            notes[sid] = note["id"]
    missing = [dict(body, span_id=sid, identifier="m31-code") for sid, body in expected.items() if sid not in notes]
    if missing:
        client.write("span_annotations?sync=true", {"data": missing})


def reconcile_runs(client: Phoenix, entry: dict, cases: dict, stamp: str) -> None:
    root = "experiments/" + entry["id"]
    runs = client.inventory(root + "/runs")
    recorded = client.get(root + "/json") if runs else []
    by_example = {r["dataset_example_id"]: r for r in runs}
    by_output = {r["example_id"]: r for r in recorded}
    require(len(by_example) == len(runs) == len(recorded) == len(by_output) and
            by_example.keys() == by_output.keys() <= cases.keys(), "experiment inventory")
    pending = []
    for case_id, row in cases.items():
        trace = context(row)["trace_id"]
        run = by_example.get(case_id)
        if run:
            observed = by_output[case_id]
            for value in (run, observed):
                exact(value["output"], outcome(row), "experiment output")
                require(value["trace_id"] == trace and not value["error"] and value["repetition_number"] == 1,
                        "run trace link")
            require(run["experiment_id"] == entry["id"] and not observed["reference_output"], "run scope")
            exact(observed["input"], example(row), "experiment input")
            if observed["annotations"]:
                grade, = observed["annotations"]
                require(grade["name"] == SCORE_NAME and grade["annotator_kind"] == "CODE" and
                        type(grade["score"]) in (int, float) and grade["score"] == row["score"] and
                        grade["trace_id"] == trace and not any(grade[k] for k in
                        ("metadata", "label", "error", "explanation")), "experiment CODE score")
                continue
        pending.append((case_id, run, row, trace))
    for case_id, run, row, trace in pending:
        link = dict(start_time=stamp, end_time=stamp, trace_id=trace)
        if run is None:
            run = client.write(root + "/runs", dict(link, dataset_example_id=case_id,
                                                     repetition_number=1, output=outcome(row)))["data"]
        client.write("experiment_evaluations", dict(link, experiment_run_id=run["id"], **score(row)))


def reconcile(client: Phoenix, rows: list[dict], stamp: str) -> dict:
    require(client.get("user")["data"]["role"] == "SYSTEM", "unexpected evaluator identity")
    entry, cases = experiment(client, rows)
    project = "projects/" + quote(entry["project_name"], safe="")
    reconcile_spans(client, project, rows, stamp)
    reconcile_runs(client, entry, cases, stamp)
    reconcile_annotations(client, project, rows)
    if client.mode == "publish":
        client.mode = "verify"
        return reconcile(client, rows, stamp)
    require(entry["successful_run_count"] == entry["example_count"] == len(rows) and
            entry["missing_run_count"] == entry["failed_run_count"] == 0, "missing replay")
    return dict(dataset=entry["dataset_id"], dataset_version=entry["dataset_version_id"],
                experiment=entry["id"], project=entry["project_name"], spans=len(rows), runs=len(rows),
                code_scores=len(rows), span_annotations=len(rows), exceptions=0,
                reads=client.reads, writes=client.writes)


def replay(source: Path, directory: Path | None = None, key: Path | None = None,
           mode: str = "off", formal: bool = False) -> dict:
    rows = projections(source)
    if formal:
        require(Counter(r["arm"] for r in rows) == {"A": 96, "B": 224, "C": 224}, "wrong formal arm counts")
    summary = dict(mode=mode, projection=digest(rows), version=rows[0]["version"], count=len(rows),
                   arms=dict(Counter(r["arm"] for r in rows)), recorded_calls=sum(r["calls"] for r in rows))
    if mode == "off":
        return dict(summary, reads=0, writes=0)
    require(directory is not None and key is not None and mode in {"publish", "verify"}, "missing replay settings")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not directory.stat().st_mode & 0o077, "private receipts directory required")
    with (directory / "lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest = directory / "manifest.json"
        if not manifest.exists():
            require(mode == "publish", "missing replay manifest")
            with manifest.open("x") as handle:
                json.dump(dict(projection=digest(rows), stamp=datetime.now(UTC).isoformat()), handle)
        plan = json.loads(manifest.read_bytes())
        require(plan["projection"] == digest(rows), "replay drift")
        client = Phoenix(key, directory, mode)
        outcome_path = directory / "outcomes.ndjson"
        # After losing an acknowledgement require a separate GET-only pass before repairs.
        journal = directory / "dispatch.ndjson"
        events = journal.read_bytes().splitlines() if journal.exists() else []
        pending = json.loads(events[-1]).get("intent") if events else None
        if pending and mode == "publish":
            results = outcome_path.read_bytes().splitlines() if outcome_path.exists() else []
            last = json.loads(results[-1]) if results else {}
            require(last.get("mode") == "verify" and last.get("pending") == pending and
                    last.get("reason") == "MissingObservation", "uncertain receipt, run --mode verify first")
        try:
            receipt = reconcile(client, rows, plan["stamp"])
            require(digest(projections(source)) == summary["projection"], "changed source")
        except (OSError, ValueError, HTTPException, RuntimeError, KeyError) as failure:
            with outcome_path.open("ab") as log:
                log.write(canonical(dict(summary, status="incomplete", reason=type(failure).__name__,
                                         pending=pending, reads=client.reads, writes=client.writes)) + b"\n")
            raise
        if pending and mode == "verify":
            with journal.open("ab") as handle:
                handle.write(canonical(dict(reconciled=pending)) + b"\n")
        result = dict(summary, **receipt, status="verified")
        with outcome_path.open("ab") as log:
            log.write(canonical(result) + b"\n")
        return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--mode", choices=("off", "publish", "verify"), default="off")
    parser.add_argument("--receipts", type=Path)
    parser.add_argument("--key-file", type=Path)
    parser.add_argument("--formal", action="store_true")
    args = parser.parse_args()
    print(json.dumps(replay(args.source, args.receipts, args.key_file, args.mode, args.formal), sort_keys=True))
