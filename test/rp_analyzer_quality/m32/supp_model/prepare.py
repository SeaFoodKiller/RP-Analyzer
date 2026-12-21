"""Build a narrow export from sealed public LAB snapshots. No provider access here."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from rp_analyzer_agent.service.supplement import Experiment, applicable, numbered, rebind
from rp_analyzer_agent.domains.clearing import rebuild
from rp_analyzer_agent.understanding.contract import Visible, canonical, digest
from rp_analyzer_agent.understanding.interpret import interpret

# Exact reviewed, public synthetic inputs only. A changed artifact needs fresh admission.
TRIALS = {
    "confirmation": "98bad709b86c722e8927113152da30e9f16e2e80aa428ff8075ba7a69a1b32de",
    "live-t": "eb0e89a1aab1f9ab88039a35f8fdb472260c5b9cbbd7252f8e21750ee3aca9d1",
    "dev-b-1": "1f6763b2b9370f964d37b37336123a32ce8964162504aab8abd6354a763d3891",
}
ALLOW = "1f90db970c09aa8b6d74f51beb15e22059e026511138eb0f660034095bee0ff2"


def checked(path: Path, expected: str) -> list:
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError("unapproved source")
    return json.loads(data)


def number(record: dict) -> Visible:
    view = record["visible"]
    return numbered(Visible.model_validate(view | {"fragments": [
        f | {"ref": f"s{i}"} for i, f in enumerate(view["fragments"], 1)]}))


def reproduce(row: dict, directory: Path) -> None:
    """Raw deterministic attempts were not in the old meter. Require exact retained facts."""
    visible = number(row)
    if row["arm"] == "A":
        original = interpret(visible, "A")
        raw = original["raw"]
        retained = [f for f in original["report"] if f["role"] != "intent"]
    else:
        scope = rebuild.context_for("clearing-lab", "original", "single", visible)
        engine = Experiment("B", scope, visible)
        retained, raw = engine.run(), engine.raw
    refs = {f.ref: item["ref"] for f, item in zip(visible.fragments, row["visible"]["fragments"], strict=True)}
    refs["scenario"] = f'item:{row["readback"]["failed_item_id"]}'
    verified = rebind(retained, refs)
    if verified != row["pre_projection"]:
        raise ValueError("reference deterministic output changed")
    target = directory / row["arm"]
    target.mkdir(mode=0o700, parents=True, exist_ok=True)
    (target / (row["example"] + ".json")).write_bytes(canonical(
        dict(raw=rebind(raw, refs), verified=verified, added=[])))


def prepare(proof: Path, out: Path) -> None:
    rows = {k: checked(proof / k / "trials.json", v) for k, v in TRIALS.items()}
    allow = checked(out / "eval/admission/allowlist.json", ALLOW)
    keys = {item["example"]: item["visible_sha256"] for item in allow}
    pilots = {r["example"]: r for r in rows["dev-b-1"] + rows["live-t"]}
    approved = {}
    for r in rows["confirmation"]:
        if keys[r["example"]] != digest(r["visible"]) or r["published"] != r["readback"]:
            raise ValueError("authorization snapshot changed")
        reproduce(r, out / "deterministic")
        approved[r["example"]] = r
    if len(approved) != 24 or len(pilots) != 4 or pilots.keys() & approved.keys():
        raise ValueError("input inventory")
    for group, records in (("dev", pilots), ("study", approved)):
        payloads = {k: number(r).model_dump() for k, r in records.items()}
        for view in payloads.values():
            applicable(Visible.model_validate(view))
        (out / (group + ".json")).write_bytes(canonical(payloads))
        print(group, len(payloads), digest(payloads))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("proof", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    prepare(args.proof, args.out)
