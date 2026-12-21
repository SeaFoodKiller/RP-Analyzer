"""Backend simulator. The local file stands in for a fresh RP decision for one human."""

import json
import os
from pathlib import Path
from urllib.parse import urlencode
from .client import arguments, request, target


def allowed(project, operation):
    try:
        grants = json.loads(Path(os.environ["DASHBOARD_GRANTS"]).read_bytes())
        actions = grants.get(project)
        return isinstance(actions, list) and operation in actions
    except (KeyError, OSError, ValueError, AttributeError):
        return False


def call(project, operation, suffix, **kwargs):
    if not allowed(project, operation):
        raise PermissionError()
    return request("ANALYZER_DASHBOARD_CALLER", suffix,
                   project=None if operation in ("lookup", "submit") else project, **kwargs)


def main():
    parser = arguments()
    parser.add_argument("--revision", type=int)
    parser.add_argument("--revise-key")
    args = parser.parse_args()
    try:
        reply = call(args.project, "lookup", "?" + urlencode(target(args)))
        if reply["http"] != 200 or not reply["body"]["items"]:
            print(json.dumps(reply))
            return 1
        current, = reply["body"]["items"]
        base = f"/{current['investigation_id']}/revisions"
        revision = args.revision if args.revision is not None else current["revision"]
        if args.revise_key:
            reply = call(args.project, "revise", base, key=args.revise_key,
                         body={"parent_revision": revision, "reason": "MANUAL_REVIEW"})
            print(json.dumps(reply))
        else:
            reply = call(args.project, "report", f"{base}/{revision}/report")
            print(json.dumps(reply["body"]))
        return 0 if reply["http"] in (200, 202) else 1
    except PermissionError:
        print("Access denied")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
