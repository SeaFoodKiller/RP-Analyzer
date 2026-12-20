"""Use python -m rp_analyzer_agent.service --help."""

import argparse
import sys


def main():
    parser = argparse.ArgumentParser(description="Local read-only investigation service")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("api").add_argument("--port", type=int, default=8081)
    commands.add_parser("worker").add_argument("--once", action="store_true")
    for name in ("init", "status", "drain", "pause", "resume"):
        commands.add_parser(name)
    args = parser.parse_args()
    try:
        if args.command == "api":
            import uvicorn
            from .api import app

            uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False, proxy_headers=False,
                        log_level="critical", ws="none", server_header=False)
        else:
            from .runtime import operate, work
            if args.command == "worker":
                work(args.once)
            else:
                operate(args.command)
    except Exception:
        print("Local service unavailable", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
