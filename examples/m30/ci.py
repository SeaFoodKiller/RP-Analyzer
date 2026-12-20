"""Submit one selected original failure and exit immediately with its receipt."""

import json
from .client import arguments, request, target


def main():
    parser = arguments()
    parser.add_argument("--key", required=True)
    args = parser.parse_args()
    reply = request("ANALYZER_CI_CALLER", body=target(args), key=args.key)
    print(json.dumps(reply))
    return 0 if reply["http"] in (200, 202) else 1


if __name__ == "__main__":
    raise SystemExit(main())
