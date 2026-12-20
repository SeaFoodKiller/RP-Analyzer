"""Use synthetic fixed responses to check isolation, readback and a lost POST receipt."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent.resolve()))
import publish  # noqa: E402


def retained_response(report: Path) -> tuple[str, str, int]:
    data = report.read_bytes()
    result = json.loads(data)
    return hashlib.sha256(data).hexdigest(), result["outcome"], result["calls"]


def fixture(directory: Path, scale: bool, response: tuple | None = None) -> Path:
    path = directory / "fixed.ndjson"
    version = secrets.token_hex(32)
    arms = "A" * 96 + "B" * 224 + "C" * 224 if scale else "ABC"
    outcomes = ("OK", "TIMEOUT", "PARTIAL", "INVALID", "ERROR", "UNKNOWN", "REFUSED")
    with path.open("x") as handle:
        for index, arm in enumerate(arms):
            row = dict(arm=arm, proof=secrets.token_hex(32), version=version, calls=int(arm != "A"),
                       outcome=outcomes[index % len(outcomes)], score=(index % 17) / 17)
            if arm == "B" and response:
                row.update(outcome=response[1], calls=response[2])
            handle.write(json.dumps(row) + "\n")
    return path


def reject_private_fields(directory: Path, first: dict) -> int:
    bad = [first | extra for extra in ({"body": "private"}, {"exception": "private"}, {"version": "private"},
                                       {"outcome": "private"}, {"calls": True}, {"score": False}, {"score": 2},
                                       {"arm": "A", "calls": 1})]
    path = directory / "invalid.ndjson"
    inputs = [json.dumps(item) for item in bad] + [json.dumps(first) + "\n" + json.dumps(first),
                                                  json.dumps(first)[:-1] + ', "arm":"A"}']
    for content in inputs:
        path.write_text(content)
        try:
            publish.replay(path)
        except ValueError:
            continue
        raise AssertionError("accepted an invalid projection")
    return len(inputs)


def reject_changed_readback(source: Path, records: Path, key: Path) -> int:
    """Mutate the received copy only. No POST is allowed during this control."""
    get = publish.Phoenix.get
    for kind in ("events", "output", "score"):
        def changed(client: publish.Phoenix, path: str) -> dict | list:
            data = get(client, path)
            if kind == "events" and "/spans?" in path:
                data["data"][0]["events"].append({"name": "exception"})
            if kind == "output" and path.endswith("/json"):
                data[0]["output"]["text"] = "not approved"
            if kind == "score" and "/span_annotations?" in path:
                data["data"][0]["result"]["score"] = False
            return data

        with patch.object(publish.Phoenix, "get", changed):
            try:
                publish.replay(source, records, key, "verify")
            except ValueError as error:
                if str(error) in {"span or exception drift", "experiment output", "span CODE score"}:
                    continue
                raise
        raise AssertionError("accepted changed readback")
    return 3


def parity(directory: Path, key: Path, report: Path) -> dict:
    """A plain file is the input. No application, SDK, model or grading code is executed."""
    response = retained_response(report)
    source = fixture(directory, False, response)
    before = source.read_bytes()
    rejected = reject_private_fields(directory, json.loads(before.splitlines()[0]))
    connections = []
    connect = socket.socket.connect
    with socket.socket() as idle:
        idle.bind(("127.0.0.1", 0))  # Bound but not listening, so no collector receives data.
        refused = idle.getsockname()

        def limited(sock: socket.socket, target: tuple) -> None:
            if target not in (refused, ("127.0.0.1", 16131)):
                raise AssertionError("unexpected destination")
            connections.append(target)
            if target == refused:
                sock.settimeout(0.2)
            return connect(sock, target)

        with patch.object(socket.socket, "connect", limited):
            disabled = publish.replay(source)
            publish.require(not connections and retained_response(report) == response, "off sent traffic or changed result")
            with patch.object(publish, "PORT", refused[1]):
                try:
                    publish.replay(source, directory / "unavailable", key, "publish")
                except (ConnectionRefusedError, TimeoutError):
                    pass
                else:
                    raise AssertionError("expected collector refusal")
            publish.require(connections == [refused] and source.read_bytes() == before and
                            retained_response(report) == response, "outage changed evidence")
            down = json.loads((directory / "unavailable/outcomes.ndjson").read_bytes())
            saved_request = publish.Phoenix.request
            committed_runs = []

            def lose_receipt(client: publish.Phoenix, path: str, body: dict | None = None):
                result = saved_request(client, path, body)
                if path.endswith("/runs") and body is not None:
                    committed_runs.append(result["data"]["id"])
                    raise TimeoutError("injected loss after HTTP success")
                return result

            records = directory / "healthy"
            with patch.object(publish.Phoenix, "request", lose_receipt):
                try:
                    publish.replay(source, records, key, "publish")
                except TimeoutError:
                    pass
            publish.require(len(committed_runs) == 1, "receipt control failed")
            try:
                publish.replay(source, records, key, "verify")
            except publish.MissingObservation:
                pass
            else:
                raise AssertionError("accepted unfinished experiment")
            repaired = publish.replay(source, records, key, "publish")
            verified = publish.replay(source, records, key, "verify")
            rejected += reject_changed_readback(source, records, key)
            repeated = publish.replay(source, records, key, "publish")
            publish.require(repaired["writes"] == 6 and not verified["writes"] and not repeated["writes"],
                            "did not restrict repairs to missing rows")
    fields = ("projection", "version", "arms", "recorded_calls", "count")
    publish.require(source.read_bytes() == before and all(
        row[k] == disabled[k] for row in (down, repaired, verified) for k in fields
    ), "observation changed an outcome")
    publish.require(retained_response(report) == response, "changed fixed report")
    return dict(verified, fixed_digest=response[0], fixed_outcome=response[1], fixed_calls=response[2],
                modes=["off", "unavailable", "healthy"], negative_controls=rejected,
                pending_receipts_recovered=1, model_sends=0, nonlocal_connections=0,
                connections=len(connections), source_unchanged=True, repeat_writes=repeated["writes"])


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--key-file", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--scale", action="store_true")
    mode.add_argument("--report", type=Path)
    options = parser.parse_args()
    options.directory.mkdir(mode=0o700)
    if options.scale:
        ledger = fixture(options.directory, True)
        result = publish.replay(ledger, options.directory, options.key_file, "publish")
    else:
        result = parity(options.directory, options.key_file, options.report)
    (options.directory / "proof.json").write_bytes(publish.canonical(result))
    print(json.dumps(result, sort_keys=True))
