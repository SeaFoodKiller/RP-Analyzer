"""Project only admitted public observations. No worker, application or model imports."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re

from ...m22.fix03_regrade import verified_arm
from ...m22.grades import check, same, snapshot
from ..m13.observation import Measurement
from ..m21.public import digest, example
from ..m21.trace import ENUMS, NAMES, project_fields
from ..m22.trace import marker


BASE = "b993983a97413c9b52465d533f34c27d3f26d130"
INPUTS = "d449fb21de661db357110e1b75db7f54af3a72649f888a88a22d2ff459e3a215"
CANARY = "M2EVAL-PRIVATE-CANARY"
ARMS = ("baseline", "candidate")
DIMENSIONS = ("attempt", "scope", "coverage", "citation", "strength", "authorization",
              "budget", "stop", "publication", "advice")
OPERATIONS = NAMES | {
    "admit": "Admit job", "claim": "Claim revision", "put": "Persist checkpoint",
    "resume": "Restore checkpoint", "decision": "Record claim decision", "publish": "Commit report",
}


def load(path: Path) -> dict:
    return json.loads(path.read_bytes())


def approved_inputs(inventory: Path, plan: dict) -> dict:
    data = inventory.read_bytes()
    same(sha256(data).hexdigest(), INPUTS, "not the admitted inventory")
    check(plan["inputs"] == INPUTS and re.fullmatch("[a-f0-9]{64}", plan["grader"]), "comparison contract")
    versions = plan["revisions"]
    check(versions["baseline"] == BASE and versions["candidate"] != BASE
          and re.fullmatch("[a-f0-9]{40}", versions["candidate"]), "application revisions")
    bundle = json.loads(data)
    same(plan["keys"], [p["key"] for p in bundle["pairs"]], "trial inventory")
    check(type(plan["repeat"]) is int and plan["repeat"] == 1
          and re.fullmatch("[a-f0-9]{64}", plan["driver"]), "driver")
    return bundle


def public_input(pair: dict, source: dict) -> dict:
    """The frozen inventory supplies the fault schedule, never an expected answer."""
    alias = digest([INPUTS, pair])[:12]
    if pair["checkpoint"] == "none":
        return example(alias, source)
    return dict(example=alias, task="Investigate the original failure", http_limit=24,
                restart_after=pair["checkpoint"], change=pair["change"], source=pair["source"])


def references(result: dict) -> dict:
    """Keep only ordinal aliases for references still present at submission."""
    original = result["request"]["attemptId"]
    aliases = {f"item:{original}": "Original"}
    owners = [r["itemId"] for r in result["steps"] if r.get("operation") == "logs" and r["itemId"] != original]
    for i, owner in enumerate(dict.fromkeys(owners)):
        aliases[f"item:{owner}"] = f"Child {chr(65+i)}"
    for i, row in enumerate(result["evidence"], 1):
        ref = row["id"]
        if row["source"] == "items":
            aliases.setdefault(ref, f"Related {i}")
        elif row["source"] == "logs":
            owner = aliases.get(f"item:{row['itemId']}")
            if owner:
                aliases[ref] = owner + (" assertion" if "assertion" in row else " query")
    return aliases


def timed(name: str, start: int, end: int, raw: dict, aliases: dict) -> Measurement:
    check(name in OPERATIONS and type(start) is int and type(end) is int and 0 < start <= end, "measurement")
    # Probe accidental automatic capture with non-allowlisted synthetic fields.
    fields = project_fields(dict(raw, **{"input.value": CANARY, "exception.message": CANARY}), aliases)
    fields.pop("transport", None)  # Do not count graph reads again as SDK tool calls.
    if not fields.get("refs"):
        fields.pop("refs", None)
    if name in ("put", "resume"):
        check(raw["version"] == "recovery-1" and type(raw["generation"]) is int
              and raw["generation"] in (1, 2) and raw["checkpoint_id"], "checkpoint")
        fields.update(version=raw["version"], generation=raw["generation"],
                      checkpoint=digest(["checkpoint", raw["checkpoint_id"]])[:24])
        if name == "resume":
            check(raw["hit"] is True, "checkpoint miss")
            fields["checkpoint_hit"] = True
    if name == "publish" and raw.get("outcome") == "committed":
        fields["outcome"] = "committed"
    labels = [OPERATIONS[name]]
    for field in ("operation", "target", "claim", "outcome"):
        if field in fields:
            labels.append(fields[field])
    if "page" in fields:
        labels.append(f"page {fields['page']}")
    return Measurement(" · ".join(labels), start, end, dict(source="measured", stage=name, **fields))


def recorded_decisions(row: dict, aliases: dict) -> list[Measurement]:
    """M2.1 timers contain real operation intervals and instantaneous claim events."""
    points = [timed(row["operation"], row["started"], row["ended"], row["fields"], aliases)]
    for stamp, recorded in row["events"]:
        point = timed("decision", stamp, stamp, recorded, aliases)
        point.fields.update(source="recorded", event=point.fields.pop("stage"))
        points.append(point)
    for child in row["children"]:
        points.extend(recorded_decisions(child, aliases))
    return points


def read_lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def worker_points(slot: Path, observed: dict, execution: str, aliases: dict) -> list[Measurement]:
    pid = observed["pids"][execution]
    check(type(pid) is int and re.fullmatch("[a-f0-9]{32}", execution), "worker identity")
    events = read_lines(slot / f"{execution}.events.jsonl")
    job = observed["sql"]["job"]["job"]
    check(events and all(row["execution"] == execution and row["pid"] == pid and row["job"] == job
                         and row["revision"] == 1 for row in events), "mixed event records")
    check(events[0]["event"] == "admitted" and events[-1]["event"] in ("killed", "finished"), "window")
    points = []
    for i, event in enumerate(events, 1):
        point = marker(dict(event, debug=CANARY), i)
        point.fields["source"] = "recorded"
        if event["event"] == "checkpoint" and event.get("operation") in {"review1", "review2"}:
            point.fields["operation"] = event["operation"]
        points.append(point)
    for row in read_lines(slot / f"{pid}.timing"):
        operation = timed(row["name"], row["start_ns"], row["end_ns"], row["fields"], aliases)
        if row["name"] in ("put", "resume"):
            # A reservation is charged before dispatch. Include the prefix from the previous worker.
            slots = [event["seq"] for event in events
                     if event["event"] == "reserved" and event["time_ns"] <= operation.end_ns]
            operation.fields["remaining"] = 24 - max(slots) if slots else events[0]["remaining"]
        points.append(operation)
    return points


def window(points: list[Measurement], common: dict, execution: str) -> Measurement:
    points.sort(key=lambda p: p.start_ns)
    for i, point in enumerate(points, 1):
        point.fields["order"] = i
    attrs = dict(common, source="window", execution=digest(["execution", execution])[:24])
    return Measurement("Observed execution window", points[0].start_ns, max(p.end_ns for p in points), attrs, points)


def recovery(slot: Path, observed: dict, aliases: dict, common: dict) -> list[Measurement]:
    saved = observed["before"]["job"]
    current = observed["sql"]["job"]
    same(observed["exits"], [-9, 0], "interruption")
    check(saved["job"] == current["job"] and saved["version"] == current["version"] == "recovery-1"
          and saved["revision"] == current["revision"] == 1 and len(observed["pids"]) == 2, "recovery binding")
    checkpoint = digest(["checkpoint", saved["checkpoint_id"]])[:24]
    traces = []
    for index, record in enumerate((saved, current), 1):
        points = worker_points(slot, observed, record["execution"], aliases)
        check(record["generation"] == index and type(record["used"]) is int and 0 <= record["used"] <= 24,
              "recovery accounting")
        fields = dict(common, version=record["version"], generation=index, checkpoint=checkpoint,
                      remaining=24 - record["used"])
        required = {"admit", "claim", "put", "rp_request"}
        if traces:
            fields["previous_execution"] = traces[0].fields["execution"]
            required.update({"resume", "publish"})
        else:
            required.add("bind_failed_attempt")
        check(required <= {p.fields.get("stage") for p in points}, "missing operation")
        saves = [p.fields["checkpoint"] for p in points if p.fields.get("stage") == ("put" if index == 1 else "resume")]
        same(saves[-1], checkpoint, "wrong checkpoint")
        traces.append(window(points, fields, record["execution"]))
    check(traces[0].end_ns <= traces[1].start_ns, "overlap")
    return traces


@dataclass
class Trial:
    example: dict
    output: dict
    start_ns: int
    end_ns: int
    traces: list[Measurement]
    audit: Measurement
    scores: dict


def assessment(grade: dict, identity: dict, grader: str) -> tuple[Measurement, dict]:
    same(grade["grader"], grader, "wrong grade revision")
    scores = grade["dimensions"]
    check(set(scores) == set(DIMENSIONS) and all(type(x) is bool for x in scores.values())
          and type(grade["grade"]) is int and grade["grade"] == int(all(scores.values())), "invalid CODE grade")
    start, end = grade["start_ns"], grade["end_ns"]
    check(type(start) is int and type(end) is int and 0 < start <= end, "grade timing")
    attrs = dict(identity, source="measured", evaluator="CODE", grader=grader, audit=grade["grade"])
    return Measurement("Independent code audit", start, end, attrs), dict(scores, audit=bool(grade["grade"]))


def submission(slot: Path, arm: str, pair: dict, case: dict, plan: dict,
               *, receipt: tuple[dict, dict] | None = None) -> Trial:
    observed, grade = receipt or (load(slot / "observations.json"), load(slot / "grade.json"))
    task = public_input(pair, case)
    output = dict(task="executed", registration="replay")
    native = pair["checkpoint"] != "none"
    if native:
        sql = observed["sql"]
        job = sql["job"]
        reply, = observed["replies"]
        check(reply["status"] == "committed" and reply["execution"] == job["execution"]
              and job["snapshot"] == snapshot(case) and job["spec"]["target"] == case["target"]
              and len(sql["history"]) == len(sql["reports"]) == 1, "not an approved publication")
        attempts = sql["attempts"]
        identity = [r for r in attempts if r["operation"] == "identity"]
        check(identity and all(r["outcome"] == "ok" for r in identity)
              and attempts[-1] == identity[-1] and identity[-1]["execution"] == job["execution"], "lost authority")
        barrier, = observed["barriers"]
        expected = {"review_items": ("checkpoint", "review1"), "review_a": ("checkpoint", "review2"),
                    "b1": ("saved", "logs"), "publish": ("before_commit", None)}
        same((barrier["event"], barrier.get("operation")), expected[pair["checkpoint"]], "wrong checkpoint boundary")
        injection = observed["injection"]
        check((injection is None and pair["checkpoint"] == "b1")
              or (injection and injection["mutation"] == pair["change"]), "wrong schedule")
        check(len(attempts) == job["used"], "inconsistent physical count")
        output.update(commits=1, attempts=len(attempts), identity=len(identity),
                      business=len(attempts)-len(identity), remaining=24-len(attempts))
        result, link = reply["result"], job["job"]
    else:
        result = observed["result"]
        link = result["request"]["investigationId"]
        check(result["request"]["authority"] == "offline-reader"
              and observed["returns"][-1]["outcome"] == task["available_reads"][0]["source"], "wrong replay")
    job_id = digest(["job", link])[:24]
    revision = digest([job_id, 1])[:24]
    common = dict(job=job_id, revision=revision, example=task["example"], arm=arm,
                  revision_sha=plan["revisions"][arm], **{"session.id": revision})
    aliases = references(result)
    if native:
        traces = recovery(slot, observed, aliases, common)
    else:
        traces = [window(recorded_decisions(observed["measured"], aliases), common, link)]
    report = result["report"]
    stop = report["stopReason"]
    check(stop in ENUMS["reason"] | {"not_found"} and (not native or stop not in {"denied", "conflict"}),
          "withdrawn report")
    projected = project_fields(dict(report, comment=CANARY), {})
    limits = ENUMS["reason"] | {"not_found", "invalid_child", "invalid_query_time", "invalid_time"}
    output.update(stop=stop, facts=projected["facts"], reads=sum(s["action"] == "run" for s in result["steps"]),
                  limitations=[v for v in report["limitations"] if v in limits])
    output["logs"] = [project_fields(dict(outcome=s["outcome"], **s["coverage"]), {})
                      for s in result["steps"] if s.get("operation") == "logs"]
    audit, scores = assessment(grade, dict(common, execution=traces[-1].fields["execution"]), plan["grader"])
    start, end = observed["start_ns"], observed["end_ns"]
    check(0 < start <= traces[0].start_ns and traces[-1].end_ns <= end <= audit.start_ns, "task chronology")
    return Trial(task, output, start, end, traces, audit, scores)


def prepare(inventory: Path, folder: Path) -> tuple[dict, dict]:
    plan = load(folder / "plan.json")
    bundle = approved_inputs(inventory, plan)
    arms = {}
    for arm in ARMS:
        receipts = verified_arm(folder, arm, bundle, plan)
        arms[arm] = {
            p["key"]: submission(folder / arm / p["key"], arm, p, bundle["sources"][p["source"]], plan,
                                 receipt=receipts[p["key"]])
            for p in bundle["pairs"]
        }
    executions = [trace.fields["execution"] for rows in arms.values() for trial in rows.values() for trace in trial.traces]
    check(len(executions) == len(set(executions)), "duplicate execution")
    return plan, arms
