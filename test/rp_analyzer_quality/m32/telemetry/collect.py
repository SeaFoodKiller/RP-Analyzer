"""Reconcile Phoenix 23 collections. An ambiguous write always returns control to the caller."""

from datetime import datetime
from http.client import HTTPConnection
from itertools import batched
import json
from time import monotonic, sleep, time_ns
from urllib.parse import quote, urlencode

from rp_analyzer_quality.m31.telemetry.publish import Phoenix, canonical, digest, exact, require, unique


class LocalPhoenix(Phoenix):
    """Reuse the M3.1 intent log and key boundary. Pin the new dedicated loopback listener."""
    port = 16231
    timeout = 5
    page_size = 100
    continuations = 0

    def request(self, path: str, body: dict | None = None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=self.timeout)
        try:
            conn.request("GET" if body is None else "POST", "/v1/" + path,
                         None if body is None else canonical(body),
                         {"Authorization": "Bearer " + self.key, "Content-Type": "application/json"})
            response = conn.getresponse()
            if not 200 <= response.status < 300:
                raise RuntimeError(f"Phoenix HTTP {response.status}")
            return json.load(response, object_pairs_hook=unique)
        finally:
            conn.close()

    def record(self, action: str, start_ns: int, **ids: str) -> None:
        """Local delivery evidence. The evaluator's trace stays sealed after scoring."""
        event = dict(action=action, start_ns=start_ns, end_ns=time_ns(), **ids)
        with (self.directory / "delivery.ndjson").open("ab") as stream:
            stream.write(canonical(event) + b"\n")

    def inventory(self, path: str, **filters) -> list:
        rows, seen = [], set()
        query = dict(filters, limit=self.page_size)
        while True:
            page = self.get(path + "?" + urlencode(query, doseq=True))
            data, cursor = page["data"], page["next_cursor"]
            require(type(data) is list and len(data) <= query["limit"], "partial Phoenix inventory")
            rows.extend(data)
            if cursor is None:
                return rows
            require(type(cursor) is str and cursor and cursor not in seen and len(data) == query["limit"]
                    and len(seen) < 10000, "truncated page or repeated cursor")
            seen.add(cursor)
            self.continuations += 1
            query["cursor"] = cursor


def experiments(client: LocalPhoenix, plan: dict, *, created: bool = False) -> tuple[dict, dict, dict]:
    """One anonymous input per example. Strategy and repetition live only on experiments."""
    batch = digest(plan)
    name = f'm32-{plan["lane"]}-{batch[:20]}'
    inputs = [dict(example=e) for e in plan["examples"]]
    datasets = client.inventory("datasets", name=name)
    if not datasets:
        require(not created, "dataset missing after write")
        client.write("datasets/upload?sync=true", dict(name=name, action="create", inputs=inputs))
        datasets = client.inventory("datasets", name=name)
    dataset, = datasets
    require(dataset["name"] == name and not dataset["metadata"] and dataset["example_count"] == len(inputs),
            "dataset identity")
    root = "datasets/" + dataset["id"]
    contents = client.get(root + "/examples")["data"]
    cases = {}
    for case in contents["examples"]:
        require(not case["output"] and not case["metadata"] and not case["source"] and case["input"] in inputs,
                "reference leakage or input drift")
        cases[case["input"]["example"]] = case["id"]
    require(len(contents["examples"]) == len(cases) == len(inputs), "example inventory")
    metadata = {k: plan[k] for k in ("lane", "candidate", "pack", "grader")}
    versions = dict(dataset=dataset["id"], version=contents["version_id"], batch=batch, **metadata)
    groups = sorted({(row["arm"], row["rep"]) for row in plan["rows"]})
    expected = {f"{arm}-{rep}": dict(metadata, batch=batch, arm=arm, rep=rep) for arm, rep in groups}
    endpoint = root + "/experiments"
    found = {}
    for entry in client.inventory(endpoint):
        key = entry["name"]
        require(key in expected and key not in found and entry["dataset_id"] == versions["dataset"]
                and entry["dataset_version_id"] == versions["version"] and entry["repetitions"] == 1
                and not entry["description"], "experiment identity")
        exact(entry["metadata"], expected[key], "experiment metadata")
        found[key] = entry
    missing = expected.keys() - found.keys()
    require(not created or not missing, "experiment missing after write")
    for key in sorted(missing):
        client.write(endpoint, dict(name=key, repetitions=1, version_id=versions["version"], metadata=expected[key]))
    if missing:
        return experiments(client, plan, created=True)
    return versions, cases, found


def same_times(record: dict, expected: dict) -> None:
    for key in ("start_time", "end_time"):
        require(datetime.fromisoformat(record[key]) == datetime.fromisoformat(expected[key]), "timestamp drift")


def reconcile_spans(client: LocalPhoenix, project: str, spans: list[dict]) -> dict:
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
            for field in ("name", "span_kind", "attributes", "events", "parent_id", "context",
                          "status_code", "status_message"):
                exact(received[field], expected[field], "span or exception drift")
            same_times(received, expected)
            found[sid] = received["id"]
        missing = [v for k, v in by_id.items() if k not in found]
        if not missing:
            return found
        if not submitted:
            for group in batched(missing, 250):
                receipt = client.write(endpoint, {"data": group})
                require(receipt["total_received"] == receipt["total_queued"] == len(group), "partial queue")
            submitted = True
        if monotonic() > deadline:
            raise TimeoutError("span indexing")
        sleep(0.25)


def annotations(client: LocalPhoenix, project: str, rows: list[dict]) -> dict:
    """Anchor all six CODE outcomes to the authorized projection, even N/A with null score."""
    expected = {(row["readback"], key): result for row in rows for key, result in row["results"].items()}
    found = {}
    started = time_ns()
    for group in batched([r["readback"] for r in rows], 50):
        for note in client.inventory(project + "/span_annotations", span_ids=group):
            key = (note["span_id"], note["name"])
            require(key in expected and key not in found and not note["metadata"]
                    and note["identifier"] == "m32-code" and note["annotator_kind"] == "CODE",
                    "unexpected span annotation")
            check_result(note["result"], expected[key])
            found[key] = note["id"]
            if client.mode == "verify":
                client.record("read_annotation", started, span=key[0], metric=key[1], annotation=note["id"])
    missing = [dict(span_id=k[0], name=k[1], result=v, identifier="m32-code", annotator_kind="CODE")
               for k, v in expected.items() if k not in found]
    if missing:
        client.write("span_annotations?sync=true", {"data": missing})
    return found


def check_result(actual: dict, expected: dict) -> None:
    value = actual.get("score")
    require((value is None or type(value) in (float, int)) and value == expected["score"]
            and all(actual[k] == expected[k] for k in ("label", "explanation")), "CODE mismatch")


def compare_runs(client: LocalPhoenix, entry: dict, cases: dict, rows: list[dict]) -> dict:
    root = "experiments/" + entry["id"]
    started = time_ns()
    runs = client.inventory(root + "/runs")
    by_case = {r["dataset_example_id"]: r for r in runs}
    exported = client.get(root + "/json") if runs else []
    by_output = {r["example_id"]: r for r in exported}
    require(len(runs) == len(by_case) == len(exported) == len(by_output) and
            by_case.keys() == by_output.keys() <= set(cases.values()), "incomplete run inventory")
    failed = sum(bool(run["error"]) for run in runs)
    require(entry["failed_run_count"] == failed and entry["successful_run_count"] == len(runs) - failed
            and entry["missing_run_count"] == len(rows) - len(runs), "experiment totals")
    pending, ids = [], {}
    for row in rows:
        case = cases[row["example"]]
        run = by_case.get(case)
        task = dict(trace_id=row["workers"][-1], start_time=row["start"], end_time=row["end"])
        grading = row["evaluation"]
        timing = dict(trace_id=grading["context"]["trace_id"], start_time=grading["start_time"],
                      end_time=grading["end_time"])
        found = set()
        if run:
            observed = by_output[case]
            for view in (run, observed):
                same_times(view, task)
                exact(view["output"], row["output"], "wrong report")
                require(view["trace_id"] == task["trace_id"] and view["repetition_number"] == 1
                        and view["error"] == row["output"].get("terminal_status"), "wrong execution")
            require(run["experiment_id"] == entry["id"] and observed["input"] == dict(example=row["example"])
                    and not observed["reference_output"], "wrong example")
            for grade in observed["annotations"]:
                name = grade["name"]
                require(name in row["results"] and name not in found and grade["annotator_kind"] == "CODE"
                        and not grade["error"] and not grade["metadata"] and grade["trace_id"] == timing["trace_id"],
                        "wrong score assignment")
                same_times(grade, timing)
                check_result(grade, row["results"][name])
                found.add(name)
                if client.mode == "verify":
                    client.record("read_code", started, run=run["id"], metric=name, trace=grade["trace_id"])
            ids[case] = run["id"]
        pending.append((case, row, task, timing, found))
    for case, row, task, timing, found in pending:
        if case not in ids:
            receipt = client.write(root + "/runs", dict(task, dataset_example_id=case, repetition_number=1,
                                                       output=row["output"], error=row["output"].get("terminal_status")))
            ids[case] = receipt["data"]["id"]
        for name, result in row["results"].items():
            if name not in found:
                started = time_ns()
                body = dict(timing, experiment_run_id=ids[case], name=name, annotator_kind="CODE", result=result)
                receipt = client.write("experiment_evaluations", body)
                client.record("write_code", started, run=ids[case], metric=name, trace=timing["trace_id"],
                              evaluation=receipt["data"]["id"])
    return ids


def reconcile(client: LocalPhoenix, plan: dict) -> dict:
    require(client.get("user")["data"]["role"] == "SYSTEM", "unexpected evaluator identity")
    versions, cases, entries = experiments(client, plan)
    index = dict(versions, runs=[])
    for key, entry in entries.items():
        rows = [r for r in plan["rows"] if f'{r["arm"]}-{r["rep"]}' == key]
        project = "projects/" + quote(entry["project_name"], safe="")
        project_id = client.get(project)["data"]["id"]
        nodes = reconcile_spans(client, project, [s for row in rows for s in row["spans"]])
        runs = compare_runs(client, entry, cases, rows)
        notes = annotations(client, project, rows)
        if client.mode == "verify":
            for row in rows:
                example = cases[row["example"]]
                links = [dict(span, node=nodes[span["context"]["span_id"]]) for span in row["spans"]]
                index["runs"].append(dict(
                    row, experiment=entry["id"], project=project_id, dataset_example=example,
                    run=runs[example], spans=links,
                    annotations={name: notes[row["readback"], name] for name in row["results"]},
                ))
    if client.mode == "publish":
        client.mode = "verify"
        return reconcile(client, plan)
    return index
