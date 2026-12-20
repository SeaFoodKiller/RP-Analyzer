"""C05. Replay only the four development readbacks. No network, database or provider.

python -m test.rp_analyzer_quality.m31.parity --lab LAB/rp --archive-only --family J02
python -m test.rp_analyzer_quality.m31.parity --lab LAB/rp --live PROOF/live4
"""

import argparse
from copy import deepcopy
from dataclasses import asdict
from functools import partial
import json
from pathlib import Path
import re
from types import SimpleNamespace
from unittest.mock import patch

from rp_analyzer_agent.adapters.reportportal import run
from rp_analyzer_agent.adapters.reportportal.access import Target, instant, unique_fields
from rp_analyzer_agent.adapters.reportportal.durable import DurableReader
from rp_analyzer_agent.service import log_context
from rp_analyzer_agent.service.evidence import ProjectReader, ProjectSource
from rp_analyzer_agent.service.messages import Claim
from rp_analyzer_agent.service.projection import claims
from rp_analyzer_agent.understanding.baseline import explicit
from rp_analyzer_agent.understanding.contract import Visible, canonical, digest, select
from rp_analyzer_agent.understanding.interpret import interpret
from rp_analyzer_agent.understanding.provider import empty_receipt

INTENTS = {"J02": "variation adjustment", "J03": "source position",
           "J12": "whole shares", "J19": "batch readiness"}


def check(condition, reason: str):
    if not condition:
        raise ValueError(reason)


def read(path: Path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique_fields)


class ReplayLedger:
    """Keep only the projected receipts and the current generation's transient fragments."""

    def __init__(self):
        self.entries = []
        self.fragments = {}

    def journal(self):
        return self.entries

    def left(self):
        return 220 - len(self.entries), 30.0

    def cached(self, path):
        return next(((e["outcome"], e["response"]) for e in self.entries if e["path"] == path), None)

    def reserve(self, operation, path, target, page):
        self.entries.append(dict(operation=operation, path=path, target=target, page=page, purpose="observe"))

    def sent(self):
        pass

    def save(self, outcome, response=None):
        self.entries[-1].update(outcome=outcome, response=response)


class ArchiveReader(ProjectReader):
    """Use the service membership and capture rules with a simulation-only transport."""

    def __init__(self, *args, ledger):
        DurableReader.__init__(self, *args, ledger=ledger)
        self.withheld = set()
        self.text_enabled = True


def fixed_response(visible: Visible, ledger, result, source) -> str:
    """Freeze the deterministic proposals once. Replay both with and without the RP adapter."""
    selected, _, _ = select(visible)
    response = canonical(empty_receipt() | dict(raw=explicit(selected)))
    calls = []

    def replay(context, arm):
        check(arm == "B" and context == selected, "different extraction input")
        calls.append(arm)
        return json.loads(response)

    # Substitute only the outbound adapter. Keep the real verification and disclosure rules.
    fixed = result.copy()
    with patch.object(log_context, "experiment", return_value=replay):
        log_context.interpret_authorized(ledger, SimpleNamespace(log_profile="B"), {}, fixed, source)
    offline = Visible.model_validate_json(canonical(visible.model_dump()))
    report = interpret(offline, "B", replay)
    check(calls == ["B", "B"] and report["verified"] and not report["fallback"], "unused fixed response")
    check(report == interpret(visible, "A"), "fixed response changed interpretation")
    check(fixed["business"] == result["business"] | {"profile": "B"}, "fixed response changed disclosure")
    return digest(json.loads(response))


def check_spans(business: dict, owner: int, originals: dict[str, str]) -> int:
    """Check half-open offsets against raw RP text, including the scenario prefix."""
    check(business["coverage"] == "complete" and not business["fallback"], "incomplete interpretation")
    intent, = [fact for fact in business["facts"] if fact["kind"] == "intent"]
    title = f"item:{owner}"
    check(intent["evidence_refs"] == [f"{title}:cp:0-{len(originals[title])}"], "intent misses scenario text")
    spans = 0
    for fact in business["facts"]:
        for citation in fact["evidence_refs"]:
            ref, extent = citation.split(":cp:")
            start, end = map(int, extent.split("-"))
            check(ref in originals and 0 <= start < end <= len(originals[ref]), "outside original observation")
            spans += 1
    return spans


def check_capture(target: Target, pages: dict, ledger: ReplayLedger, visible: Visible, refs: dict) -> dict:
    """Independently reconstruct permissible coordinates from the archive's original subtree."""
    parent = target.original
    owners = {r["id"] for path, r in pages.items() if "/item/" in path and r.get("parent") == parent}
    check(len(owners) >= 4 and visible.coverage == "complete", "incomplete original hierarchy")
    owners.add(parent)
    originals = {f"item:{owner}": pages[f"/api/v1/{target.project}/item/{owner}"]["name"] for owner in owners}
    paths = set()
    for path, page in pages.items():
        if "/log?" not in path or not any(f"filter.eq.item={o}&" in path for o in owners):
            continue
        paths.add(path)
        for row in page["content"]:
            originals[f"item:{row['itemId']}:page:{page['page']['number']}:log:{row['id']}"] = row.get("message")
    observed = [e["path"] for e in ledger.entries if e["operation"] == "logs" and e["outcome"] == "ok"]
    check(len(paths) == len(observed) and paths == set(observed), "original page coverage differs")
    texts = visible.texts()
    check(refs.keys() == texts.keys() and all(originals.get(refs[k]) == text for k, text in texts.items()),
          "visible text differs from source")
    return {refs[k]: text for k, text in texts.items()}


def investigate_archive(locator: dict, pages: dict, *, expect_conflict=False) -> dict:
    identity = pages["/api/users"]
    project, = identity["assignedProjects"]
    launch = pages[f"/api/v1/{project}/launch/{locator['launch_id']}"]
    target = Target(identity["userId"], project, "m31", locator["launch_id"], locator["launch_uuid"],
                    locator["failed_item_id"], locator["item_uuid"], launch["startTime"], launch["endTime"])

    def recorded(path, timeout):
        return {"status": 200, "body": pages[path]}

    ledger = ReplayLedger()
    source = ProjectSource(asdict(target), transport=recorded, http_limit=220, seconds=30,
                           reader_factory=partial(ArchiveReader, ledger=ledger))
    source.limits.update(actions=8, reads=8)
    result = run(source)["investigation"]
    check(source.publication_authorized and result["report"]["stopReason"] == "complete", "incomplete replay")
    visible, refs, _ = log_context.materialize(ledger, result, source)
    log_context.interpret_authorized(ledger, SimpleNamespace(log_profile="A"), {}, result, source, only_local=True)
    business = result["business"]
    check(business["context_digest"] == digest(visible.model_dump()), "context changed on interpretation")
    kinds = {f["kind"] for f in business["facts"]}
    if expect_conflict:
        check("conflict" in kinds and not kinds & {"actual", "derived"}, "unresolved conflict")
    else:
        check({"expected", "actual"} <= kinds, "missing comparison")
    originals = check_capture(target, pages, ledger, visible, refs)
    spans = check_spans(business, target.original, originals)
    response = fixed_response(visible, ledger, result, source)
    return dict(business=business, cutoff=target.cutoff, fragments=len(visible.fragments),
                limitations=result["report"]["limitations"], advice=result["report"]["nextCheck"],
                hypotheses=[h.model_dump() for h in claims(result, "hypotheses")],
                coordinates=digest(refs), fixed_response=response, spans=spans,
                facts=[f.model_dump() for f in claims(result, "facts")]
                      + [Claim.model_validate(f).model_dump() for f in business["facts"]],
                pages=[e["target"] for e in ledger.entries if e["operation"] == "logs"])


def check_retry_isolation(locator: dict, pages: dict, original: dict) -> dict:
    """Change exactly one amount, leaving its log ID, timestamp and ownership untouched."""
    retry, = [row for path, row in pages.items() if "/item/" in path and row.get("retries")]
    check(retry["status"] == "PASSED", "missing successful retry")
    results = {}
    for role, parent in (("retry", retry["id"]), ("original", locator["failed_item_id"])):
        changed = deepcopy(pages)
        children = {row["id"] for path, row in changed.items() if "/item/" in path and row.get("parent") == parent}
        record, = [r for path, page in changed.items() if "/log?" in path for r in page["content"]
                   if r["itemId"] in children and "actual 800 HKD" in r.get("message", "")]
        record["message"] = record["message"].replace("actual 800 HKD", "actual 801 HKD")
        replay = investigate_archive(locator, changed, expect_conflict=role == "original")
        if role == "retry":
            check(not set(original["pages"]) & (children | {parent}), "read retry logs")
            check(replay == original, "retry changed original")
        else:
            check(replay["business"]["context_digest"] != original["business"]["context_digest"]
                  and replay["facts"] != original["facts"] and replay["coordinates"] == original["coordinates"],
                  "failed to detect original edit")
        results[role] = replay["business"]["context_digest"]
    return results


def check_publications(live: Path, name: str, loc: dict, replay: dict) -> int:
    jobs, contexts = read(live/"jobs.json"), read(live/"contexts.json")
    original = read(live/f"{name}.json")
    reports = [original, read(live/"restored.json")] if name == "J02" else [original]
    check(len({r["report_id"] for r in reports}) == len(reports), "duplicate report")
    for revision, report in enumerate(reports, 1):
        key = (original["investigation_id"], revision)
        job, = [j for j in jobs if (j["job"], j["revision"]) == key]
        context, = [c for c in contexts if (c["job"], c["revision"]) == key]
        check(job["state"] == "committed" and job["generation"] == revision, "unexpected execution")
        check((report["investigation_id"], report["revision"]) == key and report["outcome"] == "COMPLETE"
              and report["project"] == "clearing" and all(report[k] == loc[k] for k in ("launch_id", "failed_item_id"))
              and instant(report["cutoff"]) == instant(replay["cutoff"]), "different target")
        check(context["observations"]["context_digest"] == replay["business"]["context_digest"],
              f"{name} visible context differs")
        check(context["observations"] == replay["business"], f"{name} observations or decisions differ")
        check(report["facts"] == replay["facts"], f"{name} published facts or spans differ")
        business = replay["business"]
        check(report["hypotheses"] == replay["hypotheses"], "different hypotheses")
        limitations = replay["limitations"] + business["omissions"] + [gap.replace(" ", "_") for gap in business["gaps"]]
        if business["reason"]:
            limitations.append(business["reason"])
        check(set(limitations) == set(report["limitations"]), "different reported limitations")
        check(report["next_check"] == (" ".join(business["next_check"]) or replay["advice"]), "different advice")
    return len(reports)


def verify(lab: Path, live: Path | None, family: str | None = None) -> dict:
    locators = read(lab/"locators.json")
    results = {}
    for name in (family,) if family else INTENTS:
        loc = locators[name]
        relative = loc["readback"]
        check(re.fullmatch(name + r"-[a-f0-9]{32}/readback\.json", relative)
              and (lab/relative).resolve() == lab.resolve()/relative, "invalid archive path")
        pages = read(lab/relative)
        replay = investigate_archive(loc, pages)
        intent, = [f for f in replay["facts"] if f["kind"] == "intent"]
        check(INTENTS[name] in intent["summary"].lower(), f"{name} missing specific intent")
        matched = check_publications(live, name, loc, replay) if live else 0
        results[name] = dict(matched_revisions=matched, context_digest=replay["business"]["context_digest"],
                             coverage=replay["business"]["coverage"],
                             fragments=replay["fragments"], pages=len(replay["pages"]),
                             facts=len(replay["facts"]), spans=replay["spans"], facts_sha256=digest(replay["facts"]),
                             coordinates_sha256=replay["coordinates"], fixed_response_sha256=replay["fixed_response"])
        if name == "J02":
            results[name]["edited_contexts"] = check_retry_isolation(loc, pages, replay)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", type=Path, help="Read saved service receipts from this local directory")
    mode.add_argument("--archive-only", action="store_true", help="Replay without a service parity verdict")
    parser.add_argument("--family", choices=INTENTS)
    args = parser.parse_args()
    print(json.dumps(verify(args.lab, args.live, args.family), indent=2))
