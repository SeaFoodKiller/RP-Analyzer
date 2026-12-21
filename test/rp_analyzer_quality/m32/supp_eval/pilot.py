"""Score development C on two live and two limited reports. Keep this sample out of confirmation."""

from pathlib import Path
import sys

from ..evaluation.admission import read, require
from ..evaluation.study import key
from .plan import save, sha
from .provider import provider_audit
from .study import load_receipts, stage_outcome


def pilot(root: Path, target: Path) -> None:
    refs = read(root / "private/evaluation/combined.json")
    pack = read(root / "proof/evaluation/freeze.json")["pack"]
    live = {t["example"]: t["visible"] for t in read(root / "proof/live-t/trials.json")}
    trials, publications = [], []
    for kind in ("live", "replay"):
        records, ids = load_receipts(root / "supp/harness/dev" / kind)
        require(len(records) == 2 and all(r["mode"] == kind + "_service" for r in records),
                "unexpected development mode")
        trials.extend(records)
        publications.extend(ids)
    require(len(set(publications)) == len({t["execution"] for t in trials})
            == len({t["example"] for t in trials}) == 4, "development duplicate")
    scores, metrics, details = [], [], []
    for t in trials:
        example = t["example"]
        answer = root / "supp/provider/dev/C/1" / f"{example}.json"
        require(t["arm"] == "C" and t["rep"] == 1 and t["proposal_sha256"] == sha(answer),
                "wrong development response")
        if t["mode"] == "live_service":
            require(t["visible"] == live[example], "live attempt changed from T")
        else:
            require(t["visible"]["scenario"] in refs[example]["scenarios"], "unrecognized replay title")
        result, stage, diagnostic = stage_outcome(t, t["stages"], refs[example], pack)
        scores.append(result)
        metrics.append(stage)
        details.append(diagnostic)
    meter = provider_audit(root / "supp", "dev", {key(t): t for t in trials})
    target.mkdir(mode=0o700)
    save(target / "meter.json", meter)
    save(target / "scores.json", scores)
    save(target / "stages.json", metrics)
    save(target / "trials.json", trials)
    save(target / "private-diagnostics.json", details)
    print(dict(runs=len(scores), strict=sum(s["strict"] for s in scores),
               alarms=sum(s["critical"] for s in scores), readbacks=len(publications) * 2))


if __name__ == "__main__":
    pilot(*map(Path, sys.argv[1:]))
