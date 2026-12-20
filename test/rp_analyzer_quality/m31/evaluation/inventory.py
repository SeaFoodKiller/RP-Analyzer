"""Verify the frozen evidence and all logical trial identities before grading."""
import csv
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re

from .grading import Record, STAGES, SUCCESS, require, validate_reference

FAMILIES = ("J02", "J03", "J19", "J12")
SPLITS = {"dev": 3, "pilot": 1, "confirm": 8}
VIEWS = ("rich", "limited")
KEYS = ("case_id", "arm", "rep")
INPUTS = ("case_id", "split", "family", "event", "view", "source_group", "style",
          "input_sha256", "gold_sha256", "gold_units")
TRIALS = (*KEYS, "tested_sha", "study_sha256", "input_sha256", "gold_sha256",
          "model_revision", "outcome", "calls", "elapsed_ms", "tp", "fp", "fn",
          "critical", "proof")
Key = tuple[str, str, int]


def digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def encode(data: object) -> bytes:
    return json.dumps(data, ensure_ascii=False, allow_nan=False,
                      sort_keys=True, separators=(",", ":")).encode()


def unique_fields(pairs: list[tuple[str, object]]) -> Record:
    data = dict(pairs)
    require(len(data) == len(pairs), "duplicate JSON field")
    return data


def read_json(path: Path) -> Record:
    data = json.loads(path.read_bytes(), object_pairs_hook=unique_fields)
    require(isinstance(data, dict), f"expected object in {path.name}")
    return data


def scorer_pins() -> dict[str, str]:
    root = Path(__file__).parent
    files = {p.name: digest(p) for p in [*root.glob("*.py"), root / "PROTOCOL.md"]}
    return dict(scorer_sha256=sha256(encode(files)).hexdigest(), profile_sha256=files["PROTOCOL.md"])


def expected_cases() -> dict[str, Record]:
    cases = {}
    for split, n in SPLITS.items():
        for family in FAMILIES:
            for i in range(1, n + 1):
                event = f"{split}-{family}-{i:02d}"
                for view in VIEWS:
                    cases[f"{event}-{view}"] = dict(split=split, family=family, event=event, view=view)
    return cases


def expected_trials() -> list[Key]:
    return [(case, arm, rep) for case, info in expected_cases().items() for arm in "ABC"
            for rep in range(1, 4 if info["split"] == "confirm" and arm != "A" else 2)]


def visible_texts(payload: Record) -> dict[str, str]:
    require(set(payload) == {"scenario", "coverage", "fragments"}, "unexpected visible fields")
    require(isinstance(payload["fragments"], list) and payload["fragments"], "missing evidence")
    require(isinstance(payload["scenario"], str) and payload["scenario"].strip(), "missing title")
    text = {"scenario": payload["scenario"]}
    for fragment in payload["fragments"]:
        require(set(fragment) == {"ref", "kind", "text"} and
                all(isinstance(s, str) and s.strip() for s in fragment.values()), "bad fragment")
        ref = fragment["ref"]
        require(ref not in text, "duplicate ref")
        text[ref] = fragment["text"]
    require(not re.search(
        r"(?i)(?<![a-z0-9])(?:J0[23]|J1[29]|rich|limited|dev|pilot|gold_sha256|case_id|"
        r"source_group|diagnosis|fault_mode|answer_key|ground_truth)(?![a-z0-9])",
        encode(payload).decode()), "private study label")
    return text


@dataclass(frozen=True)
class Case:
    info: Record
    reference: Record
    texts: dict[str, str]

    @property
    def required_ids(self) -> set[str]:
        return {u["id"] for u in self.reference["units"] if u["required"]}


def check_pairs(cases: dict[str, Case]) -> None:
    """Require independent executions as well as different phrasing and bytes."""
    by_source = set()
    by_mechanism = set()
    for key, rich in cases.items():
        if rich.info["view"] != "rich":
            continue
        limited = cases[rich.info["event"] + "-limited"]
        source = rich.info["source_group"]
        shape = rich.reference["mechanism_sha256"]
        require(source and source not in by_source, "reused source")
        require(shape and shape not in by_mechanism, "reused transition and operands")
        by_source.add(source)
        by_mechanism.add(shape)
        for field in ("source_group", "style"):
            require(rich.info[field] == limited.info[field] and rich.info[field], "pair provenance")
        for field in ("mechanism_sha256", "cluster"):
            require(rich.reference[field] == limited.reference[field]
                    and rich.reference[field], "pair source")
        require(rich.required_ids - limited.required_ids and limited.required_ids - rich.required_ids,
                f"{key} deletion must remove evidence and create a gap")
        require(rich.required_ids & limited.required_ids, "no shared question")


def load_inventory(root: Path, pin: str) -> dict[str, Case]:
    manifest = root / "admitted/inputs.csv"
    require(digest(manifest) == pin, "inventory changed")
    planned = expected_cases()
    cases = {}
    seen = set()
    with manifest.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        require(tuple(reader.fieldnames or ()) == INPUTS, "input columns")
        for row in reader:
            key = row["case_id"]
            require(key in planned and key not in cases and None not in row, "unexpected case")
            require(all(row[k] == v for k, v in planned[key].items()), "changed split")
            path = root / f"admitted/inputs/{key}.json"
            gold = root / f"references/{key}.json"
            require(digest(path) == row["input_sha256"] and digest(gold) == row["gold_sha256"],
                    "evidence or rubric changed")
            payload = read_json(path)
            require(encode(payload) == path.read_bytes() and row["input_sha256"] not in seen,
                    "noncanonical or repeated input")
            seen.add(row["input_sha256"])
            texts = visible_texts(payload)
            reference = read_json(gold)
            require(reference["case_id"] == key and reference["input_sha256"] == row["input_sha256"],
                    "rubric for wrong input")
            validate_reference(reference, texts)
            case = Case(row, reference, texts)
            require(str(len(case.required_ids)) == row["gold_units"], "changed denominator")
            cases[key] = case
    require(cases.keys() == planned.keys(), "incomplete admitted inputs")
    check_pairs(cases)
    return cases


def validate_study(config: Record, tested: str) -> None:
    require(re.fullmatch("[0-9a-f]{40}", tested) and config["tested_sha"] == tested, "wrong T")
    require(all(config[k] == v for k, v in scorer_pins().items()), "wrong grading version")
    model = config["model_revision"]
    require(isinstance(model, str) and model.strip() and model.upper() not in {
        "OFF", "UNOBSERVED", "UNKNOWN", "MOCK", "FAKE", "MISSING", "NA"
    }, "unverified target")


def check_receipt(row: Record, case: Case, config: Record, study_sha: str) -> None:
    require(row["tested_sha"] == config["tested_sha"] and row["study_sha256"] == study_sha,
            "trial version mismatch")
    require(all(row[field] == case.info[field] for field in ("input_sha256", "gold_sha256")),
            "trial evidence mismatch")
    require(isinstance(row["proof"], str) and row["proof"].strip(), "missing proof")
    require(all(isinstance(row[k], list) for k in STAGES), "stage missing")
    for name in ("calls", "elapsed_ms", "rep"):
        require(type(row[name]) is int and row[name] >= 0, "invalid count")
    for name in ("model_ms", "input_tokens", "output_tokens", "thinking_tokens",
                 "cached_tokens", "total_tokens"):
        require(row[name] is None or (type(row[name]) is int and row[name] >= 0), "invalid usage")
    outcome = row["outcome"]
    no_reply = {"ERROR", "TIMEOUT", "UNKNOWN"}
    require(outcome in SUCCESS | no_reply | {"REFUSED", "INVALID"}, "missing trial status")
    if row["arm"] == "A":
        require(row["calls"] == 0 and row["model_revision"] == "OFF", "model use in A")
    else:
        require(row["calls"] > 0, "unexecuted model trial")
        require(row["model_revision"] == config["model_revision"] or
                (outcome in no_reply and row["model_revision"] == "UNOBSERVED"), "wrong identity")


def read_trials(root: Path, cases: dict[str, Case], config: Record, study_sha: str) -> dict[Key, Record]:
    planned = set(expected_trials())
    rows = {}
    proofs = set()
    for path in sorted((root / "rows").glob("*.json")):
        row = read_json(path)
        key = row["case_id"], row["arm"], row["rep"]
        require(key in planned and key not in rows, "duplicate or unexpected trial")
        require(path.stem == ".".join(map(str, key)), "wrong trial path")
        check_receipt(row, cases[key[0]], config, study_sha)
        require(row["proof"] not in proofs, "reused proof")
        rows[key] = row
        proofs.add(row["proof"])
    return rows
