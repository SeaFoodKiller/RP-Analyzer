"""Offline source integrity checker for M3.2-R Give-Up Pack v0.2.0.

Verifies:
1. Canonical manifest TOML SHA-256 matches PACK_DIGEST pinned in give_up_pack.py.
2. MCS checkout git HEAD matches pack.revision (3e7fe9fe614fe2e626ae763e67066646aaaccd67).
3. Every cited MCS file matches its exact SHA-256 digest.
4. Every `#Lstart` / `#Lstart-Lstop` source locator lies within actual line bounds.
5. All three layers (business_meanings, functional_mappings, verification_contracts)
   reference only verified sources, meanings, and actions.

Never used by the investigation service at runtime.
"""

from __future__ import annotations

import argparse
import ast
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import tomllib

from render_review import MANIFEST, read_manifest


def _pinned_digest_from_module(path: Path) -> str | None:
    if path.suffix != ".py":
        return None
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "PACK_DIGEST":
                    value = ast.literal_eval(node.value)
                    return value if isinstance(value, str) else None
    return None


def check_sources(checkout: Path, manifest_path: Path = MANIFEST) -> dict[str, object]:
    content = read_manifest(manifest_path)
    digest = sha256(content).hexdigest()
    pinned = _pinned_digest_from_module(manifest_path)
    if pinned is not None and pinned != digest:
        raise ValueError(f"PACK_DIGEST mismatch: module pins {pinned}, manifest is {digest}")

    manifest = tomllib.loads(content.decode("utf-8"))
    pack = manifest["pack"]
    revision = subprocess.check_output(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True
    ).strip()
    if revision != pack["revision"]:
        raise ValueError(f"Different MCS LAB revision: expected {pack['revision']}, got {revision}")

    print(f"pack={pack['id']}@{pack['version']} digest={digest} revision={revision}")

    source_files: dict[str, list[str]] = {}
    for rel_path, expected_sha in manifest["files"].items():
        if not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
            raise ValueError(f"Invalid SHA-256 format for {rel_path}: {expected_sha}")
        file_path = checkout / rel_path
        if not file_path.is_file():
            raise ValueError(f"Missing MCS source file: {rel_path}")
        raw = file_path.read_bytes()
        actual_sha = sha256(raw).hexdigest()
        if actual_sha != expected_sha:
            raise ValueError(f"Source drift in {rel_path}: expected {expected_sha}, got {actual_sha}")
        source_files[rel_path] = raw.decode("utf-8").splitlines()
        print(f"FILE OK  {rel_path} ({len(source_files[rel_path])} lines) {actual_sha}")

    source_keys = set(manifest["sources"].keys())
    for name, source in manifest["sources"].items():
        rel_path, sep, location = source["locator"].partition("#L")
        if not sep or rel_path not in source_files:
            raise ValueError(f"Invalid locator for source {name}: {source['locator']}")
        start_s, _, stop_s = location.partition("-L")
        if not start_s.isdigit() or (stop_s and not stop_s.isdigit()):
            raise ValueError(f"Malformed line range for source {name}: {source['locator']}")
        start, stop = int(start_s), int(stop_s or start_s)
        total = len(source_files[rel_path])
        if not 1 <= start <= stop <= total:
            raise ValueError(f"Out-of-bounds line range for {name}: {source['locator']} (total {total})")
        print(f"SRC  OK  {name:22s} {source['locator']}")

    # Layer 1 check
    meaning_ids: set[str] = set()
    for bm in manifest["business_meanings"]:
        if bm["id"] in meaning_ids:
            raise ValueError(f"Duplicate business_meaning ID: {bm['id']}")
        meaning_ids.add(bm["id"])
        if not bm["sources"] or not set(bm["sources"]) <= source_keys:
            raise ValueError(f"Unknown source in business_meaning {bm['id']}")

    # Layer 2 check
    fm = manifest["functional_mappings"]
    action_names: set[str] = set()
    for act in fm["actions"]:
        action_names.add(act["action"])
        if not act["sources"] or not set(act["sources"]) <= source_keys:
            raise ValueError(f"Unknown source in action {act['action']}")
    if fm["synthetic_contract"].get("id") != "SYNTH-GU-EXT":
        raise ValueError("Missing explicit SYNTH-GU-EXT synthetic contract")

    # Layer 3 check
    rule_ids: list[str] = []
    for row in manifest["verification_contracts"]:
        rid = row["id"]
        if rid in rule_ids:
            raise ValueError(f"Duplicate verification_contract ID: {rid}")
        rule_ids.append(rid)
        if not row["sources"] or not set(row["sources"]) <= source_keys:
            raise ValueError(f"Unknown source in rule {rid}")
        if not row["business_meaning_ids"] or not set(row["business_meaning_ids"]) <= meaning_ids:
            raise ValueError(f"Unknown business_meaning_id in rule {rid}")
        if not row["mapping_actions"] or not set(row["mapping_actions"]) <= action_names:
            raise ValueError(f"Unknown mapping_action in rule {rid}")
        print(f"RULE OK  {rid} sources={len(row['sources'])} meanings={row['business_meaning_ids']}")

    return {
        "pack_id": pack["id"],
        "version": pack["version"],
        "digest": digest,
        "revision": revision,
        "files_checked": len(source_files),
        "sources_checked": len(source_keys),
        "rules_checked": rule_ids,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path, help="Path to pinned MCS checkout (3e7fe9f)")
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    options = parser.parse_args()
    check_sources(options.checkout, options.manifest)


if __name__ == "__main__":
    main()
