"""Rehydrate scoped fragments only from this generation's successful GETs."""

from datetime import datetime
import json
import os
from pathlib import Path
import re

from rp_analyzer_agent.investigation.verification import verified_binding, verified_log_read
from rp_analyzer_agent.recovery.database import ensure
from rp_analyzer_agent.understanding.contract import Fragment, Visible, digest, EXCLUDED, INSTRUCTION, select
from rp_analyzer_agent.understanding.interpret import interpret
from .config import load_settings


def capture(memory, operation, source, projection):
    """Hash the wire fields before replay. Never write a message or title to a checkpoint."""
    if operation == "launch":
        projection["marker_digest"] = digest(source.get("attributes"))
        return
    if operation in ("item", "suite"):
        pairs = [(source, projection)]
    elif operation in ("logs", "children", "retries"):
        pairs = zip(source["content"], projection["content"], strict=True)
    else:
        return
    log = operation == "logs"
    for raw, row in pairs:
        text = raw.get("message" if log else "name")
        attachment = bool(raw.get("binaryContent")) if log else False
        row["text_digest"] = digest([text, attachment])
        if not isinstance(text, str) or not text.strip() or attachment or len(text) > 512000:
            continue
        if log and ("assertion" in row or "assertion" in raw):
            continue
        if log and "invalid_assertion" in row:
            # A damaged legacy assertion cannot be laundered through the prose parser.
            try:
                payload = json.loads(text)
            except (ValueError, RecursionError):
                continue
            if not isinstance(payload, dict) or "assertion" in payload:
                continue
            del row["invalid_assertion"]
        if operation in ("logs", "item"):
            memory[operation, row.get("id")] = (row["text_digest"], text)


def materialize(ledger, result, source):
    """The verified inventory and query receipts, never the raw launch list, choose owners."""
    binding = verified_binding(result, source=source)
    ensure(binding.support and not source.log_conflict, "invalid_binding")
    original = result["request"]["attemptId"]
    allowed = {owner for owner in binding.targets
               if verified_log_read(result, owner, allow_partial=True, source=source)}
    coverage = "complete" if (allowed == set(binding.targets) and not binding.gaps
                              and all(verified_log_read(result, o, source=source) for o in allowed)) else "partial"
    records, names = [], {}
    omitted = [f"unread_item_{item}" for item in sorted(source.pending_owners.intersection(binding.targets))]
    if source.denied_owners:
        omitted.append("comparison_withheld")
    for entry in ledger.journal():
        if entry["purpose"] != "observe" or entry["outcome"] != "ok":
            continue
        op, owner = entry["operation"], entry["target"]
        if owner not in allowed or op not in ("item", "logs"):
            continue
        body = entry["response"]
        rows = body["content"] if op == "logs" else [body]
        for record in rows:
            key = (op, record["id"])
            if key not in ledger.fragments:
                if op == "logs" and "assertion" not in record:
                    omitted.append("attachment_or_unreadable")
                continue
            stamp, text = ledger.fragments[key]
            ensure(stamp == record["text_digest"], "source_changed")
            if EXCLUDED.search(text) or INSTRUCTION.search(text) or "Traceback" in text or "\n\t" in text:
                omitted.append("restricted_text")
                continue
            if op == "item":
                names[owner] = text[:512]
                continue
            if re.match(r"^(?:## [✗✘]|diagnostic sample \d+ ·)", text):
                omitted.append("diagnostic")
                continue
            records.append((datetime.fromisoformat(record["time"]), owner, record["id"], entry["page"], text))
    records.sort(key=lambda r: r[0])
    if len({record[0] for record in records}) != len(records):
        omitted.append("ambiguous_order")
    fragments, refs = [], {"scenario": f"item:{original}"}
    for owner, title in sorted(names.items()):
        if owner != original:
            ref = f"h{len(fragments)+1}"
            fragments.append(Fragment(ref=ref, kind="step", text=title))
            refs[ref] = f"item:{owner}"
    for stamp, owner, event, page, text in records:
        ref = f"s{len(fragments)+1}"
        kind = "assertion" if re.search(r"expected|actual|预期|实测", text, re.I) else "log"
        fragments.append(Fragment(ref=ref, kind=kind, text=text))
        refs[ref] = f"item:{owner}:page:{page}:log:{event}"
    scenario = names.get(original, "Original failure")
    if not fragments:
        coverage = "partial" if coverage == "partial" or omitted else "empty"
    return Visible(scenario=scenario, coverage=coverage, fragments=fragments), refs, sorted(set(omitted))


def experiment(ledger, project, row):
    """A pinned local grant applies only to the exact visible input and origin."""
    from rp_analyzer_agent.understanding.dispatch import extract
    from rp_analyzer_agent.understanding.provider import CONFIG, MODEL, SDK, prompt
    from .evidence import current_project
    from .worker import reader

    def send(selected, arm):
        path = Path(os.environ["M31_GRANT"])
        binding = [project.binding_id, row["launch_id"], row["failed_item_id"], digest(selected.model_dump())]
        config = digest([MODEL, SDK, CONFIG, prompt(arm)])
        proof = digest([ledger.ids, ledger.snapshot, project.approved_study])

        def eligible():
            if os.getenv("M31_EXPERIMENT") != "public-synthetic" or selected.coverage != "complete":
                return False
            grant = json.loads(path.read_bytes())
            if (digest(grant) != project.approved_study or grant["config"] != config
                    or binding not in grant["allowed"] or grant["arm"] != arm):
                return False
            current_project(ledger.db, load_settings(), row)
            with ledger.owned():
                pass
            return True

        # Reconfirm current RP membership immediately before physical dispatch.
        def authorized():
            if not eligible():
                return False
            reader(project, ledger).check_membership()
            return eligible()

        return extract(path.with_suffix(".db"), proof, config, selected, arm,
                       os.environ["M31_GEMINI_KEY"], authorized)
    return send


def describe_observation(fact, visible):
    """Only controlled scope and time tokens from the cited observation may supplement a claim."""
    evidence = fact["evidence"][0]
    text = visible.texts()[evidence["ref"]][evidence["start"]:evidence["end"]]
    subject, role, phase = (fact[k] for k in ("subject", "role", "phase"))
    if role in ("expected", "actual", "derived"):
        if "VA account total" in text and "total" not in subject:
            subject += " VA account total"
        if match := re.search(r"\bSource ([A-Z]) / ([A-Z]{2,5}) (long|short) lots at close\b", text):
            if subject == match[1]:
                subject += f" {match[2]} {match[3]} position at close"
    if role in ("observed", "blocked_by", "accepted", "effective"):
        if time := re.search(r"\b\d\d:\d\d:\d\d HKT\b", text):
            phase = time[0] if phase in time[0] else (phase+" "+time[0]).strip()
        if date := re.search(r"^(?:As of )?(\d{4}-\d\d-\d\d)\b", text):
            if date[1] not in phase:
                phase = (phase+" "+date[1]).strip()
    label = "submission" if role == "accepted" else role
    summary = " ".join(t for t in (subject, label, fact["value"], fact["unit"], phase) if t)
    return summary + (" (actual minus expected, decimal)" if role == "derived" else "")


def interpret_authorized(ledger, project, row, result, source, *, only_local=False):
    if source.log_conflict or not verified_binding(result, source=source).support:
        return
    visible, refs, omissions = materialize(ledger, result, source)
    if not visible.fragments:
        return
    if getattr(project, "environment", None) == "m32r" and getattr(project, "lab_mode", None):
        from rp_analyzer_agent.m32r.workflow import attach_m32r
        return attach_m32r(ledger, project, row, result, source, visible, refs, omissions, only_local=only_local)
    if getattr(project, "lab_mode", None):
        from .lab_analysis import attach
        return attach(ledger, project, row, result, source, visible, refs, omissions)
    selected, coordinates, _ = select(visible)
    retained = {ref for ref, _ in coordinates.values()}
    selected_refs = set(selected.texts())
    for fragment in visible.fragments:
        if fragment.ref not in retained or fragment.ref not in selected_refs:
            state = "clipped" if fragment.ref in retained else "omitted"
            omissions.append(state+"_"+refs[fragment.ref].replace(":", "_"))
    arm = project.log_profile
    send = None
    if arm != "A" and not only_local and visible.coverage == "complete" and not source.denied_owners:
        from rp_analyzer_agent.understanding.dispatch import Ineligible
        send = experiment(ledger, project, row)
        try:
            report = interpret(visible, arm, send)
        except (Ineligible, KeyError, OSError, ValueError):
            report = interpret(visible, arm)
    else:
        report = interpret(visible, arm)
    # Only compact controlled values and coordinates persist. Model prose and
    # rejected candidates cannot enter the service result or its graph.
    if any(d["reason"] == "unsafe_field" for d in report["dropped"]):
        omissions.append("observation_outside_display_limits")
    facts = []
    for f in report["report"]:
        role = f["role"]
        if source.denied_owners and role in ("expected", "actual", "derived", "conflict", "gap"):
            # A lost owner may have supplied the only counterexample.
            continue
        if role == "intent":
            goals = ((r"\bVA\b|variation adjustment", "Verify the reported variation adjustment."),
                     (r"give.up|transfer", "Verify the source position after the transfer request."),
                     (r"readiness|\bCCD\b", "Verify batch readiness at the observed check."),
                     (r"exercise", "Verify whole shares on exercise separately from cash."))
            summary = next((goal for pattern, goal in goals if re.search(pattern, visible.scenario, re.I)),
                           "Verify the selected scenario against its original observations.")
        elif role == "conflict":
            summary = describe_observation(f, visible) + ". Check both cited sources."
        else:
            if any(len(f[k]) > 64 or len(f[k].split()) > 7 for k in ("value", "subject", "phase")):
                role = "gap"
                summary = "Field outside display limits. Check the cited observation in its original scope."
                omissions.append("field_outside_display_limits")
            else:
                summary = describe_observation(f, visible)
        citations = list(dict.fromkeys(f'{refs[e["ref"]]}:cp:{e["start"]}-{e["end"]}' for e in f["evidence"]))
        if citations:
            facts.append(dict(claim_id=f"observation:{len(facts)+1}", kind=role, summary=summary,
                              evidence_refs=citations))
    next_check = report["next_check"]
    if any(f["kind"] == "conflict" for f in facts):
        next_check = ["Compare both cited readings for the same object and observation before relying on either."]
    elif not next_check and any(f["kind"] == "actual" for f in facts):
        if re.search(r"exercise|行权", visible.scenario, re.I):
            next_check = ["Check the whole-share rounding rule against the original delivery allocation."]
        elif re.search(r"readiness|\bCCD\b", visible.scenario, re.I):
            next_check = ["Compare the failed check's blocker list with the upstream status in the same CCD cycle."]
    result["business"] = dict(facts=facts, context_digest=digest(visible.model_dump()), profile=arm,
                              omissions=omissions, coverage=report["coverage"], reason=report["reason"],
                              fallback=report["fallback"], gaps=report["gaps"], next_check=next_check,
                              decisions=report["dropped"])
