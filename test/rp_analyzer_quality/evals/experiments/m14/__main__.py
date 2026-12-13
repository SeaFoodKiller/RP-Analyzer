"""M1.4 offline study. Run with an empty environment and no provider credentials."""

import argparse
import json
import sys
from uuid import uuid4

from . import inputs
from .audit import summary
from .budget import require_mock, run_path, study_root
from .trials import demo, evaluate


def controls() -> list[str]:
    from . import input_checks, navigation_checks, budget_checks, sdk_checks, review_checks

    executed = []
    for module in (input_checks, navigation_checks, budget_checks, sdk_checks, review_checks):
        for identifier in module.check():
            # T3 captures the four wires independently of the implementation's SDK tests.
            if module is review_checks and identifier.startswith("SDK-"):
                identifier = "AUDIT-" + identifier
            if identifier in executed:
                raise AssertionError("repeated control")
            executed.append(identifier)
    return executed


def deny_network(event: str, args: tuple) -> None:
    if event in {"socket.connect", "socket.sendto", "socket.getaddrinfo"}:
        raise PermissionError("offline only")


def main() -> int:
    sys.addaudithook(deny_network)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "check", "demo"):
        commands.add_parser(name)
    run = commands.add_parser("evaluate")
    run.add_argument("--mode", required=True, choices=("baseline", "mock", "live"))
    run.add_argument("--run", default="offline-" + uuid4().hex)
    run.add_argument("--manifest", help="Reserved for separately authorized live work")
    commands.add_parser("summary").add_argument("--run", required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        inputs.write(study_root() / "inputs.json")
        result = dict(suite=inputs.VERSION, cases=16, sha256=inputs.SHA256)
    elif args.command == "check":
        ids = controls()
        result = dict(controls=ids, passed=len(ids))
    elif args.command == "demo":
        result = demo()
    else:
        if args.command == "evaluate":
            if args.mode == "live" or args.manifest is not None:
                require_mock("live")
            folder = evaluate(args.run, args.mode)
        else:
            folder = run_path(args.run)
        result = summary(folder)
        if result["status"] != "RECONCILED":
            print(json.dumps(result))
            return 3
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except FileExistsError:
        raise SystemExit("BLOCKED existing run, no dispatch or repair")
    except PermissionError:
        raise SystemExit("LIVE_NOT_RUN access denied, no authorization or quota")
    except ValueError as error:
        raise SystemExit("DATA_BLOCKED" if str(error).startswith("DATA_BLOCKED") else "INCONCLUSIVE")
