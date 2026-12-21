"""Offline authoring check only. Never used by the investigation service."""

import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import tomllib

from render import MANIFEST, read_manifest


def check_sources(checkout: Path, manifest_path: Path) -> None:
    content = read_manifest(manifest_path)
    manifest = tomllib.loads(content.decode())
    revision = subprocess.check_output(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True
    ).strip()
    if revision != manifest["pack"]["revision"]:
        raise ValueError(f"Different LAB revision {revision}")
    print(f"pack={sha256(content).hexdigest()} revision={revision}")
    source_files = {}
    for path, digest in manifest["files"].items():
        raw = (checkout / path).read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError(f"Source drift: {path}")
        source_files[path] = raw.decode().splitlines()
        print(path, digest)
    for name, source in manifest["sources"].items():
        path, location = source["locator"].split("#L")
        start, _, stop = location.partition("-L")
        if not 1 <= int(start) <= int(stop or start) <= len(source_files[path]):
            raise ValueError(f"Missing lines for {name}")
        print(name, source["locator"])
    for row in manifest["rules"]:
        if not row["sources"] or not set(row["sources"]) <= manifest["sources"].keys():
            raise ValueError(f"Unknown source for {row['id']}")
        print(row["id"], *row["sources"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    options = parser.parse_args()
    check_sources(options.checkout, options.manifest)
