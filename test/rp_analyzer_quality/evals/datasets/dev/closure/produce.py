"""M1-CLOSE-01 public synthetic inputs. Keep the inventory outside every worker."""

from copy import deepcopy
from hashlib import sha256
import json

from .. import make_m1


NOTE = "demo-catalog-note"
LATE = "2026-12-01T10:01:30Z"


def build() -> dict[tuple[str, str], dict]:
    """Unscored K02/K03 copies, keyed by original case and source change."""
    copies = {}
    for original in make_m1.build():
        case = original["case_id"]
        if case not in ("K02", "K03"):
            continue
        copies[case, "original"] = original
        for source in ("reference", "trace"):
            for name, edit in (
                ("extra", {"displayNote": NOTE}),
                ("late", {"time": LATE}),
                ("foreign", {"project": "other"}),
            ):
                row = deepcopy(original)
                row["evidence"][source]["rows"][0].update(edit)
                copies[case, f"{source}_{name}"] = row

        scope = {k: original["request"][k] for k in ("instance", "project", "environment", "launchId")}
        foreign = scope | {"project": "unrelated-synthetic-project"}
        launch = {"launchId": scope["launchId"] + 1}
        for name, fields in (
            ("flat", scope),
            ("nested", {"scope": scope}),
            ("both", scope | {"scope": scope}),
            ("foreign_project", {"scope": foreign}),
            ("foreign_launch", {"scope": scope | launch}),
            ("foreign_flat", foreign),
            ("foreign_both", scope | {"scope": foreign}),
            ("foreign_flat_launch", launch),
        ):
            row = deepcopy(original)
            row["evidence"]["reads"][0]["logs"][0].update(deepcopy(fields))
            copies[case, f"log_{name}"] = row
    return copies


def variants() -> list[dict]:
    """Only the inner row goes to OfflineSource. Names carry no judgments."""
    return [{"variant": name, "row": row} for (_, name), row in build().items()]


def mutate(result: dict, source: str, change: str) -> dict:
    """Edit a returned copy only, leaving the original and its charged steps intact."""
    if source not in ("reference", "trace"):
        raise ValueError("unknown calculation source")
    copy = deepcopy(result)
    batch, = (record for record in copy["evidence"] if record["source"] == source)
    if change == "coverage":
        batch["coverage"] = {"total": 0, "returned": 0, "pages": [], "pageSize": None}
    elif change == "extra":
        batch["displayNote"] = NOTE
    elif change == "late":
        batch["rows"][0]["time"] = LATE
    elif change == "foreign":
        batch["rows"][0]["project"] = "other"
    else:
        raise ValueError("unknown returned evidence edit")
    return copy


def canary() -> dict:
    """One invented telescope alignment, independent of the study and teaching data."""
    scope = {"instance": "rp-fiction", "project": "demo", "environment": "sim", "launchId": 61}
    cutoff = "2026-12-10T17:05:00Z"
    snapshot = "capture-AT-628"
    request = scope | {"attemptId": 101, "cutoff": cutoff, "assertionId": "state"}
    question = {
        "text": "Which guide star did the telescope lose during alignment for AT-628?",
        "request_id": "AT-628", "operation": "align", "step": "tracking", "snapshot": snapshot,
    }
    failed = {
        "id": 101, "uuid": "alignment-first", "launchId": 61, "testCaseId": "align",
        "name": "Check telescope alignment", "type": "TEST", "status": "FAILED",
        "hasStats": True, "hasChildren": False,
    }
    retry = failed | {
        "id": 102, "uuid": "alignment-repeat", "status": "PASSED",
        "retries": [{key: failed[key] for key in ("id", "uuid", "status")}],
    }
    logs = [{
        "id": 515, "itemId": 101, "time": "2026-12-10T17:04:56Z",
        "assertion": {"id": "state", "expected": "ALIGNED", "actual": "PAUSED",
                      "snapshot": snapshot},
    }]
    messages = (
        ("WARN", "AT-628 tracking alert enabled for loss of any guide star."),
        ("INFO", "AT-628 telescope alignment paused after losing guide star Zinnia."),
        ("WARN", "AT-628 tracking history lists a loss of guide star Birch on a previous run."),
        ("INFO", "AT-628 alignment loaded a guide star catalog with 18 entries."),
    )
    for offset, (severity, text) in enumerate(messages):
        logs.append({
            "id": 731 + offset, "itemId": 101, "attemptId": 101, "scope": scope.copy(),
            "time": f"2026-12-10T17:04:{55 - offset:02d}Z", "visible": True,
            "snapshot": snapshot, "request_id": "AT-628", "operation": "align",
            "step": "tracking", "severity": severity, "text": text,
        })
    read = {"itemId": 101, "outcome": "ok", "total": len(logs), "pageSize": 20,
            "pages": [1], "logs": logs, "snapshot": snapshot}
    return {
        "request": request, "question": question,
        "evidence": {"scope": scope, "items": [failed, retry], "reads": [read], "capturedAt": cutoff},
    }


def encode(value: dict | list) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


if __name__ == "__main__":
    for name, data in (("variants", variants()), ("canary", canary())):
        print(f"{name} sha256={sha256(encode(data)).hexdigest()} scored=0")
