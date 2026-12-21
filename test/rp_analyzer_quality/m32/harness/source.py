"""The outer process maps public fragments to RP wire records, never to findings."""

from contextlib import contextmanager
import csv
from dataclasses import dataclass
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets
from threading import Thread
from uuid import NAMESPACE_URL, uuid5

from ...m30.data import inputs as rp
from ...m30.demo import check

PROJECT = "demo_clearing"


@dataclass(frozen=True)
class Attempt:
    example: str
    lines: list[str]
    launch_id: int
    failed_item_id: int
    launch_uuid: str
    item_uuid: str
    interrupt: bool = False


def public_lines(path: Path, expected_digest: str | None = None) -> list[str]:
    data = path.read_bytes()
    if expected_digest:
        check(sha256(data).hexdigest() == expected_digest, "public digest changed")
    payload = json.loads(data)
    check(set(payload) == {"fragments"} and isinstance(payload["fragments"], list), "visible input only")
    lines = [entry["text"] if isinstance(entry, dict) else entry for entry in payload["fragments"]]
    check(lines and all(isinstance(line, str) and line.strip() for line in lines), "missing log")
    return lines


def live_attempts(lab: Path, project: dict, interrupt: str | None) -> list[Attempt]:
    """Use only the original failed STEP locator. The service must fetch its own evidence."""
    dev = lab.parent / "public/dev"
    with (dev / "inputs.csv").open() as manifest:
        examples = [row for row in csv.DictReader(manifest) if row["variant"] == "rich"]
    attempts = []
    for family in ("J03", "J19"):
        example, = [row for row in examples if row["family"] == family]
        key = example["example"]
        lines = public_lines(dev / "inputs" / (key + ".json"), example["input_sha256"])
        path, = (lab / "rp").glob(family + "-*/run.json")
        run = json.loads(path.read_bytes())
        check(run["family"] == family and run["exit"] == 1, "wrong development run")
        wire = json.loads(path.with_name("readback.json").read_bytes())
        root = "/api/v1/" + project["rp_project"]
        launch, = [v for k, v in wire.items() if k.startswith(root + "/launch/")]
        item, = [v for k, v in wire.items() if k.startswith(root + "/item/")
                 and v["hasStats"] and v["type"] == "STEP" and v["status"] == "FAILED"]
        check(item["launchId"] == launch["id"] and launch["status"] == "FAILED"
              and {"key": "pf.seed_run", "value": run["marker"]} in launch["attributes"], "wrong original")
        attempts.append(Attempt(key, lines, launch["id"], item["id"], launch["uuid"], item["uuid"],
                                interrupt == family))
    return attempts


def replay_attempts(directory: Path) -> list[Attempt]:
    if (directory / "inputs").is_dir():
        directory = directory / "inputs"
    attempts = []
    for path in sorted(directory.glob("*.json")):
        lines = public_lines(path)
        # Disjoint RP numbers and stable identifiers across arms, unrelated to directory order.
        base = int.from_bytes(sha256(path.stem.encode()).digest()[:5], "big") * 1024 + 1
        launch = str(uuid5(NAMESPACE_URL, f"m32/replay/launch/{base}"))
        item = str(uuid5(NAMESPACE_URL, f"m32/replay/failure/{base+2}"))
        attempts.append(Attempt(path.stem, lines, base, base+2, launch, item))
    return attempts


def replies(attempt: Attempt) -> dict[str, dict]:
    """One neutral scenario and one visible owner. Omit siblings, retries, titles and attachments."""
    root = f"/api/v1/{PROJECT}"
    stable = rp.variants(PROJECT)["stable"]
    launch, item = attempt.launch_id, attempt.failed_item_id
    suite = item - 1
    run = stable[f"{root}/launch/{rp.LAUNCH}"]["body"]
    run.update(id=launch, uuid=attempt.launch_uuid)
    run["attributes"][0]["value"] = "m32"
    parent = stable[f"{root}/item/{rp.SUITE}"]["body"]
    parent.update(id=suite, launchId=launch, uuid=str(uuid5(NAMESPACE_URL, f"m32/replay/suite/{suite}")))
    original = stable[f"{root}/item/{rp.ORIGINAL}"]["body"]
    original.update(id=item, uuid=attempt.item_uuid, launchId=launch, parent=suite)
    wire = {
        "/api/users": stable["/api/users"]["body"],
        f"{root}/launch/{launch}": run,
        f"{root}/item/{suite}": parent,
        f"{root}/item/{item}": original,
    }
    # Ascending ingest times preserve the frozen order under RP's descending pagination.
    check(0 < len(attempt.lines) < 1000, "unsupported log count")
    rows = [dict(id=item+1+i, itemId=item, time=f"2026-01-02T14:05:10.{i:03d}Z",
                 level="info", message=line) for i, line in enumerate(attempt.lines)]
    rows.reverse()
    for number in range(1, (len(rows)+19)//20 + 1):
        wire[rp.log_path(root, item, number)] = rp.page(rows, number)
    return wire


@contextmanager
def replay_server(token: str):
    """Serve the current trial only. The child has no filesystem access to the frozen inputs."""
    wire = {}

    class Replay(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if not secrets.compare_digest(self.headers.get("Authorization", ""), "Bearer " + token):
                self.send_error(403)
                return
            if self.path not in wire:
                self.send_error(404)
                return
            data = rp.encode(wire[self.path])
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with HTTPServer(("127.0.0.1", 0), Replay) as server:
        thread = Thread(target=server.serve_forever, args=(.05,), daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", wire
        finally:
            server.shutdown()
            thread.join()
