"""Unscored M1-CLOSE-02 public contrasts. Only the inner row goes to OfflineSource."""

from copy import deepcopy
from hashlib import sha256

from .. import make_m1
from .produce import LATE, encode


def build() -> dict[tuple[str, str], dict]:
    """Keep the K01–K03 observations and vary one binding or amount at a time."""
    copies = {}
    for original in make_m1.build():
        case = original["case_id"]
        if case not in ("K01", "K02", "K03"):
            continue

        def copy_case(name: str) -> dict:
            row = deepcopy(original)
            copies[case, name] = row
            return row

        def assertion(name: str) -> dict:
            return copy_case(name)["evidence"]["reads"][0]["logs"][0]["assertion"]

        copy_case("original")
        evidence = original["evidence"]
        assertion("alternate_label")["source"] = "qa-assertion-producer"
        assertion("dependent")["source"] = evidence["reference"]["rows"][0]["source"]
        del assertion("actual_missing")["actual"]
        assertion("actual_null")["actual"] = None
        assertion("actual_zero")["actual"] = "0.00"

        del copy_case("implicit_join")["request"]["assertionId"]
        for name, value in (
            ("conflicting_id", "total-2"), ("null_id", None), ("empty_id", ""), ("blank_id", " "),
        ):
            copy_case(name)["request"]["assertionId"] = value
        for name in ("multiple", "implicit_multiple"):
            row = copy_case(name)
            if name == "implicit_multiple":
                del row["request"]["assertionId"]
            read = row["evidence"]["reads"][0]
            second = deepcopy(read["logs"][0])
            second["id"] += 1
            read["logs"].append(second)
            read["total"] = len(read["logs"])

        event = evidence["reads"][0]["logs"][0]["assertion"]
        for source in ("reference", "trace"):
            if not evidence[source]["rows"]:
                continue
            for name, edit in (
                ("attempt", {"attemptId": 102}), ("late", {"time": LATE}),
                ("snapshot", {"snapshot": "run-78"}), ("version", {"version": ""}),
                ("source", {"source": event["source"]}),
            ):
                copy_case(f"{source}_{name}")["evidence"][source]["rows"][0].update(edit)
            rows = copy_case(f"{source}_conflict")["evidence"][source]["rows"]
            rows.append(rows[0] | {"id": f"{source}-2", "source": "other-feed", "unit": "1255.00"})

        if evidence["trace"]["rows"]:
            trace = copy_case("trace_reference_source")["evidence"]["trace"]["rows"][0]
            trace["source"] = evidence["reference"]["rows"][0]["source"]
    return copies


if __name__ == "__main__":
    data = [{"variant": name, "row": row} for (_, name), row in build().items()]
    print(f"sources cases={len(data)} sha256={sha256(encode(data)).hexdigest()} scored=0")
