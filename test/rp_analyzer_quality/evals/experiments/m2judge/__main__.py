"""Isolated quality process. Only send-one consumes a credential or opens a real connection."""

import argparse
import logging
import os
from pathlib import Path
import signal

from .contract import Blocked, DIMENSIONS, LOCAL, REGRESSION, canonical, material, require


def preflight() -> dict:
    """Prove the installed SDK serializes the selected settings, without DNS or a key."""
    import httpx

    from .study import versions
    from .transport import _judge_once

    def answer(request: httpx.Request) -> httpx.Response:
        note = dict(verdict="NA", note="Synthetic transport check, no evidence.", refs=[], no_ref=True)
        text = canonical(dict.fromkeys(DIMENSIONS, note))
        candidate = dict(finishReason="STOP", content=dict(role="model", parts=[dict(text=text)]))
        return httpx.Response(200, json=dict(modelVersion=LOCAL.model, candidates=[candidate]))

    example = material(dict(id="offline", task="offline", evidence=[], report="offline"), "offline")
    result = _judge_once(LOCAL, example, "offline", httpx.MockTransport(answer), lambda: None)
    require(result["status"] == "valid" and result["transport_entries"] == 1, "sdk_preflight")
    return versions()


def send_one(ledger, trial: tuple, after: str, credential: str, wire=None) -> dict:
    """The CLI has no transport override. Tests inject a mock at this boundary."""
    import httpx

    from .transport import TIMEOUT, _judge_once

    require(credential.isascii() and credential.isprintable() and credential.strip() == credential
            and credential, "missing_credential")
    item = ledger.study.items.get(trial[2])
    require(item, "unknown_case")
    if wire is None:
        ledger.study.require_authorized()
        wire = httpx.HTTPTransport(retries=0, trust_env=False)
    else:
        require(type(wire) is httpx.MockTransport, "mock_only")
    call_id = ledger.reserve(trial, after)

    def deadline(signum, frame):
        raise TimeoutError

    previous = signal.signal(signal.SIGALRM, deadline)
    signal.alarm(TIMEOUT)
    try:
        result = _judge_once(LOCAL, item, credential, wire, lambda: ledger.mark_dispatch(call_id))
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    ledger.finish(call_id, result)
    return dict(call_id=call_id, stop=ledger.summary()["stop"]) | {
        k: result[k] for k in ("status", "reason", "sent", "http_status", "identity_verified",
                               "input_tokens", "output_tokens", "thinking_tokens", "total_tokens")
    }


def execute(args, credential: str) -> dict:
    from .ledger import initialize, open_ledger
    from .study import admit

    require(args.authorization is not None and args.authorization.is_absolute(), "authorization_required")
    study = admit(args.authorization)
    study.require_authorized()
    path = args.authorization.resolve().with_name("judge.sqlite")
    if args.action == "init":
        preflight()
        initialize(path, study)
        return dict(status="initialized")
    with open_ledger(path, study) as ledger:
        if args.action == "summary":
            return ledger.summary()
        if args.action == "export":
            require(args.private_output and args.private_output.is_absolute(), "private_output_required")
            with args.private_output.open("x", encoding="utf-8") as stream:
                for row in ledger.records():
                    stream.write(canonical(row) + "\n")
            return dict(status="exported")
        require(args.after, "read_summary_first")
        if args.action == "freeze":
            ledger.freeze(args.after)
            return dict(status="frozen")
        if args.action == "release":
            ledger.release(args.after, args.admission, args.admission_sha256)
            return dict(status="released")
        require(args.action == "send-one" and args.study and args.split and args.case and args.repeat, "key_required")
        return send_one(ledger, (args.study, args.split, args.case, args.repeat), args.after, credential)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", nargs="?", default="regression",
                        choices=("regression", "preflight", "init", "summary", "freeze", "release", "send-one", "export"))
    parser.add_argument("--authorization", type=Path)
    parser.add_argument("--after")
    parser.add_argument("--admission", type=Path)
    parser.add_argument("--admission-sha256")
    parser.add_argument("--study", choices=("m22-shadow-v1", "m22-shadow-v2"))
    parser.add_argument("--split", choices=("dev", "confirm"))
    parser.add_argument("--case")
    parser.add_argument("--repeat", type=int, choices=(1, 2))
    parser.add_argument("--private-output", type=Path)
    args = parser.parse_args()
    if args.action == "regression":
        print(canonical(dict(profile=REGRESSION.profile, mode=REGRESSION.mode, requests=0)))
        return 0
    credential = os.environ.get("GEMINI_API_KEY", "") if args.action == "send-one" else ""
    os.environ.clear()
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    try:
        result = preflight() if args.action == "preflight" else execute(args, credential)
    except Blocked as error:
        print(canonical(dict(status="blocked", reason=str(error))))
        return 2
    except Exception:
        # Never quote process configuration, a private path or the provider's diagnostic.
        print(canonical(dict(status="blocked", reason="execution_check_ledger")))
        return 2
    print(canonical(result))
    return 1 if args.action == "send-one" and (result["status"] != "valid" or result["stop"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
