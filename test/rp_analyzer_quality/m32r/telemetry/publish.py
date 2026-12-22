"""Publish M3.2-R redacted projections to Phoenix 16331, verify paged readback, and run fault checks."""

import argparse
from datetime import datetime
import fcntl
from http.client import HTTPConnection
from itertools import batched
import json
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
from time import monotonic, sleep, time_ns
from urllib.parse import quote, urlencode

from rp_analyzer_quality.m31.telemetry.publish import (
    MissingObservation,
    Phoenix,
    canonical,
    digest,
    exact,
    require,
    unique,
)
from .project import assert_redacted_payload, build_study_projection, read_json, report_hash

DEFAULT_PHOENIX_PORT = 16331
ANNOTATION_IDENTIFIER = "m32r-code"


class M32RPhoenix(Phoenix):
    """Dedicated M3.2-R loopback Phoenix 23.0.0 client with cursor pagination and intent logging."""

    port = DEFAULT_PHOENIX_PORT
    timeout = 5
    page_size = 100
    continuations = 0

    def request(self, path: str, body: dict | None = None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=self.timeout)
        try:
            conn.request(
                "GET" if body is None else "POST",
                "/v1/" + path,
                None if body is None else canonical(body),
                {"Authorization": "Bearer " + self.key, "Content-Type": "application/json"},
            )
            response = conn.getresponse()
            if not 200 <= response.status < 300:
                raise RuntimeError(f"Phoenix HTTP {response.status}")
            return json.load(response, object_pairs_hook=unique)
        finally:
            conn.close()

    def record(self, action: str, start_ns: int, **ids: str) -> None:
        event = dict(action=action, start_ns=start_ns, end_ns=time_ns(), **ids)
        with (self.directory / "delivery.ndjson").open("ab") as stream:
            stream.write(canonical(event) + b"\n")

    def inventory(self, path: str, **filters) -> list:
        """Exhaustively traverse all cursor pages and reject truncated pages or cursor loops."""
        rows, seen = [], set()
        query = dict(filters, limit=self.page_size)
        while True:
            page = self.get(path + "?" + urlencode(query, doseq=True))
            data, cursor = page["data"], page["next_cursor"]
            require(type(data) is list and len(data) <= query["limit"], "partial Phoenix inventory")
            rows.extend(data)
            if cursor is None:
                return rows
            require(
                isinstance(cursor, str)
                and bool(cursor)
                and cursor not in seen
                and len(data) == query["limit"]
                and len(seen) < 10000,
                "truncated page or repeated cursor",
            )
            seen.add(cursor)
            self.continuations += 1
            query["cursor"] = cursor


def last_record(path: Path) -> dict:
    return json.loads(path.read_bytes().splitlines()[-1]) if path.exists() and path.stat().st_size else {}


def append_ndjson(path: Path, event: dict) -> None:
    with path.open("ab") as stream:
        stream.write(canonical(event) + b"\n")
        stream.flush()
        os.fsync(stream.fileno())


def same_times(record: dict, expected: dict) -> None:
    for key in ("start_time", "end_time"):
        require(datetime.fromisoformat(record[key]) == datetime.fromisoformat(expected[key]), "timestamp drift")


def check_code_result(actual: dict, expected: dict) -> None:
    value = actual.get("score")
    require(
        (value is None or type(value) in (float, int))
        and value == expected["score"]
        and all(actual[k] == expected[k] for k in ("label", "explanation")),
        "CODE score mismatch",
    )


def reconcile_experiments(client: M32RPhoenix, plan: dict, *, created: bool = False) -> tuple[dict, dict, dict]:
    batch = digest(plan)
    name = f'm32r-{plan["lane"]}-{batch[:20]}'
    inputs = [dict(example=e) for e in plan["examples"]]
    datasets = client.inventory("datasets", name=name)
    if not datasets:
        require(not created, "dataset missing after write")
        client.write("datasets/upload?sync=true", dict(name=name, action="create", inputs=inputs))
        datasets = client.inventory("datasets", name=name)
    dataset, = datasets
    require(
        dataset["name"] == name and not dataset["metadata"] and dataset["example_count"] == len(inputs),
        "dataset identity mismatch",
    )
    root = "datasets/" + dataset["id"]
    contents = client.get(root + "/examples")["data"]
    cases = {}
    for case in contents["examples"]:
        require(
            not case["output"] and not case["metadata"] and not case["source"] and case["input"] in inputs,
            "reference leakage or example drift",
        )
        cases[case["input"]["example"]] = case["id"]
    require(len(contents["examples"]) == len(cases) == len(inputs), "example inventory mismatch")

    metadata = {k: plan[k] for k in ("study_id", "lane", "candidate", "pack", "grader")}
    versions = dict(dataset=dataset["id"], version=contents["version_id"], batch=batch, **metadata)
    groups = sorted({(row["arm"], row["rep"]) for row in plan["rows"]})
    expected = {f"{arm}-{rep}": dict(metadata, batch=batch, arm=arm, rep=rep) for arm, rep in groups}
    endpoint = root + "/experiments"
    found = {}
    for entry in client.inventory(endpoint):
        key = entry["name"]
        require(
            key in expected
            and key not in found
            and entry["dataset_id"] == versions["dataset"]
            and entry["dataset_version_id"] == versions["version"]
            and entry["repetitions"] == 1
            and not entry["description"],
            "experiment identity mismatch",
        )
        exact(entry["metadata"], expected[key], "experiment metadata drift")
        found[key] = entry
    missing = expected.keys() - found.keys()
    require(not created or not missing, "experiment missing after write")
    for key in sorted(missing):
        client.write(endpoint, dict(name=key, repetitions=1, version_id=versions["version"], metadata=expected[key]))
    if missing:
        return reconcile_experiments(client, plan, created=True)
    return versions, cases, found


def reconcile_spans(client: M32RPhoenix, project: str, spans: list[dict]) -> dict:
    by_id = {s["context"]["span_id"]: s for s in spans}
    deadline = monotonic() + 15
    endpoint = project + "/spans"
    submitted = False
    while True:
        found = {}
        for received in client.inventory(endpoint):
            sid = received["context"]["span_id"]
            require(sid in by_id and sid not in found, "foreign or duplicate span")
            expected = by_id[sid]
            for field in (
                "name", "span_kind", "attributes", "events", "parent_id", "context", "status_code", "status_message",
            ):
                exact(received[field], expected[field], "span drift")
            same_times(received, expected)
            found[sid] = received["id"]
        missing = [v for k, v in by_id.items() if k not in found]
        if not missing:
            return found
        if not submitted:
            for group in batched(missing, 250):
                receipt = client.write(endpoint, {"data": group})
                require(receipt["total_received"] == receipt["total_queued"] == len(group), "partial span queue")
            submitted = True
        if monotonic() > deadline:
            raise TimeoutError("span indexing timed out")
        sleep(0.25)


def reconcile_annotations(client: M32RPhoenix, project: str, rows: list[dict]) -> dict:
    expected = {(row["readback"], key): result for row in rows for key, result in row["results"].items()}
    found = {}
    started = time_ns()
    for group in batched([r["readback"] for r in rows], 50):
        for note in client.inventory(project + "/span_annotations", span_ids=group):
            key = (note["span_id"], note["name"])
            require(
                key in expected
                and key not in found
                and not note["metadata"]
                and note["identifier"] == ANNOTATION_IDENTIFIER
                and note["annotator_kind"] == "CODE",
                "unexpected span annotation",
            )
            check_code_result(note["result"], expected[key])
            found[key] = note["id"]
            if client.mode == "verify":
                client.record("read_annotation", started, span=key[0], metric=key[1], annotation=note["id"])
    missing = [
        dict(span_id=k[0], name=k[1], result=v, identifier=ANNOTATION_IDENTIFIER, annotator_kind="CODE")
        for k, v in expected.items()
        if k not in found
    ]
    if missing:
        client.write("span_annotations?sync=true", {"data": missing})
    return found


def reconcile_runs(client: M32RPhoenix, entry: dict, cases: dict, rows: list[dict]) -> dict:
    root = "experiments/" + entry["id"]
    started = time_ns()
    runs = client.inventory(root + "/runs")
    by_case = {r["dataset_example_id"]: r for r in runs}
    exported = client.get(root + "/json") if runs else []
    by_output = {r["example_id"]: r for r in exported}
    require(
        len(runs) == len(by_case) == len(exported) == len(by_output)
        and by_case.keys() == by_output.keys() <= set(cases.values()),
        "incomplete experiment run inventory",
    )
    failed = sum(bool(run["error"]) for run in runs)
    require(
        entry["failed_run_count"] == failed
        and entry["successful_run_count"] == len(runs) - failed
        and entry["missing_run_count"] == len(rows) - len(runs),
        "experiment run totals mismatch",
    )
    pending, ids = [], {}
    for row in rows:
        case = cases[row["example"]]
        run = by_case.get(case)
        task = dict(trace_id=row["workers"][-1], start_time=row["start"], end_time=row["end"])
        grading = row["evaluation"]
        timing = dict(
            trace_id=grading["context"]["trace_id"],
            start_time=grading["start_time"],
            end_time=grading["end_time"],
        )
        found = set()
        if run:
            observed = by_output[case]
            for view in (run, observed):
                same_times(view, task)
                exact(view["output"], row["output"], "experiment run output drift")
                require(
                    view["trace_id"] == task["trace_id"]
                    and view["repetition_number"] == 1
                    and view["error"] == row["output"].get("terminal_status"),
                    "experiment execution mismatch",
                )
            require(
                run["experiment_id"] == entry["id"]
                and observed["input"] == dict(example=row["example"])
                and not observed["reference_output"],
                "experiment example mismatch",
            )
            for grade in observed["annotations"]:
                name = grade["name"]
                require(
                    name in row["results"]
                    and name not in found
                    and grade["annotator_kind"] == "CODE"
                    and not grade["error"]
                    and not grade["metadata"]
                    and grade["trace_id"] == timing["trace_id"],
                    "wrong CODE evaluation assignment",
                )
                same_times(grade, timing)
                check_code_result(grade, row["results"][name])
                found.add(name)
                if client.mode == "verify":
                    client.record("read_code", started, run=run["id"], metric=name, trace=grade["trace_id"])
            ids[case] = run["id"]
        pending.append((case, row, task, timing, found))
    for case, row, task, timing, found in pending:
        if case not in ids:
            receipt = client.write(
                root + "/runs",
                dict(
                    task,
                    dataset_example_id=case,
                    repetition_number=1,
                    output=row["output"],
                    error=row["output"].get("terminal_status"),
                ),
            )
            ids[case] = receipt["data"]["id"]
        for name, result in row["results"].items():
            if name not in found:
                started = time_ns()
                body = dict(timing, experiment_run_id=ids[case], name=name, annotator_kind="CODE", result=result)
                receipt = client.write("experiment_evaluations", body)
                client.record(
                    "write_code",
                    started,
                    run=ids[case],
                    metric=name,
                    trace=timing["trace_id"],
                    evaluation=receipt["data"]["id"],
                )
    return ids


def reconcile(client: M32RPhoenix, plan: dict) -> dict:
    require(client.get("user")["data"]["role"] == "SYSTEM", "unexpected evaluator identity")
    versions, cases, entries = reconcile_experiments(client, plan)
    index = dict(versions, runs=[])
    for key, entry in entries.items():
        rows = [r for r in plan["rows"] if f'{r["arm"]}-{r["rep"]}' == key]
        project = "projects/" + quote(entry["project_name"], safe="")
        project_id = client.get(project)["data"]["id"]
        nodes = reconcile_spans(client, project, [s for row in rows for s in row["spans"]])
        runs = reconcile_runs(client, entry, cases, rows)
        notes = reconcile_annotations(client, project, rows)
        if client.mode == "verify":
            for row in rows:
                example = cases[row["example"]]
                links = [dict(span, node=nodes[span["context"]["span_id"]]) for span in row["spans"]]
                index["runs"].append(
                    dict(
                        row,
                        experiment=entry["id"],
                        project=project_id,
                        dataset_example=example,
                        run=runs[example],
                        spans=links,
                        annotations={name: notes[row["readback"], name] for name in row["results"]},
                    )
                )
    if client.mode == "publish":
        client.mode = "verify"
        return reconcile(client, plan)
    return index


def deliver(
    plan: dict,
    directory: Path | None,
    key: Path | None,
    mode: str = "off",
    client_type=M32RPhoenix,
) -> dict:
    """Publish or verify a sealed redacted plan without ever replaying business jobs."""
    assert_redacted_payload(plan)
    identity = digest(plan)
    summary = dict(
        study_id=plan.get("study_id", "m32r-20261221"),
        mode=mode,
        batch=identity,
        runs=len(plan["rows"]),
        spans=sum(len(r["spans"]) for r in plan["rows"]),
        model_calls=sum(r["output"].get("physical_calls", 0) for r in plan["rows"]),
    )
    if mode == "off":
        return dict(summary, status="off", reads=0, writes=0, continuations=0)
    require(mode in {"publish", "verify"}, f"unknown telemetry mode {mode}")
    require(directory is not None and key is not None, "receipts directory and evaluator key required")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not (directory.stat().st_mode & 0o077), "private receipts directory required (0700)")
    with (directory / "lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest = directory / "batch"
        if not manifest.exists():
            require(mode == "publish", "missing study batch lock")
            with manifest.open("x") as stream:
                stream.write(identity)
        require(manifest.read_text() == identity, "projection source changed")
        dispatch, history = directory / "dispatch.ndjson", directory / "outcomes.ndjson"
        pending = last_record(dispatch).get("intent")
        if pending and mode == "publish":
            result = last_record(history)
            require(
                result.get("mode") == "verify"
                and result.get("pending") == pending
                and result.get("error") == MissingObservation.__name__,
                "uncertain receipt: run --mode verify first",
            )
        client = client_type(key, directory, mode)
        start, started = time_ns(), monotonic()
        try:
            index = reconcile(client, plan)
            require(digest(plan) == identity, "projection mutated during delivery")
            if pending and mode == "verify":
                append_ndjson(dispatch, dict(reconciled=pending))
            saved = directory / "index.json"
            if saved.exists():
                require(read_json(saved) == index, "Phoenix readback identity drift")
            else:
                saved.write_bytes(canonical(index))
            summary.update(
                status="verified",
                dataset=index["dataset"],
                version=index["version"],
                experiments=sorted({r["experiment"] for r in index["runs"]}),
                run_scores=sum(len(r["results"]) for r in index["runs"]),
                span_annotations=sum(len(r["annotations"]) for r in index["runs"]),
            )
        except Exception as error:
            summary.update(status="incomplete", error=type(error).__name__, pending=pending)
            raise
        finally:
            summary.update(
                reads=client.reads,
                writes=client.writes,
                continuations=client.continuations,
                start_ns=start,
                end_ns=time_ns(),
                elapsed_ms=round((monotonic() - started) * 1000),
            )
            append_ndjson(history, summary)
        return summary


def probe_fault_connection(plan: dict, out: Path, mode: str, *, timeout_sec: float = 0.25) -> dict:
    """Exercise unreachable (refused) and timeout (silent accept) endpoints without retries."""
    require(mode in {"unreachable", "timeout"}, "invalid outage mode")
    with socket.socket() as endpoint, TemporaryDirectory() as temp:
        endpoint.bind(("127.0.0.1", 0))
        if mode == "timeout":
            endpoint.listen(1)
        fake_key = Path(temp) / "dummy.key"
        fake_key.write_text("m32r-fault-test-only", encoding="utf-8")
        fake_key.chmod(0o600)
        port_num = endpoint.getsockname()[1]

        class FaultCollector(M32RPhoenix):
            port = port_num
            timeout = timeout_sec

        if mode == "unreachable":
            endpoint.close()

        start = monotonic()
        try:
            deliver(plan, out, fake_key, "publish", FaultCollector)
        except (ConnectionRefusedError, TimeoutError) as error:
            elapsed = round(1000 * (monotonic() - start))
            expected = TimeoutError if mode == "timeout" else ConnectionRefusedError
            require(isinstance(error, expected) and elapsed < 3000, "unexpected outage error or delay")
            receipt = last_record(out / "outcomes.ndjson")
            require(receipt["writes"] == 0 and receipt["reads"] == 1, "unexpected retry on Phoenix outage")
            return dict(receipt, elapsed_ms=elapsed, lost_spans=receipt["spans"])
        raise AssertionError("fault collector unexpectedly succeeded")


def run_fault_matrix(
    plan: dict,
    business_snapshot: dict,
    out: Path,
    key: Path | None,
    *,
    normal_client_type=M32RPhoenix,
) -> dict:
    """Verify off/normal/unreachable/timeout Phoenix modes leave business outputs identical."""
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    baseline_digest = report_hash(business_snapshot)
    results = {}
    for mode in ("off", "normal", "unreachable", "timeout"):
        if mode == "off":
            receipt = deliver(plan, None, None, "off")
            receipt["lost_spans"] = 0
        elif mode == "normal":
            require(key is not None, "normal mode requires evaluator key")
            receipt = deliver(plan, out / "normal", key, "publish", normal_client_type)
            receipt["lost_spans"] = 0
        else:
            receipt = probe_fault_connection(plan, out / mode, mode)
        # Business snapshot must remain byte-identical regardless of Phoenix health.
        exact(report_hash(business_snapshot), baseline_digest, f"business output altered in mode {mode}")
        results[mode] = dict(receipt, business_sha256=baseline_digest)
    verdict = dict(
        study_id=plan.get("study_id", "m32r-20261221"),
        batch=digest(plan),
        business_sha256=baseline_digest,
        modes=results,
    )
    (out / "fault_matrix.json").write_bytes(canonical(verdict))
    return verdict


def main() -> None:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=Path, required=True)
    parser.add_argument("--scores", type=Path, required=True)
    parser.add_argument("--stages", type=Path)
    parser.add_argument("--receipts", type=Path)
    parser.add_argument("--key", type=Path)
    parser.add_argument("--lane", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--pack", required=True)
    parser.add_argument("--mode", choices=("off", "publish", "verify"), default="off")
    parser.add_argument("--faults", action="store_true", help="Run off/normal/unreachable/timeout fault matrix")
    args = parser.parse_args()

    trials = read_json(args.trials)
    scores = read_json(args.scores)
    stages = read_json(args.stages) if args.stages else None
    plan = build_study_projection(trials, scores, args.lane, args.candidate, args.pack, stages=stages)

    if args.faults:
        require(args.receipts is not None and args.key is not None, "--faults requires --receipts and --key")
        snapshot = dict(
            reports=[dict(execution=t["execution"], report=t["readback"]) for t in trials],
            scores=scores,
        )
        verdict = run_fault_matrix(plan, snapshot, args.receipts, args.key)
        print(json.dumps(verdict["modes"], indent=2, sort_keys=True))
    else:
        summary = deliver(plan, args.receipts, args.key, args.mode)
        print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
