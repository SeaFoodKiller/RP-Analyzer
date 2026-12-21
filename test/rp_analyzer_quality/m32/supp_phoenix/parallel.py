"""Publish disjoint Phoenix projects concurrently. An interrupted group blocks all blind retries."""

from concurrent.futures import ThreadPoolExecutor
import fcntl
from pathlib import Path
from threading import Lock
from time import monotonic
from urllib.parse import quote

from rp_analyzer_quality.m31.telemetry.publish import MissingObservation, canonical, digest, require
from ..telemetry.collect import LocalPhoenix, annotations, compare_runs, experiments, reconcile_spans
from ..telemetry.publish import append, last_record
from ..telemetry.project import read

_delivery = Lock()


class ProjectClient(LocalPhoenix):
    """Separate dispatch journals per experiment, with a combined receipt ledger for independent audit."""

    def record(self, action: str, start_ns: int, **ids: str) -> None:
        from time import time_ns
        event = dict(action=action, start_ns=start_ns, end_ns=time_ns(), **ids)
        with _delivery, (self.directory.parent / "delivery.ndjson").open("ab") as stream:
            stream.write(canonical(event) + b"\n")


def project(client: ProjectClient, entry: dict, cases: dict, rows: list[dict]) -> list[dict]:
    endpoint = "projects/" + quote(entry["project_name"], safe="")
    project_id = client.get(endpoint)["data"]["id"]
    # Existing collectors batch up to 250 spans and 50 annotated endpoints per request.
    nodes = reconcile_spans(client, endpoint, [s for row in rows for s in row["spans"]])
    runs = compare_runs(client, entry, cases, rows)
    notes = annotations(client, endpoint, rows)
    if client.mode == "publish":
        return []
    checked = []
    for row in rows:
        case = cases[row["example"]]
        links = [dict(span, node=nodes[span["context"]["span_id"]]) for span in row["spans"]]
        checked.append(dict(row, experiment=entry["id"], project=project_id, dataset_example=case,
                            run=runs[case], spans=links,
                            annotations={name: notes[row["readback"], name] for name in row["results"]}))
    return checked


def reconcile(plan: dict, directory: Path, key: Path, mode: str, clients: list) -> dict:
    control = LocalPhoenix(key, directory, mode)
    clients.append(control)
    require(control.get("user")["data"]["role"] == "SYSTEM", "unexpected evaluator identity")
    versions, cases, entries = experiments(control, plan)
    work = []
    for name in sorted(entries):
        group = directory / name
        group.mkdir(mode=0o700, exist_ok=True)
        client = ProjectClient(key, group, mode)
        clients.append(client)
        rows = [r for r in plan["rows"] if f'{r["arm"]}-{r["rep"]}' == name]
        work.append((client, entries[name], cases, rows))
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(project, *job) for job in work]
        runs = [r for future in futures for r in future.result()]
    return dict(versions, runs=runs)


def deliver(plan: dict, root: Path, lane: str, mode: str) -> dict:
    identity = digest(plan)
    summary = dict(mode=mode, batch=identity, runs=len(plan["rows"]),
                   examples=len(plan["examples"]), spans=sum(len(r["spans"]) for r in plan["rows"]),
                   model_calls=sum(r["output"].get("physical_calls", 0) for r in plan["rows"]))
    if mode == "off":
        return dict(summary, reads=0, writes=0)
    require(mode in ("verify", "publish") and lane in ("confirmation", "development", "faults"), "unsupported delivery")
    directory = root / "phoenix" / lane
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(not directory.stat().st_mode & 0o077, "private directory required")
    key = root.parent / "lab/phoenix/evaluator.key"
    with (directory / "lock").open("a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest, journal = directory / "batch", directory / "outcomes.ndjson"
        if not manifest.exists():
            require(mode == "publish", "no batch to verify")
            with manifest.open("x") as stream:
                stream.write(identity)
        require(manifest.read_text() == identity, "study drift")
        prior = last_record(journal)
        if prior and mode == "publish":
            require(prior.get("status") == "verified" or (prior.get("mode") == "verify"
                    and prior.get("error") == MissingObservation.__name__), "verify before repair")
        append(journal, dict(summary, status="started"))
        clients = []
        start = monotonic()
        try:
            if mode == "publish":
                reconcile(plan, directory, key, mode, clients)
            index = reconcile(plan, directory, key, "verify", clients)
            saved = directory / "index.json"
            if saved.exists():
                require(read(saved) == index, "Phoenix identity drift")
            else:
                saved.write_bytes(canonical(index))
            summary.update(status="verified", dataset=index["dataset"], version=index["version"],
                           experiments=sorted({r["experiment"] for r in index["runs"]}),
                           run_scores=sum(len(r["results"]) for r in index["runs"]),
                           span_annotations=sum(len(r["annotations"]) for r in index["runs"]))
        except Exception as error:
            summary.update(status="incomplete", error=type(error).__name__)
            raise
        finally:
            summary.update(elapsed_ms=round((monotonic() - start) * 1000),
                           **{name: sum(getattr(c, name) for c in clients)
                              for name in ("reads", "writes", "continuations")})
            append(journal, summary)
        return summary
