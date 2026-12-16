"""Admit evaluator-signed bytes without access to a single human rating."""

from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
import re
import sys

from .contract import (
    IDENTIFIER, LOCAL, SHA256, Material, canonical, digest, fields, material, parse, require,
)

STUDY = "m22-shadow-v1"
LIMITS = {"dev": 16, "confirm": 48}
TOTAL = 64
# Independent evaluator's frozen public inventory. Other plans are for MockTransport only.
PUBLIC_DIGESTS = {
    "input_sha256": "218b49034eefbf94c8cd6208d745642ea698c5d6782e44b18e364313795189b2",
    "manifest_sha256": "87e3a1382d7984ae61bfe5328801628b8b46759048ef35da4b0dd319dff756c0",
    "rules_sha256": "f12db15b06c21a3e654614ead4c14ffcca2b808bdced1f3228a5100071e14588",
}


def versions() -> dict:
    from .transport import runtime

    directory = Path(__file__).resolve().parent
    modules = {p.name: digest(p.read_bytes()) for p in directory.glob("*.py")}
    return runtime() | dict(python=sys.version.split()[0], judge=asdict(LOCAL),
                            adapter_sha256=digest(canonical(modules).encode()),
                            lock_sha256=digest((directory.parents[4] / "uv.lock").read_bytes()))


@dataclass(frozen=True)
class Study:
    plan: list[dict]
    items: dict[str, Material]
    versions: dict

    def require_authorized(self) -> None:
        receipt = self.versions["admission"]
        require(all(receipt[k] == v for k, v in PUBLIC_DIGESTS.items()), "unapproved_study")


def admit(path: Path) -> Study:
    approval_bytes = path.read_bytes()
    approval = parse(approval_bytes)
    fields(approval, ("candidate", "admission_sha256", "runtime", "admission", "manifest", "materials", "rules", "ledger"),
           "approval")
    require(Path(approval["ledger"]) == path.resolve().with_name("judge.sqlite"), "ledger_location")
    require(re.fullmatch("[0-9a-f]{40}", approval["candidate"]), "candidate")
    require(canonical(approval["runtime"]) == canonical(versions()), "version_drift")

    def read(key: str) -> bytes:
        source = Path(approval[key])
        require(source.is_absolute(), "absolute_paths_required")
        return source.read_bytes()

    receipt_bytes = read("admission")
    require(digest(receipt_bytes) == approval["admission_sha256"], "admission_digest")
    receipt = parse(receipt_bytes)
    fields(receipt, ("kind", "public_synthetic", "count", "admitted_at", "final_sha256", "input_sha256",
                     "manifest_sha256", "rules_sha256"), "admission_fields")
    require(receipt["kind"] == "blind-final-admitted-v1" and receipt["public_synthetic"] is True
            and type(receipt["count"]) is int and receipt["count"] == 40 and SHA256.fullmatch(receipt["final_sha256"]),
            "human_admission")
    stamp = datetime.fromisoformat(receipt["admitted_at"])
    require(stamp.utcoffset() == timedelta(0) and stamp <= datetime.now(UTC), "admission_time")
    blind, manifest, rubric = read("materials"), read("manifest"), read("rules")
    require(digest(blind) == receipt["input_sha256"] and digest(manifest) == receipt["manifest_sha256"]
            and digest(rubric) == receipt["rules_sha256"], "input_drift")
    batch = parse(blind)
    fields(batch, ("version", "batch", "items"), "materials")
    require(batch["version"] == "blind-v1" and IDENTIFIER.fullmatch(batch["batch"])
            and isinstance(batch["items"], list) and len(batch["items"]) == 40, "blind_batch")
    items, hashes = {}, {}
    for item in batch["items"]:
        entry = material(item, rubric.decode("utf-8"))
        require(item["id"] not in items, "duplicate_item")
        items[item["id"]] = entry
        hashes[item["id"]] = digest(canonical(item).encode())
    plan = parse(manifest)
    require(isinstance(plan, list) and len(plan) == TOTAL, "plan_size")
    splits, seen = {}, set()
    for row in plan:
        fields(row, ("study", "split", "profile", "case", "repeat", "sha256"), "plan_fields")
        case, split, repeat = row["case"], row["split"], row["repeat"]
        require(row["study"] == STUDY and row["profile"] == LOCAL.profile and split in LIMITS
                and case in items and hashes[case] == row["sha256"] and type(repeat) is int
                and 1 <= repeat <= (1 if split == "dev" else 2), "plan_key")
        require(splits.setdefault(case, split) == split and (case, repeat) not in seen, "duplicate_or_cross_split")
        seen.add((case, repeat))
    require(splits.keys() == items.keys() and list(splits.values()).count("dev") == LIMITS["dev"], "split_counts")
    frozen = dict(approval_sha256=digest(approval_bytes), candidate=approval["candidate"], admission=receipt,
                  runtime=approval["runtime"], prompt_sha256=entry.prompt_sha256)
    return Study(plan, items, frozen)
