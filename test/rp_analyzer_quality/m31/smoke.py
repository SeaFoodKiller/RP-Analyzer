"""Developer smoke only. Four previously reviewed public cases, no reference answers."""

import argparse
from contextlib import closing
import os
from pathlib import Path

from .study import (MODEL, SDK, canonical, connect, digest, fingerprint, request_body, require,
                    run, verified_input)

PUBLIC = {
    "J02": "92c1e9ca14f88c57c2898c7d587caa1a58bde3ed766135534027a9e13cc36405",
    "J03": "3f9c06eb71b337d42b20c4dac485c9438f387dd08eb34124f28ee53a151652c4",
    "J19": "e486a4b00166832778f2390b338aafd66d8a86130cd8770a798357c870c3b585",
    "J12": "425c47b2a48e0058c8accbd580eb36b3ecaea2117885545d5315c516b8805f55",
}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--public", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--profile", type=Path)
    args = p.parse_args()
    os.umask(0o077)
    output = args.out.resolve()
    rows = {}
    plan = dict(tested_sha="development", model=MODEL, sdk=SDK, selection={}, payloads={}, schedule=[])
    for family, expected in PUBLIC.items():
        case = f"dev-{family}-01-rich"
        row = rows[case] = dict(case_id=case, input_sha256=expected, gold_sha256=None)
        _, v = verified_input(args.public, row)
        plan["selection"][case] = digest(v.model_dump())
        plan["payloads"][case] = {a: digest(request_body(a, v)) for a in "BC"}
        plan["schedule"].extend([[case, a, 1] for a in "ABC"])
    config = digest(plan)
    grant = dict(study=config, entries={digest([config, k, a, i]):
                 [rows[k]["input_sha256"], a, plan["payloads"][k][a]]
                 for k, a, i in plan["schedule"] if a != "A"})
    if not output.exists():
        (output/"rows").mkdir(parents=True)
        (output/"permitted.json").write_bytes(canonical(grant))
        (output/"study.json").write_bytes(canonical(plan))
        with closing(connect(output/"trials.db")):
            pass
    require(fingerprint(output/"permitted.json") == digest(grant)
            and fingerprint(output/"study.json") == config, "development identity changed")
    run(args.public, output, rows, plan, config, digest(grant), args.profile, deterministic=not args.profile)


if __name__ == "__main__":
    main()
