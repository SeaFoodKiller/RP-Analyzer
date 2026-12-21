"""Offline child process. Receive visible inputs and saved proposals only, never rubrics."""

import json
from pathlib import Path
import sys


def main() -> None:
    source = Path(sys.argv[1]).resolve() / "src"
    sys.path.insert(0, str(source))
    from rp_analyzer_agent.understanding.contract import Visible
    from rp_analyzer_agent.understanding.interpret import interpret
    from rp_analyzer_agent.understanding.verify import review
    from rp_analyzer_agent.service.log_context import describe_observation

    for line in sys.stdin:
        item = json.loads(line)
        visible = Visible.model_validate(item["visible"])
        if "raw" in item:
            verified, refused, conflicts, derived = review(visible, item["raw"])
            result = dict(verified=verified, refused=refused, conflicts=conflicts, derived=derived)
            facts = verified + conflicts + derived
        else:
            result = interpret(visible, arm="A")
            facts = result["report"]
        result["summaries"] = [describe_observation(fact, visible) for fact in facts]
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
