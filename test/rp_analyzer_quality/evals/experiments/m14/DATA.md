# M1.4 public synthetic inputs

Producer `m14_data` · 2026-12-12 · [T0 contract](CONTRACT.md) at
`0cfdd7c` · [Independent admission plan](PLAN.md)

| Pin | Value |
| --- | --- |
| Suite | `m14-v1`, CPython 3.12, seed `141207` |
| [Generator](inputs.py) SHA-256 | `bd17033c52d3bda464981ae28478f2b2fca9a8409934e26016ea2c89e1ab71d2` |
| Input file SHA-256 | `3878ad5ca83b76c794b2a2d50dfcf0bc00e011ed6a81555793838fdec3d0b1ca` |

All observations and business IDs are invented for this study. No external or
restricted source, account, provider or candidate output was used. The producer
owns regeneration. The evaluator owns admission, references and scoring.
The full file, pair, family and case numbers stay outside the candidate.

## Source inventory

Each row below identifies one entry of `inputs.py::SCENARIOS`, in source order.
Case numbers reflect the seeded shuffle and carry no grading labels.

| Pair | Family | Operation | Cases |
| ---: | --- | --- | --- |
| 1 | request | index | 5, 8 |
| 2 | request | geocode | 4, 14 |
| 3 | replay | transcribe | 1, 9 |
| 4 | replay | replicate | 11, 12 |
| 5 | cleanup | print | 7, 13 |
| 6 | cleanup | publish | 3, 16 |
| 7 | quote | import | 2, 6 |
| 8 | quote | render | 10, 15 |

Each isolated snapshot contains one failed original (101), one passed retry
(102) linked by ID, UUID and status, and one complete original log page.
The original has four ordinary messages and a separate structured status
mismatch. Events precede capture at the cutoff. No child, reference or
trace read is needed. The recorded operation and step identify the emitting
context. Logs can describe another request, past work, cleanup or quoted
material within that context. In the two request pairs the source embeds
business IDs only in text, leaving the structured request ID empty.

Across each pair only one ordinary message changes, with equal character
length on both sides. Each of four positions and four within-case length
ranks occurs twice across the changed lines. INFO and WARN occur four
times each. Four scenarios use prose and four use key-value fields.
This balances simple cues on a small public sample. It cannot establish
blind generalization or exclude every semantic paraphrase.

## Rebuild and check

Run at the repository root. The standalone writer creates the file exclusively
and verifies an existing copy against the frozen digest and generator bytes.
The file is a sorted-key, compact ASCII JSON array with one trailing LF.

```sh
set -eu
module=test.rp_analyzer_quality.evals.experiments.m14
clean_run() {
  env -i PATH=/opt/homebrew/bin:/usr/bin:/bin MODE=OFFLINE GEMINI_LIVE=0 .venv/bin/python -B -S "$@"
}
clean_run -m "$module.inputs" artifacts/m14/inputs.json
shasum -a 256 artifacts/m14/inputs.json
clean_run -m "$module.input_checks"
```

[Producer checks](input_checks.py) passed 10/10, exit 0, scored 0.
PROD-01 compares two fresh isolated interpreter builds in different empty
directories and checks the pair balance. PROD-02 through PROD-07 cover a
missing file, truncation, omitted family, wrong retry owner, duplicate case,
and an extra twin change. PROD-08 compares questions and ordinary text
across unrelated pairs, both teaching examples and the 26 public regression
inputs. It rejects a Jaccard similarity of at least 0.75 on lowercase alphabetic
word sets and catches a deliberately inserted overlap. PROD-09 removes the
assertion. PROD-10 duplicates a JSON field. Mutated files are also checked
against a recomputed local checksum so matching that checksum alone cannot
authorize altered bytes.

A missing or changed scored input blocks use with `DATA_BLOCKED`. Preserve
the affected copy and rebuild the exact version in a fresh directory for
independent admission. An intentional contrast within an intact pair stays
in the inventory.
