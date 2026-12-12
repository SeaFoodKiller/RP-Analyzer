"""Public M1.4 synthetic input source. Only the evaluator sees the full inventory."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from random import Random

VERSION = "m14-v1"
SEED = 141207
SHA256 = "3878ad5ca83b76c794b2a2d50dfcf0bc00e011ed6a81555793838fdec3d0b1ca"
SCOPE = {"instance": "rp-fiction", "project": "demo", "environment": "sim", "launchId": 61}
CUTOFF = "2026-12-07T08:30:00Z"


@dataclass(frozen=True)
class Scenario:
    family: str
    request: str
    operation: str
    step: str
    question: str
    expected: str
    actual: str
    variants: tuple[str, str]
    messages: tuple[str, str, str, str]


# An anonymous pair varies one phrase in one message. Variant order has no semantics.
SCENARIOS = (
    Scenario(
        "request", "R-826", "index", "decode",
        "Which barcode error did the decoder encounter while indexing request R-826?",
        "INDEXED", "REJECTED", ("R-826", "R-286"),
        (
            "Decoder for {} rejected the barcode at a bad check digit.",
            "Intake accepted the barcode index job for R-826 on queue four.",
            "Decoder error alerts for R-826 are routed to the index console.",
            "Index request R-826 used the default barcode error reporting profile.",
        ),
    ),
    Scenario(
        "request", "R-164", "geocode", "match",
        "For geocode request R-164, which address field blocked the match?",
        "MATCHED", "UNRESOLVED", ("R-146", "R-164"),
        (
            "request=R-164 gateway=accepted queue=geocode",
            "request=R-164 address match rule loaded from region settings",
            "request={} address match blocked by ambiguous district",
            "request=R-164 match audit field names registered with the local dashboard",
        ),
    ),
    Scenario(
        "replay", "R-357", "transcribe", "segment",
        "Where did audio segmentation stop during the current transcription of R-357?",
        "COMPLETE", "INTERRUPTED", ("earlier", "current"),
        (
            "R-357 transcription profile supports stops at audio segment boundaries.",
            "R-357 segmentation stopped on frame 804 in the {} transcription.",
            "R-357 audio segmentation interval configured for twenty seconds.",
            "R-357 segment stop alerts enabled.",
        ),
    ),
    Scenario(
        "replay", "R-609", "replicate", "copy",
        "Which storage partition refused a copy in the current replication of R-609?",
        "COPIED", "INCOMPLETE", ("current", "history"),
        (
            "R-609 replication copy limit=8 partitions",
            "R-609 storage plan partitions=12 routing=local",
            "R-609 copy refusals metric=enabled granularity=partition",
            "R-609 replication run={} copy refused by storage partition Delta",
        ),
    ),
    Scenario(
        "cleanup", "R-278", "print", "feed",
        "What sensor fault was recorded during the main paper feed for print request R-278?",
        "PRINTED", "HALTED", ("cleanup", "primary"),
        (
            "R-278 feed sensor watch enabled before print job startup",
            "R-278 feed phase={} fault=exit sensor jam",
            "R-278 print profile=folio paper tray=upper",
            "R-278 feed fault counter reset at startup for all paper sensors",
        ),
    ),
    Scenario(
        "cleanup", "R-531", "publish", "rename",
        "Which file was locked during the main publish rename for R-531?",
        "PUBLISHED", "ABORTED", ("primary", "cleanup"),
        (
            "R-531 rename lock warnings enabled.",
            "R-531 publish directory scan found two files.",
            "R-531 file rename rules allow one lock retry per document.",
            "R-531 {} rename failed with a file lock on chapters.xml.",
        ),
    ),
    Scenario(
        "quote", "R-403", "import", "parse",
        "Which row did the parser reject while importing R-403?",
        "IMPORTED", "STOPPED", ("example", "runtime"),
        (
            "R-403 parser {} event=reject row=92 field=postal",
            "R-403 parser reject threshold=1 invalid row",
            "R-403 import format=csv",
            "R-403 parser summary template fields=row,column,reject,total",
        ),
    ),
    Scenario(
        "quote", "R-975", "render", "blend",
        "Which layer triggered the blend error in render request R-975?",
        "RENDERED", "FAILED", ("observed", "tutorial"),
        (
            "R-975 render setup enabled blend error warnings on all layers.",
            "R-975 layer order for the selected render profile loaded from settings.",
            "R-975 {} event shows a blend error on the cloud layer.",
            "R-975 render error screen includes layer names and blend details by default.",
        ),
    ),
)


def _attempt(item_id: int, status: str, operation: str) -> dict:
    return {
        "id": item_id, "uuid": f"00000000-0000-4000-8000-{item_id:012d}",
        "launchId": 61, "testCaseId": operation, "name": f"Check {operation}",
        "type": "TEST", "status": status, "hasStats": True, "hasChildren": False,
    }


def _case(pair: int, scene: Scenario, variant: str) -> dict:
    failed = _attempt(101, "FAILED", scene.operation)
    retry = _attempt(102, "PASSED", scene.operation)
    retry["retries"] = [{k: failed[k] for k in ("id", "uuid", "status")}]
    snapshot = "capture-" + scene.request
    request = SCOPE | {"attemptId": 101, "cutoff": CUTOFF, "assertionId": "state"}
    question = {
        "text": scene.question, "request_id": scene.request, "operation": scene.operation,
        "step": scene.step, "snapshot": snapshot,
    }
    logs = []
    for index, line in enumerate(scene.messages):
        logs.append({
            "id": 501 + index, "itemId": 101, "attemptId": 101, "scope": SCOPE.copy(),
            "time": f"2026-12-07T08:29:{40 - index:02d}Z", "visible": True,
            "text": line.format(variant), "operation": scene.operation, "step": scene.step,
            "severity": ("INFO", "WARN")[(index + pair // 2) % 2], "snapshot": snapshot,
            # These two legacy feeds embed correlation IDs only in the source text.
            "request_id": "" if scene.family == "request" else scene.request,
        })
    logs.insert(0, {
        "id": 515, "itemId": 101, "time": "2026-12-07T08:29:44Z",
        "assertion": {"id": "state", "expected": scene.expected, "actual": scene.actual,
                      "snapshot": snapshot},
    })
    read = {"itemId": 101, "outcome": "ok", "total": len(logs), "pageSize": 20,
            "pages": [1], "logs": logs, "snapshot": snapshot}
    evidence = {"scope": SCOPE.copy(), "items": [failed, retry], "reads": [read],
                "capturedAt": CUTOFF}
    return {"family": scene.family, "pair": pair, "question": question,
            "request": request, "evidence": evidence}


def build() -> list[dict]:
    rows = [_case(pair, scene, variant) for pair, scene in enumerate(SCENARIOS, 1)
            for variant in scene.variants]
    Random(SEED).shuffle(rows)
    return [row | {"case_no": n} for n, row in enumerate(rows, 1)]


def encode(rows: list[dict]) -> bytes:
    return (json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode()


def load(path: Path) -> list[dict]:
    """Only admit the exact ordered source bytes, even if a local digest was replaced."""
    try:
        raw = path.read_bytes()
    except OSError as error:
        raise ValueError("DATA_BLOCKED missing or unreadable inputs") from error
    if sha256(raw).hexdigest() != SHA256:
        raise ValueError("DATA_BLOCKED input digest mismatch")
    # Byte equality also rejects duplicate JSON fields lost in permissive decoding.
    if raw != encode(build()):
        raise ValueError("DATA_BLOCKED source mismatch")
    return json.loads(raw)


def write(path: Path) -> Path:
    raw = encode(build())
    if sha256(raw).hexdigest() != SHA256:
        raise ValueError("DATA_BLOCKED generator drift")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as stream:
            stream.write(raw)
    except FileExistsError:
        pass
    load(path)
    return path


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    try:
        write(parser.parse_args().path)
    except (OSError, ValueError) as error:
        raise SystemExit("DATA_BLOCKED unable to prepare public inputs") from error
    print(f"INPUTS_OK {VERSION} seed={SEED} sha256={SHA256} scored=0")
