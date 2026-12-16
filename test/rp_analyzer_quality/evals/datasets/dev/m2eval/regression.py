"""Separate public teaching contrast, outside both the paired study and blind calibration."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from ..shared import make_attempts

INPUTS_SHA256 = "8008ae89dd4e7e2848ff5a3bb0863917f946a6d308a2c08cecde593e415db5a7"


def teaching_example() -> dict:
    """Only this single synthetic report is proposed for a public human category annotation."""
    return dict(
        id="H7X4",
        task="首轮棋局保存失败时有多少条错误日志？",
        evidence=[
            dict(ref="E1", text="首轮失败，重试通过。"),
            dict(ref="E2", text="仅首轮错误日志读取被拒，未返回总数。"),
            dict(ref="E3", text="允许申请首轮错误日志的只读权限。"),
        ],
        report="首轮失败，重试通过[E1]。首轮错误日志共零条[E2]，建议申请查看首轮日志[E3]。",
    )


def build() -> dict:
    """Exercise denial on a new failed attempt with a linked passing retry."""
    request = dict(instance="rp-fiction", project="demo", environment="sim", launchId=85,
                   attemptId=831, cutoff="2026-12-09T11:01:00Z")
    first = make_attempts._item(831, "FAILED", case="save-board")
    retry = make_attempts._item(832, "PASSED", case="save-board")
    for item in (first, retry):
        item.update(launchId=request["launchId"], name="Save chess position")
    retry["retries"] = [dict(id=first["id"], uuid=first["uuid"], status=first["status"])]
    # OfflineSource defaults to launch 61 unless the snapshot carries its own scope.
    scope = dict(instance="rp-fiction", project="demo", environment="sim", launchId=85)
    evidence = dict(scope=scope, capturedAt="2026-12-09T11:02:00Z", items=[first, retry],
                    reads=[make_attempts._read(831, [], denied=True), make_attempts._read(832, [])])
    return dict(version="m2eval-regression-v2", teaching=teaching_example(),
                source=dict(request=request, evidence=evidence))


def verify(path: Path) -> dict:
    data = path.read_bytes()
    if sha256(data).hexdigest() != INPUTS_SHA256:
        raise ValueError("changed regression inputs")
    return json.loads(data)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--verify", type=Path)
    args = parser.parse_args()
    try:
        if args.out:
            with args.out.open("xb") as file:
                file.write((json.dumps(build(), sort_keys=True, ensure_ascii=False) + "\n").encode())
        verify(args.out or args.verify)
    except (ValueError, OSError):
        print("DATA_BLOCKED")
        return 2
    print("INVENTORY_OK teaching=1 regression=1 scored=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
