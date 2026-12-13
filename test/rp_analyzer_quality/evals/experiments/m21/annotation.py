"""Attach one independent code observation to the actual final citation check."""

import argparse
from pathlib import Path
from urllib.parse import quote

from .comparison import read
from .public import inventory, phoenix, save


def annotate(folder: Path) -> dict:
    key, = [key for key, row in inventory().items() if row["case_id"] == "R4a"]
    slot = folder / ("candidate-" + key)
    scores = read(slot / "grade.json")["scores"]
    experiment = read(folder / "candidate.json")
    trace_id = read(slot / "telemetry.json")["trace_id"]
    registered = phoenix(f"experiments/{experiment['id']}/json")
    item, = [r for r in registered if r["input"]["example"] == key]
    if (not scores["coverage"] or not scores["support"] or not trace_id
            or item["trace_id"] != trace_id or item["error"]):
        raise ValueError("No corresponding successful observation")
    project = quote(experiment["project_name"], safe="")
    spans = phoenix(f"projects/{project}/spans?trace_id={trace_id}&limit=100")["data"]
    final, = [s for s in spans if s["name"] == "Verify final citations"]
    event, = [e["attributes"] for e in final["events"] if e["attributes"]["claim"] == "status_mismatch"]
    if (event["disposition"] != "verified" or event["published"] is not True
            or event["refs"] != ["Original", "Child B", "Child B query", "Child B assertion"]):
        raise ValueError("Trace does not match the published citations")
    span_id = final["context"]["span_id"]
    item = dict(span_id=span_id, name="m21-citation-check", annotator_kind="CODE",
                identifier="m21-independent-v1", result=dict(
                    score=1, label="supported",
                    explanation="The second child returned an assertion. The decision checked the failed attempt, "
                                "child, query and row. This supports an observed mismatch only."))
    receipt = folder / "annotation.json"
    if not receipt.exists():
        phoenix("span_annotations?sync=true", {"data": [item]})
    rows = phoenix(f"projects/{project}/span_annotations?span_ids={span_id}")["data"]
    saved, = [row for row in rows if row["name"] == item["name"]]
    if any(saved[k] != v for k, v in item.items()):
        raise ValueError("Annotation readback differs")
    pin = dict(span_id=span_id, trace_id=trace_id, annotation=saved["id"])
    if not receipt.exists():
        save(receipt, pin)
    return pin


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", type=Path, required=True)
    print(annotate(parser.parse_args().local))
