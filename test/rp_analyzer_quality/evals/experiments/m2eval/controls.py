"""Confirm B1 parity and recover only a proven missing projection."""

from pathlib import Path

from ...m22.audit import check_charges, check_publication
from ...m22.grades import check, same, verify_report
from ..m21.public import digest, phoenix, save
from ..m22.trace import deliver
from .projection import approved_inputs, load, submission
from .registration import export, inspect_trace, pin


CONTROL = "B1_complete"


def parity(slot: Path, case: dict) -> dict:
    observed, grade = load(slot / "observations.json"), load(slot / "grade.json")
    sql = observed["sql"]
    check_publication(sql, observed["replies"], True)
    costs = check_charges(sql["attempts"], observed["journal"], limit=24, sent=False, reserved=False)
    check(observed["exits"] == [-9, 0] and sql["job"]["used"] == costs["attempts"]
          and grade["grade"] == 1, "unsuccessful control")
    ordered = [[r[k] for k in ("generation", "seq", "operation", "path", "outcome")] for r in sql["attempts"]]
    logical = [[r[k] for k in ("generation", "step", "operation", "target")] for r in sql["actions"]]
    result = verify_report(observed["replies"][0]["result"], case, "complete")
    return dict(costs=costs, commits=len(sql["history"]), result=result, grade=grade["dimensions"],
                reads=digest([ordered, logical]))


def missing(project: str, trace_id: str) -> bool:
    try:
        return not phoenix(f"projects/{project}/spans?trace_id={trace_id}")["data"]
    except RuntimeError as error:
        if str(error) == "Phoenix HTTP 404":
            return True  # New isolated project before its first successful export.
        raise


def faults(args, plan: dict, arms: dict, *, publish: bool) -> dict:
    bundle = approved_inputs(args.inventory, plan)
    pair, = [p for p in bundle["pairs"] if p["key"] == CONTROL]
    case = bundle["sources"][pair["source"]]
    off, failed = [args.controls / mode / CONTROL for mode in ("off", "failed")]
    normal = args.folder / "candidate" / CONTROL
    check(not any(off.glob("*.timing")) and not any(off.glob("*.events.jsonl")), "observation not off")
    actual = parity(normal, case)
    owners = set()
    for slot in (off, normal, failed):
        same(parity(slot, case), actual, "control drift")
        owners.update(load(slot / "observations.json")["pids"])
    check(len(owners) == 6, "reused worker")
    working = arms["candidate"][CONTROL].traces
    project = load(args.receipts / "candidate.json")["project_name"]
    receipts = load(args.receipts / "candidate" / CONTROL / "traces.json")
    for receipt, trace in zip(receipts, working, strict=True):
        inspect_trace(project, receipt["trace_id"], trace)
    traces = submission(failed, "candidate", pair, case, plan).traces
    folder = args.receipts / "faults"
    project = "Experiment-" + digest(["fault", traces[0].fields["job"]])[:24]
    if publish:
        folder.mkdir(mode=0o700, exist_ok=True)
        pin(folder / "project.json", dict(project_name=project))
        pin(folder / "off.json", deliver(None, project, "off"))
        if not (folder / "failed.json").exists():
            save(folder / "failed.json", [deliver(t, project, "failed") for t in traces])
    same(load(folder / "off.json"), dict(export="off", trace_id=None, spans=0, lost_spans=0), "off receipt")
    rejected = load(folder / "failed.json")
    for receipt, trace in zip(rejected, traces, strict=True):
        check(receipt["export"] == "failed" and receipt["error"] in {"refused", "timeout"}
              and receipt["lost_spans"] == receipt["spans"] == 1 + len(trace.children)
              and missing(project, receipt["trace_id"]), "unresolved delivery")
        trace.fields["registration"] = "replay"
    if publish:
        pin(folder / "replayed.json", [export(folder / f"replay-{i}.json", project, t) for i, t in enumerate(traces)])
    replayed = load(folder / "replayed.json")
    for receipt, trace in zip(replayed, traces, strict=True):
        check(receipt["lost_spans"] == 0 and receipt["spans"] == 1 + len(trace.children)
              and inspect_trace(project, receipt["trace_id"], trace) == receipt["span_id"], "missing replay")
    return dict(parity=actual, project=project, off=0, lost=sum(r["spans"] for r in rejected),
                replayed=sum(r["spans"] for r in replayed))
