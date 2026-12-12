"""Single-task worker. The parent sends this bridge as text, with no quality imports."""

import json
import sys


def exchange(message: dict) -> dict:
    print(json.dumps(message), flush=True)
    return json.loads(input())


class PipeReader:
    def permitted(self, operation: str) -> bool:
        return exchange({"permission": operation})["allowed"]

    def read(self, operation: str, item_id: int) -> dict:
        return exchange({"operation": operation, "itemId": item_id})


def prohibit_network(event: str, args: tuple) -> None:
    if event in {"socket.connect", "socket.sendto", "socket.getaddrinfo", "subprocess.Popen"}:
        raise SystemExit(10)


if __name__ == "__main__":
    sys.addaudithook(prohibit_network)
    from rp_analyzer_agent.investigation import investigate

    task = json.loads(input())
    result = investigate(task["request"], evidence_source=PipeReader(), limits=task["limits"])
    print(json.dumps({"result": result}), flush=True)
