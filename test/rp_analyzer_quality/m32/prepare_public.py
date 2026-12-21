"""Translate public positive/negative controls to plain messages. No expected result is forwarded."""
from hashlib import sha256
import json
from pathlib import Path
import sys


def prepare(kit: Path, dest: Path):
    root = dest / "inputs"
    root.mkdir(parents=True)
    records = json.loads((kit/"examples/dev_cases.json").read_bytes())
    for example in records:
        identifier = example["id"]
        context = []
        if example["family"] == "J03":
            context = ["IF trade give-up. Single LAB run."]
        if example["family"] == "J19":
            cycle = {"P04":7,"P05":8,"P06":9}[identifier]
            context = [f"CCD C{cycle} business day 2026-09-14 revision 7. Target IF."]
        if example["family"] == "J12":
            context = ["SO exercise delivery date 2026-11-11."]
        for variant in ("base","change"):
            rows = [{"ref":f"s{i}","text":line} for i,line in enumerate(context + example[variant],1)]
            name = identifier+"-"+variant
            data = json.dumps(dict(fragments=rows),ensure_ascii=False).encode()
            (root/(name+".json")).write_bytes(data)
            print(name,sha256(data).hexdigest())


if __name__ == "__main__":
    prepare(*map(Path,sys.argv[1:]))
