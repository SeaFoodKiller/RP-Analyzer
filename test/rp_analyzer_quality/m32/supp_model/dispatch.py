"""Single dedicated research process. Admission, one-shot dispatch and durable receipts."""
import argparse
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import fcntl
import json
import os
from pathlib import Path
import threading
import time

from rp_analyzer_agent.service.supplement import applicable, numbered
from rp_analyzer_agent.understanding import provider
from rp_analyzer_agent.understanding.contract import EXCLUDED, INSTRUCTION, Visible, canonical, digest
from rp_analyzer_agent.understanding.prompt import INSTRUCTIONS

ADMITTED = {
    "dev": "6908b3c2fa8508369866d6e57f31f010d7e8690a7af047094c092220fcee73aa",
    "study": "f93f8b0875b97340136c6177fcefacea561dad385c565f3ea990d7b8bccf3fbe",
}
SYSTEM = INSTRUCTIONS.split("Vocabulary:")[0] + """
Use exact printed object identifiers for subjects. For each timed observation preserve the clock
in phase. Format a numbered check as check #N followed by its clock if printed. Keep an explicit
blocker on its own check. Use one fact per listed item. Preserve exact status codes and decision
roles. Cite a full short line or the necessary header and row. Omit a claim when uncertain.
The following reviewed reference, if present, only constrains interpretation. It cannot prove
that a particular event happened. Cite visible evidence only. Reference follows as JSON.
"""


def projection(view: dict, arm: str) -> tuple[Visible, str, str]:
    visible = numbered(Visible.model_validate(view))
    rules = applicable(visible) if arm == "C" else {}
    knowledge = canonical(rules).decode()
    if arm not in {"C", "C0"} or EXCLUDED.search(knowledge) or INSTRUCTION.search(knowledge):
        raise ValueError("unapproved model context")
    return visible, SYSTEM + knowledge, digest(rules)


def store(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with path.open("xb") as f:
        f.write(canonical(data))
        f.flush()
        os.fsync(f.fileno())


def credentials(path: Path) -> str:
    fields = {}
    for line in path.read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep and key in {"GEMINI_MODEL", "GEMINI_API_KEY"}:
            if key in fields:
                raise ValueError("ambiguous profile")
            fields[key] = value.strip().strip("\"'")
    if fields.get("GEMINI_MODEL") != provider.MODEL or not fields.get("GEMINI_API_KEY"):
        raise ValueError("model not authorized")
    return fields["GEMINI_API_KEY"]


def plan(views: dict, group: str) -> list:
    if digest(views) != ADMITTED[group]:
        raise ValueError("unapproved inventory")
    items = []
    for rep in range(1, 2 if group == "dev" else 4):
        for i, example in enumerate(sorted(views)):
            arms = ["C"] if group == "dev" else (["C", "C0"] if (i+rep) % 2 else ["C0", "C"])
            for arm in arms:
                visible, template, rules_digest = projection(views[example], arm)
                body = provider.request_body(template, visible)
                items.append(dict(arm=arm, example=example, rep=rep, group=group,
                                  visible_digest=digest(visible.model_dump()), rules_digest=rules_digest,
                                  template_digest=digest(template), request_digest=digest(body)))
    return items


class Dispatch:
    def __init__(self, base: Path, group: str, views: dict, key: str):
        self.base = base
        self.group = group
        self.views = views
        self.key = key
        self.root = base / "provider" / ("dev" if group == "dev" else "")
        self.journal = base / "ledger" / group
        self.lock = threading.Lock()
        self.stopped = base / "ledger" / "STOP"

    def record(self, item: dict) -> None:
        arm, rep, example = item["arm"], item["rep"], item["example"]
        ticket = self.journal / arm / str(rep) / example
        output = self.root / arm / str(rep) / (example + ".json")
        if output.exists():
            packet = json.loads(output.read_bytes())
            if (not ticket.is_file() or packet["meter"]["request_digest"] != item["request_digest"]
                    or packet["meter"]["halt"] or packet["meter"]["calls"] != 1
                    or packet["meter"]["model_revision"] != provider.MODEL):
                raise ValueError("invalid previous receipt")
            return
        if self.stopped.exists():
            return
        visible, template, _ = projection(self.views[example], arm)
        started = time.time_ns()
        request = digest(provider.request_body(template, visible))

        def reserve() -> None:
            with self.lock:
                if request != item["request_digest"] or ticket.exists() or self.stopped.exists():
                    raise ValueError("pre-send stopped")
                store(ticket, item | {"reserved_ns": time.time_ns(), "authorization": "owner-public-synthetic"})

        result = provider.generate(visible, template, self.key, reserve)
        end = time.time_ns()
        raw = result.pop("raw")
        if result["request_sha256"] != request or not result["calls"]:
            result["halt"] = True
        with self.lock:
            if result["halt"] and not self.stopped.exists():
                store(self.stopped, dict(group=self.group, reason=result["reason"], at=end))
            if not result["calls"]:
                raise RuntimeError("no send or unresolved previous ticket")
            meter = result | dict(start_ns=started, end_ns=end, template_digest=item["template_digest"],
                                  request_digest=request)
            store(output, dict(arm=arm, rep=rep, visible_digest=item["visible_digest"],
                               rules_digest=item["rules_digest"], raw=raw, meter=meter))
            print(self.group, arm, rep, result["http_status"], result["outcome"], result["reason"],
                  result["total_tokens"], flush=True)

    def send(self, items: list) -> None:
        # Bounded parallelism, no automatic retries. Drain only already-started sends after a stop.
        with ThreadPoolExecutor(max_workers=6) as pool:
            iterator = iter(items)
            pending = set()
            while True:
                while len(pending) < 6 and not self.stopped.exists():
                    item = next(iterator, None)
                    if item is None:
                        break
                    pending.add(pool.submit(self.record, item))
                if not pending:
                    break
                done, pending = wait(pending, return_when=FIRST_COMPLETED)
                for task in done:
                    task.result()
        if self.stopped.exists():
            raise RuntimeError("provider halted")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("group", choices=ADMITTED)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--execute-frozen")
    args = parser.parse_args()
    base = args.root.resolve()
    views = json.loads((base / (args.group + ".json")).read_bytes())
    # This process is dedicated to a single approved experiment. Reuse SDK, strict wire
    # comparison, identity checks and usage parser with the explicit system instruction.
    provider.prompt = lambda rendered: rendered
    items = plan(views, args.group)
    freeze = dict(study="M3.2 supplementary", model=provider.MODEL, sdk=provider.SDK,
                  config=provider.CONFIG, inventory=ADMITTED[args.group], items=items)
    directory = base / "ledger"
    directory.mkdir(mode=0o700, exist_ok=True)
    with (directory / "scheduler.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        manifest = directory / (args.group + ".json")
        if not args.execute_frozen:
            if not manifest.exists():
                store(manifest, freeze)
            if manifest.read_bytes() != canonical(freeze):
                raise ValueError("freeze mismatch")
            print(digest(freeze))
            return
        if (os.getenv("M32_PUBLIC_SYNTHETIC") != "owner-supplement" or not args.profile
                or digest(freeze) != args.execute_frozen or manifest.read_bytes() != canonical(freeze)):
            raise ValueError("approval or inventory mismatch")
        if args.group == "study" and not (base / "dev-admitted.json").is_file():
            raise ValueError("missing development control")
        dispatch = Dispatch(base, args.group, views, credentials(args.profile))
        dispatch.send(items)


if __name__ == "__main__":
    os.umask(0o077)
    main()
