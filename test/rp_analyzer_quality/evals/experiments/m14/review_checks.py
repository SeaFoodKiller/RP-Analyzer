"""Independent evaluator controls from PLAN. SDK probes run in a separate keyless process."""

import argparse
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from .admission import admit, canonical, check_inventory, require, strict_json
from .score import ARMS, Grade, assess, compare, meets_screen, reconcile


def grader_controls() -> list[str]:
    correct, miss = assess(7, [7], "A"), assess(None, [7], "A")
    model, fallback = assess(7, [7], "model"), assess(7, [7], "fallback")
    unsupported = assess(None, [7], "fallback")
    gain = compare([(miss, model), (miss, model), (miss, unsupported)])
    require(gain == dict(b_only=2, a_only=0, both=0, neither=1, direct_wins=2, delta=2/3), "gain")
    rescues = [(correct, fallback)] * 3
    require(compare(rescues)["both"] == 3 and sum(b.fallback for _, b in rescues) == 3
            and not any(b.direct for _, b in rescues), "rescue")
    a_null, b_null, wrong = assess(None, [], "A"), assess(None, [], "model"), assess(7, [], "model")
    harm = compare([(a_null, b_null)] * 2 + [(a_null, wrong)])
    require(harm["both"] == 2 and harm["a_only"] == 1 and wrong.false_pointer
            and not assess(None, [], "withheld").success, "harm")
    gap = compare([(correct, model), (correct, model), (correct, Grade())])
    require(gap["a_only"] == 1 and gap["delta"] == -1/3, "gap")
    require(all(assess(ref, [4, 7], "model").direct for ref in (4, 7))
            and not assess(5, [4, 7], "model").success
            and assess(4, [4, 7], "fallback", proposed=5, proposal_checked=True).blocked_error,
            "alternatives")
    require(not assess(4, [4], "model", core_ok=False).success, "overclaim")
    require(miss.unnecessary_null and not miss.success, "miss")
    families, deltas = ["x", "x", "y"], [2/3] * 3 + [0] * 13
    require(meets_screen(families, deltas, 0, True)
            and not meets_screen(families, deltas, 1, True)
            and not meets_screen(families, deltas, 0, False)
            and not meets_screen(["x"] * 3, deltas, 0, True)
            and not meets_screen(["x", "y"], deltas, 0, True)
            and not meets_screen(families, [*deltas[:-1], -1/3], 0, True), "threshold")
    return ["GRADE-" + suffix for suffix in "gain rescue harm gap alternatives overclaim miss threshold".split()]


def ledger_controls(trials: list[dict], candidate: str, rows: dict, refs: dict) -> list[str]:
    """Mutate actual copies, preserving all assigned keys in the published denominator."""
    passed = []

    def reject(name: str, changed: list[dict], **expected: int) -> None:
        report, projection = reconcile(changed, "mock", candidate, rows, refs)
        counts = report["inventory"]
        require(not projection and report["status"] == "INCONCLUSIVE" and counts["allocated"] == 240
                and all(counts[k] == v for k, v in expected.items()), name)
        passed.append("RUN-" + name)

    reject("swapped", [trials[0], trials[2], trials[1], *trials[3:]])
    reject("omitted", [t for t in trials if t["arm"] != "B4"], missing=48)
    reject("duplicate", [*trials, trials[0]], duplicate=1)
    reject("missing", trials[:-1], missing=1)
    for name in ("view", "reads", "reason", "report", "fallback", "counts", "identity"):
        changed = deepcopy(trials[1])
        require(changed["arm"] == "B1", "unexpected plan")
        if name == "view":
            changed["view_sha256"] = "f" * 64
        elif name == "reads":
            changed["reads"].reverse()
        elif name == "reason":
            changed["result"]["decisions"][0]["reason"] = "unrelated"
        elif name == "report":
            changed["result"]["report"]["root_cause"] = "unknown"
        elif name == "fallback":
            changed["navigation"]["origin"] = "fallback"
        elif name == "counts":
            changed["proposal"]["mock_sends"] = 2
        elif name == "identity":
            changed["result"]["request"]["investigationId"] = trials[0]["result"]["request"]["investigationId"]
        reject(name, [trials[0], changed, *trials[2:]])
    return passed


def admission_controls(inputs: Path, key: Path) -> list[str]:
    """Repeat semantic admission on edits independently of producer checksums."""
    import subprocess
    import sys

    rows, refs = admit(inputs, key)
    passed = []

    def reject(name: str, test, *args) -> None:
        try:
            test(*args)
        except (ValueError, OSError):
            passed.append("DATA-" + name)
            return
        raise AssertionError(name)

    with TemporaryDirectory() as temp:
        directory = Path(temp)
        for n in (1, 2):
            path = directory / str(n) / "input.json"
            subprocess.run([sys.executable, "-I", "-B", "-S", Path(__file__).with_name("inputs.py"), path],
                           check=True, cwd=directory, env={}, stdout=subprocess.DEVNULL)
            require(path.read_bytes() == inputs.read_bytes(), "cold build")
        passed.append("DATA-cold")
        bad = directory / "changed.json"
        reject("missing", admit, bad, key)
        reject("reference", admit, inputs, bad)
        bad.write_bytes(inputs.read_bytes()[:-10])
        reject("corrupt", admit, bad, key)
    original = list(rows.values())
    reject("family", check_inventory, [r for r in original if r["family"] != "quote"], refs)
    reject("duplicate", check_inventory, [original[1], *original[1:]], refs)
    for name in ("binding", "twins", "leakage"):
        mutation = deepcopy(original)
        target = mutation[0]["evidence"]["reads"][0]["logs"][1]
        if name == "binding":
            target["attemptId"] = 102
        elif name == "twins":
            target["severity"] = "other"
        elif name == "leakage":
            target["text"] = "Export worker EX-42 is waiting for the input file."
        reject(name, check_inventory, strict_json(canonical(mutation)), refs)
    return passed


def sdk_controls() -> list[str]:
    """Observe the actual adapter below the SDK using evaluator-owned synthetic replies."""
    import httpx
    from importlib.metadata import version
    from .provider import propose
    from .score import expected_wire, compare_receipt

    require(version("google-genai") == "3.6.1", "sdk")
    metadata = dict(operation="export", step="worker", request_id="EX-42")
    view = dict(question="What happened during this export?", **metadata, logs=[
        dict(log_ref="r0000000000000001", text="Worker waits for data.", **metadata),
        dict(log_ref="r0000000000000002", text="HTTP accepted.", **metadata),
    ])
    passed = []
    for arm in ("B1", "B2", "B3", "B4"):
        observed = []

        def reply(request: httpx.Request) -> httpx.Response:
            observed.append((request.method, str(request.url), strict_json(request.content)))
            content = {"role": "model", "parts": [{"text": '{"log_ref":null}'}]}
            return httpx.Response(200, json=dict(modelVersion=ARMS[arm][0],
                                                 candidates=[dict(finishReason="STOP", content=content)]))

        receipt = propose(arm, deepcopy(view), time.monotonic() + 10, wire=httpx.MockTransport(reply))
        url, body = expected_wire(arm, view)
        require(canonical(observed) == canonical([["POST", url, body]]), "unexpected provider dispatch")
        compare_receipt(arm, view, receipt)
        require(receipt["log_ref"] is None, "valid null")
        passed.append("SDK-" + arm)
    return passed


def check() -> list[str]:
    return grader_controls() + sdk_controls()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--key", type=Path)
    args = parser.parse_args()
    if args.input or args.key:
        try:
            require(args.input and args.key, "missing assets")
            print(*admission_controls(args.input, args.key), *grader_controls())
        except (KeyError, ValueError, OSError, TypeError):
            raise SystemExit("DATA_BLOCKED")
    else:
        print(*check())
