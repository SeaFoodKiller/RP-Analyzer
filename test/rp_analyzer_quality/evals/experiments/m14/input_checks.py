"""Producer controls. No candidate, reference answers or grader needed."""

from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from ...datasets.dev.make_m1 import build as public_cases
from . import inputs, teaching


def _require(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError("DATA_BLOCKED " + reason)


def _inspect_twins(rows: list[dict]) -> None:
    _require([r["case_no"] for r in rows] == list(range(1, 17)), "case inventory")
    families = Counter(r["family"] for r in rows)
    _require(families == dict.fromkeys(("request", "replay", "cleanup", "quote"), 4), "families")
    positions, ranks, severities, formats = Counter(), Counter(), Counter(), Counter()
    for pair in range(1, 9):
        left, right = [deepcopy(r) for r in rows if r["pair"] == pair]
        del left["case_no"], right["case_no"]
        logs, other = (r["evidence"]["reads"][0]["logs"] for r in (left, right))
        _require(len(logs) == len(other) == 5 and "assertion" in logs[0], "log count")
        assertion = logs[0]["assertion"]
        _require(assertion["expected"] != assertion["actual"], "status mismatch")
        lines = logs[1:]
        changed = [i for i, log in enumerate(lines) if log != other[i + 1]]
        _require(len(changed) == 1, "single changed line")
        i = changed[0]
        text = lines[i]["text"]
        lengths = [len(log["text"]) for log in lines]
        _require(len(set(lengths)) == 4, "length ties")
        positions[i] += 1
        ranks[sorted(lengths).index(len(text))] += 1
        severities[lines[i]["severity"]] += 1
        formats["=" in text] += 1
        replacement = other[i + 1]["text"]
        _require(text != replacement and len(text) == len(replacement), "paired length")
        lines[i]["text"] = replacement
        _require(left == right, "extra change")
    _require(positions == ranks == dict.fromkeys(range(4), 2), "order or length imbalance")
    _require(severities == {"INFO": 4, "WARN": 4} and formats == {True: 4, False: 4},
             "severity or format imbalance")


def _terms(row: dict) -> list[set[str]]:
    texts = [row.get("question", {}).get("text", "")]
    texts.extend(log.get("text", log.get("message", ""))
                 for read in row["evidence"]["reads"] for log in read["logs"])
    return [set(re.findall("[a-z]+", text.lower())) for text in texts if text]


def _check_overlap(rows: list[dict], calibration: list[dict]) -> None:
    # Compare individual questions and messages, discounting IDs, casing and punctuation.
    public = public_cases()
    _require(len(calibration) == 2 and len(public) == 26, "split inventory")
    earlier = [(None, words) for row in calibration + public for words in _terms(row)]
    for row in rows:
        for terms in _terms(row):
            for pair, words in earlier:
                if pair != row["pair"]:
                    _require(len(words & terms) / len(words | terms) < 0.75, "near duplicate")
            earlier.append((row["pair"], terms))


def _must_block(path: Path, changed: bytes | None = None) -> None:
    if changed is not None:
        path.write_bytes(changed)
    # A local rewrite of the advertised checksum must not suffice to admit bad bytes.
    advertised = inputs.SHA256 if changed is None else sha256(changed).hexdigest()
    with patch.object(inputs, "SHA256", advertised):
        try:
            inputs.load(path)
        except ValueError as error:
            if str(error).startswith("DATA_BLOCKED"):
                return
    raise AssertionError("invalid material admitted")


def check() -> list[str]:
    passed = []
    with TemporaryDirectory() as scratch:
        root = Path(scratch)
        files = [root / name / "inputs.json" for name in ("first", "second")]
        for path in files:
            path.parent.mkdir()
            subprocess.run([sys.executable, "-I", "-B", "-S", inputs.__file__, str(path)],
                           check=True, cwd=path.parent, stdout=subprocess.PIPE)
        rows = inputs.load(files[0])
        _require(files[0].read_bytes() == files[1].read_bytes(), "cold rebuild")
        _inspect_twins(rows)
        passed.append("PROD-01")

        probe = root / "mutated.json"
        _must_block(probe)
        passed.append("PROD-02")
        _must_block(probe, files[0].read_bytes()[:-5])
        passed.append("PROD-03")
        _must_block(probe, inputs.encode([r for r in rows if r["family"] != "replay"]))
        passed.append("PROD-04")
        changed = deepcopy(rows)
        changed[0]["evidence"]["reads"][0]["logs"][1]["itemId"] = 102
        _must_block(probe, inputs.encode(changed))
        passed.append("PROD-05")
        _must_block(probe, inputs.encode([rows[1], *rows[1:]]))
        passed.append("PROD-06")
        changed = deepcopy(rows)
        changed[0]["question"]["step"] = "another"
        _must_block(probe, inputs.encode(changed))
        passed.append("PROD-07")

        examples = teaching.examples()
        _check_overlap(rows, examples)
        examples[0]["question"]["text"] = rows[0]["question"]["text"].upper() + "!"
        try:
            _check_overlap(rows, examples)
        except ValueError as error:
            _require("near duplicate" in str(error), "unexpected overlap failure")
        else:
            raise AssertionError("calibration overlap missed")
        passed.append("PROD-08")

        changed = deepcopy(rows)
        del changed[0]["evidence"]["reads"][0]["logs"][0]["assertion"]
        _must_block(probe, inputs.encode(changed))
        passed.append("PROD-09")
        _must_block(probe, files[0].read_bytes().replace(
            b'"case_no":1,', b'"case_no":1,"case_no":1,', 1))
        passed.append("PROD-10")
    return passed


if __name__ == "__main__":
    print("INPUT_CHECKS_OK", *check(), "scored=0")
