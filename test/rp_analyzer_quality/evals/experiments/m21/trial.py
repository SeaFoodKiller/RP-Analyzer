"""One installed investigation with the selected checkout's own replay reader.

The same external observer records delivery in both arms, including local exceptions.
Only public records enter this subprocess. It receives no grades or service credentials.
"""

from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import monotonic


def run_trial(row: dict, *, measured: bool) -> dict:
    from rp_analyzer_agent.investigation import investigate
    from test.rp_analyzer_quality.evals.source import OfflineSource

    returns = []

    class Observed(OfflineSource):
        def read(self, operation: str, item_id: int) -> dict:
            record = dict(operation=operation, itemId=item_id)
            try:
                reply = super().read(operation, item_id)
            except Exception as error:
                returns.append(record | dict(error=type(error).__name__))
                raise
            raw = json.dumps(reply, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            returns.append(record | dict(outcome=reply["outcome"], sha256=sha256(raw.encode()).hexdigest()))
            return reply

    from contextlib import nullcontext

    timing = nullcontext()
    if measured:
        from rp_analyzer_agent.observation import measure_investigation

        timing = measure_investigation()
    source = Observed(row)
    start = datetime.now(UTC).isoformat()
    before = monotonic()
    with timing as recording:
        result = investigate(source.request, evidence_source=source, limits=source.limits)
    elapsed = monotonic() - before
    return dict(start_time=start, end_time=datetime.now(UTC).isoformat(), elapsed=elapsed,
                returns=returns, result=result, measured=recording)


def main() -> None:
    from dataclasses import asdict
    from urllib.parse import unquote, urlsplit
    from zipfile import ZipFile
    from importlib.metadata import distribution
    import rp_analyzer_agent

    installed = Path(rp_analyzer_agent.__file__).resolve()
    if not installed.is_relative_to(Path(sys.prefix).resolve()):
        raise RuntimeError("Installed package required")
    root = Path.cwd()
    sys.path.insert(0, str(root))
    from test.rp_analyzer_quality.evals import source

    reader = Path(source.__file__).resolve()
    if reader != root / "test/rp_analyzer_quality/evals/source.py":
        raise RuntimeError("Unexpected replay reader")
    wheel = json.loads(distribution("rp-analyzer-agent").read_text("direct_url.json"))
    url = urlsplit(wheel["url"])
    if url.scheme != "file" or not url.path.endswith(".whl"):
        raise RuntimeError("Expected a local wheel")
    path = Path(unquote(url.path))
    with ZipFile(path) as package:
        for name in package.namelist():
            if name.endswith(".py") and not (package.read(name) == (root / "src" / name).read_bytes()
                                           == (installed.parents[1] / name).read_bytes()):
                raise RuntimeError("Source, wheel and installation differ")
    trial = run_trial(json.load(sys.stdin), measured=sys.argv[1] == "candidate")
    if trial["measured"] is not None:
        trial["measured"] = asdict(trial["measured"])
    trial.update(wheel=sha256(path.read_bytes()).hexdigest(),
                 reader=sha256(reader.read_bytes()).hexdigest())
    print(json.dumps(trial))


if __name__ == "__main__":
    main()
