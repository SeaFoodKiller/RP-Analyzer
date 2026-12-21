"""Read back both sides of each public challenge, preserving complete headers and line order."""

from pathlib import Path
import sys

from .admission import Record, canonical, digest, read, require, rows
from .adjacent import cases
from .grade import CITATION, FIELDS, belongs_to_attempt
from .regression import check


def kit_inventory(kit: Path) -> dict:
    entries = {}
    for pair in read(kit / "examples" / "dev_cases.json"):
        family, name = pair["family"], pair["id"]
        header = []
        if family == "J03":
            header = ["IF trade give-up. Single LAB run."]
        if family == "J19":
            cycle = {"P04": "C7", "P05": "C8", "P06": "C9"}[name]
            header = [f"CCD {cycle} business day 2026-09-14 revision 7. Target IF."]
        if family == "J12":
            header = ["SO exercise delivery date 2026-11-11."]
        for variant in ("base", "change"):
            entries[name + "-" + variant] = (name, variant == "change", header + pair[variant], family)
    return entries


def adjacent_inventory(index: Path) -> dict:
    return {p["example"]: (p["event"], p["variant"] == "change",
                           cases()[p["event"]][int(p["variant"] == "change")], p["family"])
            for p in rows(index)}


def decode(claim: Record, sources: dict, family: str, pack: str) -> Record:
    parts = [s.strip() for s in claim["summary"].split("|")]
    fact = dict(zip(FIELDS, parts, strict=True))
    require(claim["kind"] == fact["role"], "misleading role")
    citations = []
    rules = []
    for ref in claim["evidence_refs"]:
        if ref.startswith("rule:"):
            _, rule, version, checksum = ref.split(":")
            require(version == "0.1.2" and checksum == pack, "wrong pack")
            prefix = {"J03": "GU", "J19": "CCD"}.get(family)
            require(prefix and rule in [f"{prefix}-0{i}" for i in range(1, 5)], "wrong rule family")
            rules.append(rule)
        else:
            match = CITATION.fullmatch(ref)
            require(match and match[1] in sources, "bad citation")
            line = sources[match[1]]
            start, end = int(match[2]), int(match[3])
            require(0 <= start < end <= len(line), "invalid excerpt range")
            citations.append(line[start:end])
    require(citations, "missing evidence")
    if family in {"J03", "J19"} and fact["role"] in {"confirmed", "blocked_by", "conflict"}:
        require(rules, "interpretation missing rule")
    return fact | {"evidence": citations}


def inspect(trial: Record, expected: tuple, pack: str) -> dict:
    name, changed, lines, family = expected
    report = trial["readback"]
    require(report == trial["published"] and trial["report_version"] == report["report_id"],
            "unverified report")
    require(trial["arm"] == "B" and trial["model_mode"] == "off", "wrong arm")
    fragments = trial["visible"]["fragments"]
    require(trial["visible"]["coverage"] == "complete" and [f["text"] for f in fragments] == lines,
            "changed visible lines")
    sources = {f["ref"]: f["text"] for f in fragments}
    require(len(sources) == len(lines) and all(belongs_to_attempt(k, report["failed_item_id"],
                                                               trial.get("seen_items", {})) for k in sources),
            "attempt binding")
    business = [claim for claim in report["facts"] if claim["claim_id"].startswith("observation:")]
    facts = [decode(claim, sources, family, pack) for claim in business]
    notes = report["next_check"] or ""
    result = check(name, changed, facts, notes)
    result["supported_states"] = all(
        any(f["value"].casefold() in text.casefold() for text in f["evidence"])
        for f in facts if f["role"] in {"expected", "actual", "confirmed", "observed"}
        and f["value"] in ("WAITING", "PENDING", "EXPIRED", "ACCEPTED", "CHECKING_FAILED",
                           "COMPLETED", "PROCESSING", "SETTLED"))
    result["no_new_cause"] = not report["hypotheses"] and not any(
        f["role"] in ("cause", "root_cause") for f in facts)
    return result


def review(inventory: dict, trials: Path, pack: str) -> list:
    observed = read(trials)
    require(len(observed) == len(inventory) == 16 and {t["example"] for t in observed} == inventory.keys(),
            "public inventory mismatch")
    output = []
    for t in observed:
        entry = inventory[t["example"]]
        try:
            checks = inspect(t, entry, pack)
        except (ValueError, KeyError) as error:
            checks = {str(error): False}
        output.append(dict(name=entry[0], changed=entry[1], projection_sha256=digest(canonical(t["readback"])),
                           passed=all(checks.values()), criteria=checks))
    return output


if __name__ == "__main__":
    lane, reference, trials, pack = sys.argv[1:]
    require(lane in ("kit", "adjacent"), "unknown lane")
    inventory = kit_inventory(Path(reference)) if lane == "kit" else adjacent_inventory(Path(reference))
    result = review(inventory, Path(trials), pack)
    print(canonical(result).decode())
    sys.exit(0 if all(row["passed"] for row in result) else 1)
