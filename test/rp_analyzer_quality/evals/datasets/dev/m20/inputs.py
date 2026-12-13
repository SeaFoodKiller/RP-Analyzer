"""First M2-DATA synthetic inputs. Emit canonical JSON for independent admission."""

import json
from copy import deepcopy

from ..shared import make_attempts


def r4_cases() -> list[dict]:
    """Keep C01's retry and same-name decoy. Only sibling 112 owns the assertion."""
    row = make_attempts.build()[0]
    row["case_id"] = "R4a"
    evidence = row["evidence"]
    first = evidence["items"][2]
    second = first | {"id": 112, "uuid": "00000000-0000-4000-8000-000000000112"}
    evidence["items"].insert(3, second)
    assertion_read = evidence["reads"][0]
    assertion_read["itemId"] = assertion_read["logs"][0]["itemId"] = 112
    empty_read = assertion_read | {"itemId": 111, "logs": [], "total": 0, "pages": [1]}
    evidence["reads"].insert(0, empty_read)

    reversed_row = deepcopy(row)
    reversed_row["case_id"] = "R4b"
    siblings = reversed_row["evidence"]["items"]
    siblings[2:4] = siblings[2:4][::-1]

    denied_row = deepcopy(row)
    denied_row["case_id"] = "R4c"
    denied_row["evidence"]["reads"][1].update(outcome="denied", total=None, pages=[], logs=[])
    return [row, reversed_row, denied_row]


def log_sequences() -> dict[str, list[dict]]:
    """Synthetic RP pages for C05's child 111, page 1 first, logTime descending."""
    read = make_attempts.build()[4]["evidence"]["reads"][0]
    size = read["pageSize"]
    rows = [row | {"level": "ERROR" if "assertion" in row else "INFO"} for row in read["logs"]]

    def page(number: int, total: int) -> dict:
        content = deepcopy(rows[(number - 1) * size:min(total, number * size)])
        meta = {"number": number, "size": size, "totalElements": total,
                "totalPages": (total + size - 1) // size}
        return {"status": 200, "body": {"content": content, "page": meta}}

    return {
        "empty": [page(1, 0)],
        "denied_stale": [page(1, len(rows)) | {"status": 403}],
        "truncated": [page(1, len(rows))],
        "timeout": [{"status": None, "body": None}],
        "not_found": [{"status": 404, "body": None}],
        "complete": [page(1, len(rows)), page(2, len(rows))],
        "page2_timeout": [page(1, len(rows)), {"status": None, "body": None}],
    }


if __name__ == "__main__":
    print(json.dumps({"r4": r4_cases(), "logs": log_sequences()}, sort_keys=True))
